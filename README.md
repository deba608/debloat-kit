<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg?v=2">
    <img src="assets/logo.svg?v=2" alt="Debloat Kit" width="400">
  </picture>
</p>

<h3 align="center">Remove preinstalled bloatware and turn off built-in ads on Android phones and Windows PCs.</h3>

<p align="center">
  Review each change, its risks and how to recover. No root needed.<br>
  On Android 11 or newer, it runs on the phone itself.
</p>

<p align="center">
  <a href="https://github.com/deba608/debloat-kit/releases/tag/v2.3.0"><img src="https://img.shields.io/badge/version-2.3.0-blue" alt="version 2.3.0"></a>
  <a href="https://github.com/deba608/debloat-kit/actions/workflows/tests.yml"><img src="https://github.com/deba608/debloat-kit/actions/workflows/tests.yml/badge.svg?branch=main" alt="Tests"></a>
  <img src="https://img.shields.io/badge/platform-Android%20%C2%B7%20Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-lightgrey" alt="platform: Android, Windows, macOS and Linux">
  <img src="https://img.shields.io/badge/root-not%20required-brightgreen" alt="root not required">
  <img src="https://img.shields.io/badge/python-3.10%2B-3776ab" alt="python 3.10+">
  <a href="https://pypi.org/project/debloat-kit/"><img src="https://img.shields.io/pypi/v/debloat-kit?label=PyPI" alt="PyPI version"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="license: MIT"></a>
</p>

<p align="center">
  <a href="https://deba608.github.io/debloat-kit/download/"><b>Download for Android, Windows, macOS or Linux</b></a> &nbsp;·&nbsp;
  <a href="#python-cli">PyPI</a> &nbsp;·&nbsp;
  <a href="#install-with-scoop">Scoop</a> &nbsp;·&nbsp;
  <a href="#get-started">Get started</a> &nbsp;·&nbsp;
  <a href="#block-ads">Block ads</a> &nbsp;·&nbsp;
  <a href="#command-line">Command line</a> &nbsp;·&nbsp;
  <a href="#faq">FAQ</a> &nbsp;·&nbsp;
  <a href="#contributing">Contributing</a>
</p>

<p align="center">
  <img src="assets/screenshot-apps.png" alt="Debloat Kit's Apps page on Windows 11: optional apps such as Phone Link, Xbox and Media Player, each with a checkbox, its app ID, a short reason and how it can be restored" width="820">
</p>

## Highlights

<table>
  <tr>
    <td width="50%" valign="top">
      <h4>Nothing happens until you confirm</h4>
      Every app and setting is listed with what will change and how to bring it back. You review the list, then confirm.
    </td>
    <td width="50%" valign="top">
      <h4>Know what you can recover</h4>
      Use <b>History</b> to reinstall apps and <b>Block ads</b> to restore settings. Some apps need a manual download. Deleted data cannot be recovered.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h4>Only known apps are touched</h4>
      Every catalog app has a rating and a reason. Core system packages are always protected, even when you name them.
    </td>
    <td width="50%" valign="top">
      <h4>Runs on the phone or the PC</h4>
      On Android 11 or newer, the phone app works on its own with Shizuku, no computer needed. The same browser page and commands also work from Windows, macOS and Linux.
    </td>
  </tr>
</table>

## Contents

