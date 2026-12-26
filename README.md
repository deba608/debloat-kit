<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg?v=2">
    <img src="assets/logo.svg?v=2" alt="Debloat Kit" width="400">
  </picture>
</p>

<p align="center">
  <b>Safely remove preinstalled bloatware from Android phones and Windows PCs.</b><br>
  Preview every change first, check restore options, and skip the root hacks and registry "optimizers".
</p>

<p align="center">
  <a href="https://github.com/deba608/debloat-kit/releases/tag/v1.3.1"><img src="https://img.shields.io/badge/version-1.3.1-blue" alt="version 1.3.1"></a>
  <img src="https://img.shields.io/badge/platform-Android%20%C2%B7%20Windows-lightgrey" alt="platform: Android and Windows">
  <img src="https://img.shields.io/badge/root-not%20required-brightgreen" alt="root not required">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="license: MIT">
</p>

---

Use the [local browser interface](#browser-ui-windows-and-android) to review and remove apps on Windows and Android. Download the [Windows executable and checksum](https://github.com/deba608/debloat-kit/releases/tag/v1.3.1).

The command line supports both platforms too.

```bash
# Android phone over ADB (no root)
debloat android doctor
debloat android scan
debloat android plan --profile safe
debloat android apply
debloat android restore --all

# This Windows PC (Store apps + classic apps via winget)
debloat windows doctor
debloat windows scan
debloat windows plan --profile safe
debloat windows apply
debloat windows restore --all
```

Every command is **catalog-driven**: it only touches apps that have been rated and explained. Nothing is removed until you review the plan and confirm.

**New here? Start with the full from-zero guides:**
- [Android guide: docs/android.md](docs/android.md)
- [Windows guide: docs/windows.md](docs/windows.md)
- [Guide hub: docs/guide.md](docs/guide.md)

---

## How it removes apps

| Platform | Method | Scope | Undo |
| --- | --- | --- | --- |
| **Android** | `adb shell pm uninstall -k --user 0 <package>` | Removed for user 0 only. The APK stays on the read-only system partition; no root, no system modification. | `debloat android restore --all` (`cmd package install-existing --user 0`) |
| **Windows — Store apps** | PowerShell `Remove-AppxPackage` | Removed for your Windows user only. Other accounts are untouched. No admin required. | `winget install --source msstore` when the catalog has a Store product ID; otherwise a Microsoft Store search link is printed |
| **Windows — classic apps** | `winget uninstall --id <id> --exact --source winget` | Uninstalls the Win32 program (may show UAC or the vendor uninstaller). | `winget install --id <id> --exact --source winget` |

**What it deliberately does not do:** no root, no custom ROMs, no deleting from `/system`, no registry edits, no disabling Windows services, scheduled tasks, Defender, Windows Update, Edge, the Microsoft Store, or Windows frameworks. That is why it stays reversible.

---

## Quick start

**Windows x64** — Verify the [unsigned executable](docs/packaging.md) and double-click `DebloatKit.exe`. No Python installation is needed.

**From source** — Python 3.9+; ADB (Android SDK Platform-Tools) for Android; PowerShell + winget for Windows classic apps and Store restores.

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

> Not on PyPI yet. If `debloat` is not recognized after installing, use `python -m debloat` from the repo folder instead. On Windows, run PowerShell in the repo folder.

### Browser UI (Windows and Android)

```powershell
debloat ui
```

This opens a page where you choose apps, review the list, remove them, and bring them back from History. It follows the same safety rules as the commands below. Only this PC can reach the page, and Debloat Kit closes by itself about two minutes after you close it. Choose **Use this PC** or [connect a phone](docs/android.md#android-in-the-browser). If several phones have the same model, disconnect the others before selecting one.

If ADB is missing, choose **Set up Android** and review the Android SDK license and choose **Agree and install ADB** to download and verify Google Platform-Tools for your user account. You can also choose **Set up manually** to use an existing installation.

### Android guided review

The current source uses the same Android review in the CLI and browser. Existing release binaries may predate this workflow. Android checks user 0, essential roles, device management and the UAD-ng list. Only Group A starts selected. Check the review before approving any changes. The CLI rejects unattended Android `--yes`.

**Keep data** is the default for each round. Choose **Delete data and apply** in the browser or enter `delete data` at confirmation only if you want to erase data and cache for all uninstalls in this round. Rollback cannot recover deleted data. Downloaded apps may need reinstallation even when you keep data.

Each session stores a review, measurements, change log, rollback scripts and final report under the private Debloat Kit home folder. Keep the raw files private. To recover, run the numbered rollback script with the phone identifier from `adb devices`. See the [Android guide](docs/android.md) for details.


1. Enable **Developer options → USB debugging** on the phone, plug it in, and accept the **Allow USB debugging?** prompt.
2. Make sure `adb devices` lists your phone as `device` (install [Platform-Tools](https://developer.android.com/tools/releases/platform-tools) if needed).
3. Run:

```bash
debloat android doctor
debloat android scan
debloat android plan --profile safe
debloat android apply              # asks you to type 'apply'
debloat android restore --all      # restore recorded system app uninstalls
```

Full walkthrough (drivers, wireless ADB, no-PC use, manual commands, troubleshooting): **[docs/android.md](docs/android.md)**

### Windows in 30 seconds

1. Open **PowerShell** (no administrator needed for Store apps). Check `winget --version`; if winget is missing, install **App Installer** from the Microsoft Store.
2. Run:

```powershell
debloat windows doctor
debloat windows scan
debloat windows plan --profile safe
debloat windows apply              # asks you to type 'apply'
debloat windows restore --all      # reinstall what was removed
```

Full walkthrough (manual PowerShell, OEM trials like McAfee/Norton, all-users removal, deeper cleanup, troubleshooting): **[docs/windows.md](docs/windows.md)**

---

## Features and app catalogs

- **Android**
  - 68 catalog packages: 32 `safe`, 25 `advanced`, 2 `unsafe`, 9 `never` (AOSP/Google, Samsung, Xiaomi, plus common preloads from Meta, Microsoft, Google, Amazon, Netflix, Spotify, LinkedIn).
  - Preview preinstalled ads and analytics with `debloat android plan --profile minimal`. Filter by category with `debloat android plan --category media --category social`.
  - ADB wrapper with fallbacks (`pm uninstall` → `cmd package uninstall`; `cmd package install-existing` → `pm install-existing`).
  - Works over USB or wireless debugging (Android 11+).
- **Windows**
  - 61 catalog apps: 53 Store (Appx) packages + 8 classic Win32 apps; 30 `safe`, 19 `advanced`, 12 `never`.
  - Classic apps use verified exact winget IDs: Dropbox, Spotify, ExpressVPN, Mailbird, Webroot SecureAnywhere, WinZip, Microsoft OneDrive, and Opera.
  - PowerShell 5.1+ backend; no admin needed to remove Store apps for your user.
  - Store restores use `winget --source msstore` when a product ID is recorded (19 Store apps have one); otherwise you get a Store search link.
- **Shared**
  - `doctor`, `scan`, `plan`, `apply`, `restore`.
  - `apply --dry-run` previews the plan. Repeat `--category` to combine categories on either platform.
  - `--profile safe|advanced`, `--only ID`, `--exclude ID`, `--json` on `scan`/`plan`.
  - Confirmation prompt before any change, backup written before the first removal, state recorded after each app.
  - Unit tests that run without a phone, and Windows tests that run without touching a real PC.

**Not in scope:** registry tweaks, disabling services/tasks/telemetry policies, all-users Windows deprovisioning (covered manually in the guide), rooting/flashing, macOS/Linux/iOS debloat.

---

## Safety model

Every catalog entry carries one of four ratings:

| Rating | Meaning | What the tool does |
| --- | --- | --- |
| `safe` | Clearly optional bloatware; OS features do not depend on it. | Included in `--profile safe`. |
| `advanced` | Optional feature some people use (e.g., Xbox app, Phone Link, Bixby, Game Launcher). | Only included in `--profile advanced`. |
| `unsafe` | Removing it breaks common features or tied services. | Never removed. |
| `never` | Core OS, security, shell, or framework component. | Never removed, listed only for reference. |

`safe` means "safe for the OS", not "you won't miss it". That is why `plan` always shows the full list before anything changes, and why `--exclude` exists:

```bash
# Keep YouTube out of an otherwise safe plan
debloat android plan --profile safe --exclude com.google.android.youtube
debloat android apply --profile safe --exclude com.google.android.youtube
```

On Android, apps that did not come with the phone are skipped unless you name them with `--only`. On Windows, matching is by app ID, not by who installed it, so an app you installed yourself (for example Spotify or Dropbox) can appear in a plan. Always read the plan and `--exclude` anything you want to keep.

Each planned app also shows how it can be brought back:

| Undo | Meaning |
| --- | --- |
| `automatic` | `restore` has a way to reinstall it. |
| `manual` | A Windows Store app with no recorded Store ID. `restore` prints a Store search link. |
| `uncertain` | An Android app that was not preinstalled. It may not be restorable from the phone. |

Removing a Windows Store app can delete data it keeps on the PC, and reinstalling does not bring that data back. The plan warns about apps where this is known to matter, such as Sticky Notes.

Two layers of protection:

1. **Ratings gate** — only `safe` (default) or `safe` + `advanced` can ever be planned.
2. **Hard-coded guard** — a list of core packages/prefixes that is refused even if a catalog entry were wrong or someone passed `--only`. `--only` narrows the plan; it never upgrades a rating. An `advanced` app still needs `--profile advanced`.

---

## Never remove

**Android (blocked by the guard):** `com.android.systemui`, `com.android.settings`, `com.android.phone`, `com.android.shell`, `com.android.packageinstaller`, `com.google.android.packageinstaller`, `com.android.runtime`, `com.android.keychain`, `com.android.certinstaller`, `com.android.bluetooth`, `com.android.server.telecom`, `com.android.externalstorage`, `com.android.localtransport`, `com.google.android.gms` (Play services), `com.android.vending` (Play Store), anything WebView, `com.android.providers.*`, `com.android.wifi*`, `com.android.networkstack*`, `com.android.internal.*`, `android`, and vendor firmware prefixes (`com.qualcomm.*`, `com.mediatek.*`, `org.codeaurora.*`).

Also keep: your only launcher, keyboard, dialer, SMS app, camera, or gallery; Samsung Knox/Secure Folder packages if you use Secure Folder or a work profile; Xiaomi `com.miui.securitycenter`, `com.miui.home`, and usually `com.xiaomi.account`; carrier apps if you rely on VoLTE, Wi-Fi calling, or visual voicemail.

**Windows (blocked by the guard):** Microsoft Store, App Installer (winget), Store Purchase App, Windows Security, Windows Search, Shell Experience Host, Start Menu Experience Host, the legacy Cortana search host, Microsoft Edge, AAD BrokerPlugin (Microsoft account sign-in), AccountsControl (UAC), LockApp, and runtime frameworks (`Microsoft.VCLibs.*`, `Microsoft.UI.Xaml.*`, `Microsoft.NET.Native.*`, `Microsoft.WindowsAppRuntime.*`).

Also keep: Windows Terminal, Notepad, Paint, Photos, Snipping Tool, Calculator, Camera, Clock if you use them; Microsoft 365/Office desktop if licensed; your OEM's driver/BIOS updater unless you have another update path.

---

## Catalogs

Catalogs are plain JSON, reviewed in pull requests, and validated by tests (`rating`, unique IDs, valid Store IDs, no removable entry may be protected).

- Android: [`debloat/data/android_packages.json`](debloat/data/android_packages.json)

```json
{
  "package": "com.facebook.katana",
  "name": "Facebook",
  "vendor": "Meta",
  "category": "social",
  "rating": "safe",
  "oems": ["any"],
  "reason": "Preinstalled social app; OS features do not depend on it."
}
```

- Windows: [`debloat/data/windows_apps.json`](debloat/data/windows_apps.json)

```json
{
  "id": "Microsoft.BingNews",
  "kind": "appx",
  "name": "Microsoft News",
  "vendor": "Microsoft",
  "category": "news",
  "rating": "safe",
  "store_id": "9WZDNCRFHVFW",
  "reason": "Preinstalled news feed app; optional. Reinstall from the Microsoft Store if needed."
}
```

Android entries can scope themselves to an OEM with `"oems": ["samsung"]` or `["xiaomi"]`; `"any"` applies everywhere. Windows `win32` entries add `"match": ["Display name token"]` and use their `id` as the winget ID.

See something missing or misrated? Open an issue or PR with the ID, rating, reason, and the device/Windows build you verified it on.

---

## Backups and state

Everything is stored under `~/.debloat-kit/` (`%USERPROFILE%\.debloat-kit\` on Windows):

```
~/.debloat-kit/
  state.json                              # per-device list of removed apps
  backups/
    backup-android-<serial>-<time>.json   # plan, removed, failed, not attempted
    backup-windows-<machine>-<time>.json
```

- A backup is written **before** the first removal and updated after each app.
- One failed app does not stop the run. If the phone disconnects or you press Ctrl+C, the remaining apps are saved as `not_attempted`.
- Restore from a backup: `debloat android restore --backup FILE` or `debloat windows restore --backup FILE`.
- Override the location with the `DEBLOAT_HOME` environment variable.
- Preinstalled Android apps restore automatically with `restore --all`. Windows Store apps restore automatically when the catalog has a Store product ID; otherwise `restore` prints a direct Microsoft Store search link and exits non-zero so you know a manual step remains. Classic apps restore through winget.

---

## Documentation

| Document | What it covers |
| --- | --- |
| [docs/guide.md](docs/guide.md) | Guide hub, shared concepts, choosing a profile, what the tool will not do |
| [docs/android.md](docs/android.md) | Android from zero: ADB setup on Windows/macOS/Linux, drivers, wireless debugging, scan/plan/apply/restore, manual commands, Shizuku + Canta, OEM notes, troubleshooting, FAQ |
| [docs/windows.md](docs/windows.md) | Windows from zero: PowerShell/winget checks, scan/plan/apply/restore, manual Appx and winget commands, all-users deprovisioning, McAfee/Norton/Office trials, optional settings cleanup, troubleshooting, FAQ |
| [CHANGELOG.md](CHANGELOG.md) | Release history and what changed in each version |
| [assets/](assets/) | Logo files (`logo.svg`, `logo-dark.svg`, `logo-mark.svg`), PNG exports, [brand notes](assets/README.md), and the GitHub social preview image |

---

## Releases

Maintainers can [run the Release workflow](https://github.com/deba608/debloat-kit/actions/workflows/release.yml) on main. See [version options and preview instructions](docs/packaging.md#publish-from-github-actions).

## Roadmap

- [x] Cross-platform `debloat` CLI: `doctor`, `scan`, `plan`, `apply`, `restore`
- [x] Android catalog v1 (68 packages) and Windows catalog v1 (61 apps)
- [x] Backups, per-device state, restore, confirmation prompts, JSON output
- [x] Full from-zero guides for Android and Windows
- [x] Unit tests for catalog, planner, state, backend wrappers, and CLI
- [x] Larger Windows catalog: 8 classic apps with verified winget IDs and Store product IDs for 19 Store apps
- [x] Reliability: undo status in plans, recovery from timeouts and disconnects, progress saved after each app
- [x] Automated tests on Windows and Linux (GitHub Actions)
- [x] Shared engine for the CLI and the UI ([plan](docs/superpowers/plans/2026-12-25-shared-engine.md))
- [x] Local browser UI for Windows, `debloat ui` ([plan](docs/superpowers/plans/2026-12-25-local-ui.md))
- [x] Android phones in the browser UI
- [x] [Windows executable build](docs/packaging.md) that opens the UI without installing Python
- [x] Validate real removal and restore on test devices ([validation record](docs/validation-android-workflow.md))
- [x] Android `--profile minimal` and per-category filters
- [x] [Separate safety design for Windows all-users operations](docs/superpowers/specs/2026-12-26-windows-all-users-safety.md) (proposal only, outside the current CLI)
- [x] [Read-only `apply --dry-run` and PowerShell/Bash completion](docs/guide.md#preview-and-shell-completion)
- [x] Tagged release and changelog ([v1.3.1](https://github.com/deba608/debloat-kit/releases/tag/v1.3.1))

---

## Contributing

Issues and pull requests are welcome. Especially useful:

- **Catalog entries** — include the exact package/app ID, proposed rating, one-line reason, and what you verified it on.
- **Device reports** — brand, model, Android version, region, what you removed, and whether anything broke.
- **Windows app IDs** — if a classic app has a reliable winget ID, or a Store app has a product ID for restore, send it along.

Before adding an entry as `safe`, say why it is safe, what stops working without it, and which devices/builds you checked. Run the tests before opening a PR:

```bash
python -m unittest discover -s tests -t .
```

---

## Disclaimer

Use at your own risk. Removing apps can remove features you rely on, and removing packages outside the catalog or ignoring the warnings can break a phone or a Windows installation. Debloat Kit only uses documented, per-user, reversible mechanisms, but you are responsible for the packages you choose to remove. Always keep backups, review the plan, and remove a few items at a time.

---

## License

[MIT](LICENSE)
