"""Let files dragged from outside the Flatpak sandbox's shared folders reach WhatsApp Web.

Qt WebEngine reads the paths of an external drag when it enters the view
(``WebContentsAdapter::enterDrag``) and drops those same paths, whatever the
drop event carries. Inside the sandbox a host path outside the shared folders
cannot be read, so the page receives an empty file and WhatsApp refuses it.
File managers that support the document portal, such as Dolphin, add a
FileTransfer key to the drag; ``RetrieveFiles`` turns it into paths under
``/run/user/<uid>/doc`` that the sandbox can read.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable

from PyQt6.QtCore import QMimeData, QUrl
from PyQt6.QtDBus import QDBus, QDBusConnection, QDBusMessage

logger = logging.getLogger(__name__)

# The second name is the one GTK 3 used before the portal settled on the first.
PORTAL_FORMATS = ("application/vnd.portal.filetransfer", "application/vnd.portal.files")
# The GUI thread waits for the portal while the file manager waits for the drag's answer.
RETRIEVE_TIMEOUT_MS = 1000


def _readable(path: str) -> bool:
    return os.access(path, os.R_OK)


def portal_key(mime: QMimeData) -> str | None:
    for mime_format in PORTAL_FORMATS:
        if mime.hasFormat(mime_format):
            key = bytes(mime.data(mime_format)).decode("utf-8", "replace").strip("\0")
            if key:
                return key
    return None


def retrieve_files(key: str) -> list[str] | None:
    """Ask the document portal for sandbox paths of a drag's files; None on failure."""
    bus = QDBusConnection.sessionBus()
    if not bus.isConnected():
        logger.warning("No session bus to retrieve dragged files from the document portal")
        return None
    message = QDBusMessage.createMethodCall(
        "org.freedesktop.portal.Documents",
        "/org/freedesktop/portal/documents",
        "org.freedesktop.portal.FileTransfer",
        "RetrieveFiles",
    )
    message.setArguments([key, {}])
    reply = bus.call(message, QDBus.CallMode.Block, RETRIEVE_TIMEOUT_MS)
    if reply.type() != QDBusMessage.MessageType.ReplyMessage or not reply.arguments():
        logger.warning(
            "The document portal did not return the dragged files: %s %s",
            reply.errorName(),
            reply.errorMessage(),
        )
        return None
    return [str(path) for path in reply.arguments()[0]]


class PortalFileDrop:
    """Decides what Qt WebEngine sees of an external drag, one drag at a time."""

    def __init__(
        self,
        retrieve: Callable[[str], list[str] | None] = retrieve_files,
        readable: Callable[[str], bool] = _readable,
    ):
        self._retrieve = retrieve
        self._readable = readable
        self._key = None
        self._resolved = None

    def resolve(self, mime: QMimeData) -> QMimeData | None:
        """Return mime itself, a copy with readable paths, or None to refuse the drag."""
        local_files = [url.toLocalFile() for url in mime.urls() if url.isLocalFile()]
        if all(self._readable(path) for path in local_files):
            return mime
        key = portal_key(mime)
        if key is None:
            return None
        # Qt repeats leave and enter while one drag crosses the view's
        # children, so the portal is asked once per drag, even when it fails:
        # a portal that times out blocks the window once, not at every enter.
        if key != self._key:
            paths = self._retrieve(key)
            self._key = key
            self._resolved = None
            if paths and all(self._readable(path) for path in paths):
                self._resolved = QMimeData()
                self._resolved.setUrls([QUrl.fromLocalFile(path) for path in paths])
        return self._resolved
