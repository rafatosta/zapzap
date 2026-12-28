"""Videos the engine cannot decode reach ZapZap's native player."""

import base64
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from PyQt6 import sip
from PyQt6.QtCore import QCoreApplication, QEvent, QEventLoop, QPoint, QRectF, QSizeF, QTimer, QUrl, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineUrlRequestInterceptor,
)
from PyQt6.QtWidgets import QWidget

from qt_test_case import QtTestCase
from zapzap.features.accounts.domain.user import User
from zapzap.features.browser.web import web_view
from zapzap.features.browser.web.web_view import WebView
from zapzap.features.browser.whatsapp import video_transfer
from zapzap.features.browser.whatsapp.bridge import ZapZapBridge
from zapzap.features.browser.whatsapp.page_scripts import install_web_channel, read_script
from zapzap.features.browser.whatsapp.video_transfer import VideoTransfer

try:
    from PyQt6.QtMultimedia import QMediaPlayer
    from zapzap.features.browser.web.video_player import VideoPlayer, format_time
except ImportError:  # Qt Multimedia is optional in some Linux packages.
    QMediaPlayer = None

# One second of generated H.264 Baseline and AAC (ffmpeg testsrc2 and sine).
SAMPLE_MP4 = base64.b64decode(
    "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"
    "z2LrPYvgerei9a8p4blPQuwz1ZyWgprr0HbP9+fwa/1/j0NNOz0bJUsk+tlKpSqMrsJsMZMZGkaR"
    "pJnmeYGBkQMDGzZuVEillNmzcssssssssssssssssssssssssssssssssssssssssssssssssvAA"
    "AAJxBgX//23cRem95tlIt5Ys2CDZI+7veDI2NCAtIGNvcmUgMTY1IHIzMjIyIGIzNTYwNWEgLSBI"
    "LjI2NC9NUEVHLTQgQVZDIGNvZGVjIC0gQ29weWxlZnQgMjAwMy0yMDI1IC0gaHR0cDovL3d3dy52"
    "aWRlb2xhbi5vcmcveDI2NC5odG1sIC0gb3B0aW9uczogY2FiYWM9MCByZWY9MyBkZWJsb2NrPTE6"
    "MDowIGFuYWx5c2U9MHgxOjB4MTExIG1lPWhleCBzdWJtZT03IHBzeT0xIHBzeV9yZD0xLjAwOjAu"
    "MDAgbWl4ZWRfcmVmPTEgbWVfcmFuZ2U9MTYgY2hyb21hX21lPTEgdHJlbGxpcz0xIDh4OGRjdD0w"
    "IGNxbT0wIGRlYWR6b25lPTIxLDExIGZhc3RfcHNraXA9MSBjaHJvbWFfcXBfb2Zmc2V0PS0yIHRo"
    "cmVhZHM9MSBsb29rYWhlYWRfdGhyZWFkcz0xIHNsaWNlZF90aHJlYWRzPTAgbnI9MCBkZWNpbWF0"
    "ZT0xIGludGVybGFjZWQ9MCBibHVyYXlfY29tcGF0PTAgY29uc3RyYWluZWRfaW50cmE9MCBiZnJh"
    "bWVzPTAgd2VpZ2h0cD0wIGtleWludD0xMDAga2V5aW50X21pbj0xMCBzY2VuZWN1dD00MCBpbnRy"
    "YV9yZWZyZXNoPTAgcmNfbG9va2FoZWFkPTQwIHJjPWNyZiBtYnRyZWU9MSBjcmY9NDAuMCBxY29t"
    "cD0wLjYwIHFwbWluPTAgcXBtYXg9NjkgcXBzdGVwPTQgaXBfcmF0aW89MS40MCBhcT0xOjEuMDAA"
    "gAAAAcVliIRcMYBSzYAPrKagTf33CYmZi/n3FV64Wd0HljOodlkx2Hqik0TvHZZdIqsIJCOGKAoB"
    "NnEQ4I2CldERWRJATFlYrpB6VyqMGyIiYiO4btH4d8aO/Z/6myp/7d6ix3X7esSbIB7gUJGwvHsi"
    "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"
    "N7l8G9y+De5fBvcvge/A"
)
TIMEOUT_MS = 15000


def encode(data):
    return base64.b64encode(data).decode("ascii")


