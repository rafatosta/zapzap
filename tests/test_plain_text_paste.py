"""Regression tests for plain-text paste in the WebEngine view."""

import unittest
from unittest.mock import patch

from qt_test_case import QtTestCase
from PyQt6 import sip
from PyQt6.QtCore import QEventLoop, QTimer
from PyQt6.QtWebEngineCore import QWebEnginePage

from zapzap.features.browser.web.web_view import WebView


WEBENGINE_TIMEOUT_MS = 15000
WEBENGINE_STARTUP_TIMEOUT_MS = 60000


class RecordingPage:
    def __init__(self):
        self.scripts = []
        self.callbacks = []
        self.actions = []

    def runJavaScript(self, script, callback=None):
        self.scripts.append(script)
        self.callbacks.append(callback)

    def triggerAction(self, action):
        self.actions.append(action)


class FakeClipboard:
    def __init__(self, text):
        self._text = text

    def text(self):
        return self._text


class PageHost:
    _normalize_plain_text_paste = staticmethod(WebView._normalize_plain_text_paste)
    _plain_text_paste_script = staticmethod(WebView._plain_text_paste_script)
    _finish_plain_text_paste = staticmethod(WebView._finish_plain_text_paste)

    def __init__(self, page):
        self._page = page

    def page(self):
        return self._page


class DestroyedPageHost(PageHost):
    def __init__(self):
        super().__init__(None)

    def page(self):
        raise RuntimeError("wrapped C/C++ object has been deleted")


