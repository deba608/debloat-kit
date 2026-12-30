"""User-zero inventory and measurement snapshots. No package changes here."""

from __future__ import annotations

import csv
import json
import math
import platform
import re
from pathlib import Path
from statistics import median

from .adb import AdbError, parse_package_list
from .policy import ROLES, RULES

PM = "pm list packages --user 0"
TOP = "top -b -n 1 -m 10"
CPUFREQ = "cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq"
LAUNCH = (
    "cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.LAUNCHER "
)
PKG = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)*")


def reader(adb, device):
    def read(command, required=False):
        result = adb.shell(device.serial, command, check=False)
        text = (result.stdout or "").strip()
        errors = text + "\n" + (result.stderr or "")
        if result.returncode or re.search(
            r"Permission Denial|SecurityException|^Error:|Unknown command|Exception occurred",
            errors,
            re.M | re.I,
        ):
            if required:
                raise AdbError("Could not verify " + command + ". Check ADB access before continuing.")
            return ""
        return text

    return read


def version(props):
    raw = props["ro.build.version.sdk"]
    if raw.isdigit():
        sdk = int(raw)
    else:
        release = props["ro.build.version.release"].split(".")
        sdk = {"5.1": 22, "7.1": 25, "8.1": 27, "12.1": 32}.get(
            ".".join(release[:2]),
            dict(zip(map(str, range(5, 18)), [21, 23, 24, 26, 28, 29, 30, 31, 33, 34, 35, 36, 37])).get(
                release[0], 0
            ),
        )
    if sdk < 21:
        raise AdbError("Android 5 or newer could not be verified. Use Settings > Apps instead.")
    return sdk


def inventory(read, folder=None, tag="before"):
    sets = {}
    for name, flag in (
        ("all", " -f -u"),
        ("installed", ""),
        ("system", " -s"),
        ("downloaded", " -3"),
        ("disabled", " -d"),
    ):
        raw = read(PM + flag, True)
        if folder:
            suffix = "" if name == "installed" else "_" + name
            (folder / f"packages_{tag}{suffix}.txt").write_text(raw, encoding="utf8")
        if name == "all":
            sets["paths"] = {pkg: path for path, pkg in re.findall(r"^package:(.+)=([\w.]+)$", raw, re.M)}
        else:
            sets[name] = parse_package_list(raw)
    if not sets["installed"] or not sets["system"] or not all(PKG.fullmatch(p) for p in sets["installed"]):
        raise AdbError("Incomplete or malformed Android inventory. Stopped before changes.")
    sets["preloaded"] = {
        p
        for p, path in sets["paths"].items()
        if path.startswith(
            (
                "/product/data-app/",
                "/cust/app/",
                "/my_preload/",
                "/my_stock/",
                "/my_product/",
                "/system/custom/app/",
            )
        )
    }
    sets["downloaded"].update(
        p for p, path in sets["paths"].items() if path.startswith("/system/custom/app/")
    )
    return sets


def managed(read):
    users = read("pm list users", True)
    policy = read("dumpsys device_policy", True)
    if (
        not re.search(r"UserInfo\{0:", users)
        or not re.search(r"device policy manager state|active admins|enabled device admins", policy, re.I)
        or re.search(r"(device|profile)\s*owners?\s*(?:\(|:|=)(?!\s*(?:null|none|\{\}))", policy, re.I)
    ):
        raise AdbError(
            "Work or school management detected or could not be ruled out. Check with your administrator."
        )
    return policy


def policy_text(policy: str) -> str:
    """Device policy text without lists of ordinary apps, such as apps a work profile would suspend."""
    kept, skip = [], None
    for line in policy.splitlines():
        indent = len(line) - len(line.lstrip())
        if skip is not None and (indent > skip or not line.strip()):
            continue
        skip = None
        if re.search(r"subject to suspension|disallowed_apps\w*\s*:", line, re.I):
            skip = indent
            continue
        kept.append(line)
    return "\n".join(kept)


