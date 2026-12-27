<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg?v=2">
    <img src="assets/logo.svg?v=2" alt="Debloat Kit" width="400">
  </picture>
</p>

<p align="center">
  <b>Safely remove preinstalled bloatware from Android phones and Windows PCs.</b><br>
  Preview every change, keep a backup, and restore what you removed. No root or admin for ad settings; backups make changes reversible.
</p>

<p align="center">
  <a href="https://github.com/deba608/debloat-kit/releases/tag/v1.9.0"><img src="https://img.shields.io/badge/version-1.9.0-blue" alt="version 1.9.0"></a>
  <img src="https://img.shields.io/badge/platform-Android%20%C2%B7%20Windows-lightgrey" alt="platform: Android and Windows">
  <img src="https://img.shields.io/badge/root-not%20required-brightgreen" alt="root not required">
  <img src="https://img.shields.io/badge/python-3.10%2B-3776ab" alt="python 3.10+">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="license: MIT">
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> &middot;
  <a href="#browser-ui">Browser UI</a> &middot;
  <a href="#ad-blocking">Ad blocking</a> &middot;
  <a href="#how-it-works">How it works</a> &middot;
  <a href="#safety-model">Safety model</a> &middot;
  <a href="#documentation">Documentation</a> &middot;
  <a href="#contributing">Contributing</a>
</p>

---

## Why Debloat Kit

- **Reversible by design** - every removal is per-user and documented, with a backup and restore path.
- **Review before you apply** - `plan` shows exactly what will be removed and how to bring it back.
- **Catalog-driven** - only rated, explained apps are touched; protected system packages are always blocked.
- **One toolkit, two platforms** - the same commands and local browser interface for Android and Windows.

## Quick start

### Windows executable

