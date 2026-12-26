from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import logging
from typing import Callable, Dict, Iterator, Optional, TYPE_CHECKING

from PyQt6.QtCore import QEvent, QEasingCurve, pyqtSignal
from PyQt6.QtCore import QParallelAnimationGroup
from PyQt6.QtCore import QPropertyAnimation
from PyQt6.QtCore import QTimer
from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QAction
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QApplication
from zapzap.core.theme.theme_manager import ThemeManager
from zapzap.core.diagnostics.webengine_probe import probe
from zapzap.features.accounts.domain.user import User
from zapzap.features.accounts.card_user_controller import CardUserController as CardUser
from zapzap.assets.icons.system_icon import SystemIcon
from zapzap.assets.icons.user_icon import UserIcon
from zapzap.features.alerts.alert_manager import AlertManager
from zapzap.core.config.settings.appearance import AppearanceSettings
from zapzap.core.config.settings.system import SystemSettings
from zapzap.core.environment.setup_manager import SetupManager
from zapzap.features.tray.sys_tray_manager import SysTrayManager
from zapzap.features.browser.shell.browser_view import BrowserView
from zapzap.features.browser.shell.unified_sidebar import UnifiedSidebarController
from zapzap.features.browser.web.native_shortcuts import (
    request_whatsapp_app_lock,
)
from zapzap.features.donation.page import DonationsPageController
from zapzap.ui.components import BrowserGridView
from zapzap.ui.components import BrowserPageButton
from zapzap.ui.components import BrowserSidebarButton
from zapzap.ui.components import IntegratedAccountSelector
from zapzap.ui.components.floating_monitoring_panel import FloatingAccountEntry
from zapzap.ui.components import UpdateAvailablePopover


from gettext import gettext as _


logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from zapzap.features.browser.web.web_view import WebView


def load_webview_factory():
    """Load QtWebEngine only when the production browser needs a page."""
    from zapzap.features.browser.web.web_view import WebView

    return WebView


class AccountLifecycle(Enum):
    """Runtime states for one account owned by the browser shell."""

    DISABLED = "disabled"
    ACTIVE = "active"
    ERROR = "error"
    REMOVED = "removed"


@dataclass
class AccountRuntime:
    """Stable account registry entry; the WebView is deliberately optional."""

    user: User
    button: BrowserPageButton
    position: int
    page: Optional[WebView] = None
    state: AccountLifecycle = AccountLifecycle.DISABLED


