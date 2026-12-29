"""Android review policy. Local exceptions take precedence over catalog ratings."""

from __future__ import annotations

import hashlib
import json
import re
from importlib.resources import files
from urllib.request import urlopen

from .catalog import load_catalog
from .planner import is_protected

RULES = json.loads((files("debloat") / "data" / "android_rules.json").read_text(encoding="utf8"))
KNOWN = {k: {p.lower() for p in v} for k, v in RULES.items()}
UNKNOWN = "Unknown. Keep installed."  # reason for packages no rule or list describes
# Pinned so a review gives the same ratings until the pin is moved on purpose.
# Review with python tools/update_uad_pin.py --check before applying --reviewed FULL_COMMIT.
UAD_COMMIT = "3ad76093ac019a39a71a0bb36c34fcd348031762"  # 2026-12-23
UAD_SHA256 = "bf4afd3107a6fe3c8dcce4835b563dcc9a7257b962cb0c9a8b75aad1749a3015"
URL = (
    "https://raw.githubusercontent.com/Universal-Debloater-Alliance/"
    f"universal-android-debloater-next-generation/{UAD_COMMIT}/resources/assets/uad_lists.json"
)
WORDS = tuple(
    """ims telephony volte vowifi wfc cellbroadcast emergency sos overlay rro framework setupwizard
provision updater ota fota systemupdate biometric fingerprint faceunlock facerecognition camera snapcam
gallery album keyguard lockscreen mediaprovider securitycenter knox findmy""".split()
)
ROLES = dict(
    home="launcher|home",
    keyboard="keyboard|inputmethod|ime$",
    browser="browser|chrome|firefox",
    dialer="dialer|contacts|incall|phone",
    sms="messag|sms|mms",
    assistant="assistant|quicksearchbox|bixby",
    call_screening="truecaller|caller.?id",
    camera="camera|snapcam",
    gallery="gallery|album|photos",
)
REMOVE = {"uninstall", "disable", "hide"}
# Android Go (ro.config.low_ram=true) ships Go builds that may be the only search, files or maps app.
GO_APPS = {
    "com.google.android.apps.searchlite",
    "com.google.android.apps.assistant",
    "com.google.android.apps.nbu.files",
    "com.google.android.apps.mapslite",
    "com.google.android.apps.navlite",
    "com.google.android.apps.photosgo",
    "com.google.android.apps.youtube.mango",
    "com.google.android.gm.lite",
}


def _bundled() -> bytes:
    """The pinned list shipped inside the app, if this build carries one (the Android app does)."""
    try:
        return (files("debloat") / "data" / "uad_lists.json").read_bytes()
    except OSError:
        return b""


def load_uad(folder, offline=False):
    """The pinned UAD-ng list: bundled copy, then the session copy, then a download unless offline."""
    path = folder / "uad_lists.json"
    def pinned(raw):
        return hashlib.sha256(raw).hexdigest() == UAD_SHA256
    try:
        raw = _bundled()
        if not pinned(raw):
            raw = path.read_bytes() if path.exists() else b""
        if not pinned(raw):
            if offline:
                return {}
            with urlopen(URL, timeout=12) as response:
                raw = response.read(12_000_000)
            if not pinned(raw):
                return {}
            path.write_bytes(raw)
        data = json.loads(raw)
        for item in data.values():
            if not isinstance(item.get("description"), str) or not isinstance(item.get("removal"), str):
                return {}
            for key in ("neededBy", "dependencies"):
                if not isinstance(item.get(key), list) or not all(isinstance(x, str) for x in item[key]):
                    return {}
        return data
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def dependencies(selected, installed, uad):
    names = {p.lower(): p for p in installed}
    needs = {p: set() for p in installed}
    for key, item in uad.items():
        pkg = names.get(key.lower())
        if not pkg:
            continue
        for other in item.get("dependencies", []):
            if other.lower() in names:
                needs[names[other.lower()]].add(pkg)
        needs[pkg].update(names[x.lower()] for x in item.get("neededBy", []) if x.lower() in names)
    pending = selected & installed
    blocked = {}
    while True:
        changed = {
            p: "Needed by " + ", ".join(sorted(needs[p] - pending)) for p in pending if needs[p] - pending
        }
        if not changed:
            return blocked
        blocked.update(changed)
        pending = pending.difference(changed)