Download the latest [Windows x64 executable and checksum](https://github.com/deba608/debloat-kit/releases/tag/v1.9.0), verify the checksum ([how](docs/packaging.md)), and double-click `DebloatKit-v1.9.0.exe`. No Python installation is needed. The build is unsigned, so Windows SmartScreen may warn you.

### From source

Requires Python 3.10+. Android also needs ADB (Android SDK Platform-Tools); Windows classic apps and Store restores use PowerShell + winget.

```bash
git clone https://github.com/deba608/debloat-kit.git
cd debloat-kit

# Run without installing anything
python -m debloat --version

# Or install the `debloat` command
pipx install .
# or: python -m pip install --user .
debloat --version
```

> Not on PyPI yet. If `debloat` is not recognized after installing, use `python -m debloat` from the repo folder instead.

### Command line

```bash
# Android phone over ADB (no root)
debloat android pair 123456         # optional: Wireless debugging, code from the phone
debloat android connect             # optional: reconnect over Wi-Fi
debloat android doctor
debloat android scan
debloat android plan --profile safe
debloat android apply              # asks you to type 'apply'
debloat android restore --all

# This Windows PC (Store apps + classic apps via winget)
debloat windows doctor
debloat windows scan
debloat windows plan --profile safe
debloat windows apply              # asks you to type 'apply'
debloat windows restore --all
```

Nothing is removed until you review the plan and confirm. Add `--dry-run` to preview an apply, or `--json` for structured output.

**New here?** Follow the from-zero guides for [Android](docs/android.md) or [Windows](docs/windows.md), or start at the [guide hub](docs/guide.md).

---

## Ad blocking

Use **Block ads** in the browser UI, or preview and apply from the command line:

```bash
debloat android ads plan
debloat android ads apply
debloat android ads restore

debloat windows ads plan
debloat windows ads apply
debloat windows ads restore
```

Android 9+ uses device-wide Private DNS, defaulting to `dns.adguard-dns.com`.
Choose another DNS-over-TLS hostname with `--server HOST`. Replacing an existing
custom DNS requires `--replace`. DNS blocking cannot remove ads served from the
same domains as app content, such as YouTube. VPNs and apps with their own DNS
may bypass it; an unreachable provider can interrupt connectivity.

Windows changes 15 current-user preferences for suggestions, recommendations,
and advertising personalization. It does not block web or third-party app ads;
some preferences may be ignored by your Windows version. Sign out or restart
File Explorer to see some changes. No administrator access or winget is required.

Original values are saved before changes. Restore keeps later user changes and
reports conflicts; interrupted operations retain their recovery records. All six
commands accept `--json`; applying with JSON also requires `--yes`.
See [Android details and recovery](docs/android.md#ad-blocking) and
[Windows details](docs/windows.md#ad-blocking).

## Browser UI

```powershell
debloat ui
```

`debloat ui` opens a local page where you choose apps, review the list, remove them, and bring them back from **History**. Choose **Use this PC** or connect a phone. If ADB is missing, the UI can download and verify Google Platform-Tools for your user account after you accept the SDK license.

- Only this PC can reach the page, and Debloat Kit closes itself about two minutes after you close it.
- If several phones share a model, disconnect the others before selecting one.
- Android review checks user 0, essential roles, device management, and the UAD-ng list; only Group A starts selected.
- **Keep data** is the default. Choosing **Delete data** erases app data and cache for that round, and rollback cannot recover it.
- Unattended Android `--yes` is rejected by the CLI.

---

## How it works

| Platform | Method | Scope | Undo |
| --- | --- | --- | --- |
| **Android** | `adb shell pm uninstall -k --user 0 <package>` | Removed for user 0 only; the APK stays on the read-only system partition. No root, no system modification. | `debloat android restore --all` (`cmd package install-existing --user 0`) |
| **Windows - Store apps** | PowerShell `Remove-AppxPackage` | Removed for your Windows user only. Other accounts are untouched. No admin required. | `winget install --source msstore` when a Store product ID is recorded; otherwise a Store search link is printed |
| **Windows - classic apps** | `winget uninstall --id <id> --exact --source winget` | Uninstalls the Win32 program (may show UAC or the vendor uninstaller). | `winget install --id <id> --exact --source winget` |

**Deliberately out of scope:** root, custom ROMs, deleting from `/system`, registry tweaks, disabling services/tasks/Defender/Windows Update/Edge/Microsoft Store/frameworks, all-users deprovisioning, and macOS/Linux/iOS debloat.

---

## Safety model

Every catalog entry has one of four ratings:

| Rating | Meaning | What the tool does |
| --- | --- | --- |
| `safe` | Clearly optional bloatware; OS features do not depend on it. | Included in `--profile safe`. |
| `advanced` | Optional feature some people use (e.g., Xbox app, Phone Link, Bixby, Game Launcher). | Only included in `--profile advanced`. |
| `unsafe` | Removing it breaks common features or tied services. | Never removed. |
| `never` | Core OS, security, shell, or framework component. | Never removed; listed only for reference. |

`safe` means "safe for the OS", not "you won't miss it". Always read the plan, and use `--exclude` to keep something you want:

```bash
debloat android plan --profile safe --exclude com.google.android.youtube
debloat android apply --profile safe --exclude com.google.android.youtube
```

- **Ratings gate:** only `safe` (default) or `safe` + `advanced` can ever be planned.
- **Hard-coded guard:** core packages, prefixes, and frameworks are refused even with `--only`. `--only` narrows a plan; it never upgrades a rating.
- **Platform nuance:** on Android, apps that did not come with the phone are skipped unless named with `--only`. On Windows, matching is by app ID, so an app you installed yourself (such as Spotify or Dropbox) can appear in a plan.
- **Restore status:** each planned app reports `automatic`, `manual` (Store app with no recorded Store ID), or `uncertain` (Android app that was not preinstalled).
- **Data warning:** removing a Windows Store app can delete its local data, and reinstalling may not bring that data back.

The full protected-package lists and restore behaviour live in the [Android](docs/android.md) and [Windows](docs/windows.md) guides.

---

## Catalogs

Catalogs are plain JSON, reviewed in pull requests, and validated by tests:

- **Android** - [70 catalog packages: 34 `safe`, 25 `advanced`, 2 `unsafe`, 9 `never`](debloat/data/android_packages.json) across AOSP/Google, Samsung, Xiaomi, and common preloads.
- **Windows** - [61 catalog apps: 53 Store (Appx) packages + 8 classic Win32 apps; 30 `safe`, 19 `advanced`, 12 `never`](debloat/data/windows_apps.json), with exact winget IDs and Store product IDs where available.

Also available: Android `--profile minimal`, repeatable `--category` filters on both platforms, `doctor`/`scan`/`plan`/`apply`/`restore`, and `--profile`, `--only`, `--exclude`, and `--json` options. See the [guide hub](docs/guide.md#the-five-commands) for the full command reference.

Found a missing or misrated app? Open an issue or PR with the ID, rating, reason, and device/build you verified it on.

---

## Backups and restore

Everything is stored under `~/.debloat-kit/` (`%USERPROFILE%\.debloat-kit\` on Windows), or wherever `DEBLOAT_HOME` points:

- A backup is written **before** the first removal and updated after every app.
- One failed app does not stop the run; interrupted apps are saved as `not_attempted`.
- Restore from a backup with `debloat android restore --backup FILE` or `debloat windows restore --backup FILE`.
- Android preinstalled apps restore with `restore --all`. Windows Store apps restore automatically when a Store ID is known; classic apps restore through winget.

---

## Documentation

| Document | What it covers |
| --- | --- |
| [docs/guide.md](docs/guide.md) | Shared concepts, profiles, preview, shell completion, and safety rules |
| [docs/android.md](docs/android.md) | Android from zero: ADB setup, wireless debugging, commands, OEM notes, troubleshooting |
| [docs/windows.md](docs/windows.md) | Windows from zero: PowerShell/winget, manual commands, OEM trials, troubleshooting |
| [docs/packaging.md](docs/packaging.md) | Windows executable, checksum verification, and release process |
| [CHANGELOG.md](CHANGELOG.md) | Release history |
| [assets/README.md](assets/README.md) | Logo files, brand notes, and social preview |

---

## Contributing

Issues and pull requests are welcome. The most useful contributions are:

- **Catalog entries** - exact package/app ID, proposed rating, reason, and what you verified it on.
- **Device reports** - brand, model, Android version, region, what you removed, and whether anything broke.
- **Windows app IDs** - verified winget IDs or Store product IDs for restore.

Before marking an entry `safe`, explain why it is safe, what stops working without it, and which devices/builds you checked. Run the tests before opening a PR:

```bash
python -m unittest discover -s tests -t .
```

---

## Disclaimer

Use at your own risk. Removing apps can remove features you rely on, and removing packages outside the catalog or ignoring warnings can break a phone or Windows installation. App removal is per-user; Android Private DNS is device-wide, and Windows ad preferences vary by release. You are responsible for the packages and settings you choose to change. Keep backups, review the plan, and remove a few items at a time.

---

## License

Released under the [MIT License](LICENSE) &copy; 2026 deba608.
