"""The WhatsApp Web boundary: page commands, session and bridge, without a page."""

import json
import unittest
from unittest.mock import Mock

from PyQt6.QtWebEngineCore import QWebEngineScript

from qt_test_case import QtTestCase
from zapzap.features.browser.whatsapp import commands
from zapzap.features.browser.whatsapp.bridge import ZapZapBridge
from zapzap.features.browser.whatsapp.session import (
    PDF_CLICK_SCRIPT_NAME,
    RESIZABLE_CHAT_LIST_SCRIPT_NAME,
    SOUND_GUARD_SCRIPT_NAME,
    WhatsAppSession,
)


class FakeScripts:
    def __init__(self):
        self.scripts = []

    def find(self, name):
        return [script for script in self.scripts if script.name() == name]

    def insert(self, script):
        self.scripts.append(script)

    def remove(self, script):
        self.scripts.remove(script)


class FakeProfile:
    def __init__(self):
        self._scripts = FakeScripts()

    def scripts(self):
        return self._scripts


class FakePage:
    def __init__(self):
        self.ran = []
        self.channels = []

    def runJavaScript(self, source, callback=None):
        self.ran.append(source)

    def setWebChannel(self, channel, world):
        self.channels.append((channel, world))


class CommandTests(unittest.TestCase):

    def test_unread_count_reads_only_the_digits_of_the_title(self):
        self.assertEqual(commands.unread_count_from_title("(12) WhatsApp"), 12)
        self.assertEqual(commands.unread_count_from_title("WhatsApp"), 0)
        self.assertEqual(commands.unread_count_from_title(""), 0)

    def test_page_text_is_embedded_as_a_json_literal(self):
        hostile = "\"); alert('x'); (\"\n</script>"
        script = commands.toast(hostile, 1500, "14px")
        self.assertIn("toast.innerText = " + json.dumps(hostile) + ";", script)
        self.assertIn("}, 1500);", script)
        self.assertIn(json.dumps(hostile), commands.plain_text_paste(hostile))

    def test_state_commands_only_accept_booleans_and_known_values(self):
        self.assertEqual(
            commands.set_quick_accounts_state(1, 0),
            "window._zapZapQuickAccountsController && "
            "window._zapZapQuickAccountsController.setState(...[true, false]);",
        )
        self.assertTrue(
            commands.set_notification_sound_suppressed(True).endswith("(true)")
        )
        self.assertIn('setMode("download")', commands.set_pdf_click_mode("download"))
        self.assertIn('= "dark";', commands.apply_color_scheme("dark"))

    def test_plain_text_line_endings_become_line_feeds(self):
        self.assertEqual(
            commands.normalize_plain_text("A\r\n\r\nB\rC\u2029D"), "A\n\nB\nC\nD"
        )


class SessionTests(QtTestCase):

    def setUp(self):
        self.profile = FakeProfile()
        self.page = FakePage()
        self.session = WhatsAppSession(self.profile, self.page)

    def names(self):
        return [script.name() for script in self.profile.scripts().scripts]

    def test_reinstalling_a_script_replaces_the_previous_copy(self):
        self.session.install_notification_sound_guard(False)
        self.session.install_notification_sound_guard(True)

        guards = self.profile.scripts().find(SOUND_GUARD_SCRIPT_NAME)
        self.assertEqual(len(guards), 1)
        self.assertTrue(guards[0].sourceCode().startswith(
            "window.__zapzapNotificationSoundInitial = true;\n"
        ))
        self.assertEqual(
            guards[0].injectionPoint(),
            QWebEngineScript.InjectionPoint.DocumentCreation,
        )

    def test_pdf_mode_is_baked_into_the_document_ready_script(self):
        self.session.install_pdf_click_controller("download")

        (script,) = self.profile.scripts().find(PDF_CLICK_SCRIPT_NAME)
        self.assertIn('"download"', script.sourceCode())
        self.assertNotIn("__ZAPZAP_PDF_CLICK_MODE__", script.sourceCode())

    def test_resizable_chat_list_is_registered_and_removed(self):
        self.session.set_resizable_chat_list(True)
        self.assertEqual(self.names(), [RESIZABLE_CHAT_LIST_SCRIPT_NAME])

        self.session.apply_resizable_chat_list_now(False)
        self.session.set_resizable_chat_list(False)

        self.assertEqual(self.names(), [])
        self.assertEqual(self.page.ran, [commands.destroy_resizable_chat_list()])

    def test_theme_controller_brings_its_channel_before_it(self):
        bridge = self.session.install_theme_controller(
            quick_accounts_visible=True,
            quick_accounts_icon="<svg></svg>",
            color_scheme="dark",
        )

        self.assertEqual(
            self.names(), ["zapzap_qwebchannel", "zapzap_web_theme_controller"]
        )
        self.assertIs(self.session.install_bridge(), bridge)
        self.assertEqual(len(self.page.channels), 1)
        source = self.profile.scripts().find("zapzap_web_theme_controller")[0].sourceCode()
        self.assertNotIn("{quick_accounts_visible}", source)
        self.assertNotIn("{qwebchannel_js_code}", source)

    def test_a_new_profile_or_page_needs_a_new_session(self):
        self.assertTrue(self.session.matches(self.profile, self.page))
        self.assertFalse(self.session.matches(self.profile, FakePage()))
        self.assertFalse(self.session.matches(FakeProfile(), self.page))


class BridgeTests(QtTestCase):

    def test_page_calls_become_signals(self):
        bridge = ZapZapBridge()
        received = Mock()
        bridge.theme_ready.connect(lambda: received("ready"))
        bridge.theme_failed.connect(lambda message: received("failed", message))
        bridge.quick_accounts_clicked.connect(
            lambda *rect: received("clicked", rect)
        )

        bridge.on_theme_controller_injection_success()
        bridge.on_theme_controller_failure("no context")
        bridge.open_recent_accounts(1, 2, 3, 4)

        self.assertEqual(
            [c.args for c in received.call_args_list],
            [("ready",), ("failed", "no context"), ("clicked", (1, 2, 3, 4))],
        )


if __name__ == "__main__":
    unittest.main()
