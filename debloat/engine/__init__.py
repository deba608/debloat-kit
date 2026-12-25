"""Scan, plan, apply and restore logic shared by the CLI and the UI."""

from .android import AndroidBackend
from .lock import BusyError, RunLock
from .model import AppItem, Backend, SelectionError, Target
from .runner import Event, RunInterrupted, RunResult, run_apply, run_restore
from .windows import WindowsBackend

__all__ = [
    "AndroidBackend",
    "AppItem",
    "Backend",
    "BusyError",
    "Event",
    "RunInterrupted",
    "RunLock",
    "RunResult",
    "SelectionError",
    "Target",
    "WindowsBackend",
    "run_apply",
    "run_restore",
]
