"""One interactive Android session shared by the CLI and local browser."""
from __future__ import annotations

import re
import tempfile
from collections import Counter

from .. import state
from ..engine.lock import RunLock
from .actions import Actions
from .adb import AdbError
from .catalog import load_catalog
from .policy import classify, dependencies, load_uad, RULES, REMOVE
from .screens import screens
from .survey import log_rows, report, revalidate, survey

PREFIX = dict(A1="A", A2="A", A3="A", A4="A", Recommended="R", Advanced="V",
              Expert="E", Personal="P", C="C", Keep="K")
LABEL = dict(A="Lock-screen feeds, ads and stores", R="Recommended", V="Advanced",
             E="Expert", P="Probably yours · not suggested", C="Optional background limits", K="Kept for safety")
HEALTH = ("Unlock the phone. Check PIN, face and fingerprint, wallpaper without stories, home and widgets, "
          "quick settings, Back/Home/Recents, incoming and outgoing calls and SMS, caller ID, mobile data, "
          "Wi-Fi, Bluetooth, camera photos and video, gallery, messaging notifications, Play Store updates, "
          "alarms, banking and PIN entry, and system updates. Some banking apps require debugging off.\n"
          "Enter ok if everything works, or undo to roll back this round and restart.")
DONE = "When you are finished, turn off USB debugging and Developer options."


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
        result.append(dict(r, code=prefix+str(count[prefix])))
    return result


