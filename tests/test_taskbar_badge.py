"""Native unread badges follow the aggregate tray counter and its preference."""

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

from PyQt6.QtWidgets import QSystemTrayIcon

from qt_test_case import QtTestCase
from zapzap.assets.icons.tray_icon import TrayIcon
from zapzap.features.tray.sys_tray_manager import SysTrayManager


class _FakeTimer:
    def __init__(self):
        self.active = False
        self.intervals = []

    def start(self, interval):
        self.active = True
        self.intervals.append(interval)

    def stop(self):
        self.active = False

    def isActive(self):
        return self.active


class TrayActivationTests(QtTestCase):
    def setUp(self):
        self.manager = object.__new__(SysTrayManager)
        self.manager._activation_timer = _FakeTimer()
        self.manager._trayMenu = MagicMock()
        self.manager._trayMenu.isVisible.return_value = False
        self.manager._bound_window = MagicMock()
        self.manager._native_context_menu = False

    @patch("zapzap.features.tray.sys_tray_manager.QApplication.instance")
    def test_non_native_single_click_schedules_toggle(self, application):
        application.return_value.doubleClickInterval.return_value = 350

        self.manager._on_tray_activated(
            QSystemTrayIcon.ActivationReason.Trigger
        )

        self.assertTrue(self.manager._activation_timer.active)
        self.assertEqual(self.manager._activation_timer.intervals, [350])
        self.manager._bound_window.show_window.assert_not_called()

    @patch("zapzap.features.tray.sys_tray_manager.QCursor.pos")
    def test_non_native_context_click_opens_menu(self, cursor_pos):
        position = object()
        cursor_pos.return_value = position

        self.manager._on_tray_activated(
            QSystemTrayIcon.ActivationReason.Context
        )

        self.manager._trayMenu.popup.assert_called_once_with(position)
        self.manager._bound_window.show_window.assert_not_called()

    def test_non_native_double_click_cancels_pending_toggle(self):
        self.manager._activation_timer.start(400)

        self.manager._on_tray_activated(
            QSystemTrayIcon.ActivationReason.DoubleClick
        )

        self.assertFalse(self.manager._activation_timer.active)
        self.manager._bound_window.show_window.assert_called_once_with()

    def test_non_native_unknown_and_middle_click_do_nothing(self):
        for reason in (
            QSystemTrayIcon.ActivationReason.Unknown,
            QSystemTrayIcon.ActivationReason.MiddleClick,
        ):
            with self.subTest(reason=reason):
                self.manager._on_tray_activated(reason)

        self.manager._bound_window.show_window.assert_not_called()
        self.manager._trayMenu.popup.assert_not_called()

    def test_native_linux_trigger_toggles_immediately(self):
        self.manager._native_context_menu = True

        self.manager._on_tray_activated(
            QSystemTrayIcon.ActivationReason.Trigger
        )

        self.manager._bound_window.show_window.assert_called_once_with()
        self.manager._trayMenu.popup.assert_not_called()

    def test_native_linux_double_click_toggles_immediately(self):
        self.manager._native_context_menu = True

        self.manager._on_tray_activated(
            QSystemTrayIcon.ActivationReason.DoubleClick
        )

        self.manager._bound_window.show_window.assert_called_once_with()
        self.manager._trayMenu.popup.assert_not_called()

    def test_native_linux_closes_visible_menu_before_activation(self):
        self.manager._native_context_menu = True
        self.manager._trayMenu.isVisible.return_value = True

        self.manager._on_tray_activated(
            QSystemTrayIcon.ActivationReason.Trigger
        )

        self.manager._trayMenu.close.assert_called_once_with()
        self.manager._bound_window.show_window.assert_called_once_with()

    def test_native_linux_context_is_left_to_shell(self):
        self.manager._native_context_menu = True

        self.manager._on_tray_activated(
            QSystemTrayIcon.ActivationReason.Context
        )

        self.manager._trayMenu.popup.assert_not_called()
        self.manager._bound_window.show_window.assert_not_called()

    def test_monitoring_action_reopens_panel_and_tracks_enabled_preference(self):
        manager = self.manager
        manager._settings = SimpleNamespace(floating_monitoring_panel_enabled=True)
        manager._tray = MagicMock()
        manager._actions = manager._create_actions()
        first = MagicMock()
        second = MagicMock()
        with patch.object(SysTrayManager, "_instance", manager):
            SysTrayManager.bind_window(first)
            manager._actions["monitoring"].trigger()
            first.show_floating_panel.assert_called_once()
            SysTrayManager.bind_window(second)
            manager._actions["monitoring"].trigger()
            second.show_floating_panel.assert_called_once()
            first.show_floating_panel.assert_called_once()
            SysTrayManager.sync_floating_panel_enabled(False)
            self.assertFalse(manager._actions["monitoring"].isEnabled())

    def test_accounts_action_opens_overview_and_restores_window(self):
        window = MagicMock()

        self.manager._open_accounts(window)

        window.browser.show_grid_view.assert_called_once_with()
        window.restore_window.assert_called_once_with()
        window.activateWindow.assert_called_once_with()
        window.raise_.assert_called_once_with()




