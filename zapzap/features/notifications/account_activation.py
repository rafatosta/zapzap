"""Bring an account to the front when the user clicks one of its notifications.

Every notification backend used to look up the main window through
``QApplication.instance().getWindow()`` and call the browser itself. This
module is now the only place that knows how a click reaches the window and
the account, so backends only pass the account id.
"""

from __future__ import annotations

from typing import Callable, Optional

from PyQt6.QtWidgets import QApplication


def main_window():
    """Return the main ZapZap window, or ``None`` while there is none."""
    application = QApplication.instance()
    get_window = getattr(application, "getWindow", None)
    return get_window() if callable(get_window) else None


def present_window(window, _activation_token: Optional[str] = None) -> None:
    """Show, raise and activate ``window`` (Windows and macOS)."""
    window.show()
    window.raise_()
    window.activateWindow()


def activate_account(
    account_id,
    activation_token: Optional[str] = None,
    *,
    present: Callable = present_window,
) -> bool:
    """Present the main window and select ``account_id`` when it is not None.

    ``present`` receives the window and the activation token; Linux backends
    pass ``window_activation.activate_window`` to honour XDG activation.
    Returns False, doing nothing, when there is no main window.
    """
    window = main_window()
    if not window:
        return False
    present(window, activation_token)
    if account_id is not None:
        window.browser.activate_account(account_id)
    return True
