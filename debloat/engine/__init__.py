"""Scan, plan, apply and restore logic shared by the CLI and the UI."""

from .android import AndroidBackend
from .model import AppItem, Backend, SelectionError, Target
from .windows import WindowsBackend

__all__ = ["AndroidBackend", "AppItem", "Backend", "SelectionError", "Target", "WindowsBackend"]
