"""Regression tests for the experimental screen sharing option (#848)."""

import os
import unittest
from unittest.mock import PropertyMock, patch

from PyQt6 import sip
from PyQt6.QtWebEngineCore import QWebEngineSettings

from qt_test_case import QtTestCase
from zapzap.core.config.dictionary_store import (
    DictionaryStore,
    DictionaryStorePreparation,
)
from zapzap.core.config.settings.performance import PerformanceSettings
from zapzap.core.config.settings.permissions import PermissionSettings
from zapzap.core.config.settings_manager import SettingsManager
from zapzap.core.diagnostics import crash_handler
from zapzap.core.environment.setup_manager import SetupManager
from zapzap.features.accounts.domain.user import User
from zapzap.features.browser.web.web_view import WebView


WAYLAND_SESSION = {"XDG_SESSION_TYPE": "wayland", "WAYLAND_DISPLAY": "wayland-0"}
X11_SESSION = {"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"}


def start_session(screen_sharing, environment=WAYLAND_SESSION, platform="linux"):
    """Run the startup setup; return the decision, EGL_PLATFORM and the environment."""
    with (
        patch.dict(os.environ, environment, clear=True),
        patch.object(
            DictionaryStore,
            "prepare",
            return_value=DictionaryStorePreparation("/tmp/dictionaries"),
        ),
        patch(
            "zapzap.core.environment.setup_manager.preferred_render_node",
            return_value=None,
        ),
        patch(
            "zapzap.core.environment.setup_manager.has_headless_secondary_gpu",
            return_value=False,
        ),
        patch(
            "zapzap.core.environment.setup_manager.IS_WINDOWS",
            platform == "windows",
        ),
        patch("zapzap.core.environment.setup_manager.IS_MAC", platform == "mac"),
        patch.object(
            SettingsManager,
            "get",
            side_effect=lambda key, default=None: default,
        ),
        patch.object(
            PerformanceSettings,
            "js_memory_limit_mb",
            new_callable=PropertyMock,
            return_value=0,
        ),
        patch.object(
            PerformanceSettings,
            "get_boolean_setting",
            return_value=False,
        ),
        patch.object(
            PermissionSettings,
            "screen_sharing_enabled",
            return_value=screen_sharing,
        ),
    ):
        SetupManager.apply()
        return (
            SetupManager.screen_sharing,
            os.environ.get("EGL_PLATFORM"),
            dict(os.environ),
        )


def chromium_flags(environment):
    return environment.get("QTWEBENGINE_CHROMIUM_FLAGS", "").split()


