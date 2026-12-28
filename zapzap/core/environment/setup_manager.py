from __future__ import annotations

import os
import re
from collections.abc import Callable, Mapping, MutableMapping
from os import environ

from PyQt6.QtCore import QFileInfo

from zapzap.core.config.settings.appearance import AppearanceSettings
from zapzap.core.config.settings.performance import PerformanceSettings
from zapzap.core.config.settings.permissions import PermissionSettings
from zapzap.core.config.settings.system import DisplayBackend, SystemSettings
from zapzap.core.config.settings_manager import SettingsManager
from zapzap.core.config.dictionary_store import DictionaryStore
from zapzap.core.config.path_manager import PathManager
from zapzap.core.platform import IS_WINDOWS, IS_MAC
from zapzap.core.environment.environment_manager import EnvironmentManager
from zapzap.core.environment.gpu_environment import (
    has_headless_secondary_gpu,
    preferred_render_node,
)
from zapzap.core.environment.proxy_manager import ProxyManager


STRICT_PROXY_WEBRTC_FLAG = (
    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"
)
GPU_MEMORY_BUFFER_VIDEO_FRAMES_FLAG = (
    "--disable-gpu-memory-buffer-video-frames"
)
ZERO_COPY_FLAG = "--disable-zero-copy"
SOFTWARE_VIDEO_DECODING_FLAG = "--disable-accelerated-video-decode"
SCREEN_SHARING_EGL_PLATFORM = "surfaceless"
# ZAPZAP_PREVIOUS_<NAME> holds the value ZapZap replaced in <NAME> (empty when
# there was none): an in-app restart inherits the environment, and the
# replacement must not outlive the option.
SCREEN_SHARING_MARKER_PREFIX = "ZAPZAP_PREVIOUS_"
# WebRTC only picks its PipeWire (portal) capturer when both say Wayland;
# otherwise it tries X11 and the list of screens comes back empty. `flatpak
# build` (tools/flatpak_runner.py) passes neither XDG_SESSION_TYPE nor the
# rest of the host session to the sandbox.
DEFAULT_WAYLAND_DISPLAY = "wayland-0"
SCREEN_SHARING_OVERRIDES = ("EGL_PLATFORM", "XDG_SESSION_TYPE", "WAYLAND_DISPLAY")
# Screen sharing on Linux also turns GPU acceleration off: with the surfaceless
# EGL platform the page stayed blank on an Intel + NVIDIA laptop with an HDMI
# display connected, and software rendering kept both the page and sharing
# working there. An in-app restart composes the flags from the original
# value, so turning sharing off gives the GPU back.
DISABLE_GPU_FLAG = "--disable-gpu"

# The in-app restart starts a child that inherits the composed flags. The
# value ZapZap was started with is kept here so each start composes from it
# instead of treating the previous process's flags as the user's own.
ORIGINAL_CHROMIUM_FLAGS_MARKER = "ZAPZAP_ORIGINAL_CHROMIUM_FLAGS"
JS_FLAGS_PREFIX = "--js-flags="


def split_chromium_flags(text: str) -> list[str]:
    """Split QTWEBENGINE_CHROMIUM_FLAGS on spaces outside double quotes."""
    return re.findall(r'(?:[^\s"]|"[^"]*"|")+', text)


def v8_flags_of(switch: str) -> list[str]:
    """Return the V8 flags carried by one `--js-flags=` switch."""
    value = switch[len(JS_FLAGS_PREFIX):]
    if len(value) >= 2 and value[0] == value[-1] == '"':
        value = value[1:-1]
    return value.split()


def js_flags_switch(v8_flags: list[str]) -> str:
    """Build the single `--js-flags` switch for the given V8 flags.

    Chromium keeps only the last `--js-flags` switch, so every V8 flag must
    share one. Qt WebEngine strips the quotes and passes the value on whole.
    """
    value = " ".join(v8_flags)
    if len(v8_flags) > 1:
        return f'{JS_FLAGS_PREFIX}"{value}"'
    return JS_FLAGS_PREFIX + value


def update_chromium_flag(
    flag: str,
    enabled: bool,
    environment: MutableMapping[str, str] = environ,
) -> None:
    """Add or remove one exact Chromium flag without disturbing other flags."""
    current_flags = environment.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    if not isinstance(current_flags, str):
        current_flags = ""
    flags = split_chromium_flags(current_flags)
    matching_indexes = [
        index for index, value in enumerate(flags) if value == flag
    ]

    if enabled:
        if matching_indexes:
            first_index = matching_indexes[0]
            flags = [
                value
                for index, value in enumerate(flags)
                if value != flag or index == first_index
            ]
        else:
            flags.append(flag)
    else:
        flags = [value for value in flags if value != flag]

    environment["QTWEBENGINE_CHROMIUM_FLAGS"] = " ".join(flags)


