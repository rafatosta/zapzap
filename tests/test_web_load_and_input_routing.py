"""Startup load pacing and the shared WebView input filter."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import QApplication, QWidget

from qt_test_case import QtTestCase
from zapzap.features.browser.web.web_view import (
    WebView,
    _StartupLoadPacer,
    _WebInputFilter,
)


class FakeClock:

    def __init__(self):
        self.now = 50.0

    def __call__(self):
        return self.now


class StartupLoadPacerTests(unittest.TestCase):

    def test_accounts_started_together_load_one_second_apart(self):
        clock = FakeClock()
        pacer = _StartupLoadPacer(clock=clock)

        self.assertEqual(
            [pacer.next_delay_ms() for _ in range(4)], [0, 1000, 2000, 3000]
        )

    def test_an_account_added_later_loads_immediately(self):
        clock = FakeClock()
        pacer = _StartupLoadPacer(clock=clock)
        pacer.next_delay_ms()
        pacer.next_delay_ms()

        clock.now += 10

        self.assertEqual(pacer.next_delay_ms(), 0)

    def test_initial_load_is_immediate_or_deferred(self):
        for delay, loads, starts in ((0, 1, []), (2000, 0, [2000])):
            with self.subTest(delay=delay):
                view = SimpleNamespace(load_page=Mock(), _initial_load_timer=Mock())
                pacer = Mock(next_delay_ms=Mock(return_value=delay))
                with patch(
                    "zapzap.features.browser.web.web_view._STARTUP_LOAD_PACER",
                    pacer,
                ):
                    WebView._request_initial_load(view)
                self.assertEqual(view.load_page.call_count, loads)
                self.assertEqual(
                    [c.args[0] for c in view._initial_load_timer.start.call_args_list],
                    starts,
                )


class RecordingView(QWidget):
    """Stands in for a WebView: records the events routed to it."""

    def __init__(self):
        super().__init__()
        self.routed = []

    def eventFilter(self, watched, event):
        self.routed.append((watched, event.type()))
        return False


class WebInputFilterTests(QtTestCase):

    def setUp(self):
        self.filter = _WebInputFilter()
        self.addCleanup(self._unregister_all)

    def _unregister_all(self):
        for view in list(self.filter._views):
            self.filter.unregister(view)

    def test_one_application_filter_routes_to_the_owning_view_only(self):
        first, second = RecordingView(), RecordingView()
        child = QWidget(first)
        self.filter.register(first)
        self.filter.register(second)

        key = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape,
                        Qt.KeyboardModifier.NoModifier)
        self.filter.eventFilter(child, key)

        self.assertEqual(first.routed, [(child, QEvent.Type.KeyPress)])
        self.assertEqual(second.routed, [])

    def test_unrelated_events_and_foreign_widgets_are_not_routed(self):
        view = RecordingView()
        self.filter.register(view)
        key = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_A,
                        Qt.KeyboardModifier.NoModifier)

        self.assertFalse(self.filter.eventFilter(view, QEvent(QEvent.Type.UpdateRequest)))
        self.assertFalse(self.filter.eventFilter(QWidget(), key))
        self.assertFalse(self.filter.eventFilter(object(), key))
        self.assertEqual(view.routed, [])

    def test_installed_only_while_a_view_is_registered(self):
        app = QApplication.instance()
        installed, removed = [], []
        original_install, original_remove = app.installEventFilter, app.removeEventFilter
        app.installEventFilter = lambda obj: (installed.append(obj), original_install(obj))
        app.removeEventFilter = lambda obj: (removed.append(obj), original_remove(obj))
        self.addCleanup(setattr, app, "installEventFilter", original_install)
        self.addCleanup(setattr, app, "removeEventFilter", original_remove)
        first, second = RecordingView(), RecordingView()

        self.filter.register(first)
        self.filter.register(second)
        self.filter.unregister(first)
        self.assertEqual((installed, removed), ([self.filter], []))

        self.filter.unregister(second)
        self.assertEqual(removed, [self.filter])


if __name__ == "__main__":
    unittest.main()
