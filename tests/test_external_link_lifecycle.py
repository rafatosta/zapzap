"""Regression tests for internal and external WebEngine popup routing."""

import os
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch

from PyQt6.QtCore import QUrl

from zapzap.features.browser.web import page_controller as page_controller_module
from zapzap.features.browser.web.page_controller import (
    PageController,
    PopupRoutingPage,
    is_internal_web_url,
)
from zapzap.features.browser.web.popup_window import InternalWebPopup


class _ExternalPage:
    class WebAction:
        Stop = object()

    def __init__(self):
        self._properties = {"externalUrlOpened": False}
        self.triggered_actions = []
        self.delete_later_calls = 0

    def property(self, name):
        return self._properties.get(name)

    def setProperty(self, name, value):
        self._properties[name] = value

    def triggerAction(self, action):
        self.triggered_actions.append(action)

    def deleteLater(self):
        self.delete_later_calls += 1


class _DeferredTimer:
    """Capture QTimer.singleShot callbacks so tests can run them explicitly.

    Disposal must stay out of acceptNavigationRequest, so the tests assert both
    that nothing happens synchronously and what happens once the event loop
    turns.
    """

    def __init__(self):
        self.pending = []

    def singleShot(self, interval, callback):
        self.pending.append((interval, callback))

    def run_pending(self):
        pending, self.pending = self.pending, []
        for _, callback in pending:
            callback()


class ExternalLinkLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.page = _ExternalPage()
        self.timer = _DeferredTimer()
        self.controller = Mock()
        self.controller._popup_host = None
        self.controller._dispose_external_page.side_effect = (
            lambda page: PageController._dispose_external_page(
                self.controller, page
            )
        )

    def _open(self, url, run_deferred=True):
        with (
            patch.object(
                page_controller_module,
                "QWebEnginePage",
                _ExternalPage,
            ),
            patch.object(page_controller_module, "QTimer", self.timer),
            patch.object(
                page_controller_module.QDesktopServices,
                "openUrl",
                return_value=True,
            ) as open_url,
        ):
            opened = PageController._open_external_url(
                self.controller,
                QUrl(url),
                self.page,
            )
            if run_deferred:
                self.timer.run_pending()
            return open_url, opened

    def test_external_page_is_deleted_without_reentrant_stop_after_handoff(self):
        open_url, opened = self._open("https://example.com/path")

        self.assertTrue(opened)
        open_url.assert_called_once()
        self.assertEqual(
            open_url.call_args.args[0].toString(),
            "https://example.com/path",
        )
        self.assertTrue(self.page.property("externalUrlOpened"))
        self.assertEqual(self.page.triggered_actions, [])
        self.assertEqual(self.page.delete_later_calls, 1)

    def test_percent_encoded_query_reaches_the_browser_unchanged(self):
        for link in (
            "https://www.google.com/search?q=C%23+curso",
            "https://example.com/?q=bread%26wine&x=1",
            "https://example.com/?q=1%2B1",
            "https://example.com/m?continue=https%3A%2F%2Fa.com%2F%3Fx%3D1%26y%3D2",
        ):
            with self.subTest(link=link):
                self.page = _ExternalPage()
                open_url, _ = self._open(link)
                handed_over = open_url.call_args.args[0]
                self.assertEqual(bytes(handed_over.toEncoded()).decode(), link)

    def test_redirect_signal_does_not_reopen_or_dispose_twice(self):
        first_open, first_result = self._open("https://example.com/first")
        second_open, second_result = self._open("https://example.com/redirect")

        self.assertTrue(first_result)
        self.assertFalse(second_result)
        first_open.assert_called_once()
        second_open.assert_not_called()
        self.assertEqual(self.page.triggered_actions, [])
        self.assertEqual(self.page.delete_later_calls, 1)

    def test_invalid_url_does_not_consume_the_valid_handoff(self):
        invalid_open, invalid_result = self._open("")
        valid_open, valid_result = self._open("https://example.com/valid")

        self.assertFalse(invalid_result)
        self.assertTrue(valid_result)
        invalid_open.assert_not_called()
        valid_open.assert_called_once()
        self.assertTrue(self.page.property("externalUrlOpened"))
        self.assertEqual(self.page.triggered_actions, [])
        self.assertEqual(self.page.delete_later_calls, 1)

    def test_popup_url_with_a_local_scheme_is_not_handed_to_the_desktop(self):
        for url in (
            "file:///etc/passwd",
            "smb://attacker.example/share",
            "ssh://attacker.example",
            "custom-handler:payload",
        ):
            with self.subTest(url=url):
                self.page = _ExternalPage()
                with self.assertLogs(page_controller_module.logger, "WARNING"):
                    open_url, opened = self._open(url)

                self.assertFalse(opened)
                open_url.assert_not_called()
                self.assertTrue(self.page.property("externalUrlOpened"))
                self.assertEqual(self.page.triggered_actions, [])
                self.assertEqual(self.page.delete_later_calls, 1)

    def test_popup_url_with_a_web_or_mail_scheme_is_handed_to_the_desktop(self):
        for url in (
            "http://example.com/a",
            "https://example.com/b",
            "mailto:someone@example.com",
        ):
            with self.subTest(url=url):
                self.page = _ExternalPage()
                open_url, opened = self._open(url)

                self.assertTrue(opened)
                open_url.assert_called_once()

    def test_disposal_is_deferred_out_of_the_navigation_callback(self):
        open_url, opened = self._open(
            "https://example.com/path", run_deferred=False
        )

        # The handoff happens immediately, the disposal does not: touching the
        # page or its window here would be reentrant inside Qt WebEngine.
        self.assertTrue(opened)
        open_url.assert_called_once()
        self.assertEqual(self.page.triggered_actions, [])
        self.assertEqual(self.page.delete_later_calls, 0)
        self.assertEqual([interval for interval, _ in self.timer.pending], [0])

        self.timer.run_pending()

        self.assertEqual(self.page.delete_later_calls, 1)