def safety(p, text, feed, info):
    if p in KNOWN["keep"] or (is_protected(p) and p not in KNOWN["ads"]):
        return True
    if p.startswith(
        (
            "com.google.android.networkstack",
            "com.google.android.trichromelibrary",
            "com.samsung.android.samsungpass",
        )
    ):
        return True
    if any(re.search(ROLES.get(role, r"(?!)"), p + " " + text) for role in info.get("unresolved_roles", ())):
        return True
    if not feed and any(w.startswith(WORDS) or w.endswith(WORDS) for w in re.split("[._]", p)):
        return True
    return bool(
        re.search(
            r"(?:^|[._])(?:daemon|sim|uim)|atfwd|iwlan|volte|vowifi|wfc|wfo|xdivert|qcrilmsgtunnel|"
            r"confdialer|vsim|simactivate|entitlement|kryten|securepay|phonemanager|secure$|"
            r"wifi|bluetooth|colorservice|qcolor|powersavemode|ifaa|soter|trustservice|credentialmanager|"
            r"touchservice|mainline|adservices|ondevicepersonalization|federatedcompute|launcher|"
            r"keyboard|inputmethod|systemui|alwaysondisplay|thememanager|wallpaperpicker|navigationbar|controlcenter",
            p,
        )
        or re.search(
            r"emergency|public announcement|personal safety|wi-?fi|bluetooth|aptx|captive portal|"
            r"hotspot login|biometric authentication|payment authentication",
            text,
        )
    )


DISPLAY_NAMES = {
    "com.glance.internet": "Glance",
    "com.glance.lockscreenm": "Glance on Motorola",
    "com.miui.android.fashiongallery": "Wallpaper Carousel",
    "com.vivo.magazine": "Lock screen poster",
    "com.heytap.pictorial": "Lock Screen Magazine",
    "com.coloros.pictorial": "Lock Screen Magazine",
    "com.oakever.tiletrip": "Tile Explorer",
    "com.katanlabs.matchballgame": "Collect Ball",
    "com.katanlabs.worm.ioeatemall": "Worm family",
    "com.vivo.appstore": "V-Appstore",
    "com.heytap.market": "App Market",
    "com.oppo.market": "App Market",
    "com.sec.android.app.samsungapps": "Galaxy Store",
    "com.indus.appstore": "Indus Appstore",
    "com.nearme.gamecenter": "Game Center",
    "com.taboola.scoop": "Taboola news",
    "com.motorola.smartfeed": "Moto Smart Feed",
    "com.google.android.apps.nbu.paisa.user": "Google Pay",
    "com.google.android.as": "Android System Intelligence",
    "com.google.android.as.oss": "Private Compute Services",
    "com.google.android.gms": "Google Play services",
    "com.google.android.gsf": "Google Services Framework",
    "com.google.android.apps.subscriptions.red": "Google One",
    "com.google.android.apps.restore": "Google Restore",
    "com.google.android.apps.turbo": "Device Health Services",
    "com.google.android.apps.googleassistant": "Google Assistant",
    "com.google.android.apps.messaging": "Google Messages",
    "com.google.android.apps.nbu.files": "Files by Google",
    "com.google.android.apps.chromecast.app": "Google Home",
    "com.google.android.googlequicksearchbox": "Google",
    "com.google.android.inputmethod.latin": "Gboard",
    "com.google.android.marvin.talkback": "Android Accessibility Suite",
    "com.google.android.projection.gearhead": "Android Auto",
    "com.google.android.gms.location.history": "Google Location History",
    "com.google.android.gms.supervision": "Family Link",
    "com.google.android.ims": "Carrier Services",
    "com.google.android.tts": "Speech Services by Google",
    "com.google.android.feedback": "Google Feedback",
    "com.google.ar.lens": "Google Lens",
    "com.google.android.apps.tachyon": "Google Meet",
    "com.google.android.keep": "Google Keep",
    "com.google.android.calculator": "Calculator",
    "com.google.android.deskclock": "Clock",
    "com.google.android.dialer": "Phone",
    "com.google.android.contacts": "Contacts",
    "com.google.android.calendar": "Google Calendar",
    "com.android.chrome": "Chrome",
    "com.android.vending": "Google Play Store",
    "com.android.partnerbrowsercustomizations.example": "Partner browser bookmarks",
    "com.android.egg": "Android Easter Egg",
    "com.android.traceur": "System Tracing",
    "com.android.stk": "SIM Toolkit",
    "com.android.bips": "Default Print Service",
    "com.android.mms.service": "MMS Service",
    "com.android.email.partnerprovider": "Email partner settings",
    "com.android.theme.font.notoserifsource": "Noto Serif font",
    "com.applovin.array.apphub.vincere": "AppLovin App Hub",
    "com.heytap.browser": "HeyTap Browser",
    "com.heytap.mcs": "HeyTap Push Messages",
    "com.nearme.romupdate": "ROM Update Service",
    "com.nearme.statistics.rom": "OPPO User Experience Program",
    "com.oplus.commercial": "OPPO Commercial Content",
    "com.oplus.lfeh": "OPPO Logging",
    "com.oppo.operationmanual": "User Manual",
    "com.oppo.quicksearchbox": "OPPO Quick Search",
    "com.oppoex.afterservice": "E-Warranty Card",
    "com.realme.link": "realme Link",
    "com.realmecomm.app": "realme Community",
    "com.realmestore.app": "realme Store",
    "com.sprd.engineermode": "Engineer Mode",
    "com.sprd.logmanager": "Log Manager",
    "com.spreadtrum.sgps": "Unisoc GPS",
    "com.spreadtrum.proxy.nfwlocation": "Carrier Location",
    "com.truecaller": "Truecaller",
    "com.whatsapp": "WhatsApp",
    "com.phonepe.app": "PhonePe",
    "net.one97.paytm": "Paytm",
    "in.amazon.mshop.android.shopping": "Amazon Shopping",
}

