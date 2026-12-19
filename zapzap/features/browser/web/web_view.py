import shutil
import weakref
import logging
import json
import time

from PyQt6.QtWebChannel import QWebChannel
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import QWebEngineLoadingInfo, QWebEngineProfile, QWebEngineSettings, QWebEnginePage, QWebEngineScript
from PyQt6.QtCore import QUrl, pyqtSignal, QTimer, QEvent, Qt, QObject, pyqtSlot, QRect
from PyQt6.QtNetwork import QNetworkProxy
from PyQt6.QtWidgets import QApplication, QWidget
from PyQt6.QtGui import QAction, QDragEnterEvent, QKeySequence

from zapzap.core.theme.theme_manager import ThemeManager
from zapzap.core.config.settings.appearance import AppearanceSettings
from zapzap.assets.icons.system_icon import SystemIcon
from zapzap.core.config.settings.downloads import (
    DownloadSettings, PDFClickBehavior, download_settings_events,
)
from zapzap.core.environment.setup_manager import SetupManager
from zapzap.features.browser.web.page_controller import PageController
from zapzap.features.browser.web.page_scripts import (
    InjectionPoint,
    install_script,
    install_web_channel,
    read_script,
    remove_scripts,
)
from zapzap.features.browser.web.portal_file_drop import PortalFileDrop
from zapzap.features.browser.web.popup_window import InternalWebPopup
from zapzap.features.browser.web.renderer_crash_backoff import RendererCrashBackoff
from zapzap.features.accounts.domain.user import (
    MAX_ZOOM_FACTOR,
    MIN_ZOOM_FACTOR,
    User,
    apply_zoom_factor,
)
from zapzap import __user_agent__, __whatsapp_url__
from zapzap.features.notifications.notification_service import NotificationService
from zapzap.features.dictionaries.dictionaries_manager import DictionariesManager
from zapzap.features.dictionaries.spellcheck_language_picker import (
    open_spellcheck_language_picker,
)
from zapzap.features.downloads.download_manager import DownloadManager
from zapzap.features.browser.web.clipboard_table import calc_table_as_plain_text
from zapzap.features.browser.web.clipboard_image import (
    clipboard_image,
    image_paste_script,
)
from zapzap.core.config.settings_manager import SettingsManager
from zapzap.core.config.settings.system import SystemSettings
from zapzap.core.config.settings.performance import (
    PerformanceSettings,
    apply_http_cache_size,
    apply_http_cache_type,
    apply_persistent_cookies_policy,
)
from zapzap.core.diagnostics import crash_handler  # instância global
from zapzap.core.diagnostics.webengine_probe import diagnostic_mode, probe


_EVENT_MODE = diagnostic_mode()
_PASTE_KEYS = frozenset(
    (Qt.Key.Key_V, Qt.Key.Key_Insert, Qt.Key.Key_F18, Qt.Key.Key_Paste)
)

from gettext import gettext as _


logger = logging.getLogger(__name__)


