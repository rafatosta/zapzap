"""Regression tests for hiding WhatsApp Web's Meta AI entry and start-screen tile."""

from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from PyQt6 import sip
from PyQt6.QtCore import QDeadlineTimer, QEventLoop, QTimer, QUrl
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineScript

from qt_test_case import QtTestCase
from zapzap.features.accounts.domain.user import User
from zapzap.features.browser.shell.browser_controller import BrowserController
from zapzap.features.browser.web.web_view import WebView
from zapzap.features.browser.whatsapp.session import HIDE_META_AI_SCRIPT_NAME

WEBENGINE_TIMEOUT_MS = 15000


def rail_entry(content):
    # The nesting WhatsApp Web used on 2026-12-06: entry > span > div > button.
    return f"<div class='entry'><span><div><button data-navbar-item='true'>{content}</button></div></span></div>"


ICON = "<svg viewBox='0 0 24 24'><title>ic-chats</title></svg>"
AVATAR = "<img alt='' src='data:image/gif;base64,R0lGODlhAQABAAAAACw='>"

# Built from the structure read in a live WhatsApp Web session: the Meta AI
# entry is the only button of the primary section with an image; the profile
# picture, also an image, sits in the footer section.
WHATSAPP_SHELL_PAGE = f"""
<html><body>
  <header>
    <div data-testid="navbar-primary-section"><div class="rail">
      {rail_entry(ICON).replace("class='entry'", "id='chats-entry'")}{rail_entry(ICON).replace("class='entry'", "id='status-entry'")}<hr id="divider">{rail_entry(AVATAR).replace("class='entry'", "id='meta-entry'")}
    </div></div>
    <div data-testid="navbar-footer-section"><div>
      {rail_entry(AVATAR).replace("class='entry'", "id='profile-entry'")}
    </div></div>
  </header>
  <section id="intro"></section>
</body></html>
"""

TILE_GROUP = """
<div data-testid="intro-panel-empty-state-action-tile-group">
  <div id="mail-tile"><div><span><button>
    <svg><title>ic-mail</title></svg></button></span></div></div>
  <div id="meta-tile"><div><span><button>
    <svg><title>wds-ic-logo-meta-ai-color</title></svg></button></span></div></div>
</div>
"""