- [Get started](#get-started) · [Download](#download) · [Android phone app](#android-phone-app) · [Windows](#windows-download-and-run) · [macOS](#macos-download-and-run) · [Linux](#linux-download-and-run) · [Requirements](#requirements) · [The browser page](#the-browser-page)
- [Block ads](#block-ads) · [Command line](#command-line) · [How it works](#how-it-works)
- [Safety](#safety) · [Catalogs and backups](#catalogs-and-backups) · [FAQ](#faq)
- [Documentation](#documentation) · [Contributing](#contributing) · [Security](#security) · [Acknowledgements](#acknowledgements) · [License](#license)

---

## Get started

### Download

| System | App | Checksum | Needs |
| --- | --- | --- | --- |
| **Android** | [DebloatKit-v2.3.0-android.apk](https://github.com/deba608/debloat-kit/releases/latest/download/DebloatKit-v2.3.0-android.apk) | [.sha256](https://github.com/deba608/debloat-kit/releases/latest/download/DebloatKit-v2.3.0-android.apk.sha256) | Android 11 or newer, [Shizuku](https://shizuku.rikka.app/) |
| **Windows** | [DebloatKit-v2.3.0.exe](https://github.com/deba608/debloat-kit/releases/latest/download/DebloatKit-v2.3.0.exe) | [.sha256](https://github.com/deba608/debloat-kit/releases/latest/download/DebloatKit-v2.3.0.exe.sha256) | Windows 10 or 11, 64-bit |
| **Windows via Scoop** | [Install from the project bucket](docs/download.md#install-with-scoop) | Scoop checks SHA-256 | Windows x64 with Scoop |
| **macOS** | [DebloatKit-v2.3.0-macos-arm64](https://github.com/deba608/debloat-kit/releases/latest/download/DebloatKit-v2.3.0-macos-arm64) | [.sha256](https://github.com/deba608/debloat-kit/releases/latest/download/DebloatKit-v2.3.0-macos-arm64.sha256) | Apple silicon (M1 or newer) |
| **Linux** | [DebloatKit-v2.3.0-linux-x86_64](https://github.com/deba608/debloat-kit/releases/latest/download/DebloatKit-v2.3.0-linux-x86_64) | [.sha256](https://github.com/deba608/debloat-kit/releases/latest/download/DebloatKit-v2.3.0-linux-x86_64.sha256) | 64-bit, glibc 2.39 or newer |
| **Python CLI** | [Install from PyPI](#python-cli) | [Files and hashes](https://pypi.org/project/debloat-kit/#files) | Python 3.10+ and pipx |

Each standalone app is one file with Python included. On Android 11 or newer the phone app works on the phone itself. The Windows, macOS and Linux apps open a page in your browser: on Windows for this PC and connected Android phones, on macOS and Linux for connected Android phones. The Windows features need Windows. Check the file and open it with the steps for your system below.

#### Python CLI

Install the [PyPI package](https://pypi.org/project/debloat-kit/) with [pipx](https://pipx.pypa.io/stable/installation/) and Python 3.10 or newer. Run these commands in your terminal (PowerShell on Windows).

```bash
pipx install debloat-kit
debloat --version
```

Run `debloat ui` to open the browser interface. To upgrade, run `pipx upgrade debloat-kit`. If the command is missing, run `pipx ensurepath` and reopen your terminal.

#### Install with Scoop

Already using [Scoop](https://scoop.sh/)? In PowerShell, add the bucket once and install the Windows app.

```powershell
scoop bucket add debloat-kit https://github.com/deba608/scoop-bucket
scoop install debloat-kit/debloat-kit
```

Launch with `debloatkit`. Run `scoop update` and then `scoop update debloat-kit` to upgrade. For scripting, install the separate [Python CLI](#python-cli).

[WinGet submission](https://github.com/microsoft/winget-pkgs/pull/524240) is under review. Android users can [track APK updates with Obtainium](docs/android.md#update-with-obtainium).

### Android: install the phone app

No computer or ADB is needed. The phone app works on Android 11 or newer with [Shizuku](https://shizuku.rikka.app/), which gives it the same rights a computer gets over USB debugging.

1. Install **Shizuku** from [Google Play](https://play.google.com/store/apps/details?id=moe.shizuku.privileged.api) or [GitHub](https://github.com/RikkaApps/Shizuku/releases).
2. On the phone, open the [latest release](https://github.com/deba608/debloat-kit/releases/tag/v2.3.0) and download **DebloatKit-v2.3.0-android.apk**. Open the file to install it; if Android asks, allow your browser or file manager to install unknown apps (you can turn that permission off again afterwards).
3. Connect to Wi-Fi, turn on **Developer options** and **Wireless debugging**, then in Shizuku tap **Pair** and **Start**. Open Debloat Kit and allow it when Shizuku asks.

Shizuku stops when the phone restarts; open it and tap **Start** again, then open Debloat Kit. Shizuku will not pair, start or allow on your phone? The [phone app guide](docs/android.md#phone-app) lists the setting to turn on for OPPO, realme, OnePlus, Xiaomi, Redmi and POCO phones and covers the rest.

### Windows: download and run

1. Download **DebloatKit-v2.3.0.exe** and its checksum from the [latest release](https://github.com/deba608/debloat-kit/releases/tag/v2.3.0).
2. Check the checksum in PowerShell. The output must match the `.sha256` file:
   ```powershell
   (Get-FileHash .\DebloatKit-v2.3.0.exe -Algorithm SHA256).Hash.ToLower()
   ```
3. Double-click the file. Python is included. A page opens in your browser: choose **Use this PC**, or connect an Android phone.

> [!NOTE]
> The executable is not code-signed yet, so Windows SmartScreen may warn. Choose **More info**, then **Run anyway**, only if the checksum matches.

### Android phones from a computer

To manage a phone from the Windows, macOS or Linux app, turn on **USB debugging** (or **Wireless debugging** on Android 11+) and connect the phone to your PC. If ADB is missing, the browser page can download Google's Platform-Tools for you after you accept the license. The [Android guide](docs/android.md#android-in-the-browser) walks through it from zero.

### macOS: download and run

On a Mac, Debloat Kit works with Android phones. The Windows features need Windows.

1. Download **DebloatKit-v2.3.0-macos-arm64** and its checksum from the [latest release](https://github.com/deba608/debloat-kit/releases/tag/v2.3.0). It is for Apple silicon (M1 or newer); on an Intel Mac, use the [Python CLI](#python-cli).
2. The app is not signed by Apple yet, so macOS blocks it the first time. In Terminal, in the download folder, check the file, clear the download mark and start it. `shasum` must print `OK` before you run the rest:
   ```bash
   shasum -a 256 -c DebloatKit-v2.3.0-macos-arm64.sha256
   xattr -d com.apple.quarantine DebloatKit-v2.3.0-macos-arm64
   chmod +x DebloatKit-v2.3.0-macos-arm64
   ./DebloatKit-v2.3.0-macos-arm64
   ```
3. A page opens in your browser. Connect an Android phone; if ADB is missing, the page can download it, or run `brew install android-platform-tools`.

### Linux: download and run

On Linux, Debloat Kit works with Android phones. The Windows features need Windows.

1. Download **DebloatKit-v2.3.0-linux-x86_64** and its checksum from the [latest release](https://github.com/deba608/debloat-kit/releases/tag/v2.3.0). It needs x64 Linux with glibc 2.39 or newer: Ubuntu 24.04, Debian 13, Fedora 40 or later.
2. In a terminal, in the download folder, check the file and start it. `sha256sum` must print `OK`:
   ```bash
   sha256sum -c DebloatKit-v2.3.0-linux-x86_64.sha256
   chmod +x DebloatKit-v2.3.0-linux-x86_64
   ./DebloatKit-v2.3.0-linux-x86_64
   ```
3. A page opens in your browser. Connect an Android phone; ADB setup is in step 3 below. Messages and errors appear in the terminal.

On older Linux or an Intel Mac, install from [PyPI](https://pypi.org/project/debloat-kit/).

1. Install Python 3.10 or newer and pipx:
   ```bash
   sudo apt install python3 pipx          # Debian, Ubuntu
   sudo dnf install python3 pipx          # Fedora
   sudo pacman -S python python-pipx      # Arch
   brew install python pipx               # macOS
   ```
2. Install Debloat Kit and open the browser page:
   ```bash
   pipx install debloat-kit
   pipx ensurepath        # once, then open a new terminal
   debloat ui
   ```
3. Connect the phone. If ADB is missing, the browser page can download Platform-Tools, or install it yourself (this also applies to the Linux app):
   ```bash
   sudo apt install adb android-sdk-platform-tools-common   # Debian, Ubuntu
   sudo dnf install android-tools                           # Fedora
   sudo pacman -S android-tools android-udev                # Arch
   brew install android-platform-tools                      # macOS
   ```
   On Linux, the extra packages add the USB rules that let ADB see the phone without root. If `adb devices` shows `no permissions`, unplug the phone and plug it back in.

### From source

```bash
git clone https://github.com/deba608/debloat-kit.git
cd debloat-kit
python -m debloat ui          # open the browser page

# or install the `debloat` command
pipx install .                # or: python -m pip install --user .
debloat ui
```

If `debloat` is not recognized after installing, run `python -m debloat` from the repo folder.

### Requirements

| | Android app | Windows app | macOS app | Linux app | PyPI or source |
| --- | --- | --- | --- | --- | --- |
| **System** | Android 11 or newer | Windows 10 or 11, x64 | Apple silicon (M1 or newer) | x64 Linux, glibc 2.39 or newer | Windows, macOS or Linux (Windows features need Windows) |
| **Python** | Included | Included | Included | Included | 3.10 or newer |
| **Phone access** | Shizuku (no ADB, no computer) | ADB for connected phones (the app can download it) | ADB for connected phones (the app can download it) | ADB for connected phones (the app can download it) | ADB (Android SDK Platform-Tools) |
| **This PC** | Only the phone it runs on | Store apps, classic apps and ads | Not available | Not available | Windows features need Windows |
| **Restoring Windows apps** | Not available | PowerShell and winget | Not available | Not available | PowerShell and winget |
| **Admin or root** | Not needed | Not needed | Not needed | Not needed | Not needed |

### The browser page

On Windows, macOS or Linux, `debloat ui` opens a page that only this PC can reach:

| Page | What you do there |
| --- | --- |
| **Devices** | Choose this PC or a connected phone. |
| **Apps** | Tick what to remove, review the list, then remove it. |
| **History** | See past removals and bring apps back. On Android, also undo apps that were turned off, muted or limited. |
| **Block ads** | Choose which ad settings to turn off, one by one. |

Debloat Kit closes itself about two minutes after you close the page. On Android, **Keep data** is the default; choosing **Delete data** erases that app's data and cache for good.

### Android phone app

<p align="center">
  <img src="assets/screenshot-phone-apps.png" width="280" alt="Apps review in the Android app: tips, a search box, filters and a Continue with 1 app button">
  &nbsp;&nbsp;
  <img src="assets/screenshot-phone-restart.png" width="280" alt="The restart question in the Android app, with Restart now, Remove more apps first and Restart later buttons">
</p>

On Android 11 or newer, the APK runs Debloat Kit on the phone itself. It has the same catalog, safety rules and undo as the computer app, in four areas: **This phone**, **Apps**, **History** and **Block ads**. A setup screen checks that Shizuku is installed, started with Wireless debugging and allowed before anything else appears; it never changes the phone by itself.

- **Apps** - Only lock-screen feeds, ads and stores start selected. Every app shows a rating and a reason, and core system apps, Debloat Kit and Shizuku are never offered. Review your choice, then choose **Continue with N apps** (the button counts your selection); nothing is removed until you confirm on the next screen.
- **Confirm** - **Remove, keep data** is the default. Ticking **Also delete app data and cache** changes the button to **Remove and delete data**, and undo cannot bring that data back.
- **Restart check** - After removing apps, the phone app asks before it restarts the phone: **Restart now**, **Remove more apps first** or **Restart later**. After the restart, start Shizuku again and open Debloat Kit. It asks you to test calls, messages, the camera and apps you rely on, then choose **Everything works**, **Undo this round** or **Undo latest group**.
- **History and Block ads** - **History** lists what was removed, with **Restore**. **Block ads** sets the phone's Private DNS after a confirmation and can put your earlier setting back.

Clearing Debloat Kit's storage or uninstalling it deletes its history and any waiting restart check, so restore what you need first. The [phone app guide](docs/android.md#phone-app) covers setup, the restart check and Shizuku fixes.

---

## Block ads

<p align="center">
  <img src="assets/screenshot-block-ads.png" alt="Block ads page for Windows: settings grouped under Start and Settings, each with a checkbox and a label such as Will turn off or Keeps showing, and an Apply 14 changes button" width="820">
</p>

| | Windows | Android 9+ (computer app or phone app) |
| --- | --- | --- |
| **What changes** | 15 built-in ad and suggestion settings: Start and Settings suggestions, lock-screen promotions, tips, File Explorer promotions, the advertising ID, tailored experiences | The phone's Private DNS, set to an ad-blocking server (`dns.adguard-dns.com` by default; the command line also takes any DNS-over-TLS hostname with `--server HOST`) |
| **Scope** | Your Windows account only. No admin needed. | The whole phone |
| **How you choose** | Tick each setting; untick one later to put its original value back | One switch, in the browser page or the phone app; your own DNS server is kept unless you choose to replace it |
| **Good to know** | Some changes appear after you sign out or restart File Explorer. Some Windows versions ignore a few settings. | Blocks known ad domains in most apps and browsers. If the DNS server can't be reached, the phone may lose internet until you choose **Undo** or set Private DNS back to **Automatic**. |

Neither can block ads that come from the same servers as the content, such as YouTube ads, or ads in apps and browsers that use their own DNS or a VPN. Original values are saved before every change, and if you change a setting yourself afterwards, restore leaves your change alone and tells you. If a Windows update turns a setting back on, **Block ads** and `debloat windows ads plan` show it, and Apply turns it off again. Details: [Android](docs/android.md#ad-blocking) · [Windows](docs/windows.md#ad-blocking).

---

## Command line

Every page in the browser has a command-line equivalent. Nothing changes until you review the plan and type `apply`. These commands run on a computer; the Android phone app has no command line.

```bash
# Android phone (no root)
debloat android pair 123456          # optional: pair over Wireless debugging
debloat android connect              # optional: reconnect over Wi-Fi
debloat android doctor               # check ADB and the phone
debloat android plan --profile safe  # preview removals
debloat android apply                # remove after you type 'apply'
debloat android restore --all        # try to reinstall recorded apps

# This Windows PC (Store apps, and classic apps through winget)
debloat windows doctor
debloat windows plan --profile safe
debloat windows apply
debloat windows restore --all

# Ads
debloat android ads plan | apply | restore
debloat windows ads plan | apply | restore
debloat windows ads apply --only advertising-id --only start-suggestions

# Save choices and load them on another device
debloat windows plan --save my-apps.json
debloat windows apply --from-file my-apps.json
debloat windows ads plan --from-file my-ads.json  # preview saved settings
```

Add `--dry-run` to preview an apply and `--json` for machine-readable output. Shell completion is available with `debloat completion bash` or `debloat completion powershell`. The [guide hub](docs/guide.md#the-five-commands) lists every command and option.

---

## How it works

| What | How | Scope | Undo |
| --- | --- | --- | --- |
| **Android apps** | `pm uninstall -k --user 0 <package>` | Your user only. The app stays on the read-only system partition. | `restore` (`cmd package install-existing --user 0`), or **History** in the phone app |
| **Windows Store apps** | PowerShell `Remove-AppxPackage` | Your Windows user only. No admin needed. | `winget install --source msstore` when the Store ID is known; otherwise a Store link |
| **Windows classic apps** | `winget uninstall --id <id> --exact` | The whole PC. May show UAC or the vendor's uninstaller. | `winget install --id <id> --exact` |
| **Android ads** | `settings put global private_dns_*` | The whole phone. | Original mode and server written back, from **Block ads** in the browser page or phone app, or with `restore` |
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
- **Windows** - [159 apps: 151 Store packages and 8 classic programs; 59 `safe`, 85 `advanced`, 15 `never`](debloat/data/windows_apps.json), with exact winget IDs and Store product IDs where known.
- **Windows ad settings** - [15 per-user values](debloat/data/windows_ad_settings.json), each with a plain-English label.

On a computer, backups live in `~/.debloat-kit/` (`%USERPROFILE%\.debloat-kit\` on Windows), or wherever `DEBLOAT_HOME` points. Recovery files record app identities, outcomes and original settings. They contain no installers or personal app data. After an interruption, check History for unresolved entries. Phones are recognized by their hardware serial and PCs by their Windows machine ID, so history survives switching between USB and Wi-Fi or renaming the PC. The Android phone app keeps its backups in its own storage on the phone; clearing that storage or uninstalling the app deletes them.

---

## FAQ

<details>
<summary><b>Will this break my phone or PC?</b></summary>

Only catalog apps rated `safe` (or `advanced`, if you ask) can be removed, and core system packages are refused even when named. Removing an app can affect features you use. Reinstalling it cannot recover deleted data. Still, read the plan and remove a few things at a time.
</details>

<details>
<summary><b>Can I use Debloat Kit without a computer?</b></summary>

Yes, on Android 11 or newer. The phone app uses <a href="https://shizuku.rikka.app/">Shizuku</a> instead of ADB, so it reviews, removes and restores apps and sets Private DNS on the phone itself. Removing Windows apps and turning off Windows ads still need a Windows PC. See the <a href="docs/android.md#phone-app">phone app guide</a>.
</details>

<details>
<summary><b>How do I get an app back?</b></summary>

Open **History** in the browser page or the Android phone app and choose **Restore**, or run `debloat android restore --all` / `debloat windows restore --all`. Android can re-enable system packages still on the phone. Downloaded apps may need a fresh download. Windows Store apps need WinGet and a known Store ID for automatic reinstall. Otherwise use the Store link. After a restart, the phone app can also undo the whole round or the latest group from its check screen.
</details>

<details>
<summary><b>Do I need root, admin rights or an unlocked bootloader?</b></summary>

No. On a computer, Android uses ADB with USB or Wireless debugging; the phone app uses Shizuku started with Wireless debugging. Windows Store apps and ad settings change only your user account. Classic Windows programs are uninstalled through winget and may show a UAC prompt from their own uninstaller.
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
| [Android guide](docs/android.md) | The phone app and Shizuku, or ADB from zero: wireless debugging, commands, ad blocking, phone-maker notes, troubleshooting |
| [Windows guide](docs/windows.md) | From zero: PowerShell and winget, commands, ad blocking, troubleshooting |
| [Packaging](docs/packaging.md) | The Android, Windows, macOS and Linux apps, checking their checksums, and the release process |
| [Changelog](CHANGELOG.md) | What changed in each release |
| [Brand assets](assets/README.md) | Logos, colors and the README screenshots |
| [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Code of Conduct](CODE_OF_CONDUCT.md) | How to help, report problems, and take part |

---

## Contributing

Issues and pull requests are welcome, especially catalog entries, device reports and verified Windows app IDs. [CONTRIBUTING.md](CONTRIBUTING.md) explains what to include, how to set up and test, and the checks CI runs. Please follow the [Code of Conduct](CODE_OF_CONDUCT.md).

---

## Security

Please report security problems privately through **[Report a vulnerability](https://github.com/deba608/debloat-kit/security/advisories/new)**, not in public issues. [SECURITY.md](SECURITY.md) covers what is in scope and how Debloat Kit protects you.

---

## Acknowledgements

- [AdGuard DNS](https://adguard-dns.io/en/public-dns.html), the default ad-blocking DNS server on Android.
- [Shizuku](https://shizuku.rikka.app/) for running the Android phone app without a computer.
- [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools) for ADB, and [winget](https://learn.microsoft.com/windows/package-manager/winget/) for Windows installs and restores.

Debloat Kit is an independent project and is not affiliated with Google, Microsoft, Samsung, Xiaomi, RikkaApps or AdGuard.

---

## Disclaimer

Use at your own risk. Removing apps can remove features you rely on, and changing packages outside the catalog or ignoring warnings can break a phone or a Windows installation. App removal and Windows ad settings apply to your user; Android Private DNS applies to the whole phone. Review the plan, keep backups, and remove a few things at a time.

---

## License

Released under the [MIT License](LICENSE) &copy; 2026 deba608.
