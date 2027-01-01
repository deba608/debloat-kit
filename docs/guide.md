---
title: "How Debloat Kit Works: Ratings, Previews and Undo"
---

# How Debloat Kit works

Start with [downloads and setup](download.md) for the graphical app. Windows users can also [install with Scoop](download.md#install-with-scoop). For commands such as `debloat windows plan`, [install the Python CLI](download.md#python-cli).

| Platform | Guide | What it covers |
| --- | --- | --- |
| Android phone | [android.md](android.md) | ADB from zero, drivers, wireless debugging, `doctor/scan/plan/apply/restore`, manual commands, Shizuku + Canta, OEM notes, troubleshooting |
| Windows PC | [windows.md](windows.md) | PowerShell + winget checks, Store (Appx) and classic apps, `doctor/scan/plan/apply/restore`, manual commands, all-users removal, OEM trials, troubleshooting |
| Project overview | [../README.md](../README.md) | What the tool is, install, safety model, catalog format, roadmap |

---

## What Debloat Kit is

The browser interface and command line remove **preinstalled bloatware** from two kinds of devices using one workflow:

- **Android phones** over ADB - removed for user 0 only, no root. System apps can often be restored.
- **Windows PCs** - Microsoft Store (Appx) apps removed for your Windows user, classic (Win32) apps uninstalled with winget. Restore options depend on the app.

It is **catalog-driven**. The tool only acts on entries that have been reviewed, given a safety rating, and explained in plain language. It never runs arbitrary "optimization" scripts, never disables services, and never touches the system partition. The only registry values it changes are the 15 per-user ad settings you choose on **Block ads**, and each one can be restored.

---

## Requirements at a glance

| | Android | Windows |
| --- | --- | --- |
| Computer OS | Windows, macOS or Linux (anything with Python + ADB) | Windows 10 or 11 |
| Python for source installs | 3.10+ | 3.10+ |
| Extra tools | Android SDK Platform-Tools (`adb`) | PowerShell 5.1+ (built in); winget for classic apps and Store restores |
| Device access | USB cable (or wireless debugging on Android 11+) with USB debugging enabled | Local user account (admin only for classic app uninstallers that ask for it) |
| Root / admin | Not required | Not required for Store apps |

---

## Install and run

For the standalone Windows, macOS or Linux app, [verify and open it](download.md). From source, run `python -m debloat ui` in the repository. Choose **Use this PC** or [set up Android](android.md#android-in-the-browser). The address is local to this computer and expires when the server closes.

You can run the tool straight from a clone without installing it:

```bash
git clone https://github.com/deba608/debloat-kit.git
cd debloat-kit
python -m debloat --version
```

Or install the `debloat` command (recommended if you want to use it from any folder):

```bash
# Recommended: isolated install
pipx install .

# Or per-user install
python -m pip install --user .
debloat --version
```

Debloat Kit is not on PyPI yet - install it from the cloned folder. If `debloat` is not recognized after installing, use `python -m debloat` instead (or add your Python scripts folder to `PATH`).

On Windows, run these commands in **PowerShell**. On macOS/Linux, use your normal terminal.

---

## The five commands

Every platform has the same five subcommands:

| Command | Changes anything? | What it does |
| --- | --- | --- |
| `doctor` | No | Checks that the required tools are installed and the device/PC is reachable. Run this first. |
| `scan` | No | Lists installed packages/apps that match the catalog, sorted by rating. `--all` lists everything installed. `--json` for scripting. |
| `plan` | No | Shows exactly what `apply` would remove and what it would skip (and why). `--profile`, `--only`, `--exclude`, `--json`. |
| `apply` | **Yes** | Removes the planned packages/apps. Prints the list and asks you to type `apply` first. Writes a backup before removing anything. |
| `restore` | **Yes** | Reinstalls what was removed - all recorded removals, a backup file, or specific IDs. `--list` shows recorded removals without changing anything. |

Run them like this:

```bash
debloat android doctor
debloat android scan
debloat android plan --profile safe
debloat android apply
debloat android restore --all
```

```powershell
debloat windows doctor
debloat windows scan
debloat windows plan --profile safe
debloat windows apply
debloat windows restore --all
```

`debloat --help`, `debloat android --help`, `debloat windows --help`, and `debloat <platform> <command> --help` show all options.

---

## Preview and shell completion

Use `apply --dry-run` to run the same preview as `plan`. It never removes an app or asks for confirmation, even with `--yes`. Android still performs its read-only device survey and can save local session files. Use `--json` with `apply` only alongside `--dry-run`.

```text
debloat android apply --dry-run --profile minimal --json
debloat windows apply --dry-run --category news --category weather
debloat windows plan --category news --exclude Microsoft.BingNews
```

Repeat `--category` to include any of the named categories. The selection must also pass profile, protection, `--only` and `--exclude` checks. A misspelled category stops the command. Android's `minimal` profile restricts the review to eligible preinstalled, safe-rated apps in the ads category. Windows supports `safe` and `advanced`.

After installing the `debloat` command, load completion in the current shell. Only source scripts from a trusted installation.

**PowerShell**

```powershell
debloat completion powershell | Out-String | Invoke-Expression
```

**Bash**

```bash
source <(debloat completion bash)
```

Press Tab after `debloat windows plan --category ` or `debloat android plan --profile `. App IDs come from the bundled catalogs. After `--from-file`, `--save` or `--backup`, Tab offers file names. Completion never scans a device. To load it at startup, add the matching line to your PowerShell profile or `~/.bashrc`.

## Ratings

Every catalog entry has one of four ratings:

| Rating | Meaning | Removed by `--profile safe`? | Removed by `--profile advanced`? |
| --- | --- | --- | --- |
| `safe` | Clearly optional bloatware. The OS and its core features do not depend on it. | Yes | Yes |
| `advanced` | Optional feature some people use (Xbox app, Phone Link, Bixby, Game Launcher, Media Player...). | No | Yes |
| `unsafe` | Removing it breaks common features or tied services. | No | No |
| `never` | Core OS, security, shell or framework component. Listed only for reference. | No | No |

> **`safe` means "safe for the OS", not "you won't miss it".**
> A `safe`-rated app might still be one you use every day. That is why `plan` shows the full list before anything changes, and why `--exclude` exists.

### Profiles

- `--profile safe` (default) - only `safe` entries.
- `--profile advanced` - `safe` + `advanced` entries.

There is no `unsafe` profile. Entries rated `unsafe` or `never` can never be planned or applied.

### Narrowing a plan

```bash
# Only one or two packages, by catalog ID (repeatable)
debloat android plan --profile advanced --only com.samsung.android.game.gamehome
debloat windows plan --only Microsoft.BingNews --only Microsoft.ZuneMusic

# Keep something out of an otherwise safe plan (repeatable)
debloat android plan --profile safe --exclude com.google.android.youtube
debloat windows plan --profile safe --exclude Microsoft.GetHelp

# Apply exactly the same filters you previewed
debloat windows apply --profile safe --exclude Microsoft.GetHelp
```

Rules:

- `--only` must reference IDs from the catalog; unknown IDs are an error. On Windows, IDs are case-insensitive. On Android, package names are case-sensitive.
- `--only` narrows the plan; it **does not upgrade a rating**. An `advanced` app still needs `--profile advanced`.
- `--exclude` always wins.
- On Android, apps that did not come with the phone are skipped unless you name them with `--only`. On Windows, apps you installed yourself can appear in a plan, so `--exclude` the ones you want to keep.
- `plan` and `apply` use the same filters, so copy the flags you previewed.
- `--json` works on `scan` and `plan` and prints machine-readable JSON (`platform`, `device`, plus `packages`/`apps` or `planned`/`skipped`).

---

## Can I get an app back?

`plan` and `apply` show an `Undo` line for each app they would remove:

| Undo line | JSON `undo` | Meaning |
| --- | --- | --- |
| `automatic restore available` | `automatic` | `restore` has a way to reinstall it. On Windows this needs winget. |
| `manual reinstall from the Microsoft Store` | `manual` | The Store ID or WinGet is missing. Use the Store search link. Classic programs require WinGet. |
| `may not be restorable` | `uncertain` | An Android app that did not come with the phone. |

A `Warning` line means removing the app can delete data stored on the PC, such as notes in Sticky Notes. Reinstalling does not bring that data back.

---

## Two layers of safety

1. **Rating gate** - only `safe` (default) or `safe` + `advanced` can ever be planned.
2. **Hard-coded guard** - a list of core packages/prefixes (see the [Android](android.md) and [Windows](windows.md) guides) that is refused even if a catalog entry were wrong or someone passed `--only`.

On top of that, every `apply` run:

1. Computes the plan from what is **actually installed right now** (so an app you already removed or never had is ignored).
2. Prints the planned list and asks you to type `apply` (Windows supports `--yes` for reviewed scripts. Android requires interactive approval).
3. Writes a backup file **before** the first removal, then updates it after each app, and records each success in `state.json`.
   - One failed app does not stop the run. `status unknown` means the tool could not check whether the app is gone; run `scan` to find out.
   - If the phone disconnects or you press Ctrl+C, the apps it did not reach are saved in the backup as `not_attempted`.
4. Never removes an app the catalog does not know about.

---

## Backups and state

Everything is stored under `~/.debloat-kit/` (`%USERPROFILE%\.debloat-kit\` on Windows), unless you set the `DEBLOAT_HOME` environment variable:

```
~/.debloat-kit/
  state.json                              # removals recorded per platform + device
  backups/
    backup-android-<serial>-<time>.json   # plan, removed, failed, not attempted
    backup-windows-<machine>-<time>.json
```

- Removals are recorded per device, so an Android phone and a Windows PC never mix, even if they share a name.
- `restore --list` shows what is recorded as removed for this device.
- `restore --all` attempts to reinstall recorded removals for this device.
- `restore --backup FILE` attempts to reinstall whatever the backup file lists as removed (useful on a new PC or after clearing state).
- `restore <ID> [<ID> ...]` reinstalls specific IDs, even ones not in the catalog (Android only; Windows requires catalog IDs).
- After a successful restore the entry is removed from the device's recorded-removals list.

Keep the `backups/` folder until you are happy with the result. Keep these JSON records private. They contain identifiers and outcomes. They cannot restore deleted data or supply an installer. Clearing the phone app’s storage or uninstalling it removes its local History.

---

## Reduce ads and suggestions

Choose **Block ads** after selecting your device, or run `debloat android ads plan`
or `debloat windows ads plan`. On Windows, tick the settings to turn off, or use
`--only ID` on the command line. Review before Apply; use Undo or `ads restore` to
restore saved settings. Read the platform limits and recovery instructions:
[Android Private DNS](android.md#ad-blocking) · [Windows preferences](windows.md#ad-blocking).

---

## What Debloat Kit will not do

- No root, no custom ROMs, no flashing, no Magisk modules, no deleting from `/system`.
- No machine-wide registry or policy edits (only the per-user ad settings you choose), and no disabling Windows services, scheduled tasks, telemetry policies, Defender, Windows Update, Edge or the Microsoft Store.
- No "one-click optimizer", no unattended removal of apps outside the catalog, no telemetry uploads.
- No all-users Windows removal from the CLI - the [Windows guide](windows.md#removing-an-app-for-all-users-and-new-accounts-optional) shows the manual PowerShell commands, with an admin warning.
- No macOS/Linux/iOS debloating.

If you need deeper changes, the platform guides explain the manual options and what they risk. Check the recovery route before confirming.

---

## Which profile should I start with?

1. Run `doctor`, then `scan`.
2. Run `plan --profile safe` and read every line.
3. Exclude anything you want to keep, then run `apply` with the same flags.
4. Reboot and use the device normally for a day or two.
5. Only then consider `--profile advanced`, and only for the specific apps you looked up in the catalog and decided you do not need. Preview with `--only` first.

If anything stops working, run `restore --all` (or `restore <ID>`), reboot, and report what happened.

---

## Getting help and reporting issues

Open an issue at <https://github.com/deba608/debloat-kit/issues> and include:

- Platform and version (`debloat --version`; for Android: phone model, Android version, OEM build; for Windows: `winver` output).
- The command you ran.
- For `plan`: the `--json` output (it contains IDs and ratings, no personal data).
- For failures: the printed error message, and whether `restore` worked.

Please never paste serial numbers, account names, or full `state.json` contents unless you have checked them for personal information.

To add catalog entries or code, see [CONTRIBUTING.md](../CONTRIBUTING.md). Report security problems privately as described in [SECURITY.md](../SECURITY.md).

---

Next: **[Android guide](android.md)** · **[Windows guide](windows.md)**

