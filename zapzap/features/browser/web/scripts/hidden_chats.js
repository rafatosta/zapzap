(() => {
  if (window._zapZapHiddenChats) return;

  const LOG_PREFIX = '[ZapZap Hidden Chats]';

  const STORAGE_KEY = 'zapzap.hiddenChats';
  const HIDDEN_ROW_ATTRIBUTE = 'data-zapzap-hidden-chat';
  const MENU_ITEM_ATTRIBUTE = 'data-zapzap-hidden-menu-item';
  const BULK_MENU_ITEM_ATTRIBUTE = 'data-zapzap-bulk-menu-item';
  const BULK_ROW_ATTRIBUTE = 'data-zapzap-bulk-selected';
  const BULK_BAR_SELECTOR = '[data-zapzap-component="bulk-archive-bar"]';
  const CHAT_LIST_SELECTOR = '[data-testid="chat-list"]';
  const ROW_SELECTOR = '[role="row"], [role="listitem"]';
  // Chat JIDs: "5511998765432@c.us", "12036302...@g.us", "7198...@lid",
  // legacy groups "1234-5678@g.us" and newsletters "...@newsletter".
  const JID_PATTERN = /^[0-9]{6,}(?:-[0-9]+)?@(?:c\.us|g\.us|lid|newsletter)$/;

  const LABEL_HIDE = {hide_menu_label};
  const LABEL_PANEL_TITLE = {panel_title};
  const LABEL_PANEL_EMPTY = {panel_empty_label};
  const LABEL_SHOW = {panel_show_label};
  const LABEL_OPEN = {panel_open_label};
  const LABEL_OPEN_ERROR = {panel_open_error_label};
  const LABEL_CLOSE = {panel_close_label};
  const LABEL_UNREAD = {panel_unread_label};
  const LABEL_SELECT_MENU = {select_menu_label};
  const LABEL_SELECTED_ONE = {selected_one_label};
  const LABEL_SELECTED_MANY = {selected_many_label};
  const LABEL_ARCHIVE = {archive_button_label};
  const LABEL_CANCEL = {cancel_button_label};
  const LABEL_ARCHIVING = {archiving_label};
  const LABEL_STOP = {stop_button_label};
  const LABEL_ARCHIVE_DONE = {archive_done_label};

  const EYE_OFF_ICON =
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/>' +
    '<line x1="1" y1="1" x2="23" y2="23"/></svg>';

  const root = document.documentElement;
  // hiddenAliases: JID -> group key; groups: group key -> {ids, meta}
  let hiddenAliases = new Map();
  let hiddenGroups = new Map();
  let groupSeq = 0;
  let bodyObserver = null;
  let sideObserver = null;
  let currentSide = null;
  let sweepScheduled = null;
  let pill = null;
  let pillMount = null;
  let panel = null;
  let pendingMenuChat = null;
  let pendingMenuPoint = null;
  let menuInjectionTimer = 0;

  // ---------- persistence ----------

  const loadState = () => {
    hiddenAliases = new Map();
    hiddenGroups = new Map();
    groupSeq = 0;
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      const data = raw ? JSON.parse(raw) : null;
      if (data && Array.isArray(data.chats)) {
        for (const chat of data.chats) {
          const ids = [
            chat && chat.id,
            chat && chat.altId,
            ...(Array.isArray(chat && chat.aliases) ? chat.aliases : []),
          ].filter(isJid);
          if (!ids.length) continue;
          const key = `g${groupSeq++}`;
          hiddenGroups.set(key, {
            ids: [...new Set(ids)],
            name: String(chat.name || ''),
            kind: String(chat.kind || kindOfId(ids[0])),
          });
          for (const id of hiddenGroups.get(key).ids) {
            hiddenAliases.set(id, key);
          }
        }
      }
    } catch (error) {
      console.warn(LOG_PREFIX, 'Failed to read stored chats:', error);
    }
  };

  const saveState = () => {
    try {
      const chats = [];
      for (const group of hiddenGroups.values()) {
        chats.push({
          id: group.ids[0],
          aliases: [...new Set(group.ids.slice(1))],
          name: group.name,
          kind: group.kind,
        });
      }
      localStorage.setItem(STORAGE_KEY, JSON.stringify({ version: 2, chats }));
    } catch (error) {
      console.warn(LOG_PREFIX, 'Failed to store hidden chats:', error);
    }
  };

  const isHiddenId = (id) => hiddenAliases.has(id);

  const rowIsHidden = (ids) => ids.some((id) => hiddenAliases.has(id));

  const primaryIdOf = (ids) => {
    for (const id of ids) {
      if (hiddenAliases.has(id)) return id;
    }
    return ids[0];
  };

  // ---------- React helpers ----------

  const FIBER_KEY_PREFIXES = [
    '__reactFiber$',
    '__reactInternalInstance$',
    '__reactContainer$',
  ];

  const fiberOf = (element) => {
    if (!element) return null;
    const key = Object.keys(element).find((candidate) =>
      FIBER_KEY_PREFIXES.some((prefix) => candidate.startsWith(prefix)));
    return key ? element[key] : null;
  };

  const isJid = (value) =>
    typeof value === 'string' && JID_PATTERN.test(value);

  // Reads the identifiers owned by one chat model object. WhatsApp may
  // address the same conversation by a privacy LID ("...@lid") and by the
  // plain phone JID ("...@c.us"); both are stable, unlike display names.
  const idsFromChatModel = (chat) => {
    if (!chat || typeof chat !== 'object') return [];
    const ids = [];
    const push = (value) => {
      if (isJid(value) && !ids.includes(value)) ids.push(value);
    };
    const id = chat.id;
    if (id) {
      push(id._serialized);
      if (typeof id === 'string') push(id);
    }
    push(chat.__x_historyChatId);
    push(chat.historyChatId);
    const contact = chat.__x_contact || chat.contact;
    if (contact) push(contact.__x_phoneNumber?._serialized);
    return ids;
  };

  // Cache keyed by the chat model object identity: when WhatsApp reuses a
  // DOM row for another conversation, props point to a different object, so
  // stale aliases are never served for the recycled row. Only non-empty
  // identifications are cached: a model that yields no JID today may be
  // completed later, and an empty cached result would freeze that state.
  const chatIdsCache = new WeakMap();

  const findChatIds = (row) => {
    let propsFiber = fiberOf(row);
    for (let hop = 0; hop < 4 && propsFiber; hop += 1) {
      const props = propsFiber.memoizedProps || propsFiber.pendingProps;
      const candidates = [
        props && props.data && props.data.data,
        props && props.data,
        props && props.chat,
      ];
      for (const chat of candidates) {
        if (!chat) continue;
        if (chatIdsCache.has(chat)) {
          const cached = chatIdsCache.get(chat);
          if (cached.length) return cached;
          continue;
        }
        const ids = idsFromChatModel(chat);
        if (ids.length) {
          chatIdsCache.set(chat, ids);
          return ids;
        }
        // Empty identification: keep scanning; never cached, never returned.
      }
      propsFiber = propsFiber.return;
    }
    return fallbackScanIds(row);
  };

  // Bounded breadth-first scan used only when no chat model is exposed on
  // the props chain (defensive against future WhatsApp Web changes).
  const fallbackScanIds = (row) => {
    const seenFibers = new Set();
    const seenValues = new Set();
    const fiberQueue = [fiberOf(row)];
    let visited = 0;
    let single = null;

    const scanValue = (value, depth) => {
      if (single || depth > 6 || !value || typeof value !== 'object') return;
      if (seenValues.has(value)) return;
      seenValues.add(value);
      for (const child of Object.values(value)) {
        if (isJid(child)) {
          single = child;
          return;
        }
        if (child && typeof child === 'object' &&
            typeof child !== 'function') {
          scanValue(child, depth + 1);
        }
      }
    };

    while (fiberQueue.length && visited < 600 && !single) {
      const fiber = fiberQueue.shift();
      if (!fiber || seenFibers.has(fiber)) continue;
      seenFibers.add(fiber);
      visited += 1;
      scanValue(fiber.memoizedProps || fiber.pendingProps, 0);
      if (fiber.child) fiberQueue.push(fiber.child);
      if (fiber.sibling) fiberQueue.push(fiber.sibling);
    }
    return single ? [single] : [];
  };

  const rowDisplayName = (row) =>
    row.querySelector('span[title]')?.getAttribute('title') ||
    row.querySelector('[data-testid="cell-frame-title"]')?.textContent?.trim() ||
    row.querySelector('img[alt]')?.alt || '';

  const kindOfId = (id) => (id.includes('@') ? id.split('@')[1] : '');

  // ---------- state changes ----------

  const hideChat = (ids, meta) => {
    const valid = [...new Set((ids || []).filter(isJid))];
    if (!valid.length) return;
    // Merge with an existing group when any alias is already known.
    let key = null;
    for (const id of valid) {
      const existing = hiddenAliases.get(id);
      if (existing) {
        key = existing;
        break;
      }
    }
    if (key === null) {
      key = `g${groupSeq++}`;
      hiddenGroups.set(key, { ids: [], name: '', kind: '' });
    }
    const group = hiddenGroups.get(key);
    for (const id of valid) {
      if (!group.ids.includes(id)) group.ids.push(id);
      hiddenAliases.set(id, key);
    }
    if (meta && meta.name) group.name = String(meta.name);
    group.kind = String((meta && meta.kind) ||
                        group.kind || kindOfId(group.ids[0]));
    saveState();
    sweep();
  };

  const showChat = (id) => {
    const key = hiddenAliases.get(id);
    if (key === undefined) return;
    const group = hiddenGroups.get(key);
    if (group) {
      for (const alias of group.ids) hiddenAliases.delete(alias);
      hiddenGroups.delete(key);
    } else {
      hiddenAliases.delete(id);
    }
    saveState();
    sweep();
  };

  let openingHiddenChat = false;

  const setPanelOpening = (opening) => {
    if (!panel) return;
    panel.setAttribute('aria-busy', String(opening));
    for (const button of panel.querySelectorAll(
      '[data-zapzap-hidden-open], [data-zapzap-hidden-reveal]')) {
      button.disabled = opening;
    }
  };

  const openHiddenChat = async (id) => {
    const key = hiddenAliases.get(id);
    if (openingHiddenChat || key === undefined) return false;
    const ids = hiddenGroups.get(key)?.ids || [id];
    const sourcePanel = panel;
    const errorLabel = sourcePanel?.querySelector('[data-zapzap-hidden-error]');
    if (errorLabel) errorLabel.textContent = '';
    openingHiddenChat = true;
    setPanelOpening(true);
    try {
      // Native in-page navigation also supports groups/LIDs and archived
      // models with no mounted list row. Never unhide or unarchive to open.
      const { ChatCollection } = require('WAWebChatCollection');
      const chat = Object.values(ChatCollection._models || {}).find((model) =>
        [...idsFromChatModel(model.attributes || model), ...idsFromChatModel(model)]
          .some((alias) => ids.includes(alias)));
      const { Cmd } = require('WAWebCmd');
      if (!chat || typeof Cmd?.openChatBottom !== 'function') return false;
      const opened = await Cmd.openChatBottom({ chat });
      if (opened !== true) return false;
      if (panel === sourcePanel) closePanel();
      return true;
    } catch (error) {
      // Preserve hidden state and avoid logging identifiers or chat contents.
      return false;
    } finally {
      openingHiddenChat = false;
      setPanelOpening(false);
      if (panel === sourcePanel && errorLabel?.isConnected) {
        errorLabel.textContent = LABEL_OPEN_ERROR;
      }
    }
  };

  // ---------- virtual list repacking ----------

  // WhatsApp's chat list is virtualized: every row is absolutely positioned
  // by an inline `transform: translateY(Npx)` whose offsets reserve a slot
  // for each chat — including hidden ones, which shows as a blank gap where
  // the hidden conversation used to be. Repack closes those gaps by
  // recomputing translateY cumulatively over the visible rows. The
  // recomputation is stateless: with no hidden rows it converges back to
  // WhatsApp's own cumulative offsets, so revealing a chat restores the
  // native layout without storing originals.
  const TRANSLATE_Y_PATTERN = /transform:\s*translateY\((-?\d+(?:\.\d+)?)px\)/;

  const repackVirtualList = (chatList) => {
    const rows = [...chatList.querySelectorAll(ROW_SELECTOR)];
    let sawPositioned = false;
    for (const row of rows) {
      if (TRANSLATE_Y_PATTERN.test(row.getAttribute('style') || '')) {
        sawPositioned = true;
        break;
      }
    }
    if (!sawPositioned) return;

    let y = null;
    for (const row of rows) {
      const match = TRANSLATE_Y_PATTERN.exec(row.getAttribute('style') || '');
      if (!match) continue;
      const original = parseFloat(match[1]);
      // Seed from the FIRST positioned row, hidden or not: the list's first
      // slot belongs to it, so hiding the top conversation must not push
      // the visible ones down.
      if (y === null) y = original;
      if (row.hasAttribute(HIDDEN_ROW_ATTRIBUTE)) continue;
      if (Math.abs(original - y) >= 1) {
        row.style.transform = `translateY(${y}px)`;
      }
      y += row.getBoundingClientRect().height;
    }
  };

  // ---------- chat list sweeping ----------

  // WhatsApp Web reuses the chat-list container to render search results.
  // While a search is active, hiding must be suspended so hidden chats stay
  // findable; the normal chat list comes back when the search is cleared.
  const searchInput = () =>
    document.querySelector(
      '#side input[aria-label], #side [contenteditable="true"][data-tab]');

  const isSearchActive = () => {
    const input = searchInput();
    if (!input) return false;
    const value = input.value ?? input.textContent ?? '';
    return String(value).trim().length > 0;
  };

  const suspendWhileSearching = () => {
    const input = searchInput();
    const active = isSearchActive();
    if (!active) {
      root.removeAttribute('data-zapzap-search-suspended');
      return false;
    }
    root.setAttribute('data-zapzap-search-suspended', '');
    return true;
  };

  const sweep = () => {
    const side = document.getElementById('side');
    if (side !== currentSide) {
      currentSide = side;
      attachSideObserver(side);
    }
    const suspended = suspendWhileSearching();
    const chatList = side?.querySelector(CHAT_LIST_SELECTOR);
    if (chatList) {
      for (const row of chatList.querySelectorAll(ROW_SELECTOR)) {
        const ids = hiddenAliases.size && !suspended ? findChatIds(row) : [];
        if (rowIsHidden(ids)) {
          row.setAttribute(HIDDEN_ROW_ATTRIBUTE, '');
        } else {
          row.removeAttribute(HIDDEN_ROW_ATTRIBUTE);
        }
      }
    }
    // Rows moved out of the chat list (e.g. reused nodes) must never stay
    // hidden outside it, so other surfaces keep showing the conversation.
    for (const row of document.querySelectorAll(`[${HIDDEN_ROW_ATTRIBUTE}]`)) {
      if (!row.isConnected || !row.closest(CHAT_LIST_SELECTOR)) {
        row.removeAttribute(HIDDEN_ROW_ATTRIBUTE);
      }
    }
    if (chatList && !suspended) repackVirtualList(chatList);
    if (bulkActive) applyBulkRowAttributes();
    syncPill();
    if (panel?.isConnected) renderPanel();
  };

  const scheduleSweep = () => {
    if (sweepScheduled) return;
    sweepScheduled = true;
    const run = () => {
      if (!sweepScheduled) return;
      sweepScheduled = null;
      sweep();
    };
    // MutationObserver callbacks are batched microtasks, so this runs right
    // after the current DOM change settles. requestAnimationFrame is not used
    // because it is throttled or paused in minimized/offscreen windows.
    queueMicrotask(run);
    setTimeout(run, 120);
  };

  const attachSideObserver = (side) => {
    sideObserver?.disconnect();
    sideObserver = null;
    if (!side) return;
    sideObserver = new MutationObserver(scheduleSweep);
    sideObserver.observe(side, {
      childList: true,
      subtree: true,
      characterData: true,
      attributes: true,
      attributeFilter: ['value'],
    });
  };

  // ---------- pill (entry point) ----------

  const themeColors = () => {
    const source = document.getElementById('side') || document.body;
    const style = getComputedStyle(source);
    return {
      background: style.backgroundColor || '#111b21',
      color: style.color || '#e9edef',
    };
  };

  const NATIVE_RAIL_ACTION = '[data-navbar-item="true"]';

  const findPillMount = () => {
    // Native navigation marks its actions independently of translated labels
    // and generated class names. The last column holds Media/Settings/Profile.
    const actions = [...document.querySelectorAll(NATIVE_RAIL_ACTION)]
      .filter((action) => !action.closest('#side, #main, [data-zapzap-component]'));
    for (const action of actions.reverse()) {
      for (let node = action.parentElement; node && node !== document.body;
           node = node.parentElement) {
        const style = getComputedStyle(node);
        if (style.display !== 'flex' || style.flexDirection !== 'column' ||
            node.querySelectorAll(NATIVE_RAIL_ACTION).length < 2) continue;
        const anchor = [...node.children].find((child) =>
          child.matches(NATIVE_RAIL_ACTION) || child.querySelector(NATIVE_RAIL_ACTION));
        if (anchor) return { parent: node, anchor };
      }
    }
    return null;
  };

  const ensurePill = () => {
    if (!pill) {
      pill = document.createElement('button');
      pill.type = 'button';
      pill.setAttribute('data-zapzap-component', 'hidden-chats-pill');
      pill.setAttribute('aria-haspopup', 'dialog');
      Object.assign(pill.style, {
        position: 'relative', display: 'none', flex: '0 0 auto',
        alignSelf: 'center', alignItems: 'center', justifyContent: 'center',
        width: '40px', height: '40px', padding: '0', margin: '0',
        border: '0', borderRadius: '50%', background: 'transparent',
        color: 'var(--icon, #8696a0)', cursor: 'pointer', fontFamily: 'inherit',
      });
      pill.innerHTML = EYE_OFF_ICON + '<span data-zapzap-hidden-total></span>';
      Object.assign(pill.querySelector('svg').style, { width: '24px', height: '24px' });
      Object.assign(pill.querySelector('[data-zapzap-hidden-total]').style, {
        position: 'absolute', top: '-2px', right: '-2px', minWidth: '16px',
        height: '16px', padding: '0 3px', boxSizing: 'border-box',
        borderRadius: '999px', display: 'flex', alignItems: 'center',
        justifyContent: 'center', fontSize: '10px', lineHeight: '1',
        background: 'var(--panel-background-deeper, #202c33)',
        color: 'var(--primary, #e9edef)', fontVariantNumeric: 'tabular-nums',
      });
      pill.addEventListener('click', togglePanel);
    }
    const mount = findPillMount();
    pillMount = mount?.parent || null;
    if (mount) {
      if (pill.parentElement !== mount.parent || pill.nextElementSibling !== mount.anchor) {
        mount.parent.insertBefore(pill, mount.anchor);
      }
    } else {
      // Wait for the native rail, without overlaying the chat list or footer.
      pill.style.display = 'none';
      if (!pill.isConnected) document.body.appendChild(pill);
    }
    return pill;
  };

  const syncPill = () => {
    const count = hiddenGroups.size;
    const current = ensurePill();
    const badge = current.querySelector('[data-zapzap-hidden-total]');
    const text = count ? String(count) : '';
    if (badge.textContent !== text) badge.textContent = text;
    current.style.display = count && pillMount ? 'inline-flex' : 'none';
    if (!count && panel?.isConnected) closePanel();
    const title = `${LABEL_PANEL_TITLE} (${count})`;
    current.title = title;
    current.setAttribute('aria-label', title);
  };

  // ---------- hidden chats panel ----------

  let panelUnreadTimer = 0;

  // Read already-loaded chat metadata, including archived/virtualized chats.
  // Counts are transient: never persist them, fetch history or mark as read.
  const refreshPanelUnread = () => {
    if (!panel?.isConnected) return;
    const counts = new Map();
    try {
      const { ChatCollection } = require('WAWebChatCollection');
      for (const model of Object.values(ChatCollection._models || {})) {
        const attrs = model.attributes || model;
        const ids = [...idsFromChatModel(model), ...idsFromChatModel(attrs)];
        const key = ids.map((id) => hiddenAliases.get(id))
          .find((candidate) => candidate !== undefined);
        if (key === undefined) continue;
        const count = attrs.unreadCount ?? model.unreadCount ?? model.__x_unreadCount;
        if (Number.isSafeInteger(count) && count >= -1) counts.set(key, count);
      }
    } catch (_) {
      // The collection can be unavailable while WhatsApp is loading.
    }
    for (const badge of panel.querySelectorAll('[data-zapzap-hidden-unread]')) {
      const count = counts.get(badge.getAttribute('data-zapzap-hidden-unread'));
      const text = count === undefined ? '—' : count === -1 ? '•' : String(count);
      if (badge.textContent !== text) badge.textContent = text;
      const label = `${LABEL_UNREAD}: ${text}`;
      badge.title = label;
      badge.setAttribute('aria-label', label);
      const active = count > 0 || count === -1;
      badge.style.background = active
        ? 'var(--unread-marker-background, #25d366)' : 'rgba(134, 150, 160, 0.18)';
      badge.style.color = active ? 'var(--unread-marker-text, #111b21)' : 'inherit';
    }
  };

  const panelButton = (label, handler) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = label;
    Object.assign(button.style, {
      border: '1px solid rgba(134, 150, 160, 0.45)',
      background: 'transparent',
      color: 'inherit',
      borderRadius: '999px',
      padding: '4px 10px',
      fontSize: '12px',
      cursor: 'pointer',
      fontFamily: 'inherit',
    });
    button.addEventListener('click', (event) => {
      event.stopPropagation();
      handler();
    });
    return button;
  };

  const renderPanel = () => {
    if (!panel) return;
    const colors = themeColors();
    panel.style.background = colors.background;
    panel.style.color = colors.color;
    const list = panel.querySelector('[data-zapzap-hidden-panel-list]');
    list.replaceChildren();
    if (!hiddenGroups.size) {
      const empty = document.createElement('div');
      empty.textContent = LABEL_PANEL_EMPTY;
      Object.assign(empty.style, { padding: '10px 4px', fontSize: '13px', opacity: '0.8' });
      list.appendChild(empty);
      return;
    }
    for (const [key, group] of hiddenGroups) {
      const id = group.ids[0];
      const meta = { name: group.name };
      const row = document.createElement('div');
      Object.assign(row.style, {
        display: 'flex',
        alignItems: 'center',
        gap: '8px',
        padding: '8px 4px',
        borderBottom: '1px solid rgba(134, 150, 160, 0.25)',
      });
      const avatar = document.createElement('span');
      avatar.textContent = (meta.name || '?').trim().charAt(0).toUpperCase() || '?';
      Object.assign(avatar.style, {
        flex: '0 0 auto',
        width: '30px',
        height: '30px',
        borderRadius: '50%',
        display: 'inline-flex',
        alignItems: 'center',
        justifyContent: 'center',
        background: 'rgba(134, 150, 160, 0.3)',
        fontSize: '14px',
      });
      const text = document.createElement('span');
      Object.assign(text.style, { flex: '1 1 auto', minWidth: '0' });
      const name = document.createElement('strong');
      name.textContent = group.name || id;
      Object.assign(name.style, {
        display: 'block',
        overflow: 'hidden',
        textOverflow: 'ellipsis',
        whiteSpace: 'nowrap',
        fontSize: '13px',
        fontWeight: '600',
      });
      const kind = document.createElement('small');
      kind.textContent = kindOfId(id) === 'g.us' ? '@g.us' : (kindOfId(id) || '');
      Object.assign(kind.style, { display: 'block', opacity: '0.6', fontSize: '11px' });
      text.append(name, kind);
      const unread = document.createElement('span');
      unread.setAttribute('data-zapzap-hidden-unread', key);
      Object.assign(unread.style, {
        flex: '0 0 auto', minWidth: '20px', height: '20px',
        padding: '0 5px', boxSizing: 'border-box', borderRadius: '999px',
        display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
        fontSize: '12px', fontWeight: '600', lineHeight: '20px',
        fontVariantNumeric: 'tabular-nums',
      });
      const open = panelButton(LABEL_OPEN, () => openHiddenChat(id));
      open.setAttribute('data-zapzap-hidden-open', '');
      open.setAttribute('aria-label', LABEL_OPEN + ': ' + (group.name || id));
      Object.assign(open.style, {
        display: 'flex', alignItems: 'center', gap: '8px',
        flex: '1 1 auto', minWidth: '0', border: '0', borderRadius: '6px',
        padding: '4px 0', textAlign: 'start',
      });
      open.replaceChildren(avatar, text, unread);
      // Only this separate action removes hidden state and unarchives.
      const reveal = panelButton(LABEL_SHOW, () => {
        if (openingHiddenChat) return;
        archiveChatEverywhere(group.ids, false);
        showChat(id);
      });
      reveal.setAttribute('data-zapzap-hidden-reveal', '');
      reveal.style.flex = '0 0 auto';
      row.append(open, reveal);
      list.appendChild(row);
    }
    refreshPanelUnread();
    setPanelOpening(openingHiddenChat);
  };

  const dismissPanelOutside = (event) => {
    if (!panel?.isConnected || panel.contains(event.target) ||
        pill?.contains(event.target)) return;
    // Let the original click reach WhatsApp normally; only dismiss our panel.
    closePanel();
  };

  const closePanel = () => {
    document.removeEventListener('pointerdown', dismissPanelOutside, true);
    document.removeEventListener('click', dismissPanelOutside, true);
    clearInterval(panelUnreadTimer);
    panelUnreadTimer = 0;
    panel?.remove();
    panel = null;
  };

  const togglePanel = () => {
    if (panel?.isConnected) {
      closePanel();
      return;
    }
    const colors = themeColors();
    panel = document.createElement('div');
    panel.setAttribute('data-zapzap-component', 'hidden-chats-panel');
    panel.setAttribute('role', 'dialog');
    panel.setAttribute('aria-label', LABEL_PANEL_TITLE);
    Object.assign(panel.style, {
      position: 'fixed',
      left: '14px',
      bottom: '56px',
      width: 'min(320px, 80vw)',
      maxHeight: '60vh',
      overflowY: 'auto',
      zIndex: '3500',
      display: 'flex',
      flexDirection: 'column',
      gap: '6px',
      padding: '12px',
      borderRadius: '12px',
      border: '1px solid rgba(134, 150, 160, 0.45)',
      boxShadow: '0 8px 28px rgba(11, 20, 26, 0.45)',
      background: colors.background,
      color: colors.color,
      fontFamily: 'inherit',
    });
    const header = document.createElement('div');
    Object.assign(header.style, {
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'space-between',
      gap: '8px',
    });
    const title = document.createElement('strong');
    title.textContent = LABEL_PANEL_TITLE;
    Object.assign(title.style, { fontSize: '14px' });
    const close = panelButton(LABEL_CLOSE, closePanel);
    header.append(title, close);
    const list = document.createElement('div');
    list.setAttribute('data-zapzap-hidden-panel-list', '');
    Object.assign(list.style, { display: 'flex', flexDirection: 'column' });
    const error = document.createElement('div');
    error.setAttribute('data-zapzap-hidden-error', '');
    error.setAttribute('role', 'status');
    Object.assign(error.style, { fontSize: '12px', opacity: '0.85' });
    panel.append(header, list, error);
    document.body.appendChild(panel);
    document.addEventListener('pointerdown', dismissPanelOutside, true);
    document.addEventListener('click', dismissPanelOutside, true);
    renderPanel();
    panelUnreadTimer = setInterval(refreshPanelUnread, 1000);
  };

  // ---------- native archive integration ----------
  //
  // "Hide chat" also archives the conversation through WhatsApp's own
  // action — `WAWebSetArchiveChatAction.setArchive` — the same code path as
  // the native "Archive chat" menu item, synchronized to every device.
  // A keep-archived engine then watches for conversations that WhatsApp
  // un-archived (an incoming message does exactly that) and re-archives
  // them, one at a time, with a human pace between actions.

  const ARCHIVE_SWEEP_INTERVAL_MS = 10_000;   // re-scan hidden chats every 10s
  const ARCHIVE_MIN_GAP_MS = 7_000;           // engine: >= 7s between actions
  const ARCHIVE_GAP_JITTER_MS = 2_000;        // random extra 0-2s
  const BULK_ARCHIVE_MIN_GAP_MS = 3_500;      // user-triggered batch: faster,
  const BULK_ARCHIVE_GAP_JITTER_MS = 1_500;   // still human-paced (3.5-5s)
  const ARCHIVE_PUMP_INTERVAL_MS = 1_000;     // queue check rate (gap paces it)

  let lastArchiveActionAt = 0;
  // Entries: { jid, ids, owner } — "keep" (engine) or "bulk" (selector).
  let archiveQueue = [];
  let archiveAttempted = 0;
  let archiveSucceeded = 0;
  let archiveEnginePaused = false;

  const enqueueArchive = (jid, ids, owner) => {
    if (!isJid(jid)) return false;
    if (archiveQueue.some((entry) => entry.jid === jid)) return false;
    archiveQueue.push({
      jid,
      ids: ids && ids.length ? [...new Set(ids.filter(isJid))] : [jid],
      owner,
    });
    return true;
  };

  const setNativeArchive = (jid, archived) => {
    try {
      const { ChatCollection } = require('WAWebChatCollection');
      const { setArchive } = require('WAWebSetArchiveChatAction');
      const models = ChatCollection._models || {};
      for (const model of Object.values(models)) {
        const attrs = model.attributes || model;
        const cid = attrs.id && (attrs.id._serialized || attrs.id);
        if (cid === jid) {
          setArchive(model, archived, false);
          return true;
        }
      }
      return false;
    } catch (error) {
      console.warn(LOG_PREFIX, 'Native archive action failed:', error);
      return false;
    }
  };

  // Archive (or un-archive) the first alias WhatsApp knows; aliases share
  // the same chat, so one hit is enough.
  const archiveChatEverywhere = (ids, archived = true) => {
    for (const id of ids) {
      if (setNativeArchive(id, archived)) return true;
    }
    return false;
  };

  // Scan the loaded chat models: any hidden group that WhatsApp itself
  // un-archived (an incoming message does it) goes back on the queue.
  const collectUnarchivedHidden = () => {
    const found = [];
    try {
      const { ChatCollection } = require('WAWebChatCollection');
      const models = ChatCollection._models || {};
      for (const model of Object.values(models)) {
        const attrs = model.attributes || model;
        const cid = attrs.id && (attrs.id._serialized || attrs.id);
        if (typeof cid !== 'string' || !isHiddenId(cid)) continue;
        if (attrs.archive !== true) {
          if (!archiveQueue.some((entry) => entry.jid === cid)) found.push(cid);
        }
      }
    } catch (error) {
      // require() unavailable (sandbox tests): engine stays idle.
    }
    for (const cid of found) {
      const key = hiddenAliases.get(cid);
      const group = key !== undefined ? hiddenGroups.get(key) : null;
      archiveQueue.push({
        jid: cid,
        ids: group ? group.ids : [cid],
        owner: 'keep',
      });
    }
    return found;
  };

  // Process the queue one conversation at a time, honoring the pacing gap.
  // A user-triggered bulk run uses the faster tier; the unattended
  // keep-archived engine keeps the conservative one.
  const pumpArchiveQueue = () => {
    if (archiveEnginePaused || !archiveQueue.length) return;
    const now = Date.now();
    const next = archiveQueue[0];
    const gap = next.owner === 'bulk'
      ? BULK_ARCHIVE_MIN_GAP_MS +
        Math.floor(Math.random() * BULK_ARCHIVE_GAP_JITTER_MS)
      : ARCHIVE_MIN_GAP_MS +
        Math.floor(Math.random() * ARCHIVE_GAP_JITTER_MS);
    const earliest = lastArchiveActionAt + gap;
    if (now < earliest) return;
    const entry = archiveQueue.shift();
    const key = hiddenAliases.get(entry.jid);
    const group = key !== undefined ? hiddenGroups.get(key) : null;
    const ids = (group && group.ids) || entry.ids || [entry.jid];
    const ok = archiveChatEverywhere(ids, true);
    archiveAttempted += 1;
    if (ok) archiveSucceeded += 1;
    lastArchiveActionAt = Date.now();
    console.log(LOG_PREFIX, ok
      ? 'archived chat'
      : 'could not archive chat (not loaded)', entry.jid);
  };

  const startKeepArchivedEngine = () => {
    // The pump ticks fast so queued batches show steady progress; the
    // pacing gap above — not the tick — limits real native actions.
    setInterval(pumpArchiveQueue, ARCHIVE_PUMP_INTERVAL_MS);
    setInterval(collectUnarchivedHidden, ARCHIVE_SWEEP_INTERVAL_MS);
  };

  // ---------- bulk archive selector ----------
  //
  // "Select chats" in the conversation context menu opens a selection mode
  // over the chat list: clicks toggle conversations instead of opening
  // them, and a bar over the list counts the selection with an
  // "Archive (N)" action. The run feeds the SAME paced queue as the
  // keep-archived engine (one setArchive action every 7-9 s, never a
  // burst — bursts drop the web session), shows paced progress and can
  // be stopped.

  let bulkActive = false;
  const bulkSelected = new Map(); // jid -> { ids, name, kind }
  let bulkBar = null;
  let bulkRunning = false;
  let bulkRunTotal = 0;
  let bulkRunStartAttempted = 0;
  let bulkRunStartSucceeded = 0;
  let bulkPollTimer = 0;
  let bulkBarTimer = 0;
  let bulkRepositionTimer = 0;

  const selectedCountText = (count) =>
    count === 1 ? LABEL_SELECTED_ONE : LABEL_SELECTED_MANY.replace('%1', count);

  const applyBulkRowAttributes = () => {
    const chatList = document.getElementById('side')
      ?.querySelector(CHAT_LIST_SELECTOR) || null;
    const selectedIds = new Set();
    for (const group of bulkSelected.values()) {
      for (const id of group.ids) selectedIds.add(id);
    }
    if (chatList) {
      for (const row of chatList.querySelectorAll(ROW_SELECTOR)) {
        const ids = selectedIds.size ? findChatIds(row) : [];
        if (ids.some((id) => selectedIds.has(id))) {
          row.setAttribute(BULK_ROW_ATTRIBUTE, '');
        } else {
          row.removeAttribute(BULK_ROW_ATTRIBUTE);
        }
      }
    }
    // Rows that left the list (recycled or archived) lose the marker, and
    // a closed mode never leaves stale markers behind.
    for (const row of document.querySelectorAll(`[${BULK_ROW_ATTRIBUTE}]`)) {
      if (!selectedIds.size || !row.isConnected ||
          (chatList && !chatList.contains(row))) {
        row.removeAttribute(BULK_ROW_ATTRIBUTE);
      }
    }
  };

  const bulkPrimaryButton = (label) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = label;
    Object.assign(button.style, {
      border: '0', borderRadius: '999px', padding: '0 18px',
      height: '34px', fontSize: '14px', fontWeight: '600',
      cursor: 'pointer', flex: '0 0 auto', whiteSpace: 'nowrap',
      fontFamily: 'inherit', background: '#00a884', color: '#ffffff',
    });
    return button;
  };

  // Native-style quiet text action (Cancel/Stop): no border, muted color.
  const bulkTextButton = (label, onClick, color) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = label;
    Object.assign(button.style, {
      border: '0', background: 'transparent', padding: '0 14px',
      height: '34px', fontSize: '14px', fontWeight: '500',
      cursor: 'pointer', flex: '0 0 auto', whiteSpace: 'nowrap',
      fontFamily: 'inherit', color: color || 'rgba(233, 237, 239, 0.6)',
    });
    button.addEventListener('click', onClick);
    return button;
  };

  // Circular ✕ with the native rail hover overlay, used to leave the mode.
  const bulkCloseButton = () => {
    const button = document.createElement('button');
    button.type = 'button';
    button.setAttribute('aria-label', LABEL_CANCEL);
    button.textContent = '✕';
    Object.assign(button.style, {
      border: '0', background: 'transparent', width: '34px',
      height: '34px', borderRadius: '50%', cursor: 'pointer',
      flex: '0 0 auto', fontSize: '17px', lineHeight: '34px',
      padding: '0', fontFamily: 'inherit', color: 'inherit',
      position: 'relative', overflow: 'hidden',
    });
    const overlay = document.createElement('span');
    Object.assign(overlay.style, {
      position: 'absolute', inset: '0', borderRadius: '50%',
      background: 'transparent', transition: 'background 150ms ' +
        'cubic-bezier(0.31, 0.94, 0.34, 1)', pointerEvents: 'none',
    });
    button.appendChild(overlay);
    button.addEventListener('mouseenter', () => {
      overlay.style.background =
        'rgba(var(--WDS-surface-highlight-RGB, 134, 150, 160), 0.1)';
    });
    button.addEventListener('mouseleave', () => {
      overlay.style.background = 'transparent';
    });
    button.addEventListener('click', () => { exitBulkMode(true); });
    return button;
  };

  const positionBulkBar = () => {
    if (!bulkBar?.isConnected) return;
    const side = document.getElementById('side');
    if (!side) return;
    const rect = side.getBoundingClientRect();
    if (rect.width <= 0) return;
    // Full-width action strip over the chat-list header (search + filters),
    // exactly as tall as the zone it replaces.
    let height = 60;
    const chatList = side.querySelector(CHAT_LIST_SELECTOR);
    if (chatList) {
      const listTop = chatList.getBoundingClientRect().top;
      if (listTop > rect.top) height = Math.min(listTop - rect.top, 220);
    }
    Object.assign(bulkBar.style, {
      left: `${Math.round(rect.left)}px`,
      top: `${Math.round(rect.top)}px`,
      width: `${Math.round(rect.width)}px`,
      height: `${Math.round(height)}px`,
    });
  };

  // Header-replacement tone: WhatsApp's chat-list header is one step above
  // the list background in both themes, which keeps the strip legible.
  const bulkHeaderColors = (base) => {
    const m = /rgba?\((\d+),\s*(\d+),\s*(\d+)/.exec(base.background || '');
    const lum = m ? 0.299 * m[1] + 0.587 * m[2] + 0.114 * m[3] : 30;
    const dark = lum < 128;
    return {
      background: dark ? '#202c33' : '#f0f2f5',
      color: dark ? '#e9edef' : '#111b21',
    };
  };

  const renderBulkBar = () => {
    if (!bulkBar) return;
    const colors = bulkHeaderColors(themeColors());
    bulkBar.style.background = colors.background;
    bulkBar.style.color = colors.color;
    bulkBar.replaceChildren();
    const text = document.createElement('span');
    text.setAttribute('data-zapzap-bulk-count', '');
    Object.assign(text.style, {
      flex: '1 1 auto', fontSize: '15px', whiteSpace: 'nowrap',
      overflow: 'hidden', textOverflow: 'ellipsis',
    });
    if (bulkRunning) {
      const done = Math.max(0, Math.min(
        archiveAttempted - bulkRunStartAttempted, bulkRunTotal));
      if (done >= bulkRunTotal) {
        finishBulkArchiveRun();
        return;
      }
      text.textContent = LABEL_ARCHIVING
        .replace('{done}', String(done))
        .replace('{total}', String(bulkRunTotal));
      bulkBar.append(bulkCloseSpacer(), text,
        bulkTextButton(LABEL_STOP, stopBulkArchiveRun, '#f15c6d'));
      positionBulkBar();
      return;
    }
    const count = bulkSelected.size;
    text.textContent = selectedCountText(count);
    const archive = bulkPrimaryButton(`${LABEL_ARCHIVE} (${count})`);
    archive.setAttribute('data-zapzap-bulk-archive', '');
    archive.disabled = !count;
    if (!count) archive.style.opacity = '0.55';
    archive.addEventListener('click', () => { startBulkArchiveRun(); });
    bulkBar.append(bulkCloseButton(), text, archive,
      bulkTextButton(LABEL_CANCEL, () => { exitBulkMode(true); }));
    positionBulkBar();
  };

  // Placeholder that keeps the count aligned with the ✕ column while the
  // run is in progress (no exit button then — Stop is the way out).
  const bulkCloseSpacer = () => {
    const spacer = document.createElement('span');
    Object.assign(spacer.style, {
      width: '34px', height: '34px', flex: '0 0 auto',
    });
    return spacer;
  };

  const ensureBulkBar = () => {
    if (!bulkBar) {
      bulkBar = document.createElement('div');
      bulkBar.setAttribute('data-zapzap-component', 'bulk-archive-bar');
      bulkBar.setAttribute('role', 'toolbar');
      bulkBar.setAttribute('aria-label', LABEL_SELECT_MENU);
      Object.assign(bulkBar.style, {
        position: 'fixed', zIndex: '3500', display: 'flex',
        alignItems: 'center', gap: '8px', padding: '0 16px',
        boxSizing: 'border-box', fontFamily: 'inherit',
        borderBottom: '1px solid rgba(134, 150, 160, 0.2)',
      });
      document.body.appendChild(bulkBar);
      if (!bulkRepositionTimer) {
        // WhatsApp relayouts (panel mounts, resizing) move #side; keep the
        // bar anchored to it without listening to every mutation.
        bulkRepositionTimer = setInterval(positionBulkBar, 1000);
      }
    } else if (!bulkBar.isConnected) {
      document.body.appendChild(bulkBar);
    }
    renderBulkBar();
    return bulkBar;
  };

  const enterBulkMode = (ids, name = '', kind = '') => {
    if (bulkActive) return true;
    const valid = [...new Set((ids || []).filter(isJid))];
    if (!valid.length || !document.getElementById('side')) return false;
    bulkActive = true;
    bulkSelected.clear();
    bulkSelected.set(valid[0], {
      ids: valid,
      name: String(name || ''),
      kind: String(kind || kindOfId(valid[0])),
    });
    root.setAttribute('data-zapzap-bulk-selecting', '');
    ensureBulkBar();
    applyBulkRowAttributes();
    console.log(LOG_PREFIX, 'bulk selection started');
    return true;
  };

  const exitBulkMode = (removeBar = true) => {
    if (!bulkActive && !bulkBar) return false;
    bulkActive = false;
    bulkSelected.clear();
    root.removeAttribute('data-zapzap-bulk-selecting');
    applyBulkRowAttributes();
    if (removeBar) {
      clearInterval(bulkRepositionTimer);
      bulkRepositionTimer = 0;
      clearTimeout(bulkBarTimer);
      bulkBarTimer = 0;
      document.querySelector(BULK_BAR_SELECTOR)?.remove();
      bulkBar = null;
    }
    return true;
  };

  const toggleBulkRow = (ids, name, kind) => {
    const known = ids.find((id) => bulkSelected.has(id));
    if (known !== undefined) {
      bulkSelected.delete(known);
    } else {
      bulkSelected.set(ids[0], { ids, name, kind });
    }
    applyBulkRowAttributes();
    renderBulkBar();
  };

  const startBulkArchiveRun = () => {
    if (bulkRunning || !bulkActive || !bulkSelected.size) return 0;
    bulkRunTotal = bulkSelected.size;
    bulkRunStartAttempted = archiveAttempted;
    bulkRunStartSucceeded = archiveSucceeded;
    let queued = 0;
    for (const [jid, group] of [...bulkSelected]) {
      if (enqueueArchive(jid, group.ids, 'bulk')) queued += 1;
    }
    // Leave selection mode but keep the bar as the progress surface.
    bulkActive = false;
    bulkSelected.clear();
    root.removeAttribute('data-zapzap-bulk-selecting');
    applyBulkRowAttributes();
    bulkRunning = true;
    renderBulkBar();
    clearInterval(bulkPollTimer);
    bulkPollTimer = setInterval(renderBulkBar, 500);
    console.log(LOG_PREFIX, 'bulk archive run queued:', queued);
    return queued;
  };

  const finishBulkArchiveRun = () => {
    clearInterval(bulkPollTimer);
    bulkPollTimer = 0;
    bulkRunning = false;
    const ok = archiveSucceeded - bulkRunStartSucceeded;
    if (bulkBar) {
      const colors = bulkHeaderColors(themeColors());
      bulkBar.style.background = colors.background;
      bulkBar.style.color = colors.color;
      bulkBar.replaceChildren();
      const done = document.createElement('span');
      done.setAttribute('data-zapzap-bulk-done', '');
      Object.assign(done.style, { flex: '1 1 auto', fontSize: '13px' });
      // Count conversations actually archived, not attempts.
      done.textContent = LABEL_ARCHIVE_DONE.replace('{count}', String(ok));
      bulkBar.appendChild(done);
      positionBulkBar();
    }
    clearTimeout(bulkBarTimer);
    bulkBarTimer = setTimeout(() => {
      clearInterval(bulkRepositionTimer);
      bulkRepositionTimer = 0;
      document.querySelector(BULK_BAR_SELECTOR)?.remove();
      bulkBar = null;
    }, 3000);
  };

  const stopBulkArchiveRun = () => {
    const before = archiveQueue.length;
    archiveQueue = archiveQueue.filter((entry) => entry.owner !== 'bulk');
    const removed = before - archiveQueue.length;
    console.log(LOG_PREFIX,
      'bulk archive stopped;', removed, 'pending items dropped');
    if (bulkRunning) finishBulkArchiveRun();
    return removed;
  };

  // ---------- context menu integration ----------

  const closeNativeMenu = (menu) => {
    const pressEscape = () => {
      for (const type of ['keydown', 'keyup']) {
        document.dispatchEvent(new KeyboardEvent(type, {
          key: 'Escape',
          code: 'Escape',
          bubbles: true,
          cancelable: true,
        }));
      }
    };
    pressEscape();
    setTimeout(() => {
      if (!menu.isConnected) return;
      document.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true }));
      setTimeout(() => {
        if (menu.isConnected) menu.remove();
      }, 250);
    }, 250);
  };

  const setClonedLabel = (item, label) => {
    const textElements = [...item.querySelectorAll('*')].filter((element) =>
      [...element.childNodes].some((node) =>
        node.nodeType === Node.TEXT_NODE && node.textContent.trim()));
    const target = textElements[textElements.length - 1] || item;
    target.textContent = label;
    if (item.getAttribute('aria-label') !== null) {
      item.setAttribute('aria-label', label);
    }
    if (item.getAttribute('title') !== null) {
      item.setAttribute('title', label);
    }
  };

  const buildFallbackMenuItem = (menu) => {
    const item = document.createElement('li');
    item.setAttribute('role', 'none');
    const button = document.createElement('div');
    button.setAttribute('role', 'button');
    button.setAttribute('tabindex', '0');
    Object.assign(button.style, {
      padding: '10px 18px',
      fontSize: '14px',
      cursor: 'pointer',
      userSelect: 'none',
    });
    item.appendChild(button);
    if (menu.tagName === 'UL') menu.appendChild(item);
    else menu.appendChild(item);
    return item;
  };

  const attachItemActivation = (item, activate) => {
    item.addEventListener('click', activate);
    item.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' || event.key === ' ') activate(event);
    });
  };

  const buildMenuItem = (menu, template, label, attribute, component) => {
    let item;
    if (template) {
      item = template.cloneNode(true);
      item.removeAttribute('id');
      item.querySelectorAll('[id]').forEach((node) => node.removeAttribute('id'));
      item.querySelectorAll('svg').forEach((node) => node.remove());
    } else {
      item = buildFallbackMenuItem(menu);
    }
    setClonedLabel(item, label);
    item.setAttribute(attribute, '');
    item.setAttribute('data-zapzap-component', component);
    return item;
  };

  const injectMenuItem = () => {
    if (!pendingMenuChat) return false;
    const menus = [...document.querySelectorAll('[role="menu"]')]
      .filter((menu) => menu.isConnected &&
        !menu.querySelector(`[${MENU_ITEM_ATTRIBUTE}]`) &&
        !menu.querySelector(`[${BULK_MENU_ITEM_ATTRIBUTE}]`))
      .filter((menu) => menu.getBoundingClientRect().height > 0);
    if (!menus.length) return false;

    let menu = menus[menus.length - 1];
    if (pendingMenuPoint) {
      const near = menus.filter((candidate) => {
        const rect = candidate.getBoundingClientRect();
        const dx = pendingMenuPoint.x - (rect.left + rect.width / 2);
        const dy = pendingMenuPoint.y - (rect.top + rect.height / 2);
        return Math.hypot(dx, dy) < 400;
      });
      if (near.length) menu = near[near.length - 1];
    }

    const items = [...menu.querySelectorAll('li, [role="menuitem"], [role="button"]')]
      .filter((element) => element.closest('[role="menu"]') === menu)
      .filter((element) => element.getBoundingClientRect().height > 0)
      .filter((element) =>
        element.getAttribute('aria-disabled') !== 'true' && !element.disabled);
    const action = items[items.length - 1];
    // Clone the whole native row, not a button nested inside its last li.
    const template = action?.closest('li') || action;

    // Capture the chat at injection time: pendingMenuChat is cleared once
    // the injection succeeds, which happens long before the user clicks.
    const chat = pendingMenuChat;

    // "Select chats" (bulk archive) sits right before "Hide chat", which
    // stays the last item of the native menu.
    const selectItem = buildMenuItem(
      menu, template, LABEL_SELECT_MENU,
      BULK_MENU_ITEM_ATTRIBUTE, 'bulk-archive-menu-item');
    attachItemActivation(selectItem, (event) => {
      event?.preventDefault?.();
      event?.stopPropagation?.();
      // Close the menu BEFORE entering the mode: closeNativeMenu dispatches
      // a synthetic Escape that would immediately leave selection mode.
      closeNativeMenu(menu);
      if (chat) enterBulkMode(chat.ids, chat.name, chat.kind);
    });

    const hideItem = buildMenuItem(
      menu, template, LABEL_HIDE,
      MENU_ITEM_ATTRIBUTE, 'hidden-chats-menu-item');
    attachItemActivation(hideItem, (event) => {
      event?.preventDefault?.();
      event?.stopPropagation?.();
      if (chat) {
        hideChat(chat.ids, chat);
        // Hide everywhere through WhatsApp's own archive action; the
        // keep-archived engine re-archives it if a new message pops it out.
        const ok = archiveChatEverywhere(chat.ids, true);
        if (ok) lastArchiveActionAt = Date.now();
      }
      closeNativeMenu(menu);
    });

    (template?.parentElement || menu).append(selectItem, hideItem);
    return true;
  };

  const scheduleMenuInjection = () => {
    clearTimeout(menuInjectionTimer);
    let attempts = 0;
    const attempt = () => {
      if (!pendingMenuChat) return;
      if (injectMenuItem()) {
        pendingMenuChat = null;
        return;
      }
      attempts += 1;
      if (attempts < 20) {
        menuInjectionTimer = setTimeout(attempt, 100);
      }
    };
    menuInjectionTimer = setTimeout(attempt, 40);
  };

  document.addEventListener('contextmenu', (event) => {
    pendingMenuChat = null;
    const target = event.target;
    if (!target?.closest) return;
    const chatList = document.querySelector('#side ' + CHAT_LIST_SELECTOR);
    if (!chatList) return;
    const row = target.closest(ROW_SELECTOR);
    if (!row || !chatList.contains(row)) return;
    const ids = findChatIds(row);
    if (!ids.length || rowIsHidden(ids)) return;
    pendingMenuChat = {
      ids,
      name: rowDisplayName(row),
      kind: kindOfId(ids[0]),
    };
    pendingMenuPoint = { x: event.clientX, y: event.clientY };
    scheduleMenuInjection();
  }, true);

  // ---------- bootstrap ----------

  // Event delegation: WhatsApp replaces the search input when panels mount,
  // so a listener bound to one element would go stale. Listening on the
  // document keeps every current and future search field covered.
  const onAnySearchInput = (event) => {
    const target = event.target;
    if (!(target instanceof Element)) return;
    if (!target.matches('input[aria-label], [contenteditable="true"][data-tab]')) {
      return;
    }
    if (target.closest('#side')) scheduleSweep();
  };

  // ---------- bulk selection event interception ----------
  //
  // While selecting, clicks on chat-list rows toggle the selection instead
  // of opening the conversation. Capture listeners on the document fire
  // before React's delegated root listeners, so stopping propagation there
  // keeps WhatsApp's handlers out for that event.
  const bulkRowFromEvent = (event) => {
    if (!bulkActive) return null;
    const target = event.target;
    if (!(target instanceof Element)) return null;
    if (target.closest(BULK_BAR_SELECTOR)) return null;
    const chatList = document.getElementById('side')
      ?.querySelector(CHAT_LIST_SELECTOR);
    if (!chatList) return null;
    const row = target.closest(ROW_SELECTOR);
    if (!row || !chatList.contains(row)) return null;
    return row;
  };

  for (const type of ['pointerdown', 'mousedown']) {
    document.addEventListener(type, (event) => {
      if (bulkRowFromEvent(event)) event.stopPropagation();
    }, true);
  }

  document.addEventListener('click', (event) => {
    const row = bulkRowFromEvent(event);
    if (!row) return;
    event.preventDefault();
    event.stopPropagation();
    const ids = findChatIds(row);
    if (!ids.length) return;
    toggleBulkRow(ids, rowDisplayName(row), kindOfId(ids[0]));
  }, true);

  document.addEventListener('keydown', (event) => {
    if (!bulkActive || bulkRunning) return;
    if (event.key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      exitBulkMode(true);
      return;
    }
    // Keyboard activation must not open the conversation either.
    if ((event.key === 'Enter' || event.key === ' ') && bulkRowFromEvent(event)) {
      event.preventDefault();
      event.stopPropagation();
    }
  }, true);

  window.addEventListener('resize', positionBulkBar);

  // Menus are portaled outside #side; retry the item injection whenever a
  // fresh container appears anywhere in the body.
  const menuObserver = new MutationObserver(() => {
    if (pendingMenuChat) injectMenuItemNow();
    clampOpenMenus();
    scheduleClampRetries();
  });

  // Menus mount before the layout settles (and the viewport can change
  // while one is open), so a single clamp pass can act on stale geometry.
  // Re-clamp on a few trailing ticks — cheap and idempotent — and whenever
  // the window is resized with a menu open.
  let clampRetryTimers = new Set();
  const scheduleClampRetries = () => {
    for (const delay of [50, 150, 400]) {
      const timer = setTimeout(() => {
        clampRetryTimers.delete(timer);
        clampOpenMenus();
      }, delay);
      clampRetryTimers.add(timer);
    }
  };

  const injectMenuItemNow = () => {
    if (!pendingMenuChat) return;
    if (injectMenuItem()) pendingMenuChat = null;
  };

  // WhatsApp anchors its context menu at the click point; rows near the
  // bottom produce menus whose tail (and sometimes most of the body) sits
  // beyond the window edge, unreachable. After any menu mounts (and again
  // whenever submenus re-render), slide it so it stays inside the viewport.
  // A menu TALLER than the viewport (ours grew by two items) can never fit
  // by sliding alone: cap it at the window height with internal scrolling
  // — scrollbar hidden, so the old flashing-scrollbar problem stays gone —
  // and pin its top edge inside the window.
  const clampOpenMenus = () => {
    for (const menu of document.querySelectorAll('[role="menu"]')) {
      const rect = menu.getBoundingClientRect();
      if (rect.height === 0) continue;
      const margin = 8;
      const viewportH = window.innerHeight;
      const current = menu.style.transform || '';
      const hasTranslate = /translateY\((-?[\d.]+)px\)/.exec(current);
      const base = hasTranslate ? parseFloat(hasTranslate[1]) : 0;
      let shift = 0;
      const fitsViewport = rect.height < viewportH - 2 * margin;
      if (fitsViewport) {
        if (menu.style.maxHeight || menu.style.overflowY) {
          menu.style.maxHeight = '';
          menu.style.overflowY = '';
        }
        if (menu.hasAttribute('data-zapzap-menu-clamped')) {
          menu.removeAttribute('data-zapzap-menu-clamped');
        }
        const overflowBottom = rect.bottom - (viewportH - margin);
        const overflowTop = margin - rect.top;
        if (overflowBottom > 0 && overflowTop <= 0) shift = -overflowBottom;
        else if (overflowTop > 0) shift = overflowTop;
      } else {
        const maxH = Math.max(120, viewportH - 2 * margin);
        const desiredMax = `${maxH}px`;
        if (menu.style.maxHeight !== desiredMax) {
          menu.style.maxHeight = desiredMax;
        }
        if (menu.style.overflowY !== 'auto') menu.style.overflowY = 'auto';
        if (!menu.hasAttribute('data-zapzap-menu-clamped')) {
          menu.setAttribute('data-zapzap-menu-clamped', '');
        }
        shift = margin - rect.top;
      }
      if (shift) {
        menu.style.transform =
          `translateY(${base + shift}px)` +
          current.replace(/translateY\(-?[\d.]+px\)/, '');
      }
    }
  };
  window.addEventListener('resize', clampOpenMenus);

  const start = () => {
    const stylesheet = new CSSStyleSheet();
    stylesheet.replaceSync(`
      [${HIDDEN_ROW_ATTRIBUTE}] { display: none !important; }
      /* Match the native rail: circular hover overlay and 150 ms press scale. */
      [data-zapzap-component="hidden-chats-pill"] {
        transition: transform 150ms cubic-bezier(0.31, 0.94, 0.34, 1);
      }
      [data-zapzap-component="hidden-chats-pill"]:hover::after {
        content: '';
        position: absolute;
        inset: 0;
        border-radius: inherit;
        background-color: rgba(var(--WDS-surface-highlight-RGB, 255, 255, 255), 0.1);
        pointer-events: none;
      }
      [data-zapzap-component="hidden-chats-pill"]:active {
        transform: scale(0.92);
      }
      /* Bulk archive selection mode: highlight, check marker and pointer.
         WhatsApp's new UI renders each row as a card with its own
         background that paints over z-auto pseudos, so both markers need
         an explicit z-index to stay on top. The check sits centered on the
         avatar column; the tint covers the rounded card. */
      [data-zapzap-bulk-selecting] [data-testid="chat-list"] [role="row"] {
        cursor: pointer;
      }
      [data-zapzap-bulk-selected]::after {
        content: '';
        position: absolute;
        inset: 1px;
        border-radius: 12px;
        background:
          rgba(var(--WDS-surface-highlight-RGB, 134, 150, 160), 0.25);
        pointer-events: none;
        z-index: 100;
      }
      [data-zapzap-bulk-selected]::before {
        content: '✓';
        position: absolute;
        left: 20px;
        top: 50%;
        transform: translateY(-50%);
        width: 34px;
        height: 34px;
        border-radius: 50%;
        background: #00a884;
        box-shadow: 0 0 0 2.5px rgba(11, 20, 26, 0.55);
        color: #ffffff;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 16px;
        font-weight: 700;
        pointer-events: none;
        z-index: 101;
      }
      /* Clamped menus scroll internally without a visible scrollbar. */
      [role="menu"][data-zapzap-menu-clamped] { scrollbar-width: none; }
      [role="menu"][data-zapzap-menu-clamped]::-webkit-scrollbar {
        display: none;
        width: 0;
      }
      /* WhatsApp context menus render at the click point and can overflow
         the window when the row sits near the bottom, hiding the last
         items (including ours). Clamp the menu to the viewport and let it
         scroll so every item stays reachable — with the scrollbar hidden
         so it does not flash while the clamp settles. */
      [role="menu"] {
        max-height: calc(100vh - 24px) !important;
        overflow-y: auto !important;
        overflow-x: hidden !important;
        scrollbar-width: none !important;
      }
      [role="menu"]::-webkit-scrollbar {
        display: none !important;
      }
    `);
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, stylesheet];

    bodyObserver = new MutationObserver((records) => {
      const railChanged = records.some((record) => record.target === pillMount ||
        [...record.addedNodes, ...record.removedNodes].some((node) =>
          node instanceof Element &&
          (node.matches(NATIVE_RAIL_ACTION) || node.querySelector(NATIVE_RAIL_ACTION))));
      if (document.getElementById('side') !== currentSide ||
          !pill?.isConnected || (pillMount && !pillMount.isConnected) || railChanged) scheduleSweep();
    });
    bodyObserver.observe(document.body, { childList: true, subtree: true });
    menuObserver.observe(document.body, { childList: true, subtree: true });

    document.addEventListener('input', onAnySearchInput, true);

    sweep();
    startKeepArchivedEngine();
    console.log(LOG_PREFIX, 'controller ready.');
  };

  loadState();
  if (document.body) start();
  else document.addEventListener('DOMContentLoaded', start, { once: true });

  // Public controller, also used by regression tests.
  window._zapZapHiddenChats = {
    hide(id, name = '', kind = '') {
      hideChat([id], { name, kind: kind || kindOfId(id || '') });
      return window._zapZapHiddenChats.isHidden(id);
    },
    hideIds(ids, name = '', kind = '') {
      hideChat(ids, {
        name,
        kind: kind || kindOfId((ids && ids[0]) || ''),
      });
      return ids.some((id) => window._zapZapHiddenChats.isHidden(id));
    },
    show(id) {
      showChat(id);
      return !window._zapZapHiddenChats.isHidden(id);
    },
    open(id) {
      return openHiddenChat(id);
    },
    list() {
      const out = [];
      for (const group of hiddenGroups.values()) out.push(...group.ids);
      return out;
    },
    isHidden(id) {
      return isHiddenId(id);
    },
    openPanel() {
      if (!panel?.isConnected) togglePanel();
      return Boolean(panel?.isConnected);
    },
    beginSelection(ids, name = '', kind = '') {
      return enterBulkMode(Array.isArray(ids) ? ids : [ids], name, kind);
    },
    endSelection() {
      return exitBulkMode(true);
    },
    isSelecting() {
      return bulkActive;
    },
    selection() {
      return [...bulkSelected.keys()];
    },
    queueSelectedForArchive() {
      return startBulkArchiveRun();
    },
    stopArchiveQueue() {
      return stopBulkArchiveRun();
    },
    archiveQueueState() {
      return {
        pending: archiveQueue.length,
        attempted: archiveAttempted,
        succeeded: archiveSucceeded,
      };
    },
    setArchiveEnginePaused(paused) {
      archiveEnginePaused = Boolean(paused);
    },
    version: 2,
  };
})();