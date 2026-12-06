"""Growing delays before reloading a page whose renderer crashed."""

from __future__ import annotations

from collections.abc import Callable
import time


class RendererCrashBackoff:
    """Spaces out reloads so a renderer that keeps crashing cannot loop.

    The count resets only once a reloaded page has stayed up for STABLE_S, not
    on a successful load: a page that loads and crashes again straight away
    must still slow down. The longest delay then repeats, so the page comes
    back on its own once the cause goes away.
    """

    STABLE_S = 300.0
    DELAYS_S = (1, 3, 9, 27, 81)

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._attempts = 0
        self._reload_at: float | None = None

    def next_delay_ms(self) -> int:
        """Record a crash and return how long to wait before reloading."""
        now = self._clock()
        if self._reload_at is not None and now - self._reload_at >= self.STABLE_S:
            self._attempts = 0
        delay = self.DELAYS_S[min(self._attempts, len(self.DELAYS_S) - 1)]
        self._attempts += 1
        self._reload_at = now + delay
        return delay * 1000