def prepare(adb, device, folder, args=None, round_no=1):
    adb.version()
    info = survey(adb, device, folder, round_no)
    data = load_uad(folder)
    rows = classify(info, data)
    entries = {e.package:e for e in load_catalog()}
    if args:
        only = set(args.only or ())
        unknown = only - info["installed"]
        # Earlier rounds may have removed some or all of the original allowlist.
        if unknown and round_no == 1:
            raise AdbError("Unknown package(s) on this phone: " + ", ".join(sorted(unknown)))
        ratings = {key.lower(): item.get("removal") for key, item in data.items()}
        for r in rows:
            p = r["package"]
            entry = entries.get(p)
            if r["group"] == "Keep":
                continue
            higher_risk = (r["group"] in {"Advanced", "Expert"}
                           or ratings.get(p.lower()) in {"Advanced", "Expert"}
                           or (entry and entry.rating == "advanced"))
            if ((only and p not in only) or p in (args.exclude or ()) or
                    (entry and entry.rating in {"unsafe", "never"}) or
                    (args.profile != "advanced" and higher_risk) or
                    (args.category and (not entry or entry.category not in args.category)) or
                    (args.profile == "minimal" and (not entry or entry.rating != "safe" or
                     entry.category != "ads" or not entry.applies_to(device.oem) or
                     p not in info["system"] or p in info["downloaded"]))):
                r.update(group="Keep", action="keep", reason="Outside requested filters")
    rows = numbered(rows)
    lines = ["# Android review", info["summary"], "",
             "| ID | App | Package | Description | Group | Action | Source | What you lose |",
             "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        loss = r["reason"] + (" Reinstall from Play Store." if r["downloaded"] else "")
        cells = [r["code"],r["name"],r["package"],r["description"],r["group"],r["action"],r["source"],loss]
        lines.append("| " + " | ".join(s.replace("|",r"\|") for s in cells) + " |")
    (folder / "review.md").write_text("\n".join(lines),encoding="utf8")
    return info, data, rows


def review_text(info, data, rows, folder):
    lines = [info["summary"], "Charge above 50% and back up important data first.",
             f"Full package details in {folder / 'review.md'}",
             "† Undo cannot restore this app. Reinstall it from Play Store.",
             "Only A is selected by go. Removing an app can sign you out. Data is kept by default."]
    if not data:
        lines.append("UAD-ng unavailable. Local ratings are unverified. Remote dependency checks unavailable.")
    if not any(r["group"]=="A1" for r in rows):
        lines.append("No eligible Glance feed. Checked names, descriptions and " + ", ".join(RULES["feeds"]))
    for prefix, title in LABEL.items():
        group = [r for r in rows if r["code"].startswith(prefix)]
        lines.append(f"\n{title} ({len(group)})")
        if prefix == "R":
            lines.append("Check these first · "+(", ".join(r["code"]+" "+r["name"] for r in group if r["check"]) or "none"))
        if prefix == "K":
            lines.append(", ".join(r["name"] for r in group))
            continue
        for r in group:
            flags = (" †" if r["downloaded"] else "")+(" (already off)" if r["disabled"] else "")
            if r["source"] != "UAD-ng":
                flags += " (AI)"
            lines.append(f"{r['code']}  {r['name']}{flags} [{r['action']}] {r['reason']}")
    lines.append("Protected roles · "+", ".join(sorted(info["protected"])))
    if info["busy"]:
        lines.append(f"Busy in the background · {info['cpu']} % CPU · thermal status {info['thermal']}")
    if info["sdk"] >= 24:
        lines.extend([f"O1  Optimize apps now (5–20 minutes, may warm phone). Verify entries · {info.get('verify')}",
                      "O2  Speed-compile up to ten named packages. Uses extra storage."])
    lines.extend(["\nChoose go for A, go + all Recommended, go except A2, or specific IDs like R1 + V2 + C1.",
                  "Use P numbers individually. For O2 add package names separated by spaces. "
                  "Optional suffix · if refused: disable, restrict or leave. Enter cancel to stop."])
    return "\n".join(lines)


def choose(reply, rows, info):
    """Reject ambiguous selections. Only explicit item codes may select personal apps."""
    indexed = {r["code"].lower():r for r in rows if r["group"] != "Keep"}
    value = reply.lower().strip()
    policy = ""
    match = re.search(r",?\s*if refused:\s*(disable|restrict|leave)$",value)
    if match:
        value, policy = value[:match.start()], match[1]
    selected = set()
    o1, o2 = False, []
    names = {p.lower():p for p in info["installed"]}
    for clause in value.split("+"):
        token, _, excluded = clause.strip().partition(" except ")
        token = token.rstrip(",")
        default = ""
        if token == "go":
            default = "a"
        elif token in {"all recommended","recommended","all advanced","advanced","all expert","expert"}:
            default = {"recommended":"r","advanced":"v","expert":"e"}[token.split()[-1]]
        if default:
            part = {k for k in indexed if k.startswith(default)}
        elif token == "o1" and info["sdk"] >= 24:
            o1 = True
            part = set()
        elif token.startswith("o2 ") and info["sdk"] >= 24:
            o2 = [names.get(p) for p in re.split(r"[, ]+",token[3:].strip())]
            if not 1 <= len(o2) <= 10 or None in o2:
                raise ValueError("Name one to ten installed package IDs for O2.")
            part = set()
        else:
            part = set()
            for label, code in (("advanced ","v"),("recommended ","r"),("expert ","e")):
                if token.startswith(label):
                    default, token = code, token[len(label):]
            for ident in re.split(r"(?:,|\s+and\s+|\s)+", token):
                if ident.isdigit():
                    ident = default+ident
                span = re.fullmatch(r"([arvec])(\d+)-\1(\d+)",ident)
                if span and 0 < int(span[2]) <= int(span[3]) <= len(indexed):
                    part.update(span[1]+str(i) for i in range(int(span[2]),int(span[3])+1))
                elif ident in indexed:
                    part.add(ident)
                else:
                    found = [k for k,r in indexed.items() if ident in (r["package"].lower(),r["name"].lower()) and r["group"]!="C"]
                    if len(found)!=1:
                        raise ValueError("Unknown or ambiguous choice. Use the exact review numbers.")
                    part.add(found[0])
        if not part <= indexed.keys():
            raise ValueError("Unknown number in range.")
        if excluded:
            for key in re.split(r"[, ]+| and ",excluded.replace(" and ",",")):
                if key.isdigit():
                    key = default+key
                if key not in part:
                    raise ValueError("Check the excluded numbers.")
                part.remove(key)
        selected.update(part)
    chosen = [r for k,r in indexed.items() if k in selected]
    removing = {r["package"] for r in chosen if r["action"] in REMOVE}
    if removing.intersection(o2) or any(r["package"] in removing and r["action"] not in REMOVE for r in chosen):
        raise ValueError("Choose only one action for an app being removed.")
    return chosen, policy, o1, o2


def prompt(kind, text, choices=None):
    return dict(kind=kind, text=text, choices=choices or [])


def history(device, selected):
    plan = [dict(package=r["package"],name=r["name"],rating=r["group"]) for r in selected]
    store = state.load_state()
    bucket = state.ensure_bucket(store,"android",device.serial,device.to_dict())
    backup = state.create_backup("android",device.serial,device.to_dict(),"review",plan)
    backup["not_attempted"] = list(plan)
    path = state.save_backup(backup)
    state.save_state(store)

    def attempted(row):
        backup["not_attempted"] = [x for x in backup["not_attempted"] if x["package"] != row["package"]]

    def failure(row, message):
        attempted(row)
        backup["failed"].append(dict(package=row["package"],error=message.replace(device.serial,"[device]"),failed_at=state.utc_now()))
        state.save_backup(backup,path)


    def success(row):
        attempted(row)
        if row["action"] != "uninstall":
            state.save_backup(backup,path)
            return
        record = dict(package=row["package"],name=row["name"],rating=row["group"],removed_at=state.utc_now())
        backup["removed"].append(record)
        state.record_removed(bucket,record)
        state.save_state(store)
        state.save_backup(backup,path)
    def restored(package):
        state.save_restored(store, bucket, {"package": package})
    return success, failure, restored


def workflow(adb, device, folder, args=None):
    failures = False
    round_no = 1
    while True:
        info, data, rows = prepare(adb,device,folder,args,round_no)
        review = review_text(info,data,rows,folder)
        issue = ""
        while True:
            reply = yield dict(prompt("review", review+"\n"+issue), rows=rows, issue=issue,
                               intro=review.split("\n\n")[0], sdk=info["sdk"])
            if reply.lower().strip() in {"cancel","no",""}:
                return "Aborted. Nothing else changed. " + DONE
            try:
                selected, fallback, o1, o2 = choose(reply,rows,info)
            except ValueError as exc:
                issue = str(exc)
                continue
            blocked = dependencies({r["package"] for r in selected if r["action"] in REMOVE},info["installed"],data)
            selected = [r for r in selected if r["package"] not in blocked]
            issue = "\n".join(f"Keeping {p} · {reason}" for p,reason in blocked.items())
            if not (selected or o1 or o2):
                issue += "\nNo eligible changes selected."
                continue
            details = [f"{r['name']} → {r['package']} [{r['action']}]" for r in selected]
            if o1:
                details.append("Optimize apps now")
            if o2:
                details.append("Speed-compile " + ", ".join(o2))
            if any(r["group"]=="A4" for r in selected):
                details.append("Remaining approved stores will be muted. App Market or V-Appstore promo settings may be turned off.")
            if fallback:
                details.append("If refused · " + fallback)
            removing = any(r["action"]=="uninstall" for r in selected)
            options = ["apply","delete data","cancel"] if removing else ["apply","cancel"]
            warning = ("Apply keeps data and cache by default. Delete data permanently deletes app data and cache. "
                       "Rollback cannot recover it. Downloaded apps require reinstallation.") if removing else ""
            answer = yield prompt("confirm", "\n".join([issue,*details,warning,
                "One restart follows changes. Keep the phone connected."]), options)
            if answer.strip().lower() not in options[:-1]:
                return "Aborted. Nothing else changed. " + DONE
            info["delete_data"] = answer.lower().strip()=="delete data"
            break
        with RunLock():
            revalidate(adb,device,info)
            actions = Actions(adb,device,folder,info)
            actions.on_success, actions.on_failure, actions.on_restore = history(device,selected)
            refused = actions.apply(selected)
            if refused and not fallback:
                failures = [r["package"]+" · "+r["result"] for r in log_rows(folder)[info["log_start"]:] if r["result"]!="Success"]
                message = [f"{len(actions.successes)} changes succeeded.", *failures,
                    "Disabling retains storage. Choose all, none, or numbers for these alternatives.",
                    *[f"{i} {r['name']} [{r['action']}]" for i,r in enumerate(refused,1)]]
                while True:
                    answer = (yield prompt("refused","\n".join(message))).strip().lower()
                    if answer in {"none","all"}:
                        refused = refused if answer=="all" else []
                        break
                    nums = re.split(r"[, ]+", answer)
                    if all(n.isdigit() and 1 <= int(n) <= len(refused) for n in nums):
                        refused = [r for i,r in enumerate(refused,1) if str(i) in nums]
                        break
            if fallback == "restrict":
                refused = [dict(r,action="background") for r in refused if r.get("can_background")]
            if refused and fallback!="leave":
                last = actions.apply(refused)
                if fallback=="disable":
                    actions.apply([r for r in last if r["action"]=="background"])
            answer = yield prompt("restart",f"Changes logged in {folder}. Restart once now. "
                                  "If the phone cannot boot, reconnect and run rollback.bat or sh rollback.sh.",["restart","stop"])
            if answer!="restart":
                return f"Verification pending. Rollback files in {folder}."
            actions.restart()
            answer = yield prompt("health",HEALTH,["ok","undo","stop"])
            if answer=="undo":
                actions.recover()
                actions.restart()
                return f"Check the phone again. Reinstall downloaded apps manually. See {folder}."
            if answer!="ok":
                return f"Checks incomplete. See {folder} for rollback."
            manual = screens(adb,device,actions,{r["package"] for r in selected if r["group"]=="A4"})
            if manual:
                answer = yield prompt("manual","\n".join(manual),["done","stop"])
                if answer!="done":
                    return f"Checks incomplete. See {folder}."
            if o1 or o2:
                job = actions.optimization(o1,o2)
                response = None
                while True:
                    try:
                        question = job.send(response)
                    except StopIteration:
                        break
                    response = (yield prompt("optimize",question,["yes","no"]))=="yes"
            try:
                summary = report(adb,device,folder,info,round_no)
            except AdbError:
                if not info.get("reenabled"):
                    raise
                actions.retry([r for r in actions.successes if r["package"] in info["reenabled"]])
                summary = report(adb,device,folder,info,round_no)
        failures = failures or any(r["result"] != "Success" for r in log_rows(folder))
        done = {r["package"] for r in actions.successes if r["action"] in REMOVE}
        remaining = [r["code"]+" "+r["name"] for r in rows if r["code"][0] in "RVEP" and r["package"] not in done]
        answer = yield prompt("report",summary+"\n\nRemaining · "+", ".join(remaining)+
                              "\nDo you want to remove any more apps?",["yes","no"])
        if answer!="yes":
            return ("Some changes failed. See removal_log.csv. " if failures else "") + DONE
        round_no += 1