class TaskbarBadgeTests(QtTestCase):
    def setUp(self):
        self.manager = object.__new__(SysTrayManager)
        self.manager._settings = SimpleNamespace(
            notification_counter_enabled=True, tray_icon_enabled=False)
        self.manager._tray = MagicMock()
        self.manager.current_icon = object()
        self.manager.number_notifications = 0
        self.application = MagicMock()
        patches = (
            patch.object(SysTrayManager, "_instance", self.manager),
            patch("zapzap.features.tray.sys_tray_manager.QApplication.instance",
                  return_value=self.application),
            patch("zapzap.features.tray.sys_tray_manager.TrayIcon.getIcon"),
        )
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_unread_updates_and_zero_reach_native_badge_with_tray_hidden(self):
        for count in (3, 8, 0):
            SysTrayManager.set_number_notifications(count)
        self.assertEqual(self.application.setBadgeNumber.call_args_list,
                         [call(3), call(8), call(0)])
        self.assertEqual(self.manager.number_notifications, 0)
        self.assertEqual(self.manager._tray.setIcon.call_count, 3)
        self.manager._tray.show.assert_not_called()

    def test_preference_refresh_clears_and_restores_current_count(self):
        SysTrayManager.set_number_notifications(5)
        self.manager._settings.notification_counter_enabled = False
        SysTrayManager.refresh()
        self.manager._settings.notification_counter_enabled = True
        SysTrayManager.refresh()
        self.assertEqual(self.application.setBadgeNumber.call_args_list,
                         [call(5), call(0), call(5)])

    def test_disabled_counter_keeps_new_unread_count_hidden(self):
        self.manager._settings.notification_counter_enabled = False
        SysTrayManager.set_number_notifications(9)
        self.application.setBadgeNumber.assert_called_once_with(0)
        self.assertEqual(self.manager.number_notifications, 9)

    def test_older_qt_still_updates_tray_without_badge_api(self):
        with patch("zapzap.features.tray.sys_tray_manager.QApplication.instance",
                   return_value=SimpleNamespace()):
            SysTrayManager.set_number_notifications(4)
        self.manager._tray.setIcon.assert_called_once()

    def test_repeated_icon_state_skips_tray_and_badge_updates(self):
        SysTrayManager.set_number_notifications(5)
        SysTrayManager.refresh()
        SysTrayManager.set_number_notifications(5)

        self.assertEqual(self.application.setBadgeNumber.call_args_list,
                         [call(5)])
        self.assertEqual(self.manager._tray.setIcon.call_count, 1)

    def test_theme_change_reapplies_icon_with_current_count(self):
        SysTrayManager.set_number_notifications(2)
        SysTrayManager.set_theme(TrayIcon.Type.SDark)

        self.assertEqual(self.manager._tray.setIcon.call_count, 2)
        self.assertEqual(self.manager.current_icon, TrayIcon.Type.SDark)


class TrayIconCacheTests(QtTestCase):
    def test_get_icon_caches_by_theme_and_count(self):
        TrayIcon.getIcon.cache_clear()
        self.addCleanup(TrayIcon.getIcon.cache_clear)

        first = TrayIcon.getIcon(TrayIcon.Type.Default, 3)
        again = TrayIcon.getIcon(TrayIcon.Type.Default, 3)
        other_theme = TrayIcon.getIcon(TrayIcon.Type.SLight, 3)
        other_count = TrayIcon.getIcon(TrayIcon.Type.Default, 4)

        self.assertIs(first, again)
        self.assertIsNot(first, other_theme)
        self.assertIsNot(first, other_count)


if __name__ == "__main__":
    unittest.main()
