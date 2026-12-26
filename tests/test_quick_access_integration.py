"""Regression coverage for Quick Access preferences and floating actions."""

from unittest.mock import Mock, call, patch

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import pyqtSignal, QRect, QEventLoop, QTimer, QPoint, Qt
from PyQt6 import sip

from qt_test_case import QtTestCase
from tools.memory.stub_webview import StubWebView
from zapzap.app.main_window_controller import MainWindowController
from zapzap.assets.icons.user_icon import UserIcon
from zapzap.core.config.settings.appearance import AppearanceSettings
from zapzap.core.i18n.translation_manager import TranslationManager
from zapzap.features.accounts.domain.user import User
from zapzap.features.browser.whatsapp.page_scripts import web_channel_source
from zapzap.features.browser.web.web_view import WebView
from zapzap.features.browser.whatsapp.session import WhatsAppSession
from zapzap.ui.components import (
    FloatingMonitoringPanel,
    IntegratedAccountSelector,
)


class SelectorStubWebView(StubWebView):
    integrated_selector_requested = pyqtSignal(object)

    def set_integrated_selector_state(self, enabled, has_other_unread):
        self.selector_state = (enabled, has_other_unread)


class QuickAccessAppearanceIntegrationTests(QtTestCase):
    def setUp(self):
        self.original_language = TranslationManager.get_current_language()
        TranslationManager.set_current_language("en")
        TranslationManager.apply()
        self.addCleanup(self._restore_language)

        settings = AppearanceSettings()
        self.original_panel_enabled = (
            settings.floating_monitoring_panel_enabled
        )
        self.original_selector_enabled = (
            settings.integrated_account_selector_enabled
        )
        self.original_floating_options = {
            name: getattr(settings, f"floating_panel_{name}")
            for name in ("mode", "on_top", "remember_position", "lock_position", "position")
        }
        settings.floating_panel_mode = "always"
        settings.floating_panel_on_top = False
        settings.floating_panel_remember_position = True
        settings.floating_panel_lock_position = False
        settings.floating_panel_position = None
        settings.floating_monitoring_panel_enabled = False
        settings.integrated_account_selector_enabled = False
        self.addCleanup(self._restore_settings)

        counter_patch = patch(
            "zapzap.features.browser.shell.browser_controller."
            "SysTrayManager.set_number_notifications"
        )
        self.counter = counter_patch.start()
        self.addCleanup(counter_patch.stop)

        sync_patch = patch(
            "zapzap.features.tray.sys_tray_manager."
            "SysTrayManager.sync_audio_muted"
        )
        self.sync_audio = sync_patch.start()
        self.addCleanup(sync_patch.stop)

    def _restore_language(self):
        TranslationManager.set_current_language(self.original_language)
        TranslationManager.apply()

    def _restore_settings(self):
        settings = AppearanceSettings()
        for name, value in self.original_floating_options.items():
            setattr(settings, f"floating_panel_{name}", value)
        settings.floating_monitoring_panel_enabled = (
            self.original_panel_enabled
        )
        settings.integrated_account_selector_enabled = (
            self.original_selector_enabled
        )

    def _window(self):
        users = [
            User(
                id="first",
                name="First",
                icon=UserIcon.ICON_DEFAULT,
                enable=True,
            ),
        ]
        window = MainWindowController(
            webview_factory=SelectorStubWebView,
            user_provider=lambda: users,
        )
        window.show()
        QApplication.instance().processEvents()
        self.addCleanup(window.browser.shutdown)
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.shutdown_floating_panel)
        return window

    def test_panel_tracks_accounts_notifications_and_edits(self):
        window = self._window()
        panel = window.floating_monitoring_panel
        # The rows are built only while the panel is enabled or visible.
        self.assertEqual(panel._account_rows, [])
        window.set_floating_monitoring_panel_enabled(True, persist=False)
        self.assertEqual(panel._account_rows[0].account_id, "first")
        window.browser.update_account_notifications("first", 7)
        self.assertEqual(panel._account_rows[0].badge.text(), "7")
        user = window.browser.account_runtimes()[0].user
        user.name = "Renamed"
        window.browser.update_icons_page_button(user)
        self.assertEqual(panel._account_rows[0].name_label.text(), "Renamed")
        user.enable = False
        window.browser.disable_page(user)
        self.assertFalse(panel._account_rows[0].isEnabled())
        window.browser.delete_page(user)
        self.assertEqual(panel._account_rows, [])

    def test_repeated_unread_count_updates_tray_panel_and_selector_once(self):
        window = self._window()
        window.set_floating_monitoring_panel_enabled(True, persist=False)
        browser = window.browser
        page = browser.webview_for_user_id("first")
        changed = Mock()
        browser.accounts_changed.connect(changed)
        self.counter.reset_mock()

        for _ in range(3):
            page.update_button_signal.emit(page.page_index, 6)
        self.assertEqual(self.counter.call_args_list, [call(6)])
        self.assertEqual(changed.call_count, 1)
        self.assertEqual(
            window.floating_monitoring_panel._account_rows[0].badge.text(), "6"
        )

        page.update_button_signal.emit(page.page_index, 9)
        page.update_button_signal.emit(page.page_index, 9)
        self.assertEqual(self.counter.call_args_list, [call(6), call(9)])
        self.assertEqual(changed.call_count, 2)
        self.assertEqual(
            window.floating_monitoring_panel._account_rows[0].badge.text(), "9"
        )

    def test_numeric_account_activation_restores_main_window(self):
        window = self._window()
        user = User(id=42, name="Numeric", icon=UserIcon.ICON_DEFAULT, enable=True)
        window.browser.add_new_user(user)
        window.hide()
        panel = window.floating_monitoring_panel
        panel.show_panel()
        panel._account_rows[1].activated.emit()
        self.assertIs(window.browser.pages.currentWidget(),
                      window.browser.webview_for_user_id(42))
        self.assertTrue(window.isVisible())
        self.assertTrue(panel.isVisible())

    def test_panel_audio_and_shortcuts_use_existing_actions(self):
        window = self._window()
        panel = window.floating_monitoring_panel
        with patch.object(window, "set_audio_muted") as mute:
            panel.audio_button.click()
            mute.assert_called_once()
        with patch.object(window, "open_settings") as settings:
            panel.settings_button.click()
            settings.assert_called_once()
        with patch.object(window.browser, "add_new_user") as add:
            panel.add_account_row.activated.emit()
            add.assert_called_once_with()
        with patch.object(window._downloads_window, "show_window") as downloads:
            panel.downloads_button.click()
            downloads.assert_called_once()

    def test_panel_remains_visible_when_main_window_hides(self):
        window = self._window()
        window.set_floating_monitoring_panel_enabled(True)
        window.hide_window()
        self.assertTrue(window.floating_monitoring_panel.isVisible())
        window.floating_monitoring_panel.close()
        self.assertFalse(window.floating_monitoring_panel.isVisible())
        self.assertTrue(AppearanceSettings().floating_monitoring_panel_enabled)

    def test_floating_panel_instance_is_hidden_when_preference_is_disabled(self):
        window = self._window()

        self.assertIsInstance(
            window.floating_monitoring_panel, FloatingMonitoringPanel
        )
        self.assertFalse(window.floating_monitoring_panel.is_panel_visible())

    def test_floating_panel_instance_is_shown_when_preference_is_enabled(self):
        AppearanceSettings().floating_monitoring_panel_enabled = True

        window = self._window()

        self.assertTrue(window.floating_monitoring_panel.is_panel_visible())

    def test_set_floating_monitoring_panel_enabled_toggles_visibility_and_persists(self):
        window = self._window()

        window.set_floating_monitoring_panel_enabled(True)
        self.assertTrue(window.floating_monitoring_panel.is_panel_visible())
        self.assertTrue(
            AppearanceSettings().floating_monitoring_panel_enabled
        )

        window.set_floating_monitoring_panel_enabled(False)
        self.assertFalse(window.floating_monitoring_panel.is_panel_visible())
        self.assertFalse(
            AppearanceSettings().floating_monitoring_panel_enabled
        )

    def test_hidden_mode_tracks_hide_minimize_and_restore(self):
        window = self._window()
        settings = AppearanceSettings()
        settings.floating_panel_mode = "when_hidden"
        window.set_floating_monitoring_panel_enabled(True)
        panel = window.floating_monitoring_panel
        self.assertFalse(panel.isVisible())
        window.hide()
        self.app.processEvents()
        self.assertTrue(panel.isVisible())
        window.show()
        self.app.processEvents()
        self.assertFalse(panel.isVisible())
        window.showMinimized()
        self.app.processEvents()
        self.assertTrue(panel.isVisible())
        window.showNormal()
        self.app.processEvents()
        self.assertFalse(panel.isVisible())

    def test_dismissal_survives_refresh_and_reopens_from_view_action(self):
        window = self._window()
        window.set_floating_monitoring_panel_enabled(True)
        panel = window.floating_monitoring_panel
        panel.close()
        window.browser.update_account_notifications("first", 8)
        window.apply_floating_panel_options()
        window._sync_floating_visibility()
        self.assertFalse(panel.isVisible())
        self.assertTrue(AppearanceSettings().floating_monitoring_panel_enabled)
        window.actionShow_monitoring_panel.trigger()
        self.assertTrue(panel.isVisible())

    def test_on_demand_only_shows_explicitly_and_preserves_mode(self):
        window = self._window()
        settings = AppearanceSettings()
        settings.floating_panel_mode = "on_demand"
        window.set_floating_monitoring_panel_enabled(True)
        panel = window.floating_monitoring_panel
        window.hide()
        self.app.processEvents()
        self.assertFalse(panel.isVisible())
        window.show_floating_panel()
        self.assertTrue(panel.isVisible())
        self.assertEqual(settings.floating_panel_mode, "on_demand")
        panel.close()
        window.show()
        self.app.processEvents()
        self.assertFalse(panel.isVisible())

    def test_hidden_mode_dismissal_resets_on_next_visibility_cycle(self):
        window = self._window()
        AppearanceSettings().floating_panel_mode = "when_hidden"
        window.set_floating_monitoring_panel_enabled(True)
        window.hide()
        self.app.processEvents()
        panel = window.floating_monitoring_panel
        panel.close()
        window._sync_floating_visibility()
        self.assertFalse(panel.isVisible())
        window.show()
        self.app.processEvents()
        window.hide()
        self.app.processEvents()
        self.assertTrue(panel.isVisible())

    def test_position_is_restored_and_remembering_can_be_disabled(self):
        settings = AppearanceSettings()
        settings.floating_panel_position = QPoint(75, 90)
        window = self._window()
        panel = window.floating_monitoring_panel
        self.assertEqual(panel.pos(), QPoint(75, 90))
        window.set_floating_monitoring_panel_enabled(True)
        panel.move(110, 120)
        self.app.processEvents()
        self.assertEqual(settings.floating_panel_position, panel.pos())
        previous = settings.floating_panel_position
        settings.floating_panel_remember_position = False
        panel.move(150, 160)
        self.app.processEvents()
        self.assertEqual(settings.floating_panel_position, previous)

    def test_window_options_preserve_visibility_and_unlock_in_panel(self):
        window = self._window()
        window.set_floating_monitoring_panel_enabled(True)
        settings = AppearanceSettings()
        panel = window.floating_monitoring_panel
        settings.floating_panel_on_top = True
        settings.floating_panel_lock_position = True
        window.apply_floating_panel_options()
        self.assertTrue(panel.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        self.assertFalse(panel.windowFlags() & Qt.WindowType.FramelessWindowHint)
        self.assertTrue(panel.windowFlags() & Qt.WindowType.WindowCloseButtonHint)
        self.assertTrue(panel.isVisible())
        position = panel.pos()
        panel.move(position + QPoint(10, 10))
        from PyQt6.QtTest import QTest
        QTest.qWait(20)
        self.assertEqual(panel.pos(), position)
        panel.unlock_button.click()
        self.assertFalse(settings.floating_panel_lock_position)
        self.assertFalse(panel.windowFlags() & Qt.WindowType.FramelessWindowHint)
        self.assertTrue(panel.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        panel.close()
        settings.floating_panel_on_top = False
        window.apply_floating_panel_options()
        self.assertFalse(panel.isVisible())

    def test_reset_recovers_offscreen_position_even_while_locked(self):
        window = self._window()
        window.set_floating_monitoring_panel_enabled(True)
        panel = window.floating_monitoring_panel
        panel.move(-10000, -10000)
        AppearanceSettings().floating_panel_lock_position = True
        window.apply_floating_panel_options()
        window.reset_floating_panel_position()
        self.assertTrue(panel.screen().availableGeometry().contains(panel.frameGeometry()))
        self.assertEqual(AppearanceSettings().floating_panel_position, panel.pos())

    def test_csr_host_visibility_controls_panel_and_shutdown_stops_automatic_show(self):
        from zapzap.app.window_lifecycle import ClientSideWindowHost
        window = self._window()
        settings = AppearanceSettings()
        settings.floating_panel_mode = "when_hidden"
        window.set_floating_monitoring_panel_enabled(True)
        host = ClientSideWindowHost(window)
        self.addCleanup(host.deleteLater)
        host.show()
        self.app.processEvents()
        self.assertFalse(window.floating_monitoring_panel.isVisible())
        host.hide()
        self.app.processEvents()
        self.assertTrue(window.floating_monitoring_panel.isVisible())
        host.shutdown_floating_panel()
        host.show()
        host.hide()
        self.app.processEvents()
        self.assertFalse(window.floating_monitoring_panel.isVisible())

    def test_floating_preferences_survive_a_settings_file_reload(self):
        from tempfile import TemporaryDirectory
        from PyQt6.QtCore import QSettings
        from zapzap.core.config.settings_manager import SettingsManager
        with TemporaryDirectory() as directory:
            filename = directory + "/settings.ini"
            stored = QSettings(filename, QSettings.Format.IniFormat)
            with patch.object(SettingsManager, "_settings", stored):
                settings = AppearanceSettings()
                settings.floating_panel_position = QPoint(-300, 45)
                settings.floating_panel_mode = "when_hidden"
                settings.floating_panel_on_top = True
                settings.floating_panel_lock_position = True
                stored.sync()
            reloaded = QSettings(filename, QSettings.Format.IniFormat)
            with patch.object(SettingsManager, "_settings", reloaded):
                settings = AppearanceSettings()
                self.assertEqual(settings.floating_panel_position, QPoint(-300, 45))
                self.assertEqual(settings.floating_panel_mode, "when_hidden")
                self.assertTrue(settings.floating_panel_on_top)
                self.assertTrue(settings.floating_panel_lock_position)

    def test_invalid_mode_and_position_fall_back_without_changing_existing_keys(self):
        from zapzap.core.config.settings_manager import SettingsManager
        settings = AppearanceSettings()
        settings.floating_monitoring_panel_enabled = True
        SettingsManager.set("system/floating_monitoring_panel_mode", "translated label")
        SettingsManager.set("system/floating_monitoring_panel_position", "bad")
        self.assertEqual(settings.floating_panel_mode, "always")
        self.assertIsNone(settings.floating_panel_position)
        self.assertTrue(settings.floating_monitoring_panel_enabled)

    def test_integrated_button_reports_only_other_accounts_and_switches(self):
        window = self._window()
        browser = window.browser
        browser.add_new_user(User(id=42, name="Other", icon=UserIcon.ICON_DEFAULT, enable=True))
        browser.set_integrated_account_selector_enabled(True)
        first = browser.webview_for_user_id("first")
        other = browser.webview_for_user_id(42)
        browser.update_account_notifications("first", 8)
        self.assertEqual(first.selector_state, (True, False))
        self.assertEqual(other.selector_state, (True, True))
        browser.update_account_notifications(42, 3)
        self.assertEqual(first.selector_state, (True, True))
        other.integrated_selector_requested.emit(QRect(10, 10, 40, 40))
        self.assertFalse(browser.account_selector.isVisible())
        first.integrated_selector_requested.emit(QRect(10, 10, 40, 40))
        self.assertTrue(browser.account_selector.isVisible())
        self.assertEqual(len(browser.account_selector._account_buttons), 1)
        browser.account_selector._account_buttons[0].click()
        self.assertIs(browser.pages.currentWidget(), other)
        self.assertFalse(browser.account_selector.isVisible())
        self.assertEqual(other.selector_state, (True, True))
        browser.update_account_notifications("first", 0)
        self.assertEqual(other.selector_state, (True, False))
        browser.set_integrated_account_selector_enabled(False)
        self.assertEqual(other.selector_state, (False, False))
        other.integrated_selector_requested.emit(QRect(10, 10, 40, 40))
        self.assertFalse(browser.account_selector.isVisible())

    def test_integrated_selector_ignores_disabled_deleted_and_stale_accounts(self):
        window = self._window()
        browser = window.browser
        user = User(id=42, name="Other", icon=UserIcon.ICON_DEFAULT, enable=True)
        browser.add_new_user(user)
        browser.set_integrated_account_selector_enabled(True)
        runtime = browser.account_runtimes()[1]
        browser.update_account_notifications(42, 5)
        user.enable = False
        browser.disable_page(user)
        self.assertEqual(browser.webview_for_user_id("first").selector_state, (True, False))
        self.assertEqual(browser.account_selector._account_buttons, [])
        browser.delete_page(user)
        browser._open_integrated_selector(runtime, QRect(10, 10, 40, 40))
        self.assertFalse(browser.account_selector.isVisible())

    def test_account_selector_instance_is_hidden_when_preference_is_disabled(self):
        window = self._window()

        self.assertIsInstance(
            window.browser.account_selector, IntegratedAccountSelector
        )
        self.assertFalse(
            window.browser.account_selector.is_selector_visible()
        )

    def test_account_selector_instance_is_shown_when_preference_is_enabled(self):
        AppearanceSettings().integrated_account_selector_enabled = True

        window = self._window()

        self.assertTrue(
            window.browser.account_selector.is_selector_visible()
        )

    def test_set_integrated_account_selector_enabled_toggles_visibility(self):
        window = self._window()

        window.browser.set_integrated_account_selector_enabled(True)
        self.assertTrue(
            window.browser.account_selector.is_selector_visible()
        )

        window.browser.set_integrated_account_selector_enabled(False)
        self.assertFalse(
            window.browser.account_selector.is_selector_visible()
        )

    def test_both_scaffolds_can_be_enabled_at_the_same_time(self):
        window = self._window()

        window.set_floating_monitoring_panel_enabled(True)
        window.browser.set_integrated_account_selector_enabled(True)

        self.assertTrue(window.floating_monitoring_panel.is_panel_visible())
        self.assertTrue(
            window.browser.account_selector.is_selector_visible()
        )

    def test_appearance_switches_route_to_the_real_window_instance(self):
        from zapzap.features.settings.pages.appearance.controller import (
            AppearanceSettingsController,
        )

        window = self._window()
        page = AppearanceSettingsController()
        self.addCleanup(page.close)

        with patch(
            "zapzap.features.settings.pages.appearance.controller."
            "QApplication.instance",
            return_value=QApplication.instance(),
        ), patch.object(
            QApplication.instance(), "getWindow", return_value=window,
            create=True,
        ):
            page.floating_monitoring_panel_enabled.click()
            self.assertTrue(
                window.floating_monitoring_panel.is_panel_visible()
            )

            page.integrated_account_selector_enabled.click()
            self.assertTrue(
                window.browser.account_selector.is_selector_visible()
            )


class IntegratedSelectorWebTests(QtTestCase):
    """Real WebEngine checks reusing the previous DOM integration fixtures."""

    def javascript(self, page, script):
        result = []
        loop = QEventLoop()
        page.runJavaScript(script, lambda value: (result.append(value), loop.quit()))
        QTimer.singleShot(15000, loop.quit)
        loop.exec()
        self.assertEqual(len(result), 1)
        return result[0]

    def wait_frames(self):
        loop = QEventLoop()
        QTimer.singleShot(250, loop.quit)
        loop.exec()

    def test_button_sidebar_unread_reinsertion_theme_and_click_geometry(self):
        from pathlib import Path
        view = WebView(User(id="dom", enable=False), 1)
        self.addCleanup(lambda: sip.delete(view))
        view.resize(800, 600)
        view.whatsapp_page = view.page()
        view._setup_web_channel()
        view.set_integrated_selector_state(True, False)
        received = []
        view.integrated_selector_requested.connect(received.append)
        view.show()
        page = view.page()
        loop = QEventLoop()
        loaded = []
        page.loadFinished.connect(lambda ok: (loaded.append(ok), loop.quit()))
        page.setHtml("""<style>
            body {margin:0} nav {display:flex;flex-direction:column;width:64px;height:100vh}
            nav svg {fill:rgb(12,34,56);width:24px;height:24px}
            body.dark nav svg {fill:rgb(210,220,230)}
            .bottom {display:flex;flex-direction:column;margin-top:auto;gap:8px}
            .bottom>* {min-height:40px;flex-shrink:0}
            </style><nav><button><svg></svg></button><div class="bottom">
            <button><svg></svg>Settings</button><span>BETA</span><button>Profile</button></div></nav>""")
        QTimer.singleShot(15000, loop.quit)
        loop.exec()
        self.assertEqual(loaded, [True])
        script = (Path(__file__).parents[1] /
                  "zapzap/features/browser/whatsapp/scripts/theme_controller.js").read_text()
        controller = script.split("    const QuickAccountsController =", 1)[1].split(
            "    const ThemeController =", 1)[0]
        controller = controller.replace("{quick_accounts_visible}", "true").replace(
            "{quick_accounts_icon}", '<svg viewBox="0 0 24 24"></svg>').replace(
            "{selector_label}", '"Account selector"').replace(
            "{selector_activity_label}", '"Notifications"')
        self.javascript(page, web_channel_source() +
                        "const QuickAccountsController =" + controller +
                        "QuickAccountsController.boot();" +
                        "new QWebChannel(qt.webChannelTransport,channel=>" +
                        "QuickAccountsController.setBridge(channel.objects.zapZapBridge));")
        self.wait_frames()
        self.javascript(page, "document.querySelector('[data-zapzap-component=quick-accounts]').click()")
        self.wait_frames()
        self.assertEqual(len(received), 1)
        self.assertGreater(received[0].width(), 0)
        snapshot = """(() => {
            const b=document.querySelector('[data-zapzap-component=quick-accounts]');
            return [document.querySelectorAll('[data-zapzap-component=quick-accounts]').length,
                getComputedStyle(b.querySelector('svg')).fill,
                b.querySelector('[data-zapzap-unread]').hidden];
        })()"""
        self.assertEqual(self.javascript(page, snapshot), [1, "rgb(12, 34, 56)", True])
        self.javascript(page, """
            const proxy = document.createElement('button');
            proxy.setAttribute('data-zapzap-component', 'compact-new-chat');
            proxy.innerHTML = '<svg style="fill:rgb(250,10,20);width:24px;height:24px"></svg>';
            document.querySelector('nav').prepend(proxy);
        """)
        self.wait_frames()
        self.assertEqual(self.javascript(page, snapshot), [1, "rgb(12, 34, 56)", True])
        # WhatsApp may highlight the current tab with generated CSS alone.
        self.javascript(page, """
            document.querySelector('nav>button:not([data-zapzap-component]) svg').style.fill = 'rgb(0,200,50)';
        """)
        self.wait_frames()
        self.assertEqual(self.javascript(page, snapshot), [1, "rgb(12, 34, 56)", True])
        self.javascript(page, "QuickAccountsController.setState(true,true); document.body.className='dark'")
        self.wait_frames()
        self.assertEqual(self.javascript(page, snapshot), [1, "rgb(210, 220, 230)", False])
        self.javascript(page, """
            window.clicked = null;
            QuickAccountsController.setBridge({open_recent_accounts:(...rect)=>window.clicked=rect});
            document.querySelector('[data-zapzap-component=quick-accounts]').click();
        """)
        rect = self.javascript(page, "window.clicked")
        self.assertEqual(len(rect), 4)
        self.assertGreater(rect[2], 0)
        self.javascript(page, "document.querySelector('[data-zapzap-component=quick-accounts]').remove()")
        self.wait_frames()
        self.assertEqual(self.javascript(page, snapshot)[0], 1)
        self.javascript(page, "QuickAccountsController.setState(false,true)")
        self.assertEqual(self.javascript(page, "document.querySelectorAll('[data-zapzap-component=quick-accounts]').length"), 0)
        self.javascript(page, "QuickAccountsController.setState(true,false)")
        self.assertEqual(self.javascript(page, snapshot)[2], True)
        # Preserve the old clipping regression: a measured slot within the rail
        # is allowed, but it must not cover native actions.
        self.javascript(page, "document.querySelector('.bottom').style.cssText='height:40px;overflow:hidden;flex-shrink:0'")
        self.wait_frames()
        self.assertTrue(self.javascript(page, """(() => {
            const b=document.querySelector('[data-zapzap-component=quick-accounts]');
            const r=b.getBoundingClientRect();
            return r.width>0 && r.left>=0 && r.right<=64 && r.top>=0 && r.bottom<=innerHeight &&
                b.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2));
        })()"""))
        self.javascript(page, """
            const nav=document.querySelector('nav');
            const rail=document.createElement('div'); rail.id='plain-rail';
            rail.style.cssText='display:flex;flex-direction:column;width:64px;height:100vh';
            while(nav.firstChild) rail.appendChild(nav.firstChild);
            nav.replaceWith(rail);
        """)
        self.wait_frames()
        self.assertEqual(self.javascript(page,
            "QuickAccountsController.findQuickAccountsMountPoint().id"), "plain-rail")
        # No arbitrary floating fallback when WhatsApp's rail disappears.
        self.javascript(page, "document.querySelector('#plain-rail').remove()")
        self.wait_frames()
        self.assertEqual(self.javascript(page, "document.querySelectorAll('[data-zapzap-component=quick-accounts]').length"), 0)

    def test_webchannel_bridge_maps_zoom_and_ignores_disabled_or_shutdown_requests(self):
        view = WebView(User(id="bridge", enable=False), 1)
        self.addCleanup(lambda: sip.delete(view))
        view.resize(800, 600)
        view.whatsapp_page = view.page()
        view._setup_web_channel()
        view.setZoomFactor(1.5)
        view.set_integrated_selector_state(True, False)
        received = []
        view.integrated_selector_requested.connect(received.append)
        bridge = view._web_channel_bridge
        bridge.open_recent_accounts(10, 20, 40, 40)
        self.assertEqual(received, [QRect(view.mapToGlobal(QRect(15,30,60,60).topLeft()),
                                        QRect(15,30,60,60).size())])
        bridge.open_recent_accounts(-500, -500, 40, 40)
        self.assertEqual(len(received), 1)
        view.set_integrated_selector_state(False, True)
        bridge.open_recent_accounts(10, 20, 40, 40)
        view._integrated_selector_enabled = True
        view._shutting_down = True
        bridge.open_recent_accounts(10, 20, 40, 40)
        self.assertEqual(len(received), 1)

    def test_selector_skips_rail_scans_while_hidden_or_for_conversation_updates(self):
        from pathlib import Path
        view = WebView(User(id="dom-idle", enable=False), 1)
        self.addCleanup(lambda: sip.delete(view))
        view.resize(800, 600)
        view.show()
        page = view.page()
        loop = QEventLoop()
        loaded = []
        page.loadFinished.connect(lambda ok: (loaded.append(ok), loop.quit()))
        page.setHtml("""<style>body {margin:0;display:flex}
            nav {display:flex;flex-direction:column;width:64px;height:100vh}</style>
            <nav><button>Chats</button></nav><div id="side"><button>Row</button></div>
            <div id="main"><footer><div contenteditable="true"></div></footer></div>""")
        QTimer.singleShot(15000, loop.quit)
        loop.exec()
        self.assertEqual(loaded, [True])
        script = (Path(__file__).parents[1] /
                  "zapzap/features/browser/whatsapp/scripts/theme_controller.js").read_text()
        controller = script.split("    const QuickAccountsController =", 1)[1].split(
            "    const ThemeController =", 1)[0]
        controller = controller.replace("{quick_accounts_visible}", "false").replace(
            "{quick_accounts_icon}", '<svg viewBox="0 0 24 24"></svg>').replace(
            "{selector_label}", '"Account selector"').replace(
            "{selector_activity_label}", '"Notifications"')
        self.javascript(page, "window.QuickAccountsController =" + controller +
                        "QuickAccountsController.boot();" +
                        "window.scans = 0;" +
                        "const find = QuickAccountsController.findQuickAccountsMountPoint;" +
                        "QuickAccountsController.findQuickAccountsMountPoint = function () {" +
                        "window.scans++; return find.call(this); }; true")
        typing = """(() => {
            const editor = document.querySelector('#main [contenteditable]');
            for (let i = 0; i < 20; i++) {
                const span = document.createElement('span');
                span.textContent = 'x';
                editor.appendChild(span);
                editor.className = 'typing-' + i;
                document.querySelector('#side button').className = 'row-' + i;
            }
            return true;
        })()"""
        # A disabled selector must not scan the rail for any DOM change.
        self.javascript(page, typing)
        self.javascript(page, "document.body.appendChild(document.createElement('div')); true")
        self.wait_frames()
        self.assertEqual(self.javascript(page, "window.scans"), 0)
        self.assertEqual(self.javascript(page,
            "document.querySelectorAll('[data-zapzap-component=quick-accounts]').length"), 0)
        # Once visible, composer and chat-list updates still skip the scan.
        self.javascript(page, "QuickAccountsController.setState(true, false); true")
        self.wait_frames()
        self.assertEqual(self.javascript(page,
            "document.querySelectorAll('[data-zapzap-component=quick-accounts]').length"), 1)
        self.javascript(page, "window.scans = 0; true")
        self.javascript(page, typing)
        self.wait_frames()
        self.assertEqual(self.javascript(page, "window.scans"), 0)
        # Layout changes outside those areas still reach the selector.
        self.javascript(page, "document.body.appendChild(document.createElement('div')); true")
        self.wait_frames()
        self.assertGreater(self.javascript(page, "window.scans"), 0)


class WebViewEventFilterTests(QtTestCase):
    def test_unrelated_events_skip_widget_ancestry_checks(self):
        from unittest.mock import Mock
        from PyQt6.QtCore import QEvent
        from PyQt6.QtGui import QKeyEvent
        owner = Mock()
        event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_A, Qt.KeyboardModifier.NoModifier)
        self.assertFalse(WebView.eventFilter(owner, object(), event))
        self.assertFalse(WebView.eventFilter(owner, object(), QEvent(QEvent.Type.UpdateRequest)))
        owner.isAncestorOf.assert_not_called()
        owner.clear_download_directory.assert_not_called()


class ThemeContextDiscoveryWebTests(QtTestCase):
    javascript = IntegratedSelectorWebTests.javascript

    def test_theme_context_is_found_in_a_hidden_background_account(self):
        import json
        from pathlib import Path
        from PyQt6.QtWidgets import QStackedWidget
        from PyQt6.QtWebEngineWidgets import QWebEngineView
        stack = QStackedWidget()
        self.addCleanup(lambda: sip.delete(stack))
        front, background = QWebEngineView(), QWebEngineView()
        stack.addWidget(front)
        stack.addWidget(background)
        stack.resize(400, 300)
        stack.show()
        page = background.page()
        loop = QEventLoop()
        page.loadFinished.connect(loop.quit)
        page.setHtml("<div id='app'></div>")
        QTimer.singleShot(15000, loop.quit)
        loop.exec()
        self.assertEqual(self.javascript(page, "document.visibilityState"), "hidden")
        script = (Path(__file__).parents[1] /
                  "zapzap/features/browser/whatsapp/scripts/theme_controller.js").read_text()
        for key, value in {
            "{quick_accounts_visible}": "false",
            "{quick_accounts_icon}": "<svg></svg>",
            "{selector_label}": json.dumps("Account selector"),
            "{selector_activity_label}": json.dumps("Notifications"),
            "{current_color_scheme}": "light",
        }.items():
            script = script.replace(key, value)
        self.javascript(page, """
            window.require = (name) => name === 'WAWebSettingsFBT'
                ? {themeTitle: () => 'Theme'}
                : {getTheme: () => 'light', setTheme() {},
                   getSystemThemeMode: () => false, setSystemThemeMode() {}};
            true""")
        self.javascript(page, script + ";true")
        # WhatsApp mounts its React tree after the controller boots.
        self.javascript(page, """
            const node = document.createElement('div');
            node['__reactFiber$test'] = {memoizedProps: {value: {
                setTheme() {}, setSystemThemeMode() {}}}};
            document.getElementById('app').appendChild(node);
            true""")
        # Hidden pages align timers to one-second wake-ups.
        loop = QEventLoop()
        QTimer.singleShot(2500, loop.quit)
        loop.exec()
        self.assertEqual(self.javascript(page, """[
            window._zapZapWAWebThemeController.is_ready(),
            window._zapZapWAWebThemeController.has_failed()]"""), [True, False])


class ThemeFallbackRecoveryWebTests(QtTestCase):
    """Exercise native fallback recovery through the real page and WebChannel."""

    javascript = IntegratedSelectorWebTests.javascript

    def setUp(self):
        for target, options in (
            ("zapzap.features.browser.web.page_controller."
             "PageController.apply_customizations", {}),
            ("zapzap.core.theme.theme_manager.ThemeManager."
             "get_current_color_scheme", {"return_value": Qt.ColorScheme.Dark}),
        ):
            mocked = patch(target, **options)
            mocked.start()
            self.addCleanup(mocked.stop)

    def _wait_until(self, condition):
        from time import monotonic
        from PyQt6.QtTest import QTest
        deadline = monotonic() + 5
        while not condition() and monotonic() < deadline:
            QTest.qWait(25)
        self.assertTrue(condition(), "Theme recovery did not finish")

    def _page(self):
        from unittest.mock import Mock
        from PyQt6.QtCore import QUrl
        from PyQt6.QtWebEngineCore import QWebEngineProfile, QWebEngineSettings
        from PyQt6.QtWebEngineWidgets import QWebEngineView
        from zapzap.features.browser.web.page_controller import PageController

        view = QWebEngineView()
        profile = QWebEngineProfile(view)
        page = PageController(profile, parent=view)
        view.whatsapp_page = page
        view.page_index = "theme-test"
        view.apply_theme = Mock(side_effect=page.apply_theme)
        view.load_page = Mock()
        view._sync_integrated_selector = Mock()
        view.setPage(page)
        session = WhatsAppSession(profile, page)
        view._whatsapp = lambda: session
        view._web_channel_bridge = None
        view._reapply_app_theme = lambda: WebView._reapply_app_theme(view)
        view._on_theme_controller_failure = (
            lambda message: WebView._on_theme_controller_failure(view, message)
        )
        view._on_quick_accounts_clicked = Mock()
        WebView._setup_web_channel(view)

        def close():
            view.setPage(None)
            sip.delete(page)
            sip.delete(profile)
            sip.delete(view)

        self.addCleanup(close)
        loaded = []
        loop = QEventLoop()
        page.loadFinished.connect(lambda ok: (loaded.append(ok), loop.quit()))
        page.setHtml("<div id='app'></div>", QUrl("https://web.whatsapp.com/"))
        QTimer.singleShot(15000, loop.quit)
        loop.exec()
        self.assertEqual(loaded, [True])
        self.dark_mode = QWebEngineSettings.WebAttribute.ForceDarkMode
        profile.settings().setAttribute(self.dark_mode, True)
        page._force_dark_mode_fallback_active = True
        self.javascript(page, """
            window.testTheme = 'light';
            window.testPrefs = {
                getTheme: () => window.testTheme,
                setTheme: value => { window.testTheme = value; },
                getSystemThemeMode: () => false,
                setSystemThemeMode() {},
            };
            window.require = name => name === 'WAWebSettingsFBT'
                ? {themeTitle: () => 'Theme'} : window.testPrefs;
            true
        """)
        return view, page, profile

    def _inject(self, page):
        import json
        from pathlib import Path
        script = (Path(__file__).parents[1] /
                  "zapzap/features/browser/whatsapp/scripts/theme_controller.js").read_text()
        for key, value in {
            "{quick_accounts_visible}": "false",
            "{quick_accounts_icon}": "<svg></svg>",
            "{selector_label}": json.dumps("Account selector"),
            "{selector_activity_label}": json.dumps("Notifications"),
            "{current_color_scheme}": "dark",
        }.items():
            script = script.replace(key, value)
        self.javascript(page, web_channel_source() + script + ";true")

    def _mount_context(self, page):
        self.javascript(page, """
            document.getElementById('app')['__reactFiber$themeTest'] = {
                memoizedProps: {value: {
                    setTheme: value => {
                        window.testPrefs.setTheme(value);
                        document.body.classList.toggle('dark', value === 'dark');
                    },
                    setSystemThemeMode() {},
                }},
            };
            document.getElementById('app').appendChild(document.createElement('div'));
            true
        """)

    def test_recovery_waits_for_context_after_webchannel_connects(self):
        view, page, profile = self._page()
        self._inject(page)
        self._wait_until(lambda: self.javascript(
            page, "Boolean(window._zapZapWAWebThemeController.bridge)"))
        self.assertFalse(self.javascript(
            page, "window._zapZapWAWebThemeController.is_ready()"))
        self.assertTrue(profile.settings().testAttribute(self.dark_mode))
        view.apply_theme.assert_not_called()

        with patch.object(
            page, "on_apply_theme_result", wraps=page.on_apply_theme_result
        ) as applied:
            page.apply_theme(None, Qt.ColorScheme.Dark)
            self._wait_until(lambda: applied.called)
            applied.assert_called_once_with(None)
        self.assertTrue(profile.settings().testAttribute(self.dark_mode))
        self.assertTrue(page._force_dark_mode_fallback_active)

        self._mount_context(page)
        self._wait_until(
            lambda: not profile.settings().testAttribute(self.dark_mode))
        self.assertFalse(page._force_dark_mode_fallback_active)
        self.assertEqual(self.javascript(page, "window.testTheme"), "dark")
        view.load_page.assert_not_called()

    def test_recovery_when_context_is_ready_before_webchannel_connects(self):
        view, page, profile = self._page()
        from PyQt6.QtWebEngineCore import QWebEngineProfile
        other_profile = QWebEngineProfile()
        self.addCleanup(lambda: sip.delete(other_profile))
        other_profile.settings().setAttribute(self.dark_mode, True)
        self._mount_context(page)
        self._inject(page)
        self._wait_until(
            lambda: not profile.settings().testAttribute(self.dark_mode))
        self.assertFalse(page._force_dark_mode_fallback_active)
        self.assertEqual(self.javascript(
            page, "[window.testTheme, document.body.classList.contains('dark')]"),
            ["dark", True])
        self.assertTrue(other_profile.settings().testAttribute(self.dark_mode))
        view.load_page.assert_not_called()

    def test_native_theme_failure_can_reenter_fallback_after_recovery(self):
        view, page, profile = self._page()
        self._mount_context(page)
        self._inject(page)
        self._wait_until(
            lambda: not profile.settings().testAttribute(self.dark_mode))
        self.javascript(page, """
            window._zapZapWAWebThemeController.ctx.setTheme = () => {
                throw new Error('synthetic unavailable theme API');
            };
            window.testTheme = 'light';
            true
        """)
        page.apply_theme(None, Qt.ColorScheme.Dark)
        self._wait_until(lambda: view.load_page.called)
        self.assertTrue(profile.settings().testAttribute(self.dark_mode))
        self.assertTrue(page._force_dark_mode_fallback_active)
        self.assertTrue(self.javascript(
            page, "window._zapZapWAWebThemeController.has_failed()"))
        page.apply_theme(None, Qt.ColorScheme.Dark)
        self.javascript(page, "true")
        view.load_page.assert_called_once_with()


class ThemeControllerObserverWebTests(QtTestCase):
    """Real WebEngine checks of the observers that theme_controller.js installs."""

    javascript = IntegratedSelectorWebTests.javascript
    wait_frames = IntegratedSelectorWebTests.wait_frames

    def _page(self, html):
        from PyQt6.QtWebEngineWidgets import QWebEngineView
        view = QWebEngineView()
        self.addCleanup(lambda: sip.delete(view))
        view.resize(800, 600)
        view.show()
        page = view.page()
        loop = QEventLoop()
        loaded = []
        page.loadFinished.connect(lambda ok: (loaded.append(ok), loop.quit()))
        page.setHtml(html)
        QTimer.singleShot(15000, loop.quit)
        loop.exec()
        self.assertEqual(loaded, [True])
        return page

    def _theme_script(self, selector_visible):
        import json
        from pathlib import Path
        script = (Path(__file__).parents[1] /
                  "zapzap/features/browser/whatsapp/scripts/theme_controller.js").read_text()
        for key, value in {
            "{quick_accounts_visible}": "true" if selector_visible else "false",
            "{quick_accounts_icon}": "<svg></svg>",
            "{selector_label}": json.dumps("Account selector"),
            "{selector_activity_label}": json.dumps("Notifications"),
            "{current_color_scheme}": "light",
        }.items():
            script = script.replace(key, value)
        return script

    def _boot(self, page, selector_visible=False):
        """Run the controller with a synthetic WhatsApp module registry and theme context."""
        self.javascript(page, """
            window.require = (name) => name === 'WAWebSettingsFBT'
                ? {themeTitle: () => 'Theme'}
                : {getTheme: () => 'light', setTheme() {},
                   getSystemThemeMode: () => false, setSystemThemeMode() {}};
            document.body['__reactFiber$test'] = {memoizedProps: {value: {
                setTheme() {}, setSystemThemeMode() {}}}};
            true""")
        self.javascript(page, self._theme_script(selector_visible) + ";true")
        self.wait_frames()
        self.assertEqual(self.javascript(page, """[
            window._zapZapWAWebThemeController.is_ready(),
            window._zapZapWAWebThemeController.has_failed()]"""), [True, False])

    def test_theme_option_is_removed_when_whatsapp_inserts_its_settings_panel(self):
        theme_items = "document.querySelectorAll('[aria-label=\"Theme\"]').length"
        page = self._page(
            "<button aria-label='Theme'></button><div id='chats'></div>")
        self._boot(page)
        # The option already on the page is removed when the controller installs.
        self.assertEqual(self.javascript(page, theme_items), 0)
        self.javascript(page, """
            window.queries = 0;
            const query = document.querySelector;
            document.querySelector = function (...args) {
                window.queries++;
                return query.apply(this, args);
            };
            true""")
        # Unrelated insertions never scan the page.
        self.javascript(page, """
            document.getElementById('chats').appendChild(document.createElement('div'));
            true""")
        self.wait_frames()
        self.assertEqual(self.javascript(page, "window.queries"), 0)
        # The item itself is the inserted node.
        self.javascript(page, """
            const item = document.createElement('button');
            item.setAttribute('aria-label', 'Theme');
            document.body.appendChild(item);
            true""")
        self.wait_frames()
        self.assertEqual(self.javascript(page, theme_items), 0)
        # The item is nested inside the inserted settings panel.
        self.javascript(page, """
            const panel = document.createElement('div');
            panel.id = 'settings';
            panel.innerHTML = '<section><button aria-label="Chats"></button>' +
                '<div><button aria-label="Theme"></button></div></section>';
            document.body.appendChild(panel);
            true""")
        self.wait_frames()
        self.assertEqual(self.javascript(page, theme_items), 0)
        self.assertEqual(self.javascript(page,
            "document.querySelectorAll('#settings [aria-label=\"Chats\"]').length"), 1)
        # A panel inserted a second time is handled as well.
        self.javascript(page, """
            document.getElementById('settings').remove();
            const again = document.createElement('div');
            again.innerHTML = '<button aria-label="Theme"></button>';
            document.body.appendChild(again);
            true""")
        self.wait_frames()
        self.assertEqual(self.javascript(page, theme_items), 0)

    def _track_selector_observers(self, page):
        """Record the observers of the selector, which are the only ones filtering aria-selected."""
        self.javascript(page, """(() => {
            window.selectorObservers = new Set();
            const observe = MutationObserver.prototype.observe;
            const disconnect = MutationObserver.prototype.disconnect;
            MutationObserver.prototype.observe = function (target, options) {
                if (((options && options.attributeFilter) || []).includes('aria-selected')) {
                    window.selectorObservers.add(this);
                }
                return observe.call(this, target, options);
            };
            MutationObserver.prototype.disconnect = function () {
                window.selectorObservers.delete(this);
                return disconnect.call(this);
            };
            return true;
        })()""")

    def test_selector_observer_is_connected_only_while_the_selector_is_enabled(self):
        buttons = ("document.querySelectorAll("
                   "'[data-zapzap-component=quick-accounts]').length")
        observers = "window.selectorObservers.size"
        controller = "window._zapZapQuickAccountsController"
        page = self._page(
            "<style>body {margin:0} nav {display:flex;flex-direction:column;"
            "width:64px;height:100vh}</style><nav><button>Chats</button></nav>")
        self._track_selector_observers(page)
        self._boot(page, selector_visible=False)
        # Disabled by default: nothing observes the page and no button exists.
        self.assertEqual(self.javascript(page, observers), 0)
        self.javascript(page, "document.body.className = 'dark'; true")
        self.wait_frames()
        self.assertEqual(self.javascript(page, observers), 0)
        self.assertEqual(self.javascript(page, buttons), 0)
        # Enabling shows the button and connects one observer, however often it is told.
        self.javascript(page, f"{controller}.setState(true, false); true")
        self.javascript(page, f"{controller}.setState(true, true); true")
        self.wait_frames()
        self.assertEqual(self.javascript(page, observers), 1)
        self.assertEqual(self.javascript(page, buttons), 1)
        # The button returns after WhatsApp rebuilds the rail.
        self.javascript(page, """
            const button = document.querySelector('[data-zapzap-component=quick-accounts]');
            window.slot = button.parentElement;
            button.remove();
            true""")
        self.wait_frames()
        self.assertEqual(self.javascript(page, buttons), 1)
        self.assertTrue(self.javascript(page, "document.querySelector("
            "'[data-zapzap-component=quick-accounts]').parentElement === window.slot"))
        # Disabling removes the button and disconnects the observer.
        self.javascript(page, f"{controller}.setState(false, false); true")
        self.assertEqual(self.javascript(page, observers), 0)
        self.assertEqual(self.javascript(page, buttons), 0)
        self.javascript(page, "document.body.className = 'light'; true")
        self.wait_frames()
        self.assertEqual(self.javascript(page, buttons), 0)
        # Enabling again reconnects exactly one observer.
        self.javascript(page, f"{controller}.setState(true, false); true")
        self.wait_frames()
        self.assertEqual(self.javascript(page, observers), 1)
        self.assertEqual(self.javascript(page, buttons), 1)

    def test_selector_observer_is_connected_at_start_when_the_selector_is_enabled(self):
        page = self._page(
            "<style>body {margin:0} nav {display:flex;flex-direction:column;"
            "width:64px;height:100vh}</style><nav><button>Chats</button></nav>")
        self._track_selector_observers(page)
        self._boot(page, selector_visible=True)
        self.assertEqual(self.javascript(page, "window.selectorObservers.size"), 1)
        self.assertEqual(self.javascript(page, "document.querySelectorAll("
            "'[data-zapzap-component=quick-accounts]').length"), 1)

    def test_visible_selector_limits_observation_and_recovers_after_rail_replacement(self):
        page = self._page(
            "<style>body {margin:0} nav {display:flex;flex-direction:column;"
            "width:64px;height:100vh}</style><section></section><main></main>")
        self.javascript(page, """(() => {
            window.subtrees = [];
            const observe = MutationObserver.prototype.observe;
            MutationObserver.prototype.observe = function (target, options) {
                if (options.subtree && options.attributeFilter?.includes('aria-selected')) {
                    window.subtrees.push(target.tagName);
                }
                return observe.call(this, target, options);
            };
            return true;
        })()""")
        self._boot(page, selector_visible=True)
        self.assertEqual(self.javascript(page, "window.subtrees"), ["HTML"])
        self.javascript(page, """
            document.querySelector('section').innerHTML =
                '<nav><button>Chats</button></nav>'; true""")
        self.wait_frames()
        self.assertEqual(self.javascript(page, "window.subtrees"), ["HTML", "NAV"])
        self.javascript(page, """
            document.querySelector('section').outerHTML =
                '<section><nav><button>New</button></nav></section>'; true""")
        self.wait_frames()
        self.assertEqual(self.javascript(page, "window.subtrees"), ["HTML", "NAV", "NAV"])
        self.assertEqual(self.javascript(page, """
            document.querySelector('main').append('message');
            window._zapZapQuickAccountsController.observer.takeRecords().length
        """), 0)
        self.assertEqual(self.javascript(page, "document.querySelectorAll("
            "'[data-zapzap-component=quick-accounts]').length"), 1)
