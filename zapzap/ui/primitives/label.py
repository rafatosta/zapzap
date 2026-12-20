"""ZapZap label primitive."""

from typing import Literal

from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QLabel

from zapzap.ui.typography import Typography


LabelVariant = Literal[
    "title",
    "description",
    "section_title",
    "section_description",
    "row_title",
    "row_description",
    "body",
    "brand",
    "muted",
]


class Label(QLabel):
    """ZapZap label with reusable visual variants from the active Qt palette.

    Size and weight live in the widget's ``QFont``; the color comes from the
    global style sheet (``ThemeStylesheet.PRIMITIVES``) through the
    ``labelVariant`` property, including the disabled color.
    """

    # variant: (pixel size, weight)
    VARIANTS = {
        "title": (Typography.TITLE, QFont.Weight.DemiBold),
        "description": (Typography.SMALL, QFont.Weight.Normal),
        "section_title": (Typography.SUBTITLE, QFont.Weight.DemiBold),
        "section_description": (Typography.SMALL, QFont.Weight.Normal),
        "row_title": (Typography.BODY, QFont.Weight.Medium),
        "row_description": (Typography.SMALL, QFont.Weight.Normal),
        "body": (Typography.BODY, QFont.Weight.Normal),
        "brand": (Typography.SMALL, QFont.Weight.Normal),
        "muted": (Typography.BODY, QFont.Weight.Normal),
    }
    WRAPPED_VARIANTS = frozenset({
        "description",
        "section_description",
        "row_description",
        "brand",
    })

    def __init__(self, text="", variant: LabelVariant = "body", parent=None):
        super().__init__(text, parent)
        if variant not in self.VARIANTS:
            variant = "body"
        self.variant = variant
        self.setProperty("labelVariant", variant)
        self.setWordWrap(variant in self.WRAPPED_VARIANTS)
        self._apply_font()

    def _apply_font(self):
        size, weight = self.VARIANTS[self.variant]
        font = self.font()
        font.setPixelSize(size)
        font.setWeight(weight)
        self.setFont(font)
