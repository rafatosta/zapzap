"""Controller for the permissions settings page."""

from functools import partial

from PyQt6.QtCore import QSignalBlocker, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QApplication

from zapzap.core.config.settings.permissions import PermissionSettings
from zapzap.ui.components import SettingsRestartBar

from zapzap.features.settings.pages.permissions.model import PermissionsSettingsModel
from zapzap.features.settings.pages.permissions.view import PermissionsSettingsView


class PermissionsSettingsController(PermissionsSettingsView):
    """Coordinates WebEngine permission settings persistence."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.model = PermissionsSettingsModel()
        self._initialize()

    def _initialize(self):
        self._configure_ui()
        self._load_settings()
        self._restart_baseline = self._screen_sharing_state()
        self._connect_signals()

    def _configure_ui(self):
        self.configure_flatpak(self.model.is_flatpak())

    def _load_settings(self):
        for permission_id, row in self.permission_rows.items():
            row.checkbox.setChecked(self.model.is_enabled(permission_id))

        self.flatpak_command_input.setText(self.model.FLATPAK_OVERRIDE_COMMAND)
        self._update_global_permission_actions()

    def _connect_signals(self):
        self.btn_copy_flatpak_command.clicked.connect(
            lambda: QApplication.clipboard().setText(
                self.model.FLATPAK_OVERRIDE_COMMAND
            )
        )
        self.btn_open_flatseal.clicked.connect(
            lambda: QDesktopServices.openUrl(
                QUrl("https://flathub.org/apps/com.github.tchx84.Flatseal")
            )
        )
        self.restart_bar.restart_requested.connect(self._restart_required)
        self.btn_allow_all.clicked.connect(
            lambda: self._set_all_permissions(True)
        )
        self.btn_remove_all.clicked.connect(
            lambda: self._set_all_permissions(False)
        )

        for permission_id, row in self.permission_rows.items():
            row.checkbox.toggled.connect(
                partial(self._on_permission_toggled, permission_id)
            )

    def _on_permission_toggled(self, permission_id: str, enabled: bool) -> None:
        self._persist_permission_state(permission_id, enabled)
        self._update_global_permission_actions()

    def _persist_permission_state(
        self,
        permission_id: str,
        enabled: bool,
    ) -> None:
        self.model.set_enabled(permission_id, enabled)

    def _set_all_permissions(self, enabled: bool) -> None:
        for permission_id, row in self.permission_rows.items():
            # Screen sharing changes the graphics setup of the whole app at
            # startup, so "Allow all" never turns it on; "Remove all" does
            # turn it off.
            if enabled and permission_id in self._opt_in_permissions():
                continue
            checkbox = row.checkbox
            if checkbox.isChecked() == enabled:
                continue

            blocker = QSignalBlocker(checkbox)
            checkbox.setChecked(enabled)
            self._persist_permission_state(permission_id, enabled)
            del blocker

        self._update_global_permission_actions()

    def _screen_sharing_state(self) -> bool:
        # Screen capture is decided once at startup (SetupManager), so
        # changing whether it exists at all needs a full restart.
        return any(
            self.permission_rows[permission_id].checkbox.isChecked()
            for permission_id in PermissionSettings.SCREEN_SHARING_PERMISSIONS
        )

    def _update_restart_requirement(self) -> None:
        changed = self._screen_sharing_state() != self._restart_baseline
        self.set_restart_required(
            SettingsRestartBar.APPLICATION if changed else None
        )

    def _restart_required(self, restart_kind):
        QApplication.instance().restartApplication()

    @staticmethod
    def _opt_in_permissions() -> tuple[str, ...]:
        return PermissionSettings.SCREEN_SHARING_PERMISSIONS

    def _update_global_permission_actions(self) -> None:
        states = [
            row.checkbox.isChecked()
            for row in self.permission_rows.values()
        ]
        allow_all_states = [
            row.checkbox.isChecked()
            for permission_id, row in self.permission_rows.items()
            if permission_id not in self._opt_in_permissions()
        ]
        self.btn_allow_all.setEnabled(not all(allow_all_states))
        if hasattr(self, "_restart_baseline"):
            self._update_restart_requirement()
        self.btn_remove_all.setEnabled(any(states))
