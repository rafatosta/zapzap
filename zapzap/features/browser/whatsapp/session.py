"""One account's conversation with WhatsApp Web.

``WhatsAppSession`` owns everything that depends on how WhatsApp Web is
built: the scripts registered on the account's profile, the QWebChannel
bridge and the JavaScript run in the loaded document. ``WebView`` keeps the
widget, the profile settings and the account lifecycle, and calls the session
for anything that reaches into the page.

The session holds no state of its own besides the bridge, so it can be
created again whenever the view's profile or page changes.
"""

from __future__ import annotations

import logging
from gettext import gettext as _
import json
from typing import Callable, Optional

from PyQt6.QtWebEngineCore import QWebEngineScript

from zapzap.features.browser.whatsapp import commands
from zapzap.features.browser.whatsapp.bridge import ZapZapBridge
from zapzap.features.browser.whatsapp.page_scripts import (
    InjectionPoint,
    install_script,
    install_web_channel,
    read_script,
    remove_scripts,
)

logger = logging.getLogger(__name__)

SOUND_GUARD_SCRIPT_NAME = "zapzap_notification_sound_guard"
PDF_CLICK_SCRIPT_NAME = "zapzap_pdf_click_controller"
THEME_CONTROLLER_SCRIPT_NAME = "zapzap_web_theme_controller"
RESIZABLE_CHAT_LIST_SCRIPT_NAME = "zapzap_resizable_chat_list"
HIDE_META_AI_SCRIPT_NAME = "zapzap_hide_meta_ai"
NATIVE_NAVIGATION_SCRIPT_NAME = "zapzap_native_navigation"
CTRL_ARROW_FIX_SCRIPT_NAME = "ctrl_arrow_visual_navigation_fix"
WEBRTC_SHIELD_SCRIPT_NAME = "webrtc_shield"


