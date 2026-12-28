---
title: Download Debloat Kit for Windows and Linux
---

# Download

Debloat Kit is one file for Windows or Linux. Python is included and nothing is installed: start it and a page opens in your browser, where you choose this PC or a connected Android phone.

## Windows

[Download DebloatKit-v{{ version }}.exe](https://github.com/deba608/debloat-kit/releases/download/v{{ version }}/DebloatKit-v{{ version }}.exe){ .md-button .md-button--primary }
[Checksum file](https://github.com/deba608/debloat-kit/releases/download/v{{ version }}/DebloatKit-v{{ version }}.exe.sha256){ .md-button }

Version {{ version }} · Windows 10 and 11, x64 · [All releases and release notes](https://github.com/deba608/debloat-kit/releases)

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

## Linux

On Linux, Debloat Kit works with Android phones. Removing Windows apps and blocking Windows ads need Windows.

[Download DebloatKit-v{{ version }}-linux-x86_64](https://github.com/deba608/debloat-kit/releases/download/v{{ version }}/DebloatKit-v{{ version }}-linux-x86_64){ .md-button .md-button--primary }
[Checksum file](https://github.com/deba608/debloat-kit/releases/download/v{{ version }}/DebloatKit-v{{ version }}-linux-x86_64.sha256){ .md-button }

Version {{ version }} · x64 Linux with glibc 2.39 or newer: Ubuntu 24.04, Debian 13, Fedora 40 or later

In a terminal, in your Downloads folder, check the file and start it:

```bash
sha256sum -c DebloatKit-v{{ version }}-linux-x86_64.sha256
chmod +x DebloatKit-v{{ version }}-linux-x86_64
./DebloatKit-v{{ version }}-linux-x86_64
```

If `sha256sum` prints anything other than **OK**, delete the file and download it again. Run the app as your normal user, not with `sudo`. A page opens in your browser; messages and errors appear in the terminal.

Connect the phone and follow the [Android guide](android.md). If ADB is missing, the page can download Google's Platform-Tools for you. If `adb devices` says `no permissions`, install your distribution's USB rules (`android-sdk-platform-tools-common` on Debian and Ubuntu, `android-udev` on Arch), then unplug and replug the phone.

## Other ways to run it

On macOS, older Linux, or Windows without the executable, run it from source with Python 3.10 or newer:

```bash
git clone https://github.com/deba608/debloat-kit.git
cd debloat-kit
python -m debloat ui
```

The [Windows guide](windows.md) and [Android guide](android.md) cover the command line, and [Building the app](packaging.md) explains how the apps are made.
