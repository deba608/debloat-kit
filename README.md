<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg?v=2">
    <img src="assets/logo.svg?v=2" alt="Debloat Kit" width="400">
  </picture>
</p>

<p align="center">
  <b>Safely remove preinstalled bloatware from Android phones and Windows PCs.</b><br>
  Preview every change first, keep it reversible, and skip root hacks and registry tweaks.
</p>

<p align="center">
  <a href="https://github.com/deba608/debloat-kit/releases/tag/v1.3.1"><img src="https://img.shields.io/badge/version-1.3.1-blue" alt="version 1.3.1"></a>
  <img src="https://img.shields.io/badge/platform-Android%20%C2%B7%20Windows-lightgrey" alt="platform: Android and Windows">
  <img src="https://img.shields.io/badge/root-not%20required-brightgreen" alt="root not required">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="license: MIT">
</p>

---

Debloat Kit is a catalog-driven tool with a local browser UI and a CLI for removing optional preinstalled apps on **Android** (via ADB, no root) and **Windows** (PowerShell + `winget`). Nothing is removed until you review the plan and confirm.

## Quick start

### Windows executable

Download `DebloatKit.exe` and `DebloatKit.exe.sha256` from the [latest release (v1.3.1)](https://github.com/deba608/debloat-kit/releases/tag/v1.3.1). Verify the checksum, then double-click `DebloatKit.exe` — no Python installation required.

> The executable is unsigned, so Windows SmartScreen may warn. See [docs/packaging.md](docs/packaging.md) for verification steps.

### From source

Requires **Python 3.9+**. Android needs ADB (Platform-Tools); Windows classic apps and Store restores need `winget`.

```bash
git clone https://github.com/deba608/debloat-kit.git
cd debloat-kit

# Run directly
python -m debloat --version

# Or install the `debloat` command
pipx install .
# or: python -m pip install --user .
```

### Browser UI

```bash
debloat ui
```

Opens a local-only page to choose apps, review changes, remove them, and restore from History. Choose **Use this PC** or connect an Android phone with USB debugging enabled. If ADB is missing, **Set up Android** can download and verify Google Platform-Tools for you.

## CLI usage

```bash
# Android (over ADB, no root)
debloat android doctor
debloat android scan
debloat android plan --profile safe
debloat android apply
debloat android restore --all

# Windows (Store apps + classic apps via winget)
debloat windows doctor
debloat windows scan
debloat windows plan --profile safe
debloat windows apply
debloat windows restore --all
```

Useful flags:

- `--profile safe|advanced` (Android also supports `minimal` for preinstalled ads/analytics)
- `--category <name>` (repeatable filter)
- `--only <id>` / `--exclude <id>` (narrow the plan; never overrides safety ratings)
- `--dry-run` on `apply` to preview, `--json` on `scan`/`plan`

## How it works

| Platform | Method | Scope | Undo |
| --- | --- | --- | --- |
| **Android** | `adb shell pm uninstall -k --user 0 <pkg>` | User 0 only; APK stays on `/system`. No root. | `debloat android restore --all` |
| **Windows — Store apps** | `Remove-AppxPackage` | Current user only. No admin required. | `winget install --source msstore` (or Store link if no ID is recorded) |
| **Windows — classic apps** | `winget uninstall --id <id> --exact` | Standard Win32 uninstall. | `winget install --id <id> --exact` |

**Not in scope:** rooting, flashing, deleting from `/system`, registry tweaks, disabling Windows services/tasks/Defender/Update/Edge/Store, or all-users deprovisioning.

## Safety & catalogs

Every app is reviewed in plain JSON catalogs and protected by both ratings and a hard-coded guard for core OS components:

- **Android** ([`debloat/data/android_packages.json`](debloat/data/android_packages.json)) — 68 catalog packages: 32 `safe`, 25 `advanced`, 2 `unsafe`, 9 `never`.
- **Windows** ([`debloat/data/windows_apps.json`](debloat/data/windows_apps.json)) — 61 catalog apps: 53 Store (Appx) packages + 8 classic Win32 apps; 30 `safe`, 19 `advanced`, 12 `never`.

Only `safe` (default) or `safe` + `advanced` apps can be planned. A backup is written before the first removal and updated after each app under `~/.debloat-kit/` (override with `DEBLOAT_HOME`). Android keeps app data by default unless you explicitly choose to delete data.

## Documentation

| Guide | Covers |
| --- | --- |
| [docs/android.md](docs/android.md) | ADB setup, drivers, wireless debugging, guided review, rollback scripts, troubleshooting |
| [docs/windows.md](docs/windows.md) | PowerShell/`winget` setup, Store and classic apps, manual commands, troubleshooting |
| [docs/guide.md](docs/guide.md) | Shared concepts, profiles, dry runs, shell completion |
| [docs/packaging.md](docs/packaging.md) | Windows executable verification and maintainer release steps |
| [CHANGELOG.md](CHANGELOG.md) | Release history |

## Contributing

Issues and PRs are welcome — especially new or corrected catalog entries with exact IDs, ratings, reasons, and tested device/Windows builds. Run the tests before opening a PR:

```bash
python -m unittest discover -s tests -t .
```

## Disclaimer

Use at your own risk. Debloat Kit uses documented, per-user, reversible mechanisms, but you are responsible for what you choose to remove. Always review the plan and keep backups.

## License

[MIT](LICENSE)