class PlainTextPasteTests(QtTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The first page of a process also starts Chromium, and on the macOS
        # CI runner the first page load ran past WEBENGINE_TIMEOUT_MS. Load
        # one page with a budget of its own, so the tests' timeout covers
        # only their own page, whichever test runs first.
        finished = []
        page = QWebEnginePage()
        try:
            loop = QEventLoop()
            # A failed load still means Chromium is up.
            page.loadFinished.connect(lambda ok: (finished.append(ok), loop.quit()))
            QTimer.singleShot(WEBENGINE_STARTUP_TIMEOUT_MS, loop.quit)
            page.setHtml("<html><body></body></html>")
            loop.exec()
        finally:
            sip.delete(page)
        if not finished:
            raise RuntimeError(
                f"WebEngine did not load a first page within {WEBENGINE_STARTUP_TIMEOUT_MS} ms"
            )

    def _wait_for_load(self, page, html):
        result = []
        loop = QEventLoop()
        page.loadFinished.connect(
            lambda ok: (result.append(bool(ok)), loop.quit())
        )
        QTimer.singleShot(WEBENGINE_TIMEOUT_MS, loop.quit)
        page.setHtml(html)
        loop.exec()
        self.assertEqual(
            result,
            [True],
            "QWebEnginePage did not finish loading before the test timeout",
        )

    def _javascript(self, page, script):
        result = []
        loop = QEventLoop()
        page.runJavaScript(
            script,
            lambda value: (result.append(value), loop.quit()),
        )
        QTimer.singleShot(WEBENGINE_TIMEOUT_MS, loop.quit)
        loop.exec()
        self.assertEqual(len(result), 1)
        return result[0]

    def test_script_finds_contenteditable_from_the_selection_not_only_active_element(self):
        script = WebView._plain_text_paste_script("A\tB\n1\t2")

        self.assertIn(
            "editableAncestor(selection && selection.anchorNode)",
            script,
        )
        self.assertIn(
            "editableAncestor(selection && selection.focusNode)",
            script,
        )
        self.assertIn("editor.focus({preventScroll: true})", script)
        self.assertIn('document.execCommand("insertText", false, text)', script)
        self.assertIn('const text = "A\\tB\\n1\\t2";', script)
        self.assertNotIn("text/html", script)
        self.assertNotIn("image/", script)

    def test_real_webengine_inserts_into_selection_owned_contenteditable(self):
        page = QWebEnginePage()
        self.addCleanup(page.deleteLater)
        self._wait_for_load(
            page,
            """
            <html><body tabindex="-1">
              <div id="editor" contenteditable="true"><span id="inner">start</span></div>
              <button id="outside">outside</button>
            </body></html>
            """,
        )

        selection_state = self._javascript(
            page,
            """
            (() => {
                const text = document.getElementById("inner").firstChild;
                const range = document.createRange();
                range.setStart(text, text.length);
                range.collapse(true);
                const selection = window.getSelection();
                selection.removeAllRanges();
                selection.addRange(range);
                document.getElementById("outside").focus();
                return [
                    document.activeElement.id,
                    selection.anchorNode.parentElement.id,
                ];
            })();
            """,
        )
        self.assertEqual(selection_state, ["outside", "inner"])

        inserted = self._javascript(
            page,
            WebView._plain_text_paste_script("A\tB\n1\t2"),
        )
        self.assertTrue(inserted)
        content_text, rendered_text = self._javascript(
            page,
            """(() => {
                const editor = document.getElementById("editor");
                return [editor.textContent, editor.innerText];
            })();""",
        )
        # Chromium keeps TABs in the text nodes, while some platforms render
        # them as spaces. Newlines may be represented by block/BR nodes, so
        # assert both the underlying text and the rendered line structure.
        self.assertIn("A\tB", content_text)
        self.assertIn("1\t2", content_text)
        self.assertEqual(
            rendered_text.replace("\t", " ").splitlines(),
            ["startA B", "1 2"],
        )

    def test_calc_line_endings_and_blank_cells_are_preserved(self):
        self.assertEqual(
            WebView._normalize_plain_text_paste("A\r\n\r\nB"),
            "A\n\nB",
        )
        script = WebView._plain_text_paste_script("A\n\nB")
        self.assertIn('document.execCommand("insertLineBreak", false, null)', script)
        self.assertIn('const lines = text.split("\\n")', script)

    def test_real_webengine_inserts_blank_spreadsheet_rows(self):
        page = QWebEnginePage()
        self.addCleanup(page.deleteLater)
        self._wait_for_load(
            page,
            '<html><body><div id="editor" contenteditable="true"></div></body></html>',
        )
        self._javascript(page, 'document.getElementById("editor").focus(); true;')
        self.assertTrue(
            self._javascript(page, WebView._plain_text_paste_script("A\n\nB"))
        )
        result = self._javascript(
            page, 'document.getElementById("editor").innerText'
        )
        self.assertEqual(result.splitlines(), ["A", "", "B"])

    def test_clipboard_table_keeps_empty_rows_and_columns(self):
        from zapzap.features.browser.web.clipboard_table import calc_table_as_plain_text

        html = (
            "<table><tr><td>A</td><td></td><td>C</td></tr>"
            "<tr><td></td><td></td><td></td></tr>"
            "<tr><td>B</td><td></td><td>D</td></tr></table>"
        )
        self.assertEqual(calc_table_as_plain_text(html), "A  C\n  \nB  D")
        self.assertIsNone(calc_table_as_plain_text("<p>A B</p>"))

    def test_lexical_editor_receives_plain_clipboard_paste_event(self):
        page = QWebEnginePage()
        self.addCleanup(page.deleteLater)
        self._wait_for_load(
            page,
            """<html><body><div id="editor" contenteditable="true"
                data-lexical-editor="true"></div>
                <script>
                window.received = null;
                document.getElementById('editor').addEventListener('paste', e => {
                    window.received = e.clipboardData.getData('text/plain');
                    e.preventDefault();
                });
                </script></body></html>""",
        )
        self._javascript(page, 'document.getElementById("editor").focus(); true;')
        text = "First\n\nLast"
        self.assertTrue(self._javascript(page, WebView._plain_text_paste_script(text)))
        self.assertEqual(self._javascript(page, "window.received"), text)

    def test_calc_html_clipboard_is_used_before_flattened_text(self):
        page = RecordingPage()
        host = PageHost(page)
        clipboard = FakeClipboard("A C B D")
        clipboard.mimeData = lambda: type("Mime", (), {
            "hasHtml": lambda _self: True,
            "html": lambda _self: (
                "<table><tr><td>A</td><td></td><td>C</td></tr>"
                "<tr><td></td><td></td><td></td></tr>"
                "<tr><td>B</td><td></td><td>D</td></tr></table>"
            ),
        })()
        with patch(
            "zapzap.features.browser.web.web_view.QApplication.clipboard",
            return_value=clipboard,
        ):
            self.assertTrue(WebView.paste_as_plain_text(host))
        self.assertIn(
            'const text = "A  C\\n  \\nB  D";',
            page.scripts[0],
        )

    def test_plain_text_paste_uses_only_clipboard_text(self):
        page = RecordingPage()
        host = PageHost(page)
        clipboard_text = "A\tB\n1\t2"

        with patch(
            "zapzap.features.browser.web.web_view.QApplication.clipboard",
            return_value=FakeClipboard(clipboard_text),
        ):
            self.assertTrue(WebView.paste_as_plain_text(host))

        self.assertEqual(len(page.scripts), 1)
        self.assertEqual(len(page.callbacks), 1)
        self.assertIn('const text = "A\\tB\\n1\\t2";', page.scripts[0])

    def test_successful_dom_insert_does_not_trigger_native_fallback(self):
        page = RecordingPage()
        host = PageHost(page)

        with patch(
            "zapzap.features.browser.web.web_view.QApplication.clipboard",
            return_value=FakeClipboard("plain text"),
        ):
            self.assertTrue(WebView.paste_as_plain_text(host))

        page.callbacks[0](True)
        self.assertEqual(page.actions, [])

    def test_failed_dom_target_uses_native_paste_and_match_style_only(self):
        page = RecordingPage()
        host = PageHost(page)

        with patch(
            "zapzap.features.browser.web.web_view.QApplication.clipboard",
            return_value=FakeClipboard("plain text"),
        ):
            self.assertTrue(WebView.paste_as_plain_text(host))

        page.callbacks[0](False)
        self.assertEqual(
            page.actions,
            [QWebEnginePage.WebAction.PasteAndMatchStyle],
        )

    def test_empty_text_clipboard_is_consumed_without_pasting_image(self):
        page = RecordingPage()
        host = PageHost(page)

        with patch(
            "zapzap.features.browser.web.web_view.QApplication.clipboard",
            return_value=FakeClipboard(""),
        ):
            self.assertTrue(WebView.paste_as_plain_text(host))

        self.assertEqual(page.scripts, [])
        self.assertEqual(page.actions, [])

    def test_destroyed_page_fails_without_native_or_rich_paste(self):
        with patch(
            "zapzap.features.browser.web.web_view.QApplication.clipboard",
            return_value=FakeClipboard("plain text"),
        ):
            self.assertFalse(
                WebView.paste_as_plain_text(DestroyedPageHost())
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