VENDORS = {
    "google": "Google", "android": "Android", "coloros": "ColorOS", "heytap": "HeyTap", "oplus": "OPPO",
    "oppo": "OPPO", "nearme": "OPPO", "realme": "realme", "sprd": "Unisoc", "spreadtrum": "Unisoc",
    "unisoc": "Unisoc", "samsung": "Samsung", "sec": "Samsung", "miui": "Xiaomi", "xiaomi": "Xiaomi",
    "vivo": "vivo", "bbk": "vivo", "huawei": "Huawei", "hihonor": "Honor", "motorola": "Motorola",
    "oneplus": "OnePlus", "transsion": "Transsion", "facebook": "Facebook", "microsoft": "Microsoft",
}
GENERIC = {
    "com", "org", "net", "in", "android", "app", "apps", "service", "services", "provider", "providers",
    "overlay", "ui", "client", "internal", "user", "module", "mainline", "resources", "system", "core",
    "forframework", "modules", "gmsconfig", "priv", "proxy", "plugin", "globalactions", "server",
}
ABBREVIATIONS = {
    "ui": "UI", "ota": "OTA", "ims": "IMS", "nfc": "NFC", "gps": "GPS", "sms": "SMS", "mms": "MMS",
    "vpn": "VPN", "html": "HTML", "mtp": "MTP", "uwb": "UWB", "wifi": "Wi-Fi", "midi": "MIDI", "sim": "SIM",
    "tts": "TTS", "cts": "CTS", "pac": "PAC", "rf": "RF", "ext": "Extension",
}
NAME_WORDS = sorted({
    "account", "assistant", "auto", "backup", "battery", "box", "browser", "calendar", "calibration", "call",
    "camera", "cell", "center", "clock", "cloud", "compass", "config", "contacts", "desk", "dialer", "document",
    "download", "engineer", "factory", "feedback", "file", "game", "gallery", "health", "home", "keyboard",
    "launcher", "location", "lock", "log", "manager", "market", "media", "message", "mode", "music", "network",
    "notes", "operation", "phone", "photo", "power", "print", "quick", "recorder", "screen", "search", "secret",
    "setup", "sim", "sound", "store", "theme", "tool", "tools", "update", "validation", "video", "wallpaper",
    "weather", "wizard", "save", "manual", "broadcast", "receiver", "space", "boot", "silent", "reboot",
    "bluetooth", "midi", "bookmark", "bookmarks", "extensions", "carrier", "default", "cert", "installer",
    "companion", "device", "devices", "dynamic", "external", "storage", "html", "viewer", "input", "key",
    "chain", "local", "transport", "managed", "provisioning", "pac", "processor", "spooler", "blocked",
    "number", "partner", "dictionary", "handler", "shared", "shell", "push", "picker", "live", "cropper",
    "portal", "login", "captive", "permission", "controller", "package", "sandbox", "safety", "half",
    "sheet", "warning", "updater", "metadata", "slice", "initializer", "one", "time", "vpn", "dialogs",
    "dialog", "documents", "ui", "entitlement", "ims", "sms", "mms", "nfc", "gps", "ota", "wifi",
    "emergency", "dialer", "confirm", "assistant", "activation", "reg", "toolkit", "rf", "core", "engine",
    "secret", "privacy", "personalization", "on", "telemetry", "config", "registry", "tethering", "stack",
    "service", "services", "sdk", "server", "cell", "broadcast",
}, key=len, reverse=True)


