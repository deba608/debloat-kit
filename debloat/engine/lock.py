"""Allow only one apply or restore at a time, across the CLI and the UI."""

from __future__ import annotations

import errno
import os

from .. import state as state_store
from ..errors import DebloatError

if os.name == "nt":
    import msvcrt

    def _acquire(fd: int) -> None:
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)

    def _release(fd: int) -> None:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _acquire(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _release(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)


_HELD_ERRORS = {errno.EACCES, errno.EAGAIN, errno.EDEADLK}


class BusyError(DebloatError):
    """Another run holds the lock."""


class RunLock:
    """Context manager around an operating system file lock.

    The system releases the lock if the process dies, so a crash cannot block
    later runs. The lock file itself stays in place.
    """

    def __enter__(self) -> RunLock:
        path = state_store.home_dir() / "run.lock"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            self._fd = os.open(path, os.O_RDWR | os.O_CREAT)
        except OSError as exc:
            raise state_store.StateError(f"Could not open {path}: {exc}") from exc
        try:
            _acquire(self._fd)
        except OSError as exc:
            os.close(self._fd)
            if exc.errno in _HELD_ERRORS:
                raise BusyError(
                    "Another Debloat Kit removal or restore is running. Wait for it to finish, then try again."
                ) from exc
            raise state_store.StateError(f"Could not lock {path}: {exc}") from exc
        return self

    def __exit__(self, *exc_info) -> None:
        try:
            _release(self._fd)
        finally:
            os.close(self._fd)