def wait_until(condition, timeout_ms=TIMEOUT_MS):
    loop = QEventLoop()
    poll = QTimer()
    poll.timeout.connect(lambda: condition() and loop.quit())
    poll.start(20)
    QTimer.singleShot(timeout_ms, loop.quit)
    if not condition():
        loop.exec()
    poll.stop()
    return bool(condition())


class VideoTransferTests(unittest.TestCase):

    def setUp(self):
        self.transfer = VideoTransfer()
        self.assertTrue(self.transfer.begin("a"))

    def test_joins_contiguous_pieces(self):
        total = len(SAMPLE_MP4)
        self.assertTrue(self.transfer.append("a", 0, total, encode(SAMPLE_MP4[:1000])))
        self.assertTrue(self.transfer.append("a", 1000, total, encode(SAMPLE_MP4[1000:])))
        self.assertEqual(self.transfer.finish("a"), SAMPLE_MP4)
        self.assertEqual(self.transfer.received, 0)

    def test_rejects_gaps_bad_data_and_wrong_sizes(self):
        self.assertFalse(self.transfer.append("a", 5, 100, encode(b"x")))
        self.assertFalse(self.transfer.append("a", 0, 100, "not base64!"))
        self.assertFalse(self.transfer.append("a", 0, 100, ""))
        self.assertFalse(self.transfer.append("a", 0, 4, encode(b"12345")))
        self.assertFalse(self.transfer.append("a", 0, 0, encode(b"x")))
        self.assertFalse(self.transfer.append(
            "a", 0, video_transfer.MAX_VIDEO_BYTES + 1, encode(b"x")
        ))
        self.assertTrue(self.transfer.append("a", 0, 100, encode(b"x")))
        self.assertFalse(self.transfer.append("a", 1, 200, encode(b"x")))

    def test_only_a_complete_mp4_is_returned(self):
        self.transfer.append("a", 0, 100, encode(SAMPLE_MP4[:50]))
        self.assertIsNone(self.transfer.finish("a"))
        self.transfer.begin("b")
        self.transfer.append("b", 0, 16, encode(b"<html>not video!"))
        self.assertIsNone(self.transfer.finish("b"))

    def test_a_new_video_replaces_the_previous_one(self):
        self.transfer.begin("b")
        self.assertFalse(self.transfer.append("a", 0, 1, encode(b"x")))
        self.assertIsNone(self.transfer.finish("a"))
        self.assertTrue(self.transfer.is_current("b"))


class VideoBridgeTests(QtTestCase):

    def setUp(self):
        self.bridge = ZapZapBridge()
        self.ready = []
        self.failed = Mock()
        self.bridge.video_ready.connect(self.ready.append)
        self.bridge.video_failed.connect(self.failed)

    def test_delivers_the_joined_video_once(self):
        self.assertTrue(self.bridge.begin_video("a"))
        self.assertTrue(self.bridge.video_piece(
            "a", 0, len(SAMPLE_MP4), encode(SAMPLE_MP4)
        ))
        self.bridge.end_video("a")
        self.bridge.end_video("a")
        self.assertEqual(self.ready, [SAMPLE_MP4])
        self.failed.assert_not_called()

    def test_an_owner_that_cannot_play_stops_the_page(self):
        self.bridge.video_started.connect(self.bridge.cancel_video)
        self.assertFalse(self.bridge.begin_video("a"))
        self.assertFalse(self.bridge.video_piece("a", 0, 1, encode(b"x")))
        self.failed.assert_not_called()

    def test_a_bad_piece_reports_one_failure(self):
        self.bridge.begin_video("a")
        self.assertFalse(self.bridge.video_piece("a", 7, 10, encode(b"x")))
        self.bridge.fail_video("a")
        self.bridge.end_video("a")
        self.failed.assert_called_once_with()
        self.assertEqual(self.ready, [])


