"""One interactive Android session shared by the CLI and local browser."""

from __future__ import annotations

import re
import tempfile
from collections import Counter

from types import SimpleNamespace

from .. import state
from ..engine.lock import RunLock
from . import changes, pending as checkpoint
from .actions import Actions
from .adb import AdbError
from .catalog import load_catalog
from .local import LocalAdb
from .policy import REMOVE, RULES, UNKNOWN, classify, dependencies, load_uad
from .records import aliases, record_id
from .screens import screens
from .survey import LAUNCH, log_rows, reader, report, revalidate, rollback_help, survey

PREFIX = dict(
    A1="A", A2="A", A3="A", A4="A", Recommended="R", Advanced="V", Expert="E", Personal="P", C="C", Keep="K"
)
LABEL = dict(
    A="Lock-screen feeds, ads and stores",
    R="Recommended",
    V="Advanced",
    E="Expert",
    P="Probably yours · not suggested",
    C="Optional background limits",
    K="Kept for safety",
)
HEALTH = (
    "Unlock the phone. Check PIN, face and fingerprint, wallpaper without stories, home and widgets, "
    "quick settings, Back/Home/Recents, incoming and outgoing calls and SMS, caller ID, mobile data, "
    "Wi-Fi, Bluetooth, camera photos and video, gallery, messaging notifications, Play Store updates, "
    "alarms, banking and PIN entry, and system updates. Some banking apps require debugging off.\n"
    "Enter ok if everything works, or undo to roll back this round and restart."
)
HEALTH_CHECKS = [
    "Unlock works: PIN, face and fingerprint",
    "Home screen, widgets and wallpaper look right",
    "Quick settings and Back, Home, Recents work",
    "Calls and SMS work, with caller ID",
    "Mobile data, Wi-Fi and Bluetooth connect",
    "Camera, video and gallery work",
    "Message notifications arrive",
    "Play Store updates and alarms work",
    "Banking apps open (some need debugging off)",
]
DONE = "When you are finished, turn off USB debugging and Developer options."
PHONE_DONE = "When you are finished, you can stop Shizuku."
PHONE_RESTART = (
    "The apps are removed. Restart your phone now to finish? Debloat Kit closes during the restart. "
    "After it, start Shizuku and open Debloat Kit. Restart later keeps the apps removed: restart when you can."
)
RESTARTING = "Restarting the phone. After it starts, start Shizuku and open Debloat Kit to finish the check."
PHONE_LATER = "Apps stay removed. Restart the phone when you can, then open Debloat Kit to finish the check."
REBOOT_FAILED = "The phone did not restart. Restart it yourself, then open Debloat Kit to finish the check."
PHONE_RESTORED = "Restored. Restart your phone to finish."
PHONE_INCOMPLETE = "Check not finished. Open Debloat Kit again to finish it."
PHONE_NOT_RESTARTED = (
    "The phone has not restarted since the changes. Restart it now, then confirm calls, messages and "
    "notifications still work. Or check without restarting."
)
PHONE_UNREADABLE = "The saved check could not be read. Review History for recorded removals."


def phone(adb) -> bool:
    """True when Debloat Kit runs on the phone it changes, through Shizuku."""
    return isinstance(adb, LocalAdb)


def _reboot(adb) -> str:
    try:
        adb.reboot()
    except AdbError:
        return REBOOT_FAILED
    return RESTARTING


def _boot_id(adb, device) -> str:
    """Changes on every phone start; empty when it cannot be read."""
    try:
        return adb.shell(device.serial, "cat /proc/sys/kernel/random/boot_id").stdout.strip()
    except AdbError:
        return ""


def session_folder():
    root = state.home_dir() / "android"
    root.mkdir(parents=True, exist_ok=True)
    from pathlib import Path

    return Path(tempfile.mkdtemp(prefix="session-", dir=root))


def numbered(rows):
    count = Counter()
    result = []
    for r in sorted(rows, key=lambda r: list(PREFIX).index(r["group"])):
        prefix = PREFIX[r["group"]]
        count[prefix] += 1
        result.append(dict(r, code=prefix + str(count[prefix])))
    return result