class HideMetaAiTests(QtTestCase):

    def setUp(self):
        self.view = WebView(User(id="hide-meta-ai", enable=False), 1)
        self.addCleanup(lambda: sip.delete(self.view))
        self.view.profile = QWebEngineProfile(self.view)
        self.view.whatsapp_page = QWebEnginePage(self.view.profile, self.view)
        self.view.setPage(self.view.whatsapp_page)
        self.addCleanup(lambda: sip.delete(self.view.whatsapp_page))
        self.view.resize(900, 700)
        self.view.show()

    def _load_shell(self):
        result = []
        loop = QEventLoop()
        page = self.view.whatsapp_page
        connection = page.loadFinished.connect(lambda ok: (result.append(bool(ok)), loop.quit()))
        QTimer.singleShot(WEBENGINE_TIMEOUT_MS, loop.quit)
        page.setHtml(WHATSAPP_SHELL_PAGE, QUrl("https://zapzap.test/"))
        loop.exec()
        page.loadFinished.disconnect(connection)
        self.assertEqual(result, [True])

    def _javascript(self, script):
        result = []
        loop = QEventLoop()
        self.view.whatsapp_page.runJavaScript(script, lambda value: (result.append(value), loop.quit()))
        QTimer.singleShot(WEBENGINE_TIMEOUT_MS, loop.quit)
        loop.exec()
        self.assertEqual(len(result), 1)
        return result[0]

    def _wait_for(self, expression):
        """Return the expression's value once the page has set it."""
        deadline = QDeadlineTimer(WEBENGINE_TIMEOUT_MS)
        while not deadline.hasExpired():
            value = self._javascript(expression)
            if value is not None:
                return value
            loop = QEventLoop()
            QTimer.singleShot(50, loop.quit)
            loop.exec()
        self.fail(f"{expression} was never set")

    def _displays(self, *ids):
        script = "({%s})" % ", ".join(
            f"'{i}': getComputedStyle(document.getElementById('{i}')).display" for i in ids
        )
        return self._javascript(script)

    def _insert_tiles_and_read_them_in_the_next_frame(self, html, *ids):
        # The values are read in the first animation frame after the insertion,
        # before the browser paints it: a tile shown even for one frame fails.
        self._javascript(
            "(() => { document.getElementById('intro').innerHTML = %s;"
            " requestAnimationFrame(() => { window.firstFrame = {%s}; }); return true; })()"
            % (repr(html).replace("\\n", " "), ", ".join(
                f"'{i}': getComputedStyle(document.getElementById('{i}')).display" for i in ids))
        )
        return self._wait_for("window.firstFrame === undefined ? null : window.firstFrame")

    def _after_next_frame(self, script, element_id):
        """Run script, then read element_id's display in the next animation frame."""
        self._javascript(
            "(() => { window.nextFrame = undefined; %s;"
            " requestAnimationFrame(() => { window.nextFrame ="
            " getComputedStyle(document.getElementById('%s')).display; }); return true; })()"
            % (script, element_id)
        )
        return self._wait_for("window.nextFrame === undefined ? null : window.nextFrame")

    def test_rail_entry_and_its_divider_are_hidden_from_the_first_load(self):
        self.view.set_hide_meta_ai_enabled(True)
        self._load_shell()

        displays = self._displays(
            "meta-entry", "divider", "profile-entry", "chats-entry", "status-entry"
        )

        self.assertEqual(displays["meta-entry"], "none")
        self.assertEqual(displays["divider"], "none")
        for neighbor in ("profile-entry", "chats-entry", "status-entry"):
            self.assertNotEqual(displays[neighbor], "none", neighbor)

    def test_start_screen_tile_is_hidden_before_it_is_painted(self):
        self.view.set_hide_meta_ai_enabled(True)
        self._load_shell()

        first_frame = self._insert_tiles_and_read_them_in_the_next_frame(
            TILE_GROUP, "meta-tile", "mail-tile"
        )

        self.assertEqual(first_frame["meta-tile"], "none")
        self.assertNotEqual(first_frame["mail-tile"], "none")

    def test_an_icon_drawn_after_its_tile_still_hides_the_tile_before_painting(self):
        self.view.set_hide_meta_ai_enabled(True)
        self._load_shell()
        self._javascript(
            "(() => { document.getElementById('intro').innerHTML ="
            " '<div data-testid=\"intro-panel-empty-state-action-tile-group\">"
            "<div id=\"late-tile\"><span id=\"late-slot\"></span></div></div>'; return true; })()"
        )

        late = self._after_next_frame(
            "document.getElementById('late-slot').innerHTML ="
            " '<svg><title>wds-ic-logo-meta-ai-color</title></svg>'",
            "late-tile",
        )

        self.assertEqual(late, "none")

    def test_an_icon_title_filled_in_later_hides_the_tile_before_painting(self):
        self.view.set_hide_meta_ai_enabled(True)
        self._load_shell()
        for fill in (
            "title.textContent = 'wds-ic-logo-meta-ai-color'",
            "title.firstChild.data = 'wds-ic-logo-meta-ai-color'",
        ):
            with self.subTest(fill=fill):
                self._javascript(
                    "(() => { document.getElementById('intro').innerHTML ="
                    " '<div data-testid=\"intro-panel-empty-state-action-tile-group\">"
                    "<div id=\"blank-tile\"><svg><title>x</title></svg></div></div>'; return true; })()"
                )

                shown = self._after_next_frame(
                    "const title = document.querySelector('#blank-tile title'); " + fill,
                    "blank-tile",
                )

                self.assertEqual(shown, "none")

    def test_a_tile_reused_for_another_icon_is_shown_again(self):
        self.view.set_hide_meta_ai_enabled(True)
        self._load_shell()
        self._insert_tiles_and_read_them_in_the_next_frame(TILE_GROUP, "meta-tile")

        shown = self._after_next_frame(
            "document.querySelector('#meta-tile title').textContent = 'ic-mail'",
            "meta-tile",
        )

        self.assertNotEqual(shown, "none")

    def test_turning_the_option_on_hides_what_is_already_on_screen(self):
        self._load_shell()
        self._javascript(
            "(() => { document.getElementById('intro').innerHTML = %s; return true; })()"
            % repr(TILE_GROUP).replace("\\n", " ")
        )

        self.view.set_hide_meta_ai_enabled(True)

        displays = self._displays("meta-entry", "meta-tile", "mail-tile")
        self.assertEqual(displays["meta-entry"], "none")
        self.assertEqual(displays["meta-tile"], "none")
        self.assertNotEqual(displays["mail-tile"], "none")

    def test_nothing_happens_without_a_profile(self):
        view = WebView(User(id="hide-meta-ai-no-profile", enable=False), 2)
        self.addCleanup(lambda: sip.delete(view))

        view.set_hide_meta_ai_enabled(True)

        self.assertIsNone(view.profile)

    def test_turning_the_option_off_and_on_applies_live_and_to_reloads(self):
        self.view.set_hide_meta_ai_enabled(True)
        self._load_shell()
        self._javascript(
            "(() => { document.getElementById('intro').innerHTML = %s; return true; })()"
            % repr(TILE_GROUP).replace("\\n", " ")
        )

        self.view.set_hide_meta_ai_enabled(False)
        shown = self._displays("meta-entry", "meta-tile")
        self.assertNotEqual(shown["meta-entry"], "none")
        self.assertNotEqual(shown["meta-tile"], "none")
        self.assertEqual(self.view.profile.scripts().find(HIDE_META_AI_SCRIPT_NAME), [])

        self.view.set_hide_meta_ai_enabled(True)
        hidden = self._displays("meta-entry", "meta-tile")
        self.assertEqual(hidden["meta-entry"], "none")
        self.assertEqual(hidden["meta-tile"], "none")
        scripts = self.view.profile.scripts().find(HIDE_META_AI_SCRIPT_NAME)
        self.assertEqual(len(scripts), 1)
        self.assertEqual(scripts[0].injectionPoint(), QWebEngineScript.InjectionPoint.DocumentCreation)
        self.assertEqual(scripts[0].worldId(), QWebEngineScript.ScriptWorldId.MainWorld)

    def test_turning_the_option_off_stops_watching_the_page(self):
        self.view.set_hide_meta_ai_enabled(True)
        self._load_shell()
        self.view.set_hide_meta_ai_enabled(False)

        # The observer would mark the tile before the next frame.
        self._javascript(
            "(() => { window.marked = undefined;"
            " document.getElementById('intro').innerHTML = %s;"
            " requestAnimationFrame(() => { window.marked ="
            " document.getElementById('meta-tile').hasAttribute('data-zapzap-meta-ai'); });"
            " return true; })()" % repr(TILE_GROUP).replace("\\n", " ")
        )
        self.assertIs(self._wait_for("window.marked === undefined ? null : window.marked"), False)

        self.view.set_hide_meta_ai_enabled(True)
        displays = self._insert_tiles_and_read_them_in_the_next_frame(
            TILE_GROUP, "meta-tile", "mail-tile"
        )
        self.assertEqual(displays["meta-tile"], "none")
        self.assertNotEqual(displays["mail-tile"], "none")

    def test_option_off_leaves_whatsapp_untouched(self):
        self._load_shell()

        self.assertNotEqual(self._displays("meta-entry")["meta-entry"], "none")
        self.assertEqual(self.view.profile.scripts().find(HIDE_META_AI_SCRIPT_NAME), [])


class HideMetaAiPreferenceTests(unittest.TestCase):

    def test_preference_reaches_every_active_account_page(self):
        pages = [Mock(), Mock()]
        browser = SimpleNamespace(
            _active_runtimes=lambda: iter(SimpleNamespace(page=page) for page in pages)
        )

        BrowserController.set_hide_meta_ai_enabled(browser, 1)

        for page in pages:
            page.set_hide_meta_ai_enabled.assert_called_once_with(True)


if __name__ == "__main__":
    unittest.main()
