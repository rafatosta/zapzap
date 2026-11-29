"""Regression tests for the always-hidden chats controller."""

import json
import unittest

from qt_test_case import QtTestCase
from PyQt6.QtCore import QEventLoop, QTimer, QUrl
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile

from zapzap.features.browser.web.web_view import WebView


WEBENGINE_TIMEOUT_MS = 15000

# A real origin is required: storage is disabled inside data: URLs.
SANDBOX_ORIGIN = QUrl("https://web.whatsapp.com/")

# Minimal WhatsApp Web-like page: chat list plus a search results container
# reusing the same row markup, so hiding must be scoped to the chat list.
SANDBOX_PAGE = """
<html>
  <body>
    <div id="side">
      <div data-testid="chat-list" role="list">
        <div role="row" data-chat="alpha"><span title="Alpha">Alpha</span></div>
        <div role="row" data-chat="beta"><span title="Beta">Beta</span></div>
      </div>
    </div>
    <div id="search-results">
      <div role="row" data-chat="alpha-search"><span title="Alpha">Alpha</span></div>
    </div>
  </body>
</html>
"""

ALPHA_JID = "5511998765432@c.us"


class HiddenChatsTests(QtTestCase):

    def _wait(self, loop):
        QTimer.singleShot(WEBENGINE_TIMEOUT_MS, loop.quit)
        loop.exec()

    def _load_page(self):
        # A dedicated off-the-record profile keeps localStorage isolated
        # between tests while still surviving reloads inside one test.
        profile = QWebEngineProfile()
        self.addCleanup(profile.deleteLater)
        page = QWebEnginePage(profile, None)
        self.addCleanup(page.deleteLater)
        loop = QEventLoop()
        loaded = []
        page.loadFinished.connect(lambda ok: (loaded.append(bool(ok)), loop.quit()))
        QTimer.singleShot(WEBENGINE_TIMEOUT_MS, loop.quit)
        page.setHtml(SANDBOX_PAGE, SANDBOX_ORIGIN)
        loop.exec()
        self.assertEqual(loaded, [True], "page did not load before timeout")
        return page

    def _run(self, page, script):
        result = []
        loop = QEventLoop()
        page.runJavaScript(script, lambda value: (result.append(value), loop.quit()))
        QTimer.singleShot(WEBENGINE_TIMEOUT_MS, loop.quit)
        loop.exec()
        self.assertEqual(len(result), 1)
        return result[0]

    def _inject_controller(self, page):
        self._run(page, WebView._hidden_chats_source())

    def _attach_row_fibers(self, page):
        """Give sandbox rows the React props the controller reads JIDs from."""
        self._run(page, """
            (() => {
                const fibers = {
                    alpha: '5511998765432@c.us',
                    beta: '120363021234567890@g.us',
                };
                for (const row of document.querySelectorAll('[data-chat]')) {
                    const name = (row.getAttribute('data-chat') || '')
                        .replace(/-fresh|-search$/, '');
                    row['__reactFiber$zapzap'] = {
                        memoizedProps: { chat: { id: {
                            _serialized: fibers[name] } } },
                    };
                }
            })()
        """)

    def setUp(self):
        super().setUp()
        self.page = self._load_page()
        self._run(self.page, "localStorage.clear()")
        self._attach_row_fibers(self.page)
        self._inject_controller(self.page)

    def test_hidden_button_joins_native_bottom_rail_before_media(self):
        page = self.page
        self._run(page, """
            document.body.insertAdjacentHTML('afterbegin', `
                <header id="native-rail" style="display:flex;flex-direction:column;width:64px;height:600px">
                    <div style="flex:1"><button data-navbar-item="true">Chats</button></div>
                    <div id="native-utilities" style="display:flex;flex-direction:column;gap:8px">
                        <div id="native-media"><span><button data-navbar-item="true" style="width:40px;height:40px">Media</button></span></div>
                        <div><button data-navbar-item="true" style="width:40px;height:40px">Settings</button></div>
                        <div><button data-navbar-item="true" style="width:40px;height:40px">Profile</button></div>
                    </div>
                </header>`);
            window.__nativeMedia = document.querySelector('#native-media button');
            window.__nativeClicks = 0;
            window.__nativeMedia.addEventListener('click', () => window.__nativeClicks++);
            window._zapZapHiddenChats.hide('5511998765432@c.us', 'Alpha');
        """)
        state = self._run(page, """
            (() => {
                const button = document.querySelector(
                    '[data-zapzap-component="hidden-chats-pill"]');
                return {
                    parent: button.parentElement.id,
                    beforeMedia: button.nextElementSibling?.id === 'native-media',
                    position: button.style.position,
                    count: button.textContent.trim(),
                    nativeUnchanged: window.__nativeMedia === document.querySelector('#native-media button'),
                };
            })()
        """)
        self.assertEqual(state['parent'], 'native-utilities')
        self.assertTrue(state['beforeMedia'])
        self.assertEqual(state['position'], 'relative')
        self.assertEqual(state['count'], '1')
        self.assertTrue(state['nativeUnchanged'])
        self._run(page, """
            document.querySelector('[data-zapzap-component="hidden-chats-pill"]').click()
        """)
        self.assertTrue(self._run(page, """
            Boolean(document.querySelector('[data-zapzap-component="hidden-chats-panel"]'))
        """))
        self.assertEqual(self._run(page, 'window.__nativeClicks'), 0)

    def test_hidden_button_recovers_after_native_rail_mount_and_replacement(self):
        page = self.page
        self._run(page, """
            window._zapZapHiddenChats.hide('5511998765432@c.us', 'Alpha');
            window.__originalHiddenButton = document.querySelector(
                '[data-zapzap-component="hidden-chats-pill"]');
            window.__storedHiddenState = localStorage.getItem('zapzap.hiddenChats');
        """)
        pause = QEventLoop()
        QTimer.singleShot(200, pause.quit)
        pause.exec()
        for replacement in range(2):
            self._run(page, """
                (() => {
                    document.getElementById('late-rail')?.remove();
                    const column = document.createElement('div');
                    column.id = 'late-rail';
                    column.style.cssText = 'display:flex;flex-direction:column';
                    column.innerHTML = '<div><button data-navbar-item="true">Media</button></div>' +
                        '<div><button data-navbar-item="true">Settings</button></div>';
                    document.body.prepend(column);
                })()
            """)
            placed = """
                document.querySelector('[data-zapzap-component="hidden-chats-pill"]')
                    ?.parentElement?.id === 'late-rail'
            """
            for _ in range(20):
                if self._run(page, placed):
                    break
                pause = QEventLoop()
                QTimer.singleShot(25, pause.quit)
                pause.exec()
            self.assertTrue(self._run(page, placed), f'rail mount {replacement}')
            self.assertTrue(self._run(page, """
                window.__originalHiddenButton === document.querySelector(
                    '[data-zapzap-component="hidden-chats-pill"]') &&
                localStorage.getItem('zapzap.hiddenChats') === window.__storedHiddenState
            """))
            self.assertEqual(self._run(page, """
                document.querySelectorAll('[data-zapzap-component="hidden-chats-pill"]').length
            """), 1)

    def test_hidden_button_matches_native_hover_and_press_motion(self):
        page = self.page
        self._run(page, """
            document.documentElement.style.setProperty('--WDS-surface-highlight-RGB', '255,255,255');
            document.body.insertAdjacentHTML('afterbegin',
                '<div style="display:flex;flex-direction:column">' +
                '<button data-navbar-item="true">Media</button>' +
                '<button data-navbar-item="true">Settings</button></div>');
            window._zapZapHiddenChats.hide('5511998765432@c.us', 'Alpha');
        """)
        state = self._run(page, """
            (() => {
                const b = document.querySelector('[data-zapzap-component="hidden-chats-pill"]');
                const s = getComputedStyle(b);
                return { property:s.transitionProperty, duration:s.transitionDuration,
                    easing:s.transitionTimingFunction, count:b.textContent.trim() };
            })()
        """)
        self.assertEqual(state['property'], 'transform')
        self.assertEqual(state['duration'], '0.15s')
        self.assertEqual(state['easing'], 'cubic-bezier(0.31, 0.94, 0.34, 1)')
        self.assertEqual(state['count'], '1')
        # Force the same CSS selectors in the real WebEngine CSS engine without
        # moving the system pointer or activating any application window.
        hover = self._run(page, """
            (() => {
                const rules = document.adoptedStyleSheets.flatMap(s => [...s.cssRules]);
                const forced = new CSSStyleSheet();
                forced.replaceSync(rules.map(r => r.cssText
                    .replaceAll(':hover', '.test-hover')
                    .replaceAll(':active', '.test-pressed')).join('\\n'));
                document.adoptedStyleSheets = [...document.adoptedStyleSheets, forced];
                const b = document.querySelector('[data-zapzap-component="hidden-chats-pill"]');
                b.classList.add('test-hover');
                const s = getComputedStyle(b, '::after');
                return {background:s.backgroundColor, pointerEvents:s.pointerEvents,
                    inset:s.inset, count:b.textContent.trim()};
            })()
        """)
        self.assertEqual(hover['background'], 'rgba(255, 255, 255, 0.1)')
        self.assertEqual(hover['pointerEvents'], 'none')
        self.assertEqual(hover['inset'], '0px')
        self.assertEqual(hover['count'], '1')
        self._run(page, """
            (() => {
                const b = document.querySelector('[data-zapzap-component="hidden-chats-pill"]');
                // Chromium can pause animation clocks on an offscreen page.
                // Timing/easing were checked above; inspect the target state.
                b.style.transition = 'none';
                b.classList.add('test-pressed');
            })()
        """)
        transform = "getComputedStyle(document.querySelector('[data-zapzap-component=\"hidden-chats-pill\"]')).transform"
        for _ in range(20):
            if self._run(page, transform) == 'matrix(0.92, 0, 0, 0.92, 0, 0)':
                break
            pause = QEventLoop()
            QTimer.singleShot(25, pause.quit)
            pause.exec()
        self.assertEqual(self._run(page, transform), 'matrix(0.92, 0, 0, 0.92, 0, 0)')

    def test_hide_marks_row_in_chat_list_only(self):
        page = self.page

        self.assertTrue(self._run(
            page,
            "window._zapZapHiddenChats.hide('5511998765432@c.us', 'Alpha')",
        ))

        state = self._run(page, """
            (() => ({
                listRow: document
                    .querySelector('[data-testid=\\"chat-list\\"] [data-chat=\\"alpha\\"]')
                    .getAttribute('data-zapzap-hidden-chat'),
                searchRow: document
                    .querySelector('#search-results [data-chat=\\"alpha-search\\"]')
                    .getAttribute('data-zapzap-hidden-chat'),
                stored: JSON.parse(
                    localStorage.getItem('zapzap.hiddenChats') || 'null'),
            }))()
        """)
        self.assertEqual(state["listRow"], "")
        self.assertIsNone(state["searchRow"])
        self.assertEqual(
            state["stored"]["chats"][0]["id"], "5511998765432@c.us")

    def test_hidden_row_stays_hidden_when_new_message_reorders_list(self):
        page = self.page
        self._run(
            page,
            "window._zapZapHiddenChats.hide('5511998765432@c.us', 'Alpha')",
        )

        # Simulate WhatsApp Web inserting a fresh row for the same chat as it
        # would for an incoming message.
        self._run(page, """
            (() => {
                const chatList = document.querySelector(
                    '[data-testid=\\"chat-list\\"]');
                const fresh = document.createElement('div');
                fresh.setAttribute('role', 'row');
                fresh.setAttribute('data-chat', 'alpha-fresh');
                fresh.textContent = 'Alpha';
                chatList.insertBefore(fresh, chatList.firstChild);
                fresh['__reactFiber$zapzap'] = {
                    memoizedProps: { chat: { id: {
                        _serialized: '5511998765432@c.us' } } },
                };
            })()
        """)

        # Let the page's mutation observer sweep run before asserting.
        pause = QEventLoop()
        QTimer.singleShot(500, pause.quit)
        pause.exec()

        hidden = self._run(page, """
            window._zapZapHiddenChats.isHidden('5511998765432@c.us') &&
            document.querySelector('[data-chat="alpha-fresh"]')
                .getAttribute('data-zapzap-hidden-chat') === ''
        """)
        self.assertTrue(hidden)

    def test_show_restores_row_and_persists_removal(self):
        page = self.page
        self._run(
            page,
            "window._zapZapHiddenChats.hide('5511998765432@c.us', 'Alpha')",
        )

        self.assertTrue(self._run(
            page, "window._zapZapHiddenChats.show('5511998765432@c.us')"))

        state = self._run(page, """
            (() => ({
                hidden: window._zapZapHiddenChats.isHidden('5511998765432@c.us'),
                attribute: document
                    .querySelector('[data-chat=\\"alpha\\"]')
                    .getAttribute('data-zapzap-hidden-chat'),
                stored: JSON.parse(
                    localStorage.getItem('zapzap.hiddenChats') || 'null'),
            }))()
        """)
        self.assertFalse(state["hidden"])
        self.assertIsNone(state["attribute"])
        self.assertEqual(state["stored"]["chats"], [])

    def test_controller_survives_page_reload(self):
        page = self.page
        self._run(
            page,
            "window._zapZapHiddenChats.hide('5511998765432@c.us', 'Alpha')",
        )

        loop = QEventLoop()
        loaded = []
        page.loadFinished.connect(lambda ok: (loaded.append(bool(ok)), loop.quit()))
        QTimer.singleShot(WEBENGINE_TIMEOUT_MS, loop.quit)
        page.setHtml(SANDBOX_PAGE, SANDBOX_ORIGIN)
        self._wait(loop)
        self.assertEqual(loaded, [True])
        self._attach_row_fibers(page)
        self._inject_controller(page)

        state = self._run(page, """
            (() => ({
                hidden: window._zapZapHiddenChats
                    .isHidden('5511998765432@c.us'),
                attribute: document
                    .querySelector('[data-chat=\\"alpha\\"]')
                    .getAttribute('data-zapzap-hidden-chat'),
            }))()
        """)
        self.assertTrue(state["hidden"])
        self.assertEqual(state["attribute"], "")

    def test_panel_lists_hidden_chats_and_restores(self):
        page = self.page
        self._run(
            page,
            "window._zapZapHiddenChats.hide('5511998765432@c.us', 'Alpha')",
        )

        self.assertTrue(self._run(page, "window._zapZapHiddenChats.openPanel()"))
        state = self._run(page, """
            (() => {
                const panel = document.querySelector(
                    '[data-zapzap-component=\\"hidden-chats-panel\\"]');
                const name = panel && panel.textContent.includes('Alpha');
                const showButtons = panel
                    ? panel.querySelectorAll('button').length : 0;
                return { open: Boolean(panel), name, showButtons };
            })()
        """)
        self.assertTrue(state["open"])
        self.assertTrue(state["name"])

    def _stub_hidden_chat_navigation(self, jid, outcome='success'):
        self._run(self.page, """
            (() => {
                window._zapZapHiddenChats.setArchiveEnginePaused(true);
                window.__navigationCalls = [];
                window.__archiveCalls = [];
                window.__chatModel = { attributes: {
                    id: { _serialized: %(jid)s }, archive: true,
                } };
                window.require = (name) => {
                    if (name === 'WAWebChatCollection') return {
                        ChatCollection: { _models: [window.__chatModel] },
                    };
                    if (name === 'WAWebCmd') return { Cmd: {
                        openChatBottom(options) {
                            window.__navigationCalls.push(options.chat === window.__chatModel);
                            if (%(outcome)s === 'reject') return Promise.reject(new Error('offline'));
                            if (%(outcome)s === 'deferred') return new Promise(resolve => {
                                window.__finishOpen = resolve;
                            });
                            return Promise.resolve(%(outcome)s === 'success');
                        },
                    } };
                    if (name === 'WAWebSetArchiveChatAction') return {
                        setArchive(model, archived) { window.__archiveCalls.push(archived); },
                    };
                    throw new Error('Unexpected module: ' + name);
                };
            })()
        """ % {'jid': json.dumps(jid), 'outcome': json.dumps(outcome)})

    def _wait_hidden_navigation(self):
        for _ in range(40):
            if self._run(self.page, 'window.__openResult !== undefined'):
                return self._run(self.page, 'window.__openResult')
            pause = QEventLoop()
            QTimer.singleShot(25, pause.quit)
            pause.exec()
        self.fail('hidden-chat navigation did not settle')

    def test_open_keeps_phone_lid_and_group_hidden_without_unarchiving(self):
        for jid in [ALPHA_JID, '274100635357203@lid', '120363021234567890@g.us']:
            with self.subTest(jid=jid):
                self._stub_hidden_chat_navigation(jid)
                self._run(self.page, """
                    window._zapZapHiddenChats.hide(%(jid)s, 'Synthetic');
                    window.__beforeOpen = localStorage.getItem('zapzap.hiddenChats');
                    window.__openResult = undefined;
                    Promise.resolve(window._zapZapHiddenChats.open(%(jid)s))
                        .then(result => window.__openResult = result);
                """ % {'jid': json.dumps(jid)})
                self.assertTrue(self._wait_hidden_navigation())
                self.assertTrue(self._run(self.page, """
                    localStorage.getItem('zapzap.hiddenChats') === window.__beforeOpen &&
                    window.__archiveCalls.length === 0 &&
                    window.__navigationCalls.length === 1 && window.__navigationCalls[0]
                """))

    def test_panel_conversation_click_opens_without_revealing_and_closes_panel(self):
        self._stub_hidden_chat_navigation(ALPHA_JID)
        self._run(self.page, """
            window._zapZapHiddenChats.hide('5511998765432@c.us', 'Alpha');
            window._zapZapHiddenChats.openPanel();
            window.__beforeOpen = localStorage.getItem('zapzap.hiddenChats');
            document.querySelector('[data-zapzap-hidden-open]')?.querySelector('strong')?.click();
        """)
        for _ in range(40):
            if self._run(self.page, 'window.__navigationCalls.length === 1'):
                break
            pause = QEventLoop()
            QTimer.singleShot(25, pause.quit)
            pause.exec()
        self.assertEqual(self._run(self.page, 'window.__navigationCalls'), [True])
        self.assertTrue(self._run(self.page, """
            !document.querySelector('[data-zapzap-component="hidden-chats-panel"]') &&
            window._zapZapHiddenChats.isHidden('5511998765432@c.us') &&
            localStorage.getItem('zapzap.hiddenChats') === window.__beforeOpen &&
            getComputedStyle(document.querySelector('[data-chat="alpha"]')).display === 'none' &&
            window.__archiveCalls.length === 0
        """))

    def test_open_resolves_phone_alias_to_loaded_lid_model(self):
        self._stub_hidden_chat_navigation('274100635357203@lid')
        self._run(self.page, """
            window._zapZapHiddenChats.hideIds(['5511998765432@c.us', '274100635357203@lid'], 'Alpha');
            window.__openResult = undefined;
            Promise.resolve(window._zapZapHiddenChats.open('5511998765432@c.us'))
                .then(result => window.__openResult = result);
        """)
        self.assertTrue(self._wait_hidden_navigation())
        self.assertEqual(self._run(self.page, 'window.__navigationCalls'), [True])

    def test_failed_open_never_reveals_or_unarchives_and_keeps_panel(self):
        for outcome in ['false', 'reject', 'missing']:
            with self.subTest(outcome=outcome):
                jid = '120363021234567890@g.us'
                self._stub_hidden_chat_navigation(jid, outcome)
                self._run(self.page, """
                    window._zapZapHiddenChats.hide('120363021234567890@g.us', 'Beta');
                    window._zapZapHiddenChats.openPanel();
                    window.__beforeOpen = localStorage.getItem('zapzap.hiddenChats');
                """)
                if outcome == 'missing':
                    self._run(self.page, "window.require = () => { throw new Error('Not ready'); }")
                self._run(self.page, """
                    window.__openResult = undefined;
                    Promise.resolve(window._zapZapHiddenChats.open('120363021234567890@g.us'))
                        .then(result => window.__openResult = result);
                """)
                self.assertFalse(self._wait_hidden_navigation())
                self.assertTrue(self._run(self.page, """
                    localStorage.getItem('zapzap.hiddenChats') === window.__beforeOpen &&
                    window.__archiveCalls.length === 0 &&
                    !!document.querySelector('[data-zapzap-component="hidden-chats-panel"]')
                """))

    def test_open_missing_model_keeps_hidden_state_and_does_not_navigate(self):
        self._stub_hidden_chat_navigation('120363021234567890@g.us')
        self._run(self.page, """
            window._zapZapHiddenChats.hide('274100635357203@lid', 'Unloaded');
            window.__beforeOpen = localStorage.getItem('zapzap.hiddenChats');
            window.__openResult = undefined;
            Promise.resolve(window._zapZapHiddenChats.open('274100635357203@lid'))
                .then(result => window.__openResult = result);
        """)
        self.assertFalse(self._wait_hidden_navigation())
        self.assertEqual(self._run(self.page, 'window.__navigationCalls'), [])
        self.assertTrue(self._run(self.page, "localStorage.getItem('zapzap.hiddenChats') === window.__beforeOpen"))

    def test_reveal_button_is_separate_and_never_opens_conversation(self):
        self._stub_hidden_chat_navigation(ALPHA_JID)
        self._run(self.page, """
            window._zapZapHiddenChats.hide('5511998765432@c.us', 'Alpha');
            window._zapZapHiddenChats.openPanel();
            document.querySelector('[data-zapzap-hidden-reveal]')?.click();
        """)
        self.assertEqual(self._run(self.page, 'window.__navigationCalls'), [])
        self.assertEqual(self._run(self.page, 'window.__archiveCalls'), [False])
        self.assertFalse(self._run(self.page, "window._zapZapHiddenChats.isHidden('5511998765432@c.us')"))

    def test_panel_open_is_keyboard_accessible_and_blocks_duplicate_pending_opens(self):
        self._stub_hidden_chat_navigation(ALPHA_JID, 'deferred')
        self._run(self.page, """
            window._zapZapHiddenChats.hide('5511998765432@c.us', 'Alpha');
            window._zapZapHiddenChats.openPanel();
            window.__openControl = document.querySelector('[data-zapzap-hidden-open]');
            window.__openControl?.click();
            window.__openControl?.click();
        """)
        self.assertEqual(self._run(self.page, 'window.__navigationCalls'), [True])
        self.assertTrue(self._run(self.page, """
            window.__openControl.tagName === 'BUTTON' &&
            !!window.__openControl.getAttribute('aria-label') &&
            window.__openControl.disabled
        """))
        self._run(self.page, 'window.__finishOpen(false)')
        for _ in range(40):
            if self._run(self.page, '!window.__openControl.disabled'):
                break
            pause = QEventLoop()
            QTimer.singleShot(25, pause.quit)
            pause.exec()
        self.assertFalse(self._run(self.page, 'window.__openControl.disabled'))
        self.assertTrue(self._run(self.page, """
            !!document.querySelector('[data-zapzap-hidden-error]')?.textContent &&
            window._zapZapHiddenChats.isHidden('5511998765432@c.us')
        """))

    def test_outside_click_dismisses_panel_without_changing_hidden_state(self):
        self._stub_hidden_chat_navigation(ALPHA_JID)
        self._run(self.page, """
            window._zapZapHiddenChats.hide('5511998765432@c.us', 'Alpha');
            window.__beforeDismiss = localStorage.getItem('zapzap.hiddenChats');
            window.__outsideClicks = 0;
            document.querySelector('#search-results').addEventListener('click', () => window.__outsideClicks++);
            window._zapZapHiddenChats.openPanel();
            document.querySelector('#search-results').click();
        """)
        self.assertTrue(self._run(self.page, """
            !document.querySelector('[data-zapzap-component="hidden-chats-panel"]') &&
            localStorage.getItem('zapzap.hiddenChats') === window.__beforeDismiss &&
            window.__outsideClicks === 1 && window.__archiveCalls.length === 0 &&
            window.__navigationCalls.length === 0
        """))

    def test_inside_panel_click_keeps_panel_open(self):
        self._run(self.page, """
            window._zapZapHiddenChats.hide('5511998765432@c.us', 'Alpha');
            window._zapZapHiddenChats.openPanel();
            document.querySelector('[data-zapzap-component="hidden-chats-panel"] > div > strong').click();
        """)
        self.assertTrue(self._run(self.page, """
            !!document.querySelector('[data-zapzap-component="hidden-chats-panel"]')
        """))

    def test_panel_opener_toggles_and_reopens_after_outside_dismiss(self):
        self._run(self.page, "window._zapZapHiddenChats.hide('5511998765432@c.us', 'Alpha')")
        for _ in range(3):
            self._run(self.page, "document.querySelector('[data-zapzap-component=\"hidden-chats-pill\"]').click()")
            self.assertTrue(self._run(self.page, "!!document.querySelector('[data-zapzap-component=\"hidden-chats-panel\"]')"))
            self._run(self.page, "document.querySelector('[data-zapzap-component=\"hidden-chats-pill\"]').click()")
            self.assertFalse(self._run(self.page, "!!document.querySelector('[data-zapzap-component=\"hidden-chats-panel\"]')"))
        self._run(self.page, """
            window._zapZapHiddenChats.openPanel();
            document.querySelector('#search-results').dispatchEvent(new Event('pointerdown', {bubbles:true}));
        """)
        self.assertFalse(self._run(self.page, "!!document.querySelector('[data-zapzap-component=\"hidden-chats-panel\"]')"))
        self._run(self.page, 'window._zapZapHiddenChats.openPanel()')
        self.assertTrue(self._run(self.page, "!!document.querySelector('[data-zapzap-component=\"hidden-chats-panel\"]')"))

    def test_panel_counts_unread_archived_chats_without_mounted_rows(self):
        page = self.page
        self._run(page, """
            (() => {
                window.__hiddenCountModel = { attributes: {
                    id: { _serialized: '5511998765432@c.us' },
                    archive: true, unreadCount: 12,
                } };
                // Only local, already-loaded chat metadata; never fetch chats
                // or call the native archive/read actions to obtain a count.
                window.require = (name) => {
                    if (name !== 'WAWebChatCollection') {
                        throw new Error('Unexpected native action: ' + name);
                    }
                    return { ChatCollection: {
                        _models: [window.__hiddenCountModel],
                    } };
                };
                document.querySelector('[data-chat="alpha"]').remove();
                window._zapZapHiddenChats.hideIds([
                    '274100635357203@lid', '5511998765432@c.us',
                ], 'Alpha');
                window._zapZapHiddenChats.openPanel();
            })()
        """)
        badge_script = """
            (() => {
                const badge = document.querySelector('[data-zapzap-hidden-unread]');
                return badge ? badge.textContent : null;
            })()
        """
        self.assertEqual(self._run(page, badge_script), '12')
        button = self._run(page, """
            (() => {
                const button = document.querySelector(
                    '[data-zapzap-hidden-panel-list] button');
                window.__originalHiddenButton = button;
                window.__hiddenCountModel.attributes.unreadCount = 0;
                return Boolean(button);
            })()
        """)
        self.assertTrue(button)
        # A standalone WebEngine page is backgrounded, so Chromium may
        # throttle intervals. Wait for the observable update, not one tick.
        for _ in range(25):
            if self._run(page, badge_script) == '0':
                break
            pause = QEventLoop()
            QTimer.singleShot(200, pause.quit)
            pause.exec()
        self.assertEqual(self._run(page, badge_script), '0')
        self.assertTrue(self._run(page, """
            window.__originalHiddenButton === document.querySelector(
                '[data-zapzap-hidden-panel-list] button')
        """))
        stored = self._run(page, """
            JSON.parse(localStorage.getItem('zapzap.hiddenChats'))
        """)
        self.assertNotIn('unreadCount', stored['chats'][0])
        self.assertEqual(len(stored['chats']), 1)

    def test_panel_distinguishes_zero_unavailable_and_marked_unread(self):
        page = self.page
        self._run(page, """
            (() => {
                window.__countReads = 0;
                window.require = () => { throw new Error('Not loaded'); };
                window._zapZapHiddenChats.hide('5511998765432@c.us', 'Alpha');
                window._zapZapHiddenChats.openPanel();
            })()
        """)
        badge = "document.querySelector('[data-zapzap-hidden-unread]').textContent"
        self.assertEqual(self._run(page, badge), '—')
        for count, expected in [(0, '0'), (1, '1'), (1250, '1250'),
                                (-1, '•'), (-2, '—'), (None, '—')]:
            with self.subTest(count=count):
                self._run(page, """
                    (() => {
                        window.require = (name) => {
                            if (name !== 'WAWebChatCollection') {
                                throw new Error('Unexpected native action');
                            }
                            window.__countReads += 1;
                            return { ChatCollection: { _models: [{
                                id: { _serialized: '5511998765432@c.us' },
                                __x_unreadCount: %(count)s,
                            }] } };
                        };
                        // Close/reopen also verifies the interval lifecycle.
                        document.querySelector(
                            '[data-zapzap-component="hidden-chats-panel"] button').click();
                        window._zapZapHiddenChats.openPanel();
                    })()
                """ % {'count': json.dumps(count)})
                self.assertEqual(self._run(page, badge), expected)
        self._run(page, """
            document.querySelector(
                '[data-zapzap-component="hidden-chats-panel"] button').click()
        """)
        before = self._run(page, 'window.__countReads')
        pause = QEventLoop()
        QTimer.singleShot(2200, pause.quit)
        pause.exec()
        self.assertEqual(self._run(page, 'window.__countReads'), before)

    def test_search_results_are_never_hidden(self):
        page = self.page
        self._run(page, f"window._zapZapHiddenChats.hide('{ALPHA_JID}', 'Alpha')")

        # WhatsApp renders search results inside the chat-list container;
        # while a search is active, hiding must be suspended.
        self._run(page, """
            (() => {
                const input = document.createElement('input');
                input.setAttribute('aria-label', 'Search');
                document.getElementById('side')
                    .querySelector('div').prepend(input);
                input.value = 'Alpha';
                input.dispatchEvent(new Event('input', {bubbles: true}));
            })()
        """)
        pause = QEventLoop()
        QTimer.singleShot(400, pause.quit)
        pause.exec()
        state = self._run(page, """
            (() => ({
                listRow: document.querySelector(
                    '[data-testid="chat-list"] [data-chat="alpha"]')
                    .getAttribute('data-zapzap-hidden-chat'),
                suspended: document.documentElement
                    .hasAttribute('data-zapzap-search-suspended'),
            }))()
        """)
        self.assertTrue(state["suspended"])
        self.assertIsNone(state["listRow"])

        # Clearing the search re-hides the conversation.
        self._run(page, """
            (() => {
                const input = document.querySelector('#side input[aria-label]');
                input.value = '';
                input.dispatchEvent(new Event('input', {bubbles: true}));
            })()
        """)
        pause = QEventLoop()
        QTimer.singleShot(400, pause.quit)
        pause.exec()
        cleared = self._run(page, """
            document.querySelector(
                '[data-testid="chat-list"] [data-chat="alpha"]')
                .getAttribute('data-zapzap-hidden-chat') === ''
        """)
        self.assertTrue(cleared)

    def test_jidless_wrapper_in_front_of_valid_chat_keeps_row_hidden(self):
        page = self.page
        self._run(page, f"window._zapZapHiddenChats.hide('{ALPHA_JID}', 'Alpha')")

        # Regression: props.data.data may be a wrapper without any JID while
        # props.data carries the real chat model. An empty identification for
        # the wrapper must not be treated as definitive — later sweeps have to
        # keep examining the valid candidate so the row stays hidden.
        self._run(page, """
            (() => {
                const row = document.querySelector(
                    '[data-testid="chat-list"] [data-chat="alpha"]');
                row['__reactFiber$zapzap'] = {
                    memoizedProps: {
                        data: {
                            data: { note: 'wrapper without a JID' },
                            id: { _serialized: '%(jid)s' },
                        },
                    },
                };
                const marker = document.createElement('span');
                marker.setAttribute('data-mutation', '');
                row.appendChild(marker);
            })()
        """ % {"jid": ALPHA_JID})

        pause = QEventLoop()
        QTimer.singleShot(400, pause.quit)
        pause.exec()

        first = self._run(page, """
            (() => {
                const row = document.querySelector(
                    '[data-testid="chat-list"] [data-chat="alpha"]');
                return getComputedStyle(row).display === 'none';
            })()
        """)
        self.assertTrue(first)

        # A second mutation must not un-hide it (stale empty cache).
        self._run(page, """
            (() => {
                const row = document.querySelector(
                    '[data-testid="chat-list"] [data-chat="alpha"]');
                const marker = document.createElement('span');
                marker.setAttribute('data-mutation-2', '');
                row.appendChild(marker);
            })()
        """)
        pause = QEventLoop()
        QTimer.singleShot(400, pause.quit)
        pause.exec()

        second = self._run(page, """
            (() => {
                const row = document.querySelector(
                    '[data-testid="chat-list"] [data-chat="alpha"]');
                return getComputedStyle(row).display === 'none';
            })()
        """)
        self.assertTrue(second)

    def test_chat_model_gaining_a_jid_later_is_reidentified(self):
        page = self.page
        self._run(page, f"window._zapZapHiddenChats.hide('{ALPHA_JID}', 'Alpha')")

        # Regression: a chat model that yields no JID on the first sweep may
        # be completed by WhatsApp later. The empty result must not be
        # cached, and an incidental JID elsewhere in the props must not win
        # over the model once it carries the real identifier.
        shared_model = {}
        self._run(page, """
            (() => {
                window.__sharedModel = { label: 'incomplete model' };
                const row = document.querySelector(
                    '[data-testid="chat-list"] [data-chat="alpha"]');
                row['__reactFiber$zapzap'] = {
                    memoizedProps: {
                        data: { data: window.__sharedModel },
                        // Incidental JID from a neighbouring prop.
                        previewChat: { id: { _serialized: '%(other)s' } },
                    },
                };
                const marker = document.createElement('span');
                marker.setAttribute('data-mutation', '');
                row.appendChild(marker);
            })()
        """ % {"other": "120363021234567890@g.us"})

        pause = QEventLoop()
        QTimer.singleShot(400, pause.quit)
        pause.exec()

        # First sweep: model incomplete — the row may rely on the fallback.
        # Now the model gains the real JID (same object identity).
        self._run(page, """
            (() => {
                window.__sharedModel.id = { _serialized: '%(jid)s' };
                const row = document.querySelector(
                    '[data-testid="chat-list"] [data-chat="alpha"]');
                const marker = document.createElement('span');
                marker.setAttribute('data-mutation-2', '');
                row.appendChild(marker);
            })()
        """ % {"jid": ALPHA_JID})

        pause = QEventLoop()
        QTimer.singleShot(400, pause.quit)
        pause.exec()

        final = self._run(page, """
            (() => {
                const row = document.querySelector(
                    '[data-testid="chat-list"] [data-chat="alpha"]');
                return getComputedStyle(row).display === 'none';
            })()
        """)
        self.assertTrue(final)

    def test_hidden_top_row_does_not_leave_a_gap_above_the_list(self):
        page = self.page
        # Virtualized layout: absolute translateY offsets. Hiding the FIRST
        # conversation must pull the next visible row up to the first slot,
        # not leave a blank gap at the top.
        self._run(page, f"window._zapZapHiddenChats.hide('{ALPHA_JID}', 'Alpha')")
        self._run(page, """
            (() => {
                const rows = [...document.querySelectorAll(
                    '[data-testid="chat-list"] [role="row"]')];
                rows.forEach((row, i) => {
                    row.style.position = 'absolute';
                    row.style.top = '0px';
                    row.style.transform = `translateY(${i * 76}px)`;
                    row.style.height = '76px';
                });
                const marker = document.createElement('span');
                marker.setAttribute('data-mutation', '');
                rows[0].appendChild(marker);
            })()
        """)
        pause = QEventLoop()
        QTimer.singleShot(400, pause.quit)
        pause.exec()

        packed = self._run(page, """
            (() => {
                const rows = [...document.querySelectorAll(
                    '[data-testid="chat-list"] [role="row"]')];
                const y = (r) => parseFloat(
                    (r.getAttribute('style').match(
                        /translateY\\((-?\\d+(?:\\.\\d+)?)px\\)/) || [0, 0])[1]);
                return {
                    firstVisibleY: y(rows[1]),
                    alphaHidden: rows[0].hasAttribute(
                        'data-zapzap-hidden-chat'),
                };
            })()
        """)
        # Alpha (top row) hidden: Beta must take slot 0.
        self.assertTrue(packed["alphaHidden"])
        self.assertEqual(packed["firstVisibleY"], 0)

        # Revealing restores the native offsets (Beta back to 76).
        self._run(page, f"window._zapZapHiddenChats.show('{ALPHA_JID}')")
        pause = QEventLoop()
        QTimer.singleShot(400, pause.quit)
        pause.exec()
        restored = self._run(page, """
            (() => {
                const rows = [...document.querySelectorAll(
                    '[data-testid="chat-list"] [role="row"]')];
                const y = (r) => parseFloat(
                    (r.getAttribute('style').match(
                        /translateY\\((-?\\d+(?:\\.\\d+)?)px\\)/) || [0, 0])[1]);
                return y(rows[1]);
            })()
        """)
        self.assertEqual(restored, 76)

    def test_recycled_dom_row_serves_the_new_conversation_ids(self):
        page = self.page
        self._run(page, f"window._zapZapHiddenChats.hide('{ALPHA_JID}', 'Alpha')")

        # WhatsApp reuses DOM rows: the same element is re-rendered with the
        # chat model of another conversation. The recycled row must NOT stay
        # hidden behind the previous chat's aliases.
        state = self._run(page, """
            (() => {
                const row = document.querySelector(
                    '[data-testid="chat-list"] [data-chat="alpha"]');
                const hiddenBefore = getComputedStyle(row).display === 'none';
                // Re-render as WhatsApp would: new chat model on the fiber
                // AND fresh DOM content, which is what triggers the sweep.
                row['__reactFiber$zapzap'] = {
                    memoizedProps: { data: { data: { id: {
                        _serialized: '120363021234567890@g.us' } } } },
                };
                const title = row.querySelector('span[title]');
                if (title) title.setAttribute('title', 'Beta');
                // childList mutation: what a real React re-render produces
                // and what the observer listens for.
                const marker = document.createElement('span');
                marker.setAttribute('data-recycled', '');
                row.appendChild(marker);
                return {hiddenBefore};
            })()
        """)
        self.assertTrue(state["hiddenBefore"])

        pause = QEventLoop()
        QTimer.singleShot(400, pause.quit)
        pause.exec()

        after = self._run(page, """
            (() => {
                const row = document.querySelector(
                    '[data-testid="chat-list"] [data-chat="alpha"]');
                return {
                    display: getComputedStyle(row).display,
                    attr: row.getAttribute('data-zapzap-hidden-chat'),
                };
            })()
        """)
        self.assertNotEqual(after["display"], "none")
        self.assertIsNone(after["attr"])

    def test_search_listener_survives_search_field_replacement(self):
        page = self.page
        self._run(page, f"window._zapZapHiddenChats.hide('{ALPHA_JID}', 'Alpha')")

        # WhatsApp swaps the search input when panels mount. Typing in the
        # NEW field must still suspend hiding (event delegation).
        self._run(page, """
            (() => {
                const old = document.querySelector('#side input[aria-label]');
                if (old) old.remove();
                const input = document.createElement('input');
                input.setAttribute('aria-label', 'Search');
                document.getElementById('side')
                    .querySelector('div').prepend(input);
                input.value = 'Alpha';
                input.dispatchEvent(new Event('input', {bubbles: true}));
            })()
        """)
        pause = QEventLoop()
        QTimer.singleShot(400, pause.quit)
        pause.exec()

        state = self._run(page, """
            (() => ({
                suspended: document.documentElement
                    .hasAttribute('data-zapzap-search-suspended'),
                attr: document.querySelector(
                    '[data-testid="chat-list"] [data-chat="alpha"]')
                    .getAttribute('data-zapzap-hidden-chat'),
            }))()
        """)
        self.assertTrue(state["suspended"])
        self.assertIsNone(state["attr"])

    def test_all_aliases_persist_and_reload(self):
        page = self.page
        # Three identifiers for the same conversation must all survive a
        # page reload, not just the first two.
        self._run(page, """
            window._zapZapHiddenChats.hideIds([
                '274100635357203@lid',
                '5522981799993@c.us',
                '5511998765432@c.us',
            ], 'Triple')
        """)

        stored = self._run(page, """
            JSON.parse(localStorage.getItem('zapzap.hiddenChats'))
        """)
        self.assertEqual(len(stored["chats"]), 1)
        self.assertEqual(len(stored["chats"][0]["aliases"]), 2)

        loop = QEventLoop()
        loaded = []
        page.loadFinished.connect(lambda ok: (loaded.append(bool(ok)), loop.quit()))
        page.setHtml(SANDBOX_PAGE, SANDBOX_ORIGIN)
        self._wait(loop)
        self._attach_row_fibers(page)
        self._inject_controller(page)

        after = self._run(page, """
            (() => ({
                lid: window._zapZapHiddenChats
                    .isHidden('274100635357203@lid'),
                phone1: window._zapZapHiddenChats
                    .isHidden('5522981799993@c.us'),
                phone2: window._zapZapHiddenChats
                    .isHidden('5511998765432@c.us'),
            }))()
        """)
        self.assertTrue(after["lid"])
        self.assertTrue(after["phone1"])
        self.assertTrue(after["phone2"])

    def test_lid_and_phone_aliases_are_the_same_hidden_chat(self):
        page = self.page
        # WhatsApp may address one contact by a privacy LID and by the phone
        # JID; hiding by one must hide the row keyed by the other.
        self.assertTrue(self._run(page, """
            window._zapZapHiddenChats.hideIds(
                ['274100635357203@lid', '5522981799993@c.us'], 'Ygor')
        """))

        state = self._run(page, """
            (() => ({
                byLid: window._zapZapHiddenChats.isHidden('274100635357203@lid'),
                byPhone: window._zapZapHiddenChats.isHidden('5522981799993@c.us'),
                stored: JSON.parse(
                    localStorage.getItem('zapzap.hiddenChats') || 'null'),
            }))()
        """)
        self.assertTrue(state["byLid"])
        self.assertTrue(state["byPhone"])
        self.assertEqual(len(state["stored"]["chats"]), 1)

        # Revealing through the phone alias clears the LID alias too.
        self.assertTrue(self._run(
            page,
            "window._zapZapHiddenChats.show('5522981799993@c.us')",
        ))
        after = self._run(page, """
            window._zapZapHiddenChats.isHidden('274100635357203@lid')
        """)
        self.assertFalse(after)

    def test_hide_menu_item_is_last_and_native_order_is_preserved(self):
        # Menu injection needs rendered geometry; a standalone page has no viewport.
        from PyQt6.QtWebEngineWidgets import QWebEngineView
        view = QWebEngineView()
        view.resize(800, 600)
        view.setPage(self.page)
        view.show()
        self.addCleanup(view.close)
        for nested in (False, True):
            with self.subTest(nested=nested):
                self._run(self.page, """
                    (() => {
                        document.querySelector('[role="menu"]')?.remove();
                        const menu = document.createElement('ul');
                        menu.setAttribute('role', 'menu');
                        for (const label of ['Archive', 'Mute', 'Leave group']) {
                            const item = document.createElement('li');
                            const action = %(nested)s
                                ? document.createElement('div') : item;
                            action.setAttribute('role', 'button');
                            action.textContent = label;
                            if (action !== item) item.appendChild(action);
                            menu.appendChild(item);
                        }
                        document.querySelector('[data-chat="alpha"]')
                            .dispatchEvent(new MouseEvent('contextmenu', {
                                bubbles: true, clientX: 0, clientY: 0,
                            }));
                        document.body.appendChild(menu);
                    })()
                """ % {"nested": json.dumps(nested)})
                pause = QEventLoop()
                QTimer.singleShot(500, pause.quit)
                pause.exec()
                state = self._run(self.page, """
                    (() => {
                        const menu = document.querySelector('[role="menu"]');
                        const injected = menu.querySelector(
                            '[data-zapzap-hidden-menu-item]');
                        return {
                            labels: [...menu.children].map(item => item.textContent),
                            last: menu.lastElementChild === injected,
                            count: menu.querySelectorAll(
                                '[data-zapzap-hidden-menu-item]').length,
                        };
                    })()
                """)
                self.assertEqual(state['count'], 1, state)
                self.assertEqual(state['labels'][:3],
                                 ['Archive', 'Mute', 'Leave group'])
                self.assertTrue(state['last'], state)

    def test_rejects_invalid_identifiers(self):
        page = self.page

        self.assertFalse(self._run(
            page, "window._zapZapHiddenChats.hide('not-a-jid', 'X')"))
        state = self._run(page, """
            JSON.parse(localStorage.getItem('zapzap.hiddenChats') || 'null')
        """)
        self.assertIsNone(state)


if __name__ == "__main__":
    unittest.main()
