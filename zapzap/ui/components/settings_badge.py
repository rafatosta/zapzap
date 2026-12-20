from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QFrame, QVBoxLayout

from zapzap.ui.primitives import Label
from zapzap.ui.typography import Typography


class SettingsBadge(Label):
    """Small status pill; its look comes from the global style sheet."""

    def __init__(self, text, kind="accent", parent=None):
        super().__init__(text, "body", parent)
        self.setObjectName("SettingsBadge")
        self.setProperty("zapzap", "settings-badge")
        font = self.font()
        font.setPixelSize(Typography.CAPTION)
        font.setWeight(QFont.Weight.Normal)
        self.setFont(font)
        self.set_kind(kind)

    def set_kind(self, kind):
        if self.property("kind") == kind:
            return
        self.setProperty("kind", kind)
        self.style().unpolish(self)
        self.style().polish(self)


class SettingsInfoBox(QFrame):
    """Bordered note; its look comes from the global style sheet."""

    def __init__(self, text, kind="accent", parent=None):
        super().__init__(parent)
        self.setObjectName("SettingsInfoBox")
        self.setProperty("zapzap", "settings-info-box")
        self.set_kind(kind)
        layout = QVBoxLayout(self)
        label = Label(text, "body")
        label.setWordWrap(True)
        layout.addWidget(label)

    def set_kind(self, kind):
        if self.property("kind") == kind:
            return
        self.setProperty("kind", kind)
        self.style().unpolish(self)
        self.style().polish(self)