class ScreenSharingStartupTests(unittest.TestCase):

    def tearDown(self):
        SetupManager.screen_sharing = False
        SetupManager.screen_sharing_software_rendering = False

    def test_option_off_keeps_capture_and_egl_platform_untouched(self):
        self.assertEqual(start_session(False)[:2], (False, None))

    def test_option_on_wayland_turns_on_capture_with_surfaceless_egl(self):
        self.assertEqual(start_session(True)[:2], (True, "surfaceless"))

    def test_surfaceless_set_by_the_user_is_kept_and_turns_on_capture(self):
        decision, egl, environment = start_session(
            True, {**WAYLAND_SESSION, "EGL_PLATFORM": "surfaceless"}
        )
        self.assertEqual((decision, egl), (True, "surfaceless"))

        # Not marked as ZapZap's own, so turning the option off keeps it.
        self.assertEqual(start_session(False, environment)[:2], (False, "surfaceless"))

    def test_another_egl_platform_is_replaced_and_comes_back_without_the_option(self):
        decision, egl, inherited = start_session(
            True, {**WAYLAND_SESSION, "EGL_PLATFORM": "wayland"}
        )
        self.assertEqual((decision, egl), (True, "surfaceless"))

        # An in-app restart inherits the replacement and the value it replaced.
        self.assertEqual(start_session(True, inherited)[:2], (True, "surfaceless"))
        self.assertEqual(start_session(False, inherited)[:2], (False, "wayland"))

    def test_x11_session_keeps_capture_and_egl_platform_untouched(self):
        self.assertEqual(start_session(True, X11_SESSION)[:2], (False, None))

    def test_restart_after_turning_the_option_off_drops_zapzaps_egl_platform(self):
        _decision, _egl, inherited = start_session(True)

        # An in-app restart starts the new process with this environment.
        self.assertEqual(start_session(True, inherited)[:2], (True, "surfaceless"))
        self.assertEqual(start_session(False, inherited)[:2], (False, None))

    def test_option_on_wayland_tells_webrtc_it_runs_on_wayland(self):
        # `flatpak build` drops XDG_SESSION_TYPE: WebRTC then tried X11 and
        # Qt logged "Screen capturing is not available".
        _decision, _egl, environment = start_session(
            True, {"QT_QPA_PLATFORM": "wayland"}
        )
        self.assertEqual(environment.get("XDG_SESSION_TYPE"), "wayland")
        self.assertEqual(environment.get("WAYLAND_DISPLAY"), "wayland-0")

        # Without the option, an in-app restart gives the session back.
        environment = start_session(False, environment)[2]
        self.assertNotIn("XDG_SESSION_TYPE", environment)
        self.assertNotIn("WAYLAND_DISPLAY", environment)

    def test_existing_wayland_session_variables_are_kept(self):
        environment = start_session(
            True, {**WAYLAND_SESSION, "WAYLAND_DISPLAY": "wayland-1"}
        )[2]
        self.assertEqual(environment.get("WAYLAND_DISPLAY"), "wayland-1")
        self.assertNotIn("ZAPZAP_PREVIOUS_WAYLAND_DISPLAY", environment)
        self.assertNotIn("ZAPZAP_PREVIOUS_XDG_SESSION_TYPE", environment)

    def test_option_off_keeps_session_variables_untouched(self):
        environment = start_session(False, {"QT_QPA_PLATFORM": "wayland"})[2]
        self.assertNotIn("XDG_SESSION_TYPE", environment)

    def test_option_on_windows_and_macos_needs_no_egl_platform(self):
        for platform in ("windows", "mac"):
            with self.subTest(platform=platform):
                self.assertEqual(
                    start_session(True, {}, platform=platform)[:2], (True, None)
                )

    def test_option_on_wayland_turns_gpu_acceleration_off(self):
        # Surfaceless EGL left the page blank on Intel + NVIDIA with HDMI;
        # software rendering kept the page and sharing working there.
        environment = start_session(True)[2]
        self.assertIn("--disable-gpu", chromium_flags(environment))
        self.assertTrue(SetupManager.screen_sharing_software_rendering)

    def test_option_off_keeps_gpu_acceleration(self):
        environment = start_session(False)[2]
        self.assertNotIn("--disable-gpu", chromium_flags(environment))
        self.assertFalse(SetupManager.screen_sharing_software_rendering)

    def test_restart_without_the_option_gives_the_gpu_back(self):
        inherited = start_session(True)[2]
        self.assertIn("--disable-gpu", chromium_flags(inherited))

        again = start_session(True, inherited)[2]
        self.assertEqual(chromium_flags(again).count("--disable-gpu"), 1)

        environment = start_session(False, inherited)[2]
        self.assertNotIn("--disable-gpu", chromium_flags(environment))
        self.assertNotIn("ZAPZAP_SCREEN_SHARING_DISABLED_GPU", environment)

    def test_disable_gpu_chosen_by_the_user_is_kept(self):
        environment = start_session(
            True,
            {**WAYLAND_SESSION, "QTWEBENGINE_CHROMIUM_FLAGS": "--disable-gpu"},
        )[2]
        self.assertNotIn("ZAPZAP_SCREEN_SHARING_DISABLED_GPU", environment)
        environment = start_session(False, environment)[2]
        self.assertIn("--disable-gpu", chromium_flags(environment))

    def test_gpu_stays_on_for_x11_windows_and_macos(self):
        cases = (
            ("x11", X11_SESSION, "linux"),
            ("windows", {}, "windows"),
            ("mac", {}, "mac"),
        )
        for name, environment, platform in cases:
            with self.subTest(name):
                environment = start_session(True, environment, platform)[2]
                self.assertNotIn("--disable-gpu", chromium_flags(environment))


