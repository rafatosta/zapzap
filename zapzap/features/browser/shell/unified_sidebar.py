"""Single-column sidebar: ZapZap's column also shows WhatsApp's navigation.

When the preference is on and the current account's page found every
WhatsApp destination (``native_navigation.js``), the column shows Chats,
Calls and Status, the pinned items, contextual Downloads and update actions
and a "More" menu for the rest, while the page hides its own column. When a
destination is missing, the page keeps its column and this controller uses
the fallback layout: accounts and ZapZap actions only. With the preference
off, the original layout is restored.

The controller only decides what the column shows; the buttons belong to
``BrowserSidebar`` and the actions to ``BrowserController``.
"""

from __future__ import annotations

from gettext import gettext as _

from PyQt6.QtCore import QPoint, QTimer
from PyQt6.QtWidgets import QMenu

from zapzap.assets.icons.system_icon import SystemIcon
from zapzap.core.config.settings.appearance import AppearanceSettings
from zapzap.core.theme.theme_manager import ThemeManager
from zapzap.features.browser.whatsapp.commands import native_navigation_state
from zapzap.ui.components.browser_sidebar import (
    BrowserSidebar,
    native_destination_label,
)

# Always in the column while WhatsApp's navigation is taken over.
FIXED_DESTINATIONS = ("chats", "calls", "status")
# WhatsApp destinations that live in "More" and can be pinned.
MORE_DESTINATIONS = ("communities", "channels", "meta_ai", "media", "settings")
# ZapZap actions that live in "More" and can be pinned, in column order.
ZAPZAP_ITEMS = (
    "new_chat_number",
    "whatsapp_lock",
    "grid_view",
    "new_account",
    "downloads",
    "donations",
    "flatpak_help",
)
ZAPZAP_ICONS = {
    "new_chat_number": "new_chat_number",
    "whatsapp_lock": "whatsapp_lock",
    "grid_view": "view_grid",
    "new_account": "new_account",
    "downloads": "download",
    "donations": "donation_heart",
    "flatpak_help": "flatpak_help",
}
# A finished download keeps its button this long, so the file can be opened.
DOWNLOADS_LINGER_MS = 120_000


def zapzap_item_label(item):
    labels = {
        "new_chat_number": _("New conversation by the phone number"),
        "whatsapp_lock": _("Lock WhatsApp"),
        "grid_view": _("Grid view"),
        "new_account": _("New account"),
        "downloads": _("Downloads"),
        "donations": _("Support ZapZap"),
        "flatpak_help": _("Flatpak sandbox help"),
    }
    return labels.get(item, item)


