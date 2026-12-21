"""Regression tests for the permissions settings interface."""

import unittest
from unittest.mock import patch

from PyQt6.QtCore import Qt

from PyQt6.QtWidgets import QLabel

from qt_test_case import QtTestCase
from zapzap.ui.components import SettingsRestartBar
from zapzap.features.settings.pages.permissions.controller import (
    PermissionsSettingsController,
)
from zapzap.features.settings.pages.permissions.view import PermissionsSettingsView


class FakePermissionsSettingsModel:
    FLATPAK_OVERRIDE_COMMAND = "flatpak override test"

    def __init__(self, states=None):
        self.states = {
            permission_id: False
            for permission_id in (
                "microphone",
                "camera",
                "camera_microphone",
                "location",
                "screen_contents",
                "screen_contents_audio",
                "mouse_lock",
            )
        }
        self.states.update(states or {})
        self.changes = []

    def is_flatpak(self):
        return False

    def is_enabled(self, permission_id):
        return self.states[permission_id]

    def set_enabled(self, permission_id, enabled):
        self.states[permission_id] = enabled
        self.changes.append((permission_id, enabled))


class PermissionsSettingsUiTests(QtTestCase):

    def _controller(self, states=None):
        model = FakePermissionsSettingsModel(states)
        with patch(
            "zapzap.features.settings.pages.permissions.controller."
            "PermissionsSettingsModel",
            return_value=model,
        ):
            page = PermissionsSettingsController()
        return page, model

    def test_permissions_are_arranged_in_semantic_groups(self):
        page = PermissionsSettingsView()

        self.assertEqual(
            list(page.permission_sections),
            ["device_access", "sharing", "advanced"],
        )
        self.assertEqual(
            list(page.permission_rows),
            [
                "microphone",
                "camera",
                "camera_microphone",
                "location",
                "screen_contents",
                "screen_contents_audio",
                "mouse_lock",
            ],
        )
        self.assertEqual(page.btn_allow_all.text(), "Allow all")
        self.assertEqual(page.btn_remove_all.text(), "Remove all")
        self.assertTrue(
            page.btn_allow_all.focusPolicy() & Qt.FocusPolicy.TabFocus
        )
        self.assertTrue(
            page.btn_remove_all.focusPolicy() & Qt.FocusPolicy.TabFocus
        )

    def test_allow_all_updates_switches_and_persists_each_change(self):
        page, model = self._controller()
        screen = {"screen_contents", "screen_contents_audio"}

        self.assertFalse(page.btn_remove_all.isEnabled())
        page.btn_allow_all.click()

        # Screen sharing changes the startup graphics setup, so it stays
        # an explicit choice and "Allow all" leaves it off.
        for permission_id, row in page.permission_rows.items():
            expected = permission_id not in screen
            self.assertEqual(model.states[permission_id], expected)
            self.assertEqual(row.checkbox.isChecked(), expected)
        self.assertEqual(len(model.changes), len(page.permission_rows) - 2)
        self.assertFalse(page.btn_allow_all.isEnabled())
        self.assertTrue(page.btn_remove_all.isEnabled())

    def test_remove_all_also_turns_screen_sharing_off(self):
        page, model = self._controller({"screen_contents": True})

        page.btn_remove_all.click()

        self.assertEqual(model.changes, [("screen_contents", False)])
        self.assertFalse(any(model.states.values()))

    def test_remove_all_only_persists_permissions_that_change(self):
        page, model = self._controller({
            "microphone": True,
            "location": True,
        })

        page.btn_remove_all.click()

        self.assertFalse(any(model.states.values()))
        self.assertEqual(
            model.changes,
            [("microphone", False), ("location", False)],
        )
        self.assertTrue(page.btn_allow_all.isEnabled())
        self.assertFalse(page.btn_remove_all.isEnabled())

    def test_individual_switch_updates_global_action_states(self):
        page, model = self._controller()
        microphone = page.permission_rows["microphone"].checkbox

        microphone.setChecked(True)
        self.assertEqual(model.changes, [("microphone", True)])
        self.assertTrue(page.btn_allow_all.isEnabled())
        self.assertTrue(page.btn_remove_all.isEnabled())

        microphone.setChecked(False)
        self.assertFalse(page.btn_remove_all.isEnabled())

    def test_screen_sharing_switches_ask_for_a_full_restart(self):
        page, _model = self._controller()
        description = page.permission_sections["sharing"].findChild(
            QLabel, "SettingsSectionDescription"
        )
        self.assertIn("calls cannot share the screen", description.text())
        self.assertIn("not turned on by Allow all", description.text())
        self.assertIn("software rendering", description.text())

        page.permission_rows["camera"].checkbox.click()
        self.assertIsNone(page.restart_bar.restart_kind)

        page.permission_rows["screen_contents"].checkbox.click()
        self.assertEqual(
            page.restart_bar.restart_kind, SettingsRestartBar.APPLICATION
        )

        # Either switch keeps capture on, so only turning both off undoes it.
        page.permission_rows["screen_contents_audio"].checkbox.click()
        page.permission_rows["screen_contents"].checkbox.click()
        self.assertEqual(
            page.restart_bar.restart_kind, SettingsRestartBar.APPLICATION
        )
        page.btn_remove_all.click()
        self.assertIsNone(page.restart_bar.restart_kind)

        page.btn_allow_all.click()
        self.assertIsNone(page.restart_bar.restart_kind)

if __name__ == "__main__":
    unittest.main()