def role_holders(dump: str) -> dict[str, str]:
    """Parse 'dumpsys role' for ROMs whose 'cmd role' has no get-role-holders."""
    holders: dict[str, str] = {}
    for block in re.findall(r"name=android\.app\.role\.(\w+)\s*(?:holders=([^\n}]*))?", dump):
        holders[block[0].lower()] = block[1].strip()
    return holders


def protect(read, sdk, installed, policy):
    protected = set()
    missing = set()
    dumped: dict[str, str] | None = None

    def dumpsys_role(role):
        nonlocal dumped
        if dumped is None:
            dumped = role_holders(read("dumpsys role")) if sdk >= 29 else {}
        return dumped.get(role, "")

    def record(raw, role=""):
        found = set(re.findall(r"(?<![\w.])[\w]+(?:\.[\w]+)+(?![\w.])", raw)) & installed
        protected.update(found)
        if role and not found:
            missing.add(role)
        return found

    record(policy_text(policy))
    record(read("settings get secure default_input_method"), "keyboard")
    record(read("settings get secure enabled_accessibility_services"))
    for role, fallback in dict(
        dialer="dialer_default_application",
        sms="sms_default_application",
        browser="",
        assistant="assistant",
        call_screening="",
    ).items():
        value = read("cmd role get-role-holders android.app.role." + role.upper()) if sdk >= 29 else ""
        value = value or dumpsys_role(role)
        if not value and role == "browser" and role not in (dumped or {}):
            value = read("dumpsys package preferred-activities")
            record(value)
            # Preferred activities also include unrelated defaults. Keep browser candidates too.
            missing.add("browser")
        if not value and role == "dialer" and sdk >= 23:
            value = read("telecom get-default-dialer")
        if not value and fallback:
            value = read("settings get secure " + fallback)
        if role == "assistant":
            value += "\n" + read("settings get secure voice_interaction_service")
        record(value, role)
    for role, intent in dict(
        home="android.intent.action.MAIN -c android.intent.category.HOME",
        camera="android.media.action.IMAGE_CAPTURE",
        gallery="android.intent.action.VIEW -d content://media/external/images/media/1 -t image/jpeg",
    ).items():
        value = ""
        if sdk >= 24:
            cmd = "cmd package resolve-activity --brief -a " + intent
            value = read(cmd)
            if not value or "Unknown option" in value:
                value = read(cmd.replace(" --brief", ""))
        if "ResolverActivity" in value:
            value = ""
        if not value and role == "home":
            tasks = read("dumpsys activity activities")
            task = re.search(r"Stack #0:|type=home|mActivityType=home|isHomeActivity=true", tasks)
            if task:
                value = tasks[task.start() : task.start() + 900]
        record(value, role)
    if sdk >= 24:
        web = read("dumpsys webviewupdate")
        record("\n".join(line for line in web.splitlines() if "current webview" in line.lower()))
    for p in installed:
        if any(re.search(ROLES[r], p.lower()) for r in missing):
            protected.add(p)
    return dict(protected=protected, unresolved_roles=missing)


def revalidate(adb, device, info):
    read = reader(adb, device)
    policy = managed(read)
    current = inventory(read)
    current.update(protect(read, info["sdk"], current["installed"], policy))
    # An app update moves its files. That changes neither which apps are installed nor what may be removed.
    if any(info[k] != v for k, v in current.items() if k not in ("paths", "preloaded")):
        raise AdbError("Apps or protected roles changed since review. Start again.")


def rollback_help(round_no):
    return (
        f'For this round, run .\\rollback-{round_no}.bat "SERIAL" on Windows or '
        f'sh rollback-{round_no}.sh "SERIAL" on macOS/Linux. Replace SERIAL with the reviewed '
        "phone serial from adb devices. The unnumbered scripts cover all rounds. "
        "Recovery requires an authorized ADB connection."
    )


def log_rows(folder):
    path = folder / "removal_log.csv"
    if not path.exists():
        return []
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def cpu(top, installed):
    active = {}
    idx = None
    for line in top.splitlines():
        cells = line.split()
        if "PID" in cells:
            idx = next((i for i, c in enumerate(cells) if "CPU" in c), None)
        elif idx is not None and len(cells) > idx:
            try:
                percent = float(cells[idx].rstrip("%"))
            except ValueError:
                continue
            for cell in cells:
                pkg = cell.split(":")[0]
                if percent > 30 and pkg in installed:
                    active[pkg] = percent
    return active


