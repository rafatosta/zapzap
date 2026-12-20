"""Single-column sidebar: state contract, injected script and Qt layout."""

from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from PyQt6 import sip
from PyQt6.QtCore import QEventLoop, QTimer, QUrl, pyqtSignal
from PyQt6.QtWebEngineWidgets import QWebEngineView

from qt_test_case import QtTestCase
from tools.memory.stub_webview import StubWebView
from zapzap.app.main_window_controller import MainWindowController
from zapzap.assets.icons.system_icon import SystemIcon
from zapzap.assets.icons.user_icon import UserIcon
from zapzap.core.config.settings.appearance import AppearanceSettings
from zapzap.features.accounts.domain.user import User
from zapzap.features.browser.whatsapp import commands
from zapzap.features.browser.whatsapp.page_scripts import read_script

WEBENGINE_TIMEOUT_MS = 15000

COMPLETE = {
    "available": True,
    "found": list(commands.NATIVE_DESTINATIONS),
    "active": "chats",
    "counts": {"chats": 3},
}


class NativeNavigationStateTests(unittest.TestCase):

    def test_complete_report_is_available(self):
        state = commands.native_navigation_state(json.dumps(COMPLETE))
        self.assertTrue(state["available"])
        self.assertEqual(state["active"], "chats")
        self.assertEqual(state["counts"], {"chats": 3})
        self.assertEqual(state["found"], commands.NATIVE_DESTINATIONS)

    def test_missing_required_destination_is_never_available(self):
        report = dict(COMPLETE, found=[d for d in COMPLETE["found"] if d != "calls"])
        self.assertFalse(commands.native_navigation_state(json.dumps(report))["available"])

    def test_optional_destinations_may_be_missing(self):
        report = dict(COMPLETE, found=list(commands.REQUIRED_NATIVE_DESTINATIONS))
        state = commands.native_navigation_state(json.dumps(report))
        self.assertTrue(state["available"])
        self.assertNotIn("meta_ai", state["found"])

    def test_junk_is_dropped_and_means_not_available(self):
        for raw in (None, "", "not json", "[]", json.dumps({"available": "yes"})):
            with self.subTest(raw=raw):
                state = commands.native_navigation_state(raw)
                self.assertFalse(state["available"])
                self.assertEqual(state["found"], ())
        report = dict(
            COMPLETE,
            found=COMPLETE["found"] + ["<script>"],
            active="<script>",
            counts={"chats": True, "calls": -2, "status": 10**9, "x": 4},
        )
        state = commands.native_navigation_state(json.dumps(report))
        self.assertNotIn("<script>", state["found"])
        self.assertIsNone(state["active"])
        self.assertEqual(state["counts"], {"status": 9999})

    def test_commands_only_accept_known_destinations(self):
        self.assertIn('open("calls")', commands.open_native_destination("calls"))
        with self.assertRaises(ValueError):
            commands.open_native_destination('x"); alert(1); ("')
        self.assertTrue(commands.set_native_navigation_enabled(0).endswith("(false);"))
        placeholders = commands.native_navigation_placeholders(True)
        self.assertEqual(placeholders["{enabled}"], "true")
        self.assertEqual(
            json.loads(placeholders["{required}"]),
            list(commands.REQUIRED_NATIVE_DESTINATIONS),
        )

    def test_downloads_and_update_icons_differ(self):
        self.assertNotEqual(
            SystemIcon.SVG_ICONS["download"], SystemIcon.SVG_ICONS["update_available"]
        )


RAIL_PAGE = """
<html><body style="margin:0"><div id="app" style="display:flex">
  <header style="width:64px;height:100vh;display:flex;flex-direction:column">
    <div data-navbar-item="true" role="button" aria-pressed="true"><span data-icon="chats-filled"></span>3</div>
    <div data-navbar-item="true" role="button"><span data-icon="calls-refreshed"></span></div>
    <div data-navbar-item="true" role="button"><span data-icon="status-refreshed"></span></div>
    <div data-navbar-item="true" role="button"><span data-icon="newsletter-outline"></span></div>
    <div data-navbar-item="true" role="button"><span data-icon="community-refreshed-32"></span></div>
    <div data-navbar-item="true" role="button"><span data-icon="settings-refreshed"></span></div>
    <div data-navbar-item="true" role="button" id="profile"><img alt=""></div>
  </header>
  <div id="side" style="flex:1">Synthetic chat list</div>
</div></body></html>
"""


