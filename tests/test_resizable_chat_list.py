"""Regression tests for the resizable WhatsApp Web chat list."""

from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from PyQt6 import sip
from PyQt6.QtCore import QEventLoop, QTimer, QUrl
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile

from qt_test_case import QtTestCase
from zapzap.features.accounts.domain.user import User
from zapzap.features.browser.shell.browser_controller import (
    BrowserController,
)
from zapzap.features.browser.web.web_view import WebView
from zapzap.features.browser.whatsapp.session import RESIZABLE_CHAT_LIST_SCRIPT_NAME


WEBENGINE_TIMEOUT_MS = 15000
VIEWPORT_WIDTH = 1200
NAVIGATION_WIDTH = 64
MINIMUM_COLUMN_WIDTH = 85
MINIMUM_CONVERSATION_WIDTH = 380
SAVED_WIDTH_STORAGE_KEY = "zapzap.chatListWidth"

WHATSAPP_LAYOUT_PAGE = """
<html>
  <head>
    <style>
      html, body { margin: 0; height: 100%; }
      .two { display: flex; position: relative; height: 100vh; }
      .navigation { flex: 0 0 64px; }
      .overlay {
        position: absolute; top: 0; bottom: 0; left: 64px; right: 0;
        display: flex; pointer-events: none;
      }
      .column, .drawer { flex: 0 0 30%; max-width: 30%; }
      .conversation { flex: 1 1 auto; }
    </style>
  </head>
  <body>
    <div class="two">
      <header class="navigation"></header>
      <div class="overlay"><span class="drawer"></span></div>
      <div class="column"><div id="side"></div></div>
      <div class="conversation"><div id="main"></div></div>
    </div>
  </body>
</html>
"""

LAYOUT_STATE_SCRIPT = """
(() => {
  const width = (selector) => {
    const element = document.querySelector(selector);
    return element ? element.getBoundingClientRect().width : null;
  };
  const handle = document.querySelector('.zapzap-chat-list-resize-handle');
  return {
    column: width('.column'),
    drawer: width('.drawer'),
    conversation: width('.conversation'),
    columnRight: document.querySelector('.column').getBoundingClientRect().right,
    handleCount: document.querySelectorAll('.zapzap-chat-list-resize-handle').length,
    handleLeft: handle && !handle.hidden ? parseFloat(handle.style.left) : null,
    handleTitle: handle ? handle.title : null,
    handleRole: handle ? handle.getAttribute('role') : null,
    handleLabel: handle ? handle.getAttribute('aria-label') : null,
    handleTabIndex: handle ? handle.tabIndex : null,
    handleValueNow: handle ? Number(handle.getAttribute('aria-valuenow')) : null,
    handleValueMin: handle ? Number(handle.getAttribute('aria-valuemin')) : null,
    handleValueMax: handle ? Number(handle.getAttribute('aria-valuemax')) : null,
    savedWidth: localStorage.getItem('zapzap.chatListWidth'),
  };
})()
"""