class BrowserController(BrowserView):
    """Gerencia as páginas e interações do navegador no aplicativo."""

    accounts_changed = pyqtSignal()

    def __init__(self, parent=None, webview_factory: Optional[Callable] = None,
                 user_provider: Optional[Callable] = None):
        super().__init__(parent)
        self.parent = parent
        self._appearance_settings = AppearanceSettings()

        self.page_count = 0
        self._accounts: Dict[str, AccountRuntime] = {}
        self._webview_factory = (
            webview_factory
            if webview_factory is not None
            else load_webview_factory()
        )
        self._user_provider = user_provider
        self._notification_sound_suppressed = False
        self._configure_sidebar_appearance()
        self._sidebar_expanded_width = 72
        self._sidebar_animation_group = None
        self._last_active_webview = None
        self._page_before_donations = None
        self._account_context_menu = None
        self._shutting_down = False
        self._update_info = None
        self._account_selector = None
        self._integrated_account_selector_enabled = False
        # Created only once an update is available: most sessions never
        # need it.
        self._update_popover = None
        self._update_popover_close_timer = QTimer(self)
        self._update_popover_close_timer.setSingleShot(True)
        self._update_popover_close_timer.setInterval(250)
        self._update_popover_close_timer.timeout.connect(
            self._close_update_popover
        )
        self.accounts_changed.connect(self._refresh_integrated_selector)
        self.pages.currentChanged.connect(self._integrated_selection_changed)
        # Outside clicks close the update popover. The application filter that
        # sees them exists only while the popover is visible.
        self._popover_click_filter_installed = False
        app = QApplication.instance()
        if app is not None:
            app.applicationStateChanged.connect(
                self._handle_application_state_changed
            )

        self._initialize()

    @property
    def account_selector(self):
        """Integrated account selector, created on first use."""
        if self._account_selector is None:
            selector = IntegratedAccountSelector(self)
            selector.account_activation_requested.connect(
                self.activate_account
            )
            self._account_selector = selector
        return self._account_selector

    def _configure_sidebar_appearance(self):
        self.browser_sidebar.setMinimumWidth(72)
        self.browser_sidebar.setMaximumWidth(72)
        self.page_buttons_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.layout_2.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        for button in (
            self.btn_new_account,
            self.btn_new_chat_number,
            self.btn_new_chat,
            self.btn_whatsapp_lock,
            self.btn_donations,
            self.btn_update_available,
            self.btn_mute,
            self.btn_downloads,
            self.btn_open_settings,
            self.sidebar.btn_more,
            self.sidebar.btn_profile,
            *self.sidebar.destination_buttons.values(),
        ):
            button.setMinimumSize(40, 40)
            button.setMaximumSize(40, 40)
            button.setIconSize(self.btn_open_settings.iconSize())

    def shutdown(self):
        """Libera explicitamente as páginas WebEngine antes do QApplication ser destruído."""
        if self._shutting_down:
            return
        self._shutting_down = True
        self._stop_watching_popover_clicks()
        self._close_update_popover()
        if self._account_selector is not None:
            self._account_selector.hide_selector()
        self.close_pages()

    # === Inicialização ===
    def _initialize(self):
        """Configura o navegador ao inicializar."""
        self._configure_flatpak_guidance()
        self._configure_signals()
        self._setup_grid_view()
        self._setup_donations_page()
        self.unified_sidebar = UnifiedSidebarController(self)
        self._load_users()
        self._select_default_page()
        self._update_user_menu()
        self.settings_sidebar()
        self.settings_integrated_account_selector()
        self._update_buttons(
            ThemeManager.get_current_theme(),
            ThemeManager.get_current_color_scheme()
        )
        self.pages.currentChanged.connect(
            lambda _index: self.unified_sidebar.apply()
        )
        self.unified_sidebar.apply()

    def _setup_grid_view(self):
        """Create the styled account overview page and sidebar entry point."""
        self.grid_view = BrowserGridView(self)

        self.pages.addWidget(self.grid_view)
        self.grid_page_index = self.pages.indexOf(self.grid_view)

        self.btn_grid_view = BrowserSidebarButton(
            parent=self.browser_sidebar,
        )
        self.btn_grid_view.setToolTip(_("Grid view"))
        self.btn_grid_view.clicked.connect(self.show_grid_view)

        idx = self.layout_2.indexOf(self.btn_donations)
        self.layout_2.insertWidget(idx, self.btn_grid_view)

    def _setup_donations_page(self):
        """Create the single native support page owned by browser navigation."""
        self.donations_page = DonationsPageController(self)
        self.donations_page.close_requested.connect(self.close_donations)
        self.pages.addWidget(self.donations_page)

    def _configure_signals(self):
        """Configura os sinais do widget."""
        self.btn_new_account.clicked.connect(lambda: self.add_new_user())
        self.btn_new_chat_number.clicked.connect(
            lambda: self.parent.new_chat_by_phone())
        self.btn_new_chat.clicked.connect(lambda: self.parent.new_chat())
        self.btn_whatsapp_lock.clicked.connect(self.request_native_app_lock)
        self.btn_donations.clicked.connect(self.show_donations)
        self.btn_mute.clicked.connect(self.parent.toggle_audio_muted)
        self.btn_downloads.clicked.connect(
            lambda: self.parent.show_downloads_menu(self.btn_downloads)
        )
        self.btn_update_available.clicked.connect(
            lambda: self.show_update_popover(focus_actions=True)
        )
        self.btn_update_available.pointer_entered.connect(
            self.show_update_popover
        )
        self.btn_update_available.pointer_exited.connect(
            self._schedule_update_popover_close
        )
        self.btn_update_available.focus_entered.connect(
            self.show_update_popover
        )
        self.btn_open_settings.clicked.connect(
            lambda: self.parent.open_settings())
        ThemeManager.instance().theme_changed.connect(self._update_buttons)

    def _ensure_update_popover(self):
        if self._update_popover is None:
            popover = UpdateAvailablePopover(self)
            popover.pointer_entered.connect(self._cancel_update_popover_close)
            popover.pointer_exited.connect(self._schedule_update_popover_close)
            popover.download_requested.connect(self.parent.open_update_website)
            popover.release_notes_requested.connect(
                self.parent.open_update_release_notes
            )
            popover.set_update_info(self._update_info)
            self._update_popover = popover
        return self._update_popover

    def _close_update_popover(self):
        if self._update_popover is not None:
            self._update_popover.close()

    def _update_popover_visible(self):
        return self._update_popover is not None and self._update_popover.isVisible()

    def set_update_available(self, info=None):
        """Reflect the shared update state in the passive sidebar action."""
        available = info is not None and info.available
        self._update_info = info if available else None
        if available:
            self._ensure_update_popover().set_update_info(self._update_info)
        elif self._update_popover is not None:
            self._update_popover.set_update_info(None)
        self.sidebar.set_update_available(
            info.latest_version if available else None
        )
        unified = getattr(self, "unified_sidebar", None)
        if unified is not None:
            unified.apply()

    def update_available(self):
        """Whether the sidebar should offer the update action."""
        return self._update_info is not None

    # === Barra lateral de coluna única ===
    def set_unified_sidebar_enabled(self, enabled: bool):
        """Turn the single-column sidebar on or off for every account."""
        self.unified_sidebar.set_enabled(enabled)
        for runtime in self._active_runtimes():
            setter = getattr(runtime.page, "set_unified_sidebar_enabled", None)
            if callable(setter):
                setter(bool(enabled))

    def set_downloads_active(self, active: bool):
        """Show the contextual Downloads action while downloads run."""
        self.unified_sidebar.set_downloads_active(active)

    def downloads_anchor(self):
        """Visible widget the downloads popover opens next to."""
        if not self.unified_sidebar.enabled:
            return self.btn_downloads
        return self.unified_sidebar.downloads_anchor()

    def show_downloads(self, anchor):
        self.parent.show_downloads_menu(anchor)

    def show_update_popover(self, focus_actions=False):
        """Show release details beside the update tag without blocking the UI."""
        self._cancel_update_popover_close()
        result = self._ensure_update_popover().popup_for(
            self.btn_update_available,
            focus_actions=focus_actions,
        )
        if self._update_popover.isVisible():
            self._watch_popover_clicks()
        return result

    def _watch_popover_clicks(self):
        app = QApplication.instance()
        if app is not None and not self._popover_click_filter_installed:
            app.installEventFilter(self)
            self._popover_click_filter_installed = True

    def _stop_watching_popover_clicks(self):
        if not self._popover_click_filter_installed:
            return
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        self._popover_click_filter_installed = False

    def _schedule_update_popover_close(self):
        if self._update_popover_visible():
            self._update_popover_close_timer.start()

    def _cancel_update_popover_close(self):
        self._update_popover_close_timer.stop()

    def _handle_application_state_changed(self, state):
        if state != Qt.ApplicationState.ApplicationActive:
            self._close_update_popover()

    def eventFilter(self, watched, event):
        if not self._update_popover_visible():
            # Closed by a timer, Escape or focus loss: stop filtering.
            self._stop_watching_popover_clicks()
            return False
        if (
            event.type() == QEvent.Type.MouseButtonPress
            and hasattr(event, "globalPosition")
        ):
            position = event.globalPosition().toPoint()
            over_button = self.btn_update_available.rect().contains(
                self.btn_update_available.mapFromGlobal(position)
            )
            over_popover = self._update_popover.rect().contains(
                self._update_popover.mapFromGlobal(position)
            )
            if not over_button and not over_popover:
                self._update_popover.close()
        return super().eventFilter(watched, event)

    def _update_buttons(self, _current_theme, current_color_scheme):
        theme = SystemIcon.Type[current_color_scheme.name]
        self.__set_button_icons(theme)

    def _configure_flatpak_guidance(self):
        if not SetupManager._is_flatpak:
            return

        self.btn_flatpak_help = BrowserSidebarButton(
            parent=self.browser_sidebar,
        )
        self.btn_flatpak_help.setMinimumSize(40, 40)
        self.btn_flatpak_help.setMaximumSize(40, 40)
        self.btn_flatpak_help.setText("")
        self.btn_flatpak_help.setIconSize(self.btn_open_settings.iconSize())
        self.btn_flatpak_help.setToolTip(_("Flatpak sandbox help"))
        self.btn_flatpak_help.clicked.connect(
            self._show_flatpak_sandbox_popover)
        self.layout_2.insertWidget(4, self.btn_flatpak_help)

    def _show_flatpak_sandbox_popover(self):
        """
        Exibe um alerta manual sobre permissões Flatpak.
        """
        command = "flatpak override --user --filesystem=home com.rtosta.zapzap"

        def _open_flatseal_with_fallback():
            """
            Tenta abrir a página do Flatseal.
            Caso falhe, copia o link para o clipboard.
            """
            flatseal_url = QUrl(
                "https://flathub.org/apps/com.github.tchx84.Flatseal")
            opened = QDesktopServices.openUrl(flatseal_url)

            if not opened:
                QApplication.clipboard().setText(flatseal_url.toString())

        action = AlertManager.action_dialog(
            self,
            _("Flatpak sandbox"),
            _("ZapZap is running in Flatpak sandbox."),
            _(
                "Some features like opening files or drag-and-drop may require "
                "additional permissions."
            ),
            AlertManager.warning_icon,
            (
                ("instructions", _("Instructions"), AlertManager.action_role),
                ("copy", _("Copy command"), AlertManager.action_role),
                ("close", _("Close"), AlertManager.reject_role),
            ),
            "close",
        )

        if action == "instructions":
            _open_flatseal_with_fallback()
        elif action == "copy":
            QApplication.clipboard().setText(command)

    def _load_users(self):
        """Register every user and eagerly start only enabled accounts."""
        if self._user_provider is None:
            self._create_user_in_first_access()
            users = User.select()
        else:
            users = self._user_provider()

        single_process = User.is_single_process_mode()
        active_assigned = False
        extra_enabled_disabled = False
        for user in users:
            if single_process and user.enable:
                if active_assigned:
                    user.enable = False
                    if hasattr(user, "save"):
                        user.save()
                    extra_enabled_disabled = True
                else:
                    active_assigned = True
            self._add_page(user)

        if extra_enabled_disabled:
            AlertManager.single_process_account_limit(self)

    def _create_user_in_first_access(self):
        """Cria o usuário no primeiro acesso."""
        # Não há usuários criados
        if User.count_users() == 0:
            User.create_new_user(icon=UserIcon.ICON_DEFAULT)

    def _select_default_page(self):
        """Seleciona a primeira página habilitada como padrão."""
        button, page = self._find_button_and_page_enabled()
        if button and page:
            self.switch_to_page(page, button)
        elif hasattr(self, "grid_view"):
            self.show_grid_view()

    def add_new_user(self, new_user=None):
        """Adiciona um novo usuário e cria a página correspondente."""
        if User.is_single_process_mode() and len(self._accounts) >= 1:
            AlertManager.limit_users(self)
            return

        if not new_user:
            new_user = User.create_new_user()

        if new_user:
            self._add_page(new_user)
            self._ensure_valid_selection()
            self._update_user_menu()
        else:
            AlertManager.limit_users(self)

    # === Gerenciamento de Páginas ===

    def _add_page(self, user: User):
        """Register an account, creating a WebView only when it is enabled."""
        existing = self._accounts.get(user.id)
        if existing is not None:
            existing.user = user
            existing.button.user = user
            if user.enable and existing.page is None:
                self._create_webview(existing)
            return existing

        self.page_count += 1
        page_index = self.page_count
        page_button = BrowserPageButton(user, page_index)
        page_button.clicked.connect(
            lambda _checked=False, user_id=user.id: (
                self._handle_account_button_click(user_id)
            )
        )
        page_button.setObjectName(f"page_button_{page_index}")
        page_button.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu)
        page_button.customContextMenuRequested.connect(
            lambda position, button=page_button: (
                self._show_page_button_context_menu(button, position)
            )
        )

        self.page_buttons_layout.addWidget(page_button)
        unified = getattr(self, "unified_sidebar", None)
        if unified is not None:
            unified.decorate_account_button(page_button)
        runtime = AccountRuntime(user, page_button, page_index)
        self._accounts[user.id] = runtime
        if user.enable:
            self._create_webview(runtime)
        return runtime

    def _create_webview(self, runtime: AccountRuntime):
        """Create exactly one WebView for an enabled registry entry."""
        if (
            self._shutting_down
            or not runtime.user.enable
            or runtime.state is AccountLifecycle.REMOVED
        ):
            return None
        if runtime.page is not None:
            return runtime.page

        page = None
        try:
            page = self._webview_factory(runtime.user, runtime.position)
            set_muted = getattr(page, "set_audio_muted", None)
            if callable(set_muted):
                set_muted(SystemSettings().audio_muted)
            set_tone = getattr(page, "set_notification_sound_suppressed", None)
            if callable(set_tone):
                set_tone(self._notification_sound_suppressed)
            page.update_button_signal.connect(
                lambda _position, count, entry=runtime: (
                    self._update_runtime_notifications(entry, count)
                )
            )
            navigation_changed = getattr(page, "native_navigation_changed", None)
            if navigation_changed is not None:
                navigation_changed.connect(
                    lambda _state, entry=runtime: (
                        self._native_navigation_changed(entry)
                    )
                )
            selector_requested = getattr(page, "integrated_selector_requested", None)
            if selector_requested is not None:
                selector_requested.connect(
                    lambda rect, entry=runtime: self._open_integrated_selector(entry, rect)
                )
            self.pages.addWidget(page)
        except Exception:
            runtime.state = AccountLifecycle.ERROR
            logger.exception(
                "Failed to create WebEngine page for account id=%s; "
                "the account can be retried independently",
                runtime.user.id,
            )
            if page is not None:
                try:
                    page.shutdown()
                    page.close()
                    page.deleteLater()
                except Exception:
                    logger.exception(
                        "Failed to dispose a partially created WebEngine page"
                    )
            return None
        runtime.page = page
        runtime.state = AccountLifecycle.ACTIVE
        return page

    def _native_navigation_changed(self, runtime):
        """Ignore late signals from a disposed page generation."""
        if self._shutting_down or self._accounts.get(runtime.user.id) is not runtime:
            return
        if runtime.page is not None:
            self.unified_sidebar.page_state_changed(runtime.page)

    def _destroy_webview(self, runtime: AccountRuntime, *, disabled=False,
                         remove_files=False):
        """Detach and dispose the current WebView at most once."""
        page = runtime.page
        if page is None:
            if disabled:
                runtime.state = AccountLifecycle.DISABLED
            return None

        runtime.page = None
        runtime.state = (
            AccountLifecycle.DISABLED if disabled
            else AccountLifecycle.REMOVED
        )
        if self._last_active_webview is page:
            self._last_active_webview = None
        probe.record("remove_widget", page)
        self.pages.removeWidget(page)
        if disabled:
            page.disable_page()
        else:
            page.shutdown()
        if remove_files:
            page.remove_files()
        probe.record("close_view", page)
        page.close()
        page.setParent(None)
        probe.record("delete_later", page)
        page.deleteLater()
        return page

    def disable_page(self, user: User):
        """Habilita ou desabilita uma página com base no status do usuário."""
        runtime = self._accounts.get(user.id)
        if runtime is None or runtime.state is AccountLifecycle.REMOVED:
            return
        if (
            user.enable
            and User.is_single_process_mode()
            and any(
                entry.user.id != user.id and entry.page is not None
                for entry in self._accounts.values()
            )
        ):
            user.enable = False
            if hasattr(user, "save"):
                user.save()
            runtime.user = user
            runtime.button.user = user
            AlertManager.limit_users(self)
            return
        runtime.user = user
        runtime.button.user = user
        was_current = self.pages.currentWidget() is runtime.page
        if user.enable:
            runtime.button.show()
            self._create_webview(runtime)
        else:
            self._destroy_webview(runtime, disabled=True)
            runtime.button.update_notifications(0)
        if was_current:
            self._select_default_page()
        else:
            self._ensure_valid_selection()
        self._update_total_notifications()
        self._update_user_menu()

    def delete_page(self, user: User):
        """Remove uma página e seu botão correspondente."""
        runtime = self._accounts.get(user.id)
        if runtime is None:
            return
        was_current = self.pages.currentWidget() is runtime.page
        page = self._destroy_webview(runtime, remove_files=True)
        if page is None:
            self._webview_factory.remove_user_files(user.id)

        runtime.state = AccountLifecycle.REMOVED
        runtime.button.close()
        runtime.button.deleteLater()
        del self._accounts[user.id]
        if was_current:
            self._select_default_page()
        else:
            self._ensure_valid_selection()
        self._update_total_notifications()
        self._update_user_menu()

    def update_icons_page_button(self, user: User):
        """Atualiza os ícones de um botão específico com base no usuário."""
        runtime = self._accounts.get(user.id)
        if runtime:
            runtime.user = user
            runtime.button.user = user
            if runtime.page:
                runtime.page.user = user

        self._update_user_menu()

    def account_runtimes(self):
        """Read the current registry without constructing account pages."""
        return tuple(self._accounts.values())

    def _update_user_menu(self):
        """Constroi o menu de usuários na barra de menu da janela principal."""
        # Reinicia o menu de usuários
        self.accounts_changed.emit()
        self.parent.menuUsers.clear()

        # Adiciona a opção para criar um novo usuário
        new_action = QAction(_("New account"), self)
        new_action.triggered.connect(lambda: self.add_new_user())
        new_action.setShortcut("Ctrl+U")
        self.parent.menuUsers.addAction(new_action)
        self.parent.menuUsers.addSeparator()

        # Adiciona ações para cada botão habilitado
        enabled_accounts = (
            runtime for runtime in self._accounts.values()
            if runtime.user.enable
        )
        for count, runtime in enumerate(enabled_accounts, start=1):
            button = runtime.button
            # Define os itens da barra de menu Usuários
            label = (
                button.user.name
                if button.user.name != ""
                else _("Account {}").format(count)
            )
            new_action = QAction(label, self)
            new_action.setShortcut(f'Ctrl+{count}')
            new_action.triggered.connect(
                lambda _checked=False, user_id=runtime.user.id: (
                    self.activate_account(user_id)
                )
            )
            self.parent.menuUsers.addAction(new_action)

    # === Funções Auxiliares ===

    def _find_button_and_page_enabled(self):
        """Busca o primeiro botão e página habilitados."""
        for runtime in self._accounts.values():
            if runtime.user.enable and runtime.page is not None:
                return runtime.button, runtime.page
        return None, None

    def _active_runtimes(self) -> Iterator[AccountRuntime]:
        return (
            runtime for runtime in self._accounts.values()
            if runtime.state is AccountLifecycle.ACTIVE
            and runtime.page is not None
        )

    def webview_for_user_id(self, user_id):
        runtime = self._accounts.get(user_id)
        return runtime.page if runtime else None

    def _ensure_valid_selection(self):
        current = self.pages.currentWidget()
        if any(runtime.page is current for runtime in self._active_runtimes()):
            return
        self._select_default_page()

    def _runtime_for_page(self, page):
        for runtime in self._accounts.values():
            if runtime.page is page:
                return runtime
        return None

    # === Ações do Navegador ===
    def activate_account(self, user_id):
        """Activate an account through its stable persisted identifier."""
        runtime = self._accounts.get(user_id)
        if runtime is None or not runtime.user.enable:
            return False
        page = self._create_webview(runtime)
        if page is None:
            return False
        self.switch_to_page(page, runtime.button)
        return True

    def switch_to_page(self, page: WebView,
                       button: Optional[BrowserPageButton] = None):
        """Alterna para a página selecionada e ajusta os estilos dos botões."""
        runtime = self._runtime_for_page(page)
        if runtime is None or runtime.state is not AccountLifecycle.ACTIVE:
            return False
        button = button or runtime.button
        self._reset_button_styles()
        self.pages.setCurrentWidget(page)
        self._last_active_webview = page

        page.page().show_toast(page.user.name if page.user.name !=
                               "" else _("Account {}").format(page.page_index))
        button.selected()
        self.accounts_changed.emit()
        return True

    def _handle_account_button_click(self, user_id):
        """Trata o clique no botão da conta, preservando contas desativadas visíveis."""
        runtime = self._accounts.get(user_id)
        if runtime is None:
            return
        button = runtime.button
        if not button.user.enable:
            action = AlertManager.action_dialog(
                self,
                _("Account disabled"),
                _("This account is disabled."),
                _(
                    "You can reactivate it now or use the right-click menu to "
                    "manage this account."
                ),
                AlertManager.information_icon,
                (
                    ("activate", _("Activate"), AlertManager.accept_role),
                    ("dismiss", _("Not now"), AlertManager.reject_role),
                ),
                "dismiss",
            )

            if action == "activate":
                CardUser.set_user_enabled(button.user, True)
                self.activate_account(user_id)
            return

        self.activate_account(user_id)

    def _show_page_button_context_menu(self, button: BrowserPageButton, position):
        """Exibe no botão da conta o menu com as opções do CardUser."""
        if self._account_context_menu is not None:
            self._account_context_menu.close()
        menu = CardUser.create_page_button_context_menu(self, button.user)
        self._account_context_menu = menu
        menu.destroyed.connect(
            lambda _object=None, popup=menu: (
                self._clear_account_context_menu(popup)
            )
        )
        menu.popup(button.mapToGlobal(position))

    def _clear_account_context_menu(self, menu):
        if self._account_context_menu is menu:
            self._account_context_menu = None

    def close_pages(self):
        """Fecha e limpa todas as páginas existentes."""
        self.grid_view.clear_cards()
        for runtime in list(self._accounts.values()):
            self._destroy_webview(runtime)
            runtime.button.close()
            runtime.button.deleteLater()
            runtime.state = AccountLifecycle.REMOVED
        self._accounts.clear()
        self._last_active_webview = None
        self._update_total_notifications()

    def reload_pages(self):
        """Recarrega todas as páginas existentes."""
        for runtime in self._active_runtimes():
            page = runtime.page
            page.load_page()

    def close_conversations(self):
        """Fecha todas as conversas abertas."""
        for runtime in self._active_runtimes():
            runtime.page.close_conversation()

    def set_audio_muted(self, muted: bool) -> None:
        """Apply one application-wide audio state to every live account."""
        for runtime in self._active_runtimes():
            setter = getattr(runtime.page, "set_audio_muted", None)
            if callable(setter):
                setter(bool(muted))

    def set_notification_sound_suppressed(self, suppressed: bool) -> None:
        """Silence the message tone of every live account (not persisted)."""
        self._notification_sound_suppressed = bool(suppressed)
        for runtime in self._active_runtimes():
            setter = getattr(
                runtime.page, "set_notification_sound_suppressed", None
            )
            if callable(setter):
                setter(self._notification_sound_suppressed)

    def set_resizable_chat_list_enabled(self, enabled: bool) -> None:
        """Apply the chat list resizing preference to every live account."""
        for runtime in self._active_runtimes():
            setter = getattr(runtime.page, "set_resizable_chat_list_enabled", None)
            if callable(setter):
                setter(bool(enabled))

    def compact_chat_list(self) -> None:
        """Move every live chat list to its minimum width."""
        for runtime in self._active_runtimes():
            runtime.page.compact_chat_list()

    def current_webview(self):
        current = self.pages.currentWidget()
        if self._runtime_for_page(current):
            return current
        if self._runtime_for_page(self._last_active_webview):
            return self._last_active_webview
        return None

    def request_native_app_lock(self):
        """Forward WhatsApp Web's native app-lock shortcut to one account."""
        if self._shutting_down:
            logger.info(
                "WhatsApp app lock was not requested: the browser is shutting "
                "down"
            )
            return False
        return request_whatsapp_app_lock(self.current_webview())

    def show_grid_view(self):
        """Display native account cards without rendering any WebView."""
        cols = max(1, self._appearance_settings.grid_columns)
        self.grid_view.render_accounts(
            list(self._accounts.values()),
            self._handle_account_button_click,
            cols,
        )

        self._reset_button_styles()
        self.pages.setCurrentIndex(self.grid_page_index)

    def show_donations(self):
        """Select the native donations route without navigating any WebView."""
        old_page = self.pages.currentWidget()
        if old_page is not self.donations_page:
            self._page_before_donations = old_page
        if old_page is self.grid_view:
            self.grid_view.clear_cards()

        self._reset_button_styles()
        self.pages.setCurrentWidget(self.donations_page)
        self.btn_donations.setChecked(True)
        self.donations_page.setFocus(Qt.FocusReason.OtherFocusReason)
        return self.donations_page

    def close_donations(self):
        """Return to the page shown before the donations route was opened."""
        previous_page = self._page_before_donations
        self._page_before_donations = None

        if previous_page is self.grid_view:
            self.show_grid_view()
            return self.grid_view

        runtime = self._runtime_for_page(previous_page)
        if runtime is not None and runtime.state is AccountLifecycle.ACTIVE:
            self.switch_to_page(previous_page, runtime.button)
            return previous_page

        last_runtime = self._runtime_for_page(self._last_active_webview)
        if last_runtime is not None and last_runtime.state is AccountLifecycle.ACTIVE:
            self.switch_to_page(self._last_active_webview, last_runtime.button)
            return self._last_active_webview

        self.show_grid_view()
        return self.grid_view

    def update_spellcheck(self):
        for runtime in self._active_runtimes():
            page = runtime.page
            try:
                page.configure_spellcheck()
            except Exception as error:
                logger.warning(f"Unable to update spellcheck for one profile: {error}")

    # === Notificações ===
    def _update_runtime_notifications(self, runtime, number_notifications):
        """Ignore late signals emitted by a disposed runtime generation."""
        if self._accounts.get(runtime.user.id) is not runtime:
            return
        self.update_account_notifications(
            runtime.user.id, number_notifications
        )

    def update_account_notifications(self, user_id, number_notifications):
        """Update unread state through the stable account identifier."""
        runtime = self._accounts.get(user_id)
        if runtime is None:
            return
        # WhatsApp rewrites the title far more often than the count changes.
        # The button holds the count last sent to the tray and the selector;
        # a new button, or one reset when its account is disabled, holds 0.
        if runtime.button.number_notifications == number_notifications:
            return
        runtime.button.update_notifications(number_notifications)
        self._update_total_notifications()

    def _update_total_notifications(self):
        """Atualiza o total de notificações no SysTrayManager."""
        total_notifications = sum(
            runtime.button.number_notifications
            for runtime in self._active_runtimes()
        )
        SysTrayManager.set_number_notifications(total_notifications)
        self.accounts_changed.emit()

    # === Estilo e Interface ===
    def _reset_button_styles(self):
        """Reseta os estilos de todos os botões."""
        for runtime in self._accounts.values():
            runtime.button.unselected()
        self.btn_donations.setChecked(False)

    def __set_button_icons(self, theme):
        """Define os ícones dos botões com base no tema."""
        self.btn_new_account.setIcon(SystemIcon.get_icon("new_account", theme))
        self.btn_open_settings.setIcon(
            SystemIcon.get_icon("open_settings", theme))
        self.btn_new_chat.setIcon(SystemIcon.get_icon("new_chat", theme))
        self.btn_new_chat_number.setIcon(
            SystemIcon.get_icon("new_chat_number", theme))
        self.btn_whatsapp_lock.setIcon(
            SystemIcon.get_icon("whatsapp_lock", theme))
        self.btn_donations.setIcon(
            SystemIcon.get_icon("donation_heart", theme))
        self.btn_update_available.setIcon(
            SystemIcon.get_icon("update_available", theme))
        self.btn_downloads.setIcon(SystemIcon.get_icon("download", theme))
        self.sidebar.btn_more.setIcon(SystemIcon.get_icon("more", theme))
        self.sidebar.btn_profile.setIcon(
            SystemIcon.get_icon("nav_profile", theme))
        for destination, button in self.sidebar.destination_buttons.items():
            button.setIcon(SystemIcon.get_icon(f"nav_{destination}", theme))
        if hasattr(self, "btn_flatpak_help"):
            self.btn_flatpak_help.setIcon(
                SystemIcon.get_icon("flatpak_help", theme))

        # Reusing the existing users group icon for grid view for simplicity
        try:
            self.btn_grid_view.setIcon(SystemIcon.get_icon("view_grid", theme))
        except:
            self.btn_grid_view.setIcon(SystemIcon.get_icon("new_chat", theme))

    def settings_sidebar(self):
        """Mostra ou esconde a barra lateral"""
        self.set_sidebar_visible(
            self._appearance_settings.browser_sidebar_visible,
            animated=False,
        )

    def settings_integrated_account_selector(self):
        """Apply the persisted Quick Access preference for the selector."""
        self.set_integrated_account_selector_enabled(
            self._appearance_settings.integrated_account_selector_enabled,
        )

    def set_integrated_account_selector_enabled(self, enabled: bool):
        """Apply the preference independently of native sidebar visibility."""
        enabled = bool(enabled)
        self._integrated_account_selector_enabled = enabled
        if enabled:
            self.account_selector.show_selector()
            self._refresh_integrated_selector()
            return
        if self._account_selector is not None:
            self._account_selector.hide_selector()
            self._account_selector.set_accounts([])
        self._push_integrated_selector_disabled()

    def _push_integrated_selector_disabled(self):
        if self._shutting_down:
            return
        for runtime in self._active_runtimes():
            setter = getattr(runtime.page, "set_integrated_selector_state", None)
            if callable(setter):
                setter(False, False)

    def _integrated_selection_changed(self, *_args):
        if self._account_selector is not None:
            self._account_selector.hide()
        self._refresh_integrated_selector()

    def _refresh_integrated_selector(self):
        if self._shutting_down or not getattr(
            self, "_integrated_account_selector_enabled", False
        ):
            return
        current = self.pages.currentWidget()
        runtimes = self.account_runtimes()
        entries = []
        unread_account_ids = set()
        for runtime in runtimes:
            enabled = bool(runtime.user.enable)
            unread_count = (
                runtime.button.number_notifications if enabled else 0
            )
            if enabled and unread_count > 0:
                unread_account_ids.add(runtime.user.id)
            entries.append(
                FloatingAccountEntry(
                    runtime.user.id,
                    runtime.user.name or _("Account {}").format(
                        runtime.position
                    ),
                    unread_count,
                    runtime.page is not None and runtime.page is current,
                    runtime.user.icon,
                    enabled,
                )
            )
        self.account_selector.set_accounts(entries)
        unread_account_count = len(unread_account_ids)
        for runtime in self._active_runtimes():
            setter = getattr(runtime.page, "set_integrated_selector_state", None)
            if not callable(setter):
                continue
            has_other_unread = unread_account_count > (
                1 if runtime.user.id in unread_account_ids else 0
            )
            setter(True, has_other_unread)

    def _open_integrated_selector(self, runtime, rect):
        if (
            self._shutting_down
            or self._accounts.get(runtime.user.id) is not runtime
            or runtime.page is None
            or runtime.page is not self.pages.currentWidget()
            or not getattr(self, "_integrated_account_selector_enabled", False)
            or getattr(self, "_account_selector", None) is None
            or not self._account_selector.is_selector_visible()
        ):
            return
        self._refresh_integrated_selector()
        self._account_selector.popup_for(rect)

    def set_sidebar_visible(self, visible: bool, animated: bool = True):
        visible = bool(visible)
        if not visible:
            self._close_update_popover()
        if self._sidebar_animation_group:
            self._sidebar_animation_group.stop()
            self._sidebar_animation_group = None

        current_width = self.browser_sidebar.maximumWidth()
        is_expanded = current_width > 0
        is_visible = self.browser_sidebar.isVisible()
        if visible == is_expanded and visible == is_visible:
            return

        target_width = self._sidebar_expanded_width if visible else 0

        if not animated:
            if visible:
                self.browser_sidebar.show()
            self.browser_sidebar.setMinimumWidth(target_width)
            self.browser_sidebar.setMaximumWidth(target_width)
            if not visible:
                self.browser_sidebar.hide()
            return

        if visible:
            self.browser_sidebar.show()

        self._animate_sidebar_width(
            current_width,
            target_width,
            on_finished=(lambda: self.browser_sidebar.hide()
                         ) if not visible else None,
        )

    def _animate_sidebar_width(self, start_width: int, end_width: int, on_finished=None):
        min_animation = QPropertyAnimation(
            self.browser_sidebar, b"minimumWidth", self)
        min_animation.setDuration(180)
        min_animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        min_animation.setStartValue(start_width)
        min_animation.setEndValue(end_width)

        max_animation = QPropertyAnimation(
            self.browser_sidebar, b"maximumWidth", self)
        max_animation.setDuration(180)
        max_animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        max_animation.setStartValue(start_width)
        max_animation.setEndValue(end_width)

        group = QParallelAnimationGroup(self)
        group.addAnimation(min_animation)
        group.addAnimation(max_animation)

        def _on_finished():
            self._sidebar_animation_group = None
            if on_finished:
                on_finished()

        group.finished.connect(_on_finished)
        self._sidebar_animation_group = group
        group.start()
