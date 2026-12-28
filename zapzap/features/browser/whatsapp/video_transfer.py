"""Collect one video that WhatsApp Web sends over the bridge in pieces.

The data comes from the page, so nothing about it is trusted: pieces must be
contiguous, the total size is limited and the result must be an MP4. The
video stays in memory and is never written to disk here.
"""

from __future__ import annotations

import base64
import binascii
from typing import Optional

MAX_VIDEO_BYTES = 256 * 1024 * 1024


class VideoTransfer:
    """At most one video at a time; a new one replaces the previous."""

    def __init__(self):
        self._token: Optional[str] = None
        self._total = 0
        self._data = bytearray()

    @property
    def received(self) -> int:
        return len(self._data)

    @property
    def total(self) -> int:
        return self._total

    def begin(self, token: str) -> bool:
        self.cancel()
        if not token:
            return False
        self._token = token
        return True

    def is_current(self, token: str) -> bool:
        return self._token is not None and token == self._token

    def append(self, token: str, offset: int, total: int, data: str) -> bool:
        """Add the piece that starts at ``offset``; False stops the page."""
        if not self.is_current(token):
            return False
        if offset != len(self._data) or not 0 < total <= MAX_VIDEO_BYTES:
            return False
        if self._total not in (0, total):
            return False
        # Reject an oversized piece before decoding it.
        if len(data) > (total - offset) * 4 // 3 + 4:
            return False
        try:
            piece = base64.b64decode(data, validate=True)
        except (binascii.Error, ValueError):
            return False
        if not piece or offset + len(piece) > total:
            return False
        self._total = total
        self._data += piece
        return True

    def finish(self, token: str) -> Optional[bytes]:
        """Return the complete video, or None when it is not a whole MP4."""
        if not self.is_current(token):
            return None
        data = bytes(self._data)
        complete = 0 < self._total == len(data)
        self.cancel()
        return data if complete and data[4:8] == b"ftyp" else None

    def cancel(self) -> None:
        self._token = None
        self._total = 0
        self._data = bytearray()
