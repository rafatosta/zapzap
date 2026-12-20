"""ZapZap close button primitive."""

from gettext import gettext as _

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QPushButton

from zapzap.ui.typography import Typography


class CloseButton(QPushButton):
    """Small icon-only close button styled from the active Qt palette."""

    SIZE = 28
    FONT_SIZE = Typography.ICON
    BORDER_RADIUS = 8

    def __init__(self, parent=None, *, tooltip=None, circular=False):
        super().__init__("×", parent)

        self.setObjectName("ZapZapCloseButton")
        self.setProperty("zapzap", "close-button")
        self.setProperty("circular", circular)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(QSize(self.SIZE, self.SIZE))
        self.setToolTip(tooltip or _("Close"))
        self.setAccessibleName(self.toolTip())

        self._apply_font()

    def _apply_font(self):
        """Apply close button typography using Qt's native font handling."""

        font = self.font()
        font.setPixelSize(self.FONT_SIZE)
        font.setWeight(QFont.Weight.Medium)

        self.setFont(font)
