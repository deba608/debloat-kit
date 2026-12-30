"""Private, versioned checkpoint for the phone's next health check."""

import logging
import re
from pathlib import Path

from .. import state
from .planner import is_protected


def pending_path():
    return state.home_dir() / "android" / "pending.json"


def _encode(value):
    if isinstance(value, set):
        return {"__set__": sorted(value)}
    if isinstance(value, dict):
        return {key: _encode(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_encode(item) for item in value]
    return value


def _decode(value):
    if isinstance(value, dict):
        if value.keys() == {"__set__"}:
            return set(value["__set__"])
        return {key: _decode(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_decode(item) for item in value]
    return value


def save(actions, report_round, options, restored=None):
    # The UAD-ng list is only needed while applying, and it is large: never write it on every change.
    info = {key: value for key, value in actions.info.items() if key != "uad"}
    data = dict(version=1, folder=str(actions.folder), info=info, successes=actions.successes,
                undo=actions._undo, buckets=actions._buckets, report_round=report_round,
                options=options, restored=sorted(restored or ()))
    state._write_json(pending_path(), _encode(data))


def safe_package(package):
    return isinstance(package, str) and re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_.]*", package) and not is_protected(package)


def is_undo_command(package, command, actions):
    # Never execute a script read from disk. Recognize each inverse by its reviewed action and package.
    p = re.escape(package)
    notification = r"android\.permission\.POST_NOTIFICATIONS"
    patterns = {
        "uninstall": (rf"cmd package install-existing --user 0 {p}",),
        "disable": (rf"pm enable --user 0 {p}",),
        "hide": (rf"pm unhide --user 0 {p}",),
        "mute": (rf"pm clear-permission-flags {p} {notification} user-set user-fixed",
                 rf"pm grant {p} {notification}"),
        "background": (rf"am set-standby-bucket {p} (?:active|working_set|frequent|rare|restricted)",),
        "optimize": (rf"cmd package compile --reset {p}",),
    }
    if any(re.fullmatch(pattern, command) for action in actions for pattern in patterns.get(action, ())):
        return True
    ops = set()
    if "restrict" in actions:
        ops.add("SYSTEM_ALERT_WINDOW")
    if "mute" in actions or "background" in actions:
        ops.update({"RUN_IN_BACKGROUND", "RUN_ANY_IN_BACKGROUND"})
    if "mute" in actions:
        ops.add("POST_NOTIFICATION")
    return any(re.fullmatch(rf"(?:cmd )?appops set {p} {op} (?:allow|ignore|deny|default|foreground|errored)", command)
               for op in ops)


def _validate(data):
    if data["version"] != 1 or not Path(data["folder"]).resolve().is_relative_to(state.home_dir().resolve()):
        raise ValueError("Unexpected checkpoint version or folder")
    if not Path(data["folder"]).is_dir() or not isinstance(data["info"]["sdk"], int):
        raise ValueError("Invalid session")
    if not isinstance(data["report_round"], int) or data["report_round"] < 1:
        raise ValueError("Invalid round")
    options = data["options"]
    if not isinstance(options["o1"], bool) or not isinstance(options["o2"], list):
        raise ValueError("Invalid optimization")
    approved = {}
    for row in [*data["successes"], *data["info"].get("phone_attempts", [])]:
        if row["action"] not in {"uninstall", "hide", "disable", "mute", "background", "restrict"}:
            raise ValueError("Invalid action")
        if not safe_package(row["package"]) or not isinstance(row["group"], str):
            raise ValueError("Invalid reviewed package")
        approved.setdefault(row["package"], set()).add(row["action"])
    if not all(safe_package(p) for p in [*data["buckets"], *data["restored"], *options["o2"]]):
        raise ValueError("Invalid package")
    for p in options["o2"]:
        approved.setdefault(p, set()).add("optimize")
    for package, commands in data["undo"]:
        if package not in approved or not isinstance(commands, list) or not all(
            is_undo_command(package, cmd, approved[package]) for cmd in commands
        ):
            raise ValueError("Unknown recovery command")


def load():
    path = pending_path()
    try:
        data = _decode(state._read_json(path))
        _validate(data)
        return data
    except FileNotFoundError:
        return None
    except (state.StateError, KeyError, ValueError, TypeError, OSError, RecursionError):
        path.replace(path.with_name("pending.bad.json"))
        logging.getLogger(__name__).warning("Could not read the saved phone check. Review History for changes.")
        return None


def set_aside():
    """Keep an unusable check for inspection, so it never blocks the app again."""
    path = pending_path()
    if path.exists():
        path.replace(path.with_name("pending.bad.json"))


def clear():
    pending_path().unlink(missing_ok=True)