LEGACY_TEMP_DIR = "/tmp"


def _is_writable_dir(path: str) -> bool:
    return os.path.isdir(path) and os.access(path, os.W_OK | os.X_OK)


def flatpak_shared_temp_dir(
    server_name: str,
    environment: Mapping[str, str] = environ,
    *,
    path_exists: Callable[[str], bool] = os.path.exists,
    is_writable_dir: Callable[[str], bool] = _is_writable_dir,
) -> str | None:
    """Return the Flatpak directory to use as TMPDIR, or None to keep it.

    The sandbox has a private /tmp. Qt WebEngine saves an image dragged out of
    the page in a QTemporaryDir and offers that local path to the drop target,
    which then gets a file that does not exist outside the sandbox (#522).
    Flatpak shares $XDG_RUNTIME_DIR/app/$FLATPAK_ID with the host under the
    same path, so using it as the temporary directory makes the dragged file
    reachable without any extra filesystem permission.
    """
    app_id = environment.get("FLATPAK_ID")
    runtime_dir = environment.get("XDG_RUNTIME_DIR")
    if not app_id or not runtime_dir or environment.get("TMPDIR"):
        return None

    # QLocalServer keeps the single-instance socket in the temporary
    # directory. An instance started before this change still listens in the
    # private /tmp: keep that location until it exits, so this launch finds
    # it instead of starting a second instance on the same profile.
    if path_exists(os.path.join(LEGACY_TEMP_DIR, server_name)):
        return None

    candidate = os.path.join(runtime_dir, "app", app_id)
    return candidate if is_writable_dir(candidate) else None


