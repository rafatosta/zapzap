"""Regression tests for the accessible names of settings row controls."""

import importlib
import inspect
import pkgutil
import unittest

from PyQt6 import sip
from PyQt6.QtWidgets import QAbstractButton, QWidget

from qt_test_case import QtTestCase
import zapzap.features.settings.pages as settings_pages
from zapzap.ui.primitives.segmented_control import SegmentOption
from zapzap.ui.components.settings_rows import (
    SettingsActionRow,
    SettingsPathRow,
    SettingsSegmentedRow,
    SettingsSelectRow,
    SettingsSwitchRow,
    SettingsTextRow,
    _BaseRow,
)


def named_control(row):
    # A path row's control is a container; the field is what gets focus.
    return row.line_edit if isinstance(row, SettingsPathRow) else row.control


class SettingsRowAccessibilityTests(QtTestCase):

    def _row(self, row):
        self.addCleanup(lambda: sip.delete(row))
        return row

    def test_controls_take_the_row_title_and_description(self):
        rows = (
            self._row(SettingsSwitchRow("Menu bar", "Show the main window menu bar.")),
            self._row(SettingsSelectRow("Interface scale", "Scale the interface.", ["100 %"])),
            self._row(SettingsTextRow("Server", "Proxy host name.")),
        )
        for row in rows:
            with self.subTest(row=type(row).__name__):
                self.assertEqual(row.control.accessibleName(), row.title_label.text())
                self.assertEqual(row.control.accessibleDescription(), row.description_label.text())

    def test_a_row_without_description_describes_its_control_with_the_title(self):
        row = self._row(SettingsSelectRow("Grid columns"))

        self.assertEqual(row.control.accessibleDescription(), "Grid columns")

    def test_a_button_keeps_its_text_as_name_and_gets_its_row_as_context(self):
        # The visible text stays in the name, which voice control matches.
        row = self._row(SettingsActionRow("Compact chat list", "Set the chat list to 85 px.", "Apply"))

        self.assertEqual(row.button.accessibleName(), "")
        self.assertEqual(row.button.text(), "Apply")
        self.assertEqual(row.button.accessibleDescription(), "Compact chat list")

    def test_a_path_row_names_its_field_and_gives_its_button_context(self):
        row = self._row(SettingsPathRow("Download folder", "Where files are saved."))

        self.assertEqual(row.line_edit.accessibleName(), "Download folder")
        self.assertEqual(row.line_edit.accessibleDescription(), "Where files are saved.")
        self.assertEqual(row.button.accessibleDescription(), "Download folder")
        self.assertEqual(row.control.accessibleName(), "")

    def test_a_name_set_before_the_row_is_kept(self):
        control = QWidget()
        control.setAccessibleName("Custom name")
        control.setAccessibleDescription("Custom description")

        row = self._row(_BaseRow("Title", "Description", control))

        self.assertEqual(row.control.accessibleName(), "Custom name")
        self.assertEqual(row.control.accessibleDescription(), "Custom description")

    def test_a_segmented_row_keeps_the_description_its_control_sets(self):
        row = self._row(SettingsSegmentedRow("Theme", "Pick a theme.", options=(SegmentOption("a", "A"), SegmentOption("b", "B")), value="a"))

        self.assertEqual(row.segmented.accessibleName(), "Theme")
        # The control describes itself with the selected option.
        self.assertEqual(row.segmented.accessibleDescription(), "A")


class SettingsPagesAccessibilityTests(QtTestCase):

    def test_every_row_control_on_every_settings_page_has_a_name(self):
        pages = 0
        unnamed = []
        modules = list(pkgutil.iter_modules(settings_pages.__path__))
        for info in modules:
            module = importlib.import_module(f"{settings_pages.__name__}.{info.name}.controller")
            for name, cls in inspect.getmembers(module, inspect.isclass):
                if cls.__module__ != module.__name__ or not name.endswith("SettingsController"):
                    continue
                page = cls()
                self.addCleanup(lambda page=page: sip.delete(page))
                pages += 1
                for row in page.findChildren(_BaseRow):
                    control = named_control(row)
                    if control is None:
                        continue
                    # A button with text is named by its text.
                    text = control.text() if isinstance(control, QAbstractButton) else ""
                    if not (control.accessibleName() or text):
                        unnamed.append(f"{name}: {row.title_label.text()}")

        self.assertEqual(pages, len(modules))
        self.assertEqual(unnamed, [])


if __name__ == "__main__":
    unittest.main()
