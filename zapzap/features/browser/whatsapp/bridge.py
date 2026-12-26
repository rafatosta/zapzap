"""The QWebChannel object that WhatsApp Web scripts call back into.

``theme_controller.js`` reaches it as ``channel.objects.zapZapBridge`` and
shares it with ``native_navigation.js`` and ``video_fallback.js`` as
``window._zapZapBridge``. The slot names are part of that contract and must
not change. The bridge only turns each call into a Qt signal; deciding what to
do is the owner's job. Videos arrive in pieces, which it joins first.
"""

from __future__ import annotations

from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot
from PyQt6.QtWebChannel import QWebChannel

from zapzap.features.browser.whatsapp.video_transfer import VideoTransfer

BRIDGE_OBJECT_NAME = "zapZapBridge"


class ZapZapBridge(QObject):
    theme_ready = pyqtSignal()
    page_theme_changed = pyqtSignal(str, bool)
    theme_failed = pyqtSignal(str)
    quick_accounts_ready = pyqtSignal()
    quick_accounts_clicked = pyqtSignal(int, int, int, int)
    native_navigation_changed = pyqtSignal(str)
    video_started = pyqtSignal()
    video_progress = pyqtSignal(int, int)
    video_ready = pyqtSignal(bytes)
    video_failed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._video = VideoTransfer()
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

    @pyqtSlot(str, result=bool)
    def begin_video(self, token: str) -> bool:
        """The page is about to send a video its engine cannot decode."""
        if not self._video.begin(token):
            return False
        self.video_started.emit()
        # The owner cancels at once when it cannot show a player.
        return self._video.is_current(token)

    @pyqtSlot(str, int, int, str, result=bool)
    def video_piece(self, token: str, offset: int, total: int, data: str) -> bool:
        """Receive one Base64 piece; False tells the page to stop."""
        if not self._video.is_current(token):
            return False
        if not self._video.append(token, offset, total, data):
            self.cancel_video()
            self.video_failed.emit()
            return False
        self.video_progress.emit(self._video.received, self._video.total)
        return self._video.is_current(token)

    @pyqtSlot(str)
    def end_video(self, token: str):
        if not self._video.is_current(token):
            return
        data = self._video.finish(token)
        if data is None:
            self.video_failed.emit()
        else:
            self.video_ready.emit(data)

    @pyqtSlot(str)
    def fail_video(self, token: str):
        if self._video.is_current(token):
            self.cancel_video()
            self.video_failed.emit()

    def cancel_video(self) -> None:
        """Forget the current transfer; the page stops at its next piece."""
        self._video.cancel()
