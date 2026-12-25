# Android Debloat

> A practical guide and CLI companion for removing preinstalled bloatware from Android phones — safely, reversibly, and without root.

![status](https://img.shields.io/badge/status-README--first%20%C2%B7%20design%20phase-blue)
![platform](https://img.shields.io/badge/platform-Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-lightgrey)
![root](https://img.shields.io/badge/root-not%20required-brightgreen)

**Android Debloat** helps you get rid of apps you never asked for — carrier junk, duplicate browsers, unused OEM apps, and ad or tracking services — using the same mechanism power users already trust:

```bash
adb shell pm uninstall -k --user 0 com.facebook.katana
```

And undo it just as easily:

```bash
adb shell cmd package install-existing --user 0 com.facebook.katana
```

No root. No custom ROM. No changes to the system partition. No warranty-voiding magic.

---

## Status

This repository is **README-first**: we describe what we are building before any code lands.

- ✅ The **manual workflow** in [The guide](#the-guide-works-today) works right now.
- 🚧 The **CLI** in [CLI (planned)](#cli-planned) is the intended interface and is under construction.
- 🚧 The **package catalog** with safety ratings is not published yet.

If you want to use this today, follow the manual guide. If you want to help shape the tool, open an issue.

---

## Why another debloat project?

There is no shortage of "debloat scripts" online. Most of them:

- blindly uninstall packages by name, even though the same package can be essential on one OEM and junk on another;
- differ by region, carrier, and Android version;
- offer no dry run, no backup, and no restore path;
- can bootloop a phone because one critical package was in the list.

Android Debloat takes the opposite approach: **rate every package, explain every removal, default to a dry run, and make every action reversible.**

---

## Design principles

1. **Reversible by default** — remove apps for the current user (`--user 0`), never delete from `/system`.
2. **Dry run first** — nothing changes until you confirm; the exact commands are printed first.
3. **Ratings, not guesses** — every catalog entry has a rating (`safe`, `advanced`, `unsafe`, `never`) and a short reason.
4. **OEM-aware** — recommendations are scoped by manufacturer and Android version. A Samsung list is not a Xiaomi list.
5. **Auditable and offline** — plain-text catalog, standard-library Python, zero telemetry.
6. **Beginner-friendly** — if you can follow a checklist, you can use this.

---

## Planned features

- **Device scan** — detect connected phone, Android version, OEM, and installed packages.
- **Rated catalog** — community-maintained list of known bloatware packages with safety ratings and explanations.
- **Dry-run plan** — show exactly which packages would be removed and why.
- **One-command apply** — uninstall selected packages for the primary user only.
- **Backup and restore** — export what was removed and reinstall it with one command.
- **Doctor checks** — catch missing ADB, unauthorized devices, or missing drivers before touching anything.
- **Wireless ADB** — works over Wi-Fi on Android 11+.
- **Guide** — step-by-step docs for Windows, macOS, and Linux, plus a no-PC route using Shizuku.

---

## The guide (works today)

A condensed version of the workflow. A full walkthrough will live in `docs/guide.md`; until then, these are the essential steps.

### 1. Prepare the phone

1. **Settings → About phone** → tap **Build number** 7 times to unlock Developer options.
2. **Settings → System → Developer options** → enable **USB debugging**.
3. Plug the phone into your computer with a data-capable USB cable.
4. Accept the **Allow USB debugging?** prompt on the phone.

### 2. Install ADB on the computer

Download the official **SDK Platform-Tools** from Google: <https://developer.android.com/tools/releases/platform-tools>

Extract it and run ADB from that folder:

```powershell
# Windows PowerShell
.\adb.exe devices
```

```bash
# macOS / Linux
./adb devices
```

The phone should show up as `<serial>    device`. If it says `unauthorized`, accept the prompt on the phone. If it says `offline`, unplug and reconnect.

### 3. Inventory packages

```bash
adb shell pm list packages -s                    # system packages
adb shell pm list packages -3                    # user-installed packages
adb shell pm list packages | grep -i facebook    # macOS/Linux filter
```

```powershell
adb shell pm list packages | Select-String "facebook"   # Windows PowerShell
```

**Identify before you remove.** Use [Universal Android Debloater Next Generation (UAD-NG)](https://github.com/Universal-Debloater-Alliance/universal-android-debloater-next-generation) or [Canta](https://github.com/samolego/Canta) as references for safety ratings.

### 4. Back up the package list

```bash
adb shell pm list packages -s > packages_before.txt
```

### 5. Remove bloatware (reversible)

```bash
adb shell pm uninstall -k --user 0 com.facebook.katana
```

Prefer something even safer? Disable instead:

```bash
adb shell pm disable-user --user 0 com.facebook.katana
```

Reboot and test calls, SMS, camera, Wi-Fi, mobile data, Bluetooth, keyboard, and notifications.

### 6. Restore anything that breaks

```bash
adb shell cmd package install-existing --user 0 com.facebook.katana
adb shell pm enable --user 0 com.facebook.katana
```

A **factory reset** always restores every preinstalled app.

### Command cheat sheet

| Task | Command |
| --- | --- |
| List connected devices | `adb devices` |
| List system packages | `adb shell pm list packages -s` |
| List user-installed packages | `adb shell pm list packages -3` |
| Remove for your user | `adb shell pm uninstall -k --user 0 <package>` |
| Fallback uninstall | `adb shell cmd package uninstall --user 0 <package>` |
| Disable an app | `adb shell pm disable-user --user 0 <package>` |
| Restore a removed app | `adb shell cmd package install-existing --user 0 <package>` |
| Re-enable a disabled app | `adb shell pm enable --user 0 <package>` |
| Stop and clear an app | `adb shell am force-stop <package>` / `adb shell pm clear <package>` |
| APK location | `adb shell pm path <package>` |
| Reset ADB | `adb kill-server` then `adb start-server` |

### No computer?

Use **Shizuku** (runs ADB-level operations on the phone via wireless debugging) together with **Canta** or **App Manager**. No PC required on Android 11+.

---

## Safety ratings (planned catalog)

Every package in the catalog will carry one of these ratings:

| Rating | Meaning | What the tool does |
| --- | --- | --- |
| `safe` | Clearly optional bloatware; OS features do not depend on it. | Included in the default profile. |
| `advanced` | Optional feature most people don't need, but some do. | Only removed when explicitly selected. |
| `unsafe` | System-critical or breaks common features. | Never removed automatically. |
| `never` | Core OS, security, or boot-critical package. | Never touched, listed only for reference. |

Each entry is plain text and reviewable:

```yaml
- package: com.facebook.katana
  name: Facebook
  vendor: Meta
  category: social
  rating: safe
  oem: any
  reason: Preinstalled social app; not required for OS features.
```

> Ratings are guidance, not a guarantee. Package behavior varies by OEM, region, and Android version. Always review the dry-run output.

---

## CLI (planned)

```bash
# Check your setup and connected device
debloat doctor

# Inventory installed packages
debloat scan

# Preview what would be removed (changes nothing)
debloat plan --profile safe

# Apply the reviewed plan
debloat apply --profile safe --yes

# See and undo previous removals
debloat restore --all
```

The CLI will ship as a single Python package with no dependencies beyond ADB and the standard library.

---

## Never remove

The tool will refuse to touch these, and you should too:

- `com.android.systemui`, `com.android.settings`, `com.android.phone`, `com.android.server.telecom`, `com.android.providers.*`, `com.android.shell`, `com.android.packageinstaller`, `com.android.runtime`, `com.android.keychain`, `com.android.bluetooth`, `com.android.networkstack`, `com.android.wifi*`
- `com.google.android.gms` (Play services), `com.google.android.webview` / `com.android.webview` / Trichrome
- `com.android.vending` (Play Store), unless you are certain you don't need Play apps
- Your only launcher, keyboard, dialer, SMS app, camera, or gallery
- Samsung Knox packages (`com.samsung.android.knox.*`) if you use Secure Folder or a work profile
- Xiaomi/MIUI system components (`com.miui.securitycenter`, `com.miui.home`, `com.xiaomi.account`) — permissions, battery management, and Find Device depend on them
- Carrier apps if you rely on VoLTE, Wi-Fi calling, or visual voicemail — test calling afterward

**Rule of thumb:** if you don't know what a package does, disable it instead of uninstalling it.

---

## Troubleshooting

| Problem | Fix |
| --- | --- |
| `unauthorized` | Accept the USB debugging prompt on the phone; if it doesn't appear, revoke USB debugging authorizations and replug. |
| `offline` | Unplug/replug the cable, or run `adb kill-server` then `adb start-server`. |
| `no devices found` | Check the cable/port, install the OEM USB driver, or switch USB mode to File Transfer. |
| `DELETE_FAILED_INTERNAL_ERROR` | Try `adb shell cmd package uninstall --user 0 <package>`. If it is a device admin, deactivate it in Settings first. |
| App or feature broke | Reinstall the last removed package with `cmd package install-existing`, or re-enable it. |
| Phone won't boot | Try Safe Mode; otherwise boot to Recovery (Power + Volume key combo) and factory reset. |

---

## Roadmap

- [x] README with design principles and manual guide
- [ ] Full guide in `docs/guide.md` (Windows, macOS, Linux, no-PC)
- [ ] Catalog v1: rated packages for common OEMs
- [ ] CLI: `doctor`, `scan`, `plan`, `apply`, `restore`
- [ ] Backup format and import/export
- [ ] Automated tests against emulators and real devices
- [ ] First tagged release

---

## Contributing

Issues and pull requests are welcome — especially catalog entries with a clear reason and source for the rating, and reports from real devices (brand, model, Android version, region).

Before adding a package as `safe`, include why it is safe, what breaks if it is removed, and which devices you verified it on.

---

## Disclaimer

Use at your own risk. Removing system packages can break features or, if you ignore the warnings, prevent the phone from booting. The project only uses the documented, reversible `--user 0` method, but you are responsible for the packages you choose to remove. Always keep a backup and verify one or two removals before doing a large batch.

---

## License

MIT — a `LICENSE` file will be added with the first code drop.
