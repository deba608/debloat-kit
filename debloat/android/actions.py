"""Apply reviewed Android actions, recording undo commands before each mutation."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import shlex
import time
from datetime import datetime
from pathlib import Path

from .adb import AdbError, parse_package_list
from .planner import is_protected

_ORDER = ("A1", "A2", "A3", "A4", "Recommended", "Advanced", "Expert", "Personal", "C")
_BUCKET = {"10": "active", "20": "working_set", "30": "frequent", "40": "rare", "45": "restricted"}
_NAME = re.compile(r"[a-zA-Z][a-zA-Z0-9_.]*")
_PERMISSION = "android.permission.POST_NOTIFICATIONS"


class Refusal(Exception):
    """A package-level failure. Other approved actions may continue."""


def run_shell(adb, serial, command, timeout=None):
    try:
        if timeout:
            proc = adb.run("-s", serial, "shell", command, check=False, timeout=timeout)
        else:
            proc = adb.shell(serial, command, check=False)
    except AdbError as exc:
        raise AdbError(str(exc).replace(serial, "[device]")) from None
    output = "\n".join(
        line
        for line in f"{proc.stdout or ''}\n{proc.stderr or ''}".splitlines()
        if not line.startswith("* daemon ")
    ).strip()
    if re.search(
        r"no devices|device .*not found|device (?:offline|unauthorized)|"
        r"error: (?:closed|disconnected)|transport error",
        output,
        re.I,
    ):
        raise AdbError("Phone disconnected. Check USB debugging before continuing.")
    if proc.returncode or re.search(
        r"(?im)^\s*(?:Error:|Failure|Exception|java\.\w+\.\w*Exception)", output
    ):
        raise Refusal(output.replace(serial, "[device]") or f"ADB exit {proc.returncode}")
    return output


def check_undo(command, result):
    """Raise Refusal unless Android confirmed this undo command."""
    if command.startswith("cmd package install-existing"):
        if not re.search("installed for user:? 0|Success", result):
            raise Refusal(result or "No install confirmation")
    elif command.startswith("pm enable"):
        if "new state: enabled" not in result:
            raise Refusal(result or "No enable confirmation")
    elif command.startswith("pm unhide"):
        if "new hidden state: false" not in result:
            raise Refusal(result or "No unhide confirmation")
    elif result not in ("", "Success"):
        raise Refusal(result)


class Actions:
    def __init__(self, adb, device, folder: Path, info: dict, *, resuming=False):
        self.adb, self.serial = adb, device.serial
        self.folder, self.info = folder, info
        self.sdk = info["sdk"]
        self.ops = "cmd appops" if self.sdk >= 24 else "appops"
        self.off = "hide" if self.sdk < 23 else "disable"
        self.blocked = ""
        self.successes = []
        self.on_start = None
        self.on_success = None
        self.on_failure = None
        self.on_restore = None
        self.on_undone = None  # called with the (package, commands) entries that recover reversed
        self.on_undo = None  # called as soon as undo data exists, before the app is recorded
        self.lost = (
            "Status unknown. Check the app on the phone, then review History."
            if getattr(adb, "on_phone", False)
            else "Phone disconnected or status unknown. Check the phone."
        )
        self.confirm = None
        self._undo = []
        self._buckets = set()
        self.csv = folder / "removal_log.csv"
        if not self.csv.exists():
            self.csv.write_text("time,package,group,action,result\n", encoding="utf8")
        if not resuming:
            self._save([])

    @classmethod
    def resume(cls, adb, device, saved):
        actions = cls(adb, device, Path(saved["folder"]), saved["info"], resuming=True)
        actions.successes = list(saved["successes"])
        actions._undo = [(package, list(commands)) for package, commands in saved["undo"]]
        actions._buckets = set(saved["buckets"])
        return actions

    def _undo_saved(self):
        if self.on_undo:
            self.on_undo()

    def log(self, package, group, action, result):
        with self.csv.open("a", encoding="utf8", newline="") as stream:
            csv.writer(stream).writerow(
                [
                    datetime.now().isoformat(timespec="seconds"),
                    package,
                    group,
                    action,
                    result.replace(self.serial, "[device]"),
                ]
            )

    def _save(self, commands, comment=""):
        # Replace each script atomically. A failed write aborts before phone changes.
        path = str(getattr(self.adb, "executable", None) or "adb")
        if self.serial in path:
            path = "adb"
        if any(c in path for c in '"\r\n'):
            raise AdbError("Invalid ADB path")
        digest = hashlib.sha256(self.serial.encode("utf8")).hexdigest()
        bat_path = path.replace("%", "%%")
        for bat in (False, True):
            if bat:
                header = [
                    "@echo off",
                    "setlocal DisableDelayedExpansion",
                    "set ANDROID_SERIAL=",
                    'set "ANDROID_SERIAL=%~1"',
                    "if not defined ANDROID_SERIAL (echo Pass the reviewed device serial. & exit /b 2)",
                    'powershell.exe -NoProfile -NonInteractive -Command "'
                    "$b=[Text.Encoding]::UTF8.GetBytes($env:ANDROID_SERIAL); "
                    "$h=[Security.Cryptography.SHA256]::Create().ComputeHash($b); "
                    f"if ([BitConverter]::ToString($h).Replace('-', '') -ne '{digest}') {{exit 2}}" + '"',
                    "if errorlevel 1 (echo Device verification failed. & exit /b 2)",
                    f'set "ADB={bat_path}"',
                ]
                prefix = '"%ADB%" -s "%ANDROID_SERIAL%"'
            else:
                header = [
                    "#!/bin/sh",
                    "unset ANDROID_SERIAL",
                    "set -eu",
                    'serial="${1:?Pass the reviewed device serial}"',
                    "if command -v sha256sum >/dev/null 2>&1; then",
                    '    hash=$(printf %s "$serial" | sha256sum)',
                    "else",
                    '    hash=$(printf %s "$serial" | shasum -a 256)',
                    "fi",
                    f'[ "${{hash%% *}}" = "{digest}" ] || {{ echo "Device verification failed." >&2; exit 2; }}',
                    f"ADB={shlex.quote(path)}",
                ]
                prefix = '"$ADB" -s "$serial"'
            lines = [f'{prefix} shell "{cmd}"' for cmd in commands]
            if comment:
                text = comment.replace(self.serial, "[device]")
                lines.insert(0, ("REM " if bat else "# ") + re.sub(r"[^\w .,()/:-]", " ", text))
            for stem in ("rollback", f"rollback-{self.info.get('round_no', 1)}"):
                file = self.folder / (stem + (".bat" if bat else ".sh"))
                previous = file.read_text(encoding="utf8").splitlines() if file.exists() else header
                if previous[: len(header)] != header:
                    raise AdbError(f"Unexpected rollback header in {file}")
                data = ("\r\n" if bat else "\n").join(header + lines + previous[len(header) :] + [""])
                tmp = file.with_suffix(file.suffix + ".tmp")
                tmp.write_bytes(data.encode("utf8"))
                tmp.replace(file)

    def comment(self, text):
        self._save([], text)

    def _shell(self, command, timeout=None):
        return run_shell(self.adb, self.serial, command, timeout)

    def _silent(self, command):
        reply = self._shell(command)
        if reply:
            raise Refusal(reply)

    def _packages(self, suffix):
        reply = self._shell("pm list packages --user 0 " + suffix)
        if any(not line.startswith("package:") for line in reply.splitlines()):
            raise Refusal(reply)
        return parse_package_list(reply)

    def _package(self, p, action):
        if action == "uninstall":
            keep = "" if self.info.get("delete_data") is True else "-k "
            command = f"pm uninstall {keep}--user 0 {p}"
            if p in self.info["system"] and p not in self.info["downloaded"]:
                undo = [f"cmd package install-existing --user 0 {p}"]
                self._save(undo)
            else:
                undo = []
                self.comment(f"Reinstall {p} from Google Play")
            expected = "Success"
        else:
            hide = action == "hide"
            command = f"pm {'hide' if hide else 'disable-user'} --user 0 {p}"
            undo = [f"pm {'unhide' if hide else 'enable'} --user 0 {p}"]
            self._save(undo)
            expected = "new hidden state: true" if hide else "new state: disabled-user"
        answer = self._shell(command)
        if answer != expected and (action == "uninstall" or answer != f"Package {p} {expected}"):
            raise Refusal(answer or "No confirmation")
        self._undo.insert(0, (p, undo))
        self._undo_saved()
        if action == "hide" and p in self._packages(p):
            raise Refusal("Still installed after hide")

    def _mode(self, p, op):
        response = self._shell(f"{self.ops} get {p} {op}")
        if response.startswith("No operations"):
            return "default"
        match = re.search(rf"\b{op}:\s*(allow|ignore|deny|default|foreground|errored)\b", response)
        if not match:
            raise Refusal(response or f"Unknown {op} mode")
        return match[1]

    def _permission(self, p):
        dump = self._shell(f"dumpsys package {p}")
        if re.search(r"(?m)^\s*User \d+:", dump):
            dump = re.split(r"(?m)^\s*User \d+:", dump.partition("User 0:")[2])[0]
        match = re.search(r"android\.permission\.POST_NOTIFICATIONS: granted=(true|false).*", dump)
        if not match:
            raise Refusal("Cannot verify notification permission")
        return match[1] == "true", "USER_FIXED" in match[0]

    def _bucket(self, p):
        self._silent(f"am set-standby-bucket {p} restricted")
        if self._shell(f"am get-standby-bucket {p}") != "45":
            raise Refusal("Standby bucket did not stay restricted")

    def _restrict(self, p, action):
        mute = action == "mute"
        background = action == "background"
        if action != "restrict" and self.sdk < 24:
            raise Refusal("Use Settings > Apps > Notifications and Battery")
        bucket = ""
        if background and self.sdk >= 28:
            bucket = self._shell(f"am get-standby-bucket {p}")
            if bucket not in _BUCKET:
                raise Refusal(f"Excluded or unknown standby bucket {bucket}")
        errors, undo, modes = [], [], {}
        revoke = False
        if mute and self.sdk >= 33:
            try:
                revoke, fixed = self._permission(p)
                if revoke:
                    undo += [
                        f"pm clear-permission-flags {p} {_PERMISSION} user-set user-fixed",
                        f"pm grant {p} {_PERMISSION}",
                    ]
                elif not fixed:
                    errors.append("Notifications already denied without USER_FIXED")
            except Refusal as exc:
                errors.append(str(exc))
        ops = ["SYSTEM_ALERT_WINDOW"]
        if action != "restrict":
            ops = ["RUN_IN_BACKGROUND"]
            if self.sdk >= 28:
                ops.insert(0, "RUN_ANY_IN_BACKGROUND")
            if mute and self.sdk >= 33:
                ops.insert(0, "POST_NOTIFICATION")
        for op in ops:
            if self.blocked:
                errors.append(self.blocked)
                break
            try:
                modes[op] = self._mode(p, op)
                undo.append(f"{self.ops} set {p} {op} {modes[op]}")
            except Refusal as exc:
                errors.append(str(exc))
        change_bucket = self.sdk >= 30 and bucket and bucket != "45"
        if change_bucket:
            undo.append(f"am set-standby-bucket {p} {_BUCKET[bucket]}")
        if undo:
            self._save(undo)
            self._undo.insert(0, (p, undo))
            self._undo_saved()
        if revoke:
            try:
                self._silent(f"pm revoke {p} {_PERMISSION}")
                self._silent(f"pm set-permission-flags {p} {_PERMISSION} user-set user-fixed")
                if self._permission(p) != (False, True):
                    raise Refusal("Notification permission did not stay denied and fixed")
            except Refusal as exc:
                errors.append(str(exc))
        for op in modes:
            if self.blocked:
                break
            try:
                self._silent(f"{self.ops} set {p} {op} ignore")
                if self._mode(p, op) != "ignore":
                    raise Refusal(f"{op} did not stay ignored")
            except Refusal as exc:
                if "MANAGE_APP_OPS_MODES" in str(exc):
                    self.blocked = str(exc)
                errors.append(str(exc))
        if change_bucket:
            try:
                self._bucket(p)
                if errors:
                    self._buckets.add(p)
                    errors.append("Standby bucket restricted temporarily")
            except Refusal as exc:
                errors.append(str(exc))
        if mute and self.sdk < 33:
            errors.append("Turn off notifications manually in Settings > Apps")
        if errors:
            raise Refusal("\n".join(dict.fromkeys(errors)))

    def apply(self, rows: list[dict]) -> list[dict]:
        pending = [dict(row) for row in rows if row["action"] != "keep"]
        pending.sort(key=lambda row: _ORDER.index(row["group"]))
        refused, failed, success = [], [], 0
        blocked = {}
        for index, row in enumerate(pending):
            p, group, action = row["package"], row["group"], row["action"]
            if action in {"uninstall", "disable", "hide"} and p in blocked:
                self.log(p, group, action, blocked[p])
                if self.on_failure:
                    self.on_failure(row, blocked[p])
                continue
            if (
                not _NAME.fullmatch(p)
                or p not in self.info["installed"]
                or p in self.info["protected"]
                or is_protected(p)
                or (p in self.info["disabled"] and action not in {"mute", "uninstall"})
                or (action == "background" and not row.get("can_background", group == "C"))
                or (action == "mute" and group != "A4")
            ):
                self.log(p, group, action, "Skipped: protected, already off or ineligible")
                continue
            if action == "uninstall":
                if p in self.info["system"] and p not in self.info["downloaded"]:
                    if not self.info["restore"] or self.sdk < 23:
                        action = self.off
                elif p not in self.info["downloaded"]:
                    raise AdbError("Cannot determine package type")
            if action in ("disable", "hide"):
                action = self.off
            row["action"] = action
            if self.on_start:
                self.on_start(row)
            try:
                if action in ("restrict", "mute", "background"):
                    self._restrict(p, action)
                elif action in ("disable", "hide", "uninstall"):
                    self._package(p, action)
                else:
                    raise AdbError("Unknown action")
            except (KeyboardInterrupt, AdbError, Refusal) as exc:
                if action in {"disable", "hide"} and isinstance(exc, AdbError) and "timed out" in str(exc):
                    error = (
                        "Change timed out. Check the phone and review the rollback script before continuing."
                    )
                    self.log(p, group, action, error)
                    if self.on_failure:
                        self.on_failure(row, error)
                    raise AdbError(error) from exc
                interrupted = isinstance(exc, KeyboardInterrupt)
                if self.on_failure and action == "uninstall":
                    # A transport timeout can occur after package manager completed.
                    status = None
                    try:
                        packages = self.adb.installed_packages(self.serial)
                        status = p in packages if packages else None
                    except KeyboardInterrupt:
                        interrupted = True
                    except AdbError:
                        pass
                    if status is False:
                        undo = (
                            []
                            if p in self.info["downloaded"]
                            else [f"cmd package install-existing --user 0 {p}"]
                        )
                        self._undo.insert(0, (p, undo))
                        self._undo_saved()
                        self.log(p, group, action, "Success")
                        self.successes.append(row)
                        self.on_success(row)
                        success += 1
                        if interrupted:
                            raise KeyboardInterrupt
                        continue
                    if status is None:
                        error = f"{exc or 'interrupted'}; status unknown"
                        self.log(p, group, action, error)
                        self.on_failure(row, error)
                        if interrupted:
                            raise KeyboardInterrupt
                        raise AdbError(self.lost) from None
                if self.on_failure:
                    self.on_failure(row, str(exc) or "Interrupted")
                if interrupted or (isinstance(exc, AdbError) and "timed out" not in str(exc)):
                    self.log(p, group, action, str(exc) or "Interrupted")
                    raise
                if self.on_failure and not any(
                    d.serial == self.serial and d.state == "device" for d in self.adb.devices()
                ):
                    raise AdbError("Phone disconnected. Reconnect and review the remaining apps.")

                why = str(exc).replace(self.serial, "[device]")
                self.log(p, group, action, why)
                failed.append((p, why))
                if self.info.get("uad") and action in {"uninstall", "disable", "hide"}:
                    from .policy import REMOVE, dependencies

                    remaining = {r["package"] for r in pending[index + 1 :] if r["action"] in REMOVE}
                    gone = {r["package"] for r in self.successes if r["action"] in REMOVE}
                    blocked = dependencies(remaining, self.info["installed"] - gone, self.info["uad"])
                if "not installed for 0" in why:
                    continue
                # An unrecognized response is not permission to try a different mutation.
                if action == "uninstall" and not re.fullmatch(r"Failure\s*\[[^\]]+\]", why):
                    continue
                if action == "uninstall" and "DELETE_FAILED_INTERNAL_ERROR" in why:
                    try:
                        if p not in self._packages(p):
                            continue
                    except Refusal as check:
                        self.log(p, group, "verify", str(check))
                        continue
                if action == "uninstall" and group == "A4":
                    pending.insert(index + 1, dict(row, action="mute", non_disable="non-disable" in why))
                elif "non-disable" in why or "new state: default" in why or row.get("non_disable"):
                    continue
                elif (
                    action == "uninstall"
                    and p not in self.info["disabled"]
                    and re.search(
                        "-1000|DELETE_FAILED_INTERNAL_ERROR|DELETE_FAILED_USER_RESTRICTED|only root can delete",
                        why,
                        re.I,
                    )
                ):
                    refused.append(dict(row, action=self.off))
                elif (
                    action == "mute"
                    and self.blocked
                    and "com.android.vending" in self.info["installed"]
                    and row.get("can_background")
                ):
                    refused.append(dict(row, action=self.off))
                elif (
                    action == "disable"
                    and row.get("can_background")
                    and re.search("cannot change component state|cannot disable", why, re.I)
                ):
                    refused.append(dict(row, action="background"))
            else:
                self.log(p, group, action, "Success")
                self.successes.append(row)
                success += 1
                if self.on_success:
                    self.on_success(row)
        print(f"{success} changes verified, {len(failed)} failed.")
        for package, message in failed:
            print(f"{package}: {message}")
        return refused

    def recover(self, packages=None):
        """After approval, undo only this round. Never execute files from disk."""
        failures, undone = [], []
        for p, commands in self._undo:
            if packages is not None and p not in packages:
                continue
            if not commands:
                print(f"Reinstall {p} from Google Play.")
                continue
            before = len(failures)
            for command in commands:
                try:
                    result = self._shell(command)
                    check_undo(command, result)
                    if (command.startswith("cmd package install-existing") and self.on_restore
                            and p not in self.adb.installed_packages(self.serial)):
                        raise Refusal("Could not verify installation for user 0. Check the phone and retry.")
                except Refusal as exc:
                    failures.append(f"{p}: {exc}")
                    self.log(p, "Recovery", "restore", str(exc))
                else:
                    self.log(p, "Recovery", "restore", "Success")
                    if self.on_restore and command.startswith("cmd package install-existing"):
                        self.on_restore(p)
            if len(failures) == before:
                undone.append((p, commands))
        if self.on_undone:
            self.on_undone(undone)
        if failures:
            raise AdbError("Check rollback manually. " + "\n".join(failures))
        if packages is None:
            self.successes.clear()
            self._buckets.clear()
            self._undo.clear()
        else:
            self.successes[:] = [r for r in self.successes if r["package"] not in packages]
            self._buckets.difference_update(packages)
            self._undo[:] = [(p, commands) for p, commands in self._undo if p not in packages]

    def retry(self, rows):
        if not rows:
            return
        for row in rows:
            if row["action"] not in ("disable", "hide"):
                raise AdbError("Can only retry disable or hide")
        self.apply(rows)
        try:
            result = self._shell("sleep 30", timeout=45)
            if result:
                raise Refusal(result)
            for row in rows:
                p = row["package"]
                if not _NAME.fullmatch(p):
                    raise AdbError("Invalid package")
                stuck = p not in self._packages(p) if self.sdk < 23 else p in self._packages("-d " + p)
                print(f"{p}: {'off' if stuck else 'still on'}. Check Settings > Apps > {p}.")
                if "glance" in p.lower():
                    print("Settings > Lock screen > Glance > Off")
                self.log(p, row["group"], "verify", "Success" if stuck else "Turned back on")
        except Refusal as exc:
            raise AdbError(str(exc)) from None

    def _uptime(self):
        result = self._shell("cat /proc/uptime")
        if not re.match(r"^\d+(?:\.\d+)?(?:\s|$)", result):
            raise AdbError("Cannot verify uptime")
        return float(result.split()[0])

    def restart(self):
        self._reboot_and_wait()
        self.after_boot()

    def _reboot_and_wait(self):
        try:
            before = self._uptime()
            print("Restarting the phone once. Keep the USB cable connected.")
            self.adb.run("-s", self.serial, "reboot")
            deadline = time.monotonic() + 300
            while time.monotonic() < deadline:
                self.adb.run("-s", self.serial, "wait-for-device", timeout=120)
                complete = self._shell("getprop sys.boot_completed")
                if complete not in ("", "0", "1"):
                    raise AdbError("Unexpected boot status")
                if complete == "1":
                    if self._uptime() < before:
                        break
                    self._silent("sleep 10")
                else:
                    time.sleep(2)
            else:
                raise AdbError("Could not verify a completed restart. Check the phone.")
        except (Refusal, AdbError) as exc:
            raise AdbError(str(exc).replace(self.serial, "[device]")) from None

    def after_boot(self):
        try:
            skin = " ".join(self.info.get(k, "") for k in ("skin", "brand", "manufacturer"))
            if re.search("coloros|oxygenos|oppo|oneplus|realme", skin, re.I):
                for p in sorted(self._buckets):
                    try:
                        self._bucket(p)
                    except Refusal as exc:
                        self.log(p, "C", "bucket", str(exc))
                        raise
                    self.log(p, "C", "bucket", "Success")
            disabled = self._packages("-d")
            retry = {
                r["package"]: r
                for r in self.successes
                if r["action"] == "disable" and r["package"] not in disabled
            }
            self.retry(list(retry.values()))
        except (Refusal, AdbError) as exc:
            raise AdbError(str(exc).replace(self.serial, "[device]")) from None

    def _thermal_check(self):
        if self.sdk >= 29:
            thermal = self._shell("dumpsys thermalservice")
            status = re.search(r"Thermal Status:\s*(\d+)", thermal, re.I)
            if not status or int(status[1]) >= 2:
                raise Refusal("Phone is warm or thermal status unavailable")

    def _launcher(self, p):
        args = f"-a android.intent.action.MAIN -c android.intent.category.LAUNCHER {p}"
        try:
            result = self._shell(f"cmd package resolve-activity --brief {args}")
        except Refusal as exc:
            if "--brief" not in str(exc):
                raise
            result = str(exc)
        if "--brief" in result:
            result = self._shell(f"cmd package resolve-activity {args}")
        component = re.search(rf"(?m)^{re.escape(p)}/[.\w$]+$", result)
        if component:
            return component[0]
        activity = re.search(r"(?m)^\s*name=([.\w$]+)", result)
        if activity and f"packageName={p}" in result:
            return f"{p}/{activity[1]}"
        return None

    def _benchmark(self, apps, when):
        samples = {}
        for p, activity in apps.items():
            self._thermal_check()
            samples[p] = []
            for _ in range(5):
                self._silent(f"am force-stop {p}")
                output = self._shell(f"am start -W -n {shlex.quote(activity)}")
                elapsed = re.search(r"(?m)^TotalTime:\s*(\d+)$", output)
                if not elapsed or ("Status:" in output and "Status: ok" not in output):
                    raise Refusal(f"Cannot measure launch time for {p}")
                samples[p].append(int(elapsed[1]))
        (self.folder / f"launch_{when}.txt").write_text(json.dumps(samples), encoding="utf8")

    def optimize(self, o1: bool, o2: list[str]):
        job = self.optimization(o1, o2)
        answer = None
        while True:
            try:
                question = job.send(answer)
            except StopIteration:
                return
            answer = bool(self.confirm and self.confirm(question))

    def optimization(self, o1: bool, o2: list[str]):
        if not o1 and not o2:
            return
        if self.sdk < 24:
            print("Optimization unavailable before Android 7.")
            return
        available = (
            self.info["installed"]
            - self.info["disabled"]
            - {r["package"] for r in self.successes if r["action"] in ("disable", "hide", "uninstall")}
        )
        if len(o2) > 10 or any(p not in available or not _NAME.fullmatch(p) for p in o2):
            raise AdbError("Choose at most ten installed, enabled apps")
        apps = {}
        for tag in ("before", "after"):
            (self.folder / f"launch_{tag}.txt").write_text("{}", encoding="utf8")
        target = "benchmark"
        try:
            for p in dict.fromkeys(["com.android.chrome", "com.google.android.youtube", *o2]):
                if p in available and p not in self.info["protected"] and not is_protected(p):
                    component = self._launcher(p)
                    if component:
                        apps[p] = component
                    if len(apps) == 2:
                        break
            if len(apps) < 2:
                print("Fewer than two eligible benchmark apps available.")
            self._benchmark(apps, "before")
            if o1:
                target = "bg-dexopt-job"
                print("Optimization may take 5-20 minutes. Keep the phone connected.")
                for attempt in range(2):
                    self._thermal_check()
                    try:
                        outcome = self._shell("cmd package bg-dexopt-job", timeout=1800)
                    except Refusal as exc:
                        if "Job cancelled" not in str(exc):
                            raise
                        outcome = str(exc)
                    if "Job cancelled" in outcome and attempt == 0:
                        prompt = "Job cancelled. Charge with the screen off and retry once?"
                        if not (yield prompt):
                            raise Refusal(prompt)
                    elif outcome in ("", "Success", "Job finished"):
                        self.log(target, "Optimize", "O1", "Success")
                        if attempt and not (yield "Is the phone unlocked for launch tests?"):
                            raise Refusal("Launch tests skipped while locked")
                        break
                    else:
                        raise Refusal(outcome)
            for target in o2:
                self._thermal_check()
                reset = [f"cmd package compile --reset {target}"]
                self._save(reset)
                result = self._shell(f"cmd package compile -m speed -f {target}", timeout=600)
                if result != "Success":
                    raise Refusal(result or "Missing compile confirmation")
                self._undo.insert(0, (target, reset))
                self.log(target, "Optimize", "O2", "Success")
            target = "benchmark"
            self._benchmark(apps, "after")
            dex = self._shell("dumpsys package dexopt")
            (self.folder / "dexopt_after.txt").write_text(
                dex.replace(self.serial, "[device]"), encoding="utf8"
            )
        except (Refusal, AdbError) as exc:
            self.log(target, "Optimize", "stop", str(exc))
            print("Optimization stopped. " + str(exc).replace(self.serial, "[device]"))