class SetupManager:
    """Gerencia as configurações de ambiente para o aplicativo."""

    _is_flatpak = QFileInfo(__file__).absolutePath().startswith('/app/')
    _qt_platform_xcb = "xcb"  # Valor padrão: X11
    # Decided once at startup: on Linux screen capture must come with the EGL
    # platform set by _enable_screen_sharing(), which only applies at start.
    screen_sharing = False
    # Whether this start runs WebEngine without GPU because of screen sharing.
    screen_sharing_software_rendering = False

    @staticmethod
    def apply():
        """
        Aplica configurações de ambiente antes da inicialização do Qt / QtWebEngine.
        Deve ser chamado o mais cedo possível.
        """

        # --------------------------------------------------
        # Plataforma gráfica
        # --------------------------------------------------
        if not SetupManager._is_flatpak:
            platform = SetupManager.get_qt_platform()
            if platform:
                environ["QT_QPA_PLATFORM"] = platform

        # --------------------------------------------------
        # Escalonamento de tela
        # --------------------------------------------------
        scale_factor = AppearanceSettings().scale / 100
        environ["QT_SCALE_FACTOR"] = f"{scale_factor:.2f}"
        environ["QT_AUTO_SCREEN_SCALE_FACTOR"] = "1"

        # --------------------------------------------------
        # Dicionários (spellcheck)
        # --------------------------------------------------
        previous_dictionary_path = environ.get("QTWEBENGINE_DICTIONARIES_PATH")
        packaging = EnvironmentManager.identify_packaging()
        default_dictionary_path = PathManager.get_default_path(packaging)
        if DictionaryStore.is_complete_dictionary_catalog(default_dictionary_path):
            environ["QTWEBENGINE_DICTIONARIES_PATH"] = default_dictionary_path
        else:
            legacy_paths = PathManager.get_paths(packaging) or {}
            preparation = DictionaryStore.prepare(
                (
                    previous_dictionary_path,
                    default_dictionary_path,
                    legacy_paths.get("path"),
                )
            )
            if preparation.path:
                environ["QTWEBENGINE_DICTIONARIES_PATH"] = preparation.path
            else:
                environ.pop("QTWEBENGINE_DICTIONARIES_PATH", None)

        # --------------------------------------------------
        # Flags do Chromium (Qt WebEngine)
        # --------------------------------------------------
        existing_flags = environ.get(
            ORIGINAL_CHROMIUM_FLAGS_MARKER,
            environ.get("QTWEBENGINE_CHROMIUM_FLAGS", ""),
        )
        settings_flags = SettingsManager.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
        if not isinstance(existing_flags, str):
            existing_flags = ""
        if not isinstance(settings_flags, str):
            settings_flags = ""
        environ[ORIGINAL_CHROMIUM_FLAGS_MARKER] = existing_flags

        flags = []

        def add_flag(flag: str):
            if flag not in flags:
                flags.append(flag)

        if existing_flags:
            flags.extend(split_chromium_flags(existing_flags))

        if settings_flags:
            flags.extend(split_chromium_flags(settings_flags))

        # Only one --js-flags switch reaches V8: collect the V8 flags of the
        # user's switches (user's first) and emit a single switch below.
        v8_flags: list[str] = []

        def add_v8_flag(flag: str):
            if flag not in v8_flags:
                v8_flags.append(flag)

        for flag in flags:
            if flag.startswith(JS_FLAGS_PREFIX):
                for v8_flag in v8_flags_of(flag):
                    add_v8_flag(v8_flag)
        flags = [f for f in flags if not f.startswith(JS_FLAGS_PREFIX)]

        # --------------------------------------------------
        # Workarounds (Input Lag)
        # --------------------------------------------------
        if (
            SettingsManager.get("performance/force_gbm", False)
            and SetupManager._is_wayland_session()
        ):
            environ["QTWEBENGINE_FORCE_USE_GBM"] = "1"

        if SettingsManager.get("performance/disable_accessibility", False):
            environ["QT_LINUX_ACCESSIBILITY_ALWAYS_ON"] = "0"
            environ["QT_ACCESSIBILITY"] = "0"

        SetupManager.screen_sharing = SetupManager._enable_screen_sharing()

        # --------------------------------------------------
        # GPU / Renderização
        # --------------------------------------------------
        if SettingsManager.get("performance/disable_gpu", False):
            add_flag(DISABLE_GPU_FLAG)

        if (
            SetupManager.screen_sharing_software_rendering
            and DISABLE_GPU_FLAG not in flags
        ):
            add_flag(DISABLE_GPU_FLAG)

        if SettingsManager.get("performance/auto_gpu_workaround", True):
            has_render_node_override = any(
                flag.startswith("--render-node-override") for flag in flags
            )
            selected_render_node = preferred_render_node()
            if selected_render_node and not has_render_node_override:
                add_flag(f"--render-node-override={selected_render_node}")
            elif has_headless_secondary_gpu():
                add_flag("--disable-gpu-compositing")

        if SettingsManager.get("performance/in_process_gpu", False):
            add_flag("--in-process-gpu")

        if SettingsManager.get("performance/disable_gpu_vsync", False):
            add_flag("--disable-gpu-vsync")

        if SettingsManager.get("performance/software_rendering", False):
            environ["QT_OPENGL"] = "software"
            add_flag("--disable-gpu")

        # --------------------------------------------------
        # Processos
        # --------------------------------------------------
        if SettingsManager.get("performance/single_process", False):
            add_flag("--single-process")

        if SettingsManager.get("performance/process_per_site", True):
            add_flag("--process-per-site")

        # --------------------------------------------------
        # Memória JavaScript
        # --------------------------------------------------
        js_mem = PerformanceSettings().js_memory_limit_mb
        if js_mem:
            add_v8_flag(f"--max-old-space-size={js_mem}")

        if SettingsManager.get("performance/js_predictable_gc_schedule", False):
            add_v8_flag("--predictable-gc-schedule")
            add_flag("--disable-gpu")

        if v8_flags:
            add_flag(js_flags_switch(v8_flags))

        # --------------------------------------------------
        # Background / timers
        # --------------------------------------------------
        if not SettingsManager.get("web/background_throttling", True):
            add_flag("--disable-background-timer-throttling")
            add_flag("--disable-renderer-backgrounding")

        # --------------------------------------------------
        # Pinch to zoom
        # --------------------------------------------------
        if SettingsManager.get("web/disable_pinch", False):
            add_flag("--disable-pinch")

        # --------------------------------------------------
        # Flags obrigatórias
        # --------------------------------------------------
        add_flag("--disable-features=FFmpegAllowLists")

        # --------------------------------------------------
        # Remoção de conflitos
        # --------------------------------------------------
        flags = [f for f in flags if not f.startswith("--ozone-platform")]

        environ["QTWEBENGINE_CHROMIUM_FLAGS"] = " ".join(flags)
        performance_settings = PerformanceSettings()
        update_chromium_flag(
            GPU_MEMORY_BUFFER_VIDEO_FRAMES_FLAG,
            performance_settings.get_boolean_setting(
                "disable_gpu_memory_buffer_video_frames"
            ),
        )
        update_chromium_flag(
            ZERO_COPY_FLAG,
            performance_settings.get_boolean_setting("disable_zero_copy"),
        )
        update_chromium_flag(
            SOFTWARE_VIDEO_DECODING_FLAG,
            performance_settings.get_boolean_setting(
                "software_video_decoding"
            ),
        )
        update_chromium_flag(
            STRICT_PROXY_WEBRTC_FLAG,
            ProxyManager.strict_isolation_active(),
        )

    @staticmethod
    def apply_flatpak_temp_dir(server_name: str) -> None:
        """Choose a temporary directory the host can also read in Flatpak.

        Call it before SingleApplication and Qt WebEngine exist: both resolve
        the temporary directory when they first need it.
        """
        shared_temp_dir = flatpak_shared_temp_dir(server_name)
        if shared_temp_dir:
            environ["TMPDIR"] = shared_temp_dir

    @staticmethod
    def _enable_screen_sharing() -> bool:
        """Return whether this session turns on screen capture in calls."""
        for name in SCREEN_SHARING_OVERRIDES:
            previous = environ.pop(f"{SCREEN_SHARING_MARKER_PREFIX}{name}", None)
            if previous is None:
                continue
            if previous:
                environ[name] = previous
            else:
                environ.pop(name, None)
        SetupManager.screen_sharing_software_rendering = False
        # The Screen sharing permissions also decide, once per start, whether
        # capture exists at all: off means calls cannot share the screen.
        if not PermissionSettings.screen_sharing_enabled():
            return False
        if IS_WINDOWS or IS_MAC:
            return True
        if not SetupManager._qt_platform_is_wayland():
            return False
        # With screen capture on and the default or Wayland EGL platform,
        # ending a call in WhatsApp's separate call window made memory run
        # away; a surfaceless default display avoided it (#848). Sessions can
        # carry EGL_PLATFORM=wayland without the user choosing it, so any
        # other value is replaced.
        SetupManager._override_for_screen_sharing(
            "EGL_PLATFORM", SCREEN_SHARING_EGL_PLATFORM)
        # Qt runs on Wayland here, so WebRTC must see a Wayland session too
        # (DesktopCapturer::IsRunningUnderWayland reads these two variables).
        SetupManager._override_for_screen_sharing("XDG_SESSION_TYPE", "wayland")
        if not environ.get("WAYLAND_DISPLAY"):
            SetupManager._override_for_screen_sharing(
                "WAYLAND_DISPLAY", DEFAULT_WAYLAND_DISPLAY)
        SetupManager.screen_sharing_software_rendering = True
        return True

    @staticmethod
    def _override_for_screen_sharing(name: str, value: str) -> None:
        """Set one variable and remember the value it replaced, if different."""
        current = environ.get(name)
        if current != value:
            environ[f"{SCREEN_SHARING_MARKER_PREFIX}{name}"] = current or ""
            environ[name] = value

    @staticmethod
    def _qt_platform_is_wayland() -> bool:
        """Return whether Qt will start on Wayland, as far as the environment says."""
        platform = environ.get("QT_QPA_PLATFORM", "")
        if platform:
            return platform.split(";")[0].strip().startswith("wayland")
        return bool(environ.get("WAYLAND_DISPLAY"))

    @staticmethod
    def _is_wayland_session() -> bool:
        """Return whether the desktop session is Wayland, even if Qt uses XWayland."""
        return (
            bool(environ.get("WAYLAND_DISPLAY"))
            or environ.get("XDG_SESSION_TYPE", "").lower() == "wayland"
            or SetupManager._qt_platform_is_wayland()
        )

    @staticmethod
    def apply_qt_scale_factor_rounding_policy():
        """Deve ser aplicado após a criação da instância do app"""
        environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "RoundPreferFloor"

    @staticmethod
    def get_argv():
        """
        Mantido apenas por compatibilidade.
        Preferencialmente, use apenas variáveis de ambiente.
        """
        return []

    @staticmethod
    def get_qt_platform():
        # On Windows and macOS, let Qt automatically pick the platform plugin
        if IS_WINDOWS or IS_MAC:
            return None

        if "QT_QPA_PLATFORM" in environ:
            return None

        import sys
        if "--wayland" in sys.argv:
            return "wayland"

        backend = SystemSettings().display_backend
        if backend == DisplayBackend.WAYLAND:
            return "wayland"
        if backend == DisplayBackend.XCB:
            return SetupManager._qt_platform_xcb

        session_type = environ.get("XDG_SESSION_TYPE", "").lower()
        if session_type == "wayland":
            return "wayland"

        return SetupManager._qt_platform_xcb
