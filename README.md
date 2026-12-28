<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg?v=2">
    <img src="assets/logo.svg?v=2" alt="Debloat Kit" width="400">
  </picture>
</p>

<p align="center">
  <b>Remove preinstalled bloatware and turn off built-in ads on Android phones and Windows PCs.</b><br>
  See every change before it happens, keep a backup, and undo anything later. No root needed.
</p>

<p align="center">
  <a href="https://github.com/deba608/debloat-kit/releases/tag/v1.9.0"><img src="https://img.shields.io/badge/version-1.9.0-blue" alt="version 1.9.0"></a>
  <img src="https://img.shields.io/badge/platform-Android%20%C2%B7%20Windows-lightgrey" alt="platform: Android and Windows">
  <img src="https://img.shields.io/badge/root-not%20required-brightgreen" alt="root not required">
  <img src="https://img.shields.io/badge/python-3.10%2B-3776ab" alt="python 3.10+">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="license: MIT">
</p>

<p align="center">
  <a href="#get-started">Get started</a> &middot;
  <a href="#block-ads">Block ads</a> &middot;
  <a href="#command-line">Command line</a> &middot;
  <a href="#how-it-works">How it works</a> &middot;
  <a href="#safety">Safety</a> &middot;
  <a href="#documentation">Documentation</a> &middot;
  <a href="#contributing">Contributing</a>
</p>

<p align="center">
  <img src="assets/screenshot-apps.png" alt="Debloat Kit's Apps page: preinstalled Windows apps grouped as Safe to remove, each with a checkbox, its app ID, and whether it can be restored" width="820">
</p>

---

## Why Debloat Kit

- **Nothing happens until you confirm.** Every app and setting is listed with what will change and how to bring it back.
- **Everything can be undone.** A backup is saved before the first change. Restore puts apps and settings back from the **History** and **Block ads** pages, or from the command line.
- **Only known apps are touched.** Every app in the catalog has a rating and a reason. Core system packages are always protected, even if you ask for them by name.
- **One tool for both.** The same browser page and commands work for an Android phone and the Windows PC you run it on.

## Get started

### Windows: download and run