def snapshot(read, folder, sdk, tag, before):
    def save(key, cmd):
        raw = read(cmd)
        if key == "top" and not raw:
            raw = read("top -n 1 -m 10")
        (folder / f"{key}_{tag}.txt").write_text(raw, encoding="utf8")
        return raw

    data = inventory(read, folder, tag)
    for name, cmd in dict(
        df="df /data",
        uptime="uptime",
        seconds="cat /proc/uptime",
        meminfo="dumpsys meminfo",
        battery="dumpsys battery",
    ).items():
        save(name, cmd)
    if before:
        save("diskstats", "dumpsys diskstats")
        if sdk >= 24:
            dex = save("dexopt", "dumpsys package dexopt")
            data["verify"] = dex.count("status=verify") if "status=" in dex else "not measured"
    save("cpufreq", CPUFREQ)
    top = TOP if sdk >= 24 else "top -n 1 -m 10"
    active = cpu(save("top", top), data["installed"])
    if active and before:
        read("sleep 10", True)
        repeat = cpu(save("top_repeat", top), data["installed"])
        active = {p: repeat[p] for p in active if p in repeat}
    thermal = re.search(
        r"Thermal Status:\s*(\d+)", save("thermal", "dumpsys thermalservice") if sdk >= 29 else ""
    )
    data.update(busy=set(active), cpu=active, thermal=thermal[1] if thermal else "not measured")
    return data


def survey(adb, device, folder: Path, round_no=1):
    read = reader(adb, device)
    props = {key: read("getprop " + key) for key in RULES["props"]}
    sdk = version(props)
    policy = managed(read)
    tag = "before" if round_no == 1 else f"before_round{round_no}"
    info = snapshot(read, folder, sdk, tag, True)
    installed = info["installed"]
    info.update(protect(read, sdk, installed, policy))
    restore = sdk >= 26
    if 23 <= sdk <= 25:
        probe = adb.shell(device.serial, "cmd package install-existing", check=False)
        restore = bool(
            re.search(
                r"(?:no|missing|expected|required)\s+(?:package name|argument|package\b)|(?:package name|argument) (?:expected|required)",
                (probe.stdout or "") + (probe.stderr or ""),
                re.I,
            )
        )
    ops = "cmd appops" if sdk >= 24 else "appops"
    query = read("cmd appops query-op SYSTEM_ALERT_WINDOW allow") if sdk >= 24 else ""
    overlays = set(query.split()) & installed
    if not query or "Unknown" in query:
        overlays = {
            p
            for p in installed
            if re.search(r"SYSTEM_ALERT_WINDOW:\s*allow", read(f"{ops} get {p} SYSTEM_ALERT_WINDOW"))
        }
    launchable = {p for p in overlays if sdk >= 24 and p + "/" in read(LAUNCH + p)}
    buckets = {}
    if sdk >= 28:
        for p in (info["downloaded"] | info["busy"]) & installed:
            raw = read("am get-standby-bucket " + p)
            if raw.isdigit():
                buckets[p] = int(raw)
    brand = props["ro.product.brand"] or device.manufacturer
    manufacturer = props["ro.product.manufacturer"] or device.manufacturer
    model = props["ro.product.model"] or device.model
    skins = {
        "ro.mi.os.version.name": "HyperOS",
        "ro.miui.ui.version.name": "MIUI",
        "ro.build.version.realmeui": "realme UI",
        "ro.build.version.oneui": "One UI",
        "ro.oxygen.version": "OxygenOS",
        "ro.build.version.opporom": "ColorOS",
        "ro.build.version.emui": "EMUI",
        "ro.build.version.magic": "MagicOS",
    }
    skin = " ".join(
        f"{skins.get(k, k.split('.')[-1])} {v}"
        for k, v in props.items()
        if v
        and k.startswith("ro.")
        and k
        not in {
            "ro.product.brand",
            "ro.product.model",
            "ro.product.manufacturer",
            "ro.build.version.sdk",
            "ro.build.version.release",
            "ro.config.low_ram",
        }
    )
    carrier = (
        props["gsm.sim.operator.alpha"].strip(", ")
        or props["gsm.operator.alpha"].strip(", ")
        or "not reported"
    )
    summary = (
        f"{platform.system()} · {manufacturer} {brand} {model} · Android {props['ro.build.version.release']} "
        f"(SDK {sdk}) · {skin} · carrier {carrier}\n{len(installed)} apps for user 0. "
    )
    notes = []
    if not restore:
        notes.append("System apps will be hidden or disabled and keep their files.")
    go = props.get("ro.config.low_ram", "").lower() == "true"
    if go:
        notes.append("Android Go: Go apps such as Files Go stay in Probably yours.")
    if sdk >= 37:
        notes.append("The phone may refuse all preinstalled uninstalls.")
    if sdk < 24:
        notes.append("Background controls and optimization unavailable. Use Settings > Apps > Battery.")
    summary += " ".join(notes)
    info.update(
        sdk=sdk,
        go=go,
        restore=restore,
        brand=brand,
        manufacturer=manufacturer,
        model=model,
        skin=skin,
        carrier=carrier,
        android=props["ro.build.version.release"],
        notes=notes,
        summary=summary.strip(),
        overlays=overlays,
        launchable=launchable,
        buckets=buckets,
        log_start=len(log_rows(folder)),
    )
    return info