def _words(segment: str) -> str:
    """Split glued or camelCase words: 'engineermode' -> 'Engineer Mode'."""
    parts = re.sub(r"([a-z])([A-Z])", r"\1 \2", segment).replace("_", " ").split()
    out = []
    for part in parts:
        low, found = part.lower(), []
        while low:
            word = next((w for w in NAME_WORDS if low.startswith(w)), None)
            if not word:
                found = []
                break
            found.append(word)
            low = low[len(word):]
        out.extend(found) if found else out.append(part)
    words = [re.sub(r"\d+$", "", word) for word in out]
    return " ".join(ABBREVIATIONS.get(w.lower(), w.capitalize()) for w in words if w).strip()


def friendly_name(package: str, description: str = "") -> str:
    """A readable app name for people who do not know package IDs."""
    p = package.lower()
    if p in DISPLAY_NAMES:
        return DISPLAY_NAMES[p]
    # UAD-ng descriptions often start with the app's name, then a link or note in brackets.
    match = re.match(r"^([A-Z][\w&+'./ -]{2,38}?)\s*\((?:https?://|previously|formerly)", description)
    if match and not re.search(r"\b(the|this|is|are|it|of|for|to)\b", match[1]):
        return match[1].strip()
    segments = p.split(".")
    if "auto_generated_rro" in p:
        return "System settings overlay"
    vendor = next((VENDORS[s] for s in segments[:3] if s in VENDORS and s not in {"android"}), "")
    useful = [s for s in segments[1:] if s not in GENERIC and s not in VENDORS and len(s) > 1]
    if not useful:
        return vendor or package.rsplit(".", 1)[-1].capitalize()
    name = _words(useful[-1])
    plain = re.sub(r"\d+$", "", useful[-1])
    # 'engineermode.camera' is the Engineer Mode camera test, not a camera app.
    if len(useful) > 1 and plain in NAME_WORDS and "overlay" not in segments:
        name = f"{_words(useful[-2])} {name}"
    if vendor and vendor.lower() not in name.lower():
        name = f"{vendor} {name}"
    if "overlay" in segments or "resources" in segments:
        name += " overlay"
    return name


def subgroup(row):
    group = row["group"]
    if group.startswith("A") and group != "Advanced":
        return {"A1": "Lock-screen feeds", "A2": "Ads and promos", "A3": "Pop-ups", "A4": "App stores"}[group]
    if row["reason"].startswith("Partner preload"):
        return "Games and partner apps"
    if re.search(
        "telemetry|analytics|tracking|statistics|logging", row["package"] + " " + row["description"], re.I
    ):
        return "Tracking and logs"
    if row["package"].lower() in KNOWN["promo"]:
        return "Ads and promos"
    return "Phone-maker extras and other apps"