class WhatsAppSession:
    """Scripts, bridge and page commands for one account."""

    def __init__(self, profile, page=None):
        self.profile = profile
        self.page = page
        self.bridge: Optional[ZapZapBridge] = None

    def matches(self, profile, page) -> bool:
        return self.profile is profile and self.page is page

    # ------------------------------------------------------------------
    # Scripts registered on the profile (run in every new document)
    # ------------------------------------------------------------------
    def install_notification_sound_guard(self, suppressed: bool) -> None:
        """Bake the current Do Not Disturb decision into the tone guard."""
        try:
            source = read_script("notification_sound_guard.js")
        except OSError as error:
            logger.warning("Could not load notification_sound_guard.js: %s", error)
            return
        install_script(
            self.profile,
            SOUND_GUARD_SCRIPT_NAME,
            commands.notification_sound_initial_state(suppressed) + source,
            injection_point=InjectionPoint.DocumentCreation,
        )

    def install_pdf_click_controller(self, mode: str) -> None:
        try:
            install_script(
                self.profile,
                PDF_CLICK_SCRIPT_NAME,
                read_script(
                    "pdf_click_controller.js",
                    {"__ZAPZAP_PDF_CLICK_MODE__": json.dumps(mode)},
                ),
            )
        except Exception:
            logger.exception("Failed to install PDF document click handler")

    def install_sub_frame_fix(self, name: str, file_name: str) -> None:
        """Register a small fix that must also run in sub-frames."""
        try:
            install_script(
                self.profile,
                name,
                read_script(file_name),
                injection_point=InjectionPoint.DocumentCreation,
                runs_on_subframes=True,
            )
        except Exception:
            logger.exception("Error injecting %s", name)

    def install_theme_controller(
        self,
        *,
        quick_accounts_visible: bool,
        quick_accounts_icon: str,
        color_scheme: str,
    ) -> ZapZapBridge:
        """Register the theme and account selector controller and its bridge.

        Raises on failure; the caller falls back to ForceDarkMode.
        """
        bridge = self.install_bridge()
        install_web_channel(self.profile)
        install_script(
            self.profile,
            THEME_CONTROLLER_SCRIPT_NAME,
            read_script("theme_controller.js", {
                "{quick_accounts_visible}": json.dumps(bool(quick_accounts_visible)),
                "{quick_accounts_icon}": quick_accounts_icon,
                "{selector_label}": json.dumps(_("Account selector")),
                "{selector_activity_label}": json.dumps(_("Notifications")),
                "{current_color_scheme}": color_scheme,
            }),
        )
        return bridge

    def install_bridge(self) -> ZapZapBridge:
        """Expose ``zapZapBridge`` to the page's main world."""
        if self.bridge is None:
            self.bridge = ZapZapBridge()
            self.page.setWebChannel(
                self.bridge.web_channel,
                QWebEngineScript.ScriptWorldId.MainWorld,
            )
        return self.bridge

    def set_resizable_chat_list(self, enabled: bool) -> None:
        """Register or remove the chat list resizer for the next documents."""
        remove_scripts(self.profile, RESIZABLE_CHAT_LIST_SCRIPT_NAME)
        if not enabled:
            return
        source = self.resizable_chat_list_source()
        if source:
            install_script(self.profile, RESIZABLE_CHAT_LIST_SCRIPT_NAME, source)

    def set_hide_meta_ai(self, enabled: bool) -> None:
        """Register or remove the Meta AI hiding script for the next documents."""
        remove_scripts(self.profile, HIDE_META_AI_SCRIPT_NAME)
        if not enabled:
            return
        source = self.hide_meta_ai_source()
        if source:
            # Before WhatsApp draws anything, so Meta AI never shows up first.
            install_script(
                self.profile,
                HIDE_META_AI_SCRIPT_NAME,
                source,
                injection_point=InjectionPoint.DocumentCreation,
            )

    @staticmethod
    def hide_meta_ai_source() -> str:
        try:
            return read_script("hide_meta_ai.js")
        except OSError:
            logger.exception("Failed to read the Meta AI hiding script")
            return ""

    def set_native_navigation(self, enabled: bool) -> None:
        """Register the native navigation controller for the next documents.

        It stays registered while disabled so that turning the single-column
        sidebar back on works without a reload; disabled, it only reports.
        """
        source = self.native_navigation_source(enabled)
        if source:
            install_script(self.profile, NATIVE_NAVIGATION_SCRIPT_NAME, source)

    @staticmethod
    def native_navigation_source(enabled: bool) -> str:
        try:
            return read_script(
                "native_navigation.js",
                commands.native_navigation_placeholders(enabled),
            )
        except OSError:
            logger.exception("Failed to read the native navigation script")
            return ""

    @staticmethod
    def resizable_chat_list_source() -> str:
        try:
            return read_script("resizable_chat_list.js", {
                "{resize_handle_label}": json.dumps(_("Chat list width")),
                "{resize_handle_hint}": json.dumps(
                    _("Drag or use the arrow keys to resize. Double-click or "
                      "press Enter to restore the default width.")
                ),
            })
        except OSError:
            logger.exception("Failed to read the resizable chat list script")
            return ""

    # ------------------------------------------------------------------
    # Commands for the document that is already loaded
    # ------------------------------------------------------------------
    def run(self, source: str, callback: Optional[Callable] = None) -> None:
        if callback is None:
            self.page.runJavaScript(source)
        else:
            self.page.runJavaScript(source, callback)

    def set_notification_sound_suppressed(self, suppressed: bool) -> None:
        self.run(commands.set_notification_sound_suppressed(suppressed))

    def set_pdf_click_mode(self, mode: str) -> None:
        self.run(commands.set_pdf_click_mode(mode))

    def set_quick_accounts_state(self, visible: bool, other_unread: bool) -> None:
        self.run(commands.set_quick_accounts_state(visible, other_unread))

    def apply_resizable_chat_list_now(self, enabled: bool) -> None:
        """Start or stop the resizer in the loaded document."""
        if enabled:
            source = self.resizable_chat_list_source()
            if source:
                self.run(source)
        else:
            self.run(commands.destroy_resizable_chat_list())

    def compact_chat_list(self) -> None:
        self.run(commands.compact_chat_list())

    def apply_hide_meta_ai_now(self, enabled: bool) -> None:
        """Start or stop hiding Meta AI in the loaded document."""
        if enabled:
            source = self.hide_meta_ai_source()
            if source:
                self.run(source)
        else:
            self.run(commands.disable_hide_meta_ai())

    def apply_native_navigation_now(self, enabled: bool) -> None:
        """Start or stop the native navigation controller in the loaded page."""
        if enabled:
            # Boots the controller, or re-enables the one already running.
            source = self.native_navigation_source(True)
            if source:
                self.run(source)
        else:
            self.run(commands.set_native_navigation_enabled(False))

    def open_native_destination(self, destination: str) -> None:
        self.run(commands.open_native_destination(destination))

    def paste_plain_text(self, text: str, callback: Callable) -> None:
        """Insert ``text``; ``callback`` receives True when it was inserted."""
        self.run(commands.plain_text_paste(text), callback)
