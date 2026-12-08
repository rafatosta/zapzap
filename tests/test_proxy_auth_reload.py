"""Regression tests for not reloading a page the proxy refuses to let through."""

import socket
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from PyQt6 import sip
from PyQt6.QtCore import QDeadlineTimer, QEventLoop, QTimer, QUrl
from PyQt6.QtNetwork import QNetworkProxy
from PyQt6.QtWebEngineCore import QWebEngineLoadingInfo, QWebEngineProfile

from qt_test_case import QtTestCase
from zapzap.features.accounts.domain.user import User
from zapzap.features.browser.web.page_controller import PageController
from zapzap.features.browser.web.web_view import WebView

WEBENGINE_TIMEOUT_MS = 30000
Status = QWebEngineLoadingInfo.LoadStatus


def loading(status, error_code=0):
    return SimpleNamespace(status=lambda: status, errorCode=lambda: error_code)


class RefusingProxy:
    """An HTTP proxy on a free local port that answers every request with 407."""

    RESPONSE = (
        b"HTTP/1.1 407 Proxy Authentication Required\r\n"
        b'Proxy-Authenticate: Basic realm="zapzap-test"\r\n'
        b"Content-Length: 0\r\nConnection: close\r\n\r\n"
    )

    def __init__(self):
        self.requests = 0
        self._server = socket.create_server(("127.0.0.1", 0))
        self.port = self._server.getsockname()[1]
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self):
        while True:
            try:
                connection, _address = self._server.accept()
            except OSError:
                return
            with connection:
                try:
                    connection.settimeout(2)
                    data = b""
                    while b"\r\n\r\n" not in data:
                        chunk = connection.recv(4096)
                        if not chunk:
                            break
                        data += chunk
                    self.requests += 1
                    connection.sendall(self.RESPONSE)
                except OSError:
                    pass

    def close(self):
        try:
            self._server.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self._server.close()


class WebViewTestCase(QtTestCase):

    def setUp(self):
        super().setUp()
        self.view = WebView(User(id="proxy-auth-reload", enable=False), 1)
        self.addCleanup(lambda: sip.delete(self.view))
        # The retry only runs for enabled accounts; the profile stays unbuilt.
        self.view.user.enable = True
        self.view.profile = QWebEngineProfile(self.view)
        self.view.whatsapp_page = PageController(self.view.profile, self.view)
        self.view.setPage(self.view.whatsapp_page)
        self.addCleanup(lambda: sip.delete(self.view.whatsapp_page))


def use_application_proxy(test, port):
    previous = QNetworkProxy.applicationProxy()
    test.addCleanup(QNetworkProxy.setApplicationProxy, previous)
    QNetworkProxy.setApplicationProxy(
        QNetworkProxy(QNetworkProxy.ProxyType.HttpProxy, "127.0.0.1", port)
    )


def wait(ms=50):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class ProxyAuthReloadTests(WebViewTestCase):

    def setUp(self):
        super().setUp()
        use_application_proxy(self, 3128)
        self.view.whatsapp_page.show_toast = Mock()

    def test_refused_proxy_credentials_stop_the_retry_and_explain_why(self):
        self.view._on_load_finished(False)
        self.assertTrue(self.view._reload_timer.isActive())

        self.view._on_loading_changed(loading(Status.LoadFailedStatus, -375))

        self.assertFalse(self.view._reload_timer.isActive())
        self.view.whatsapp_page.show_toast.assert_called_once()
        message, duration = self.view.whatsapp_page.show_toast.call_args.args
        self.assertIn("proxy refused the user and password", message)
        self.assertEqual(duration, WebView.PROXY_CREDENTIALS_NOTICE_MS)

    def test_without_a_proxy_the_retry_stops_without_blaming_one(self):
        # Certificate error loops end with the same error.
        QNetworkProxy.setApplicationProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
        self.view._on_load_finished(False)

        self.view._on_loading_changed(loading(Status.LoadFailedStatus, -375))

        self.assertFalse(self.view._reload_timer.isActive())
        self.view.whatsapp_page.show_toast.assert_not_called()

    def test_other_failures_keep_retrying(self):
        # -106 is ERR_INTERNET_DISCONNECTED, -130 ERR_PROXY_CONNECTION_FAILED.
        for error_code in (-106, -130):
            with self.subTest(error_code=error_code):
                self.view._on_load_finished(False)

                self.view._on_loading_changed(loading(Status.LoadFailedStatus, error_code))

                self.assertTrue(self.view._reload_timer.isActive())
        self.view.whatsapp_page.show_toast.assert_not_called()

    def test_loads_that_did_not_fail_change_nothing(self):
        self.view._on_load_finished(False)
        for status in (Status.LoadStartedStatus, Status.LoadSucceededStatus, Status.LoadStoppedStatus):
            with self.subTest(status=status):
                self.view._on_loading_changed(loading(status))

        self.assertTrue(self.view._reload_timer.isActive())
        self.view.whatsapp_page.show_toast.assert_not_called()


