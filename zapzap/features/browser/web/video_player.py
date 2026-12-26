"""Native player for WhatsApp videos that Qt WebEngine cannot decode.

Qt Multimedia brings its own FFmpeg, so it plays H.264/AAC even where the
WebEngine was built without proprietary codecs. The player covers the
account's view, reads the video from memory and forgets it when closed.

Import this module only when a video needs it: Qt Multimedia is optional in
some Linux packages and not worth loading before the first video.
"""

from __future__ import annotations

from datetime import datetime
from gettext import gettext as _
import logging
import os

from PyQt6.QtCore import QBuffer, QByteArray, QEvent, QIODevice, QPointF, QRectF, QSize, QSizeF, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QPainter
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoFrame, QVideoSink
from PyQt6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QSlider, QToolButton, QVBoxLayout, QWidget

from zapzap.assets.icons.system_icon import SystemIcon

logger = logging.getLogger(__name__)

SEEK_STEP_MS = 5000

_STYLE = """
QWidget#videoPlayer { background: #0b141a; }
QWidget#videoControls { background: #202c33; }
QLabel { color: #e9edef; background: transparent; }
QToolButton { border: none; border-radius: 6px; padding: 6px; background: transparent; }
QToolButton:hover, QToolButton:focus { background: #374650; }
"""


