"""Contract of the manual WhatsApp Web smoke test (tools/whatsapp_smoke.py).

The smoke test itself needs a real logged-in session; here its probe runs on
a synthetic page, so this only proves the probe and the verdict logic.
"""

from PyQt6 import sip
from PyQt6.QtCore import QEventLoop, QTimer, QUrl
from PyQt6.QtWebEngineCore import QWebEnginePage

from qt_test_case import QtTestCase
from tools.whatsapp_smoke import (
    CHECKS,
    FAIL,
    NATIVE_DESTINATIONS,
    OK,
    OPTIONAL_NATIVE_DESTINATIONS,
    PROBE_SCRIPT,
    SKIP,
    WARN,
    evaluate,
    exit_code,
    native_navigation_placeholders,
)
from zapzap.features.browser.whatsapp import commands
from zapzap.features.browser.whatsapp.page_scripts import read_script

WEBENGINE_TIMEOUT_MS = 15000

LOGGED_IN_PAGE = """
<html><head><title>(2) WhatsApp</title></head><body><div id="app">
  <header style="position:fixed;left:0;top:0;width:64px;height:100vh">
    <div data-navbar-item="true" role="button"><span data-icon="chats-filled"></span>3</div>
    <div data-navbar-item="true" role="button"><span data-icon="calls-refreshed"></span></div>
    <div data-navbar-item="true" role="button"><span data-icon="status-refreshed"></span></div>
    <div data-navbar-item="true" role="button"><span data-icon="newsletter-outline"></span></div>
    <div data-navbar-item="true" role="button"><span data-icon="community-refreshed-32"></span></div>
    <div data-navbar-item="true" role="button"><span data-icon="wds-ic-meta-ai"></span></div>
    <div data-navbar-item="true" role="button"><span data-icon="media-outline"></span></div>
    <div data-navbar-item="true" role="button"><span data-icon="settings-refreshed"></span></div>
    <div data-navbar-item="true" role="button"><img alt=""></div>
  </header>
  <div id="side">
    <header data-testid="chatlist-header"><img src="http://127.0.0.1/a.png"></header>
    <div data-testid="chat-list-filters"></div>
    <div role="grid">
      <div role="row"><div data-testid="cell-frame-container">
        <span title="Synthetic chat"></span>
        <span data-testid="icon-unread-count">2</span>
      </div></div>
    </div>
  </div>
  <div id="main">
    <div data-id="synthetic-message"></div>
    <footer><div contenteditable="true" data-lexical-editor="true"></div></footer>
  </div>
</div></body></html>
"""


class WhatsAppSmokeProbeTests(QtTestCase):
    def run_probe(self, html):
        page = QWebEnginePage()
        self.addCleanup(sip.delete, page)
        loop = QEventLoop()
        page.loadFinished.connect(lambda _ok: loop.quit())
        QTimer.singleShot(WEBENGINE_TIMEOUT_MS, loop.quit)
        page.setHtml(html, QUrl("http://localhost/"))
        loop.exec()
        page.runJavaScript(read_script(
            "native_navigation.js", native_navigation_placeholders()))

        result = {}

        def store(value):
            result["probe"] = value
            loop.quit()

        page.runJavaScript(PROBE_SCRIPT, store)
        QTimer.singleShot(WEBENGINE_TIMEOUT_MS, loop.quit)
        loop.exec()
        self.assertIn("probe", result, "probe did not return")
        return result["probe"]

    def test_probe_returns_only_counts_and_booleans(self):
        probe = self.run_probe(LOGGED_IN_PAGE)

        self.assertTrue(probe["chat_open"])
        self.assertEqual(probe["title_unread"], 2)
        self.assertEqual(set(probe["values"]) - {"theme_controller_failed"},
                         {check.key for check in CHECKS})
        for key, value in probe["values"].items():
            with self.subTest(key=key):
                self.assertIsInstance(value, (bool, int, float))

    def test_synthetic_page_passes_every_dom_check(self):
        rows = evaluate(self.run_probe(LOGGED_IN_PAGE))
        statuses = {check.key: status for check, status, _ in rows}

        # A synthetic page has no WhatsApp modules or theme controller.
        for key in ("require", "prefs_module", "settings_fbt_module",
                    "theme_controller_ready"):
            self.assertEqual(statuses.pop(key), FAIL)
        self.assertEqual(set(statuses.values()), {OK})

    def test_navigation_checks_fail_when_a_button_is_missing_or_unknown(self):
        missing_calls = LOGGED_IN_PAGE.replace("calls-refreshed", "mystery-icon")
        statuses = {
            check.key: status
            for check, status, _ in evaluate(self.run_probe(missing_calls))
        }
        self.assertEqual(statuses["native_nav_calls"], FAIL)
        self.assertEqual(statuses["native_nav_no_unknown"], FAIL)
        self.assertEqual(statuses["native_nav_chats"], OK)

    def test_probe_finds_the_navigation_column(self):
        page_probe = self.run_probe(LOGGED_IN_PAGE)
        self.assertTrue(page_probe["values"]["native_nav_rail"])

    def test_landing_page_is_not_a_logged_in_chat_list(self):
        probe = self.run_probe(
            '<html><body><div id="app"><canvas aria-label="QR"></canvas></div></body></html>'
        )

        self.assertTrue(probe["landing"])
        self.assertFalse(probe["values"]["side"])


class WhatsAppSmokeVerdictTests(QtTestCase):
    def test_destination_lists_match_the_application(self):
        self.assertEqual(NATIVE_DESTINATIONS, commands.NATIVE_DESTINATIONS)
        self.assertEqual(
            tuple(
                destination for destination in NATIVE_DESTINATIONS
                if destination not in OPTIONAL_NATIVE_DESTINATIONS
            ),
            commands.REQUIRED_NATIVE_DESTINATIONS,
        )

    def test_missing_optional_destination_only_warns(self):
        values = {check.key: True for check in CHECKS}
        values.update(native_nav_meta_ai=False, native_nav_media=False)
        rows = evaluate({"values": values, "chat_open": True, "title_unread": 1})
        statuses = {check.key: status for check, status, _ in rows}
        self.assertEqual(statuses["native_nav_meta_ai"], WARN)
        self.assertEqual(statuses["native_nav_media"], WARN)
        self.assertEqual(exit_code(rows), 0)

    def test_conversation_and_unread_checks_are_skipped_when_not_applicable(self):
        values = {check.key: True for check in CHECKS}
        values.update(main=False, composer=False, unread_badge=0)
        rows = evaluate({"values": values, "chat_open": False, "title_unread": 0})
        statuses = {check.key: status for check, status, _ in rows}

        for key in ("main", "composer", "composer_lexical", "msg_container", "unread_badge"):
            self.assertEqual(statuses[key], SKIP)
        self.assertEqual(exit_code(rows), 0)

    def test_missing_optional_hook_warns_and_missing_required_hook_fails(self):
        values = {check.key: True for check in CHECKS}
        values.update(chatlist_avatar=False)
        rows = evaluate({"values": values, "chat_open": True, "title_unread": 1})
        self.assertEqual(dict((c.key, s) for c, s, _ in rows)["chatlist_avatar"], WARN)
        self.assertEqual(exit_code(rows), 0)

        values.update(chat_rows=0)
        rows = evaluate({"values": values, "chat_open": True, "title_unread": 1})
        self.assertEqual(exit_code(rows), 1)
