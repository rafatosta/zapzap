"""ZapZap button primitive."""

from typing import Literal

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QPushButton

from zapzap.ui.typography import Typography


ButtonVariant = Literal["default", "primary", "warning", "danger"]


class Button(QPushButton):
    """ZapZap push button styled from the active ZapZap palette.

    The look comes from the global style sheet (``ThemeStylesheet``) through
    the ``buttonVariant`` property, which the theme rebuilds on every palette
    change, so buttons need no per-instance style or theme connection.
    """

    DEFAULT = "default"
    PRIMARY = "primary"
    WARNING = "warning"
    DANGER = "danger"

    def __init__(self, text="", variant: ButtonVariant = DEFAULT, parent=None):
        super().__init__(text, parent)

        self.variant = variant
        self.setProperty("buttonVariant", variant)

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._apply_font()

    def set_variant(self, variant: ButtonVariant):
        """Change button visual variant."""

        if variant == self.variant:
            return
        self.variant = variant
        self.setProperty("buttonVariant", variant)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def _apply_font(self):
        """Apply button typography using Qt's native font handling."""

        font = self.font()
        font.setPixelSize(Typography.BODY)
        font.setWeight(QFont.Weight.Medium)
        self.setFont(font)