def stats(folder, tag):
    def get(key):
        path = folder / f"{key}_{tag}.txt"
        return path.read_text(encoding="utf8") if path.exists() else ""

    raw = get("meminfo").replace(",", "")
    pss = None
    if "Total PSS by process:" in raw:
        pss = {}
        section = raw.split("Total PSS by process:")[1].split("Total ")[0]
        for n, name in re.findall(r"(\d+)\s*[Kk]B?:\s+([\w.]+)(?=[:\s])", section):
            pss[name] = pss.get(name, 0) + int(n) / 1024
    values = {}
    for name in ("Used RAM", "Free RAM", "Total RAM"):
        found = re.search(name + r":\s*(\d+)\s*[kK]B?", raw)
        values[name] = int(found[1]) / 1024 if found else None
    for line in get("df").splitlines():
        match = re.search(r"^\S+\s+([\d.]+[GMK]?)\s+([\d.]+[GMK]?)\s+([\d.]+[GMK]?)(?:\s|$)", line)
        if match:
            for k, s in zip(("used", "free"), match.groups()[1:]):
                values[k] = float(s.rstrip("GMK")) * {"G": 1024, "M": 1}.get(s[-1], 1 / 1024)
    seconds = get("seconds").split()
    values["uptime"] = float(seconds[0]) if seconds and re.fullmatch(r"\d+(\.\d+)?", seconds[0]) else None
    for suffix in ("", "_system", "_downloaded", "_disabled"):
        values["packages" + suffix] = parse_package_list(
            (folder / f"packages_{tag}{suffix}.txt").read_text(encoding="utf8")
        )
    khz = [int(n) for n in get("cpufreq").split() if n.isdigit()]
    values["cpufreq"] = max(khz) / 1000 if khz else None
    values.update(
        pss=pss, disk=get("diskstats"), cpu=cpu(get("top"), values["packages"]), thermal=get("thermal")
    )
    return values


def estimate(raw, removed):
    try:
        data = {
            k: json.loads(v)
            for k, v in re.findall(
                r"^(Package Names|App Sizes|App Data Sizes|Cache Sizes):\s*(\[.*\])", raw, re.M
            )
        }
        names = data["Package Names"]
        found = removed.intersection(names)
        if found:
            size = sum(
                data[k][i]
                for i, p in enumerate(names)
                if p in removed
                for k in ("App Sizes", "App Data Sizes", "Cache Sizes")
            )
            return f"{size / 1048576:,.0f} MB for {len(found)} of {len(removed)} apps"
    except (KeyError, ValueError, TypeError, IndexError):
        pass
    return "not measured (no matching size data)"


