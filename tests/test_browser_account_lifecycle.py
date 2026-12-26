"""Regression tests for the browser's account runtime registry."""

from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from PyQt6.QtWidgets import QMenu

from qt_test_case import QtTestCase
# Import QtWebEngineWidgets before QtTestCase creates QApplication.
from zapzap.features.browser.web import web_view as _web_view  # noqa: F401
from zapzap.features.browser.shell.browser_controller import (
    AccountLifecycle,
    AccountRuntime,
    BrowserController,
)


class FakeSignal:
    def __init__(self):
        self.callbacks = []

    def connect(self, callback):
        self.callbacks.append(callback)

    def emit(self, *args):
        for callback in list(self.callbacks):
            callback(*args)


class FakeButton:
    def __init__(self, user, page_index):
        self.user = user
        self.page_index = page_index
        self.clicked = FakeSignal()
        self.customContextMenuRequested = FakeSignal()
        self.close = Mock()
        self.deleteLater = Mock()
        self.show = Mock()
        self.selected = Mock()
        self.unselected = Mock()
        self.update_notifications = Mock(side_effect=self._set_notifications)
        self.number_notifications = 0

    def _set_notifications(self, count):
        self.number_notifications = count

    def setObjectName(self, _name):
        pass

    def setContextMenuPolicy(self, _policy):
        pass


class FakePage:
    def __init__(self, user, position):
        self.user = user
        self.page_index = position
        self.update_button_signal = FakeSignal()
        self.disable_page = Mock()
        self.shutdown = Mock()
        self.remove_files = Mock()
        self.close = Mock()
        self.setParent = Mock()
        self.deleteLater = Mock()
        self._page_controller = SimpleNamespace(show_toast=Mock())

    def page(self):
        return self._page_controller


class FakeWebViewFactory:
    def __init__(self):
        self.pages = []
        self.removed_user_ids = []

    def __call__(self, user, position):
        page = FakePage(user, position)
        self.pages.append(page)
        return page

    def remove_user_files(self, user_id):
        self.removed_user_ids.append(user_id)


class FailingThenWorkingFactory(FakeWebViewFactory):
    def __init__(self):
        super().__init__()
        self.failures = 1

    def __call__(self, user, position):
        if self.failures:
            self.failures -= 1
            raise RuntimeError("simulated profile failure")
        return super().__call__(user, position)


class FakeStack:
    def __init__(self):
        self.widgets = []
        self.current = None

    def addWidget(self, widget):
        self.widgets.append(widget)

    def removeWidget(self, widget):
        if widget in self.widgets:
            self.widgets.remove(widget)
        if self.current is widget:
            self.current = None

    def currentWidget(self):
        return self.current

    def setCurrentWidget(self, widget):
        self.current = widget