1. Download **DebloatKit-v1.9.0.exe** and its checksum from the [latest release](https://github.com/deba608/debloat-kit/releases/tag/v1.9.0).
2. Check the checksum ([how](docs/packaging.md)), then double-click the file. Python is included.
3. A page opens in your browser. Choose **Use this PC**, or connect an Android phone.

The executable is not code-signed yet, so Windows SmartScreen may show a warning. Choose **More info**, then **Run anyway**, only if the checksum matches.

### Android phones

Turn on **USB debugging** (or **Wireless debugging** on Android 11+) and connect the phone to your PC. If ADB is missing, the browser page can download Google's Platform-Tools for you after you accept the license. The [Android guide](docs/android.md) walks through it from zero.

### From source

Needs Python 3.10 or newer. Android also needs ADB; restoring Windows Store and classic apps uses PowerShell and winget.

```bash
git clone https://github.com/deba608/debloat-kit.git
cd debloat-kit
python -m debloat ui          # open the browser page

# or install the `debloat` command
pipx install .                # or: python -m pip install --user .
debloat ui
```

> Not on PyPI yet. If `debloat` is not recognized after installing, run `python -m debloat` from the repo folder.

### The browser page

`debloat ui` opens a page that only this PC can reach:

- **Devices** - choose this PC or a connected phone.
- **Apps** - tick what to remove, review the list, then remove it.
- **History** - see past removals and bring apps back.
- **Block ads** - choose which ad settings to turn off, one by one.

Debloat Kit closes itself about two minutes after you close the page. On Android, **Keep data** is the default; choosing **Delete data** erases that app's data and cache for good.

---

## Block ads

<p align="center">
  <img src="assets/screenshot-block-ads.png" alt="Block ads page for Windows: settings grouped under Start and Settings, each with a checkbox and a label such as Will turn off or Keeps showing, and an Apply 14 changes button" width="820">
</p>

**Windows** - Turn off 15 built-in ad and suggestion settings for your user account: Start and Settings suggestions, lock-screen promotions, tips, File Explorer promotions, the advertising ID, and tailored experiences. Tick the ones you want off and choose **Apply**. Untick one later to put its original value back. No administrator rights are needed. Some changes appear after you sign out or restart File Explorer, and some Windows versions ignore some settings.

**Android 9+** - Switch the phone's Private DNS to an ad-blocking server (`dns.adguard-dns.com` by default, or any DNS-over-TLS hostname with `--server HOST`). This blocks known ad domains in most apps and browsers. If you already use your own DNS server, Debloat Kit leaves it alone unless you choose to replace it (`--replace`, or the switch on the page).

What it cannot do: block ads that come from the same servers as the content, such as YouTube ads, or ads in apps and browsers that use their own DNS or a VPN. If the DNS server can't be reached, the phone may lose internet until you choose **Undo** or set Private DNS back to **Automatic** in Android Settings.

Original values are saved before every change. If you change a setting yourself afterwards, restore leaves your change alone and tells you. Details: [Android](docs/android.md#ad-blocking) · [Windows](docs/windows.md#ad-blocking).

---

## Command line

Every page in the browser has a command-line equivalent. Nothing changes until you review the plan and type `apply`.

```bash
# Android phone (no root)
debloat android pair 123456          # optional: pair over Wireless debugging
debloat android connect              # optional: reconnect over Wi-Fi
debloat android doctor               # check ADB and the phone
debloat android plan --profile safe  # preview removals
debloat android apply                # remove after you type 'apply'
debloat android restore --all        # bring everything back

# This Windows PC (Store apps, and classic apps through winget)
debloat windows doctor
debloat windows plan --profile safe
debloat windows apply
debloat windows restore --all

# Ads
debloat android ads plan | apply | restore
debloat windows ads plan | apply | restore
debloat windows ads apply --only advertising-id --only start-suggestions
```

Add `--dry-run` to preview an apply and `--json` for machine-readable output. The [guide hub](docs/guide.md#the-five-commands) has every command and option.

---

## How it works

| What | How | Scope | Undo |
| --- | --- | --- | --- |
| **Android apps** | `pm uninstall -k --user 0 <package>` | Your user only. The app stays on the read-only system partition. | `restore` (`cmd package install-existing --user 0`) |
| **Windows Store apps** | PowerShell `Remove-AppxPackage` | Your Windows user only. No admin needed. | `winget install --source msstore` when the Store ID is known; otherwise a Store link |
| **Windows classic apps** | `winget uninstall --id <id> --exact` | The whole PC. May show UAC or the vendor's uninstaller. | `winget install --id <id> --exact` |
| **Android ads** | `settings put global private_dns_*` | The whole phone. | Original mode and server written back |
| **Windows ads** | 15 values under `HKCU\Software\Microsoft\Windows\CurrentVersion` | Your Windows user only. | Original value written back, or deleted if it was not set |

**Never done:** root, custom ROMs, deleting from `/system`, machine-wide registry or policy changes, turning off services, scheduled tasks, Defender, Windows Update, Edge, the Microsoft Store or frameworks, removing apps for all users, and macOS, Linux or iOS.

---

## Safety

Every catalog app has one of four ratings:

| Rating | Meaning | What Debloat Kit does |
| --- | --- | --- |
| `safe` | Optional bloatware; the system does not depend on it. | Included in `--profile safe`. |
| `advanced` | Optional, but some people use it (Xbox app, Phone Link, Bixby, Game Launcher). | Only with `--profile advanced`. |
| `unsafe` | Removing it breaks common features. | Never removed. |
| `never` | Core system, security, shell or framework. | Never removed; listed for reference. |

`safe` means safe for the system, not "you won't miss it". Read the plan, and keep anything you use with `--exclude`:

```bash
debloat android plan --profile safe --exclude com.google.android.youtube
```

- `--only` narrows a plan. It never overrides a rating, and protected packages are refused even when named.
- On Android, apps you installed yourself are skipped unless you name them. On Windows, matching is by app ID, so apps you installed (such as Spotify or Dropbox) can appear in a plan.
- Each planned app says how it comes back: `automatic`, `manual` (Store app without a known Store ID), or `uncertain` (Android app that was not preinstalled).
- Removing a Windows Store app can delete its local data, and reinstalling may not bring it back.

The protected lists and restore details are in the [Android](docs/android.md) and [Windows](docs/windows.md) guides.

---

## Catalogs and backups

Catalogs are plain JSON, reviewed in pull requests and checked by tests:

- **Android** - [70 packages: 34 `safe`, 25 `advanced`, 2 `unsafe`, 9 `never`](debloat/data/android_packages.json) from AOSP/Google, Samsung, Xiaomi and common preloads. The review also uses a pinned copy of the [UAD-ng list](https://github.com/Universal-Debloater-Alliance/universal-android-debloater-next-generation) for ratings and dependencies.
- **Windows** - [61 apps: 53 Store packages and 8 classic programs; 30 `safe`, 19 `advanced`, 12 `never`](debloat/data/windows_apps.json), with exact winget IDs and Store product IDs where known.

Backups live in `~/.debloat-kit/` (`%USERPROFILE%\.debloat-kit\` on Windows), or wherever `DEBLOAT_HOME` points. A backup is written before the first change and updated after each app, so an interrupted run can still be restored. Phones are recognized by their hardware serial and PCs by their Windows machine ID, so history survives switching between USB and Wi-Fi or renaming the PC.

---

## Documentation

| Document | What it covers |
| --- | --- |
| [Guide hub](docs/guide.md) | Shared concepts, profiles, previews, shell completion and safety rules |
| [Android guide](docs/android.md) | From zero: ADB, wireless debugging, commands, ad blocking, phone-maker notes, troubleshooting |
| [Windows guide](docs/windows.md) | From zero: PowerShell and winget, commands, ad blocking, troubleshooting |
| [Packaging](docs/packaging.md) | The Windows executable, checking its checksum, and the release process |
| [Changelog](CHANGELOG.md) | What changed in each release |

---

## Contributing

Issues and pull requests are welcome. Most useful:

- **Catalog entries** - the exact package or app ID, a proposed rating, the reason, and the device or Windows build you checked.
- **Device reports** - brand, model, Android version, region, what you removed and whether anything broke.
- **Windows app IDs** - verified winget IDs or Store product IDs, so restores work.

Before rating an entry `safe`, explain what stops working without it and where you checked. Run the tests and the linter before opening a pull request:

```bash
python -m unittest discover -s tests -t .
python -m pip install ruff && python -m ruff check debloat tests tools
```

---

## Disclaimer

Use at your own risk. Removing apps can remove features you rely on, and changing packages outside the catalog or ignoring warnings can break a phone or a Windows installation. App removal and Windows ad settings apply to your user; Android Private DNS applies to the whole phone. Review the plan, keep backups, and remove a few things at a time.

---

## License

Released under the [MIT License](LICENSE) &copy; 2026 deba608.