def prepare(adb, device, folder, args=None, round_no=1):
    adb.version()
    info = survey(adb, device, folder, round_no)
    data = load_uad(folder, offline=phone(adb))
    rows = classify(info, data)
    entries = {e.package: e for e in load_catalog()}
    if args:
        only = set(args.only or ())
        unknown = only - info["installed"]
        # Earlier rounds may have removed some or all of the original allowlist.
        if unknown and round_no == 1:
            raise AdbError("Unknown package(s) on this phone: " + ", ".join(sorted(unknown)))
        # A loaded selection file skips packages this phone does not have, and limits the
        # review even when none of its packages are installed.
        file_apps = getattr(args, "file_apps", None)
        restricted = bool(only) or file_apps is not None
        # Protected and never-remove packages were refused when the file was read. Packages
        # nothing describes are refused too. What this phone keeps (a default role holder,
        # say) depends on the phone, so it is skipped and listed instead.
        imported = set(file_apps or ()) & info["installed"]
        kept = {r["package"]: r["reason"] for r in rows if r["package"] in imported and r["group"] == "Keep"}
        unknown = sorted(p for p, reason in kept.items() if reason == UNKNOWN)
        if unknown:
            raise AdbError("Unknown package(s) in the file: " + ", ".join(unknown) + ". Nothing was loaded.")
        if file_apps is not None:
            info["file_skipped"] = dict(
                missing=sorted(set(file_apps) - info["installed"]),
                kept=[f"{package} ({kept[package]})" for package in sorted(kept)],
            )
        only |= imported - set(kept)
        ratings = {key.lower(): item.get("removal") for key, item in data.items()}
        for r in rows:
            p = r["package"]
            entry = entries.get(p)
            if r["group"] == "Keep":
                continue
            higher_risk = (
                r["group"] in {"Advanced", "Expert"}
                or ratings.get(p.lower()) in {"Advanced", "Expert"}
                or (entry and entry.rating == "advanced")
            )
            if (
                (restricted and p not in only)
                or p in (args.exclude or ())
                or (entry and entry.rating in {"unsafe", "never"})
                or (args.profile != "advanced" and higher_risk)
                or (args.category and (not entry or entry.category not in args.category))
                or (
                    args.profile == "minimal"
                    and (
                        not entry
                        or entry.rating != "safe"
                        or entry.category != "ads"
                        or not entry.applies_to(device.oem)
                        or p not in info["system"]
                        or p in info["downloaded"]
                    )
                )
            ):
                r.update(group="Keep", action="keep", reason="Outside requested filters")
    read = reader(adb, device)
    # A preinstalled personal app may not have appeared in the downloaded-app bucket scan.
    for r in rows:
        p = r["package"]
        if r["group"] == "C" and info["sdk"] >= 28:
            if p not in info["buckets"]:
                raw = read("am get-standby-bucket " + p)
                if raw.isdigit():
                    info["buckets"][p] = int(raw)
            if info["buckets"].get(p) in {5, 50}:
                r.update(group="Keep", action="keep", reason="Exempt or never used")
    if round_no > 1:
        # Surface only verified launcher components. A package name alone does not identify an app.
        for r in rows:
            if r["downloaded"] and r["reason"].startswith("Unknown") and info["sdk"] >= 24:
                component = read(LAUNCH + r["package"])
                if component and r["package"] + "/" in component:
                    r["description"] = component.splitlines()[-1]
                    r["reason"] = "Verify the Play Store address in Settings > Apps > App details."
    info["reviewed"] = rows
    rows = numbered(rows)
    # A category filter or exclusion can keep a dependency which was originally removable.
    blocked = dependencies({r["package"] for r in rows if r["action"] in REMOVE}, info["installed"], data)
    for r in rows:
        if r["package"] in blocked and r["action"] in REMOVE:
            r.update(group="Keep", action="keep", reason=blocked[r["package"]])
    if blocked:
        rows = numbered(rows)
    lines = [
        "# Android review",
        info["summary"],
        "",
        "| ID | App | Package | Description | Group | Action | Source | What you lose |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        loss = r["reason"] + (" Reinstall from Play Store." if r["downloaded"] else "")
        cells = [
            r["code"],
            r["name"],
            r["package"],
            r["description"],
            r["group"] + " / " + r["subgroup"],
            r["action"],
            r["source"],
            loss,
        ]
        lines.append("| " + " | ".join(s.replace("|", r"\|") for s in cells) + " |")
    (folder / "review.md").write_text("\n".join(lines), encoding="utf8")
    return info, data, rows


def review_header(info, data, rows):
    """Short facts for the page header. The full text stays in review_text for the command line."""
    name = " ".join(dict.fromkeys(part for part in (info.get("brand", "").strip(), info.get("model", "").strip()) if part))
    notes = list(info.get("notes", ()))
    if not data:
        notes.append("Online ratings were unavailable, so local ratings are unverified.")
    return dict(
        device=name or "Android phone",
        facts=[fact for fact in (
            "Android " + info["android"] if info.get("android") else "",
            info.get("skin", "").strip(),
            f"{len(info.get('installed', ()))} apps",
        ) if fact],
        notes=notes,
        downloaded=any(r["downloaded"] for r in rows),
    )


def review_text(info, data, rows, folder, on_phone=False):
    lines = [
        info["summary"],
        "Charge above 50% and back up important data first.",
        *([] if on_phone else [f"Full package details in {folder / 'review.md'}"]),
        "† Undo cannot restore this app. Reinstall it from Play Store.",
        "Only A is selected by go. Removing an app can sign you out. Data is kept by default.",
    ]
    skipped = info.get("file_skipped") or {}
    if skipped.get("missing"):
        lines.append("Not on this phone, skipped from the file: " + ", ".join(skipped["missing"]))
    if skipped.get("kept"):
        lines.append("Kept on this phone, skipped from the file: " + ", ".join(skipped["kept"]))
    if not data:
        lines.append(
            "UAD-ng unavailable. Local ratings are unverified. Remote dependency checks unavailable."
        )
    if not any(r["group"] == "A1" for r in rows):
        lines.append("No eligible Glance feed. Checked names, descriptions and " + ", ".join(RULES["feeds"]))
    for prefix, title in LABEL.items():
        group = [r for r in rows if r["code"].startswith(prefix)]
        lines.append(f"\n{title} ({len(group)})")
        if prefix == "R":
            lines.append(
                "Check these first · "
                + (", ".join(r["code"] + " " + r["name"] for r in group if r["check"]) or "none")
            )
        if prefix == "K":
            lines.append(", ".join(r["name"] for r in group))
            continue
        if prefix == "C" and group:
            lines.append("Notifications may arrive late or only when you open the app.")
        heading = ""
        for r in sorted(group, key=lambda r: r["subgroup"]):
            if prefix in "ARVE" and heading != r["subgroup"]:
                heading = r["subgroup"]
                lines.append(heading)
            flags = (" †" if r["downloaded"] else "") + (" (already off)" if r["disabled"] else "")
            if r["source"] != "UAD-ng":
                flags += " (AI)"
            lines.append(f"{r['code']}  {r['name']}{flags} [{r['action']}] {r['reason']}")
    lines.append("Protected roles · " + ", ".join(sorted(info["protected"])))
    # A3 shows what is restricted. Name the remaining pop-up holders so the check is visible.
    acted = {r["package"] for r in rows if r["code"][:1] in "ARVE"}
    names = {r["package"]: r["name"] for r in rows}
    kept = sorted(names.get(p, p) for p in set(info.get("overlays", ())) - acted)
    if kept:
        lines.append("Pop-ups kept on purpose · " + ", ".join(kept))
    unknown = sorted(
        {
            r["package"]
            for r in rows
            if r["downloaded"]
            and r["group"] == "Keep"
            and r["reason"].startswith(("Unknown", "Verify the Play"))
        }
    )
    if unknown:
        lines.append(
            "Unidentified downloads kept. Check Settings > Apps > App details and compare Play Store IDs with review.md."
        )
    if info["busy"]:
        lines.append(f"Busy in the background · {info['cpu']} % CPU · thermal status {info['thermal']}")
    if info["sdk"] >= 24:
        lines.extend(
            [
                f"O1  Optimize apps now (5-20 minutes, may warm phone). Verify entries · {info.get('verify')}",
                "O2  Speed-compile up to ten named packages. Uses extra storage.",
            ]
        )
    lines.extend(
        [
            "\nChoose go for A, go + all Recommended, go except A2, or specific IDs like R1 + V2 + C1.",
            "Use P numbers individually. For O2 add package names separated by spaces. "
            "Optional suffix · if refused: disable, restrict or leave. Enter cancel to stop.",
        ]
    )
    return "\n".join(lines)


def choose(reply, rows, info):
    """Reject ambiguous selections. Only explicit item codes may select personal apps."""
    indexed = {r["code"].lower(): r for r in rows if r["group"] != "Keep"}
    value = reply.lower().strip()
    policy = ""
    match = re.search(r",?\s*if refused:\s*(disable|restrict|leave)$", value)
    if match:
        value, policy = value[: match.start()], match[1]
    selected = set()
    o1, o2 = False, []
    names = {p.lower(): p for p in info["installed"]}
    for clause in value.split("+"):
        token, _, excluded = clause.strip().partition(" except ")
        token = token.rstrip(",")
        default = ""
        exact = [
            k
            for k, r in indexed.items()
            if token in {r["name"].lower(), r["package"].lower()} and r["group"] != "C"
        ]
        if len(exact) == 1 and " " in token:
            token = exact[0]
        subgroup = re.fullmatch(r"(recommended|advanced|expert), (.+)", token)
        if subgroup:
            matching = [
                k
                for k, r in indexed.items()
                if r["group"].lower() == subgroup[1] and r["subgroup"].lower() == subgroup[2]
            ]
            if not matching:
                raise ValueError("That heading was not found in this tier.")
            token = " ".join(matching)
        if token == "go":
            default = "a"
        elif token in {"all recommended", "recommended", "all advanced", "advanced", "all expert", "expert"}:
            default = {"recommended": "r", "advanced": "v", "expert": "e"}[token.split()[-1]]
        if default:
            part = {k for k in indexed if k.startswith(default)}
        elif token == "o1" and info["sdk"] >= 24:
            o1 = True
            part = set()
        elif token.startswith("o2 ") and info["sdk"] >= 24:
            o2 = [names.get(p) for p in re.split(r"[, ]+", token[3:].strip())]
            if not 1 <= len(o2) <= 10 or None in o2:
                raise ValueError("Name one to ten installed package IDs for O2.")
            part = set()
        else:
            part = set()
            for label, code in (("advanced ", "v"), ("recommended ", "r"), ("expert ", "e")):
                if token.startswith(label):
                    default, token = code, token[len(label) :]
            for ident in re.split(r"(?:,|\s+and\s+|\s)+", token):
                if ident.isdigit():
                    ident = default + ident
                span = re.fullmatch(r"([arvec])(\d+)-\1(\d+)", ident)
                if span and 0 < int(span[2]) <= int(span[3]) <= len(indexed):
                    part.update(span[1] + str(i) for i in range(int(span[2]), int(span[3]) + 1))
                elif ident in indexed:
                    part.add(ident)
                else:
                    found = [
                        k
                        for k, r in indexed.items()
                        if ident in (r["package"].lower(), r["name"].lower()) and r["group"] != "C"
                    ]
                    if len(found) != 1:
                        raise ValueError("Unknown or ambiguous choice. Use the exact review numbers.")
                    part.add(found[0])
        if not part <= indexed.keys():
            raise ValueError("Unknown number in range.")
        if excluded:
            for key in re.split(r"[, ]+| and ", excluded.replace(" and ", ",")):
                if key.isdigit():
                    key = default + key
                if key not in part:
                    raise ValueError("Check the excluded numbers.")
                part.remove(key)
        selected.update(part)
    chosen = [r for k, r in indexed.items() if k in selected]
    removing = {r["package"] for r in chosen if r["action"] in REMOVE}
    if set(o2) & info.get("disabled", set()):
        raise ValueError("Cannot optimize disabled apps.")
    if removing.intersection(o2):
        raise ValueError("Choose only one action for an app being removed.")
    # Picking whole groups can pick an app twice, e.g. remove it and limit its background.
    # Removing it already covers the limit, so keep only the removal.
    chosen = [r for r in chosen if r["action"] in REMOVE or r["package"] not in removing]
    return chosen, policy, o1, o2


def prompt(kind, text, choices=None):
    return dict(kind=kind, text=text, choices=choices or [])


def recovery_text(row):
    if row["action"] == "uninstall":
        if row["downloaded"]:
            return "Download again from the original store. Undo cannot reinstall this app."
        return "Undo uses install-existing for user 0 if the system package is still available."
    if row["action"] == "disable":
        return "Undo enables the app again for user 0."
    if row["action"] == "hide":
        return "Undo unhides the app for user 0."
    return "Use the restart check to undo this change."


def history(device, selected, actions=None):
    plan = [dict(package=r["package"], name=r["name"], rating=r["group"]) for r in selected]
    key = record_id(device)
    store = state.load_state()
    bucket = state.ensure_bucket(store, "android", key, device.to_dict())
    backup = state.create_backup("android", key, device.to_dict(), "review", plan)
    backup["not_attempted"] = list(plan)
    path = state.save_backup(backup)
    state.save_state(store)

    def attempted(row):
        backup["not_attempted"] = [x for x in backup["not_attempted"] if x["package"] != row["package"]]

    def started(row):
        # Until the outcome is durable, History must treat this row as unresolved.
        attempted(row)
        state.save_backup(backup, path)

    def undone(entries):
        try:
            changes.mark_commands_undone((key, *aliases(device)), entries)
            if "changed" in backup:
                backup["changed"] = state.load_backup(path)["changed"]
        except state.StateError:
            pass  # the phone is already back; a leftover Undo in History only repeats the same commands

    if actions is not None:
        actions.on_start = started
        actions.on_undone = undone

    def failure(row, message):
        attempted(row)
        backup["failed"].append(
            dict(
                package=row["package"],
                error=message.replace(device.serial, "[device]"),
                failed_at=state.utc_now(),
            )
        )
        state.save_backup(backup, path)

    def success(row):
        attempted(row)
        if row["action"] != "uninstall":
            change = dict(package=row["package"], name=row["name"], action=row["action"])
            if actions is not None and actions._undo and actions._undo[0][0] == row["package"]:
                change["undo"] = list(actions._undo[0][1])  # so History can still undo it after this session
            backup.setdefault("changed", []).append(change)
            state.save_backup(backup, path)
            return
        record = dict(
            package=row["package"], name=row["name"], rating=row["group"], removed_at=state.utc_now()
        )
        backup["removed"].append(record)
        state.record_removed(bucket, record)
        state.save_state(store)
        state.save_backup(backup, path)

    def restored(package):
        state.save_restored(store, bucket, {"package": package})

    return success, failure, restored


def health_check(actions, folder, on_phone=False, save=None, restored=None):
    """A failed health check never implicitly authorizes more removals.

    On the phone a restart ends this process, so undoing a tier saves the check and restarts;
    the next start of the app resumes here with the restored tier."""
    restored = list(restored or [])
    while True:
        choices = ["ok", "undo", "stop"]
        extra = ""
        tiers = {}
        for row in actions.successes:
            group = "A" if row["group"] in {"A1", "A2", "A3", "A4"} else row["group"]
            tiers.setdefault(group, set()).add(row["package"])
        if tiers:
            last = list(tiers)[-1]
            choices.insert(1, "undo tier")
            extra = "\nUndo tier restores only " + last + " · " + ", ".join(sorted(tiers[last]))
        answer = yield dict(
            prompt("health", HEALTH + extra, choices),
            checks=HEALTH_CHECKS,
            tier=dict(name=last, packages=sorted(tiers[last])) if tiers else None,
        )
        if answer == "ok":
            if on_phone:
                checkpoint.clear()
            if restored:
                half = sorted(restored)[: (len(restored) + 1) // 2]
                return (
                    "Keep the restored apps for now. To isolate the cause, review half in a fresh session "
                    "and repeat the checks. First half · " + ", ".join(half)
                    + ("." if on_phone else f". Files in {folder}.")
                )
            return ""
        if answer == "undo":
            actions.recover()
            if on_phone:
                checkpoint.clear()
                return PHONE_RESTORED
            actions.restart()
            return f"Check the phone again. Reinstall downloaded apps manually. See {folder}."
        if answer != "undo tier" or not tiers:
            return PHONE_INCOMPLETE if on_phone else f"Checks incomplete. See {folder} for rollback."
        restored = sorted(tiers[last])
        actions.recover(restored)
        if on_phone:
            save(restored)
            return _reboot(actions.adb)
        actions.restart()


def unchecked(pending, folder, on_phone=False):
    if not pending:
        return ""
    if on_phone:
        return PHONE_LATER
    rounds = len(pending)
    return (
        f"Stopped. {rounds} earlier round{'s' if rounds > 1 else ''} stayed applied without a restart or check. "
        f"Restart the phone and check calls, messages and notifications. Rollback files in {folder}."
    )


def _combined(actions, info, rounds):
    """Every round since the last restart, as one set of changes to check and undo together."""
    merged = dict(info)
    successes, undo, buckets, attempts = [], [], set(), []
    for item in [*rounds, dict(actions=actions, info=info)]:
        successes += item["actions"].successes
        undo = item["actions"]._undo + undo  # newest first, so an app changed twice ends at its first state
        buckets |= item["actions"]._buckets
        attempts += item["info"].get("phone_attempts", [])
        merged["delete_data"] = merged.get("delete_data") or item["info"].get("delete_data")
    if rounds:
        merged["log_start"] = rounds[0]["info"]["log_start"]
    merged["phone_attempts"] = attempts
    return SimpleNamespace(folder=actions.folder, info=merged, successes=successes, _undo=undo, _buckets=buckets)


def _after_restart(adb, device, actions, info, folder, a4, o1, o2, report_round, on_phone=False, save=None,
                   restored=None):
    """Health check, store settings, optimization and report after the restart.

    Returns (message, None) to stop, or (None, summary) to go on."""
    recovery = yield from health_check(actions, folder, on_phone, save, restored)
    if recovery:
        return recovery, None
    manual = screens(adb, device, actions, set(a4), tap=not on_phone)
    if manual:
        answer = yield prompt("manual", "\n".join(manual), ["done", "stop"])
        if answer != "done":
            return (PHONE_INCOMPLETE if on_phone else f"Checks incomplete. See {folder}."), None
    if o1 or o2:
        job = actions.optimization(o1, o2)
        response = None
        while True:
            try:
                question = job.send(response)
            except StopIteration:
                break
            response = (yield prompt("optimize", question, ["yes", "no"])) == "yes"
    try:
        summary = report(adb, device, folder, info, report_round, on_phone)
    except AdbError:
        if not info.get("reenabled"):
            raise
        retry = yield prompt(
            "retry",
            "These apps turned on again: "
            + ", ".join(sorted(info["reenabled"]))
            + ". Check Settings > Apps. Retry disabling them once without restarting?",
            ["retry", "stop"],
        )
        if retry != "retry":
            return (PHONE_INCOMPLETE if on_phone else f"Verification incomplete. Review {folder}."), None
        actions.retry([r for r in actions.successes if r["package"] in info["reenabled"]])
        summary = report(adb, device, folder, info, report_round, on_phone)
    return None, summary


def resume(adb, device, saved):
    """Finish a phone round after the restart, from the check saved before it."""
    try:
        actions = Actions.resume(adb, device, saved)
    except (KeyError, TypeError, ValueError, AttributeError):
        checkpoint.set_aside()
        return PHONE_UNREADABLE
    actions.on_success, actions.on_failure, actions.on_restore = history(device, [], actions)
    options = saved["options"]
    folder = actions.folder

    def save(restored):
        checkpoint.save(actions, saved["report_round"], options, restored)

    boot = _boot_id(adb, device)
    if boot and boot == saved["info"].get("boot_id"):
        answer = yield prompt("restart", PHONE_NOT_RESTARTED, ["restart", "check"])
        if answer == "restart":
            return _reboot(adb)
    notes = []
    try:
        actions.after_boot()
    except AdbError as exc:
        # Never let a post-restart step stand between the person and the check or undo.
        notes.append(f"After the restart: {exc}")
    stop, summary = yield from _after_restart(
        adb, device, actions, actions.info, folder, options.get("a4", []), options["o1"], options["o2"],
        saved["report_round"], True, save, saved.get("restored"),
    )
    if stop is not None:
        return "\n\n".join([*notes, stop])
    return "\n\n".join([*notes, summary, PHONE_DONE])


def workflow(adb, device, folder, args=None):
    on_phone = phone(adb)
    done_text = PHONE_DONE if on_phone else DONE
    failures = False
    round_no = 1
    pending = []  # rounds applied without a restart; one restart and check covers them all
    while True:
        info, data, rows = prepare(adb, device, folder, args, round_no)
        review = review_text(info, data, rows, folder, on_phone)
        issue = ""
        while True:
            reply = yield dict(
                prompt("review", review + "\n" + issue),
                rows=rows,
                issue=issue,
                intro=review.split("\n\n")[0],
                header=review_header(info, data, rows),
                waiting=len(pending),
                sdk=info["sdk"],
            )
            if reply.lower().strip() in {"cancel", "no", ""}:
                return unchecked(pending, folder, on_phone) or "Aborted. Nothing else changed. " + done_text
            try:
                selected, fallback, o1, o2 = choose(reply, rows, info)
            except ValueError as exc:
                issue = str(exc)
                continue
            blocked = dependencies(
                {
                    r["package"]
                    for r in selected
                    if r["action"] in REMOVE and not (r["disabled"] and r["action"] in {"hide", "disable"})
                },
                info["installed"],
                data,
            )
            selected = [r for r in selected if r["package"] not in blocked]
            issue = "\n".join(f"Keeping {p} · {reason}" for p, reason in blocked.items())
            if any(r["disabled"] and r["action"] in {"disable", "hide"} for r in selected):
                selected = [r for r in selected if not (r["disabled"] and r["action"] in {"disable", "hide"})]
                issue += "\nAlready disabled apps will stay off."
            if not (selected or o1 or o2):
                issue += "\nNo eligible changes selected."
                continue
            details = [f"{r['name']} -> {r['package']} [{r['action']}] {recovery_text(r)}" for r in selected]
            if o1:
                details.append("Optimize apps now. Allow 5 to 20 minutes and keep the phone connected.")
            if o2:
                details.append("Speed-compile " + ", ".join(o2))
            if any(r["group"] == "Personal" for r in selected):
                details.append("You may have to sign in again after reinstalling personal apps.")
            if any(r["group"] == "A4" for r in selected):
                details.append(
                    "Remaining approved stores will be muted. App Market or V-Appstore promo settings may be turned off."
                )
            if fallback:
                details.append("If refused · " + fallback)
            removing = any(r["action"] == "uninstall" for r in selected)
            options = ["apply", "delete data", "cancel"] if removing else ["apply", "cancel"]
            warning = (
                (
                    "Apply keeps data and cache by default. Delete data permanently deletes app data and cache. "
                    "Rollback cannot recover it. Recovery records contain no app data."
                )
                if removing
                else ""
            )
            answer = yield dict(prompt(
                "confirm",
                "\n".join(
                    [issue, *details, warning,
                     "One restart follows changes." if on_phone else "One restart follows changes. Keep the phone connected."]
                ),
                options,
            ),
                items=[dict(name=r["name"], package=r["package"], action=r["action"], downloaded=r["downloaded"],
                            recovery=recovery_text(r))
                       for r in selected],
                notes=[line for line in details[len(selected):]],
                issue=issue.strip(),
                waiting=len(pending),
                downloaded=any(r["downloaded"] and r["action"] == "uninstall" for r in selected),
            )
            if answer.strip().lower() not in options[:-1]:
                return unchecked(pending, folder, on_phone) or "Aborted. Nothing else changed. " + done_text
            info["delete_data"] = answer.lower().strip() == "delete data"
            break
        with RunLock():
            revalidate(adb, device, info)
            info["round_no"] = round_no
            info["uad"] = data
            actions = Actions(adb, device, folder, info)
            actions.on_success, actions.on_failure, actions.on_restore = history(device, selected, actions)
            options = dict(o1=o1, o2=list(o2 or []), a4=sorted(r["package"] for r in selected if r["group"] == "A4"))
            report_round = pending[0]["round_no"] if pending else round_no

            def save(restored=None, actions=actions, info=info, options=options, report_round=report_round):
                checkpoint.save(_combined(actions, info, pending), report_round, options, restored)

            if on_phone:
                # Save before and after each change, so a closed app still finds the check and undo data.
                info["phone_attempts"] = [dict(package=r["package"], group=r["group"], action=r["action"])
                                          for r in selected]
                info["boot_id"] = _boot_id(adb, device)
                save()
                actions.on_undo = save
                recorded = actions.on_success

                def on_success(*row, recorded=recorded, save=save):
                    recorded(*row)
                    save()

                actions.on_success = on_success
            refused = actions.apply(selected)
            if refused and not fallback:
                errors = [
                    r["package"] + " · " + r["result"]
                    for r in log_rows(folder)[info["log_start"] :]
                    if r["result"] != "Success"
                ]
                message = [
                    f"{len(actions.successes)} changes succeeded.",
                    *errors,
                    "Disabling retains storage. Choose all, none, or numbers for these alternatives.",
                    *[f"{i} {r['name']} [{r['action']}]" for i, r in enumerate(refused, 1)],
                ]
                while True:
                    answer = (yield dict(
                        prompt("refused", "\n".join(message)),
                        succeeded=len(actions.successes),
                        errors=errors,
                        items=[dict(name=r["name"], action=r["action"]) for r in refused],
                    )).strip().lower()
                    if answer in {"none", "all"}:
                        refused = refused if answer == "all" else []
                        break
                    nums = re.split(r"[, ]+", answer)
                    if all(n.isdigit() and 1 <= int(n) <= len(refused) for n in nums):
                        refused = [r for i, r in enumerate(refused, 1) if str(i) in nums]
                        break
            if fallback == "restrict":
                refused = [dict(r, action="background") for r in refused if r.get("can_background")]
            if refused and fallback != "leave":
                if on_phone:
                    info["phone_attempts"] += [dict(package=r["package"], group=r["group"], action=r["action"])
                                               for r in refused]
                    save()
                last = actions.apply(refused)
                if fallback == "disable":
                    actions.apply([r for r in last if r["action"] == "background"])
            waiting = len(pending)
            covers = f"This restart also covers {waiting} earlier round{'s' if waiting > 1 else ''}. " if waiting else ""
            if on_phone:
                save()
                answer = yield dict(prompt("restart", PHONE_RESTART + (" " + covers if covers else ""),
                                           ["restart", "more", "stop"]), waiting=waiting)
            else:
                answer = yield dict(prompt(
                    "restart",
                    f"Changes logged in {folder}. Restart once now, or enter more to review more apps first "
                    "and restart once at the end. " + covers + rollback_help(round_no),
                    ["restart", "more", "stop"],
                ), folder=str(folder), rollback=rollback_help(round_no), waiting=waiting)
            if answer == "more":
                pending.append(dict(actions=actions, info=info, round_no=round_no))
                round_no += 1
                continue
            if on_phone:
                return _reboot(adb) if answer == "restart" else PHONE_LATER
            if answer != "restart":
                return f"Verification pending. Rollback files in {folder}."
            report_round = round_no
            if pending:
                # Check, undo and report every round since the last restart together.
                for earlier in reversed(pending):
                    actions.successes[:0] = earlier["actions"].successes
                    actions._undo += earlier["actions"]._undo  # newest round first
                    actions._buckets |= earlier["actions"]._buckets
                    info["delete_data"] = info.get("delete_data") or earlier["info"].get("delete_data")
                info["log_start"] = pending[0]["info"]["log_start"]
                report_round = pending[0]["round_no"]
                pending.clear()
            actions.restart()
            stop, summary = yield from _after_restart(
                adb, device, actions, info, folder, options["a4"], o1, o2, report_round,
            )
            if stop is not None:
                return stop
        failures = bool(
            failures or any(r["result"] not in {"Success", "Already off"} for r in log_rows(folder))
        )
        done = {r["package"] for r in actions.successes if r["action"] in REMOVE}
        remaining = [
            r["code"] + " " + r["name"] for r in rows if r["code"][0] in "RVEP" and r["package"] not in done
        ]
        names = {r["package"]: r["name"] for r in rows}
        data = info.get("report_data") or {}
        answer = yield dict(
            prompt(
                "report",
                summary + "\n\nRemaining · " + ", ".join(remaining) + "\nDo you want to remove any more apps?",
                ["yes", "no"],
            ),
            changes=[dict(c, name=names.get(c["package"], c["package"])) for c in data.get("changes", [])],
            measures=data.get("measures", []),
            remaining=len(remaining),
            folder=str(folder),
        )
        if answer != "yes":
            return ("Some changes failed. See removal_log.csv. " if failures else "") + done_text
        round_no += 1
