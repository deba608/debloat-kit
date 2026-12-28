---
title: Download Debloat Kit for Windows
---

# Download

Debloat Kit for Windows is one file. Python is included and nothing is installed: double-click it and a page opens in your browser, where you choose this PC or a connected Android phone.

[Download DebloatKit-v{{ version }}.exe](https://github.com/deba608/debloat-kit/releases/download/v{{ version }}/DebloatKit-v{{ version }}.exe){ .md-button .md-button--primary }
[Checksum file](https://github.com/deba608/debloat-kit/releases/download/v{{ version }}/DebloatKit-v{{ version }}.exe.sha256){ .md-button }

Version {{ version }} · Windows 10 and 11, x64 · [All releases and release notes](https://github.com/deba608/debloat-kit/releases)

## 1. Check the download

The checksum proves the file is exactly the one GitHub Actions built. In PowerShell, in your Downloads folder, run:

```powershell
$expected = ((Get-Content .\DebloatKit-v{{ version }}.exe.sha256 -Raw) -split '\s+')[0]
$actual = (Get-FileHash .\DebloatKit-v{{ version }}.exe -Algorithm SHA256).Hash
if ($actual -ne $expected) { throw "Checksum mismatch. Do not run this file." } else { "Checksum OK" }
```

If it says anything other than **Checksum OK**, delete the file and download it again.

## 2. Open it

Double-click the file. Debloat Kit is not code-signed yet, so Windows SmartScreen may say it "protected your PC". Choose **More info**, then **Run anyway**, only if the checksum matched.

Run it as your normal user. It does not need administrator rights.

## 3. Choose a device

- **Use this PC** to remove preinstalled Windows apps or turn off built-in ads.
- **Android phone**: turn on USB debugging, connect the phone, and follow the [Android guide](android.md). If ADB is missing, the page can download Google's Platform-Tools for you after you accept the license.

Debloat Kit closes itself about two minutes after you close the page.

## Other ways to run it

On macOS, Linux, or Windows without the executable, run it from source with Python 3.10 or newer:

```bash
git clone https://github.com/deba608/debloat-kit.git
cd debloat-kit
python -m debloat ui
```

The [Windows guide](windows.md) and [Android guide](android.md) cover the command line, and [Building the app](packaging.md) explains how the executable is made.