@unittest.skipIf(QMediaPlayer is None, "PyQt6 without Qt Multimedia")
class VideoPlayerTests(QtTestCase):

    def setUp(self):
        self.host = QWidget()
        self.host.resize(640, 480)
        self.host.show()
        self.player = VideoPlayer(self.host, muted=True)
        self.addCleanup(self._dispose)

    def _dispose(self):
        if not sip.isdeleted(self.player):
            self.player.close_player()
        self.host.close()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_plays_h264_and_aac_from_memory(self):
        frames = []
        self.player.surface.sink.videoFrameChanged.connect(
            lambda frame: frame.isValid() and frames.append(frame.size())
        )
        self.player.play_data(SAMPLE_MP4)

        self.assertTrue(wait_until(
            lambda: self.player.media.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia
        ))
        self.assertGreaterEqual(len(frames), 8)
        self.assertEqual((frames[0].width(), frames[0].height()), (64, 48))
        self.assertTrue(self.player.media.hasAudio())
        # The last frame stays on screen and can be painted after its signal.
        picture = self.player.surface.grab().toImage()
        center = picture.pixelColor(picture.width() // 2, picture.height() // 2)
        self.assertGreater(max(center.red(), center.green(), center.blue()), 60)
        self.assertGreaterEqual(self.player.media.duration(), 900)

    def test_small_videos_keep_their_size_except_in_full_screen(self):
        surface = self.player.surface
        self.player.play_data(SAMPLE_MP4)
        self.assertTrue(wait_until(lambda: surface.picture_rect().width() == 64))
        rect = surface.picture_rect()
        self.assertEqual(rect.height(), 48)
        self.assertEqual(rect.center(), QRectF(surface.rect()).center())

        surface.fill = True
        self.assertGreater(surface.picture_rect().width(), 400)
        surface.fill = False
        surface.resize(32, 100)
        self.assertEqual(surface.picture_rect().size(), QSizeF(32, 24))

    def test_broken_video_shows_an_error_but_can_still_be_saved(self):
        self.player.play_data(b"\0\0\0\x18ftypisom" + b"\0" * 64)

        self.assertTrue(wait_until(lambda: not self.player.play_button.isEnabled()))
        self.assertFalse(self.player.status.isHidden())
        self.assertTrue(self.player.save_button.isEnabled())

    def test_save_writes_the_original_bytes(self):
        self.player.play_data(SAMPLE_MP4)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "video.mp4"
            with patch(
                "zapzap.features.browser.web.video_player.QFileDialog.getSaveFileName",
                return_value=(str(target), ""),
            ):
                self.player.save()
            self.assertEqual(target.read_bytes(), SAMPLE_MP4)

    def test_global_mute_wins_over_the_player_button(self):
        self.assertTrue(self.player.audio.isMuted())
        self.player.toggle_mute()
        self.assertTrue(self.player.audio.isMuted())
        self.player.set_app_muted(False)
        self.assertFalse(self.player.audio.isMuted())
        self.player.toggle_mute()
        self.assertTrue(self.player.audio.isMuted())

    def test_follows_the_view_size_and_closes_once_with_escape(self):
        self.host.resize(500, 300)
        self.assertTrue(wait_until(lambda: self.player.size() == self.host.size()))
        closed = Mock()
        self.player.closed.connect(closed)
        QTest.keyClick(self.player, Qt.Key.Key_Escape)
        self.player.close_player()
        closed.assert_called_once_with()

    def test_every_button_has_a_name(self):
        for button in (self.player.play_button, self.player.mute_button,
                       self.player.save_button, self.player.full_screen_button,
                       self.player.close_button):
            self.assertTrue(button.accessibleName())

    def test_time_format(self):
        self.assertEqual(format_time(65_999), "1:05")
        self.assertEqual(format_time(3_600_000), "1:00:00")


class _BlockNetwork(QWebEngineUrlRequestInterceptor):
    def interceptRequest(self, info):
        if info.requestUrl().scheme() in ("http", "https"):
            info.block(True)


PAGE = """
<body style="margin:0">
<div data-id="false_1@c.us_ABC" style="width:200px;height:100px">open</div>
<div data-id="false_1@c.us_GIF" style="width:200px;height:100px">other</div>
<script>
  const bytes = Uint8Array.from(atob(%s), c => c.charCodeAt(0));
  window.requests = [];
  window.pageClicks = window.pageErrors = 0;
  window.fetch = async (url, options) => {
    window.lastUrl = url;
    if (window.hang && url.endsWith(window.hang)) return new Promise((_, reject) =>
      options.signal.addEventListener("abort", () => reject(new Error("aborted"))));
    const start = Number(/bytes=(\\d+)-/.exec(options.headers.Range)[1]);
    const end = Math.min(bytes.length, start + 1500);
    window.requests.push(start);
    return new Response(bytes.slice(start, end), {status: 206, headers: {
      "Content-Range": `bytes ${start}-${end - 1}/${bytes.length}`}});
  };
  window.play = (key, parent, loop) => {
    const video = document.createElement("video");
    video.loop = loop;
    video.onerror = () => window.pageErrors++;
    video.src = "/stream/video?key=" + key;
    parent.appendChild(video);
  };
  window.message = (name, values) => {
    const row = document.querySelector("[data-id]");
    row.dataset.id = name;
    row.innerHTML = '<div data-testid="video-content" style="height:100px"></div>';
    const media = row.firstChild;
    media.innerHTML = (values.button ? '<button style="width:100px;height:100px"></button>' : "583 kB") +
      (values.selecting ? '<div role="checkbox"></div>' : "");
    media.onclick = () => window.pageClicks++;
    const {stage, fromMe, ...rest} = values;
    const id = {fromMe, toString: () => "false_1@c.us_" + name};
    media.__reactFiber$test = {memoizedProps: {}, return: {
      memoizedProps: {msg: {...rest, id, mediaData: {mediaStage: stage}}}, return: null}};
  };
</script></body>
"""

CONNECT = """
new QWebChannel(qt.webChannelTransport, (channel) => {
  window._zapZapBridge = channel.objects.zapZapBridge;
});
"""


class VideoFallbackPageTests(QtTestCase):
    """The injected script in a real page, with every request blocked."""

    def setUp(self):
        self.view = WebView(User(id="video-fallback", enable=False), 1)
        self.view.resize(640, 480)
        self.profile = QWebEngineProfile()
        self.interceptor = _BlockNetwork()
        self.profile.setUrlRequestInterceptor(self.interceptor)
        self.page = QWebEnginePage(self.profile, self.view)
        self.view.profile = self.profile
        self.view.whatsapp_page = self.page
        self.view.setPage(self.page)
        self.view._setup_web_channel()
        install_web_channel(self.profile)
        # Exercise the unsupported-codec path even on Flatpak builds with H.264.
        source = read_script("video_fallback.js")
        with patch("zapzap.features.browser.whatsapp.session.read_script",
                   return_value="HTMLMediaElement.prototype.canPlayType = () => '';\n" + source):
            self.view._whatsapp().install_video_fallback()
        self.bridge = self.view._web_channel_bridge
        self.ready = []
        self.bridge.video_ready.connect(self.ready.append)
        self.addCleanup(self._dispose)

        loaded = []
        self.page.loadFinished.connect(loaded.append)
        self.page.setHtml(PAGE % json.dumps(encode(SAMPLE_MP4)),
                          QUrl("https://web.whatsapp.com/"))
        self.view.show()
        self.assertTrue(wait_until(lambda: loaded, 30000))
        self.run_js(CONNECT)
        self.assertTrue(wait_until(
            lambda: self.run_js("Boolean(window._zapZapBridge)")
        ))

    def _dispose(self):
        self.view._close_video_player()
        self.view.setPage(None)
        self.view.whatsapp_page = None
        self.view.profile = None
        self.view.close()
        for item in (self.page, self.view, self.profile):
            sip.delete(item)

    def run_js(self, source):
        result = []
        self.page.runJavaScript(source, result.append)
        wait_until(lambda: result)
        return result[0] if result else None

    def click(self, y):
        QTest.mouseClick(
            self.view.focusProxy(), Qt.MouseButton.LeftButton, pos=QPoint(50, y)
        )

    def play(self, key, parent="document.body", loop=False):
        self.run_js(f"play({json.dumps(key)}, {parent}, {json.dumps(loop)}); 1")

    @unittest.skipIf(QMediaPlayer is None, "PyQt6 without Qt Multimedia")
    def test_an_opened_video_is_read_in_ranges_and_played(self):
        self.click(50)
        self.play("false_1@c.us_ABC")

        self.assertTrue(wait_until(lambda: self.ready))
        self.assertEqual(self.ready, [SAMPLE_MP4])
        self.assertGreater(self.run_js("requests.length"), 1)
        player = self.view._video_player
        self.assertIsNotNone(player)
        self.assertTrue(wait_until(lambda: player.media.duration() > 0))

        player.close_player()
        self.assertIsNone(self.view._video_player)

    def test_videos_the_user_did_not_open_are_left_alone(self):
        started = Mock()
        self.bridge.video_started.connect(started)
        self.play("false_1@c.us_ABC")
        self.assertTrue(wait_until(lambda: self.run_js(
            "Boolean(document.querySelector('video').error)"
        )))
        self.click(50)
        other = "document.querySelectorAll('[data-id]')[1]"
        self.play("false_1@c.us_GIF", other)
        self.play("false_1@c.us_GIF2", loop=True)

        self.assertTrue(wait_until(lambda: self.run_js(
            "[...document.querySelectorAll('video')].every(v => v.error)"
        )))
        QTest.qWait(200)
        started.assert_not_called()

    def message(self, name, **values):
        """Put a chat video, as WhatsApp's components describe it, on the page."""
        values = {"type": "video", "stage": "ERROR_UNSUPPORTED", "ack": 1,
                  "fromMe": False, **values}
        self.run_js(f"message({json.dumps(name)}, {json.dumps(values)}); 1")

    def test_videos_open_one_after_another_without_whatsapp_playing_them(self):
        """WhatsApp gives up on videos that failed its background test."""
        for name, stage in (("ONE", "INIT"), ("TWO", "NEED_POKE"),
                            ("ONE", "ERROR_UNSUPPORTED")):
            self.message(name, stage=stage, button=stage != "INIT")
            self.click(50)
            self.assertTrue(wait_until(lambda: self.ready))
            self.assertEqual(self.ready.pop(), SAMPLE_MP4)
            self.assertEqual(
                self.run_js("lastUrl"),
                f"https://web.whatsapp.com/stream/video?key=false_1@c.us_{name}",
            )
            self.view._video_player.close_player()
        self.assertEqual(self.run_js("pageClicks"), 0)

    def test_clicks_that_do_not_play_a_video_stay_with_whatsapp(self):
        started = Mock()
        self.bridge.video_started.connect(started)
        cases = ({"type": "image"}, {"isGif": True}, {"isViewOnce": True},
                 {"stage": "ERROR_MISSING"}, {"fromMe": True, "ack": 0},
                 {"selecting": True}, {"button": True, "stage": "INIT"})
        for count, values in enumerate(cases, 1):
            self.message("ONE", **values)
            self.click(50)
            self.assertTrue(
                wait_until(lambda: self.run_js("pageClicks") == count), values
            )
        QTest.qWait(200)
        started.assert_not_called()

    def test_whatsapp_does_not_see_the_failure_of_a_video_zapzap_plays(self):
        self.click(50)
        self.play("false_1@c.us_ABC")
        self.assertTrue(wait_until(lambda: self.ready))
        self.assertEqual(self.run_js("pageErrors"), 0)

    def test_whatsapp_gets_the_next_click_on_a_video_that_did_not_arrive(self):
        self.run_js("window.fetch = async () => new Response('', {status: 404}); 1")
        failed = Mock()
        self.bridge.video_failed.connect(failed)
        self.message("ONE")
        self.click(50)
        self.assertTrue(wait_until(lambda: failed.called))
        self.view._video_player.close_player()
        self.assertEqual(self.run_js("pageClicks"), 0)
        self.click(50)
        self.assertTrue(wait_until(lambda: self.run_js("pageClicks") == 1))

    def test_a_new_video_replaces_one_that_never_answers(self):
        self.run_js("window.hang = 'ONE'; 1")
        self.message("ONE")
        self.click(50)
        self.assertTrue(wait_until(lambda: self.view._video_player is not None))
        self.view._video_player.close_player()
        self.message("TWO")
        self.click(50)
        self.assertTrue(wait_until(lambda: self.ready))
        self.assertEqual(self.ready, [SAMPLE_MP4])


class VideoFallbackInstallTests(QtTestCase):

    def test_nothing_is_injected_without_qt_multimedia(self):
        view = Mock()
        with patch.object(web_view, "find_spec", return_value=None):
            WebView._install_video_fallback(view)
        view._whatsapp.assert_not_called()

    def test_the_script_never_names_another_server(self):
        self.assertNotIn("http://", read_script("video_fallback.js"))
        self.assertNotIn("https://", read_script("video_fallback.js"))


if __name__ == "__main__":
    unittest.main()