class UnifiedSidebarController:
    """Arrange the browser sidebar for the current account and preference."""

    def __init__(self, browser, settings=None):
        self.browser = browser
        self.sidebar = browser.sidebar
        self._settings = settings if settings is not None else AppearanceSettings()
        self.enabled = self._settings.unified_sidebar_enabled
        self._downloads_active = False
        self._downloads_linger = QTimer(browser)
        self._downloads_linger.setSingleShot(True)
        self._downloads_linger.setInterval(DOWNLOADS_LINGER_MS)
        self._downloads_linger.timeout.connect(self.apply)
        self._menu = None
        self.sidebar.btn_more.clicked.connect(self.show_more_menu)
        self.sidebar.btn_profile.clicked.connect(
            lambda: self.open_destination("profile")
        )
        for destination, button in self.sidebar.destination_buttons.items():
            button.clicked.connect(
                lambda _checked=False, target=destination: (
                    self.open_destination(target)
                )
            )

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------
    @property
    def pinned(self):
        return self._settings.unified_sidebar_pinned

    def set_pinned(self, item, pinned):
        items = [entry for entry in self.pinned if entry != item]
        if pinned:
            items.append(item)
        self._settings.unified_sidebar_pinned = items
        self.apply()

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        self.apply()

    def native_state(self):
        """Navigation state of the account on screen (unavailable otherwise)."""
        page = self.browser.current_webview()
        if page is None or page is not self.browser.pages.currentWidget():
            return native_navigation_state(None)
        state = getattr(page, "native_navigation", None)
        return state if isinstance(state, dict) else native_navigation_state(None)

    def page_state_changed(self, page):
        if page is self.browser.pages.currentWidget():
            self.apply()

    def set_downloads_active(self, active):
        active = bool(active)
        if active:
            self._downloads_linger.stop()
        elif self._downloads_active:
            self._downloads_linger.start()
        self._downloads_active = active
        self.apply()

    def downloads_visible(self):
        return (
            self._downloads_active
            or self._downloads_linger.isActive()
            or "downloads" in self.pinned
        )

    def downloads_anchor(self):
        for button in (self.sidebar.btn_downloads, self.sidebar.btn_more):
            if button.isVisible():
                return button
        return self.sidebar.btn_downloads

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _zapzap_button(self, item):
        browser = self.browser
        return {
            "new_chat_number": browser.btn_new_chat_number,
            "whatsapp_lock": browser.btn_whatsapp_lock,
            "grid_view": getattr(browser, "btn_grid_view", None),
            "new_account": browser.btn_new_account,
            "downloads": browser.btn_downloads,
            "donations": browser.btn_donations,
            "flatpak_help": getattr(browser, "btn_flatpak_help", None),
        }.get(item)

    def legacy_actions(self):
        """The original two-column layout, as it was before this feature."""
        browser = self.browser
        widgets = [
            browser.btn_new_account,
            BrowserSidebar.SPACER,
            browser.btn_new_chat_number,
            browser.btn_new_chat,
            getattr(browser, "btn_flatpak_help", None),
            browser.btn_whatsapp_lock,
            getattr(browser, "btn_grid_view", None),
            browser.btn_donations,
            browser.btn_update_available if browser.update_available() else None,
            browser.line_2,
            browser.btn_mute,
            browser.btn_downloads,
            browser.btn_open_settings,
        ]
        return [widget for widget in widgets if widget is not None]

    def unified_actions(self, state):
        sidebar = self.sidebar
        browser = self.browser
        pinned = self.pinned
        widgets = []
        if state["available"]:
            widgets += [sidebar.destination_buttons[name] for name in FIXED_DESTINATIONS]
            widgets += [
                sidebar.destination_buttons[name]
                for name in MORE_DESTINATIONS
                if name in pinned and name in state["found"]
            ]
        else:
            # WhatsApp keeps its own column: ZapZap's offers a new account.
            widgets.append(browser.btn_new_account)
        for item in ZAPZAP_ITEMS:
            button = self._zapzap_button(item)
            if (item in pinned and item != "downloads" and button is not None
                    and button not in widgets):
                widgets.append(button)
        widgets.append(BrowserSidebar.SPACER)
        if self.downloads_visible():
            widgets.append(browser.btn_downloads)
        if browser.update_available():
            widgets.append(browser.btn_update_available)
        widgets += [browser.btn_mute, sidebar.btn_more, browser.btn_open_settings]
        if state["available"] and "profile" in state["found"]:
            widgets.append(sidebar.btn_profile)
        return widgets

    def apply(self):
        """Rebuild the column for the current account, state and preference."""
        if self.enabled:
            state = self.native_state()
            widgets = self.unified_actions(state)
        else:
            state = native_navigation_state(None)
            widgets = self.legacy_actions()
        self.sidebar.arrange_actions(widgets)
        for destination, button in self.sidebar.destination_buttons.items():
            button.setChecked(state["active"] == destination)
            button.set_count(state["counts"].get(destination, 0))
        for runtime in self.browser.account_runtimes():
            self.decorate_account_button(runtime.button)

    def decorate_account_button(self, button):
        setter = getattr(button, "set_show_unread_count", None)
        if callable(setter):
            setter(self.enabled)

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def open_destination(self, destination):
        page = self.browser.current_webview()
        opener = getattr(page, "open_native_destination", None)
        return bool(callable(opener) and opener(destination))

    def trigger_item(self, item):
        if item == "downloads":
            self.browser.show_downloads(self.downloads_anchor())
            return
        button = self._zapzap_button(item)
        if button is not None:
            button.click()

    def _icon(self, name):
        theme = SystemIcon.Type[ThemeManager.get_current_color_scheme().name]
        return SystemIcon.get_icon(name, theme)

    def build_more_menu(self):
        """Build the "More" menu for the current state; the caller shows it."""
        state = self.native_state()
        pinned = self.pinned
        menu = QMenu(self.sidebar)
        menu.setObjectName("unified_sidebar_more_menu")
        whatsapp = [
            name for name in MORE_DESTINATIONS
            if state["available"] and name in state["found"]
        ]
        zapzap = [item for item in ZAPZAP_ITEMS if self._zapzap_button(item) is not None]
        if whatsapp:
            menu.addSection(_("WhatsApp"))
            for name in whatsapp:
                action = menu.addAction(
                    self._icon(f"nav_{name}"), native_destination_label(name)
                )
                action.setObjectName(f"more_{name}")
                action.triggered.connect(
                    lambda _checked=False, target=name: self.open_destination(target)
                )
        menu.addSection(_("ZapZap"))
        for item in zapzap:
            action = menu.addAction(
                self._icon(ZAPZAP_ICONS[item]), zapzap_item_label(item)
            )
            action.setObjectName(f"more_{item}")
            action.triggered.connect(
                lambda _checked=False, target=item: self.trigger_item(target)
            )
        menu.addSeparator()
        pins = menu.addMenu(self._icon("push_pin"), _("Pin to the sidebar"))
        pins.setObjectName("unified_sidebar_pin_menu")
        for item in whatsapp + zapzap:
            label = (
                native_destination_label(item) if item in MORE_DESTINATIONS
                else zapzap_item_label(item)
            )
            action = pins.addAction(label)
            action.setObjectName(f"pin_{item}")
            action.setCheckable(True)
            action.setChecked(item in pinned)
            action.toggled.connect(
                lambda checked, target=item: self.set_pinned(target, checked)
            )
        return menu

    def show_more_menu(self):
        if self._menu is not None:
            self._menu.close()
            self._menu.deleteLater()
        self._menu = self.build_more_menu()
        button = self.sidebar.btn_more
        self._menu.popup(button.mapToGlobal(QPoint(button.width(), 0)))
        return self._menu