class _PopupHost:
    def __init__(self):
        self.internal_pages = []
        self.closed_pages = []
        self.popup = object()
        self.registered_page = None

    def open_internal_popup(self, page):
        self.internal_pages.append(page)
        return self.popup

    def close_popup_page(self, page):
        self.closed_pages.append(page)
        return page is self.registered_page


class _RoutingPage(_ExternalPage):
    _route_main_frame_url = PopupRoutingPage._route_main_frame_url
    _expire_pending_popup = PopupRoutingPage._expire_pending_popup
    _dispose_external_page = PageController._dispose_external_page
    ROUTING_TIMEOUT_MS = PopupRoutingPage.ROUTING_TIMEOUT_MS

    def __init__(self, popup_host):
        super().__init__()
        self._popup_host = popup_host
        self._internal_popup_opened = False
        self._routing_timeout = SimpleNamespace(
            isActive=Mock(return_value=False),
            start=Mock(),
            stop=Mock(),
        )

    def _open_external_url(self, url, page):
        return PageController._open_external_url(self, url, page)


class PopupRoutingTests(unittest.TestCase):

    def test_internal_policy_reuses_the_existing_allowed_hosts(self):
        self.assertTrue(
            is_internal_web_url(QUrl("https://web.whatsapp.com/call"))
        )
        self.assertTrue(
            is_internal_web_url(QUrl("blob:https://web.whatsapp.com/id"))
        )
        self.assertTrue(is_internal_web_url(QUrl("data:text/plain,call")))
        self.assertFalse(is_internal_web_url(QUrl("https://example.com")))
        self.assertFalse(is_internal_web_url(QUrl("about:blank")))

    def test_internal_url_creates_one_popup_without_desktop_handoff(self):
        host = _PopupHost()
        page = _RoutingPage(host)

        with patch.object(
            page_controller_module.QDesktopServices,
            "openUrl",
        ) as open_url:
            first_route = page._route_main_frame_url(
                QUrl("https://web.whatsapp.com/call")
            )
            redirect_route = page._route_main_frame_url(
                QUrl("https://web.whatsapp.com/call/active")
            )

        self.assertTrue(first_route)
        self.assertTrue(redirect_route)
        self.assertEqual(host.internal_pages, [page])
        open_url.assert_not_called()
        self.assertEqual(page.delete_later_calls, 0)

    def test_external_url_opens_once_and_leaves_no_internal_popup(self):
        host = _PopupHost()
        page = _RoutingPage(host)
        timer = _DeferredTimer()

        with (
            patch.object(page_controller_module, "QWebEnginePage", _ExternalPage),
            patch.object(page_controller_module, "QTimer", timer),
            patch.object(
                page_controller_module.QDesktopServices,
                "openUrl",
                return_value=True,
            ) as open_url,
        ):
            first_route = page._route_main_frame_url(
                QUrl("https://example.com/first")
            )
            redirect_route = page._route_main_frame_url(
                QUrl("https://example.com/redirect")
            )
            timer.run_pending()

        self.assertFalse(first_route)
        self.assertFalse(redirect_route)
        open_url.assert_called_once()
        self.assertEqual(host.internal_pages, [])
        self.assertEqual(page.triggered_actions, [])
        self.assertEqual(page.delete_later_calls, 1)

    def test_registered_popup_window_is_closed_after_the_callback_returns(self):
        host = _PopupHost()
        page = _RoutingPage(host)
        host.registered_page = page
        timer = _DeferredTimer()

        with (
            patch.object(page_controller_module, "QWebEnginePage", _ExternalPage),
            patch.object(page_controller_module, "QTimer", timer),
            patch.object(
                page_controller_module.QDesktopServices,
                "openUrl",
                return_value=True,
            ) as open_url,
        ):
            route = page._route_main_frame_url(QUrl("https://example.com/first"))

            # Closing the window hides its QWebEngineView, and Qt WebEngine
            # discards the WebContents of the navigation still in flight.
            self.assertEqual(host.closed_pages, [])

            timer.run_pending()

        self.assertFalse(route)
        open_url.assert_called_once()
        self.assertEqual(host.closed_pages, [page])
        # The host owns the window, so the page is disposed with it.
        self.assertEqual(page.triggered_actions, [])
        self.assertEqual(page.delete_later_calls, 0)

    def test_unavailable_internal_popup_is_deleted_without_a_stop(self):
        host = _PopupHost()
        host.open_internal_popup = lambda page: None
        page = _RoutingPage(host)

        route = page._route_main_frame_url(QUrl("https://web.whatsapp.com/call"))

        self.assertFalse(route)
        self.assertEqual(page.triggered_actions, [])
        self.assertEqual(page.delete_later_calls, 1)

    def test_about_blank_waits_for_the_meaningful_url(self):
        host = _PopupHost()
        page = _RoutingPage(host)

        self.assertIsNone(page._route_main_frame_url(QUrl("about:blank")))
        self.assertEqual(host.internal_pages, [])
        self.assertEqual(page.delete_later_calls, 0)
        page._routing_timeout.start.assert_called_once_with(
            PopupRoutingPage.ROUTING_TIMEOUT_MS
        )

    def test_unresolved_transient_popup_is_stopped_and_deleted_after_timeout(self):
        page = _RoutingPage(_PopupHost())

        page._expire_pending_popup()

        self.assertEqual(len(page.triggered_actions), 1)
        self.assertEqual(page.delete_later_calls, 1)

    def test_created_popup_page_receives_the_source_profile_and_permissions(self):
        profile = object()
        host = object()
        granted_features = {"microphone"}
        source = SimpleNamespace(
            _popup_host=host,
            _granted_features=granted_features,
            user_id="account-id",
            profile=lambda: profile,
            isAudioMuted=lambda: True,
        )

        class FakeRoutingPage:
            def __init__(
                self,
                received_profile,
                parent,
                *,
                popup_host,
                granted_features,
            ):
                self.received_profile = received_profile
                self.parent = parent
                self.popup_host = popup_host
                self.granted_features = granted_features
                self.user_id = None
                self.audio_muted = None

            def setAudioMuted(self, muted):
                self.audio_muted = bool(muted)

        with patch.object(
            page_controller_module,
            "PopupRoutingPage",
            FakeRoutingPage,
        ):
            popup_page = PageController.createWindow(source, None)

        self.assertIs(popup_page.received_profile, profile)
        self.assertIs(popup_page.popup_host, host)
        self.assertIs(popup_page.granted_features, granted_features)
        self.assertEqual(popup_page.user_id, "account-id")
        self.assertTrue(popup_page.audio_muted)


