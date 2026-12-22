"""Tests for the growing delay before reloading after a renderer crash."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from PyQt6 import sip

from qt_test_case import QtTestCase
from zapzap.features.accounts.domain.user import User
from zapzap.features.browser.web.renderer_crash_backoff import RendererCrashBackoff
from zapzap.features.browser.web.web_view import WebView


class FakeClock:

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class RendererCrashBackoffTests(unittest.TestCase):

    def setUp(self):
        self.clock = FakeClock()
        self.backoff = RendererCrashBackoff(clock=self.clock)

    def crash(self):
        return self.backoff.next_delay_ms()

    def crash_after_reload(self, delay_ms, seconds_up):
        """Let the scheduled reload happen, then crash seconds_up later."""
        self.clock.now += delay_ms / 1000 + seconds_up
        return self.crash()

    def test_a_page_that_crashes_right_after_each_reload_slows_down_and_stays_slow(self):
        delays = [self.crash()]
        for _ in range(7):
            delays.append(self.crash_after_reload(delays[-1], seconds_up=3))

        self.assertEqual(
            delays, [1000, 3000, 9000, 27000, 81000, 81000, 81000, 81000]
        )

    def test_a_page_that_stayed_up_after_its_reload_starts_again_from_one_second(self):
        delays = [self.crash()]
        for _ in range(3):
            delays.append(self.crash_after_reload(delays[-1], seconds_up=3))

        just_short = RendererCrashBackoff.STABLE_S - 1
        self.assertEqual(self.crash_after_reload(delays[-1], just_short), 81000)
        self.assertEqual(
            self.crash_after_reload(81000, RendererCrashBackoff.STABLE_S), 1000
        )


def fake_view(**fields):
    view = SimpleNamespace(
        _shutting_down=False,
        user=SimpleNamespace(enable=True),
        whatsapp_page=object(),
        _render_crash_backoff=RendererCrashBackoff(clock=FakeClock()),
        _render_crash_reload_timer=Mock(**{"isActive.return_value": False}),
        _reload_timer=Mock(),
        _failed_load_count=0,
        _initial_load_timer=Mock(),
    )
    for name, value in fields.items():
        setattr(view, name, value)
    return view


class WebViewRendererCrashTests(unittest.TestCase):

    def test_crash_handler_reloads_after_the_backoff_delay(self):
        clock = FakeClock()
        view = fake_view(_render_crash_backoff=RendererCrashBackoff(clock=clock))

        WebView._on_render_crash(view, "CrashedTerminationStatus", 139)
        clock.now += 4
        WebView._on_render_crash(view, "CrashedTerminationStatus", 139)

        starts = [call.args[0] for call in view._render_crash_reload_timer.start.call_args_list]
        self.assertEqual(starts, [1000, 3000])

    def test_no_reload_while_shutting_down_or_for_a_disabled_account(self):
        for shutting_down, enabled in ((True, True), (False, False)):
            with self.subTest(shutting_down=shutting_down, enabled=enabled):
                view = fake_view(
                    _shutting_down=shutting_down,
                    user=SimpleNamespace(enable=enabled),
                )

                WebView._on_render_crash(view, "KilledTerminationStatus", 9)

                view._render_crash_reload_timer.start.assert_not_called()

    def test_any_other_reload_cancels_a_pending_crash_reload(self):
        view = fake_view(_shutting_down=True)

        WebView.load_page(view)

        view._render_crash_reload_timer.stop.assert_called_once_with()

    def test_failed_load_does_not_cut_short_a_pending_crash_reload(self):
        for crash_reload_pending, expected in ((True, []), (False, [5000])):
            with self.subTest(crash_reload_pending=crash_reload_pending):
                view = fake_view()
                view._render_crash_reload_timer.isActive.return_value = crash_reload_pending

                WebView._on_load_finished(view, False)

                starts = [call.args[0] for call in view._reload_timer.start.call_args_list]
                self.assertEqual(starts, expected)


class WebViewLoadRetryTests(unittest.TestCase):

    def failed_loads(self, view, count):
        for _ in range(count):
            WebView._on_load_finished(view, False)
        return [call.args[0] for call in view._reload_timer.start.call_args_list]

    def test_retry_delay_grows_then_stays_at_a_minute(self):
        view = fake_view()

        starts = self.failed_loads(view, 8)

        self.assertEqual(
            starts, [5000, 10000, 20000, 40000, 60000, 60000, 60000, 60000]
        )

    def test_successful_load_starts_the_sequence_over(self):
        view = fake_view()
        self.failed_loads(view, 3)

        WebView._on_load_finished(view, True)
        view._reload_timer.start.reset_mock()

        self.assertEqual(self.failed_loads(view, 2), [5000, 10000])

    def test_pending_crash_reload_does_not_advance_the_retry_delay(self):
        view = fake_view()
        view._render_crash_reload_timer.isActive.return_value = True
        self.assertEqual(self.failed_loads(view, 3), [])

        view._render_crash_reload_timer.isActive.return_value = False

        self.assertEqual(self.failed_loads(view, 1), [5000])

    def test_any_other_reload_cancels_a_pending_retry(self):
        view = fake_view(_shutting_down=True)

        WebView.load_page(view)

        view._reload_timer.stop.assert_called_once_with()

    def test_no_retry_for_a_closing_view_or_a_disabled_account(self):
        for closing, enabled in ((True, True), (False, False)):
            with self.subTest(closing=closing, enabled=enabled):
                view = fake_view(
                    _shutting_down=closing,
                    user=SimpleNamespace(enable=enabled),
                )

                self.assertEqual(self.failed_loads(view, 2), [])
                self.assertEqual(view._failed_load_count, 0)


class WebViewBackoffSetupTests(QtTestCase):

    def test_every_account_view_has_its_own_backoff(self):
        first = WebView(User(id="crash-backoff-1", name="One", enable=False), 0)
        second = WebView(User(id="crash-backoff-2", name="Two", enable=False), 1)
        self.addCleanup(lambda: sip.delete(first))
        self.addCleanup(lambda: sip.delete(second))

        self.assertIsInstance(first._render_crash_backoff, RendererCrashBackoff)
        self.assertIsNot(first._render_crash_backoff, second._render_crash_backoff)


if __name__ == "__main__":
    unittest.main()