class ResizableChatListTests(QtTestCase):

    def setUp(self):
        self.view = WebView(User(id="resizable-chat-list", enable=False), 1)
        self.addCleanup(lambda: sip.delete(self.view))
        self.view.profile = QWebEngineProfile(self.view)
        self.view.whatsapp_page = QWebEnginePage(self.view.profile, self.view)
        self.view.setPage(self.view.whatsapp_page)
        self.addCleanup(lambda: sip.delete(self.view.whatsapp_page))
        self.view.resize(VIEWPORT_WIDTH, 700)
        self.view.show()
        self._load_layout()

    def _load_layout(self):
        result = []
        loop = QEventLoop()
        page = self.view.whatsapp_page
        connection = page.loadFinished.connect(
            lambda ok: (result.append(bool(ok)), loop.quit())
        )
        QTimer.singleShot(WEBENGINE_TIMEOUT_MS, loop.quit)
        page.setHtml(WHATSAPP_LAYOUT_PAGE, QUrl("https://zapzap.test/"))
        loop.exec()
        page.loadFinished.disconnect(connection)
        self.assertEqual(
            result,
            [True],
            "QWebEnginePage did not finish loading before the test timeout",
        )

    def _javascript(self, script):
        result = []
        loop = QEventLoop()
        self.view.whatsapp_page.runJavaScript(
            script,
            lambda value: (result.append(value), loop.quit()),
        )
        QTimer.singleShot(WEBENGINE_TIMEOUT_MS, loop.quit)
        loop.exec()
        self.assertEqual(len(result), 1)
        return result[0]

    def _layout_state(self):
        return self._javascript(LAYOUT_STATE_SCRIPT)

    def _save_width(self, width):
        self._javascript(
            f"localStorage.setItem('{SAVED_WIDTH_STORAGE_KEY}', '{width}')"
        )

    def _installed_scripts(self):
        return self.view.profile.scripts().find(
            RESIZABLE_CHAT_LIST_SCRIPT_NAME
        )

    def _default_column_width(self):
        return VIEWPORT_WIDTH * 0.3

    def _widest_column_width(self):
        return VIEWPORT_WIDTH - NAVIGATION_WIDTH - MINIMUM_CONVERSATION_WIDTH

    def test_saved_width_resizes_the_column_and_its_drawer_slot(self):
        self._save_width(500)

        self.view.set_resizable_chat_list_enabled(True)
        state = self._layout_state()

        self.assertEqual(state["column"], 500)
        self.assertEqual(state["drawer"], 500)
        self.assertEqual(state["handleCount"], 1)
        self.assertEqual(state["handleLeft"], state["columnRight"])
        self.assertEqual(
            state["handleTitle"],
            "Drag or use the arrow keys to resize. Double-click or press "
            "Enter to restore the default width.",
        )

    def test_saved_width_is_limited_to_keep_both_panes_usable(self):
        self._save_width(5000)
        self.view.set_resizable_chat_list_enabled(True)

        state = self._layout_state()

        self.assertEqual(state["column"], self._widest_column_width())
        self.assertEqual(state["conversation"], MINIMUM_CONVERSATION_WIDTH)

        self.view.set_resizable_chat_list_enabled(False)
        self._save_width(40)
        self.view.set_resizable_chat_list_enabled(True)

        self.assertEqual(self._layout_state()["column"], MINIMUM_COLUMN_WIDTH)

    def test_avatar_width_preserves_native_rows_and_chat_controls(self):
        self._javascript("""
          document.getElementById('side').innerHTML = `
            <header id="chat-menu" style="height:60px">Chats</header>
            <input id="chat-search" placeholder="Search">
            <div role="grid">
              <div role="row" id="chat-row" style="height:72px" onclick="window.clickedChat=true">
                <img id="chat-avatar" alt="Alice" style="width:49px;height:49px">
                <span id="chat-text">Alice: Hello</span>
              </div>
            </div>`;
          document.querySelector('.column').style.minWidth = '260px';
        """)
        self.view.set_resizable_chat_list_enabled(True)
        self._press_on_handle("Home")
        state = self._layout_state()
        self.assertEqual(state["column"], MINIMUM_COLUMN_WIDTH)
        self.assertEqual(state["drawer"], MINIMUM_COLUMN_WIDTH)
        self.assertEqual(state["savedWidth"], str(MINIMUM_COLUMN_WIDTH))
        self.assertEqual(state["handleLeft"], state["columnRight"])
        native = self._javascript("""
          (() => {
            document.getElementById('chat-avatar').click();
            return {
              menuHeight: document.getElementById('chat-menu').getBoundingClientRect().height,
              rowHeight: document.getElementById('chat-row').getBoundingClientRect().height,
              textVisibility: getComputedStyle(document.getElementById('chat-text')).visibility,
              searchDisplay: getComputedStyle(document.getElementById('chat-search')).display,
              avatarWidth: document.getElementById('chat-avatar').getBoundingClientRect().width,
              clicked: window.clickedChat,
              compactMarks: document.querySelectorAll('[data-zapzap-chat-list-avatar], [data-zapzap-chat-list-row]').length,
            };
          })()
        """)
        self.assertEqual(native["menuHeight"], 0)
        self.assertEqual(native["rowHeight"], 72)
        self.assertEqual(native["avatarWidth"], 49)
        self.assertEqual(native["textVisibility"], "visible")
        self.assertEqual(native["searchDisplay"], "none")
        self.assertTrue(native["clicked"])
        self.assertEqual(native["compactMarks"], 1)
        self._press_on_handle("ArrowRight")
        self.assertEqual(self._layout_state()["column"], MINIMUM_COLUMN_WIDTH + 20)
        self._press_on_handle("Enter")
        self.assertEqual(self._layout_state()["column"], self._default_column_width())

    def test_compact_new_chat_proxy_restores_source_and_forwards_click(self):
        self._javascript("""
          document.querySelector('.navigation').innerHTML =
            '<button id="chats">Chats</button>';
          document.getElementById('side').innerHTML =
            '<header><button id="new-chat" aria-label="Nova conversa"><svg>' +
            '<title>wds-ic-new-chat-filled</title></svg></button></header>';
          window.newChatClicks = 0;
          document.getElementById('new-chat').onclick = () => window.newChatClicks++;
        """)
        self.view.set_resizable_chat_list_enabled(True)
        self.assertEqual(self._javascript(
            "document.querySelectorAll('[data-zapzap-component=compact-new-chat]').length"
        ), 0)
        self.view.compact_chat_list()
        self.assertTrue(self._javascript("""
          (() => {
            const proxy = document.querySelector('[data-zapzap-component=compact-new-chat]');
            proxy.click();
            return proxy.nextElementSibling.id === 'chats' && window.newChatClicks === 1 &&
              getComputedStyle(document.getElementById('new-chat')).display === 'none';
          })()
        """))
        self._press_on_handle('End')
        self.assertTrue(self._javascript("""
          !document.querySelector('[data-zapzap-component=compact-new-chat]') &&
          !document.getElementById('new-chat').hasAttribute('data-zapzap-new-chat-source')
        """))
        self.view.compact_chat_list()
        self.view.set_resizable_chat_list_enabled(False)
        self.assertEqual(self._javascript(
            "document.querySelectorAll('[data-zapzap-new-chat-source], [data-zapzap-component=compact-new-chat]').length"
        ), 0)

    def _wait(self, milliseconds):
        loop = QEventLoop()
        QTimer.singleShot(milliseconds, loop.quit)
        loop.exec()

    def test_compact_mode_settles_without_rewriting_the_dom_every_frame(self):
        self._javascript("""
          document.querySelector('.navigation').innerHTML =
            '<button id="chats">Chats</button>';
          document.getElementById('side').innerHTML =
            '<header><button id="new-chat" aria-label="Nova conversa" ' +
            'aria-disabled="false" title="Nova conversa"><svg>' +
            '<title>wds-ic-new-chat-filled</title></svg></button></header>' +
            '<div role="grid"><div role="row" id="alice"><img alt="Alice">' +
            '<span title="Alice">Alice</span><div><span ' +
            'data-testid="icon-unread-count">3</span></div></div></div>';
        """)
        self.view.set_resizable_chat_list_enabled(True)
        self.view.compact_chat_list()
        self.assertTrue(self._javascript(
            "!!document.querySelector('[data-zapzap-component=compact-new-chat]')"
        ))
        self._wait(300)
        self._javascript("""
          window.settledWrites = [];
          window.settledFrames = 0;
          new MutationObserver((records) => {
            for (const record of records) {
              if (record.target.classList?.contains('zapzap-chat-list-resize-handle')) continue;
              window.settledWrites.push(record.target.id || record.target.tagName);
            }
          }).observe(document.body, { attributes: true, subtree: true });
          const countFrame = () => {
            window.settledFrames++;
            requestAnimationFrame(countFrame);
          };
          requestAnimationFrame(countFrame);
        """)
        self._wait(500)
        frames = self._javascript("window.settledFrames")
        writes = self._javascript("window.settledWrites")
        self.assertGreaterEqual(frames, 3)
        self.assertEqual(writes, [])

    def test_compact_action_saves_minimum_without_locking_the_list(self):
        self._save_width(500)
        self.view.compact_chat_list()
        state = self._layout_state()
        self.assertEqual(state["column"], MINIMUM_COLUMN_WIDTH)
        self.assertEqual(state["savedWidth"], str(MINIMUM_COLUMN_WIDTH))
        self.assertEqual(state["handleLeft"], state["columnRight"])
        self._load_layout()
        self.assertEqual(self._layout_state()["column"], MINIMUM_COLUMN_WIDTH)
        self._press_on_handle("ArrowRight")
        self.assertEqual(self._layout_state()["column"], MINIMUM_COLUMN_WIDTH + 20)
        self.assertEqual(self._layout_state()["savedWidth"], str(MINIMUM_COLUMN_WIDTH + 20))
        self._press_on_handle("Enter")
        self.assertIsNone(self._layout_state()["savedWidth"])

    def test_compact_action_restores_previous_custom_width(self):
        self._save_width(500)
        self.view.compact_chat_list()
        self.view.compact_chat_list()
        self.assertEqual(self._layout_state()["column"], 500)
        self.assertEqual(self._layout_state()["savedWidth"], "500")

    def test_compact_threshold_titles_and_native_unread_overlay(self):
        self._javascript("""
          document.getElementById('side').innerHTML = `
            <header>Chats</header><div role="tablist">Filters</div>
            <div role="grid"><div role="row" id="alice">
              <img alt="Alice"><span title="Alice">Alice</span>
              <span data-testid="icon-unread-count">3</span>
            </div></div>`;
        """)
        self._save_width(199)
        self.view.set_resizable_chat_list_enabled(True)
        self.assertTrue(self._javascript("""
          document.documentElement.hasAttribute('data-zapzap-chat-list-compact') &&
          document.getElementById('alice').title === 'Alice' &&
          getComputedStyle(document.querySelector('[data-testid="icon-unread-count"]')).position === 'absolute' &&
          getComputedStyle(document.querySelector('[role="tablist"]')).display === 'none'
        """))
        self._press_on_handle('ArrowRight')
        self.assertTrue(self._javascript("""
          !document.documentElement.hasAttribute('data-zapzap-chat-list-compact') &&
          !document.getElementById('alice').hasAttribute('title') &&
          getComputedStyle(document.querySelector('[data-testid="icon-unread-count"]')).position !== 'absolute'
        """))

    def test_compact_mode_aligns_message_yourself_row_with_other_rows(self):
        self._javascript("""
          const style = document.createElement('style');
          style.textContent =
            '[data-testid="cell-frame-container"], [data-testid="message-yourself-row"] { margin: 0 10px; }';
          document.head.appendChild(style);
          document.getElementById('side').innerHTML = `
            <div role="grid">
              <div role="row"><div id="chat-frame" data-testid="cell-frame-container"></div></div>
              <div role="row"><div id="self-row" data-testid="message-yourself-row"></div></div>
            </div>`;
        """)
        margins = """
          (() => {
            const margin = (id) => getComputedStyle(document.getElementById(id)).marginInlineStart;
            return [margin('chat-frame'), margin('self-row')];
          })()
        """
        self._save_width(MINIMUM_COLUMN_WIDTH)
        self.view.set_resizable_chat_list_enabled(True)
        self.assertEqual(self._javascript(margins), ["0px", "0px"])
        self.view.set_resizable_chat_list_enabled(False)
        self.assertEqual(self._javascript(margins), ["10px", "10px"])

    def test_compact_mode_keeps_expressions_panel_inside_the_window(self):
        self._javascript("""
          document.body.insertAdjacentHTML('beforeend', `
            <div role="application" id="panel"
                 style="position:absolute; top:100px; left:-117px; width:560px">
              <div data-testid="expressions-panel"></div>
            </div>`);
        """)
        self._save_width(MINIMUM_COLUMN_WIDTH)
        self.view.set_resizable_chat_list_enabled(True)
        self.assertEqual(self._javascript("""
          document.getElementById('panel').getBoundingClientRect().left
        """), MINIMUM_COLUMN_WIDTH + 8)
        self.view.set_resizable_chat_list_enabled(False)
        self.assertEqual(self._javascript("""
          document.getElementById('panel').getBoundingClientRect().left
        """), -117)

    def test_expressions_panel_follows_the_measured_column_without_saved_width(self):
        self._javascript("""
          document.querySelector('.column').style.cssText = 'flex:0 0 150px;max-width:150px';
          document.body.insertAdjacentHTML('beforeend', `
            <div role="application" id="panel"
                 style="position:absolute; top:100px; left:-117px; width:560px">
              <div data-testid="expressions-panel"></div>
            </div>`);
        """)
        self.view.set_resizable_chat_list_enabled(True)
        self.assertTrue(self._javascript(
            "document.documentElement.hasAttribute('data-zapzap-chat-list-compact')"
        ))
        self.assertEqual(self._javascript("""
          document.getElementById('panel').getBoundingClientRect().left
        """), 150 + 8)

    def test_compact_frame_encloses_avatar_and_restores_native_margins(self):
        self._javascript("""
          const style = document.createElement('style');
          style.textContent = '[data-testid="cell-frame-container"] { margin-inline:10px; height:72px; }';
          document.head.appendChild(style);
          document.getElementById('side').innerHTML = `
            <div role="grid"><div role="row" style="width:calc(100% - 11px)">
              <div id="chat-frame" data-testid="cell-frame-container">
                <div style="padding-inline-start:13px">
                  <img id="frame-avatar" alt="Alice" style="width:48px;height:48px">
                </div>
              </div>
            </div></div>`;
          document.getElementById('main').innerHTML =
            '<div id="outside-frame" data-testid="cell-frame-container"></div>';
        """)
        frame_state = """
          (() => {
            const frame = document.getElementById('chat-frame');
            const avatar = document.getElementById('frame-avatar').getBoundingClientRect();
            const bounds = frame.getBoundingClientRect();
            const style = getComputedStyle(frame);
            return {
              width: bounds.width, height: bounds.height,
              avatarWidth: avatar.width,
              contained: avatar.left >= bounds.left && avatar.right <= bounds.right,
              centerOffset: Math.abs((bounds.left + bounds.right - avatar.left - avatar.right) / 2),
              margins: [style.marginInlineStart, style.marginInlineEnd],
              outsideMargin: getComputedStyle(document.getElementById('outside-frame')).marginInlineStart,
            };
          })()
        """
        self._save_width(85)
        self.view.set_resizable_chat_list_enabled(True)
        state = self._javascript(frame_state)
        self.assertEqual(state["width"], 74)
        self.assertEqual(state["height"], 72)
        self.assertEqual(state["avatarWidth"], 48)
        self.assertTrue(state["contained"])
        self.assertLessEqual(state["centerOffset"], 1)
        self.assertEqual(state["margins"], ["0px", "0px"])
        self.assertEqual(state["outsideMargin"], "10px")

        for width, margins in ((199, ["0px", "0px"]), (200, ["10px", "10px"])):
            self.view.set_resizable_chat_list_enabled(False)
            self._save_width(width)
            self.view.set_resizable_chat_list_enabled(True)
            self.assertEqual(self._javascript(frame_state)["margins"], margins)

        self.view.compact_chat_list()
        self.assertEqual(self._javascript(frame_state)["margins"], ["0px", "0px"])
        self._press_on_handle("Enter")
        self.assertEqual(self._javascript(frame_state)["margins"], ["10px", "10px"])
        self.view.compact_chat_list()
        self.view.set_resizable_chat_list_enabled(False)
        self.assertEqual(self._javascript(frame_state)["margins"], ["10px", "10px"])

    def test_compact_preserves_absolute_virtualized_row_spacing(self):
        self._javascript("""
          document.getElementById('side').innerHTML = `
            <div role="grid" style="position:relative;height:300px">
              <div role="row" id="first" style="position:absolute;height:72px;transform:translateY(0px)">
                <span title="Alice">Alice</span>
                <span data-testid="icon-unread-count">2</span>
              </div>
              <div role="row" id="second" style="position:absolute;height:72px;transform:translateY(72px)">
                <span title="Bob">Bob</span>
              </div>
              <div role="row" id="third" style="position:absolute;height:72px;transform:translateY(144px)">
                <span title="Carol">Carol</span>
              </div>
            </div>`;
        """)
        self._save_width(85)
        self.view.set_resizable_chat_list_enabled(True)
        for compact in (True, False):
            if not compact:
                self._press_on_handle('Enter')
            self.assertEqual(self._javascript("""
              ['first', 'second', 'third'].map((id) => {
                const row = document.getElementById(id);
                return [getComputedStyle(row).position, row.getBoundingClientRect().top];
              })
            """), [['absolute', 0], ['absolute', 72], ['absolute', 144]])

    def test_compact_action_before_chat_mount_applies_when_list_appears(self):
        self._javascript("window.savedSide=document.getElementById('side'); window.savedSide.remove()")
        self.view.compact_chat_list()
        self.assertEqual(self._layout_state()["savedWidth"], str(MINIMUM_COLUMN_WIDTH))
        self._javascript("document.querySelector('.column').appendChild(window.savedSide)")
        loop = QEventLoop()
        QTimer.singleShot(100, loop.quit)
        loop.exec()
        self.assertEqual(self._layout_state()["column"], MINIMUM_COLUMN_WIDTH)

    def test_column_inside_shrink_wrapped_parent_keeps_a_stable_width(self):
        # WhatsApp Web's Calls view wraps the column in a container that
        # shrinks to the column itself (#1042).
        self._javascript("""
          (() => {
            const column = document.querySelector('.column');
            const wrapper = document.createElement('div');
            wrapper.style.cssText = 'display: flex; flex: 0 0 auto;';
            column.replaceWith(wrapper);
            wrapper.appendChild(column);
          })()
        """)
        self._save_width(500)
        self.view.set_resizable_chat_list_enabled(True)

        self._javascript("""
          (() => {
            const column = document.querySelector('.column');
            window.sampledWidths = new Set();
            const sample = () => {
              window.sampledWidths.add(Math.round(column.getBoundingClientRect().width));
              requestAnimationFrame(sample);
            };
            sample();
          })()
        """)
        loop = QEventLoop()
        QTimer.singleShot(400, loop.quit)
        loop.exec()

        self.assertEqual(self._javascript("[...window.sampledWidths]"), [500])

    def test_column_in_vertical_flex_parent_keeps_its_native_height(self):
        # In WhatsApp Web's Calls view the column is a flex item of a
        # vertical container, where flex-basis would size its height.
        self._javascript("""
          (() => {
            const column = document.querySelector('.column');
            const wrapper = document.createElement('div');
            wrapper.className = 'vertical';
            wrapper.style.cssText = 'display: flex; flex-direction: column; height: 600px;';
            column.replaceWith(wrapper);
            wrapper.appendChild(column);
            column.style.cssText = 'flex: 1 1 0%; max-width: none; width: 30vw;';
          })()
        """)
        self._save_width(500)
        self.view.set_resizable_chat_list_enabled(True)

        height = self._javascript(
            "Math.round(document.querySelector('.column')"
            ".getBoundingClientRect().height)"
        )

        self.assertEqual(height, 600)

    def test_double_click_restores_the_whatsapp_default_width(self):
        self._save_width(500)
        self.view.set_resizable_chat_list_enabled(True)

        self._javascript(
            "document.querySelector('.zapzap-chat-list-resize-handle')"
            ".dispatchEvent(new MouseEvent('dblclick', { bubbles: true }))"
        )
        state = self._layout_state()

        self.assertEqual(state["column"], self._default_column_width())
        self.assertIsNone(state["savedWidth"])

    def test_panels_over_the_column_edge_keep_the_pointer(self):
        self.view.set_resizable_chat_list_enabled(True)

        pointer_targets = self._javascript("""
          (() => {
            const columnRight = document.querySelector('.column').getBoundingClientRect().right;
            const panel = document.createElement('div');
            panel.id = 'expression-panel';
            panel.style.cssText =
              `position:fixed;z-index:10;left:${columnRight - 100}px;top:300px;width:300px;height:200px`;
            document.body.appendChild(panel);
            const pointerTargetAt = (clientY) => {
              document.dispatchEvent(new PointerEvent('pointermove', {
                clientX: columnRight, clientY, bubbles: true,
              }));
              const target = document.elementFromPoint(columnRight, clientY);
              return target.id || target.className;
            };
            const handle = document.querySelector('.zapzap-chat-list-resize-handle');
            const besidePanel = pointerTargetAt(100);
            handle.dispatchEvent(new PointerEvent('pointerdown', {
              clientX: columnRight, clientY: 400, button: 0, bubbles: true,
            }));
            return {
              tapOverPanelStartsDrag: document.documentElement.hasAttribute('data-zapzap-chat-list-dragging'),
              afterTapOverPanel: document.elementFromPoint(columnRight, 400).id,
              overPanel: pointerTargetAt(400),
              besidePanel,
            };
          })()
        """)

        self.assertFalse(pointer_targets["tapOverPanelStartsDrag"])
        self.assertEqual(pointer_targets["afterTapOverPanel"], "expression-panel")
        self.assertEqual(pointer_targets["overPanel"], "expression-panel")
        self.assertEqual(
            pointer_targets["besidePanel"], "zapzap-chat-list-resize-handle"
        )

    def _press_on_handle(self, key):
        self._javascript(
            "document.querySelector('.zapzap-chat-list-resize-handle')"
            f".dispatchEvent(new KeyboardEvent('keydown', {{ key: '{key}', bubbles: true }}))"
        )

    def test_handle_is_a_focusable_separator_with_its_width_range(self):
        self._save_width(500)
        self.view.set_resizable_chat_list_enabled(True)

        state = self._layout_state()

        self.assertEqual(state["handleRole"], "separator")
        self.assertEqual(state["handleLabel"], "Chat list width")
        self.assertEqual(state["handleTabIndex"], 0)
        self.assertEqual(state["handleValueNow"], 500)
        self.assertEqual(state["handleValueMin"], MINIMUM_COLUMN_WIDTH)
        self.assertEqual(state["handleValueMax"], self._widest_column_width())

    def test_keyboard_resizes_saves_and_restores_the_width(self):
        self.view.set_resizable_chat_list_enabled(True)
        default_width = self._default_column_width()

        self._press_on_handle("ArrowRight")
        state = self._layout_state()
        self.assertEqual(state["column"], default_width + 20)
        self.assertEqual(state["savedWidth"], str(int(default_width + 20)))

        self._press_on_handle("ArrowLeft")
        self._press_on_handle("ArrowLeft")
        self.assertEqual(self._layout_state()["column"], default_width - 20)

        self._press_on_handle("End")
        self.assertEqual(self._layout_state()["column"], self._widest_column_width())

        self._press_on_handle("Home")
        self.assertEqual(self._layout_state()["column"], MINIMUM_COLUMN_WIDTH)

        self._press_on_handle("Enter")
        state = self._layout_state()
        self.assertEqual(state["column"], default_width)
        self.assertIsNone(state["savedWidth"])

    def test_disabling_restores_the_layout_and_stops_reinstalling(self):
        self._save_width(500)
        self.view.set_resizable_chat_list_enabled(True)
        self.assertEqual(len(self._installed_scripts()), 1)

        self.view.set_resizable_chat_list_enabled(False)
        state = self._layout_state()

        self.assertEqual(state["column"], self._default_column_width())
        self.assertEqual(state["handleCount"], 0)
        self.assertEqual(state["savedWidth"], "500")
        self.assertEqual(self._installed_scripts(), [])

        self._load_layout()

        self.assertEqual(self._layout_state()["handleCount"], 0)

    def test_enabled_resizing_survives_reloads_without_duplicates(self):
        self._save_width(500)
        self.view.set_resizable_chat_list_enabled(True)
        self.view.set_resizable_chat_list_enabled(True)

        self.assertEqual(self._layout_state()["handleCount"], 1)
        self.assertEqual(len(self._installed_scripts()), 1)

        self._load_layout()
        state = self._layout_state()

        self.assertEqual(state["handleCount"], 1)
        self.assertEqual(state["column"], 500)


class ResizableChatListRoutingTests(unittest.TestCase):

    def test_compact_action_reaches_every_active_account_page(self):
        pages = [Mock(), Mock()]
        browser = SimpleNamespace(
            _active_runtimes=lambda: iter(SimpleNamespace(page=page) for page in pages)
        )
        BrowserController.compact_chat_list(browser)
        for page in pages:
            page.compact_chat_list.assert_called_once_with()

    def test_preference_reaches_every_active_account_page(self):
        pages = [Mock(), Mock()]
        browser = SimpleNamespace(
            _active_runtimes=lambda: iter(
                SimpleNamespace(page=page) for page in pages
            )
        )

        BrowserController.set_resizable_chat_list_enabled(browser, 1)

        for page in pages:
            page.set_resizable_chat_list_enabled.assert_called_once_with(True)

    def test_page_without_webengine_ignores_the_preference(self):
        view = SimpleNamespace(
            profile=None,
            whatsapp_page=None,
            _shutting_down=False,
            _install_resizable_chat_list=Mock(),
        )

        WebView.set_resizable_chat_list_enabled(view, True)

        view._install_resizable_chat_list.assert_not_called()


if __name__ == "__main__":
    unittest.main()
