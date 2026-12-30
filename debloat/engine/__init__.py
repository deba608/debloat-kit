"""Scan, plan, apply and restore logic shared by the CLI and the UI."""

from .android import AndroidBackend
from .history import HistoryRun, list_history
from .lock import BusyError, RunLock
from .model import AppItem, Backend, SelectionError, Target
from .runner import Event, RunInterrupted, RunResult, run_apply, run_restore, run_undo
from .windows import WindowsBackend

__all__ = [
    "AndroidBackend",
    "AppItem",
    "Backend",
    "BusyError",
    "Event",
    "HistoryRun",
    "RunInterrupted",
    "RunLock",
    "RunResult",
    "SelectionError",
    "Target",
    "WindowsBackend",
    "list_history",
    "run_apply",
    "run_restore",
    "run_undo",
]
