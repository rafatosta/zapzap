"""Regression tests for the appearance settings hierarchy."""

import unittest
from unittest.mock import Mock, patch

from PyQt6.QtGui import QResizeEvent
from PyQt6.QtWidgets import QApplication, QBoxLayout

from qt_test_case import QtTestCase
from zapzap.features.settings.pages.appearance.controller import (
    AppearanceSettingsController,
)
from zapzap.features.settings.pages.appearance.view import (
    AppearanceSettingsView,
)
from zapzap.ui.components import (
    SUBSETTING_INDENT,
    SettingsRestartBar,
)
class FakeAppearanceSettingsModel:

    def __init__(
        self,
        tray_enabled=False,
        csr_enabled=False,
        scale=100,
        floating_monitoring_panel_enabled=False,
        integrated_account_selector_enabled=False,
        resizable_chat_list_enabled=False,
        unified_sidebar_enabled=True,
        hide_meta_ai_enabled=False,
    ):
        self.floating_panel_mode = "always"
        self.floating_panel_on_top = False
        self.floating_panel_remember_position = True
        self.floating_panel_lock_position = False
        self.browser_sidebar_visible = True
        self.menubar_visible = True
        self.scale = scale
        self.tray_icon_enabled = tray_enabled
        self.notification_counter_enabled = True
        self.grid_columns = 2
        self.csr_enabled = csr_enabled
        self.csr_button_theme = "default"
        self.csr_show_minimize_button = True
        self.csr_show_maximize_button = False
        self.csr_buttons_direction = "right"
        self.theme = "auto"
        self.tray_theme = "default"
        self.floating_monitoring_panel_enabled = floating_monitoring_panel_enabled
        self.integrated_account_selector_enabled = (
            integrated_account_selector_enabled
        )
        self.resizable_chat_list_enabled = resizable_chat_list_enabled
        self.unified_sidebar_enabled = unified_sidebar_enabled
        self.hide_meta_ai_enabled = hide_meta_ai_enabled

    @staticmethod
    def available_csr_button_themes():
        return ["default", "adwaita"]

    @staticmethod
    def apply_tray_icon_enabled(_enabled):
        pass

    @staticmethod
    def apply_tray_theme(_theme):
        pass

    @staticmethod
    def apply_theme(_theme):
        pass

    @staticmethod
    def refresh_tray():
        pass


