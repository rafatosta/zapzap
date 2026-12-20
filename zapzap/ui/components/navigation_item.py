"""Reusable navigation item for sidebars and step lists."""

from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QPushButton


class NavigationItem(QPushButton):
    """Palette-aware navigation button for application-level flows."""

    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setObjectName("SettingsNavButton")
        self.setProperty("zapzap", "navigation-item")
        self._apply_font()

    def _apply_font(self):
        font = self.font()
        font.setWeight(QFont.Weight.Medium)
        self.setFont(font)
