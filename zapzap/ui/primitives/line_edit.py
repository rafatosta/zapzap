"""ZapZap line edit primitive."""

from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QLineEdit


class LineEdit(QLineEdit):
    """ZapZap line edit styled from the active Qt palette."""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setProperty("zapzap", "line-edit")
        self._apply_font()

    def _apply_font(self):
        """Apply line edit typography using Qt's native font handling."""

        font = self.font()
        font.setWeight(QFont.Weight.Normal)
        self.setFont(font)
