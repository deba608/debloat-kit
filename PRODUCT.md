# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

The app's browser page is vanilla HTML, CSS and JavaScript served by Python. The public website is built with MkDocs and the Material theme (static site generator, chosen by the user), published to GitHub Pages by GitHub Actions.

## Users

Everyday people with an Android phone or a Windows PC full of preinstalled apps and built-in ads, who are not comfortable with the command line. Power users who know ADB and PowerShell are a second audience and use the CLI.

## Product Purpose

Debloat Kit removes preinstalled bloatware and turns off built-in ads on Android phones and Windows PCs, without root or admin rights. It shows each change and its recovery options before confirmation, then saves a recovery record before applying it.

## Positioning

Only reviewed apps with a rating and reason can be removed. Core packages stay protected. Reinstalling an app may require a download. Debloat Kit cannot recover deleted app data. One tool and one browser page cover both a phone and the PC.

## Operating Context

The Windows, macOS and Linux apps open a local browser page (Devices, Apps, History, Block ads). On macOS and Linux they work with Android phones only. Android phones connect over USB or Wireless debugging through ADB. The same actions exist as `debloat` commands with plan, apply and restore.

## Capabilities and Constraints

- Android: user 0 removal keeps data by default. Deleting data requires explicit consent each round. System apps can use `install-existing` while the package remains available; ad blocking through Private DNS (Android 9+).
- Windows: Store apps through `Remove-AppxPackage`, classic apps through winget; 15 per-user ad and suggestion settings under HKCU.
- Never: root, system partition changes, services, Defender, Windows Update, machine-wide registry or policy changes.
- The Android APK is signed. The Windows and macOS downloads are unsigned. Windows may show SmartScreen warnings.
- Distribution includes GitHub Releases, the Windows [Scoop bucket](https://github.com/deba608/scoop-bucket) and Android updates via Obtainium. WinGet is under review. Install the Python CLI from [PyPI](https://pypi.org/project/debloat-kit/) with `pipx install debloat-kit`.

## Brand Commitments

- Name: Debloat Kit. Logo files in `assets/` (`logo.svg`, `logo-dark.svg`, `logo-mark.svg`, `social-preview.png`).
- The website uses the same theme as the app: the macOS-style tokens in `debloat/ui/static/app.css` (canvas `#f5f5f7`, ink `#1d1d1f`, accent `#007aff`, green `#34c759`, system font, 10px radius, soft hairline shadows), light and dark.
- Voice: plain, calm, exact; says what changes and how to undo it. No hype, no "optimizer" promises.

## Evidence on Hand

- Screenshots: `assets/screenshot-apps.png` (real Windows 11 PC), `assets/screenshot-block-ads.png` (fake demo device).
- Catalog counts in `debloat/data/*.json`; releases and checksums on GitHub.
- No testimonials, user counts, press or benchmarks exist. Do not invent them.

## Product Principles

1. Nothing changes until the person confirms what will change.
2. Show recovery limits before approval. Record original settings and app identities. Verify outcomes and keep unresolved records.
3. Only known, reviewed apps are touched.
4. Say plainly what Debloat Kit cannot do.

## Accessibility & Inclusion

Plain language for non-technical readers; light and dark themes following the system setting; keyboard-usable controls.