def table(before, after, log, folder):
    lines = ["| Measure | Before | After | Change |", "|---|---:|---:|---:|"]

    def row(label, a, b, unit=""):
        def fmt(n, change=False):
            if n is None:
                return "not measured"
            return (f"{n:+,.0f}" if change and round(n) else f"{n:,.0f}") + unit

        delta = b - a if a is not None and b is not None else None
        lines.append(f"| {label} | {fmt(a)} | {fmt(b)} | {fmt(delta, True)} |")

    def changed(actions):
        return {r["package"] for r in log if r["result"] == "Success" and r["action"] in actions}

    removed = changed({"uninstall", "hide"}) - after["packages"]
    disabled = changed({"disable"}) & after["packages_disabled"]
    for suffix, label in zip(
        ("", "_system", "_downloaded", "_disabled"),
        (
            "Apps installed for me (pm list)",
            "of which preinstalled (system)",
            "of which downloaded",
            "Disabled apps",
        ),
    ):
        row(label, len(before["packages" + suffix]), len(after["packages" + suffix]))
    for key in ("used", "free"):
        row(f"Storage {key} on /data", before.get(key), after.get(key), " MB")

    def ram(s, apps):
        if s["pss"] is not None:
            return sum(s["pss"].get(p, 0) for p in apps)

    for name, apps in (("removed", removed | disabled), ("background-restricted", changed({"background"}))):
        if apps or name == "removed":
            row(
                f"RAM used by the {name} apps (PSS)",
                ram(before, apps),
                ram(after, apps & after["packages"]),
                " MB",
            )
    for key in ("Used RAM", "Free RAM", "Total RAM"):
        row(key + " (whole phone)", before[key], after[key], " MB")
    row("Phone on-time when measured (uptime)", before["uptime"], after["uptime"], " s")
    if before["cpu"]:
        row("Busiest app CPU", max(before["cpu"].values()), max(after["cpu"].values(), default=None), "%")

        def thermal(s):
            m = re.search(r"Thermal Status:\s*(\d+)", s["thermal"])
            return int(m[1]) if m else None

        row("Thermal status", thermal(before), thermal(after))
        row("Fastest CPU core clock", before["cpufreq"], after["cpufreq"], " MHz")

    def launches(tag):
        path = folder / f"launch_{tag}.txt"
        return json.loads(path.read_text(encoding="utf8")) if path.exists() else {}

    if any(r["group"] == "Optimize" for r in log):
        start, end = launches("before"), launches("after")
        for p, v in start.items():
            row(
                f"App launch time, {p} (median of 5)",
                median(v) if len(v) == 5 else None,
                median(end[p]) if len(end.get(p, [])) == 5 else None,
                " ms",
            )
    lines.extend(
        [
            "",
            "Estimated app footprint from diskstats including data and cache · "
            + estimate(before["disk"], removed)
            + ". This is not the amount freed.",
            "Verified changes · "
            + ", ".join(
                f"{a} {len(changed({a}))}"
                for a in ("uninstall", "hide", "disable", "mute", "restrict", "background")
            ),
        ]
    )
    for label, diff in [
        ("Unexpected disappearances", before["packages"] - after["packages"] - removed),
        ("New apps", after["packages"] - before["packages"]),
        ("Still installed after removal", changed({"uninstall", "hide"}) & after["packages"]),
    ]:
        if diff:
            lines.append(label + " · " + ", ".join(sorted(diff)))
    return "\n".join(lines)


