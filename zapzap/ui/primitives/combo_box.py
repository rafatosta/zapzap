"""ZapZap combo box primitive."""

from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QComboBox


class ComboBox(QComboBox):
    """ZapZap combo box styled from the active Qt palette.

    The box and its popup list share one set of rules in the global style
    sheet (``ThemeStylesheet.PRIMITIVES``); the popup is a child of the
    combo box, so the descendant rules reach it.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("zapzap", "combo-box")
        self.view().setObjectName("ZapZapComboBoxPopup")
        self.view().setMouseTracking(True)
        self.view().viewport().setMouseTracking(True)
        self._apply_font()

    def showPopup(self):
        self.view().setMinimumWidth(self.width())
        super().showPopup()

    def _apply_font(self):
        """Apply combo box typography using Qt's native font handling."""

        font = self.font()
        font.setWeight(QFont.Weight.Normal)
        self.setFont(font)
        self.view().setFont(font)
