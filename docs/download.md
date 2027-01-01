---
title: Download Debloat Kit for Android, Windows, macOS & Linux
template: download.html
hide:
  - navigation
---

<section class="dk-scoop dk-python" markdown="1" aria-labelledby="python-cli">

## Python CLI

Install [Debloat Kit from PyPI](https://pypi.org/project/debloat-kit/) on Windows, macOS or Linux. You need [Python 3.10+](https://www.python.org/downloads/) and [pipx](https://pipx.pypa.io/stable/installation/).

```bash
pipx install debloat-kit
debloat --version
debloat ui
```

Run `pipx upgrade debloat-kit` to update. In an activated virtual environment, you can use `python -m pip install debloat-kit` instead.

[Package files and hashes](https://pypi.org/project/debloat-kit/#files) · [Version history](https://pypi.org/project/debloat-kit/#history) · [CLI guide](guide.md#install-and-run)

</section>

<section class="dk-scoop" markdown="1" aria-labelledby="install-with-scoop">

## Install with Scoop

Already use [Scoop](https://scoop.sh/)? Add the [project bucket](https://github.com/deba608/scoop-bucket) once, then install and open the Windows app in PowerShell.

```powershell
scoop bucket add debloat-kit https://github.com/deba608/scoop-bucket
scoop install debloat-kit/debloat-kit
debloatkit
```

The [bucket checks for releases hourly](https://github.com/deba608/scoop-bucket/actions/workflows/update.yml). Scoop verifies the executable’s SHA-256 when you install. To upgrade your PC’s copy, run `scoop update` followed by `scoop update debloat-kit`. Keep the same user profile and `DEBLOAT_HOME` to retain History.

</section>

**Prefer WinGet?** [Track the package review](https://github.com/microsoft/winget-pkgs/pull/524240). While approval is pending, use Scoop or the direct Windows download.

## Install on Android

Choose the Android APK for an Android 11 or newer phone. Start Shizuku with Wireless debugging, install the APK and grant Debloat Kit permission. [Phone setup instructions](android.md#phone-app)

### Android updates

To follow new APK releases with [Obtainium](https://obtainium.imranr.dev/), add `https://github.com/deba608/debloat-kit` and filter APKs with `-android\.apk$`. Install over your existing app to keep History. For connection problems, see [Shizuku troubleshooting](android.md#if-shizuku-will-not-start-or-allow).

## Check and open on Windows

### 1. Check the download

The checksum proves the file is exactly the one GitHub Actions built. In PowerShell, in your Downloads folder, run:

```powershell
$expected = ((Get-Content .\DebloatKit-v{{ version }}.exe.sha256 -Raw) -split '\s+')[0]
$actual = (Get-FileHash .\DebloatKit-v{{ version }}.exe -Algorithm SHA256).Hash
if ($actual -ne $expected) { throw "Checksum mismatch. Do not run this file." } else { "Checksum OK" }
```

If it says anything other than **Checksum OK**, delete the file and download it again.

### 2. Open it

Double-click the file. Debloat Kit is not code-signed yet, so Windows SmartScreen may say it "protected your PC". Choose **More info**, then **Run anyway**, only if the checksum matched.

Run it as your normal user. It does not need administrator rights.

### 3. Choose a device

- **Use this PC** to remove preinstalled Windows apps or turn off built-in ads.
- **Android phone**: turn on USB debugging, connect the phone, and follow the [Android guide](android.md). If ADB is missing, the page can download Google's Platform-Tools for you after you accept the license.

Debloat Kit closes itself about two minutes after you close the page.

## Check and open on macOS

On a Mac, Debloat Kit works with Android phones. Removing Windows apps and blocking Windows ads need Windows. The app is for Apple silicon (M1 or newer); on an Intel Mac, [install from PyPI](#python-cli).

### 1. Check and start it

The app is not signed by Apple yet, so macOS blocks it the first time. In Terminal, in your Downloads folder, run:

```bash
shasum -a 256 -c DebloatKit-v{{ version }}-macos-arm64.sha256
xattr -d com.apple.quarantine DebloatKit-v{{ version }}-macos-arm64
chmod +x DebloatKit-v{{ version }}-macos-arm64
./DebloatKit-v{{ version }}-macos-arm64
```

If `shasum` prints anything other than **OK**, delete the file and download it again, and do not run the other commands. The `xattr` command removes the download mark that makes macOS block the app; it may say `No such xattr` if the mark is already gone. A page opens in your browser; messages and errors appear in Terminal.

### 2. Connect the phone

Turn on USB debugging, connect the phone and follow the [Android guide](android.md). If ADB is missing, the page can download Google's Platform-Tools for you, or install it with `brew install android-platform-tools`.

## Check and open on Linux

On Linux, Debloat Kit works with Android phones. Removing Windows apps and blocking Windows ads need Windows.

### 1. Check and start it

In a terminal, in your Downloads folder, run:

```bash
sha256sum -c DebloatKit-v{{ version }}-linux-x86_64.sha256
chmod +x DebloatKit-v{{ version }}-linux-x86_64
./DebloatKit-v{{ version }}-linux-x86_64
```

If `sha256sum` prints anything other than **OK**, delete the file and download it again. Run the app as your normal user, not with `sudo`. A page opens in your browser; messages and errors appear in the terminal.

### 2. Connect the phone

Turn on USB debugging, connect the phone and follow the [Android guide](android.md). If ADB is missing, the page can download Google's Platform-Tools for you. If `adb devices` says `no permissions`, install your distribution's USB rules (`android-sdk-platform-tools-common` on Debian and Ubuntu, `android-udev` on Arch), then unplug and replug the phone.

## Check where a download was built (optional)

From v2.2.0 on, each app file has a build attestation from GitHub. It proves the file was built by this project's release workflow on GitHub, not uploaded by someone else. You need the [GitHub CLI](https://cli.github.com/) (`gh`), signed in. Run this in the download folder, using your file's name:

```bash
gh attestation verify DebloatKit-v{{ version }}.exe --repo deba608/debloat-kit --signer-workflow deba608/debloat-kit/.github/workflows/release.yml
```

It must end with a line saying the verification succeeded. A changed file, or one built anywhere else, fails. The source commit it shows is the one the release started from. The release tag is one commit later and only adds the version number and changelog date. Releases made before this check have no attestation.

## ADB for Android phones

You usually do not need to download ADB yourself. When no phone is ready, Debloat Kit shows **Connect your Android phone** and can install Google's Platform-Tools for you with **Agree and install ADB**.

To install it yourself instead, download Platform-Tools from Google, extract the ZIP, and in Debloat Kit choose **I already have ADB** and enter that folder:

[Platform-Tools for Windows](https://dl.google.com/android/repository/platform-tools-latest-windows.zip){ .md-button }
[Platform-Tools for macOS](https://dl.google.com/android/repository/platform-tools-latest-darwin.zip){ .md-button }
[Platform-Tools for Linux](https://dl.google.com/android/repository/platform-tools-latest-linux.zip){ .md-button }

By downloading, you agree to the [Android SDK license](https://developer.android.com/studio/terms). Package managers work too: `brew install android-platform-tools` on macOS, `sudo apt install adb` on Debian and Ubuntu.

## Intel Macs and older Linux

The macOS app is for Apple silicon, and the Linux app needs glibc 2.39 or newer. Use the [Python CLI](#python-cli) on other systems. To run a source checkout instead, use Git and Python 3.10 or newer.

```bash
git clone https://github.com/deba608/debloat-kit.git
cd debloat-kit
python3 -m debloat ui
```

The [Windows guide](windows.md) and [Android guide](android.md) cover the command line, and [Building the app](packaging.md) explains how the apps are made.