class InternalPopupLifecycleTests(unittest.TestCase):

    def test_popup_cleanup_stops_detaches_deletes_and_unregisters_once(self):
        page = _ExternalPage()
        callback = Mock()
        popup = SimpleNamespace(
            _cleaned_up=False,
            _popup_page=page,
            _on_closed=callback,
            _stop_before_cleanup=True,
            setPage=Mock(),
            deleteLater=Mock(),
        )

        InternalWebPopup.cleanup(popup)
        InternalWebPopup.cleanup(popup)

        self.assertEqual(len(page.triggered_actions), 1)
        self.assertEqual(page.delete_later_calls, 1)
        popup.setPage.assert_called_once_with(None)
        callback.assert_called_once_with(popup)
        popup.deleteLater.assert_called_once_with()

    def test_graceful_cleanup_does_not_stop_the_page_before_deletion(self):
        page = _ExternalPage()
        popup = SimpleNamespace(
            _cleaned_up=False,
            _popup_page=page,
            _on_closed=None,
            _stop_before_cleanup=False,
            setPage=Mock(),
            deleteLater=Mock(),
        )

        InternalWebPopup.cleanup(popup)

        self.assertEqual(page.triggered_actions, [])
        self.assertEqual(page.delete_later_calls, 1)

    def test_page_close_request_closes_without_user_confirmation(self):
        popup = SimpleNamespace(
            _page_requested_close=False,
            _stop_before_cleanup=True,
            close=Mock(),
        )

        InternalWebPopup._handle_page_close_requested(popup)

        self.assertTrue(popup._page_requested_close)
        self.assertFalse(popup._stop_before_cleanup)
        popup.close.assert_called_once_with()

    def test_user_cannot_force_close_the_popup(self):
        popup = SimpleNamespace(
            _programmatic_close=False,
            _page_requested_close=False,
            _explain_manual_close_blocked=Mock(),
        )

        accepted = InternalWebPopup._should_accept_close(popup)

        self.assertFalse(accepted)
        popup._explain_manual_close_blocked.assert_called_once_with()

    def test_user_close_warning_has_only_acknowledgement_and_end_call_guidance(self):
        popup = object()
        with patch(
            "zapzap.features.browser.web.popup_window.AlertManager.warning",
        ) as warning:
            result = InternalWebPopup._explain_manual_close_blocked(popup)

        self.assertIsNone(result)
        message = warning.call_args.args[2]
        self.assertIn("cannot be closed manually", message)
        self.assertIn("WhatsApp's End call button", message)

    def test_host_close_bypasses_confirmation_and_cleans_synchronously(self):
        popup = SimpleNamespace(
            _programmatic_close=False,
            close=Mock(),
            cleanup=Mock(),
        )

        InternalWebPopup.close_from_host(popup)

        self.assertTrue(popup._programmatic_close)
        popup.close.assert_called_once_with()
        popup.cleanup.assert_called_once_with()

    def test_registry_closes_all_popups_during_webview_teardown(self):
        with (
            tempfile.TemporaryDirectory() as data_home,
            patch.dict(os.environ, {"XDG_DATA_HOME": data_home}),
        ):
            from zapzap.features.browser.web.web_view import WebView

        first_popup = Mock()
        second_popup = Mock()
        popup_registry = {first_popup, second_popup}
        webview = SimpleNamespace(
            _popup_windows=popup_registry,
            last_download_directory="/temporary/save-as",
            _stop_timers=Mock(),
            _save_zoom_factor=Mock(),
            stop=Mock(),
            _close_video_player=Mock(),
            _close_internal_popups=lambda: WebView._close_internal_popups(webview),
            _gesture_filter_installed=False,
            whatsapp_page=None,
            _devtools_view=None,
            profile=None,
            setVisible=Mock(),
        )

        webview.clear_download_directory = lambda: WebView.clear_download_directory(webview)
        WebView._teardown_webengine(webview)
        self.assertIsNone(webview.last_download_directory)

        first_popup.close_from_host.assert_called_once_with()
        second_popup.close_from_host.assert_called_once_with()
        self.assertEqual(popup_registry, set())


if __name__ == "__main__":
    unittest.main()
