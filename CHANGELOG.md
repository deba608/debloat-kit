# Changelog

All notable changes to Debloat Kit are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [2.3.0] - 2027-01-01

### Changed

- The phone app has a new layout. Tabs are in a bar at the bottom of the screen, titles are larger, and touch targets are at least 44 px. The tab bar and the action buttons float on translucent bars. They are solid when the phone's reduce transparency setting is on.
- Grey text, links and button colors in the browser page and the phone app now meet WCAG AA contrast in light and dark themes.

- Android builds can use a local, checksum-verified UAD-ng catalog. The release process stabilizes Python bytecode and asset ordering. A separate workflow verifies rebuilds and tests updates through Obtainium.

## [2.2.1] - 2027-01-01

### Added

- The [Python CLI on PyPI](https://pypi.org/project/debloat-kit/2.2.1/) is available with `pipx install debloat-kit`. Run `debloat ui` to open the browser interface.

- Windows users can install Debloat Kit from the [project Scoop bucket](https://github.com/deba608/scoop-bucket). Scoop verifies the release executable against the manifest checksum.

- **Undo** in History for Android apps that were turned off, hidden, muted or limited, in the browser page and the phone app. It works after the restart check is finished and returns the app to its original state.
- **Save choices** and **Load choices** on the Android review in the browser page. Files work with `debloat android plan --save` and `--from-file`. Loading only ticks apps.
- `debloat windows ads plan --check` exits with code 1 when a setting Debloat Kit turned off is back on, for use in Task Scheduler. It changes nothing.

### Changed

- The browser page starts in the system's light or dark theme and follows it when it changes. A theme picked with the button is remembered the next time the page opens.
- PowerShell and Bash completion offers file names after `--from-file`, `--save` and `--backup`.
- Winget results are read from its exit codes, so "already installed" and "not found" are recognized in every Windows language.
- Removal records and backups are written through to the disk before they replace the old file, so a power cut cannot leave an empty record.

### Fixed

- Android undo after **Remove more apps first** puts back the first state of an app that was changed in more than one round.
- Reloading the browser page, or opening the phone again, returns to a round that still needs its restart, check or undo. Before, that step was lost and Windows removals stayed blocked.
- A damaged `state.json` no longer stops the Windows and phone pages, `scan` and `plan`. History explains the problem, and changes are still refused.
- When Windows refuses to start PowerShell or winget, the app is recorded as failed and the run goes on, instead of stopping without an outcome.
- Applying Windows ad settings no longer reports a failure because of a setting you did not select that was changed outside Debloat Kit.
- An app update between the Android review and the confirmation no longer cancels the session.
- Selection files saved as UTF-8 with a byte order mark load in the CLI and the browser page.
- `debloat android pair` without a code asks for one with a clear message when it cannot prompt, instead of crashing.

## [2.2.0] - 2026-12-29

### Maintenance

- The UAD-ng updater now compares packages, ratings and dependencies before a reviewed pin change. Monthly checks flag candidates for review. Android builds include the upstream license and source revision.

### Added

- Release runs now produce winget and Scoop manifests for submission, and the release workflow has a PyPI job that stays off until a maintainer enables trusted publishing. The Android guide explains getting updates through Obtainium.
- Release files get GitHub build attestations, so anyone can check that a download was built by this project's release workflow (`gh attestation verify`, see the download guide). Publishing now stops if any build used different sources than the release tag.
- Apps that came back. When an app Debloat Kit removed is installed again, for example after a Windows feature update, `scan` and `plan` list it with its removal date. The Windows **Apps** page shows a note, leaves those apps unticked and offers **Tick these**.
- Windows ad settings can be limited to a range of Windows builds. A setting outside its range, or on a PC whose build cannot be read, is listed but never written, and restore still works after an upgrade. No setting has a limit yet; limits are added only after checking real Windows builds.
- Save and load your choices. `plan --save FILE` and `--from-file FILE` work for Windows and Android apps. Preview saved Windows settings with `windows ads plan --from-file FILE`. Both Windows pages and the CLI validate the whole file before loading. Protected IDs reject the file and missing eligible apps are skipped. A failed import keeps existing checkboxes intact.
- Windows **Block ads** notices settings that Windows turned back on after Debloat Kit turned them off, often after an update. The page and `debloat windows ads plan` list them, and Apply turns them off again while keeping the saved original for undo.
- 98 more Windows apps in the catalog (159 in all): OEM apps from HP, Dell, Lenovo, Acer, ASUS, MSI, LG and Samsung, promoted games and streaming apps, and more Microsoft apps such as Widgets, PC Manager, To Do, Journal, Photos and Snipping Tool. Most new entries are rated `advanced`. Windows Terminal, Xbox Identity Provider and Xbox TCUI are listed as `never`.

### Fixed

- Removal reviews explain reinstall options and data loss. Windows checks WinGet availability before offering automatic recovery. Android keeps the removal record if it cannot verify a reinstall for user 0.
- Guided Android runs now flag interrupted changes in History. History shows current app presence when available and keeps readable entries from partially damaged backups. Explicit restores reject malformed removal lists before installing anything.
- App removal runs started in the same second now keep separate backups, preserving interrupted runs in History.

## [2.1.4] - 2026-12-28

See the [release notes](https://github.com/deba608/debloat-kit/releases/tag/v2.1.4).

## [2.1.3] - 2026-12-28

### Changed

- The Windows app (`.exe`) shows the Debloat Kit logo as its icon.

## [2.1.2] - 2026-12-28

### Changed

- Clearer Android wording: **Continue with 1 app**, then **Remove 1 app?** with **Remove, keep data** or **Remove and delete data**. At the restart step, **Remove more apps first** and **Restart later**. Apps are removed when you confirm, not when you choose them.

## [2.1.1] - 2026-12-28

See the [release notes](https://github.com/deba608/debloat-kit/releases/tag/v2.1.1).

## [2.1.0] - 2026-12-28

### Added

- Android phone app for Android 11 and newer. Use Shizuku to review and remove apps, restore them from History, and manage Private DNS on the phone.
- After removing apps, the phone app asks before it restarts the phone. After the restart, confirm that everything works, or undo the round.
- Website: a **Download for Android** button, a phone app section on the home page, and a phone app guide with screenshots.

### Changed

- Website: the four downloads sit two by two, and the one for your own device comes first.

## [2.0.4] - 2026-12-28

### Added

- Devices page: when no phone is ready, **Connect your Android phone** guides you through installing ADB, turning on USB debugging and allowing the computer, with each step ticked off as it happens. The page checks every few seconds, so a phone that is plugged in or allowed shows up without a click.
- On macOS and Linux, the ADB step shows the package manager command (Homebrew, apt, dnf, pacman).
- Download page: an optional **ADB for Android phones** section with Google's Platform-Tools downloads for each system.
- README: a download table with direct links to the Windows, macOS and Linux apps and their checksums.

### Changed

- Clearer phone status on the Devices page: "Setup needed", "Not connected", "Waiting for you" or "Offline" instead of one "Setup required".

## [2.0.3] - 2026-12-28

### Added

- macOS app for Apple silicon (`DebloatKit-vX.Y.Z-macos-arm64`) in each release, built and self-tested on a GitHub macOS runner. It works with Android phones.

### Changed

- Download buttons on the homepage and Download page are now one per system, with a logo and one line of requirements. Only the visitor's own system is highlighted.
- Better page titles, descriptions and sharing tags for search engines and social sites.

## [2.0.2] - 2026-12-28

### Changed

- The website's Download page, the homepage and the README now offer the Linux app, with steps to check and start it.

### Fixed

- Linux app: the browser and `adb` no longer inherit the app's bundled library path, which could make them crash.

## [2.0.1] - 2026-12-28

### Added

- Linux x64 app in each release (`DebloatKit-vX.Y.Z-linux-x86_64`), built and self-tested by `tools/build.sh`. It works with Android phones and needs glibc 2.39 or newer.
- README install steps for Linux and macOS.

## [2.0.0] - 2026-12-28

### Added

- `tools/update_uad_pin.py` moves the pinned UAD-ng list to its newest commit after checking it.
- CI now runs a linter (ruff), both browser tests in Chrome, and a coverage report that fails below 85%.

### Changed

- README rewritten around the browser page, with screenshots of the Apps and Block ads pages and plainer wording.
- Release notes now start with this version's changes, list the downloads in a table, and give the PowerShell command to check the checksum.
- Python 3.10 or newer is now required for source installs (3.9 reached end of life in October 2025). The Windows executable is unaffected.

### Fixed

- Block ads on Windows: the result now says what happened ("Turned off 2 settings and turned 1 back on.") instead of always "Ad preferences applied."
- Android review: the UAD-ng list is downloaded from a pinned commit and checked against a SHA-256, so ratings only change when the pin is updated in a release.
- Windows: removals and the ad-settings backup are saved under Windows' MachineGuid instead of the PC name, so renaming the PC keeps them. Records saved under the current name are moved automatically.
- Android ads: no `--replace` is needed when the phone already uses the chosen DNS server, and interactive `apply` refuses a custom DNS before asking for confirmation.
- Android: removals, restore history and the Private DNS backup are now saved under the phone's hardware serial, so they are found whether the phone is connected by USB or Wi-Fi. Records saved under an earlier Wi-Fi name (mDNS or the current IP:port) are moved automatically; records saved under an old IP:port the phone no longer uses cannot be matched.

## [1.9.0] - 2026-12-27

### Added

- Block ads on Windows: each setting has its own checkbox, grouped under Start and Settings, Lock screen, Tips and setup, File Explorer and Privacy, with Select all and Clear per group. Untick a setting Debloat Kit turned off to put its original value back. The button counts your changes ("Apply 4 changes").
- `debloat windows ads apply --only ID` and `restore --only ID` change single settings from the command line.

### Changed

- Settings show plain states ("Showing", "Off by Debloat Kit", "Off already") instead of raw registry values.
- Refreshed browser page styling, including switches and form fields.

### Fixed

- Settings you chose to keep stay unticked after an apply, so a later Apply does not turn them off.
- The chosen theme is saved when the page uses view transitions.

## [1.8.1] - 2026-12-27

### Added

- Reversible `android ads` Private DNS and `windows ads` current-user preference
  commands, with plan/apply/restore, JSON output, and nested shell completions.
- Block ads browser page with explicit custom DNS replacement, per-setting
  results, and recovery after interrupted changes.

## [1.8.0] - 2026-12-26

### Added

- Android review: Select all on every group and subheading, including Probably yours. It follows the search and filters.
- Android report page shows what changed and what the phone refused, plus apps, turned-off apps, free storage and RAM before and after. The full text report stays one click away.
- Loading screens show a spinner, progress bar and placeholder rows. Pages ease in, and open panels reveal smoothly. All motion respects reduced-motion settings.

### Changed

- More options in the Android review uses plain choices instead of codes: what to do if the phone refuses a change, and whether to optimize all apps or speed up chosen ones.
- realme Community and realme Store are in the catalog as safe to remove, and maker apps that ship as updatable apps are no longer treated as yours. Paytm is listed as a personal app.

### Fixed

- Selecting Probably yours and Background limits together no longer fails with "Choose only one action". Removing an app covers its background limit, which is greyed out in the review.

## [1.7.0] - 2026-12-26

### Added

- Android review search and filters: find apps by name or package, and show All, Preinstalled, Downloaded or Selected apps with counts. Select all applies to the apps shown, and Kept for safety opens when a search matches inside it.

### Changed

- Android apps get readable names instead of package fragments, for example Android System Intelligence, OPPO Engineer Mode Camera and Bluetooth MIDI Service. Downloaded and already-off apps are tagged in words instead of symbols.

## [1.6.0] - 2026-12-26

### Added

- The Windows download is named after its release, for example `DebloatKit-v1.6.0.exe`, with a matching `.sha256` file.

- Android rounds can share one restart: at the restart step choose **Review more apps first** (`more` on the command line). Changes stay applied, the next review notes the waiting rounds, and one restart, health check, undo and report cover them all.

### Changed

- Android guide pages in the local UI are easier to scan: a one-line phone summary and short checklist replace the review's text header, apps use the same rows as the Windows list with per-group Select all and a live count, the confirm page lists apps and turns red when data deletion is ticked, the health check is a tick list, refused apps are checkboxes, and checkboxes have a consistent style.

## [1.5.2] - 2026-12-26

### Fixed

- Guided Android reviews no longer keep every app on ROMs whose `cmd role` lacks `get-role-holders` (seen on realme ColorOS 13): default apps are read from `dumpsys role` instead of the full preferred-activities dump. Apps listed in device policy only as suspension or disallowed candidates are no longer treated as protected.

## [1.5.1] - 2026-12-26

### Fixed

- A phone connected over Wi-Fi both by IP and by mDNS name is listed once even after the phone stops advertising, so `scan` and `plan` no longer stop with "Multiple devices connected".

## [1.5.0] - 2026-12-26

### Added

- Wireless debugging (Android 11+): `debloat android pair IP:PORT [CODE]` and `debloat android connect IP:PORT`, plus a **Connect wirelessly** form on the UI device screen. Wi-Fi phones are labelled in the device list. Phones with Wireless debugging on are found on the network, so `debloat android pair CODE` and `debloat android connect` need no address. A phone that adb reaches both by mDNS name and by IP is listed once.

## [1.4.0] - 2026-12-26

### Added

- Guided Android reviews with explicit approval, recovery scripts for individual rounds and device verification before rollback.

- Preview with `apply --dry-run` on either platform. Add `--json` for structured output.
- Filter Windows plans by category and generate PowerShell and Bash completion scripts.
- Android `plan` and `apply` now support `--profile minimal` for preinstalled ads and analytics and repeatable `--category` filters.
- Android sessions save CPU core clocks before and after and report the fastest core next to busy-app CPU use.
- On Android Go phones, Go apps such as Google Go and Files Go stay in "Probably yours".
- The Android review names apps allowed to show pop-ups that were kept on purpose.
- The browser Android review groups apps under plain headings such as "Ads and promos", and the report shows its before and after numbers as a table.

### Fixed

- Prevent unsupported console characters from interrupting CLI reviews on legacy Windows terminals.

## [1.3.1] - 2026-12-25

- Automate version updates, checks, Windows packaging and verified GitHub releases with a manual Release workflow.

## [1.3.0] - 2026-12-26

### Changed

- Refresh the browser interface with an illustrated device picker, grouped app lists, light and dark themes, and compact navigation on phones.

## [1.2.0] - 2026-12-26

### Added

- Add optional one-click Android Platform-Tools installation with license consent, archive verification and automatic device detection.

## [1.1.0] - 2026-12-26

### Added

- Choose a PC or Android phone in the browser. Identify phones by serial, save the Platform-Tools folder, and review removal and restore history per device.
- Build an unsigned, standalone Windows executable with an offline startup check and SHA-256 checksum. See [packaging](docs/packaging.md).

### Fixed

- Clear selections when restore options change and reject stale reviews before removal. Return to the device picker if a phone disconnects before review.

## [1.0.0] - 2026-12-25

### Added

- `debloat ui`: a local browser page for Windows to choose, review, remove and restore apps, with a history of past removals. Only this PC can reach it.

## [0.2.0] - 2026-12-25

### Added

- Branding: project logo in `assets/` - `logo.svg` (light), `logo-dark.svg` (dark), `logo-mark.svg` (icon), PNG exports (`logo.png`, `logo-dark.png`, `logo-mark.png`), a 1280×640 GitHub social preview (`social-preview.png`), and brand notes (`assets/README.md`).
- `plan` and `apply` show how each app can be restored: `automatic`, `manual`, or `uncertain`. JSON plans include it as `undo`.
- Data warning before removing Microsoft Sticky Notes.
- Backups list apps that were `not_attempted`.
- GitHub Actions tests on Windows and Linux.

### Changed

- The CLI runs on a new shared engine (`debloat/engine`), which the planned UI will also use. Output and file formats are unchanged.
- Only one `apply` or `restore` can run at a time.
- `apply` checks the selection again after you confirm. If an app has gone in the meantime, nothing is removed.
- Android apps that were not preinstalled are skipped unless named with `--only`.

### Fixed

- The `apply` command suggested by `plan` keeps `--device`, `--profile`, `--only`, and `--exclude`.
- A timeout on one app no longer stops `apply` or `restore`.
- After any failed removal, `apply` checks whether the app is really still there. If it cannot check, the failure says `status unknown`.
- `apply` and `restore` stop cleanly when the phone disconnects, and `apply` records its progress on Ctrl+C, even during a status check.
- Saving retries briefly when another program has the state or backup file open.
- A failed backup write no longer loses the record of an app that was just removed.
- Wireless devices whose serial contains spaces are recognized.
- The Android fallback uninstall keeps app data (`-k`).
- `restore` saves progress after each app and prints why an app could not be restored.

## [0.1.0] - 2026-12-25

First public release. One command-line tool and one workflow for **Android phones** and **Windows PCs**.

### Added

- **CLI** - `debloat` with platform subcommands:
  - `debloat android {doctor,scan,plan,apply,restore}`
  - `debloat windows {doctor,scan,plan,apply,restore}`
  - `--profile safe|advanced`, repeatable `--only` / `--exclude`, `--json` on `scan`/`plan`, `--yes` on `apply`, and `--device SERIAL` on Android.
  - Run from source with `python -m debloat`, or install the `debloat` script from the repository (`pipx install .` or `pip install --user .`).
- **Android support (no root)**
  - Removes packages for user 0 with `pm uninstall -k --user 0` (fallback: `cmd package uninstall --user 0`).
  - Restores with `cmd package install-existing --user 0` (fallback: `pm install-existing --user 0`).
  - Catalog with 68 packages: 32 `safe`, 25 `advanced`, 2 `unsafe`, 9 `never`, covering AOSP/Google, Samsung, Xiaomi, and common preloads from Meta, Microsoft, Google, Amazon, Netflix, Spotify, and LinkedIn.
  - OEM-scoped entries (`oems: ["samsung"]`, `["xiaomi"]`) and a hard-coded guard for core packages, providers, WebView, network stack, and vendor firmware prefixes.
- **Windows support (PowerShell + winget)**
  - Removes Store (Appx) apps for the current user with `Remove-AppxPackage`; no admin required.
  - Detects classic (Win32) apps via the uninstall registry keys and removes/restores them with `winget --id <id> --exact`.
  - Restores Store apps with `winget install --source msstore` when a Microsoft Store product ID is recorded, otherwise prints a Store search link.
  - Catalog with 61 apps: 53 Store (`appx`) + 8 classic (`win32`); 30 `safe`, 19 `advanced`, 12 `never`.
  - Verified classic winget IDs: `Dropbox.Dropbox`, `Spotify.Spotify`, `ExpressVPN.ExpressVPN`, `Mailbird.Mailbird`, `Webroot.SecureAnywhere`, `Corel.WinZip`, `Microsoft.OneDrive` (`advanced`), and `Opera.Opera` (`advanced`).
  - Microsoft Store product IDs recorded for 19 Store apps, including News, Weather, MSN Money, Feedback Hub, Xbox, Media Player, Movies & TV, Alarms & Clock, Sound Recorder, Camera, Sticky Notes, Clipchamp, Outlook for Windows, Power Automate, Spotify, Netflix, Prime Video, LinkedIn, and Facebook.
  - Hard-coded guard for Store, App Installer (winget), Store Purchase App, Windows Security, Search/shell hosts, Edge, account/UAC/lock-screen components, and runtime frameworks.
- **Shared safety and state**
  - Ratings gate (`safe` / `advanced` only) plus a hard-coded protected-package guard that wins even over `--only`.
  - Interactive `apply` confirmation (`Type 'apply' to continue`), with `--yes` for reviewed scripts.
  - Backup written before the first removal and updated after each app under `~/.debloat-kit/backups/` (`DEBLOAT_HOME` overrides the location).
  - Per-platform, per-device removal log in `~/.debloat-kit/state.json`; `restore --list`, `--all`, `--backup FILE`, and named restores.
- **Documentation**
  - [README](README.md) and the [guide hub](docs/guide.md).
  - [Android guide from zero](docs/android.md): ADB setup on Windows/macOS/Linux, drivers, wireless debugging, command walkthrough, manual commands, Shizuku + Canta, OEM/carrier notes, troubleshooting, FAQ, package reference.
  - [Windows guide from zero](docs/windows.md): PowerShell/winget checks, command walkthrough, manual commands, all-users deprovisioning, OEM trials (McAfee/Norton/Office), safe Settings cleanup, troubleshooting, FAQ, app reference.
- **Packaging and tests**
  - `pyproject.toml` with console script `debloat` and bundled catalog data; MIT license.
  - 56 `unittest` tests covering catalogs, planners, ADB parsing/wrappers, Windows host logic, state/backups, and both CLIs using fake ADB and fake Windows hosts.

### Known limitations

- Windows classic-app coverage is limited to winget IDs verified at release time; other OEM trials are documented for manual removal.
- Windows deprovisioning for all users (`--all-users`) is not automated; the Windows guide covers the manual elevated-PowerShell procedure.
- Matching is by package/app ID, so a catalog app installed by the user (for example Spotify or Netflix) can appear in a plan; review plans and use `--exclude`.
- Debloat Kit is not on PyPI; install it from the repository.

[Unreleased]: https://github.com/deba608/debloat-kit/compare/v2.3.0...HEAD
[2.3.0]: https://github.com/deba608/debloat-kit/compare/v2.2.1...v2.3.0
[2.2.1]: https://github.com/deba608/debloat-kit/compare/v2.2.0...v2.2.1
[2.2.0]: https://github.com/deba608/debloat-kit/compare/v2.1.4...v2.2.0
[2.1.4]: https://github.com/deba608/debloat-kit/compare/v2.1.3...v2.1.4
[2.1.3]: https://github.com/deba608/debloat-kit/compare/v2.1.2...v2.1.3
[2.1.2]: https://github.com/deba608/debloat-kit/compare/v2.1.1...v2.1.2
[2.1.1]: https://github.com/deba608/debloat-kit/compare/v2.1.0...v2.1.1
[2.1.0]: https://github.com/deba608/debloat-kit/compare/v2.0.4...v2.1.0
[2.0.4]: https://github.com/deba608/debloat-kit/compare/v2.0.3...v2.0.4
[2.0.3]: https://github.com/deba608/debloat-kit/compare/v2.0.2...v2.0.3
[2.0.2]: https://github.com/deba608/debloat-kit/compare/v2.0.1...v2.0.2
[2.0.1]: https://github.com/deba608/debloat-kit/compare/v2.0.0...v2.0.1
[2.0.0]: https://github.com/deba608/debloat-kit/compare/v1.9.0...v2.0.0
[1.9.0]: https://github.com/deba608/debloat-kit/compare/v1.8.1...v1.9.0
[1.8.1]: https://github.com/deba608/debloat-kit/compare/v1.8.0...v1.8.1
[1.8.0]: https://github.com/deba608/debloat-kit/compare/v1.7.0...v1.8.0
[1.7.0]: https://github.com/deba608/debloat-kit/compare/v1.6.0...v1.7.0
[1.6.0]: https://github.com/deba608/debloat-kit/compare/v1.5.2...v1.6.0
[1.5.2]: https://github.com/deba608/debloat-kit/compare/v1.5.1...v1.5.2
[1.5.1]: https://github.com/deba608/debloat-kit/compare/v1.5.0...v1.5.1
[1.5.0]: https://github.com/deba608/debloat-kit/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/deba608/debloat-kit/compare/v1.3.1...v1.4.0
[1.3.1]: https://github.com/deba608/debloat-kit/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/deba608/debloat-kit/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/deba608/debloat-kit/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/deba608/debloat-kit/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/deba608/debloat-kit/compare/v0.2.0...v1.0.0
[0.2.0]: https://github.com/deba608/debloat-kit/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/deba608/debloat-kit/releases/tag/v0.1.0