def classify(info, uad):
    installed = info["installed"]
    local = {e.package.lower(): e for e in load_catalog()}
    ratings = {}
    for key, item in uad.items():
        k = key.lower()
        ratings[k] = item if k not in ratings else {"removal": "Unsafe"}
    sdk = info["sdk"]
    off = "hide" if sdk < 23 else "disable"
    rows = []
    for pkg in sorted(installed):
        p = pkg.lower()
        item = ratings.get(p, {})
        rating = item.get("removal", "")
        desc = " ".join((item.get("description") or "").split())
        text = desc.lower()
        entry = local.get(p)
        name = entry.name if entry else friendly_name(pkg, desc)
        downloaded = pkg in info.get("downloaded", set())
        disabled = pkg in info.get("disabled", set())
        remove = "uninstall" if downloaded or info.get("restore", sdk >= 26) else off
        feed = p != "com.google.android.apps.magazines" and (
            p in KNOWN["feeds"]
            or p.startswith(("com.inmobi.", "com.taboola."))
            or re.search("glance|pictorial|fashiongallery|magazine", p)
            or re.search(
                r"(?<!at a )\bglance\b|lock.screen (stories|magazine)|wallpaper carousel|trending stories",
                text,
            )
        )
        store = p in KNOWN["store"] or (
            not downloaded
            and re.search(r"^(?:[\w-]+ ){0,2}app(?:lication)? store\b", text)
            and "required" not in text
        )
        ad = p in KNOWN["ads"] or p.startswith(
            (
                "com.aura.oobe.",
                "com.ironsource.appcloud.",
                "com.dti.",
                "com.digitalturbine.",
                "com.android.partnerbrowsercustomizations.",
            )
        )
        partner = p in KNOWN["partner"] or (
            pkg in info.get("preloaded", set())
            and re.search("game|shopping|travel|streaming|instant cash|loan", text)
        )
        if p in {"com.phonepe.app", "net.one97.paytm", "com.truecaller"} and downloaded:
            partner = pkg in info.get("preloaded", set())
        personal = p in KNOWN["personal"] or (info.get("go") and p in GO_APPS) or re.search(
            "messaging|banking|payment|wallet|whatsapp|calculator|clock|notes|filemanager|recorder|weather|music|"
            "widget|health|gesture|wellbeing|netflix|myjio|digilocker|aadhaar|aarogyasetu|umang",
            p + " " + text,
        )
        unsafe_core = p in {"com.miui.core", "com.iqoo.secure"}
        if rating == "Expert" and not feed:
            remove = off
        dangerous = unsafe_core or pkg in info.get("protected", set()) or safety(p, text, feed, info)
        unsafe = rating == "Unsafe" or (entry and entry.rating in ("never", "unsafe"))
        background = bool(
            not dangerous
            and not unsafe
            and sdk >= 24
            and not disabled
            and info.get("buckets", {}).get(pkg) not in (5, 50)
            and not re.search(
                "whatsapp|messag|orca|bank|wallet|paisa|phonepe|paytm|payment|alarm|clock|"
                "fitness|health|stepcounter|accessibility|vpn|keyboard|truecaller|dialer|"
                "caller.?id|authenticator|pushservice",
                p + " " + text,
            )
        )
        overlay = bool(
            pkg in info.get("overlays", ())
            and not dangerous
            and not unsafe
            and (store or re.search("weather|browser|shopping|video|game|music|news|market", p))
            and (store or pkg in info.get("launchable", ()) or sdk < 24)
            and not re.search(
                "truecaller|screenrecorder|caller.?id|incall|videoplayer|messaging|showcaller|hiya", p
            )
        )

        def add(group, action, reason):
            if group != "Keep":
                if action == "uninstall" and p.startswith(("com.vivo.", "com.bbk.")):
                    if "vos" in info.get("skin", "").lower():
                        reason += " vOS may refuse removal and disabling."
                    elif "originos" in info.get("skin", "").lower():
                        reason += " OriginOS may refuse removal (DELETE_FAILED_USER_RESTRICTED)."
                if action in {"mute", "restrict", "background"} and re.search(
                    "oppo|oneplus|realme|coloros|oxygenos",
                    str(info.get("skin", "")) + str(info.get("brand", "")),
                    re.I,
                ):
                    reason += " ColorOS may block this."
                if p == "com.samsung.android.dynamiclock" and "com.samsung.systemui.lockstar" in installed:
                    reason += " LockStar customization may stop."
                if p in {
                    "com.heytap.market",
                    "com.nearme.gamecenter",
                    "com.nearme.instant.platform",
                    "com.oplus.olc",
                    "com.vivo.magazine",
                }:
                    reason += " May refuse removal (DELETE_FAILED_INTERNAL_ERROR)."
                if p.startswith(("com.miui.", "com.mi.")) and (
                    "hyperos" in str(info.get("skin", "")).lower()
                    or "os.version.name" in str(info.get("skin", ""))
                ):
                    reason += " HyperOS may refuse removal (-1000)."
                if p == "com.truecaller":
                    reason += " Caller ID, settings and blocked numbers may be lost."
            rows.append(
                dict(
                    package=pkg,
                    name=name,
                    group=group,
                    action=action,
                    reason=reason,
                    source="UAD-ng" if rating else "AI knowledge, unverified",
                    description=desc,
                    downloaded=downloaded,
                    disabled=disabled,
                    can_background=background,
                    can_restrict=overlay,
                    check=not rating
                    or bool(
                        re.search(
                            "calls?|sms|sim|keyboard|payment|navigation|gesture|control center|lock.screen|notification",
                            text,
                        )
                    ),
                )
            )

        if dangerous:
            add("Keep", "keep", "Required role or protected component")
        elif feed:
            if p == "com.samsung.android.dynamiclock":
                name = "Glance (via Samsung Wallpaper services)"
            add(
                "A1",
                "restrict" if unsafe or p == "com.coloros.pictorial" else remove,
                "Lock-screen feed. Wallpaper stories may stop.",
            )
        elif store:
            action = (
                remove
                if rating == "Recommended" and "com.android.vending" in installed and not unsafe
                else "mute"
            )
            if overlay and action == "mute":
                add("A3", "restrict", "Stop pop-ups over apps")
            add("A4", action, "App store. Updates and offers from this store may stop.")
        elif unsafe:
            add("Keep", "keep", "Unsafe to remove")
        elif (ad and rating in ("", "Recommended", "Advanced")) or (
            rating in ("Recommended", "Advanced")
            and not personal
            and not downloaded
            and re.search(
                r"\b(?:shows?|displays?|sends?|pushes?) (?:pop.up )?ads\b|adware|promotional notifications|installs? sponsored apps",
                text,
            )
        ):
            add("A2", remove, "Ad service or promotional installer. Offers may stop.")
        else:
            if personal and not partner:
                add("Personal", remove, "You may use this app. Reinstallation may require signing in again.")
            elif partner and rating not in ("Advanced", "Expert"):
                add("Recommended", remove, "Partner preload. You lose the app and may need to sign in again.")
            # Maker apps such as realme Store ship as updatable apps, so they look downloaded.
            elif downloaded and (rating or entry) and not (entry and "any" not in entry.oems):
                add("Personal", remove, "Possibly installed by you. You may need to sign in again.")
            elif rating in ("Recommended", "Advanced", "Expert") or p in KNOWN["promo"] or entry:
                group = rating or ("Advanced" if entry and entry.rating == "advanced" else "Recommended")
                add(
                    group,
                    off if group == "Expert" else remove,
                    desc[:150] or (entry.reason if entry else "Promotions and maker offers"),
                )
            elif not overlay:
                add("Keep", "keep", UNKNOWN)
                continue
            if overlay and (not rows or rows[-1]["package"] != pkg or rows[-1]["group"] == "Personal"):
                add("A3", "restrict", "Prevent pop-ups over apps")
            if (
                background
                and (downloaded or personal)
                and (
                    pkg in info.get("busy", ())
                    or re.search(
                        "game|shop|music|travel|food|video|media|news|mail|stream|social", p + " " + text
                    )
                )
            ):
                add("C", "background", "Background updates and notifications may arrive late.")
    blocked = dependencies({r["package"] for r in rows if r["action"] in REMOVE}, installed, uad)
    for row in rows:
        if row["package"] in blocked and row["action"] in REMOVE:
            row.update(reason=blocked[row["package"]])
            if row["group"] == "A4":
                row.update(action="mute")
            else:
                row.update(group="Keep", action="keep")
    for row in rows:
        row["subgroup"] = subgroup(row)
    return rows
