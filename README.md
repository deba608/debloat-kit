<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg?v=2">
    <img src="assets/logo.svg?v=2" alt="Debloat Kit" width="400">
  </picture>
</p>

<h3 align="center">Remove preinstalled bloatware and turn off built-in ads on Android phones and Windows PCs.</h3>

<p align="center">
  See every change before it happens, keep a backup, and undo anything later. No root needed.
</p>

<p align="center">
  <a href="https://github.com/deba608/debloat-kit/releases/tag/v2.0.0"><img src="https://img.shields.io/badge/version-2.0.0-blue" alt="version 2.0.0"></a>
  <a href="https://github.com/deba608/debloat-kit/actions/workflows/tests.yml"><img src="https://github.com/deba608/debloat-kit/actions/workflows/tests.yml/badge.svg?branch=main" alt="Tests"></a>
  <img src="https://img.shields.io/badge/platform-Android%20%C2%B7%20Windows-lightgrey" alt="platform: Android and Windows">
  <img src="https://img.shields.io/badge/root-not%20required-brightgreen" alt="root not required">
  <img src="https://img.shields.io/badge/python-3.10%2B-3776ab" alt="python 3.10+">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="license: MIT"></a>
</p>

<p align="center">
  <a href="https://github.com/deba608/debloat-kit/releases/tag/v2.0.0"><b>Download for Windows</b></a> &nbsp;·&nbsp;
  <a href="#get-started">Get started</a> &nbsp;·&nbsp;
  <a href="#block-ads">Block ads</a> &nbsp;·&nbsp;
  <a href="#command-line">Command line</a> &nbsp;·&nbsp;
  <a href="#faq">FAQ</a> &nbsp;·&nbsp;
  <a href="#contributing">Contributing</a>
</p>

<p align="center">
  <img src="assets/screenshot-apps.png" alt="Debloat Kit's Apps page: preinstalled Windows apps grouped as Safe to remove, each with a checkbox, its app ID, and whether it can be restored" width="820">
</p>

## Highlights

<table>
  <tr>
    <td width="50%" valign="top">
      <h4>Nothing happens until you confirm</h4>
      Every app and setting is listed with what will change and how to bring it back. You review the list, then confirm.
    </td>
    <td width="50%" valign="top">
      <h4>Everything can be undone</h4>
      A backup is saved before the first change. Bring apps back from <b>History</b> and settings from <b>Block ads</b>, or use <code>restore</code>.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h4>Only known apps are touched</h4>
      Every catalog app has a rating and a reason. Core system packages are always protected, even when you name them.
    </td>
    <td width="50%" valign="top">
      <h4>One tool for phone and PC</h4>
      The same browser page and commands work for an Android phone and the Windows PC you run it on.
    </td>
  </tr>
</table>

## Contents