def format_time(milliseconds: int) -> str:
    minutes, seconds = divmod(max(0, milliseconds) // 1000, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


class _VideoSurface(QWidget):
    """Paint frames in an ordinary widget.

    QVideoWidget embeds a native window, which does not stack reliably over
    the web view and swallows the mouse and keyboard.
    """

    clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.fill = False
        self._frame = QVideoFrame()
        self._options = QVideoFrame.PaintOptions()
        self._options.aspectRatioMode = Qt.AspectRatioMode.KeepAspectRatio
        self.sink = QVideoSink(self)
        self.sink.videoFrameChanged.connect(self._set_frame)

    def _set_frame(self, frame):
        # An empty frame arrives when playback stops; keep the last picture.
        if frame.isValid():
            # PyQt frees the signal's frame after this call; painting it later
            # without a copy crashes the process.
            self._frame = QVideoFrame(frame)
            self.update()

    def picture_rect(self) -> QRectF:
        """Centered and never enlarged, except in full screen."""
        area = QRectF(self.rect())
        size = QSizeF(self._frame.size())
        turns = self._frame.rotation().value + self._frame.surfaceFormat().rotation().value
        if turns % 180:
            size.transpose()
        if self.fill or (size.width() > area.width() or size.height() > area.height()):
            size.scale(area.size(), Qt.AspectRatioMode.KeepAspectRatio)
        rect = QRectF(QPointF(), size)
        rect.moveCenter(area.center())
        return rect

    def paintEvent(self, _event):
        if self._frame.isValid():
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            self._frame.paint(painter, self.picture_rect(), self._options)
            painter.end()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()


class VideoPlayer(QWidget):
    """Loading, playback and saving of one video, over its parent widget."""

    closed = pyqtSignal()

    def __init__(self, parent, *, muted=False, save_directory=""):
        super().__init__(parent)
        self.setObjectName("videoPlayer")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet(_STYLE)

        self._data = b""
        self._save_directory = save_directory
        self._closing = False
        self._switching_window = False
        self._app_muted = bool(muted)
        self._muted = False

        self.audio = QAudioOutput(self)
        self.surface = _VideoSurface(self)
        self.surface.clicked.connect(self.toggle_playback)
        self.media = QMediaPlayer(self)
        self.media.setAudioOutput(self.audio)
        self.media.setVideoSink(self.surface.sink)
        self._buffer = None

        self.status = QLabel(_("Loading video…"), self)
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setWordWrap(True)

        self._build_controls()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.status, 1)
        layout.addWidget(self.surface, 1)
        layout.addWidget(self.controls)
        self.surface.hide()

        self.media.playbackStateChanged.connect(self._sync_play_button)
        self.media.durationChanged.connect(self._on_duration_changed)
        self.media.positionChanged.connect(self._on_position_changed)
        self.media.errorOccurred.connect(self._on_media_error)
        self._sync_mute()
        self._sync_play_button()

        parent.installEventFilter(self)
        self.setGeometry(parent.rect())
        self.show()
        self.raise_()
        self.setFocus(Qt.FocusReason.OtherFocusReason)

    # ------------------------------------------------------------------
    # Controls
    # ------------------------------------------------------------------
    def _button(self, icon, label, on_click):
        button = QToolButton(self.controls)
        button.setIconSize(QSize(22, 22))
        button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(on_click)
        self._describe(button, icon, label)
        return button

    @staticmethod
    def _describe(button, icon, label):
        button.setIcon(SystemIcon.get_icon(icon, SystemIcon.Type.Dark))
        button.setToolTip(label)
        button.setAccessibleName(label)

    def _build_controls(self):
        self.controls = QWidget(self)
        self.controls.setObjectName("videoControls")
        self.controls.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.play_button = self._button("play", _("Play"), self.toggle_playback)
        self.mute_button = self._button("volume_on", _("Mute"), self.toggle_mute)
        self.save_button = self._button("download", _("Save"), self.save)
        self.full_screen_button = self._button(
            "full_screen", _("Fullscreen"), self.toggle_full_screen
        )
        self.close_button = self._button("close", _("Close"), self.close_player)
        self.time = QLabel(self.controls)
        self.slider = QSlider(Qt.Orientation.Horizontal, self.controls)
        self.slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.slider.sliderMoved.connect(self.media.setPosition)
        self.slider.actionTriggered.connect(self._on_slider_action)

        row = QHBoxLayout(self.controls)
        row.setContentsMargins(12, 6, 12, 6)
        for widget in (self.play_button, self.time):
            row.addWidget(widget)
        row.addWidget(self.slider, 1)
        for widget in (self.mute_button, self.save_button,
                       self.full_screen_button, self.close_button):
            row.addWidget(widget)
        for widget in (self.play_button, self.slider, self.save_button):
            widget.setEnabled(False)
        self._update_time()

    def _on_slider_action(self, _action):
        # Clicks on the groove; dragging already arrives as sliderMoved.
        if not self.slider.isSliderDown():
            self.media.setPosition(self.slider.sliderPosition())

    def _on_duration_changed(self, duration):
        self.slider.setRange(0, duration)
        self.slider.setPageStep(SEEK_STEP_MS)
        self._update_time()

    def _on_position_changed(self, position):
        if not self.slider.isSliderDown():
            self.slider.setValue(position)
        self._update_time()

    def _update_time(self):
        self.time.setText(
            f"{format_time(self.media.position())} / {format_time(self.media.duration())}"
        )

    def _is_playing(self):
        return self.media.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    def _sync_play_button(self, _state=None):
        if self._is_playing():
            self._describe(self.play_button, "pause", _("Pause"))
        else:
            self._describe(self.play_button, "play", _("Play"))

    # ------------------------------------------------------------------
    # Content
    # ------------------------------------------------------------------
    def set_progress(self, received, total):
        if total > 0 and not self._data:
            percent = min(100, received * 100 // total)
            self.status.setText(f"{_('Loading video…')} {percent}%")

    def play_data(self, data: bytes):
        self._data = data
        self._buffer = QBuffer(self)
        self._buffer.setData(QByteArray(data))
        self._buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        self.media.setSourceDevice(self._buffer, QUrl("video.mp4"))
        for widget in (self.play_button, self.slider, self.save_button):
            widget.setEnabled(True)
        self.status.hide()
        self.surface.show()
        self.media.play()

    def show_error(self):
        """Explain the failure; a video that arrived can still be saved."""
        self.surface.hide()
        self.status.setText(_("The video could not be played."))
        self.status.show()
        self.play_button.setEnabled(False)
        self.slider.setEnabled(False)

    def _on_media_error(self, error, message):
        if not self._closing:
            logger.warning("Native video playback failed: %s (%s)", message, error)
            self.show_error()

    def toggle_playback(self):
        if not self.play_button.isEnabled():
            return
        if self._is_playing():
            self.media.pause()
        else:
            self.media.play()

    def seek_by(self, delta):
        if self.slider.isEnabled():
            self.media.setPosition(
                max(0, min(self.media.duration(), self.media.position() + delta))
            )

    def set_app_muted(self, muted):
        """Follow ZapZap's global mute, which wins over this player's own."""
        self._app_muted = bool(muted)
        self._sync_mute()

    def toggle_mute(self):
        if not self._app_muted:
            self._muted = not self._muted
            self._sync_mute()

    def _sync_mute(self):
        muted = self._app_muted or self._muted
        self.audio.setMuted(muted)
        self.mute_button.setEnabled(not self._app_muted)
        self._describe(
            self.mute_button,
            "volume_muted" if muted else "volume_on",
            _("Unmute") if muted else _("Mute"),
        )

    def save(self):
        if not self._data:
            return
        name = datetime.now().strftime("WhatsApp Video %Y-%m-%d at %H.%M.%S.mp4")
        path, _filter = QFileDialog.getSaveFileName(
            self, _("Save file"), os.path.join(self._save_directory, name), "*.mp4"
        )
        if not path:
            return
        try:
            with open(path, "wb") as target:
                target.write(self._data)
        except OSError:
            logger.exception("Could not save the video")
            self.save_button.setToolTip(_("Could not save file."))
            self.status.setText(_("Could not save file."))
            self.status.show()

    # ------------------------------------------------------------------
    # Window
    # ------------------------------------------------------------------
    def toggle_full_screen(self):
        self._switching_window = True
        try:
            if self.isWindow():
                self.setWindowFlags(Qt.WindowType.Widget)
                self.setGeometry(self.parentWidget().rect())
                self.show()
                self.raise_()
            else:
                self.setWindowFlags(Qt.WindowType.Window)
                self.showFullScreen()
        finally:
            self._switching_window = False
        self.surface.fill = self.isWindow()
        self.activateWindow()
        self.setFocus(Qt.FocusReason.OtherFocusReason)

    def close_player(self):
        """Stop and release the video. Safe to call more than once."""
        if self._closing:
            return
        self._closing = True
        parent = self.parentWidget()
        if parent is not None:
            parent.removeEventFilter(self)
        # The decoder reads the buffer from its own thread: stop it first.
        self.media.stop()
        self.media.setSource(QUrl())
        if self._buffer is not None:
            self._buffer.close()
        self._data = b""
        self.hide()
        self.closed.emit()
        self.deleteLater()

    def closeEvent(self, event):
        # Alt+F4 in full screen closes the video, not ZapZap.
        event.accept()
        self.close_player()

    def hideEvent(self, event):
        super().hideEvent(event)
        # Another account or page came to the front.
        if not event.spontaneous() and not self._switching_window and not self._closing:
            self.media.pause()

    def eventFilter(self, watched, event):
        if (event.type() == QEvent.Type.Resize and watched is self.parentWidget()
                and not self.isWindow()):
            self.setGeometry(watched.rect())
        return super().eventFilter(watched, event)

    def _handle_key(self, key):
        """Return the action for ``key``, or None."""
        return {
            Qt.Key.Key_Escape: (
                self.toggle_full_screen if self.isWindow() else self.close_player
            ),
            Qt.Key.Key_Space: self.toggle_playback,
            Qt.Key.Key_Left: lambda: self.seek_by(-SEEK_STEP_MS),
            Qt.Key.Key_Right: lambda: self.seek_by(SEEK_STEP_MS),
            Qt.Key.Key_F: self.toggle_full_screen,
            Qt.Key.Key_M: self.toggle_mute,
        }.get(key)

    def event(self, event):
        # Claim the player's keys before the main window's shortcuts.
        if (event.type() == QEvent.Type.ShortcutOverride
                and event.modifiers() == Qt.KeyboardModifier.NoModifier
                and self._handle_key(event.key())):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        action = (
            self._handle_key(event.key())
            if event.modifiers() in (Qt.KeyboardModifier.NoModifier,
                                     Qt.KeyboardModifier.KeypadModifier)
            else None
        )
        if action is None:
            super().keyPressEvent(event)
        else:
            action()
