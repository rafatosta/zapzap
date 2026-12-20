"""Grouped radio button container for settings pages."""

from PyQt6.QtWidgets import QVBoxLayout, QWidget

from .settings_divider import SettingsDivider


class SettingsRadioGroup(QWidget):
    """Adwaita-inspired vertical group for settings radio buttons."""

    def __init__(self, *radio_buttons, parent=None):
        super().__init__(parent)
        self.setObjectName("SettingsRadioGroup")
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(0)
        self._radio_buttons = []
        for radio_button in radio_buttons:
            self.add_radio_button(radio_button)

    def add_radio_button(self, radio_button):
        """Add a radio button, separated from the previous one."""
        if self._radio_buttons:
            self.layout.addWidget(SettingsDivider(self))
        self._radio_buttons.append(radio_button)
        self.layout.addWidget(radio_button)
