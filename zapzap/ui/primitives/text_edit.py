"""ZapZap multiline text edit primitive."""

from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QTextEdit


class TextEdit(QTextEdit):
    """Palette-aware multiline editor matching the shared line edit."""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setProperty("zapzap", "text-edit")
        self._apply_font()

    def _apply_font(self):
        font = self.font()
        font.setWeight(QFont.Weight.Normal)
        self.setFont(font)
