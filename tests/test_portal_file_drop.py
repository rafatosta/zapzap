"""Regression tests for file drags from outside the Flatpak sandbox's shared folders."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from PyQt6 import sip
from PyQt6.QtCore import QDeadlineTimer, QEventLoop, QMimeData, QPoint, Qt, QTimer, QUrl
from PyQt6.QtDBus import QDBusMessage
from PyQt6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent
from PyQt6.QtWebEngineCore import QWebEngineProfile
from PyQt6.QtWidgets import QApplication

from qt_test_case import QtTestCase
from zapzap.core.environment.setup_manager import SetupManager
from zapzap.features.accounts.domain.user import User
from zapzap.features.browser.web.page_controller import PageController
from zapzap.features.browser.web.portal_file_drop import (
    PORTAL_FORMATS,
    RETRIEVE_TIMEOUT_MS,
    PortalFileDrop,
    retrieve_files,
)
from zapzap.features.browser.web.web_view import WebView

WEBENGINE_TIMEOUT_MS = 15000
HOST_PATH = "/home/someone/Pictures from the phone/photo.png"
OTHER_HOST_PATH = "/home/someone/Pictures from the phone/video.mp4"

# Reads every dropped file the way WhatsApp does before it attaches it.
DROP_PAGE = """<!DOCTYPE html><html><body style="margin:0">
<div style="position:fixed;inset:0"></div><script>
for (const type of ['dragenter', 'dragover']) {
  document.addEventListener(type, (e) => e.preventDefault(), true);
}
document.addEventListener('drop', async (e) => {
  e.preventDefault();
  const read = [];
  for (const file of e.dataTransfer.files) {
    try { read.push((await file.arrayBuffer()).byteLength); }
    catch (error) { read.push(error.name); }
  }
  window.dropped = read;
}, true);
</script></body></html>"""


def file_drag(*paths, key=None, mime_format=PORTAL_FORMATS[0]):
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(path) for path in paths])
    if key is not None:
        mime.setData(mime_format, key.encode() + b"\0")
    return mime


class FakePortal:
    def __init__(self, paths):
        self.paths = paths
        self.keys = []

    def __call__(self, key):
        self.keys.append(key)
        return self.paths


class PortalFileDropTests(QtTestCase):

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.exported = str(Path(directory.name) / "photo.png")
        Path(self.exported).write_bytes(b"png")

    def test_readable_files_and_web_links_pass_through_without_the_portal(self):
        portal = FakePortal([self.exported])
        drop = PortalFileDrop(retrieve=portal)
        for mime in (file_drag(self.exported, key="transfer"), self._link_drag()):
            with self.subTest(urls=[url.toString() for url in mime.urls()]):
                self.assertIs(drop.resolve(mime), mime)
        self.assertEqual(portal.keys, [])

    def test_unreadable_files_are_replaced_with_the_portal_paths(self):
        for mime_format in PORTAL_FORMATS:
            with self.subTest(mime_format=mime_format):
                portal = FakePortal([self.exported])
                drop = PortalFileDrop(retrieve=portal)

                resolved = drop.resolve(file_drag(HOST_PATH, key="transfer", mime_format=mime_format))

                self.assertEqual([url.toLocalFile() for url in resolved.urls()], [self.exported])
                self.assertEqual(portal.keys, ["transfer"])

    def test_several_files_come_back_in_the_portal_order(self):
        second = str(Path(self.exported).with_name("video.mp4"))
        Path(second).write_bytes(b"mp4")
        for paths in ((HOST_PATH, OTHER_HOST_PATH), (self.exported, OTHER_HOST_PATH)):
            with self.subTest(paths=paths):
                drop = PortalFileDrop(retrieve=FakePortal([self.exported, second]))

                resolved = drop.resolve(file_drag(*paths, key=f"transfer {paths[0]}"))

                self.assertEqual([url.toLocalFile() for url in resolved.urls()], [self.exported, second])

    def test_a_drag_without_a_portal_key_is_refused(self):
        self.assertIsNone(PortalFileDrop(retrieve=FakePortal([self.exported])).resolve(file_drag(HOST_PATH)))

    def test_a_portal_failure_or_an_unreadable_answer_refuses_the_drag(self):
        for answer in (None, [], [HOST_PATH]):
            with self.subTest(answer=answer):
                drop = PortalFileDrop(retrieve=FakePortal(answer))
                self.assertIsNone(drop.resolve(file_drag(HOST_PATH, key="transfer")))

    def test_the_portal_is_asked_once_per_drag(self):
        portal = FakePortal([self.exported])
        drop = PortalFileDrop(retrieve=portal)

        first = drop.resolve(file_drag(HOST_PATH, key="first"))
        again = drop.resolve(file_drag(HOST_PATH, key="first"))
        drop.resolve(file_drag(HOST_PATH, key="second"))

        self.assertIs(again, first)
        self.assertEqual(portal.keys, ["first", "second"])

    @staticmethod
    def _link_drag():
        mime = QMimeData()
        mime.setUrls([QUrl("https://example.org/photo.png")])
        return mime


class FakeReply:
    def __init__(self, arguments=(), error=False):
        self._arguments = list(arguments)
        self._error = error

    def type(self):
        if self._error:
            return QDBusMessage.MessageType.ErrorMessage
        return QDBusMessage.MessageType.ReplyMessage

    def arguments(self):
        return self._arguments

    def errorName(self):
        return "org.freedesktop.DBus.Error.AccessDenied" if self._error else ""

    def errorMessage(self):
        return "Invalid transfer" if self._error else ""


class RetrieveFilesTests(unittest.TestCase):

    def _retrieve(self, reply, connected=True):
        bus = Mock()
        bus.isConnected.return_value = connected
        bus.call.return_value = reply
        with patch(
            "zapzap.features.browser.web.portal_file_drop.QDBusConnection.sessionBus",
            return_value=bus,
        ):
            return retrieve_files("transfer"), bus

    def test_the_portal_is_asked_for_the_transfer_and_its_paths_are_returned(self):
        exported = ["/run/user/1000/doc/1a2b/photo.png", "/run/user/1000/doc/3c4d/video.mp4"]

        paths, bus = self._retrieve(FakeReply([exported]))

        self.assertEqual(paths, exported)
        message, _mode, timeout = bus.call.call_args.args
        self.assertEqual(
            (message.service(), message.path(), message.interface(), message.member()),
            (
                "org.freedesktop.portal.Documents",
                "/org/freedesktop/portal/documents",
                "org.freedesktop.portal.FileTransfer",
                "RetrieveFiles",
            ),
        )
        self.assertEqual(message.arguments(), ["transfer", {}])
        self.assertEqual(timeout, RETRIEVE_TIMEOUT_MS)

    def test_an_error_or_an_empty_reply_returns_nothing(self):
        for reply in (FakeReply(error=True), FakeReply()):
            with self.subTest(error=reply.errorName()):
                with self.assertLogs("zapzap.features.browser.web.portal_file_drop", "WARNING"):
                    paths, _bus = self._retrieve(reply)
                self.assertIsNone(paths)

    def test_without_a_session_bus_the_portal_is_not_called(self):
        with self.assertLogs("zapzap.features.browser.web.portal_file_drop", "WARNING"):
            paths, bus = self._retrieve(FakeReply(), connected=False)

        self.assertIsNone(paths)
        bus.call.assert_not_called()


class WebViewFileDropTests(QtTestCase):

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.exported = str(Path(directory.name) / "photo.png")
        Path(self.exported).write_bytes(b"x" * 123)

        self.view = WebView(User(id="portal-file-drop", enable=False), 1)
        self.addCleanup(lambda: sip.delete(self.view))
        self.view.profile = QWebEngineProfile(self.view)
        self.view.whatsapp_page = PageController(self.view.profile, self.view)
        self.view.setPage(self.view.whatsapp_page)
        self.addCleanup(lambda: sip.delete(self.view.whatsapp_page))
        self.view.resize(600, 400)
        self.view.show()
        self.portal = FakePortal([self.exported])
        self.view._portal_file_drop = PortalFileDrop(retrieve=self.portal)
        self._load(DROP_PAGE)

    def _load(self, html):
        result = []
        loop = QEventLoop()
        page = self.view.whatsapp_page
        connection = page.loadFinished.connect(lambda ok: (result.append(bool(ok)), loop.quit()))
        QTimer.singleShot(WEBENGINE_TIMEOUT_MS, loop.quit)
        page.setHtml(html, QUrl("https://zapzap.test/"))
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
        deadline = QDeadlineTimer(WEBENGINE_TIMEOUT_MS)
        while not deadline.hasExpired():
            value = self._javascript(expression)
            if value is not None:
                return value
            loop = QEventLoop()
            QTimer.singleShot(50, loop.quit)
            loop.exec()
        self.fail(f"{expression} was never set")

    def _drag_and_drop(self, mime):
        """Send a whole external drag to the view; return whether it entered and what the page read."""
        position = QPoint(300, 200)
        arguments = (Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        enter = QDragEnterEvent(position, *arguments)
        QApplication.sendEvent(self.view, enter)
        if not enter.isAccepted():
            return False, None
        QApplication.sendEvent(self.view, QDragMoveEvent(position, *arguments))
        QApplication.sendEvent(self.view, QDropEvent(position.toPointF(), *arguments))
        return True, self._wait_for("window.dropped === undefined ? null : window.dropped")

    def test_in_flatpak_a_file_outside_the_shared_folders_reaches_the_page_whole(self):
        with patch.object(SetupManager, "_is_flatpak", True):
            entered, read = self._drag_and_drop(file_drag(HOST_PATH, key="transfer"))

        self.assertTrue(entered)
        self.assertEqual(read, [123])
        self.assertEqual(self.portal.keys, ["transfer"])

    def test_without_the_portal_the_page_cannot_read_the_host_path(self):
        # What WhatsApp got before: the host path, which the sandbox cannot open.
        with patch.object(SetupManager, "_is_flatpak", False):
            entered, read = self._drag_and_drop(file_drag(HOST_PATH, key="transfer"))

        self.assertTrue(entered)
        self.assertNotEqual(read, [123])
        self.assertEqual(self.portal.keys, [])

    def test_in_flatpak_a_readable_file_is_dropped_as_it_is(self):
        with patch.object(SetupManager, "_is_flatpak", True):
            entered, read = self._drag_and_drop(file_drag(self.exported, key="transfer"))

        self.assertTrue(entered)
        self.assertEqual(read, [123])
        self.assertEqual(self.portal.keys, [])

    def test_in_flatpak_an_unreadable_file_without_portal_key_is_refused_with_a_notice(self):
        with patch.object(SetupManager, "_is_flatpak", True):
            entered, _read = self._drag_and_drop(file_drag(HOST_PATH))
            # The same drag entering again does not repeat the notice.
            self._drag_and_drop(file_drag(HOST_PATH))

        self.assertFalse(entered)
        notices = self._wait_for(
            "(() => { const n = [...document.body.children].filter("
            "(e) => e.innerText.includes('Flatpak permissions')).length;"
            " return n || null; })()"
        )
        self.assertEqual(notices, 1)
        self.assertEqual(self._javascript("window.dropped === undefined"), True)


if __name__ == "__main__":
    unittest.main()