class WebView(QWebEngineView):
    integrated_selector_requested = pyqtSignal(object)
    update_button_signal = pyqtSignal(int, int)  # Sinal para atualizar botões

    QWEBENGINE_CACHE_TYPES = {
        "MemoryHttpCache": QWebEngineProfile.HttpCacheType.MemoryHttpCache,
        "DiskHttpCache": QWebEngineProfile.HttpCacheType.DiskHttpCache,
        "NoCache": QWebEngineProfile.HttpCacheType.NoCache
    }

    USER_AGENTS = {
        "Default": __user_agent__,
        "Windows Chrome": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Windows Firefox": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
        "Windows Edge": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0",
        "Mac Safari": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2.1 Safari/605.1.15",
        "Mac Chrome": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Linux Firefox": "Mozilla/5.0 (X11; Linux x86_64; rv:121.0) Gecko/20100101 Firefox/121.0",
        "Linux Chrome": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    RESIZABLE_CHAT_LIST_SCRIPT_NAME = "zapzap_resizable_chat_list"
    UNREADABLE_DROP_NOTICE_MS = 6000
    # Chromium gives up after restarting a request too often: when a proxy
    # keeps refusing the credentials and, per its source, after repeated
    # certificate errors. Reloading cannot help either way.
    ERR_TOO_MANY_RETRIES = -375
    PROXY_CREDENTIALS_NOTICE_MS = 10000

    def __init__(self, user: User = None, page_index=None, parent=None):
        super().__init__(parent)
        probe.watch(self, "view")
        self.user = user
        self.page_index = page_index
        self.profile = None  # Inicializa o perfil como None
        self._gesture_filter_installed = False
        self.whatsapp_page = None
        self._popup_windows = set()

        self._cache_path = None
        self._storage_path = None

        self.notifications = NotificationService()
        self._devtools_view = None
        self._notification_sound_suppressed = False
        self._notification_sound_script = None
        self._devtools_page = None

        self._last_tmp_file = None
        self._shutting_down = False

        self._portal_file_drop = PortalFileDrop()
        self._unreadable_drop_notice_shown_at = None

        self._web_channel_bridge = None
        self._integrated_selector_enabled = AppearanceSettings().integrated_account_selector_enabled
        self._integrated_other_unread = False

        # In-memory only: last directory chosen with Save As for this
        # conversation. Never persisted.
        self.last_download_directory = None
        download_settings_events.clear_save_as_directories.connect(
            self.clear_download_directory
        )
        download_settings_events.pdf_click_behavior_changed.connect(
            self._apply_pdf_click_behavior
        )

        self._reload_timer = QTimer(self)
        self._reload_timer.setSingleShot(True)
        self._reload_timer.timeout.connect(self.load_page)

        self._render_crash_reload_timer = QTimer(self)
        self._render_crash_reload_timer.setSingleShot(True)
        self._render_crash_reload_timer.timeout.connect(self.load_page)
        probe.watch(self._reload_timer, "reload-timer", self)
        probe.watch(self._render_crash_reload_timer, "renderer-reload-timer", self)

        # First load of an account started together with others; see
        # _StartupLoadPacer. Showing the view loads it at once.
        self._initial_load_timer = QTimer(self)
        self._initial_load_timer.setSingleShot(True)
        self._initial_load_timer.timeout.connect(self.load_page)
        self._render_crash_backoff = RendererCrashBackoff()

        self._signals_configured = False

        if user.enable:
            self._initialize()

    def _save_zoom_factor(self):
        try:
            if self.user and not self.isHidden():
                self.user.zoomFactor = self.zoomFactor()
        except RuntimeError:
            pass

    def _initialize(self):
        """Configuração inicial."""
        self._configure_signals()
        self._configure_profile()

        self._setup_page()

        # Native gestures, Escape and Paste are delivered directly to the
        # internal WebEngine render widget. One application-level filter,
        # shared by every account, routes them to the owning view.
        if not self._gesture_filter_installed:
            _WEB_INPUT_FILTER.register(self)
            self._gesture_filter_installed = True

    def _configure_signals(self):
        """Configura os sinais para eventos."""
        if self._signals_configured:
            return
        self.titleChanged.connect(self._on_title_changed)
        self.loadFinished.connect(self._on_load_finished)
        ThemeManager.instance().theme_changed.connect(self.apply_theme)
        self._signals_configured = True

    def _configure_profile(self):
        """Configura o perfil do QWebEngine."""
        self.profile = QWebEngineProfile(str(self.user.id), self)
        probe.watch(self.profile, "profile", self)

        self._cache_path = self.profile.cachePath()
        self._storage_path = self.profile.persistentStoragePath()

        selected_ua_name = SettingsManager.get(
            f"{self.user.id}/user_agent", "Default")
        ua_string = self.USER_AGENTS.get(
            selected_ua_name, self.USER_AGENTS["Default"])
        self.profile.setHttpUserAgent(ua_string)

        self.profile.downloadRequested.connect(
            lambda download: DownloadManager.on_downloadRequested(
                download,
                self
            )
        )
        self.profile.setNotificationPresenter(
            lambda notification: self.notifications.notify(self, notification)
        )
        self.profile.settings().setAttribute(
            QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, SettingsManager.get("web/scroll_animator", False))
        self._apply_pdf_click_behavior()

        self.configure_spellcheck()

        apply_http_cache_size(
            self.profile,
            PerformanceSettings().cache_size_max,
        )
        performance_settings = PerformanceSettings()
        apply_http_cache_type(
            self.profile,
            performance_settings.cache_type,
            self.QWEBENGINE_CACHE_TYPES,
        )
        cookie_policies = {
            False: QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies,
            True: QWebEngineProfile.PersistentCookiesPolicy.AllowPersistentCookies,
        }
        apply_persistent_cookies_policy(
            self.profile,
            performance_settings.get_boolean_setting("persistent_cookies"),
            cookie_policies,
        )

        self._install_ctrl_arrow_visual_navigation_fix()

        # Instala o handler de crash específico para este WebView
        crash_handler.register_profile(self.profile)
        self._inject_webrtc_shield()
        self._inject_notification_sound_guard()

    def _inject_notification_sound_guard(self):
        """Register the script that can silence WhatsApp's message tone.

        The initial state is baked into the source so that every new document,
        including reloads, starts with the current Do Not Disturb decision.
        """
        try:
            js_code = read_script("notification_sound_guard.js")
        except OSError as e:
            logger.warning("Could not load notification_sound_guard.js: %s", e)
            return

        initial = "true" if self._notification_sound_suppressed else "false"
        self._notification_sound_script = install_script(
            self.profile,
            "zapzap_notification_sound_guard",
            f"window.__zapzapNotificationSoundInitial = {initial};\n{js_code}",
            injection_point=InjectionPoint.DocumentCreation,
        )

    def set_notification_sound_suppressed(self, suppressed: bool) -> None:
        """Silence or restore the message tone of this account's page."""
        suppressed = bool(suppressed)
        if suppressed == self._notification_sound_suppressed:
            return
        self._notification_sound_suppressed = suppressed
        self._inject_notification_sound_guard()
        if self.whatsapp_page is not None:
            self.whatsapp_page.set_notification_sound_suppressed(suppressed)

    def _apply_pdf_click_behavior(self):
        """Enable PDF plugin for previews or download PDF navigations."""
        if self.profile is None:
            return
        preview = DownloadSettings().pdf_click_behavior == PDFClickBehavior.PREVIEW
        settings = self.profile.settings()
        # Qt WebEngine needs PluginsEnabled as well as PdfViewerEnabled.
        settings.setAttribute(
            QWebEngineSettings.WebAttribute.PluginsEnabled, preview
        )
        pdf_viewer_attr = getattr(
            QWebEngineSettings.WebAttribute, "PdfViewerEnabled", None
        )
        if pdf_viewer_attr is not None:
            settings.setAttribute(pdf_viewer_attr, preview)
        if getattr(self, "whatsapp_page", None) is not None and not getattr(
            self, "_shutting_down", False
        ):
            # Browser settings do not control WhatsApp Web's own PDF overlay.
            mode = json.dumps(DownloadSettings().pdf_click_behavior)
            self.whatsapp_page.runJavaScript(
                "window.__zapzapPdfClicks?.setMode(" + mode + ")"
            )

    def _install_pdf_click_controller(self):
        """Install a document-click handler inside WhatsApp's page world."""
        try:
            mode = json.dumps(DownloadSettings().pdf_click_behavior)
            install_script(
                self.profile,
                "zapzap_pdf_click_controller",
                read_script(
                    "pdf_click_controller.js",
                    {"__ZAPZAP_PDF_CLICK_MODE__": mode},
                ),
            )
        except Exception:
            logger.exception("Failed to install PDF document click handler")

    def _install_ctrl_arrow_visual_navigation_fix(self):
        if SettingsManager.get("web/ctrl_arrow_visual_navigation_fix", True):
            self._install_optional_script(
                "ctrl_arrow_visual_navigation_fix",
                "ctrl_arrow_visual_navigation_fix.js",
            )

    def _inject_webrtc_shield(self):
        """Inject the legacy page-level WebRTC candidate obfuscation shim.

        Network isolation for explicit proxies is handled before WebEngine
        starts through Chromium's native IP handling policy.
        """
        if SettingsManager.get("privacy/webrtc_shield", False):
            self._install_optional_script("webrtc_shield", "webrtc_shield.js")

    def _install_optional_script(self, name, file_name):
        """Register a small fix that must also run in sub-frames."""
        try:
            install_script(
                self.profile,
                name,
                read_script(file_name),
                injection_point=InjectionPoint.DocumentCreation,
                runs_on_subframes=True,
            )
        except Exception:
            logger.exception("Error injecting %s", name)

    def _inject_web_theme_controller(self):
        """Injects the ZapZap WAWeb Theme Controller and its QWebChannel support."""
        try:
            self._setup_web_channel()
            install_web_channel(self.profile)
            install_script(
                self.profile,
                "zapzap_web_theme_controller",
                read_script("theme_controller.js", {
                    "{quick_accounts_visible}": json.dumps(self._integrated_selector_enabled),
                    "{quick_accounts_icon}": SystemIcon.SVG_ICONS["view_grid"].format(fill_color="currentColor"),
                    "{selector_label}": json.dumps(_("Account selector")),
                    "{selector_activity_label}": json.dumps(_("Notifications")),
                    "{current_color_scheme}": (
                        ThemeManager.get_current_color_scheme().name.lower()
                    ),
                }),
            )
        except Exception:
            logger.exception(
                "Failed to install the web theme controller; using ForceDarkMode"
            )
            if self.whatsapp_page:
                try:
                    self.whatsapp_page.fall_back_to_force_dark_mode()
                except Exception:
                    logger.exception(
                        "Failed to activate the web theme fallback; continuing "
                        "with the page default"
                    )

    def _setup_web_channel(self) -> None:
        class ZapZapBridge(QObject):
            @pyqtSlot()
            def on_theme_controller_injection_success(self):
                self._webview.apply_theme(
                    ThemeManager.get_current_theme(),
                    ThemeManager.get_current_color_scheme()
                )

            @pyqtSlot(str, bool)
            def on_waweb_theme_changed(self, new_theme_value: str, system_theme_mode: bool):
                # Redundant protection against theme changes fired from the WhatsApp Web settings.
                # Force WAWeb to always use the theme from the ZapZap settings.
                self._webview.apply_theme(
                    ThemeManager.get_current_theme(),
                    ThemeManager.get_current_color_scheme()
                )

            @pyqtSlot(str)
            def on_theme_controller_failure(self, message: str):
                if self._webview.whatsapp_page:
                    self._webview.whatsapp_page.on_apply_theme_result(
                        False, message)
                    self._webview.whatsapp_page.fall_back_to_force_dark_mode()

            @pyqtSlot()
            def on_quick_accounts_controller_ready(self):
                self._webview._sync_integrated_selector()

            @pyqtSlot(int, int, int, int)
            def open_recent_accounts(self, x, y, width, height):
                view = self._webview
                if view._shutting_down or not view._integrated_selector_enabled:
                    return
                zoom = view.zoomFactor()
                local = QRect(round(x * zoom), round(y * zoom),
                              round(width * zoom), round(height * zoom)).intersected(view.rect())
                if not local.isEmpty():
                    view.integrated_selector_requested.emit(
                        QRect(view.mapToGlobal(local.topLeft()), local.size())
                    )

            def __init__(self, webview):
                super().__init__()
                self.web_channel = QWebChannel(self)
                self.web_channel.registerObject("zapZapBridge", self)
                self._webview = webview

        self._web_channel_bridge = ZapZapBridge(self)
        self.whatsapp_page.setWebChannel(
            self._web_channel_bridge.web_channel,
            QWebEngineScript.ScriptWorldId.MainWorld
        )

    def set_integrated_selector_state(self, enabled, has_other_unread):
        self._integrated_selector_enabled = bool(enabled)
        self._integrated_other_unread = bool(has_other_unread)
        self._sync_integrated_selector()

    def _sync_integrated_selector(self):
        if self.whatsapp_page is None or self._shutting_down:
            return
        state = json.dumps([self._integrated_selector_enabled, self._integrated_other_unread])
        self.whatsapp_page.runJavaScript(
            "window._zapZapQuickAccountsController && "
            f"window._zapZapQuickAccountsController.setState(...{state});"
        )

    def set_resizable_chat_list_enabled(self, enabled: bool) -> None:
        """Turn chat list resizing on or off in the loaded page and on reloads."""
        if self.profile is None or self.whatsapp_page is None or self._shutting_down:
            return
        enabled = bool(enabled)
        self._install_resizable_chat_list(enabled)
        if enabled:
            source = self._resizable_chat_list_source()
            if source:
                self.whatsapp_page.runJavaScript(source)
        else:
            self.whatsapp_page.runJavaScript(
                "window._zapZapResizableChatList && "
                "window._zapZapResizableChatList.destroy();"
            )

    def compact_chat_list(self) -> None:
        """Apply the minimum width using the native list resize controller."""
        if self.profile is None or self.whatsapp_page is None or self._shutting_down:
            return
        self.set_resizable_chat_list_enabled(True)
        self.whatsapp_page.runJavaScript(
            "window._zapZapResizableChatList && "
            "window._zapZapResizableChatList.compact();"
        )

    def _install_resizable_chat_list(self, enabled: bool) -> None:
        remove_scripts(self.profile, self.RESIZABLE_CHAT_LIST_SCRIPT_NAME)
        if not enabled:
            return
        source = self._resizable_chat_list_source()
        if source:
            install_script(
                self.profile, self.RESIZABLE_CHAT_LIST_SCRIPT_NAME, source
            )

    @staticmethod
    def _resizable_chat_list_source() -> str:
        try:
            return read_script("resizable_chat_list.js", {
                "{resize_handle_label}": json.dumps(_("Chat list width")),
                "{resize_handle_hint}": json.dumps(
                    _("Drag or use the arrow keys to resize. Double-click or "
                      "press Enter to restore the default width.")
                ),
            })
        except OSError:
            logger.exception("Failed to read the resizable chat list script")
            return ""

    def configure_spellcheck(self):
        """Configura o corretor ortográfico."""
        if self.user.enable:
            try:
                self.profile.setSpellCheckEnabled(
                    SettingsManager.get("system/spellCheckers", True)
                )
                self.profile.setSpellCheckLanguages(
                    DictionariesManager.get_selected_languages()
                )
            except Exception:
                logger.exception(
                    "Failed to apply spellcheck settings; disabling spellcheck"
                )
                try:
                    self.profile.setSpellCheckLanguages([])
                    self.profile.setSpellCheckEnabled(False)
                except Exception:
                    logger.exception(
                        "Failed to disable spellcheck; continuing with the "
                        "Qt profile default"
                    )

    def _setup_page(self):
        """Configura a página e carrega a URL inicial."""
        self.whatsapp_page = PageController(
            self.profile,
            popup_host=self,
            parent=self,
        )
        probe.watch(self.whatsapp_page, "page", self)
        self.whatsapp_page.user_id = self.user.id
        self.whatsapp_page.setAudioMuted(SystemSettings().audio_muted)
        self.whatsapp_page.renderProcessTerminated.connect(
            self._on_render_crash)
        self.whatsapp_page.loadingChanged.connect(self._on_loading_changed)
        self._inject_web_theme_controller()
        self._install_pdf_click_controller()
        self._install_resizable_chat_list(
            AppearanceSettings().resizable_chat_list_enabled
        )
        self._request_initial_load()

    def _request_initial_load(self):
        delay_ms = _STARTUP_LOAD_PACER.next_delay_ms()
        if delay_ms <= 0:
            self.load_page()
        else:
            self._initial_load_timer.start(delay_ms)

    def showEvent(self, event):
        super().showEvent(event)
        if self._initial_load_timer.isActive():
            self.load_page()

    def _on_render_crash(self, terminationStatus, exitCode):
        with probe.scope("renderer_terminated", self, status=terminationStatus, exit_code=exitCode):
            if self._shutting_down or not self.user.enable or not self.whatsapp_page:
                return
            delay_ms = self._render_crash_backoff.next_delay_ms()
            logger.warning(
                f"Tab renderer crashed (status={terminationStatus}, code={exitCode}). "
                f"Reloading in {delay_ms // 1000} s...")
            self._render_crash_reload_timer.start(delay_ms)

    def dragEnterEvent(self, event):
        """Give Qt WebEngine readable paths for files dragged in from outside the sandbox."""
        if not SetupManager._is_flatpak:
            return super().dragEnterEvent(event)
        original = event.mimeData()
        mime = self._portal_file_drop.resolve(original)
        if mime is original:
            return super().dragEnterEvent(event)
        if mime is None:
            # An unreadable path would reach WhatsApp as an empty file.
            event.ignore()
            self._show_unreadable_drop_notice()
            return
        # Qt WebEngine takes the paths from this event, not from the drop.
        replaced = QDragEnterEvent(
            event.position().toPoint(),
            event.possibleActions(),
            mime,
            event.buttons(),
            event.modifiers(),
        )
        super().dragEnterEvent(replaced)
        event.setDropAction(replaced.dropAction())
        event.setAccepted(replaced.isAccepted())

    def _show_unreadable_drop_notice(self):
        now = time.monotonic()
        last = self._unreadable_drop_notice_shown_at
        # Qt repeats the enter while one drag crosses the view.
        if last is not None and now - last < self.UNREADABLE_DROP_NOTICE_MS / 1000:
            return
        page = self.page()
        if not isinstance(page, PageController):
            return
        self._unreadable_drop_notice_shown_at = now
        page.show_toast(
            _(
                "ZapZap cannot read files from this folder. Use WhatsApp's "
                "attach button, or allow access to the folder in Flatpak "
                "permissions."
            ),
            self.UNREADABLE_DROP_NOTICE_MS,
        )

    def contextMenuEvent(self, event):
        """Cria o menu de contexto personalizado ao clicar com o botão direito."""

        # Criação do menu de contexto padrão
        menu = self.createStandardContextMenu()

        # 1. Remoção de ações indesejadas
        actions_to_remove = [
            'Back', 'View page source', 'Save page', 'Forward',
            'Open link in new tab', 'Save link', 'Open link in new window',
            'Paste and match style', 'Reload', 'Copy image address'
        ]
        menu = self._remove_actions(menu, actions_to_remove)

        # 2. Aplicação de traduções às ações
        translations = {
            'Undo': _('Undo'), 'Redo': _('Redo'), 'Cut': _('Cut'),
            'Copy': _('Copy'), 'Paste': _('Paste'), 'Select all': _('Select all'),
            'Save image': _('Save image'), 'Copy image': _('Copy image'),
            'Copy link address': _('Copy link address')
        }
        self._translate_actions(menu, translations)

        # 3. Adiciona novo comportamento para "Copy link address"
        self._set_copy_link_behavior(menu)
        self._set_paste_behavior(menu)

        # 4. Configuração de correção ortográfica
        self._add_spellcheck_actions(menu)

        # Exibição do menu de contexto
        menu.exec(event.globalPos())

    # Métodos auxiliares
    def _remove_actions(self, menu, actions_to_remove):
        """Remove ações indesejadas do menu."""
        for action in menu.actions():
            if action.text() in actions_to_remove:
                menu.removeAction(action)
        return menu

    def _translate_actions(self, menu, translations):
        """Aplica traduções às ações do menu."""
        for action in menu.actions():
            if action.text() in translations:
                action.setText(translations[action.text()])

    def _set_copy_link_behavior(self, menu):
        """Define o comportamento personalizado para 'Copy link address'."""
        for action in menu.actions():
            if action.text() == _("Copy link address"):
                try:
                    action.triggered.disconnect()
                except TypeError:
                    pass  # Nenhum sinal estava conectado

                def setClipboard():
                    cb = QApplication.clipboard()
                    cb.clear(mode=cb.Mode.Clipboard)
                    cb.setText(self.whatsapp_page.link_context,
                               mode=cb.Mode.Clipboard)

                action.triggered.connect(setClipboard)

    def _set_paste_behavior(self, menu):
        """Route the context-menu Paste through the clipboard image path."""
        # The menu holds the page's shared Paste action; replace it in this
        # menu only instead of rewiring the page action itself.
        for action in menu.actions():
            if action.text() == _("Paste"):
                replacement = QAction(action.icon(), action.text(), menu)
                replacement.setShortcut(action.shortcut())
                mime = QApplication.clipboard().mimeData()
                replacement.setEnabled(
                    action.isEnabled() or bool(mime and mime.hasImage())
                )
                replacement.triggered.connect(self._paste_from_context_menu)
                menu.insertAction(action, replacement)
                menu.removeAction(action)
                break

    def _add_spellcheck_actions(self, menu):
        """Adiciona opções de correção ortográfica e seleção de idiomas."""
        profile = self.page().profile()
        # Ação de correção ortográfica
        spellcheck_action = QAction(_("Check Spelling"), self)
        spellcheck_action.setCheckable(True)
        spellcheck_action.setChecked(profile.isSpellCheckEnabled())
        spellcheck_action.toggled.connect(self._toggle_spellcheck)
        menu.addAction(spellcheck_action)

        language_action = QAction(_("Languages…"), self)
        language_action.setEnabled(profile.isSpellCheckEnabled())
        language_action.setToolTip(
            _("Choose the languages used by the spell checker."))
        language_action.triggered.connect(self._open_spellcheck_language_picker)
        menu.addAction(language_action)

    def _toggle_spellcheck(self, toggled):
        """Ativa/desativa a correção ortográfica."""
        logger.debug("Spell checking toggled: %s", toggled)
        SettingsManager.set("system/spellCheckers", toggled)
        QApplication.instance().getWindow().browser.update_spellcheck()

    def _open_spellcheck_language_picker(self):
        open_spellcheck_language_picker(
            self,
            on_applied=lambda: QApplication.instance()
            .getWindow().browser.update_spellcheck(),
        )

    def _on_title_changed(self, title):
        """Manipula mudanças no título da página."""
        with probe.scope("title_callback", self):
            num = ''.join(filter(str.isdigit, title))
            qtd = int(num) if num else 0
            self.update_button_signal.emit(self.page_index, qtd)

    def _on_load_finished(self, success):
        probe.technical("page", "load-ok" if success else "load-failed")
        with probe.scope("load_callback", self):
            if self._shutting_down or not self.user.enable or not self.whatsapp_page:
                return
            # A crash reload already waiting must not be cut short.
            if not success and not self._render_crash_reload_timer.isActive():
                logger.warning("You are not connected to the Internet.")
                self._reload_timer.start(5000)

    def _on_loading_changed(self, info):
        """Stop retrying a load that Chromium gave up on after too many restarts."""
        if self._shutting_down or not self.whatsapp_page:
            return
        # Qt reports the error here, after loadFinished(False) has already
        # started the retry. Each load sends the credentials about 30 times,
        # which a proxy may count as failed logins.
        if (
            info.status() != QWebEngineLoadingInfo.LoadStatus.LoadFailedStatus
            or info.errorCode() != self.ERR_TOO_MANY_RETRIES
        ):
            return
        self._reload_timer.stop()
        if QNetworkProxy.applicationProxy().hostName():
            self.whatsapp_page.show_toast(
                _(
                    "The proxy refused the user and password. Check them in "
                    "Settings, then reload the page."
                ),
                self.PROXY_CREDENTIALS_NOTICE_MS,
            )

    def event(self, event):
        """Intercept native gesture events to optionally disable pinch-to-zoom.
        Handles the rare case where QWebEngineView itself receives the event."""
        native_gesture_type = getattr(QEvent.Type, "NativeGesture", None)
        if native_gesture_type is not None and event.type() == native_gesture_type:
            if _EVENT_MODE == "consume-native-gestures":
                if probe.enabled:
                    probe.record("gesture_consumed", self)
                return True
            if (SettingsManager.get("web/disable_pinch", False) and
                    hasattr(event, 'gestureType') and
                    event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture):
                return True  # Consume the event without zooming
        if probe.enabled:
            return probe.dispatch_event(self, event, super().event)
        return super().event(event)

    @staticmethod
    def _plain_text_paste_script(text):
        """Insert text into the editor that owns the current DOM selection."""
        payload = json.dumps(text)
        return f"""
(() => {{
    const text = {payload};
    const active = document.activeElement;
    const selection = window.getSelection();

    const editableAncestor = (node) => {{
        let element = node;
        if (element && element.nodeType !== Node.ELEMENT_NODE) {{
            element = element.parentElement;
        }}
        while (element && element !== document.documentElement) {{
            if (element.isContentEditable) return element;
            element = element.parentElement;
        }}
        return null;
    }};

    const tag = active ? active.tagName : "";
    const inputType = String((active && active.type) || "text").toLowerCase();
    const textInput = active && (
        tag === "TEXTAREA"
        || (
            tag === "INPUT"
            && !["button", "checkbox", "file", "hidden", "image", "radio",
                 "reset", "submit"].includes(inputType)
        )
    );

    if (textInput) {{
        try {{
            active.focus({{preventScroll: true}});
        }} catch (_error) {{
            active.focus();
        }}
        const start = active.selectionStart ?? active.value.length;
        const end = active.selectionEnd ?? start;
        active.setRangeText(text, start, end, "end");
        active.dispatchEvent(new InputEvent("input", {{
            bubbles: true,
            inputType: "insertText",
            data: text,
        }}));
        return true;
    }}

    const editor = (
        (active && active.isContentEditable ? active : null)
        || editableAncestor(selection && selection.anchorNode)
        || editableAncestor(selection && selection.focusNode)
    );
    if (!editor) return false;

    let range = null;
    if (selection && selection.rangeCount > 0) {{
        const candidate = selection.getRangeAt(0).cloneRange();
        const container = candidate.commonAncestorContainer;
        const containerElement = (
            container.nodeType === Node.ELEMENT_NODE
                ? container
                : container.parentElement
        );
        if (
            containerElement
            && (containerElement === editor || editor.contains(containerElement))
        ) {{
            range = candidate;
        }}
    }}

    try {{
        editor.focus({{preventScroll: true}});
    }} catch (_error) {{
        editor.focus();
    }}

    if (!selection) return false;
    selection.removeAllRanges();
    if (!range) {{
        range = document.createRange();
        range.selectNodeContents(editor);
        range.collapse(false);
    }}
    selection.addRange(range);

    // WhatsApp's composer uses a controlled (Lexical) editor. Dispatch a
    // plain-text paste to its own handler first, so its internal state
    // receives true paragraph breaks. A synthetic paste has no browser
    // default action, so only count it as handled if a listener cancels it.
    try {{
        if (editor.hasAttribute("data-lexical-editor")) {{
            const pasteData = new DataTransfer();
            pasteData.setData("text/plain", text);
            const pasteEvent = new ClipboardEvent("paste", {{
                clipboardData: pasteData, bubbles: true, cancelable: true,
            }});
            editor.dispatchEvent(pasteEvent);
            if (pasteEvent.defaultPrevented) return true;
        }}
    }} catch (_error) {{
        // Older Chromium builds fall back to DOM insertion.
    }}

    try {{
        // WhatsApp may flatten a single insertText event containing LF.
        // Separate insertLineBreak commands preserve empty spreadsheet rows.
        if (text.includes("\\n")) {{
            const lines = text.split("\\n");
            let inserted = false;
            for (let index = 0; index < lines.length; index++) {{
                if (index > 0) {{
                    if (!document.execCommand("insertLineBreak", false, null)) {{
                        return inserted;
                    }}
                    inserted = true;
                }}
                if (lines[index]) {{
                    if (!document.execCommand("insertText", false, lines[index])) {{
                        return inserted;
                    }}
                    inserted = true;
                }}
            }}
            return true;
        }}
        if (document.execCommand("insertText", false, text)) {{
            return true;
        }}
    }} catch (_error) {{
        // Fall back to direct range insertion below.
    }}

    range = selection.getRangeAt(0);
    range.deleteContents();
    const node = document.createTextNode(text);
    range.insertNode(node);
    range.setStartAfter(node);
    range.collapse(true);
    selection.removeAllRanges();
    selection.addRange(range);

    editor.dispatchEvent(new InputEvent("input", {{
        bubbles: true,
        inputType: "insertText",
        data: text,
    }}));
    return true;
}})();
"""

    @staticmethod
    def _finish_plain_text_paste(page, inserted):
        """Use Chromium's native plain-paste action if DOM insertion failed."""
        if bool(inserted):
            return
        try:
            page.triggerAction(QWebEnginePage.WebAction.PasteAndMatchStyle)
        except RuntimeError:
            pass

    @staticmethod
    def _normalize_plain_text_paste(text):
        """Preserve sheet rows, including blank rows, across line endings."""
        return text.replace("\r\n", "\n").replace("\r", "\n").replace("\u2029", "\n")

    def paste_as_plain_text(self):
        """Paste only clipboard text without changing normal Ctrl+V behavior."""
        probe.technical("clipboard", "plain-text-paste")
        clipboard = QApplication.clipboard()
        text = clipboard.text() if clipboard is not None else ""
        text = self._normalize_plain_text_paste(text)
        if clipboard is not None and hasattr(clipboard, "mimeData"):
            mime = clipboard.mimeData()
            probe.clipboard_formats(mime)
            if mime and mime.hasHtml():
                # LibreOffice also publishes an HTML table. Unlike Qt's
                # flattened text, it explicitly represents empty TR/TD cells.
                table_text = calc_table_as_plain_text(mime.html())
                if table_text is not None:
                    text = self._normalize_plain_text_paste(table_text)

        # Consume this shortcut even if the clipboard also exposes HTML/image.
        # Empty text must never fall through to an image representation.
        if not text:
            return True

        try:
            page = self.page()
            page.runJavaScript(
                self._plain_text_paste_script(text),
                lambda inserted, target=page: (
                    self._finish_plain_text_paste(target, inserted)
                ),
            )
        except RuntimeError:
            return False
        return True

    def takes_clipboard_image_paste(self):
        """Whether Ctrl+V on the current selection goes to the image path."""
        return clipboard_image(QApplication.clipboard()) is not None

    def paste_clipboard_image(self):
        """Give an image-only clipboard to WhatsApp as a file (#284, #974).

        Returns False when the selection is not an image-only one, so the
        caller lets QtWebEngine paste natively. The clipboard is only read.
        """
        image = clipboard_image(QApplication.clipboard())
        if image is None:
            return False
        probe.technical("clipboard", "image-paste")
        try:
            page = self.page()
            page.runJavaScript(
                image_paste_script(image),
                lambda result, target=page, size=len(image.data), kind=image.mime_type: (
                    self._finish_image_paste(target, result, size, kind)
                ),
            )
        except RuntimeError:
            return False
        return True

    @staticmethod
    def _finish_image_paste(page, result, size=0, mime_type=""):
        """Fall back to the native paste if the page took neither event."""
        logger.info(
            "Clipboard image paste: %s (%s, %d bytes)", result, mime_type, size
        )
        if result in ("paste", "drop"):
            return
        try:
            page.triggerAction(QWebEnginePage.WebAction.Paste)
        except RuntimeError:
            pass

    def _paste_from_context_menu(self):
        if not self.paste_clipboard_image():
            self.page().triggerAction(QWebEnginePage.WebAction.Paste)

    def eventFilter(self, watched, event):
        """Handle WebEngine child events that do not reach WebView directly.

        Called by the shared ``_WebInputFilter`` for events aimed at this view
        or one of its descendants.
        """
        # Check the cheap event type before walking widget ancestry.
        event_type = event.type()
        if probe.enabled and watched is self:
            probe.record("filter_event", self, event_type=event_type)
        is_escape = (
            event_type == QEvent.Type.KeyPress
            and event.key() == Qt.Key.Key_Escape
        )
        is_native_gesture = event_type == QEvent.Type.NativeGesture
        # matches() looks up the platform key bindings, so only ask for keys
        # that can be bound to Paste (Ctrl+V, Shift+Insert, F18, Paste).
        is_paste_key = (
            event_type in (QEvent.Type.KeyPress, QEvent.Type.ShortcutOverride)
            and event.key() in _PASTE_KEYS
            and event.matches(QKeySequence.StandardKey.Paste)
        )
        is_paste = is_paste_key and event_type == QEvent.Type.KeyPress
        is_paste_override = (
            is_paste_key and event_type == QEvent.Type.ShortcutOverride
        )
        if (
            not is_escape
            and not is_native_gesture
            and not is_paste
            and not is_paste_override
        ):
            return False

        targets_web_content = watched is self or (
            isinstance(watched, QWidget) and self.isAncestorOf(watched)
        )

        if (
            is_escape
            and targets_web_content
            and (watched is self or watched.window() is self.window())
        ):
            self.clear_download_directory()

        if (
            is_paste_override
            and targets_web_content
            and (watched is self or watched.window() is self.window())
        ):
            # QtWebEngine stores the "Paste" edit command when it accepts the
            # ShortcutOverride and sends it with the next key down. Taking
            # only the KeyPress left it pending, so the next key (usually
            # Enter in the media preview) pasted the image a second time.
            # Keep the override away from QtWebEngine whenever the KeyPress
            # will be taken by the image path.
            return self.takes_clipboard_image_paste()

        if (
            is_paste
            and targets_web_content
            and (watched is self or watched.window() is self.window())
        ):
            # Only image-only selections are taken over; everything else
            # continues to QtWebEngine's native paste.
            return self.paste_clipboard_image()

        if is_native_gesture and targets_web_content:
            if probe.enabled:
                probe.watch(watched, "render-widget", self)
                gesture = event.gestureType() if hasattr(event, "gestureType") else None
                probe.record("gesture_filtered", watched, owner=probe.key(self),
                             gesture_type=gesture)
            if _EVENT_MODE == "consume-native-gestures":
                return True
        if is_native_gesture:
            if SettingsManager.get("web/disable_pinch", False):
                try:
                    if event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture:
                        if targets_web_content:
                            return True  # Consume — block the zoom
                except AttributeError:
                    pass
        return False  # Pass all other events through

    def set_zoom_factor_page(self, factor=None):
        """Define ou ajusta o fator de zoom da página."""
        new_zoom = 1.0 if factor is None else self.zoomFactor() + factor
        new_zoom = max(MIN_ZOOM_FACTOR, min(new_zoom, MAX_ZOOM_FACTOR))
        applied_zoom = apply_zoom_factor(self, new_zoom)
        if self.user.zoomFactor != applied_zoom:
            self.user.zoomFactor = applied_zoom

    def load_page(self):
        """Carrega a página do WhatsApp."""
        with probe.scope("load_page", self):
            # Any other reload (F5, settings) replaces a pending crash reload,
            # which would otherwise reload the live page later.
            self._render_crash_reload_timer.stop()
            self._initial_load_timer.stop()
            if self._shutting_down:
                return

            if self.user.enable and self.whatsapp_page:
                probe.record("set_page", self, owner=probe.key(self.whatsapp_page) if probe.enabled else None)
                self.setPage(self.whatsapp_page)
                self.load(QUrl(__whatsapp_url__))
                applied_zoom = apply_zoom_factor(self, self.user.zoomFactor)
                if self.user.zoomFactor != applied_zoom:
                    self.user.zoomFactor = applied_zoom

    def set_audio_muted(self, muted: bool) -> None:
        """Apply the global audio state to this account and its popups."""
        muted = bool(muted)
        if self.whatsapp_page is not None:
            try:
                self.whatsapp_page.setAudioMuted(muted)
            except RuntimeError:
                pass
        for popup in tuple(self._popup_windows):
            page = getattr(popup, "popup_page", None)
            if page is not None:
                try:
                    page.setAudioMuted(muted)
                except RuntimeError:
                    pass

    def apply_custom_css(self):
        if self.user.enable and self.whatsapp_page:
            self.whatsapp_page.apply_custom_css()

    def clear_download_directory(self):
        """Discard the account-local Save As suggestion."""
        self.last_download_directory = None

    def close_conversation(self):
        """Simula o pressionamento da tecla 'Escape' na página."""
        self.clear_download_directory()
        if self.user.enable and self.whatsapp_page:
            self.whatsapp_page.close_conversation()

    def apply_theme(self, current_theme, current_color_scheme) -> None:
        if self.whatsapp_page is None:
            return

        self.whatsapp_page.apply_theme(current_theme, current_color_scheme)

    def open_internal_popup(self, page):
        """Promote a routed page to an independent authenticated window."""
        if self._shutting_down:
            return None

        page.setAudioMuted(SystemSettings().audio_muted)
        popup = InternalWebPopup(page, self._on_popup_closed)
        popup.page_index = self.page_index
        self._popup_windows.add(popup)
        popup.show()
        popup.raise_()
        popup.activateWindow()
        return popup

    def _on_popup_closed(self, popup):
        self._popup_windows.discard(popup)

    def close_popup_page(self, page):
        """Close the registered window that owns a redirected popup page."""
        for popup in tuple(self._popup_windows):
            if popup.popup_page is page:
                popup.close_from_host()
                return True
        return False

    def _close_internal_popups(self):
        for popup in tuple(self._popup_windows):
            popup.close_from_host()
        self._popup_windows.clear()

    @staticmethod
    def profile_paths(user_id) -> tuple[str, str]:
        """Resolve o cache e o armazenamento de um perfil sem abri-lo."""
        probe = QWebEngineProfile(str(user_id))
        paths = (probe.cachePath(), probe.persistentStoragePath())
        probe.deleteLater()
        return paths

    def remove_files(self):
        """Remove os arquivos de cache e armazenamento persistente do perfil."""
        # TODO: refatorar a lógica de limpeza de cache de contas excluídas
        # É mais seguro executar a limpeza em um momento menos crítico (próxima
        # inicialização do aplicativo) do que durante a exclusão do perfil.
        # Isso poderia ser feito, talvez, armazenando self._cache_path e
        # self._storage_path por meio do objeto User.
        cache_path = self._cache_path
        storage_path = self._storage_path

        if not cache_path or not storage_path:
            # Contas desabilitadas desde a inicialização nunca abriram um
            # perfil, então os caminhos ainda não foram capturados.
            cache_path, storage_path = self.profile_paths(self.user.id)

        shutil.rmtree(cache_path, ignore_errors=True)
        shutil.rmtree(storage_path, ignore_errors=True)

        self._cache_path = None
        self._storage_path = None

    @classmethod
    def remove_user_files(cls, user_id):
        """Remove persisted profile data without constructing a WebView."""
        cache_path, storage_path = cls.profile_paths(user_id)
        shutil.rmtree(cache_path, ignore_errors=True)
        shutil.rmtree(storage_path, ignore_errors=True)

    def disable_page(self):
        """Permanently tear down this disabled runtime instance."""
        if self._shutting_down:
            return

        self._shutting_down = True
        self._teardown_webengine(clear_cache=True)

    def shutdown(self):
        with probe.scope("shutdown", self):
            if self._shutting_down:
                return

            self._shutting_down = True
            self._teardown_webengine(clear_cache=False)

    def _stop_timers(self):
        for timer in (
                getattr(self, "_reload_timer", None),
                getattr(self, "_render_crash_reload_timer", None),
                getattr(self, "_initial_load_timer", None),
        ):
            if timer:
                timer.stop()

    def _teardown_webengine(self, clear_cache: bool = False):
        """Destrói objetos Qt associados à WebEngine de forma ordenada."""
        with probe.scope("teardown", self):
            self.clear_download_directory()
            self._stop_timers()
            self._save_zoom_factor()
            self.stop()
            self._close_internal_popups()

            if self._gesture_filter_installed:
                _WEB_INPUT_FILTER.unregister(self)
                self._gesture_filter_installed = False

            page = self.whatsapp_page
            if page:
                try:
                    page.setDevToolsPage(None)
                    probe.record("detach_page", self)
                    self.setPage(None)
                    probe.record("delete_later", page)
                    page.deleteLater()
                except RuntimeError:
                    pass
                finally:
                    self.whatsapp_page = None

            if self._devtools_view:
                try:
                    self._devtools_view.setPage(None)
                    self._devtools_view.close()
                    self._devtools_view.deleteLater()
                except RuntimeError:
                    pass
                finally:
                    self._devtools_view = None
                    self._devtools_page = None

            if self.profile:
                try:
                    crash_handler.unregister_profile(self.profile)
                    if clear_cache:
                        self.profile.clearHttpCache()
                    probe.record("delete_later", self.profile)
                    self.profile.deleteLater()
                except RuntimeError:
                    pass
                finally:
                    self.profile = None

            probe.record("hide_after_detach", self)
            self.setVisible(False)

    def open_devtools(self):
        """Abre a janela de DevTools para a página atual."""
        current_page = self.page()
        if not self.user.enable or not current_page:
            return

        if self._devtools_view is None:
            self._devtools_view = QWebEngineView()
            probe.watch(self._devtools_view, "devtools-view", self)

            account_name = self.user.name if self.user.name else _("Account")
            self._devtools_view.setWindowTitle(
                _("DevTools - {}").format(account_name)
            )
            self._devtools_view.resize(1100, 700)

        if self._devtools_page is None:
            self._devtools_page = QWebEnginePage(
                self.profile, self._devtools_view)
            probe.watch(self._devtools_page, "devtools-page", self._devtools_view)

        current_page.setDevToolsPage(self._devtools_page)
        self._devtools_view.setPage(self._devtools_page)
        self._devtools_view.show()
        self._devtools_view.raise_()
        self._devtools_view.activateWindow()


class _StartupLoadPacer:
    """Space out the first load of accounts created at the same moment.

    At startup every enabled account builds its profile and loads WhatsApp
    Web. Loading them together makes all renderers compete for CPU and
    network while the window appears. The first account (the selected one)
    loads at once and each following one waits ``INTERVAL_MS`` more. Every
    account still loads and receives notifications; nothing is suspended.
    An account created later, alone, loads immediately.
    """

    INTERVAL_MS = 1000

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._next_slot = None

    def next_delay_ms(self) -> int:
        now = self._clock()
        slot = now if self._next_slot is None else max(now, self._next_slot)
        self._next_slot = slot + self.INTERVAL_MS / 1000
        return round((slot - now) * 1000)


_STARTUP_LOAD_PACER = _StartupLoadPacer()


class _WebInputFilter(QObject):
    """Single application event filter shared by every active ``WebView``.

    A filter installed on ``QApplication`` costs a Python call for every
    event of the process. Installing one per account multiplied that cost;
    this filter is installed while at least one view is registered, discards
    unrelated event types first and forwards the rest only to the view that
    owns the target widget.
    """

    _ROUTED_TYPES = frozenset((QEvent.Type.KeyPress, QEvent.Type.NativeGesture))

    def __init__(self):
        super().__init__()
        self._views = weakref.WeakSet()
        self._installed_on = None

    def register(self, view):
        self._views.add(view)
        app = QApplication.instance()
        if app is not None and self._installed_on is not app:
            app.installEventFilter(self)
            self._installed_on = app

    def unregister(self, view):
        self._views.discard(view)
        if not self._views and self._installed_on is not None:
            try:
                self._installed_on.removeEventFilter(self)
            except RuntimeError:
                pass
            self._installed_on = None

    def _owner(self, watched):
        widget = watched if isinstance(watched, QWidget) else None
        while widget is not None:
            if widget in self._views:
                return widget
            widget = widget.parentWidget()
        return None

    def eventFilter(self, watched, event):
        if event.type() not in self._ROUTED_TYPES and not (
            probe.enabled and watched in self._views
        ):
            return False
        owner = self._owner(watched)
        if owner is None:
            return False
        try:
            return owner.eventFilter(watched, event)
        except RuntimeError:
            # The view was destroyed by Qt before it could unregister.
            self._views.discard(owner)
            return False


_WEB_INPUT_FILTER = _WebInputFilter()


# Import-time, process-only A/B: inherit Qt dispatch without a Python override.
# The application-level filter remains installed and preferences are untouched.
if _EVENT_MODE == "no-event-override":
    del WebView.event
