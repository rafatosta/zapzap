"""ZapZap radio button primitive."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QRadioButton, QSizePolicy

from zapzap.ui.typography import Typography


class RadioButton(QRadioButton):
    """Adwaita-inspired radio button for ZapZap settings groups."""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)

        self.setObjectName("ZapRadioButton")
        self.setProperty("zapzap", "radio-button")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(52)

        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )

        self._apply_font()

    def _apply_font(self):
        """Apply radio button typography using Qt's native font handling."""

        font = self.font()
        font.setPixelSize(Typography.BODY)
        font.setWeight(QFont.Weight.Medium)

        self.setFont(font)