class NativeNavigationScriptTests(QtTestCase):
    """The script on a synthetic DOM: contract only, not WhatsApp itself."""

    def javascript(self, page, script):
        result = []
        loop = QEventLoop()
        page.runJavaScript(script, lambda value: (result.append(value), loop.quit()))
        QTimer.singleShot(WEBENGINE_TIMEOUT_MS, loop.quit)
        loop.exec()
        self.assertEqual(len(result), 1)
        return result[0]

    def wait_frames(self):
        loop = QEventLoop()
        QTimer.singleShot(250, loop.quit)
        loop.exec()

    def load(self, html, *, bridge=True):
        view = QWebEngineView()
        self.addCleanup(lambda: sip.delete(view))
        view.resize(800, 600)
        view.show()
        page = view.page()
        loop = QEventLoop()
        page.loadFinished.connect(lambda _ok: loop.quit())
        QTimer.singleShot(WEBENGINE_TIMEOUT_MS, loop.quit)
        page.setHtml(html, QUrl("http://localhost/"))
        loop.exec()
        if bridge:
            self.javascript(page, """
                window.__reports = [];
                window._zapZapBridge = {
                    on_native_navigation_state(payload) { window.__reports.push(payload); },
                };
                true;
            """)
        page.runJavaScript(read_script(
            "native_navigation.js", commands.native_navigation_placeholders(True)))
        self.wait_frames()
        return page

    def last_state(self, page):
        raw = self.javascript(page, "window.__reports[window.__reports.length - 1] || ''")
        return commands.native_navigation_state(raw), json.loads(raw)

    def hidden(self, page):
        return self.javascript(
            page,
            "document.querySelector('header').getAttribute('data-zapzap-native-nav') === 'hidden'"
            " && getComputedStyle(document.querySelector('header')).display === 'none'",
        )

    def test_complete_column_is_hidden_and_reported_without_page_text(self):
        page = self.load(RAIL_PAGE)
        state, raw = self.last_state(page)

        self.assertTrue(state["available"])
        self.assertEqual(state["active"], "chats")
        self.assertEqual(state["counts"], {"chats": 3})
        self.assertTrue(self.hidden(page))
        self.assertNotIn("Synthetic", json.dumps(raw))

    def test_missing_or_unknown_button_keeps_the_column(self):
        for html in (
            RAIL_PAGE.replace("calls-refreshed", "mystery"),
            RAIL_PAGE.replace(
                '<div data-navbar-item="true" role="button" id="profile">',
                '<div data-navbar-item="true" role="button"><span data-icon="new-thing"></span></div>'
                '<div data-navbar-item="true" role="button" id="profile">',
            ),
        ):
            with self.subTest(html=html[:0]):
                page = self.load(html)
                state, _raw = self.last_state(page)
                self.assertFalse(state["available"])
                self.assertFalse(self.hidden(page))

    def test_without_bridge_the_column_is_never_hidden(self):
        page = self.load(RAIL_PAGE, bridge=False)
        self.assertFalse(self.hidden(page))

    def test_column_comes_back_when_disabled_or_when_whatsapp_changes(self):
        page = self.load(RAIL_PAGE)
        self.assertTrue(self.hidden(page))

        self.javascript(page, commands.set_native_navigation_enabled(False))
        self.wait_frames()
        self.assertFalse(self.hidden(page))

        self.javascript(page, commands.set_native_navigation_enabled(True))
        self.wait_frames()
        self.assertTrue(self.hidden(page))

        # A later build drops a destination: the column must reappear.
        self.javascript(page, "document.querySelector('[data-icon=status-refreshed]').closest('[role=button]').remove()")
        self.wait_frames()
        self.assertFalse(self.hidden(page))

    def test_open_clicks_the_hidden_native_button(self):
        page = self.load(RAIL_PAGE)
        self.javascript(page, """
            window.__clicked = [];
            document.querySelectorAll('[data-navbar-item]').forEach((item, index) =>
                item.addEventListener('click', () => window.__clicked.push(index)));
            true;
        """)
        self.assertTrue(self.javascript(page, commands.open_native_destination("calls")))
        self.assertTrue(self.javascript(page, commands.open_native_destination("profile")))
        self.assertFalse(self.javascript(page, commands.open_native_destination("meta_ai")))
        self.assertEqual(self.javascript(page, "window.__clicked"), [1, 6])