class ProxyAuthReloadWebEngineTests(WebViewTestCase):

    def setUp(self):
        self.proxy = RefusingProxy()
        self.addCleanup(self.proxy.close)
        use_application_proxy(self, self.proxy.port)
        super().setUp()
        self.failures = []
        page = self.view.whatsapp_page
        # The same wiring as WebView._configure_signals and _setup_page.
        self.view.loadFinished.connect(self.view._on_load_finished)
        page.loadingChanged.connect(self.view._on_loading_changed)
        page.loadingChanged.connect(
            lambda info: self.failures.append(info.errorCode())
            if info.status() == Status.LoadFailedStatus else None
        )

    def _javascript(self, script):
        result = []
        loop = QEventLoop()
        self.view.whatsapp_page.runJavaScript(script, lambda value: (result.append(value), loop.quit()))
        QTimer.singleShot(WEBENGINE_TIMEOUT_MS, loop.quit)
        loop.exec()
        return result[0] if result else None

    def test_a_proxy_that_keeps_refusing_ends_the_retries_with_a_notice(self):
        self.view.load_page()
        deadline = QDeadlineTimer(WEBENGINE_TIMEOUT_MS)
        while not self.failures and not deadline.hasExpired():
            wait()

        self.assertEqual(self.failures, [WebView.ERR_TOO_MANY_RETRIES])
        self.assertGreater(self.proxy.requests, 1)
        self.assertFalse(self.view._reload_timer.isActive())
        notice = None
        while notice is None and not deadline.hasExpired():
            notice = self._javascript(
                "(() => { const n = document.querySelector('[role=status]');"
                " return n ? n.innerText : null; })()"
            )
            if notice is None:
                wait()
        self.assertIn("proxy refused the user and password", notice or "")


class ToastTests(WebViewTestCase):

    def test_quotes_in_a_toast_message_are_shown_as_written(self):
        page = self.view.whatsapp_page
        loop = QEventLoop()
        page.loadFinished.connect(lambda ok: loop.quit())
        QTimer.singleShot(WEBENGINE_TIMEOUT_MS, loop.quit)
        page.setHtml("<html><body></body></html>", QUrl("https://zapzap.test/"))
        loop.exec()
        message = "D'Angelo said \"hi\" \\ </script>"

        page.show_toast(message, 5000)

        deadline = QDeadlineTimer(WEBENGINE_TIMEOUT_MS)
        shown = None
        while shown is None and not deadline.hasExpired():
            result = []
            wait = QEventLoop()
            page.runJavaScript(
                "(() => { const n = document.querySelector('[role=status]');"
                " return n ? n.innerText : null; })()",
                lambda value: (result.append(value), wait.quit()),
            )
            QTimer.singleShot(WEBENGINE_TIMEOUT_MS, wait.quit)
            wait.exec()
            shown = result[0] if result else None
            if shown is None:
                pause = QEventLoop()
                QTimer.singleShot(50, pause.quit)
                pause.exec()
        self.assertEqual(shown, message)


if __name__ == "__main__":
    unittest.main()
