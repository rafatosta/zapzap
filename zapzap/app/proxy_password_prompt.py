"""Ask for a proxy password that the user chose not to remember."""

from __future__ import annotations

from collections.abc import Callable
from gettext import gettext as _

from PyQt6.QtWidgets import QDialog, QInputDialog, QLineEdit

from zapzap.core.environment.proxy_manager import ProxyManager


def _ask_with_dialog(user: str, server: str) -> str:
    dialog = QInputDialog()
    dialog.setWindowTitle(_("Enter proxy password"))
    dialog.setLabelText(
        _("Enter the proxy password for {user} on {server}.").format(
            user=user,
            server=server,
        )
    )
    dialog.setTextEchoMode(QLineEdit.EchoMode.Password)
    dialog.setCancelButtonText(_("Skip"))
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return ""
    return dialog.textValue()


def ask_for_proxy_password(
    ask: Callable[[str, str], str] = _ask_with_dialog,
) -> bool:
    """Ask once per run; return whether a password was entered.

    Qt WebEngine answers every proxy challenge with the application proxy's
    credentials when host and port match, so one password set before the
    first profile serves every account.
    """
    request = ProxyManager.session_password_request()
    if request is None:
        return False
    password = ask(*request)
    if not password:
        return False
    ProxyManager.set_session_password(password)
    return True