class NavigationWebView(StubWebView):
    native_navigation_changed = pyqtSignal(object)

    def __init__(self, user, page_index, parent=None):
        super().__init__(user, page_index, parent)
        self.native_navigation = commands.native_navigation_state(None)
        self.opened = []
        self.unified_states = []

    def report(self, state):
        self.native_navigation = commands.native_navigation_state(json.dumps(state))
        self.native_navigation_changed.emit(self.native_navigation)

    def open_native_destination(self, destination):
        self.opened.append(destination)
        return True

    def set_unified_sidebar_enabled(self, enabled):
        self.unified_states.append(enabled)


class UnifiedSidebarLayoutTests(QtTestCase):

    def setUp(self):
        counter = patch(
            "zapzap.features.browser.shell.browser_controller."
            "SysTrayManager.set_number_notifications"
        )
        counter.start()
        self.addCleanup(counter.stop)
        settings = AppearanceSettings()
        enabled, pinned = settings.unified_sidebar_enabled, settings.unified_sidebar_pinned
        self.addCleanup(self._restore, enabled, pinned)
        settings.unified_sidebar_enabled = True
        settings.unified_sidebar_pinned = ["communities"]

    @staticmethod
    def _restore(enabled, pinned):
        settings = AppearanceSettings()
        settings.unified_sidebar_enabled = enabled
        settings.unified_sidebar_pinned = pinned

    def _window(self):
        users = [
            User(id=name, name=name, icon=UserIcon.ICON_DEFAULT, enable=True)
            for name in ("first", "second")
        ]
        window = MainWindowController(
            webview_factory=NavigationWebView,
            user_provider=lambda: users,
        )
        self.addCleanup(window.browser.shutdown)
        self.addCleanup(window.deleteLater)
        return window

    @staticmethod
    def shown(browser):
        layout = browser.layout_2
        return [
            layout.itemAt(index).widget()
            for index in range(layout.count())
            if layout.itemAt(index).widget() is not None
        ]

    def test_fallback_layout_until_the_page_finds_every_destination(self):
        browser = self._window().browser
        sidebar = browser.sidebar
        shown = self.shown(browser)

        self.assertIn(browser.btn_new_account, shown)
        self.assertIn(sidebar.btn_more, shown)
        self.assertNotIn(sidebar.destination_buttons["chats"], shown)
        self.assertNotIn(sidebar.btn_profile, shown)
        # Rare actions moved to "More"; WhatsApp already has "New chat".
        for button in (browser.btn_new_chat, browser.btn_new_chat_number,
                       browser.btn_whatsapp_lock, browser.btn_donations,
                       browser.btn_downloads):
            self.assertNotIn(button, shown)
        self.assertTrue(browser.account_runtimes()[0].button._show_unread_count)

    def test_destinations_follow_the_current_account(self):
        browser = self._window().browser
        sidebar = browser.sidebar
        first = browser.webview_for_user_id("first")
        second = browser.webview_for_user_id("second")

        first.report(COMPLETE)
        shown = self.shown(browser)
        names = [sidebar.destination_buttons[name] for name in ("chats", "calls", "status", "communities")]
        self.assertEqual(shown[:4], names)
        self.assertNotIn(sidebar.destination_buttons["channels"], shown)
        self.assertNotIn(browser.btn_new_account, shown)
        self.assertEqual(shown[-1], sidebar.btn_profile)
        self.assertTrue(sidebar.destination_buttons["chats"].isChecked())
        self.assertEqual(sidebar.destination_buttons["chats"].count, 3)

        sidebar.destination_buttons["calls"].click()
        self.assertEqual(first.opened, ["calls"])

        # The second account has not found its navigation: fallback again.
        browser.activate_account("second")
        self.assertIn(browser.btn_new_account, self.shown(browser))
        second.report(COMPLETE)
        self.assertNotIn(browser.btn_new_account, self.shown(browser))

    def test_more_menu_pins_items_and_persists_ids(self):
        browser = self._window().browser
        browser.webview_for_user_id("first").report(COMPLETE)
        unified = browser.unified_sidebar

        menu = unified.build_more_menu()
        self.addCleanup(menu.deleteLater)
        names = [action.objectName() for action in menu.actions()]
        for expected in ("more_channels", "more_settings", "more_new_chat_number",
                         "more_whatsapp_lock", "more_grid_view", "more_new_account",
                         "more_downloads", "more_donations"):
            self.assertIn(expected, names)

        pins = menu.findChild(type(menu), "unified_sidebar_pin_menu")
        pin = next(a for a in pins.actions() if a.objectName() == "pin_whatsapp_lock")
        pin.setChecked(True)
        self.assertIn("whatsapp_lock", AppearanceSettings().unified_sidebar_pinned)
        self.assertIn(browser.btn_whatsapp_lock, self.shown(browser))

        unpin = next(a for a in pins.actions() if a.objectName() == "pin_communities")
        unpin.setChecked(False)
        self.assertNotIn(
            browser.sidebar.destination_buttons["communities"], self.shown(browser)
        )

    def test_downloads_appear_only_while_active(self):
        browser = self._window().browser
        self.assertNotIn(browser.btn_downloads, self.shown(browser))

        browser.set_downloads_active(True)
        self.assertIn(browser.btn_downloads, self.shown(browser))
        self.assertIs(browser.downloads_anchor(), browser.btn_downloads)

        browser.set_downloads_active(False)
        # A finished download lingers so the file can still be opened.
        self.assertIn(browser.btn_downloads, self.shown(browser))
        browser.unified_sidebar._downloads_linger.stop()
        browser.unified_sidebar.apply()
        self.assertNotIn(browser.btn_downloads, self.shown(browser))

    def test_turning_the_preference_off_restores_the_original_layout(self):
        browser = self._window().browser
        first = browser.webview_for_user_id("first")
        first.report(COMPLETE)

        browser.set_unified_sidebar_enabled(False)
        shown = self.shown(browser)

        self.assertEqual(first.unified_states, [False])
        self.assertNotIn(browser.sidebar.btn_more, shown)
        self.assertNotIn(browser.sidebar.destination_buttons["chats"], shown)
        for button in (browser.btn_new_account, browser.btn_new_chat,
                       browser.btn_whatsapp_lock, browser.btn_downloads,
                       browser.btn_open_settings):
            self.assertIn(button, shown)
        self.assertFalse(browser.account_runtimes()[0].button._show_unread_count)


class UnifiedSidebarSettingsTests(QtTestCase):

    def test_enabled_by_default_and_pins_keep_only_clean_ids(self):
        settings = AppearanceSettings()
        enabled, pinned = settings.unified_sidebar_enabled, settings.unified_sidebar_pinned
        self.addCleanup(setattr, settings, "unified_sidebar_enabled", enabled)
        self.addCleanup(setattr, settings, "unified_sidebar_pinned", pinned)

        self.assertEqual(AppearanceSettings._UNIFIED_SIDEBAR_ENABLED[1], True)
        self.assertEqual(AppearanceSettings._UNIFIED_SIDEBAR_PINNED[1], ["communities"])

        settings.unified_sidebar_pinned = ["grid_view", "grid_view", 3, "", "media"]
        self.assertEqual(settings.unified_sidebar_pinned, ["grid_view", "media"])
        settings.unified_sidebar_pinned = []
        self.assertEqual(settings.unified_sidebar_pinned, [])
        settings.unified_sidebar_pinned = ["donations"]
        self.assertEqual(settings.unified_sidebar_pinned, ["donations"])


if __name__ == "__main__":
    unittest.main()