class ScreenSharingPermissionTests(unittest.TestCase):
    """Screen sharing follows the two Screen sharing permissions."""

    def setUp(self):
        self.store = {}
        patches = (
            patch.object(SettingsManager, "get", side_effect=self._get),
            patch.object(SettingsManager, "set", side_effect=self.store.__setitem__),
            patch.object(SettingsManager, "contains", side_effect=self.store.__contains__),
            patch.object(SettingsManager, "remove", side_effect=lambda key: self.store.pop(key, None)),
        )
        for item in patches:
            item.start()
            self.addCleanup(item.stop)

    def _get(self, key, default=None):
        return self.store.get(key, default)

    RESET = {"permissions/screen_sharing_reset": True}

    def test_off_until_one_screen_permission_is_allowed(self):
        self.assertFalse(PermissionSettings.screen_sharing_enabled())
        for permission_id in ("screen_contents", "screen_contents_audio"):
            with self.subTest(permission_id=permission_id):
                self.store.clear()
                self.store.update(self.RESET)
                PermissionSettings.set_auto_grant(permission_id, True)
                self.assertTrue(PermissionSettings.screen_sharing_enabled())

    def test_permissions_inherited_from_7_5_1_are_turned_off_once(self):
        # "Allow all" used to turn these on while capture stayed off; since
        # they now force a surfaceless EGL at startup, they are reset once.
        self.store["permissions/auto_grant/screen_contents"] = True
        self.store["permissions/auto_grant/screen_contents_audio"] = True
        self.store["permissions/auto_grant/camera"] = True

        self.assertFalse(PermissionSettings.screen_sharing_enabled())
        self.assertEqual(
            self.store,
            {
                "permissions/auto_grant/screen_contents": False,
                "permissions/auto_grant/screen_contents_audio": False,
                "permissions/auto_grant/camera": True,
                **self.RESET,
            },
        )

        # A later explicit choice is kept.
        PermissionSettings.set_auto_grant("screen_contents", True)
        self.assertTrue(PermissionSettings.screen_sharing_enabled())
        self.assertTrue(PermissionSettings.screen_sharing_enabled())

    def test_old_performance_switch_on_allows_both_permissions(self):
        self.store["performance/screen_sharing"] = True

        self.assertTrue(PermissionSettings.screen_sharing_enabled())
        self.assertEqual(
            self.store,
            {
                "permissions/auto_grant/screen_contents": True,
                "permissions/auto_grant/screen_contents_audio": True,
                **self.RESET,
            },
        )

    def test_old_performance_switch_off_turns_sharing_off(self):
        self.store["performance/screen_sharing"] = False
        self.store["permissions/auto_grant/screen_contents"] = True

        self.assertFalse(PermissionSettings.screen_sharing_enabled())
        self.assertEqual(
            self.store,
            {
                "permissions/auto_grant/screen_contents": False,
                "permissions/auto_grant/screen_contents_audio": False,
                **self.RESET,
            },
        )


class ScreenCaptureProfileTests(QtTestCase):

    def tearDown(self):
        SetupManager.screen_sharing = False

    def profile_attribute(self, user_id):
        view = WebView(User(id=user_id, name="Screen capture", enable=False), 0)
        self.addCleanup(lambda: sip.delete(view))
        view._configure_profile()
        self.addCleanup(crash_handler.unregister_profile, view.profile)
        return view.profile.settings().testAttribute(
            QWebEngineSettings.WebAttribute.ScreenCaptureEnabled
        )

    def test_account_profile_follows_the_startup_decision(self):
        SetupManager.screen_sharing = True
        self.assertTrue(self.profile_attribute("screen-capture-on"))

        SetupManager.screen_sharing = False
        self.assertFalse(self.profile_attribute("screen-capture-off"))


if __name__ == "__main__":
    unittest.main()