class AppearanceSettingsUiTests(QtTestCase):

    def _controller(self, **states):
        model = FakeAppearanceSettingsModel(**states)
        with patch(
            "zapzap.features.settings.pages.appearance.controller."
            "AppearanceSettingsModel",
            return_value=model,
        ):
            page = AppearanceSettingsController()
        return page, model

    def test_compound_settings_have_explicit_group_labels_and_clear_copy(self):
        page = AppearanceSettingsView()

        self.assertEqual(
            page.tray_groupBox.title_label.text(),
            "Show tray icon",
        )
        self.assertEqual(
            page.notificationCounter_row.title_label.text(),
            "Unread counter",
        )
        self.assertEqual(page.tray_style_header.title_label.text(), "Icon style")
        self.assertEqual(
            page.csr_groupBox.title_label.text(),
            "Use custom decoration",
        )
        self.assertEqual(
            page.csr_theme_row.title_label.text(),
            "Button style",
        )
        self.assertEqual(
            page.csr_visible_buttons_group.header.title_label.text(),
            "Visible buttons",
        )
        self.assertEqual(
            page.csr_direction_row.title_label.text(),
            "Button position",
        )

    def test_interface_scale_options_cover_full_range_in_five_percent_steps(self):
        page = AppearanceSettingsView()
        scales = [
            int(page.scaleComboBox.itemText(index).split()[0])
            for index in range(page.scaleComboBox.count())
        ]

        self.assertEqual(scales[0], 50)
        self.assertEqual(scales[-1], 200)
        self.assertIn(95, scales)
        self.assertIn(105, scales)
        self.assertTrue(all(
            current - previous == 5
            for previous, current in zip(scales, scales[1:])
        ))

    def test_persisted_interface_scales_are_loaded(self):
        for scale in (75, 95, 100, 125, 150):
            with self.subTest(scale=scale):
                page, _model = self._controller(scale=scale)
                self.assertEqual(page.scaleComboBox.currentText(), f"{scale} %")
                page.close()

    def test_changing_interface_scale_saves_integer_and_requires_restart(self):
        page, model = self._controller(scale=95)

        page.scaleComboBox.setCurrentText("105 %")

        self.assertEqual(model.scale, 105)
        self.assertEqual(
            page.restart_bar.restart_kind,
            SettingsRestartBar.APPLICATION,
        )

    @staticmethod
    def _resize_to_width(widget, width):
        """Resize and deliver the event without going through the queue.

        The group is nested several layouts deep, so a posted resize races
        with the parent layout reassigning the geometry.
        """
        previous = widget.size()
        widget.resize(width, previous.height())
        QApplication.sendEvent(widget, QResizeEvent(widget.size(), previous))

    def test_visible_button_group_wraps_when_narrow(self):
        page = AppearanceSettingsView()
        group = page.csr_visible_buttons_group

        self._resize_to_width(group, 600)
        self.assertEqual(
            group.rows_layout.direction(),
            QBoxLayout.Direction.LeftToRight,
        )
        self.assertTrue(all(
            row.maximumWidth() == group.MAX_COLUMN_WIDTH
            for row in group.rows
        ))

        self._resize_to_width(group, 420)
        self.assertEqual(
            group.rows_layout.direction(),
            QBoxLayout.Direction.TopToBottom,
        )
        self.assertTrue(all(
            row.maximumWidth() > group.MAX_COLUMN_WIDTH
            for row in group.rows
        ))
        page.close()

    def test_visible_button_group_keeps_independent_switches(self):
        page = AppearanceSettingsView()
        group = page.csr_visible_buttons_group

        self.assertIs(
            group.rows[0].checkbox,
            page.csr_show_minimize_checkBox,
        )
        self.assertIs(
            group.rows[1].checkbox,
            page.csr_show_maximize_checkBox,
        )
        page.close()

    def test_disabled_masters_preserve_all_child_values(self):
        page, model = self._controller(
            tray_enabled=False,
            csr_enabled=False,
        )

        self.assertFalse(page.tray_options_group.isEnabled())
        self.assertFalse(page.csr_options_group.isEnabled())
        self.assertTrue(page.notificationCounter.isChecked())
        self.assertTrue(page.csr_show_minimize_checkBox.isChecked())
        self.assertFalse(page.csr_show_maximize_checkBox.isChecked())

        page.tray_groupBox.checkbox.setChecked(True)
        page.csr_groupBox.checkbox.setChecked(True)

        self.assertTrue(page.tray_options_group.isEnabled())
        self.assertTrue(page.csr_options_group.isEnabled())
        self.assertTrue(page.notificationCounter.isChecked())
        self.assertTrue(page.csr_show_minimize_checkBox.isChecked())
        self.assertFalse(page.csr_show_maximize_checkBox.isChecked())
        self.assertTrue(model.notification_counter_enabled)
        self.assertTrue(model.csr_show_minimize_button)
        self.assertFalse(model.csr_show_maximize_button)

    def test_quick_access_section_has_two_independent_switches(self):
        page = AppearanceSettingsView()

        self.assertEqual(
            page.floating_monitoring_panel_row.title_label.text(),
            "Floating monitoring panel",
        )
        self.assertEqual(
            page.integrated_account_selector_row.title_label.text(),
            "Integrated account selector",
        )
        self.assertIsNot(
            page.floating_monitoring_panel_enabled,
            page.integrated_account_selector_enabled,
        )
        page.close()

    def test_quick_access_switches_have_accessible_names(self):
        page = AppearanceSettingsView()

        for row in (
            page.floating_monitoring_panel_row,
            page.integrated_account_selector_row,
        ):
            self.assertEqual(
                row.control.accessibleName(),
                row.title_label.text(),
            )
            self.assertTrue(row.control.accessibleDescription())
        page.close()

    def test_persisted_quick_access_preferences_are_loaded(self):
        page, _model = self._controller(
            floating_monitoring_panel_enabled=True,
            integrated_account_selector_enabled=True,
        )

        self.assertTrue(page.floating_monitoring_panel_enabled.isChecked())
        self.assertTrue(page.integrated_account_selector_enabled.isChecked())
        page.close()

    def test_toggling_quick_access_switches_saves_independent_preferences(self):
        page, model = self._controller()
        window = Mock()
        app = Mock()
        app.getWindow.return_value = window

        with patch(
            "zapzap.features.settings.pages.appearance.controller."
            "QApplication.instance",
            return_value=app,
        ):
            page.floating_monitoring_panel_enabled.click()

            self.assertTrue(model.floating_monitoring_panel_enabled)
            self.assertFalse(model.integrated_account_selector_enabled)
            self.assertFalse(
                page.integrated_account_selector_enabled.isChecked()
            )
            window.set_floating_monitoring_panel_enabled.assert_called_once_with(
                True, persist=False
            )

            page.integrated_account_selector_enabled.click()

            self.assertTrue(model.floating_monitoring_panel_enabled)
            self.assertTrue(model.integrated_account_selector_enabled)
            window.browser.set_integrated_account_selector_enabled.assert_called_once_with(
                True
            )
        page.close()

    def test_compact_action_enables_resizing_and_applies_minimum(self):
        page, model = self._controller()
        window = Mock()
        app = Mock()
        app.getWindow.return_value = window
        with patch(
            "zapzap.features.settings.pages.appearance.controller.QApplication.instance",
            return_value=app,
        ):
            page.compact_chat_list_row.button.click()
            self.assertTrue(model.resizable_chat_list_enabled)
            self.assertTrue(page.resizable_chat_list.isChecked())
            self.assertTrue(page.resizable_chat_list.isEnabled())
            window.browser.set_resizable_chat_list_enabled.assert_called_once_with(True)
            window.browser.compact_chat_list.assert_called_once_with()
        page.close()

    def test_hide_meta_ai_switch_lives_in_the_interface_card_and_is_off(self):
        page, _model = self._controller()

        self.assertIs(page.hide_meta_ai_row.parentWidget(), page.interface_card)
        self.assertIs(page.hide_meta_ai, page.hide_meta_ai_row.checkbox)
        self.assertEqual(page.hide_meta_ai_row.title_label.text(), "Hide Meta AI")
        self.assertEqual(
            page.hide_meta_ai.accessibleName(),
            page.hide_meta_ai_row.title_label.text(),
        )
        self.assertTrue(page.hide_meta_ai.accessibleDescription())
        self.assertFalse(page.hide_meta_ai.isChecked())
        page.close()

    def test_persisted_hide_meta_ai_preference_is_loaded(self):
        page, _model = self._controller(hide_meta_ai_enabled=True)

        self.assertTrue(page.hide_meta_ai.isChecked())
        page.close()

    def test_toggling_hide_meta_ai_saves_and_applies_live(self):
        page, model = self._controller()
        window = Mock()
        app = Mock()
        app.getWindow.return_value = window

        with patch(
            "zapzap.features.settings.pages.appearance.controller."
            "QApplication.instance",
            return_value=app,
        ):
            page.hide_meta_ai.click()
            self.assertTrue(model.hide_meta_ai_enabled)
            window.browser.set_hide_meta_ai_enabled.assert_called_once_with(True)

            page.hide_meta_ai.click()
            self.assertFalse(model.hide_meta_ai_enabled)
            window.browser.set_hide_meta_ai_enabled.assert_called_with(False)
        page.close()

    def test_resizable_chat_list_switch_lives_in_the_interface_card(self):
        page = AppearanceSettingsView()

        self.assertIs(page.resizable_chat_list_row.parentWidget(), page.interface_card)
        self.assertIs(
            page.resizable_chat_list,
            page.resizable_chat_list_row.checkbox,
        )
        self.assertEqual(
            page.resizable_chat_list.accessibleName(),
            page.resizable_chat_list_row.title_label.text(),
        )
        self.assertTrue(page.resizable_chat_list.accessibleDescription())
        page.close()

    def test_unified_sidebar_switch_lives_in_the_interface_card(self):
        page = AppearanceSettingsView()

        self.assertIs(page.unified_sidebar_row.parentWidget(), page.interface_card)
        self.assertEqual(
            page.unified_sidebar.accessibleName(),
            page.unified_sidebar_row.title_label.text(),
        )
        self.assertTrue(page.unified_sidebar.accessibleDescription())
        page.close()

    def test_unified_sidebar_switch_loads_saves_and_applies_live(self):
        page, model = self._controller()
        self.assertTrue(page.unified_sidebar.isChecked())
        window = Mock()
        app = Mock()
        app.getWindow.return_value = window

        with patch(
            "zapzap.features.settings.pages.appearance.controller."
            "QApplication.instance",
            return_value=app,
        ):
            page.unified_sidebar.click()

            self.assertFalse(model.unified_sidebar_enabled)
            window.browser.set_unified_sidebar_enabled.assert_called_once_with(
                False
            )
        page.close()

    def test_persisted_resizable_chat_list_preference_is_loaded(self):
        page, _model = self._controller(resizable_chat_list_enabled=True)

        self.assertTrue(page.resizable_chat_list.isChecked())
        page.close()

    def test_toggling_resizable_chat_list_saves_and_applies_live(self):
        page, model = self._controller()
        window = Mock()
        app = Mock()
        app.getWindow.return_value = window

        with patch(
            "zapzap.features.settings.pages.appearance.controller."
            "QApplication.instance",
            return_value=app,
        ):
            page.resizable_chat_list.click()

            self.assertTrue(model.resizable_chat_list_enabled)
            window.browser.set_resizable_chat_list_enabled.assert_called_once_with(
                True
            )

            page.resizable_chat_list.click()

            self.assertFalse(model.resizable_chat_list_enabled)
            window.browser.set_resizable_chat_list_enabled.assert_called_with(
                False
            )
        page.close()

    def test_floating_options_are_grouped_hidden_and_preserved(self):
        page, model = self._controller()
        self.assertFalse(page.floating_options_group.isEnabled())
        self.assertTrue(page.floating_options_group.isHidden())
        self.assertTrue(page.floating_remember_row.checkbox.isChecked())
        self.assertEqual(page.floating_mode.currentData(), "always")
        self.assertEqual(page.floating_options_group.layout.contentsMargins().left(), SUBSETTING_INDENT)
        self.assertTrue(model.floating_panel_remember_position)
        page.close()

    def test_floating_controls_apply_live_and_show_without_toggling_preference(self):
        page, model = self._controller(floating_monitoring_panel_enabled=True)
        self.assertFalse(page.floating_options_group.isHidden())
        window = Mock()
        app = Mock()
        app.getWindow.return_value = window
        with patch(
            "zapzap.features.settings.pages.appearance.controller.QApplication.instance",
            return_value=app,
        ):
            page.floating_mode.setCurrentIndex(page.floating_mode.findData("when_hidden"))
            self.assertEqual(model.floating_panel_mode, "when_hidden")
            window.apply_floating_panel_options.assert_called_with(reset_visibility=True)
            page.floating_on_top_row.checkbox.click()
            self.assertTrue(model.floating_panel_on_top)
            page.floating_show_row.button.click()
            window.show_floating_panel.assert_called_once_with()
            page.floating_reset_row.button.click()
            window.reset_floating_panel_position.assert_called_once_with()
            page.floating_monitoring_panel_enabled.click()
            self.assertFalse(page.floating_options_group.isEnabled())
            self.assertTrue(page.floating_options_group.isHidden())
            self.assertTrue(model.floating_panel_on_top)
            self.assertEqual(model.floating_panel_mode, "when_hidden")
            page.floating_monitoring_panel_enabled.click()
            self.assertTrue(page.floating_options_group.isEnabled())
            self.assertFalse(page.floating_options_group.isHidden())
            self.assertTrue(model.floating_panel_on_top)
            self.assertEqual(model.floating_panel_mode, "when_hidden")
        page.close()

    def test_wayland_placement_controls_explain_desktop_limitation(self):
        with patch(
            "zapzap.ui.components.floating_monitoring_panel.QGuiApplication.platformName",
            return_value="wayland",
        ):
            page = AppearanceSettingsView()
        for row in (page.floating_remember_row, page.floating_lock_row, page.floating_reset_row):
            self.assertFalse(row.isEnabled())
        self.assertIn("Wayland", page.floating_remember_row.description_label.text())
        page.close()

    def test_child_controls_have_accessible_names(self):
        page = AppearanceSettingsView()

        for row in (
            page.tray_groupBox,
            page.notificationCounter_row,
            page.csr_groupBox,
            page.csr_theme_row,
            page.csr_show_minimize_row,
            page.csr_show_maximize_row,
            page.csr_direction_row,
        ):
            self.assertEqual(
                row.control.accessibleName(),
                row.title_label.text(),
            )
            self.assertTrue(row.control.accessibleDescription())

    def test_browser_sidebar_has_only_the_visibility_setting(self):
        page = AppearanceSettingsView()

        self.assertIs(
            page.interface_card.layout.itemAt(0).widget(),
            page.browser_sidebar_row,
        )
        self.assertFalse(hasattr(page, "sidebar_button_options_group"))
        self.assertFalse(hasattr(page, "sidebar_button_integrated_radioButton"))
        self.assertFalse(hasattr(page, "sidebar_button_floating_radioButton"))
        self.assertFalse(hasattr(page, "quick_access_enabled"))

    def test_browser_sidebar_switch_only_changes_sidebar_visibility(self):
        page, _model = self._controller()
        window = Mock()
        app = Mock()
        app.getWindow.return_value = window

        with patch(
            "zapzap.features.settings.pages.appearance.controller."
            "QApplication.instance",
            return_value=app,
        ):
            page.browser_sidebar.click()

        window.set_sidebar_visible.assert_called_once_with(False)

if __name__ == "__main__":
    unittest.main()
