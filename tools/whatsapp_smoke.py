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

Exit status: 0 when every required check passes, 1 when one fails, 2 when
the page never reached the logged-in chat list.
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

    state = {"elapsed": 0, "phase": "login", "result": None, "said": set()}
    timer = QTimer(app)
    timer.setInterval(1000)

    def say_once(key, message):
        if key not in state["said"]:
            state["said"].add(key)
            print(message, flush=True)

    def finish(probe):
        state["result"] = probe
        timer.stop()
        app.quit()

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
    if args.json:
        print(json.dumps({
            "chat_open": probe.get("chat_open"),
            "checks": [
                {"key": check.key, "status": status, "value": value}
                for check, status, value in rows
            ],
        }, indent=2))
    else:
        print(format_report(rows, probe))
    return exit_code(rows)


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
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