class BrowserAccountLifecycleTest(QtTestCase):
    class Harness:
        _add_page = BrowserController._add_page
        _create_webview = BrowserController._create_webview
        _destroy_webview = BrowserController._destroy_webview
        _active_runtimes = BrowserController._active_runtimes
        _runtime_for_page = BrowserController._runtime_for_page
        _find_button_and_page_enabled = (
            BrowserController._find_button_and_page_enabled
        )
        _select_default_page = BrowserController._select_default_page
        _ensure_valid_selection = BrowserController._ensure_valid_selection
        disable_page = BrowserController.disable_page
        delete_page = BrowserController.delete_page
        close_pages = BrowserController.close_pages
        activate_account = BrowserController.activate_account
        switch_to_page = BrowserController.switch_to_page
        update_account_notifications = (
            BrowserController.update_account_notifications
        )
        _update_total_notifications = (
            BrowserController._update_total_notifications
        )
        _update_runtime_notifications = (
            BrowserController._update_runtime_notifications
        )
        _load_users = BrowserController._load_users
        add_new_user = BrowserController.add_new_user
        account_selector = BrowserController.account_selector
        account_runtimes = BrowserController.account_runtimes
        set_integrated_account_selector_enabled = (
            BrowserController.set_integrated_account_selector_enabled
        )
        _push_integrated_selector_disabled = (
            BrowserController._push_integrated_selector_disabled
        )
        _refresh_integrated_selector = (
            BrowserController._refresh_integrated_selector
        )

    def setUp(self):
        self.factory = FakeWebViewFactory()
        self.controller = self.Harness()
        self.controller.accounts_changed = FakeSignal()
        self.controller.page_count = 0
        self.controller._accounts = {}
        self.controller._webview_factory = self.factory
        self.controller._shutting_down = False
        self.controller._last_active_webview = None
        self.controller._reset_button_styles = Mock()
        self.controller.pages = FakeStack()
        self.controller.page_buttons_layout = Mock()
        self.controller.grid_view = Mock()
        self.controller._select_default_page = Mock()
        self.controller._update_user_menu = Mock()
        self.controller._update_total_notifications = Mock()

    @staticmethod
    def _user(user_id, enabled):
        return SimpleNamespace(id=user_id, name=user_id, enable=enabled, icon="")

    def _add(self, user):
        with patch(
            "zapzap.features.browser.shell.browser_controller."
            "BrowserPageButton",
            FakeButton,
        ):
            return self.controller._add_page(user)

    def test_startup_creates_webviews_only_for_enabled_accounts(self):
        enabled = self._add(self._user("enabled", True))
        second_enabled = self._add(self._user("background", True))
        disabled = self._add(self._user("disabled", False))

        self.assertEqual(len(self.factory.pages), 2)
        self.assertIs(enabled.page, self.factory.pages[0])
        self.assertIs(second_enabled.page, self.factory.pages[1])
        self.assertEqual(enabled.state, AccountLifecycle.ACTIVE)
        self.assertIsNone(disabled.page)
        self.assertEqual(disabled.state, AccountLifecycle.DISABLED)

    def test_one_profile_failure_is_isolated_and_can_be_retried(self):
        self.controller._webview_factory = FailingThenWorkingFactory()

        with self.assertLogs(
            "zapzap.features.browser.shell.browser_controller",
            level="ERROR",
        ):
            runtime = self._add(self._user("recoverable", True))

        self.assertIsNone(runtime.page)
        self.assertEqual(runtime.state, AccountLifecycle.ERROR)
        self.assertIsNotNone(self.controller._create_webview(runtime))
        self.assertEqual(runtime.state, AccountLifecycle.ACTIVE)

    def test_disabling_a_failed_profile_clears_the_error_state(self):
        self.controller._webview_factory = FailingThenWorkingFactory()
        with self.assertLogs(
            "zapzap.features.browser.shell.browser_controller",
            level="ERROR",
        ):
            runtime = self._add(self._user("failed", True))

        runtime.user.enable = False
        self.controller.disable_page(runtime.user)

        self.assertEqual(runtime.state, AccountLifecycle.DISABLED)

    def test_disable_enable_cycles_create_and_destroy_one_instance_each(self):
        user = self._user("cycle", True)
        runtime = self._add(user)
        first = runtime.page

        user.enable = False
        self.controller.disable_page(user)
        self.controller.disable_page(user)
        self.assertIsNone(runtime.page)
        first.disable_page.assert_called_once_with()

        user.enable = True
        self.controller.disable_page(user)
        second = runtime.page
        self.controller.disable_page(user)

        self.assertIsNot(first, second)
        self.assertEqual(len(self.factory.pages), 2)
        self.assertIs(runtime.page, second)

    def test_delete_cleans_active_and_never_instantiated_accounts(self):
        active_user = self._user("active", True)
        disabled_user = self._user("disabled", False)
        active = self._add(active_user)
        disabled = self._add(disabled_user)
        active_page = active.page

        self.controller.delete_page(active_user)
        self.controller.delete_page(disabled_user)

        active_page.shutdown.assert_called_once_with()
        active_page.remove_files.assert_called_once_with()
        self.assertEqual(self.factory.removed_user_ids, ["disabled"])
        self.assertEqual(self.controller._accounts, {})

    def test_close_is_idempotent_and_does_not_retain_pages(self):
        runtime = self._add(self._user("closing", True))
        page = runtime.page

        self.controller.close_pages()
        self.controller.close_pages()

        page.shutdown.assert_called_once_with()
        self.assertEqual(self.controller._accounts, {})
        self.assertIsNone(self.controller._last_active_webview)

    def test_notification_callback_resolves_current_registry_entry(self):
        user = self._user("messages", True)
        first = self._add(user)
        old_page = first.page

        old_page.update_button_signal.emit(first.position, 4)
        first.button.update_notifications.assert_called_once_with(4)
        self.controller.delete_page(user)

        replacement = self._add(user)
        old_page.update_button_signal.emit(first.position, 8)
        replacement.page.update_button_signal.emit(replacement.position, 2)

        replacement.button.update_notifications.assert_called_once_with(2)

    def test_repeated_unread_count_runs_the_downstream_update_once(self):
        runtime = self._add(self._user("repeat", True))
        page = runtime.page
        total = self.controller._update_total_notifications

        for _ in range(3):
            page.update_button_signal.emit(runtime.position, 4)
        runtime.button.update_notifications.assert_called_once_with(4)
        total.assert_called_once_with()

        page.update_button_signal.emit(runtime.position, 5)
        page.update_button_signal.emit(runtime.position, 5)
        page.update_button_signal.emit(runtime.position, 0)
        page.update_button_signal.emit(runtime.position, 0)
        self.assertEqual(
            [call.args for call in runtime.button.update_notifications.call_args_list],
            [(4,), (5,), (0,)],
        )
        self.assertEqual(total.call_count, 3)

    def test_unchanged_count_of_one_account_does_not_hide_another_account(self):
        first = self._add(self._user("first", True))
        second = self._add(self._user("second", True))
        total = self.controller._update_total_notifications

        first.page.update_button_signal.emit(first.position, 2)
        first.page.update_button_signal.emit(first.position, 2)
        second.page.update_button_signal.emit(second.position, 2)

        first.button.update_notifications.assert_called_once_with(2)
        second.button.update_notifications.assert_called_once_with(2)
        self.assertEqual(total.call_count, 2)

    def test_tray_total_follows_reload_reset_and_account_changes(self):
        self.controller._update_total_notifications = (
            BrowserController._update_total_notifications.__get__(
                self.controller
            )
        )
        first_user = self._user("first", True)
        first = self._add(first_user)
        second_user = self._user("second", True)
        second = self._add(second_user)
        self.controller.accounts_changed.callbacks.clear()
        changed = Mock()
        self.controller.accounts_changed.connect(changed)

        with patch(
            "zapzap.features.browser.shell.browser_controller.SysTrayManager"
        ) as tray:
            first.page.update_button_signal.emit(first.position, 4)
            first.page.update_button_signal.emit(first.position, 4)
            second.page.update_button_signal.emit(second.position, 3)
            second.page.update_button_signal.emit(second.position, 3)
            tray.set_number_notifications.assert_has_calls(
                [call(4), call(7)]
            )
            self.assertEqual(tray.set_number_notifications.call_count, 2)
            self.assertEqual(changed.call_count, 2)

            # A reload resets the title, so the same count is reported again.
            first.page.update_button_signal.emit(first.position, 0)
            first.page.update_button_signal.emit(first.position, 4)
            self.assertEqual(
                tray.set_number_notifications.call_args_list[-2:],
                [call(3), call(7)],
            )

            # Disabling resets the button, so the re-enabled page reports 4.
            first_user.enable = False
            self.controller.disable_page(first_user)
            self.assertEqual(first.button.number_notifications, 0)
            self.assertEqual(
                tray.set_number_notifications.call_args_list[-1], call(3)
            )
            first_user.enable = True
            self.controller.disable_page(first_user)
            first.page.update_button_signal.emit(first.position, 4)
            self.assertEqual(first.button.number_notifications, 4)
            self.assertEqual(
                tray.set_number_notifications.call_args_list[-1], call(7)
            )

            # A new account starts at zero and its first count is applied.
            third = self._add(self._user("third", True))
            third.page.update_button_signal.emit(third.position, 0)
            third.page.update_button_signal.emit(third.position, 1)
            self.assertEqual(
                tray.set_number_notifications.call_args_list[-1], call(8)
            )

    def test_activation_uses_stable_id_and_rejects_removed_account(self):
        runtime = self._add(self._user("target", True))
        self.controller.switch_to_page = Mock(return_value=True)

        self.assertTrue(self.controller.activate_account("target"))
        self.controller.switch_to_page.assert_called_once_with(
            runtime.page, runtime.button
        )
        self.assertFalse(self.controller.activate_account("missing"))

    def test_switching_accounts_never_reapplies_the_global_proxy(self):
        first = self._add(self._user("first", True))
        second = self._add(self._user("second", True))

        with patch(
            "zapzap.core.environment.proxy_manager.ProxyManager.apply"
        ) as apply_proxy:
            self.assertTrue(
                self.controller.switch_to_page(first.page, first.button)
            )
            self.assertTrue(
                self.controller.switch_to_page(second.page, second.button)
            )
            self.assertTrue(
                self.controller.switch_to_page(first.page, first.button)
            )

        apply_proxy.assert_not_called()

    def test_total_notifications_excludes_disabled_runtime(self):
        first = self._add(self._user("first", True))
        second = self._add(self._user("second", True))
        first.button.number_notifications = 3
        second.button.number_notifications = 5
        self.controller._update_total_notifications = (
            lambda: BrowserController._update_total_notifications(
                self.controller
            )
        )

        with patch(
            "zapzap.features.browser.shell.browser_controller."
            "SysTrayManager.set_number_notifications"
        ) as set_total:
            second.user.enable = False
            self.controller.disable_page(second.user)

        set_total.assert_called_with(3)

    def test_deleting_current_account_selects_the_next_enabled_account(self):
        current = self._add(self._user("current", True))
        remaining = self._add(self._user("remaining", True))
        self.controller.pages.current = current.page
        self.controller.switch_to_page = Mock()
        self.controller._select_default_page = (
            lambda: BrowserController._select_default_page(self.controller)
        )

        self.controller.delete_page(current.user)

        self.controller.switch_to_page.assert_called_once_with(
            remaining.page, remaining.button
        )

    def test_disabled_selector_refresh_does_not_build_entries_or_scan(self):
        self.controller._integrated_account_selector_enabled = False
        with (
            patch(
                "zapzap.features.browser.shell.browser_controller."
                "FloatingAccountEntry"
            ) as entry,
            patch.object(
                self.controller,
                "account_runtimes",
                side_effect=AssertionError("must not read accounts"),
            ),
            patch.object(
                self.controller,
                "_active_runtimes",
                side_effect=AssertionError("must not scan pages"),
            ),
        ):
            BrowserController._refresh_integrated_selector(self.controller)
        entry.assert_not_called()

    def test_disabled_selector_state_is_pushed_once_on_transition(self):
        self.controller._account_selector = None
        runtime = self._add(self._user("messages", True))
        runtime.page.set_integrated_selector_state = Mock()

        self.controller.set_integrated_account_selector_enabled(False)
        BrowserController._refresh_integrated_selector(self.controller)

        runtime.page.set_integrated_selector_state.assert_called_once_with(
            False, False
        )

    def test_enabled_selector_reports_other_unread_states(self):
        first = self._add(self._user("first", True))
        second = self._add(self._user("second", True))
        first.button.number_notifications = 2
        second.button.number_notifications = 1
        first.page.set_integrated_selector_state = Mock()
        second.page.set_integrated_selector_state = Mock()
        self.controller._integrated_account_selector_enabled = True
        self.controller._account_selector = SimpleNamespace(
            set_accounts=Mock(),
            is_selector_visible=lambda: True,
            hide=Mock(),
            popup_for=Mock(),
        )

        BrowserController._refresh_integrated_selector(self.controller)
        first.page.set_integrated_selector_state.assert_called_once_with(True, True)
        second.page.set_integrated_selector_state.assert_called_once_with(True, True)

        second.button.number_notifications = 0
        first.page.set_integrated_selector_state.reset_mock()
        second.page.set_integrated_selector_state.reset_mock()
        BrowserController._refresh_integrated_selector(self.controller)
        first.page.set_integrated_selector_state.assert_called_once_with(True, False)
        second.page.set_integrated_selector_state.assert_called_once_with(True, True)

    def test_first_enabled_account_is_selected_from_stable_registry_order(self):
        self._add(self._user("disabled", False))
        first_enabled = self._add(self._user("first-enabled", True))
        self._add(self._user("second-enabled", True))
        self.controller.switch_to_page = Mock()

        BrowserController._select_default_page(self.controller)

        self.controller.switch_to_page.assert_called_once_with(
            first_enabled.page, first_enabled.button
        )

    def test_deleting_last_active_account_selects_empty_grid(self):
        current = self._add(self._user("only", True))
        self.controller.pages.current = current.page
        self.controller.show_grid_view = Mock()
        self.controller._select_default_page = (
            lambda: BrowserController._select_default_page(self.controller)
        )

        self.controller.delete_page(current.user)

        self.controller.show_grid_view.assert_called_once_with()

    def test_deleting_non_current_account_preserves_current_selection(self):
        current = self._add(self._user("current", True))
        other = self._add(self._user("other", True))
        self.controller.pages.current = current.page

        self.controller.delete_page(other.user)

        self.controller._select_default_page.assert_not_called()
        self.assertIs(self.controller.pages.currentWidget(), current.page)

    def test_user_menu_shortcuts_are_contiguous_and_resolve_stable_ids(self):
        with patch.object(BrowserController, "_initialize"):
            browser = BrowserController()
        self.addCleanup(browser.deleteLater)
        browser.parent = SimpleNamespace(menuUsers=QMenu())
        browser.activate_account = Mock()
        users = (
            self._user("first", True),
            self._user("disabled", False),
            self._user("third", True),
        )
        browser._accounts = {
            user.id: AccountRuntime(user, FakeButton(user, position), position)
            for position, user in enumerate(users, start=1)
        }

        browser._update_user_menu()

        account_actions = [
            action for action in browser.parent.menuUsers.actions()
            if not action.isSeparator() and action.shortcut().toString() != "Ctrl+U"
        ]
        self.assertEqual(
            [action.shortcut().toString() for action in account_actions],
            ["Ctrl+1", "Ctrl+2"],
        )
        account_actions[1].trigger()
        browser.activate_account.assert_called_once_with("third")

    def test_single_process_startup_disables_extra_enabled_accounts_and_warns(self):
        first = self._user("first", True)
        first.save = Mock()
        second = self._user("second", True)
        second.save = Mock()
        self.controller._user_provider = lambda: [first, second]

        with (
            patch(
                "zapzap.features.browser.shell.browser_controller."
                "BrowserPageButton",
                FakeButton,
            ),
            patch(
                "zapzap.features.accounts.domain.user.User.is_single_process_mode",
                return_value=True,
            ),
            patch(
                "zapzap.features.alerts.alert_manager."
                "AlertManager.single_process_account_limit"
            ) as warn_limit,
        ):
            self.controller._load_users()

        self.assertTrue(first.enable)
        self.assertFalse(second.enable)
        second.save.assert_called_once_with()
        self.assertEqual(len(self.factory.pages), 1)
        warn_limit.assert_called_once_with(self.controller)

    def test_single_process_blocks_adding_or_enabling_second_account(self):
        first = self._add(self._user("first", True))
        second_user = self._user("second", False)
        second_user.save = Mock()
        second = self._add(second_user)

        with (
            patch(
                "zapzap.features.accounts.domain.user.User.is_single_process_mode",
                return_value=True,
            ),
            patch(
                "zapzap.features.alerts.alert_manager.AlertManager.limit_users"
            ) as limit_alert,
        ):
            self.controller.add_new_user()
            second_user.enable = True
            self.controller.disable_page(second_user)

        self.assertIsNotNone(first.page)
        self.assertIsNone(second.page)
        self.assertFalse(second_user.enable)
        second_user.save.assert_called_once_with()
        self.assertEqual(limit_alert.call_count, 2)


if __name__ == "__main__":
    import unittest

    unittest.main(verbosity=2)