- [Get started](#get-started) · [Requirements](#requirements) · [The browser page](#the-browser-page)
- [Block ads](#block-ads) · [Command line](#command-line) · [How it works](#how-it-works)
- [Safety](#safety) · [Catalogs and backups](#catalogs-and-backups) · [FAQ](#faq)
- [Documentation](#documentation) · [Contributing](#contributing) · [Security](#security) · [Credits](#credits) · [License](#license)

---

## Get started

### Windows: download and run

1. Download **DebloatKit-v2.0.0.exe** and its checksum from the [latest release](https://github.com/deba608/debloat-kit/releases/tag/v2.0.0).
2. Check the checksum in PowerShell. The output must match the `.sha256` file:
   ```powershell
   (Get-FileHash .\DebloatKit-v2.0.0.exe -Algorithm SHA256).Hash.ToLower()
   ```
3. Double-click the file. Python is included. A page opens in your browser: choose **Use this PC**, or connect an Android phone.

> [!NOTE]
> The executable is not code-signed yet, so Windows SmartScreen may warn. Choose **More info**, then **Run anyway**, only if the checksum matches.

### Android phones

Turn on **USB debugging** (or **Wireless debugging** on Android 11+) and connect the phone to your PC. If ADB is missing, the browser page can download Google's Platform-Tools for you after you accept the license. The [Android guide](docs/android.md) walks through it from zero.

### From source

```bash
git clone https://github.com/deba608/debloat-kit.git
cd debloat-kit
python -m debloat ui          # open the browser page

# or install the `debloat` command
pipx install .                # or: python -m pip install --user .
debloat ui
```

Not on PyPI yet. If `debloat` is not recognized after installing, run `python -m debloat` from the repo folder.

### Requirements

| | Windows app | From source |
| --- | --- | --- |
| **System** | Windows 10 or 11, x64 | Windows, macOS or Linux (Windows features need Windows) |
| **Python** | Included | 3.10 or newer |
| **Android phones** | ADB (the app can download it) | ADB (Android SDK Platform-Tools) |
| **Restoring Windows apps** | PowerShell and winget | PowerShell and winget |
| **Admin or root** | Not needed | Not needed |

### The browser page

`debloat ui` opens a page that only this PC can reach:

| Page | What you do there |
| --- | --- |
| **Devices** | Choose this PC or a connected phone. |
| **Apps** | Tick what to remove, review the list, then remove it. |
| **History** | See past removals and bring apps back. |
| **Block ads** | Choose which ad settings to turn off, one by one. |

Debloat Kit closes itself about two minutes after you close the page. On Android, **Keep data** is the default; choosing **Delete data** erases that app's data and cache for good.

---

## Block ads

<p align="center">
  <img src="assets/screenshot-block-ads.png" alt="Block ads page for Windows: settings grouped under Start and Settings, each with a checkbox and a label such as Will turn off or Keeps showing, and an Apply 14 changes button" width="820">
</p>

| | Windows | Android 9+ |
| --- | --- | --- |
| **What changes** | 15 built-in ad and suggestion settings: Start and Settings suggestions, lock-screen promotions, tips, File Explorer promotions, the advertising ID, tailored experiences | The phone's Private DNS, set to an ad-blocking server (`dns.adguard-dns.com` by default, or any DNS-over-TLS hostname with `--server HOST`) |
| **Scope** | Your Windows account only. No admin needed. | The whole phone |
| **How you choose** | Tick each setting; untick one later to put its original value back | One switch; your own DNS server is kept unless you choose to replace it |
| **Good to know** | Some changes appear after you sign out or restart File Explorer. Some Windows versions ignore a few settings. | Blocks known ad domains in most apps and browsers. If the DNS server can't be reached, the phone may lose internet until you choose **Undo** or set Private DNS back to **Automatic**. |

Neither can block ads that come from the same servers as the content, such as YouTube ads, or ads in apps and browsers that use their own DNS or a VPN. Original values are saved before every change, and if you change a setting yourself afterwards, restore leaves your change alone and tells you. Details: [Android](docs/android.md#ad-blocking) · [Windows](docs/windows.md#ad-blocking).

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

Add `--dry-run` to preview an apply and `--json` for machine-readable output. Shell completion is available with `debloat completion bash` or `debloat completion powershell`. The [guide hub](docs/guide.md#the-five-commands) lists every command and option.

---

## How it works

| What | How | Scope | Undo |
| --- | --- | --- | --- |
| **Android apps** | `pm uninstall -k --user 0 <package>` | Your user only. The app stays on the read-only system partition. | `restore` (`cmd package install-existing --user 0`) |
| **Windows Store apps** | PowerShell `Remove-AppxPackage` | Your Windows user only. No admin needed. | `winget install --source msstore` when the Store ID is known; otherwise a Store link |
| **Windows classic apps** | `winget uninstall --id <id> --exact` | The whole PC. May show UAC or the vendor's uninstaller. | `winget install --id <id> --exact` |
| **Android ads** | `settings put global private_dns_*` | The whole phone. | Original mode and server written back |
| **Windows ads** | 15 values under `HKCU\Software\Microsoft\Windows\CurrentVersion` | Your Windows user only. | Original value written back, or deleted if it was not set |

**Never done:** root, custom ROMs, deleting from `/system`, machine-wide registry or policy changes, turning off services, scheduled tasks, Defender, Windows Update, Edge, the Microsoft Store or frameworks, removing apps for all users, and macOS, Linux or iOS debloating.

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

- **Android** - [70 packages: 34 `safe`, 25 `advanced`, 2 `unsafe`, 9 `never`](debloat/data/android_packages.json) from AOSP/Google, Samsung, Xiaomi and common preloads. The review also uses a pinned, checksum-verified copy of the [UAD-ng list](https://github.com/Universal-Debloater-Alliance/universal-android-debloater-next-generation) for ratings and dependencies.
- **Windows** - [61 apps: 53 Store packages and 8 classic programs; 30 `safe`, 19 `advanced`, 12 `never`](debloat/data/windows_apps.json), with exact winget IDs and Store product IDs where known.
- **Windows ad settings** - [15 per-user values](debloat/data/windows_ad_settings.json), each with a plain-English label.

Backups live in `~/.debloat-kit/` (`%USERPROFILE%\.debloat-kit\` on Windows), or wherever `DEBLOAT_HOME` points. A backup is written before the first change and updated after each app, so an interrupted run can still be restored. Phones are recognized by their hardware serial and PCs by their Windows machine ID, so history survives switching between USB and Wi-Fi or renaming the PC.

---

## FAQ

<details>
<summary><b>Will this break my phone or PC?</b></summary>

Only catalog apps rated `safe` (or `advanced`, if you ask) can be removed, and core system packages are refused even when named. Removal is per-user, so nothing is deleted from the system partition and everything can be restored. Still, read the plan and remove a few things at a time.
</details>

<details>
<summary><b>How do I get an app back?</b></summary>

Open **History** in the browser page and choose **Restore**, or run `debloat android restore --all` / `debloat windows restore --all`. Android apps come back from the system partition. Windows Store apps reinstall through winget when the Store ID is known; otherwise you get a Microsoft Store link.
</details>

<details>
<summary><b>Do I need root, admin rights or an unlocked bootloader?</b></summary>

No. Android uses ADB with USB or Wireless debugging. Windows Store apps and ad settings change only your user account. Classic Windows programs are uninstalled through winget and may show a UAC prompt from their own uninstaller.
</details>

<details>
<summary><b>Why does Windows SmartScreen warn about the download?</b></summary>

The executable is not code-signed yet. Check its SHA-256 against the `.sha256` file from the same release, then choose <b>More info</b> and <b>Run anyway</b>.
</details>

<details>
<summary><b>Why do I still see YouTube ads?</b></summary>

DNS blocking can only stop ads that come from separate ad servers. YouTube serves ads from the same servers as its videos, so no DNS filter can remove them. The same goes for apps and browsers that use their own DNS or a VPN.
</details>

<details>
<summary><b>An app I need is missing or rated wrong. What now?</b></summary>

Open an issue or a pull request with the package or app ID, the rating you suggest, the reason, and the device or Windows build you checked. See [Contributing](#contributing).
</details>

---

## Documentation

| Document | What it covers |
| --- | --- |
| [Guide hub](docs/guide.md) | Shared concepts, profiles, previews, shell completion and safety rules |
| [Android guide](docs/android.md) | From zero: ADB, wireless debugging, commands, ad blocking, phone-maker notes, troubleshooting |
| [Windows guide](docs/windows.md) | From zero: PowerShell and winget, commands, ad blocking, troubleshooting |
| [Packaging](docs/packaging.md) | The Windows executable, checking its checksum, and the release process |
| [Changelog](CHANGELOG.md) | What changed in each release |
| [Brand assets](assets/README.md) | Logos, colors and the README screenshots |

---

## Contributing

Issues and pull requests are welcome. The most useful contributions are:

- **Catalog entries** - the exact package or app ID, a proposed rating, the reason, and the device or Windows build you checked. Before rating an entry `safe`, explain what stops working without it.
- **Device reports** - brand, model, Android version, region, what you removed and whether anything broke.
- **Windows app IDs** - verified winget IDs or Store product IDs, so restores work.

### Development setup

No third-party packages are needed to run Debloat Kit or its tests.

```bash
git clone https://github.com/deba608/debloat-kit.git
cd debloat-kit
python -m unittest discover -s tests -t .     # unit tests, on fake phones and PCs
python -m tests.ui_demo                        # browser page with fake devices
```

### Before you open a pull request

CI runs the same checks on Windows and Linux with Python 3.10 and 3.14:

```bash
python -m pip install ruff coverage playwright
python -m ruff check debloat tests tools       # lint
python -m coverage run -m unittest discover -s tests -t . && python -m coverage report   # coverage, 85% minimum
python -m tests.browser_smoke                  # browser tests (need Google Chrome)
python -m tests.browser_ads_smoke
```

- Add a line under **Unreleased** in [CHANGELOG.md](CHANGELOG.md) for anything users will notice.
- Use [Conventional Commits](https://www.conventionalcommits.org/) titles, such as `fix(android): ...` or `docs: ...`, that say what changed.
- Tests never touch a real device; use the fakes in `tests/fakes.py`.
- Releases are cut by the maintainer with the **Release** workflow; see [Packaging](docs/packaging.md).

---

## Security

Please do not report security problems in public issues. Use **[Report a vulnerability](https://github.com/deba608/debloat-kit/security/advisories/new)** on the repository's Security tab instead.

The browser page listens only on `127.0.0.1`, checks the `Host` and `Origin` of every request, and opens with a one-time token. ADB downloads and the UAD-ng list are checked against published checksums before use.

---

## Credits

- [Universal Android Debloater Next Generation](https://github.com/Universal-Debloater-Alliance/universal-android-debloater-next-generation) for its community package list.
- [AdGuard DNS](https://adguard-dns.io/en/public-dns.html), the default ad-blocking DNS server on Android.
- [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools) for ADB, and [winget](https://learn.microsoft.com/windows/package-manager/winget/) for Windows installs and restores.

Debloat Kit is an independent project and is not affiliated with Google, Microsoft, Samsung, Xiaomi, AdGuard or the UAD-ng project.

---

## Disclaimer

Use at your own risk. Removing apps can remove features you rely on, and changing packages outside the catalog or ignoring warnings can break a phone or a Windows installation. App removal and Windows ad settings apply to your user; Android Private DNS applies to the whole phone. Review the plan, keep backups, and remove a few things at a time.

---

## License

Released under the [MIT License](LICENSE) &copy; 2026 deba608.
