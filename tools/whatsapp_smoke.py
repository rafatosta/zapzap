#!/usr/bin/env python3
"""Check the real WhatsApp Web DOM against the hooks ZapZap's scripts use.

Manual smoke test, outside the unittest suite: it needs a display, internet
and a logged-in WhatsApp account. It opens WhatsApp Web in a QtWebEngine
window, injects ZapZap's theme controller and native navigation controller
and reports which selectors, modules, navigation buttons and page conventions
still exist. The probe only counts elements and reads
booleans; it never returns message text, names or numbers.

Run it in the Flatpak runtime (see ``docs/whatsapp-boundary.md``)::

    flatpak run --filesystem="$PWD" --command=python3 \\
        --env=PYTHONPATH="$PWD" com.rtosta.zapzap tools/whatsapp_smoke.py

With ``--actions`` it then runs reversible interactions (switch the theme,
open native destinations and return to Chats, open and close the search),
each restoring the page; it never types, sends messages or reads page text.

Exit status: 0 when every required check and action passes, 1 when one
fails, 2 when the page never reached the logged-in chat list.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import sys
from typing import Mapping

ALWAYS = "always"
CHAT = "chat"
UNREAD = "unread"
OPTIONAL = "optional"

OK = "OK"
FAIL = "FAIL"
WARN = "WARN"
SKIP = "SKIP"

SMOKE_PROFILE_NAME = "zapzap-smoke"

# Same IDs as zapzap.features.browser.whatsapp.commands; repeated here so the
# module imports without PyQt (tests check that both lists agree).
NATIVE_DESTINATIONS = (
    "chats", "calls", "status", "communities", "channels",
    "meta_ai", "media", "settings", "profile",
)
OPTIONAL_NATIVE_DESTINATIONS = ("meta_ai", "media")
NATIVE_NAVIGATION_USER = "native_navigation.js (single-column sidebar)"


@dataclass(frozen=True)
class Check:
    """One dependency of ZapZap on the WhatsApp Web page."""

    key: str
    label: str
    used_by: str
    scope: str = ALWAYS


CHECKS = (
    Check("app_root", "#app", "page load"),
    Check("side", "#side (chat list column)",
          "resizable_chat_list.js, theme_controller.js"),
    Check("chatlist_header", 'header[data-testid="chatlist-header"]',
          "accounts/domain/profile_sync.py"),
    Check("chatlist_avatar", "account photo inside chatlist-header",
          "accounts/domain/profile_sync.py", OPTIONAL),
    Check("chat_rows", '#side [role="row"] or [role="listitem"]',
          "resizable_chat_list.js"),
    Check("row_title", 'row span[title] or [data-testid="cell-frame-title"]',
          "resizable_chat_list.js"),
    Check("cell_frame_container", '[data-testid="cell-frame-container"]',
          "resizable_chat_list.js"),
    Check("chat_list_filters", '[data-testid="chat-list-filters"]',
          "resizable_chat_list.js", OPTIONAL),
    Check("title_format", 'document.title is "WhatsApp" or "(N) WhatsApp"',
          "WebView._on_title_changed (unread counter)"),
    Check("unread_badge", '[data-testid="icon-unread-count"] or numeric span[aria-label]',
          "resizable_chat_list.js", UNREAD),
    Check("require", "global require()", "theme_controller.js"),
    Check("prefs_module", 'require("WAWebUserPrefsGeneral") theme functions',
          "theme_controller.js"),
    Check("settings_fbt_module", 'require("WAWebSettingsFBT").themeTitle',
          "theme_controller.js"),
    Check("theme_controller_ready", "theme controller found ThemeContext and applied the theme",
          "theme_controller.js"),
    Check("native_nav_rail", "WhatsApp navigation column on the left",
          NATIVE_NAVIGATION_USER),
    *(
        Check(f"native_nav_{destination}",
              f'navigation button "{destination}" (data-icon)',
              NATIVE_NAVIGATION_USER,
              OPTIONAL if destination in OPTIONAL_NATIVE_DESTINATIONS else ALWAYS)
        for destination in NATIVE_DESTINATIONS
    ),
    Check("native_nav_no_unknown", "no unrecognised button in the navigation column",
          NATIVE_NAVIGATION_USER),
    Check("main", "#main (open conversation)",
          "clipboard_image.py, resizable_chat_list.js", CHAT),
    Check("composer", '#main footer [contenteditable="true"]',
          "web_view.py (plain-text paste), ctrl_arrow_visual_navigation_fix.js", CHAT),
    Check("composer_lexical", "composer has data-lexical-editor",
          "web_view.py (plain-text paste)", CHAT),
    Check("msg_container", '#main [data-id] or [data-testid="msg-container"]',
          "pdf_click_controller.js", CHAT),
)

# Every value is a count or a boolean: never text from the page.
PROBE_SCRIPT = r"""
(() => {
  const count = (selector, root = document) => {
    try { return root ? root.querySelectorAll(selector).length : 0; }
    catch (_) { return 0; }
  };
  const side = document.getElementById('side');
  const main = document.getElementById('main');
  const header = document.querySelector('header[data-testid="chatlist-header"]');
  const rows = side ? [...side.querySelectorAll('[role="row"], [role="listitem"]')] : [];
  const titleMatch = /^(?:\((\d+)\)\s*)?WhatsApp\b/.exec(document.title || '');
  const requireModule = (name, functions) => {
    try {
      const module = require(name);
      return !!module && functions.every((fn) => typeof module[fn] === 'function');
    } catch (_) { return false; }
  };
  const composer = main
    ? main.querySelector('footer [contenteditable="true"]') ||
      main.querySelector('[contenteditable="true"][role="textbox"]')
    : null;
  const controller = window._zapZapWAWebThemeController;
  const navigation = window._zapZapNativeNavigation;
  let nav = null;
  try {
    nav = navigation && typeof navigation.probe === 'function' ? navigation.probe() : null;
  } catch (_) { nav = null; }
  const navFound = (id) => !!nav && Array.isArray(nav.found) && nav.found.includes(id);
  const unreadBadges = side
    ? count('[data-testid="icon-unread-count"]', side) +
      [...side.querySelectorAll('span[aria-label]')]
        .filter((node) => /^\d+$/.test((node.textContent || '').trim())).length
    : 0;
  return {
    landing: !side && count('canvas, [data-ref]') > 0,
    chat_open: !!main,
    title_unread: titleMatch && titleMatch[1] ? Number(titleMatch[1]) : 0,
    values: {
      app_root: count('#app'),
      side: !!side,
      chatlist_header: !!header,
      chatlist_avatar: header
        ? [...header.querySelectorAll('img')].some(
            (img) => (img.currentSrc || img.src || '').startsWith('http'))
        : false,
      chat_rows: rows.length,
      row_title: rows.filter((row) =>
        row.querySelector('span[title], [data-testid="cell-frame-title"]')).length,
      cell_frame_container: count('[data-testid="cell-frame-container"]'),
      chat_list_filters: count('[data-testid="chat-list-filters"]'),
      title_format: !!titleMatch,
      unread_badge: unreadBadges,
      require: typeof require === 'function',
      prefs_module: requireModule('WAWebUserPrefsGeneral',
        ['getTheme', 'setTheme', 'getSystemThemeMode', 'setSystemThemeMode']),
      settings_fbt_module: requireModule('WAWebSettingsFBT', ['themeTitle']),
      theme_controller_ready: !!controller &&
        typeof controller.is_ready === 'function' && controller.is_ready() &&
        !controller.has_failed(),
      theme_controller_failed: !!controller &&
        typeof controller.has_failed === 'function' && controller.has_failed(),
      native_nav_rail: !!nav && nav.rail === true,
      __NATIVE_DESTINATION_VALUES__
      native_nav_no_unknown: !!nav && nav.rail === true && nav.unknown === 0,
      main: !!main,
      composer: !!composer,
      composer_lexical: !!composer && composer.hasAttribute('data-lexical-editor'),
      msg_container: main ? count('[data-id], [data-testid="msg-container"]', main) : 0,
    },
  };
})()
""".replace(
    "__NATIVE_DESTINATION_VALUES__",
    "\n      ".join(
        f"native_nav_{destination}: navFound('{destination}'),"
        for destination in NATIVE_DESTINATIONS
    ),
)


def native_navigation_placeholders() -> dict:
    """Register the controller disabled: the probe reads it, nothing is hidden."""
    return {
        "{enabled}": "false",
        "{required}": json.dumps([
            destination for destination in NATIVE_DESTINATIONS
            if destination not in OPTIONAL_NATIVE_DESTINATIONS
        ]),
    }


@dataclass(frozen=True)
class Action:
    """One reversible interaction with the page, run only with ``--actions``."""

    key: str
    group: str
    label: str
    used_by: str


# Destinations the navigation actions open and leave. Chats is where each one
# returns; Meta AI, Media and Profile are left out (regional, or they open a
# conversation or the account's own data).
ACTION_DESTINATIONS = ("calls", "status", "communities", "channels", "settings")

ACTIONS = (
    Action("theme", "theme", "switch light/dark through the theme controller and back",
           "theme_controller.js (ZapZap theme sync)"),
    *(
        Action(f"nav_{destination}", "navigation",
               f'open "{destination}" with its native button and return to Chats',
               NATIVE_NAVIGATION_USER)
        for destination in ACTION_DESTINATIONS
    ),
    Action("search", "search", "focus the chat list search and close it, typing nothing",
           "resizable_chat_list.js (search field kept out of the resize handle)"),
)
ACTION_GROUPS = tuple(dict.fromkeys(action.group for action in ACTIONS))
ACTION_TIMEOUT_MS = 20000
ACTION_POLL_MS = 500

# Installed once, after the probe. Each action is async, stores its result in
# window._zapZapSmokeActions.results and always puts the page back as it was:
# the theme ZapZap chose, the destination that was active, an empty search.
# Results hold a status, a reason code and booleans: never text from the page.
# Nothing is typed, sent or changed in the account.
ACTIONS_SCRIPT = r"""
(() => {
  if (window._zapZapSmokeActions) {
    return true;
  }
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const check = (predicate) => {
    try { return Boolean(predicate()); } catch (_) { return false; }
  };
  const waitFor = async (predicate, timeout = 4000) => {
    const end = Date.now() + timeout;
    while (Date.now() < end) {
      if (check(predicate)) {
        return true;
      }
      await sleep(200);
    }
    return check(predicate);
  };
  const result = (status, reason, extra = {}) => ({ status, reason, ...extra });

  // Navigation goes through native_navigation.js itself: scan(), then
  // open(), the same click ZapZap's sidebar sends.
  const navigation = () => window._zapZapNativeNavigation || null;
  const scanNavigation = () => {
    const controller = navigation();
    const rail = controller ? controller.findRail() : null;
    if (!rail) {
      return null;
    }
    const scanned = controller.scan(rail);
    controller.items = scanned.items;
    return scanned;
  };
  const activeDestination = () => {
    const scanned = scanNavigation();
    return scanned ? scanned.active : null;
  };
  const openDestination = (id) => {
    const scanned = scanNavigation();
    return Boolean(scanned && scanned.items[id]) && navigation().open(id) === true;
  };
  const sideShown = () => {
    const side = document.getElementById('side');
    return Boolean(side) && side.getClientRects().length > 0;
  };

  const SEARCH_SELECTOR = '[role="searchbox"], input[type="search"], input[type="text"], ' +
    '[contenteditable="true"][role="textbox"], [contenteditable="true"]';
  const searchField = () => {
    const side = document.getElementById('side');
    if (!side) {
      return null;
    }
    return [...side.querySelectorAll(SEARCH_SELECTOR)].find((node) =>
      node.getClientRects().length > 0 &&
      !node.closest('[role="row"], [role="listitem"], [role="grid"], [data-zapzap-component]')
    ) || null;
  };
  const fieldEmpty = (field) => field.matches('input')
    ? field.value.length === 0
    : (field.textContent || '').length === 0;
  const searchFocused = () => {
    const active = document.activeElement;
    const side = document.getElementById('side');
    return Boolean(active && side && side.contains(active) && active.matches(SEARCH_SELECTOR));
  };

  const actions = {
    async theme() {
      const controller = window._zapZapWAWebThemeController;
      if (!controller || typeof controller.is_ready !== 'function' ||
          !controller.is_ready() || controller.has_failed()) {
        return result('SKIP', 'theme_controller_not_ready');
      }
      let prefs = null;
      try { prefs = require('WAWebUserPrefsGeneral'); } catch (_) { prefs = null; }
      if (!prefs || typeof prefs.getTheme !== 'function') {
        return result('FAIL', 'prefs_module_missing');
      }
      const original = controller.currentColorScheme;
      const target = original === 'dark' ? 'light' : 'dark';
      const darkClass = () => document.body.classList.contains('dark') ||
        document.documentElement.classList.contains('dark');
      let status = 'OK';
      let reason = 'switched_and_restored';
      let classFollows = null;
      try {
        controller.currentColorScheme = target;
        if (!controller.applyZapZapColorSchemeToWAWeb()) {
          status = 'FAIL';
          reason = 'apply_failed';
        } else if (!await waitFor(() => prefs.getTheme() === target)) {
          status = 'FAIL';
          reason = 'theme_not_changed';
        } else {
          classFollows = await waitFor(() => darkClass() === (target === 'dark'), 2000);
          if (!classFollows) {
            status = 'WARN';
            reason = 'dark_class_not_updated';
          }
        }
      } finally {
        controller.currentColorScheme = original;
        try { controller.applyZapZapColorSchemeToWAWeb(); } catch (_) { /* checked below */ }
      }
      if (!await waitFor(() => prefs.getTheme() === original)) {
        return result('FAIL', 'not_restored', { dark_class_follows: classFollows });
      }
      return result(status, reason, { dark_class_follows: classFollows });
    },

    async navigate(id) {
      const before = navigation() ? scanNavigation() : null;
      if (!before) {
        return result('FAIL', navigation() ? 'rail_missing' : 'controller_missing');
      }
      if (!before.items[id]) {
        return result('FAIL', 'destination_missing');
      }
      const home = before.active && before.active !== id ? before.active : 'chats';
      let status;
      let reason;
      let sideHidden = null;
      try {
        if (!openDestination(id)) {
          status = 'FAIL';
          reason = 'click_failed';
        } else if (await waitFor(() => activeDestination() === id)) {
          status = 'OK';
          reason = 'opened';
        } else {
          const active = activeDestination();
          status = active === null ? 'WARN' : 'FAIL';
          reason = active === null ? 'active_not_detected' : 'other_destination_active';
        }
        sideHidden = !sideShown();
      } finally {
        openDestination(home);
      }
      const back = await waitFor(() => {
        const active = activeDestination();
        const destinationOk = active === home || (active === null && home === 'chats');
        return destinationOk && (home !== 'chats' || sideShown());
      });
      if (!back) {
        return result('FAIL', 'not_restored', { chat_list_hidden: sideHidden });
      }
      return result(status, reason, { chat_list_hidden: sideHidden });
    },

    async search() {
      const field = searchField();
      if (!field) {
        return result('WARN', 'search_field_missing');
      }
      if (!fieldEmpty(field)) {
        return result('SKIP', 'search_not_empty');
      }
      // Escape bubbles to the document, which closes an open conversation;
      // with one open, close the search by moving the focus away instead.
      const conversationOpen = Boolean(document.getElementById('main'));
      field.click();
      field.focus();
      const opened = await waitFor(searchFocused, 2000);
      let closedBy = null;
      if (!conversationOpen) {
        const focused = document.activeElement;
        if (focused) {
          focused.dispatchEvent(new KeyboardEvent('keydown', {
            key: 'Escape', code: 'Escape', keyCode: 27, bubbles: true, cancelable: true,
          }));
        }
        if (await waitFor(() => !searchFocused(), 2000)) {
          closedBy = 'escape';
        }
      }
      if (!closedBy && document.activeElement && searchFocused()) {
        document.activeElement.blur();
      }
      if (!closedBy && await waitFor(() => !searchFocused(), 1000)) {
        closedBy = 'blur';
      }
      const after = searchField();
      const empty = Boolean(after) && fieldEmpty(after);
      const extra = { closed_by: closedBy, conversation_open: conversationOpen };
      if (!closedBy || !empty) {
        return result('FAIL', 'not_restored', extra);
      }
      if (!opened) {
        return result('WARN', 'focus_not_taken', extra);
      }
      if (!conversationOpen && closedBy !== 'escape') {
        return result('WARN', 'escape_did_not_close', extra);
      }
      return result('OK', 'opened_and_closed', extra);
    },
  };

  window._zapZapSmokeActions = {
    results: {},
    start(key) {
      this.results[key] = { done: false };
      const job = key.startsWith('nav_')
        ? actions.navigate(key.slice(4))
        : actions[key]
          ? actions[key]()
          : Promise.resolve(result('FAIL', 'unknown_action'));
      job.then(
        (value) => { this.results[key] = { done: true, ...value }; },
        () => { this.results[key] = { done: true, status: 'FAIL', reason: 'script_error' }; },
      );
      return true;
    },
  };
  return true;
})()
"""

_REASON_CHARS = frozenset("abcdefghijklmnopqrstuvwxyz_")


def select_actions(spec: str | None) -> tuple[Action, ...]:
    """Pick the actions named by ``--actions`` (``all`` or a comma list of groups)."""
    if not spec:
        return ()
    groups = {part.strip() for part in spec.split(",") if part.strip()}
    if "all" in groups:
        return ACTIONS
    unknown = groups - set(ACTION_GROUPS)
    if unknown:
        raise ValueError(f"unknown action group(s): {', '.join(sorted(unknown))}")
    return tuple(action for action in ACTIONS if action.group in groups)


def start_action(key: str) -> str:
    return f"window._zapZapSmokeActions.start({json.dumps(key)})"


def read_action(key: str) -> str:
    return f"(window._zapZapSmokeActions || {{results: {{}}}}).results[{json.dumps(key)}] || null"


def action_result(raw) -> dict:
    """Keep a status, a reason code and short codes or booleans; anything else fails."""
    if not isinstance(raw, Mapping):
        return {"status": FAIL, "reason": "no_result"}
    status = raw.get("status")
    reason = raw.get("reason")
    if status not in (OK, WARN, FAIL, SKIP):
        return {"status": FAIL, "reason": "invalid_result"}
    if not isinstance(reason, str) or not reason or set(reason) - _REASON_CHARS:
        reason = "invalid_reason"
    details = {}
    for key, value in raw.items():
        if key in ("status", "reason", "done") or set(str(key)) - _REASON_CHARS:
            continue
        if value is None or isinstance(value, bool):
            details[key] = value
        elif isinstance(value, str) and value and not set(value) - _REASON_CHARS:
            details[key] = value
    return {"status": status, "reason": reason, **details}


def actions_exit_code(results) -> int:
    return 1 if any(result["status"] == FAIL for _, result in results) else 0


def format_actions_report(results) -> str:
    lines = ["Actions:"]
    for action, result in results:
        details = ", ".join(
            f"{key}={value}" for key, value in result.items() if key not in ("status", "reason")
        )
        lines.append(f"[{result['status']:4}] {action.label}: {result['reason']}"
                     + (f" ({details})" if details else ""))
        if result["status"] in (FAIL, WARN):
            lines.append(f"       used by: {action.used_by}")
    counts = {
        status: sum(1 for _, result in results if result["status"] == status)
        for status in (OK, WARN, FAIL, SKIP)
    }
    lines.append(
        "Actions summary: " + ", ".join(f"{count} {status}" for status, count in counts.items())
    )
    return "\n".join(lines)


def evaluate(probe: Mapping) -> list[tuple[Check, str, object]]:
    """Turn one probe result into ``(check, status, value)`` rows."""
    values = probe.get("values") or {}
    chat_open = bool(probe.get("chat_open"))
    has_unread = int(probe.get("title_unread") or 0) > 0
    rows = []
    for check in CHECKS:
        value = values.get(check.key)
        if check.scope == CHAT and not chat_open:
            status = SKIP
        elif check.scope == UNREAD and not has_unread:
            status = SKIP
        elif value:
            status = OK
        elif check.scope == OPTIONAL:
            status = WARN
        else:
            status = FAIL
        rows.append((check, status, value))
    return rows


def exit_code(rows) -> int:
    return 1 if any(status == FAIL for _, status, _ in rows) else 0


def format_report(rows, probe: Mapping) -> str:
    lines = []
    for check, status, value in rows:
        shown = "" if value is None else f" ({value})" if not isinstance(value, bool) else ""
        lines.append(f"[{status:4}] {check.label}{shown}")
        if status in (FAIL, WARN):
            lines.append(f"       used by: {check.used_by}")
    if not probe.get("chat_open"):
        lines.append("Conversation checks skipped: open a chat with --wait-for-chat.")
    if not int(probe.get("title_unread") or 0):
        lines.append("Unread badge check skipped: the title shows no unread count.")
    counts = {status: sum(1 for _, s, _ in rows if s == status) for status in (OK, WARN, FAIL, SKIP)}
    lines.append(
        "Summary: " + ", ".join(f"{count} {status}" for status, count in counts.items())
    )
    return "\n".join(lines)


def zapzap_is_running() -> bool:
    """Return whether a ZapZap instance answers on its single-instance socket."""
    from PyQt6.QtNetwork import QLocalSocket
    import zapzap

    socket = QLocalSocket()
    socket.connectToServer(zapzap.__appid__)
    running = socket.waitForConnected(500)
    socket.abort()
    return running


def run(args) -> int:
    from PyQt6.QtCore import QCoreApplication, QTimer, QUrl, Qt
    from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    from PyQt6.QtWidgets import QApplication

    import zapzap
    from zapzap.assets.icons.system_icon import SystemIcon
    from zapzap.features.browser.whatsapp.page_scripts import install_script, read_script

    QCoreApplication.setApplicationName(zapzap.__appname__)
    app = QApplication(sys.argv[:1])

    if args.account is not None and zapzap_is_running():
        print("ZapZap is running: close it before probing a real account profile.",
              file=sys.stderr)
        return 2

    profile_name = str(args.account) if args.account is not None else SMOKE_PROFILE_NAME
    profile = QWebEngineProfile(profile_name, app)
    profile.setHttpUserAgent(zapzap.__user_agent__)
    scheme = app.styleHints().colorScheme()
    install_script(profile, "zapzap_web_theme_controller", read_script(
        "theme_controller.js", {
            "{quick_accounts_visible}": "false",
            "{quick_accounts_icon}": SystemIcon.SVG_ICONS["view_grid"].format(
                fill_color="currentColor"),
            "{selector_label}": json.dumps("Account selector"),
            "{selector_activity_label}": json.dumps("Notifications"),
            "{current_color_scheme}": (
                "dark" if scheme == Qt.ColorScheme.Dark else "light"),
        }))

    install_script(profile, "zapzap_native_navigation", read_script(
        "native_navigation.js", native_navigation_placeholders()))

    page = QWebEnginePage(profile, app)
    view = QWebEngineView()
    view.setPage(page)
    view.setWindowTitle(f"ZapZap smoke test ({profile_name})")
    view.resize(1200, 800)
    view.show()
    print(f"Profile: {profile.persistentStoragePath()}")
    page.load(QUrl(zapzap.__whatsapp_url__))

    actions = select_actions(args.actions)
    state = {"elapsed": 0, "phase": "login", "result": None, "said": set(), "actions": []}
    timer = QTimer(app)
    timer.setInterval(1000)

    def say_once(key, message):
        if key not in state["said"]:
            state["said"].add(key)
            print(message, flush=True)

    def finish(probe):
        state["result"] = probe
        timer.stop()
        if probe is None or not actions:
            app.quit()
            return
        print("Running actions; leave the window alone until they finish.", flush=True)
        page.runJavaScript(ACTIONS_SCRIPT)
        start_next(0)

    def start_next(index):
        if index >= len(actions):
            app.quit()
            return
        page.runJavaScript(start_action(actions[index].key))
        QTimer.singleShot(ACTION_POLL_MS, lambda: poll_action(index, ACTION_POLL_MS))

    def poll_action(index, waited):
        action = actions[index]

        def got(raw):
            if isinstance(raw, dict) and raw.get("done"):
                state["actions"].append((action, action_result(raw)))
            elif waited >= ACTION_TIMEOUT_MS:
                state["actions"].append((action, {"status": FAIL, "reason": "timeout"}))
            else:
                QTimer.singleShot(
                    ACTION_POLL_MS, lambda: poll_action(index, waited + ACTION_POLL_MS))
                return
            start_next(index + 1)

        page.runJavaScript(read_action(action.key), got)

    def handle(probe):
        if not isinstance(probe, dict):
            return
        values = probe.get("values") or {}
        if state["phase"] == "login":
            if probe.get("landing"):
                say_once("qr", "Not logged in: scan the QR code in the window.")
            if values.get("side") and values.get("chat_rows"):
                state["phase"] = "settle"
                state["settle_started"] = state["elapsed"]
                say_once("logged", "Chat list loaded; waiting for the theme controller.")
            elif state["elapsed"] >= args.timeout:
                print("Timed out before the chat list appeared.", file=sys.stderr)
                finish(None)
            return
        settled = (
            values.get("theme_controller_ready") or values.get("theme_controller_failed")
            or state["elapsed"] - state["settle_started"] >= args.settle
        )
        if not settled:
            return
        if args.wait_for_chat and not probe.get("chat_open"):
            say_once("chat", "Open any conversation in the window to check the composer.")
            if state["elapsed"] - state["settle_started"] < args.settle + args.timeout:
                return
        finish(probe)

    def tick():
        state["elapsed"] += 1
        page.runJavaScript(PROBE_SCRIPT, handle)

    timer.timeout.connect(tick)
    timer.start()
    app.exec()
    view.close()
    # The page must go before its profile, or QtWebEngine warns on exit.
    from PyQt6 import sip
    sip.delete(view)
    sip.delete(page)

    probe = state["result"]
    if probe is None:
        return 2
    rows = evaluate(probe)
    action_rows = state["actions"]
    if args.json:
        report = {
            "chat_open": probe.get("chat_open"),
            "checks": [
                {"key": check.key, "status": status, "value": value}
                for check, status, value in rows
            ],
        }
        if actions:
            report["actions"] = [
                {"key": action.key, **result} for action, result in action_rows
            ]
        print(json.dumps(report, indent=2))
    else:
        print(format_report(rows, probe))
        if actions:
            print(format_actions_report(action_rows))
    return max(exit_code(rows), actions_exit_code(action_rows))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--account", type=int,
        help="probe the profile of this ZapZap account id (ZapZap must be closed); "
             f"default: a separate '{SMOKE_PROFILE_NAME}' profile")
    parser.add_argument("--timeout", type=int, default=180,
                        help="seconds to wait for login or for an open chat (default 180)")
    parser.add_argument("--settle", type=int, default=30,
                        help="seconds to wait for the theme controller (default 30)")
    parser.add_argument("--wait-for-chat", action="store_true",
                        help="wait until a conversation is opened by hand to check the composer")
    parser.add_argument(
        "--actions", nargs="?", const="all", metavar="GROUPS",
        help="after the checks, run reversible actions: 'all' (default) or a comma "
             f"list of {', '.join(ACTION_GROUPS)}; each one restores the page and never "
             "types, sends or reads page text")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = parser.parse_args(argv)
    try:
        select_actions(args.actions)
    except ValueError as error:
        parser.error(str(error))
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
