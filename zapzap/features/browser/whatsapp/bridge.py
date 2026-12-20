"""The QWebChannel object that WhatsApp Web scripts call back into.

``theme_controller.js`` reaches it as ``channel.objects.zapZapBridge`` and
shares it with ``native_navigation.js`` as ``window._zapZapBridge``. The
slot names are part of that contract and must not change. The bridge only
turns each call into a Qt signal; deciding what to do is the owner's job.
"""

from __future__ import annotations

from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot
from PyQt6.QtWebChannel import QWebChannel

BRIDGE_OBJECT_NAME = "zapZapBridge"


class ZapZapBridge(QObject):
    theme_ready = pyqtSignal()
    page_theme_changed = pyqtSignal(str, bool)
    theme_failed = pyqtSignal(str)
    quick_accounts_ready = pyqtSignal()
    quick_accounts_clicked = pyqtSignal(int, int, int, int)
    native_navigation_changed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.web_channel = QWebChannel(self)
        self.web_channel.registerObject(BRIDGE_OBJECT_NAME, self)

    @pyqtSlot()
    def on_theme_controller_injection_success(self):
        self.theme_ready.emit()

    @pyqtSlot(str, bool)
    def on_waweb_theme_changed(self, new_theme_value: str, system_theme_mode: bool):
        # Redundant protection against theme changes fired from WhatsApp Web's
        # own settings: the owner reapplies ZapZap's theme.
        self.page_theme_changed.emit(new_theme_value, system_theme_mode)

    @pyqtSlot(str)
    def on_theme_controller_failure(self, message: str):
        self.theme_failed.emit(message)

    @pyqtSlot()
    def on_quick_accounts_controller_ready(self):
        self.quick_accounts_ready.emit()

    @pyqtSlot(int, int, int, int)
    def open_recent_accounts(self, x, y, width, height):
        """Report the selector button's rectangle in CSS pixels."""
        self.quick_accounts_clicked.emit(x, y, width, height)

    @pyqtSlot(str)
    def on_native_navigation_state(self, state: str):
        """Report the native navigation state as JSON; the owner validates it."""
        self.native_navigation_changed.emit(state)
