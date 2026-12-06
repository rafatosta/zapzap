"""Fullscreen for WhatsApp Web videos, in an account's view and in call windows."""

from __future__ import annotations

from gettext import gettext as _
import logging

from PyQt6.QtCore import QEvent, QObject, Qt, QTimer
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWebEngineCore import QWebEngineFullScreenRequest, QWebEnginePage
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from zapzap.ui.primitives import Label


logger = logging.getLogger(__name__)

HINT_DURATION_MS = 4000
HINT_TOP_MARGIN = 24
# How long the page gets to answer an exit request before ZapZap leaves
# fullscreen on its own (a renderer that crashed never answers).
EXIT_FALLBACK_MS = 1000
EXIT_KEYS = (Qt.Key.Key_Escape, Qt.Key.Key_F11)


class FullScreenHint(QFrame):
    """Tells how to leave fullscreen for a few seconds, centred near the top."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("FullScreenHint")
        self.setAutoFillBackground(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 8, 16, 8)
        self.label = Label(_("Press Esc to exit full screen"), "body", self)
        layout.addWidget(self.label)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(HINT_DURATION_MS)
        self._timer.timeout.connect(self.hide)
        parent.installEventFilter(self)
        self.hide()

    def show_for_a_while(self) -> None:
        self.adjustSize()
        self._place()
        self.raise_()
        self.show()
        self._timer.start()

    def eventFilter(self, watched, event):
        # The window reaches its fullscreen size only after the compositor
        # answers, so follow the parent's resizes.
        if event.type() == QEvent.Type.Resize and self.isVisible():
            self._place()
        return False

    def _place(self) -> None:
        parent = self.parentWidget()
        self.move((parent.width() - self.width()) // 2, HINT_TOP_MARGIN)


def exit_shortcuts(widget: QWidget, on_exit) -> list[QShortcut]:
    """Return window shortcuts on widget (Esc and F11) that call on_exit."""
    shortcuts = []
    for key in EXIT_KEYS:
        shortcut = QShortcut(QKeySequence(key), widget)
        shortcut.activated.connect(on_exit)
        shortcuts.append(shortcut)
    return shortcuts


class FullScreenWindow(QWidget):
    """Shows an account's page full screen, then gives it back to its view.

    The account view keeps the sidebar and the title bar around the page, so
    the page moves into this window, as in Qt's WebEngine video player example.
    """

    def __init__(self, view: QWebEngineView, controller: FullScreenController):
        super().__init__()
        user = getattr(view, "user", None)
        self.setWindowTitle(getattr(user, "name", "") or view.window().windowTitle())
        self._view = view
        self._controller = controller
        self._page = view.page()
        self.screen_view = QWebEngineView(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.screen_view)
        self.screen_view.setPage(self._page)
        self.hint = FullScreenHint(self)
        self.shortcuts = exit_shortcuts(self, controller.request_exit)
        # An account torn down meanwhile deletes the page; nothing to give back.
        self._page.destroyed.connect(self._discard)
        if view.screen() is not None:
            self.setScreen(view.screen())
        self.showFullScreen()
        self.screen_view.setFocus()
        self.hint.show_for_a_while()

    def restore(self) -> None:
        """Give the page back to the account view and close."""
        try:
            self._view.setPage(self._page)
            self._view.window().activateWindow()
            self._view.setFocus()
            self._page.destroyed.disconnect(self._discard)
        except (RuntimeError, TypeError):
            logger.debug("The account view or its page went away during fullscreen")
        self._discard()

    def _discard(self) -> None:
        self.hide()
        self.deleteLater()

    def changeEvent(self, event):
        # The compositor can take fullscreen away (window menu, another
        # fullscreen window): leave it in the page too.
        if (
            event.type() == QEvent.Type.WindowStateChange
            and self.isVisible()
            and not self.isFullScreen()
        ):
            self._controller.request_exit()
        super().changeEvent(event)

    def closeEvent(self, event):
        # Closed from the compositor: leave fullscreen through the page, whose
        # request then calls restore().
        event.ignore()
        self._controller.request_exit()


class FullScreenController(QObject):
    """Answers a page's fullscreen requests."""

    def __init__(self, page: QWebEnginePage):
        super().__init__(page)
        self._page = page
        self.window: FullScreenWindow | None = None
        self._call_window: QWebEngineView | None = None
        self._call_window_was_maximized = False
        self._call_window_parts: tuple[FullScreenHint, list[QShortcut]] | None = None
        self._exit_fallback = QTimer(self)
        self._exit_fallback.setSingleShot(True)
        self._exit_fallback.setInterval(EXIT_FALLBACK_MS)
        self._exit_fallback.timeout.connect(self.leave)
        page.fullScreenRequested.connect(self.handle_request)

    @property
    def active(self) -> bool:
        return self.window is not None or self._call_window is not None

    def handle_request(self, request: QWebEngineFullScreenRequest) -> None:
        if not request.toggleOn():
            request.accept()
            self.leave()
            return
        if self.active:
            request.accept()
            return
        view = QWebEngineView.forPage(self._page)
        if view is None:
            request.reject()
            return
        request.accept()
        if view.isWindow():
            self._enter_call_window(view)
        else:
            self.window = FullScreenWindow(view, self)

    def request_exit(self) -> None:
        """Ask the page to leave fullscreen, and leave anyway if it does not answer."""
        self._page.triggerAction(QWebEnginePage.WebAction.ExitFullScreen)
        self._exit_fallback.start()

    def leave(self) -> None:
        """Show the page where it was before fullscreen; nothing if not full screen."""
        self._exit_fallback.stop()
        if self.window is not None:
            window, self.window = self.window, None
            window.restore()
        view = self._call_window
        if view is None:
            return
        self._call_window = None
        hint, shortcuts = self._call_window_parts
        try:
            # Esc and F11 belong to WhatsApp again outside fullscreen.
            for shortcut in shortcuts:
                shortcut.setEnabled(False)
            hint.hide()
            # WhatsApp may have closed the call window meanwhile.
            if view.isVisible():
                if self._call_window_was_maximized:
                    view.showMaximized()
                else:
                    view.showNormal()
        except RuntimeError:
            logger.debug("The call window went away during fullscreen")

    def _enter_call_window(self, view: QWebEngineView) -> None:
        # A call window holds only the page, so it can go full screen itself.
        if self._call_window_parts is None:
            self._call_window_parts = (
                FullScreenHint(view),
                exit_shortcuts(view, self.request_exit),
            )
        hint, shortcuts = self._call_window_parts
        self._call_window = view
        self._call_window_was_maximized = view.isMaximized()
        for shortcut in shortcuts:
            shortcut.setEnabled(True)
        view.showFullScreen()
        hint.show_for_a_while()
