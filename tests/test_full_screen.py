"""Tests for fullscreen videos in an account's view and in call windows."""

import unittest

from PyQt6 import sip
from PyQt6.QtCore import QCoreApplication, QEvent, Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QVBoxLayout, QWidget

from qt_test_case import QtTestCase
from zapzap.core.diagnostics import crash_handler
from zapzap.features.accounts.domain.user import User
from zapzap.features.browser.web import full_screen
from zapzap.features.browser.web.full_screen import (
    FullScreenController,
    FullScreenWindow,
)
from zapzap.features.browser.web.page_controller import PageController
from zapzap.features.browser.web.web_view import WebView


class FakeRequest:
    """Stands in for QWebEngineFullScreenRequest, which Python cannot build."""

    def __init__(self, toggle_on):
        self._toggle_on = toggle_on
        self.answer = None

    def toggleOn(self):
        return self._toggle_on

    def accept(self):
        self.answer = "accepted"

    def reject(self):
        self.answer = "rejected"


def flush_deletions():
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def wait_for_exit_fallback():
    QTest.qWait(full_screen.EXIT_FALLBACK_MS + 300)
    flush_deletions()


class FullScreenControllerTests(QtTestCase):

    def setUp(self):
        self.profile = QWebEngineProfile()
        self.page = QWebEnginePage(self.profile)
        self.controller = FullScreenController(self.page)
        self.addCleanup(lambda: self.page is not None and sip.delete(self.page))

    def embedded_view(self):
        host = QWidget()
        self.addCleanup(lambda: sip.delete(host))
        view = QWebEngineView(host)
        QVBoxLayout(host).addWidget(view)
        view.setPage(self.page)
        host.show()
        return view

    def call_window(self, maximized):
        view = QWebEngineView()
        self.addCleanup(lambda: sip.isdeleted(view) or sip.delete(view))
        view.setPage(self.page)
        if maximized:
            view.showMaximized()
        else:
            view.show()
        return view

    def test_account_view_moves_its_page_to_a_fullscreen_window_and_back(self):
        view = self.embedded_view()

        enter = FakeRequest(True)
        self.controller.handle_request(enter)

        self.assertEqual(enter.answer, "accepted")
        window = self.controller.window
        self.assertIsInstance(window, FullScreenWindow)
        self.assertTrue(window.isFullScreen())
        self.assertIs(QWebEngineView.forPage(self.page), window.screen_view)
        self.assertTrue(window.hint.isVisible())
        self.assertEqual(
            [shortcut.key() for shortcut in window.shortcuts],
            [QKeySequence(Qt.Key.Key_Escape), QKeySequence(Qt.Key.Key_F11)],
        )

        again = FakeRequest(True)
        self.controller.handle_request(again)
        self.assertEqual(again.answer, "accepted")
        self.assertIs(self.controller.window, window)

        leave = FakeRequest(False)
        self.controller.handle_request(leave)
        flush_deletions()

        self.assertEqual(leave.answer, "accepted")
        self.assertIsNone(self.controller.window)
        self.assertTrue(sip.isdeleted(window))
        self.assertIs(QWebEngineView.forPage(self.page), view)

        # A late exit request after leaving does nothing.
        self.controller.handle_request(FakeRequest(False))
        self.assertIs(QWebEngineView.forPage(self.page), view)

    def test_exit_key_leaves_even_when_the_page_does_not_answer(self):
        view = self.embedded_view()
        self.controller.handle_request(FakeRequest(True))
        window = self.controller.window

        # The page is not in Chromium's fullscreen, so it never answers.
        window.shortcuts[0].activated.emit()
        wait_for_exit_fallback()

        self.assertIsNone(self.controller.window)
        self.assertTrue(sip.isdeleted(window))
        self.assertIs(QWebEngineView.forPage(self.page), view)

    def test_closing_the_window_leaves_fullscreen_instead_of_losing_the_page(self):
        view = self.embedded_view()
        self.controller.handle_request(FakeRequest(True))
        window = self.controller.window

        window.close()
        self.assertFalse(sip.isdeleted(window))
        wait_for_exit_fallback()

        self.assertIsNone(self.controller.window)
        self.assertIs(QWebEngineView.forPage(self.page), view)

    def test_call_window_goes_full_screen_itself_and_frees_esc_afterwards(self):
        for maximized in (True, False):
            with self.subTest(maximized=maximized):
                view = self.call_window(maximized)

                self.controller.handle_request(FakeRequest(True))

                self.assertIsNone(self.controller.window)
                self.assertTrue(view.isFullScreen())
                hint, shortcuts = self.controller._call_window_parts
                self.assertTrue(all(shortcut.isEnabled() for shortcut in shortcuts))
                self.assertTrue(hint.isVisible())

                self.controller.handle_request(FakeRequest(False))

                self.assertFalse(view.isFullScreen())
                self.assertEqual(view.isMaximized(), maximized)
                self.assertFalse(any(shortcut.isEnabled() for shortcut in shortcuts))
                self.assertFalse(hint.isVisible())
                self.controller._call_window_parts = None

    def test_call_window_closed_by_whatsapp_stays_closed(self):
        view = self.call_window(maximized=False)
        self.controller.handle_request(FakeRequest(True))

        view.close()
        self.controller.handle_request(FakeRequest(False))

        self.assertFalse(view.isVisible())
        self.assertFalse(self.controller.active)

    def test_a_page_without_a_view_is_refused(self):
        request = FakeRequest(True)

        self.controller.handle_request(request)

        self.assertEqual(request.answer, "rejected")
        self.assertFalse(self.controller.active)

    def test_window_goes_away_when_the_page_is_deleted_while_full_screen(self):
        self.embedded_view()
        self.controller.handle_request(FakeRequest(True))
        window = self.controller.window
        destroyed = []
        window.destroyed.connect(lambda: destroyed.append(True))

        page, self.page = self.page, None
        sip.delete(page)
        flush_deletions()

        self.assertEqual(destroyed, [True])


class PageControllerFullScreenTests(QtTestCase):

    def test_every_account_page_answers_fullscreen_requests(self):
        profile = QWebEngineProfile()
        page = PageController(profile)
        self.addCleanup(lambda: sip.delete(page))

        self.assertIsInstance(page.full_screen, FullScreenController)
        self.assertGreater(page.receivers(page.fullScreenRequested), 0)


class AccountViewFullScreenTests(QtTestCase):

    def test_account_profile_allows_fullscreen_and_page_stays_the_account_page(self):
        view = WebView(User(id="full-screen", name="Full screen", enable=False), 0)
        self.addCleanup(lambda: sip.delete(view))
        view._configure_profile()
        self.addCleanup(crash_handler.unregister_profile, view.profile)

        self.assertTrue(
            view.profile.settings().testAttribute(
                QWebEngineSettings.WebAttribute.FullScreenSupportEnabled
            )
        )

        page = QWebEnginePage(view.profile)
        # Registered last, so the page goes before the view and its profile.
        self.addCleanup(lambda: sip.delete(page))
        view.whatsapp_page = page
        view.setPage(page)
        elsewhere = QWebEngineView()
        self.addCleanup(lambda: sip.delete(elsewhere))
        elsewhere.setPage(page)

        # Shown by another view, as in FullScreenWindow, the page is still the
        # account's; Qt alone would hand out a new page on the default profile.
        self.assertIs(view.page(), page)


if __name__ == "__main__":
    unittest.main()
