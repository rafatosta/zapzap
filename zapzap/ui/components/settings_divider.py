from PyQt6.QtWidgets import QFrame


class SettingsDivider(QFrame):
    """Subtle separator used between rows in settings cards."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SettingsDivider")
        self.setProperty("zapzap", "divider")
        self.setFrameShape(QFrame.Shape.HLine)
        self.setFrameShadow(QFrame.Shadow.Plain)
