"""Who may use the local server, and when it should close itself."""

from __future__ import annotations

import secrets
import threading
import time

IDLE_LIMIT = 120  # browsers slow background tabs to about one timer a minute
SLEEP_GAP = 30  # a longer pause between checks means the PC was asleep


def _same(a: object, b: str | None) -> bool:
    return isinstance(a, str) and b is not None and secrets.compare_digest(a.encode(), b.encode())


class Session:
    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._token_lock = threading.Lock()
        self._launch_used = False
        self._token: str | None = None
        self._last_beat = self._last_check = clock()
        self.launch_token = secrets.token_urlsafe(32)

    def renew(self) -> str:
        """Give a replacement WebView a fresh login and retire its predecessor."""
        with self._token_lock:
            self._token = None
            self._launch_used = False
            self.launch_token = secrets.token_urlsafe(32)
            return self.launch_token

    def exchange(self, token: object) -> str | None:
        """Swap the launch token for a session token. Works once."""
        with self._token_lock:
            if self._launch_used or not _same(token, self.launch_token):
                return None
            self._launch_used = True
            self._token = secrets.token_urlsafe(32)
            return self._token

    def valid(self, token: object) -> bool:
        return _same(token, self._token)

    def beat(self) -> None:
        self._last_beat = self._clock()

    def should_exit(self, now: float, busy: bool) -> bool:
        """Call every few seconds. True once no page has checked in for two minutes."""
        if busy or now - self._last_check > SLEEP_GAP:
            self._last_beat = now
        self._last_check = now
        return now - self._last_beat > IDLE_LIMIT