def report(adb, device, folder, info, round_no=1, on_phone=False):
    from datetime import date

    read = reader(adb, device)
    for _ in range(3):
        raw = read("cat /proc/uptime", True).split()
        if not raw or not re.fullmatch(r"\d+(\.\d+)?", raw[0]):
            raise AdbError("Cannot confirm uptime after restart.")
        if float(raw[0]) >= 180:
            break
        for seconds in range(math.ceil(181 - float(raw[0])), 0, -20):
            read("sleep " + str(min(20, seconds)), True)
    else:
        raise AdbError("Uptime below three minutes. Check the phone.")
    snapshot(read, folder, info["sdk"], "after", False)
    log = log_rows(folder)
    current = log[info["log_start"] :]
    after = stats(folder, "after")
    info["reenabled"] = {
        r["package"] for r in current if r["action"] == "disable" and r["result"] == "Success"
    } - after["packages_disabled"]
    if info["reenabled"]:
        raise AdbError("Turned back on · " + ", ".join(sorted(info["reenabled"])))
    tag = "before" if round_no == 1 else f"before_round{round_no}"
    first = stats(folder, tag)

    def measure(label, key, unit="", count=False):
        a, b = first.get(key), after.get(key)
        if count:
            a, b = len(a or ()), len(b or ())
        return dict(label=label, before=a, after=b, unit=unit)

    # Plain results for the browser page; report.md keeps the full detail.
    info["report_data"] = dict(
        changes=[dict(package=r["package"], action=r["action"], result=r["result"]) for r in current],
        measures=[
            measure("Apps on the phone", "packages", count=True),
            measure("Turned-off apps", "packages_disabled", count=True),
            measure("Free storage", "free", " MB"),
            measure("RAM in use", "Used RAM", " MB"),
        ],
    )
    maker = (info["brand"] + " " + info["manufacturer"]).lower()
    tips = []
    for brands, instructions in [
        (
            "xiaomi|redmi|poco",
            "Lock screen > Glance or Wallpaper Carousel. Turn off recommendations in Security, Themes and File Manager. Check Authorization & revocation for MSA.",
        ),
        (
            "oppo|realme|oneplus",
            "Wallpapers & style > Lock Screen Magazine. Turn off App suggestions in Home screen settings and recommendations under Privacy or Additional settings.",
        ),
        (
            "samsung",
            "Lock screen > Wallpaper services > None. Check Customization Service and Galaxy Store marketing notifications.",
        ),
        (
            "vivo|iqoo",
            "Wallpaper and lock screen > Lock screen poster. Check V-Appstore, Browser and i Manager for push and recommendation switches.",
        ),
        ("motorola|nothing|cmf", "Settings > Lock screen > Glance. Turn off stories."),
    ]:
        if re.search(brands, maker):
            tips.append(instructions)
    lines = [
        f"# Prompt version 2026-12-18.2 · {info['brand']} {info['model']} · {date.today()}",
        f"## Round {round_no}",
        table(stats(folder, tag), after, current, folder),
    ]
    if round_no > 1:
        lines.extend(["## Total since first scan", table(stats(folder, "before"), after, log, folder)])
    lines.extend(
        [
            "## Activity and failures",
            *[f"- {r['group']} · {r['package']} · {r['action']} · {r['result']}" for r in log],
            "Data and cache deletion selected this round."
            if info.get("delete_data")
            else "Removal requested retention of data and cache.",
            "System files remain on the phone. Free space also changes with caches and updates. Older Android rounds storage values.",
            "RAM before restart and after startup includes different background work. Missing fields were not reported by Android.",
            "Confirm that lock-screen stories are gone. In Settings > Lock screen, turn off Glance, Magazine, Carousel or Wallpaper services. "
            "For remaining stores use Settings > Apps > Notifications. Check store settings for recommendations and sponsored shortcuts.",
            *tips,
            "For pop-ups check Special app access > Display over other apps. For blocked background controls open Apps > Battery > Restricted.",
            "Remove leftover sponsored shortcuts from Home without opening them. Real installed games appear in the package list.",
            "Try Settings > Accessibility > Remove animations. System updates can bring apps back.",
            *(
                ["Restore removed apps from History. Reinstall downloaded apps from Play Store. "
                 "Restoring cannot recover deleted data."]
                if on_phone
                else [
                    f"Session files in {folder} · " + ", ".join(sorted(p.name for p in folder.iterdir())),
                    rollback_help(round_no),
                    "Reinstall downloaded apps from Play Store. Rollback cannot recover deleted data.",
                    "When finished turn off USB debugging and Developer options.",
                ]
            ),
        ]
    )
    text = "\n\n".join(lines)
    (folder / "report.md").write_text(text, encoding="utf8")
    return text
