---
title: "Remove Windows 10 & 11 Bloatware and Built-in Ads"
---

# Remove Windows 10 and 11 bloatware and ads

This guide takes you from a stock Windows 10 or 11 PC to a cleaner PC with fewer preinstalled apps - using **Debloat Kit** for catalog apps, and showing you the manual options for everything else. Reversible current-user ad settings, no "optimizer" scripts, no disabled services, no broken updates.

For the browser interface, [download the Windows executable](download.md#check-and-open-on-windows) or [install with Scoop](download.md#install-with-scoop). The `debloatkit` command opens that interface. The `debloat` commands below use the [Python CLI](download.md#python-cli).

If you only read one section, read [Safety rules](#safety-rules) and [The five commands in order](#the-five-commands-in-order).

**Contents**

1. [What this does (and how undo works)](#what-this-does-and-how-undo-works)
2. [Safety rules](#safety-rules)
3. [What you need](#what-you-need)
4. [Step 1 - Check Python, PowerShell, and winget](#step-1---check-python-powershell-and-winget)
5. [Step 2 - Install Debloat Kit](#step-2---install-debloat-kit)
6. [The easy way: the browser UI](#the-easy-way-the-browser-ui)
7. [The five commands in order](#the-five-commands-in-order)
8. [Restoring apps](#5-restore---undo)
9. [Profiles, `--only`, and `--exclude`](#profiles---only-and---exclude)
10. [Doing it manually (without Debloat Kit)](#doing-it-manually-without-debloat-kit)
11. [Removing an app for all users and new accounts (optional)](#removing-an-app-for-all-users-and-new-accounts-optional)
12. [OEM trials: McAfee, Norton, Office, and friends](#oem-trials-mcafee-norton-office-and-friends)
13. [Deeper cleanup: what is safe and what to avoid](#deeper-cleanup-what-is-safe-and-what-to-avoid)
14. [Troubleshooting](#troubleshooting)
15. [FAQ](#faq)
16. [App reference](#app-reference)
17. [Ad blocking](#ad-blocking)

---

## What this does (and how undo works)

Removal can erase local data. Save important files separately. History records which apps changed and cannot recover deleted files. A Store link opens a manual reinstall page. Check Installed apps to confirm installation.

| Kind | Examples | Removed with | Scope | Undo by the tool |
| --- | --- | --- | --- | --- |
| **Store app** (`appx`) | Microsoft News, MSN Weather, Xbox, Phone Link, Solitaire, Clipchamp, Spotify (Store) | PowerShell `Remove-AppxPackage` | **Your Windows user only.** Other accounts keep the app. No admin needed. | `winget install --source msstore --id <Store product ID>` when both WinGet and the ID are available. Otherwise use a Microsoft Store search link |
| **Classic app** (`win32`) | Dropbox, Spotify (desktop), ExpressVPN, Mailbird, Webroot SecureAnywhere, WinZip, Microsoft OneDrive, Opera | `winget uninstall --id <id> --exact --source winget` | The program on this PC (may show a UAC prompt or the vendor's uninstaller) | `winget install --id <id> --exact --source winget` |

Store apps are found with `Get-AppxPackage` (fast, no admin) and matched by exact package name. Classic apps are found by reading the standard Windows uninstall registry keys and matching the program's display name against the catalog's `match` tokens.

**What Debloat Kit does not touch:** Microsoft Store, App Installer/winget, Windows Security, Windows Search, Start menu / shell hosts, Edge, UAC/account sign-in infrastructure, the lock screen, or runtime frameworks (`VCLibs`, `UI.Xaml`, `.NET Native`, `WindowsAppRuntime`). It does not make machine-wide registry or policy changes, disable services or scheduled tasks, change telemetry settings, or touch Windows Update or Defender. The only registry values it changes are the per-user ad settings you choose under [Ad blocking](#ad-blocking).

**Same caveat as Android:** the tool matches by app ID. If **you** installed a catalog app yourself (for example Spotify or Netflix from the Store), it will still match. Always read `plan` and use `--exclude` for apps you chose to install.

---

## Safety rules

1. **Preview first.** `doctor`, `scan`, and `plan` change nothing. Run `plan --profile safe`, read every line, then `apply` with the same flags.
2. **Remove a few apps at a time** and use the PC normally in between. That way you know what caused any problem.
3. **Exclude apps you installed yourself or use daily** (Spotify, Dropbox, Phone Link, Xbox Game Bar if you use Win+G, Camera, Media Player, etc.).
4. **Do not debloat a company-managed PC** (Intune, group policy, MDM) without IT approval. Management policies may simply reinstall apps or restrict what you can remove.
5. **Keep one working browser, a PDF reader, your OEM's update tool, and your audio/network drivers.** Debloat Kit does not remove drivers or Edge, but manual removal can.
6. **Keep your own backup** of important files before doing any system maintenance, even though this tool only removes apps.
7. **No admin is required for Store apps.** If a classic app installer shows a UAC prompt, read it before approving.
8. **Review first.** Always run `plan` first; when in doubt, paste the `plan --json` output into an issue before applying.
9. **Never run "debloat" batch/PowerShell scripts from random sites** that disable Defender, Windows Update, telemetry services, or edit the registry. Those changes are hard to reverse and frequently break updates. Debloat Kit deliberately does not do them.

---

## What you need

- Windows 10 or Windows 11 (x64, ARM64, whatever you have).
- **Python 3.10 or newer** - `python --version` in PowerShell.
- **Windows PowerShell 5.1** (built into Windows) or PowerShell 7 (`pwsh`).
- **winget** (App Installer from the Microsoft Store) - required to uninstall classic apps and to restore Store apps automatically. Store apps can still be removed for your user without winget, and `doctor` will warn you.
- An internet connection for `pipx`/`pip` (only if you install the command) and for winget operations.
- 10-15 minutes.

---

## Step 1 - Check Python, PowerShell, and winget

Open **PowerShell** from the Start menu (no need to run as administrator) and run:

```powershell
python --version
winget --version
$PSVersionTable.PSVersion
```

Expected:

- `Python 3.10` or higher. If the `python` command opens the Microsoft Store or says it's not found, install Python from <https://www.python.org/downloads/windows/> and **tick "Add python.exe to PATH"** during setup, then open a new PowerShell window. Alternatively `py --version` often works if the Python Launcher is installed.
- `winget` version like `v1.30.x`. If it is not found, open the **Microsoft Store**, search for **App Installer**, install or update it, then open a new PowerShell window and try again. On recent Windows 10/11, winget may also be available via the Store "App Installer" app only.
- PowerShell version `5.1.x` or `7.x`.

You do **not** need to change your PowerShell execution policy. Debloat Kit runs individual PowerShell commands with `-ExecutionPolicy Bypass` for that command only, and the `debloat` command itself is an ordinary console program.

> If your organization blocks PowerShell or winget through policy, `debloat windows doctor` will report failures. On a managed PC, talk to IT instead of fighting the policy.

---

## Step 2 - Install Debloat Kit

In PowerShell:

```powershell
git clone https://github.com/deba608/debloat-kit.git
cd debloat-kit

# Use without installing:
python -m debloat --version

# Or install the `debloat` command:
pipx install .
# or: python -m pip install --user .
debloat --version
```

You should see `debloat 0.1.0`.

- If you used `pipx` and `debloat` is not recognized, run `pipx ensurepath`, close and reopen PowerShell.
- If `pip` says scripts are not on `PATH`, close and reopen PowerShell, or just use `python -m debloat` from the `debloat-kit` folder.
- Debloat Kit is not on PyPI yet; install it from the cloned repository.

---

## The easy way: the browser UI

```powershell
debloat ui
```

Alternatively, [verify and open the unsigned Windows build](packaging.md) without installing Python. Choose **Use this PC** on the Devices page.

1. **Choose:** safe Store apps start selected. Optional and classic apps do not. Protected apps cannot be selected.
2. **Review:** check the exact list. Apps that hold your data and apps that cannot be restored automatically are listed separately.
3. **Remove:** you can stop after the current app. Reloading the page does not interrupt a removal.
4. **History:** bring apps back, one at a time or all together.

Only this PC can reach the page, and the address works once. Debloat Kit closes by itself about two minutes after you close the page, but never during a removal. Use `debloat ui --no-browser` to print the address instead of opening a browser.

The commands below do the same work from the terminal.

---

## The five commands in order

Examples use `debloat`. If you did not install the command, replace `debloat` with `python -m debloat` while inside the `debloat-kit` folder.

### 1. `doctor` - check the setup

```powershell
debloat windows doctor
```

Example output on a healthy PC:

```text
Debloat Kit 0.1.0 - Windows
[ OK ] PowerShell: C:\Windows\System32\WindowsPowerShell\v1.0\powershell.EXE (version 5.1.26100.10248)
[ OK ] winget: C:\Users\you\AppData\Local\Microsoft\WindowsApps\winget.EXE (version v1.30.320)
[ OK ] Computer: DESKTOP-ABC123 (Windows 11)
[ OK ] Catalog apps detected on this PC: 21
       Run 'debloat windows scan' to list them, then 'debloat windows plan --profile safe'.
```

- `[ OK ]` means that check passed.
- `[WARN] winget was not found...` means Store apps can still be removed, but classic apps cannot be uninstalled or restored automatically. Install/update **App Installer** to fix it.
- `[FAIL]` means something required is missing (running on non-Windows, or PowerShell not found).
- `doctor` exits with code 1 only if a required check fails; a winget warning alone does not fail the command.
- If you run `debloat windows ...` on macOS or Linux, it stops with a clear message telling you to run it on the Windows PC. (`debloat android ...` works on any OS with ADB and Python.)

### 2. `scan` - see what matches the catalog

```powershell
debloat windows scan
```

```text
Computer: DESKTOP-ABC123 (Windows 11)
Catalog matches installed: 21 (117 Store packages, 102 classic programs scanned)

KIND   RATING     ID                                           NAME
appx   safe       Microsoft.GetHelp                            Get Help
appx   safe       Microsoft.WindowsFeedbackHub                 Feedback Hub
appx   advanced   Microsoft.GamingApp                          Xbox
appx   advanced   Microsoft.YourPhone                          Phone Link
appx   advanced   Microsoft.ZuneMusic                          Media Player
appx   never      Microsoft.AAD.BrokerPlugin                   Microsoft Account Control
...
```

- By default only apps that are both **installed** and **in the catalog** are listed, sorted `safe` > `advanced` > `unsafe` > `never`.
- `KIND` is `appx` (Store app) or `win32` (classic program).
- `--all` lists **every installed Store (Appx) package**, including ones not in the catalog (shown as rating `unknown`), plus any catalog classic apps that were found. Classic programs outside the catalog are not listed, because there is no complete "installed programs" API without extra tools.
- `--json` prints the same data as JSON, including the PC name, OS, user, and app versions.

What `scan` checks:

- Store packages with `Get-AppxPackage` (current user).
- Classic programs by reading the uninstall registry keys under HKLM (64-bit and 32-bit) and HKCU, then matching display names against the eight classic catalog entries (Dropbox, Spotify, ExpressVPN, Mailbird, Webroot SecureAnywhere, WinZip, Microsoft OneDrive, Opera).

### 3. `plan` - preview exactly what would be removed

```powershell
debloat windows plan --profile safe
```

```text
Computer: DESKTOP-ABC123 (Windows 11)
Profile: safe

Will remove (2):
  [safe] Microsoft.GetHelp [Store] - Get Help
         Support app; optional.
         Undo: manual reinstall from the Microsoft Store
  [safe] Microsoft.WindowsFeedbackHub [Store] - Feedback Hub
         Feedback and diagnostics app; optional. Reinstall from the Microsoft Store if needed.
         Undo: automatic restore available

Won't remove (19):
  [advanced] Microsoft.YourPhone [Store] - Phone Link: advanced rating - use --profile advanced
  [advanced] Microsoft.GamingApp [Store] - Xbox: advanced rating - use --profile advanced
  ...
  [never] Microsoft.AAD.BrokerPlugin [Store] - Microsoft Account Control: protected core app
  ...

Plan: 2 to remove, 19 skipped. Nothing has been changed.
Review the list, then run: debloat windows apply
```

`plan` is **read-only**. It re-inventories installed apps every time, so it reflects the PC right now.

The `Undo` line shows whether `restore` can reinstall the app or you will need the Microsoft Store. A `Warning` line means removing the app can delete data stored on this PC, such as Sticky Notes. Reinstalling does not bring that data back.

- Want to keep something? Add `--exclude <APP_ID>` (repeatable).
- Want only specific apps? Add `--only <APP_ID>` (repeatable).
- Machine-readable? Add `--json`.

### 4. `apply` - do it

Use **the same flags** you previewed:

```powershell
debloat windows apply --profile safe
```

Debloat Kit prints the planned list again and asks:

```text
Type 'apply' to continue:
```

Type `apply` and press Enter. Anything else aborts without changing the PC.

Then, for each app:

```text
[removed] Microsoft.GetHelp (Get Help, Store)
[removed] Microsoft.WindowsFeedbackHub (Feedback Hub, Store)
```

How removals happen:

- **Store apps** - removed for the current user with `Remove-AppxPackage`. No admin prompt. The catalog ID is matched exactly against `Get-AppxPackage`.
- **Classic apps** - uninstalled with `winget uninstall --id <id> --exact --source winget --disable-interactivity --accept-source-agreements`. Windows may show a **UAC** prompt or the vendor's uninstaller window; follow it. If winget cannot find the app installed (for example it was installed outside winget or is already gone), the line is marked `[failed]`.

Before the first removal, Debloat Kit writes a backup to `%USERPROFILE%\.debloat-kit\backups\backup-windows-<YourPCName>-<YYYYMMDDTHHMMSS>.json` (for example `backup-windows-DESKTOP-ABC123-20261225T101500.json`) and updates it after every app. Successful removals are also recorded in `%USERPROFILE%\.debloat-kit\state.json` under this PC's name.

If an app fails, it is printed as `[failed]  <ID>: <message>`, saved in the backup's `failed` list, and the command finishes with exit code 1. Apps after it are still processed. If you press Ctrl+C, the remaining apps are saved in the backup's `not_attempted` list. A failure marked `status unknown` means the app could not be checked afterwards; run `scan` to see whether it is still there.

After `apply`:

1. **Sign out and back in** (or reboot) if a Start menu entry or Store app still looks cached.
2. Open Settings > Apps > Installed apps and Start menu search to confirm things look normal.
3. Use the PC normally for a day or two before removing more.
4. If you are happy and want more, run `plan --profile advanced` and use `--only` / `--exclude` to choose carefully.

> Use `--yes` only in scripts where you have already reviewed the exact plan (`plan` or `--json`). It skips the typing prompt but not the backup.

### 5. `restore` - undo

If a run stopped unexpectedly, open **History** and compare **Outcome unknown** entries with Settings > Apps > Installed apps. Check the app before reinstalling it. A missing entry in a damaged backup cannot prove that the app was removed. Keep the original file and use a readable record in History or another backup. History automatically lists only this PC’s records. An explicitly selected Windows backup can come from another PC, so review its app list first.

```powershell
# What has Debloat Kit removed on this PC?
debloat windows restore --list

# Reinstall everything recorded as removed on this PC
debloat windows restore --all

# Reinstall specific apps (catalog IDs, case-insensitive)
debloat windows restore microsoft.zunemusic Microsoft.GetHelp

# Reinstall from a backup file (new PC, renamed PC, or cleared state)
debloat windows restore --backup "$env:USERPROFILE\.debloat-kit\backups\backup-windows-DESKTOP-ABC123-20261225T101500.json"
```

How restore works:

- **Store apps** - if the catalog has a Microsoft Store product ID for the app, restore runs `winget install --id <Store product ID> --source msstore --exact --accept-package-agreements --accept-source-agreements --disable-interactivity`. No admin needed. If winget is missing, the install fails, or the app has no recorded Store ID, the line is printed as `[manual]` with a Microsoft Store search link and the reason, and the command exits with code 1. The app stays in the recorded-removals list until you install it manually; after installing it, run `restore --all` again and it will be marked `[already installed]` and cleared from the list.
- **Classic apps** - restore runs `winget install --id <id> --exact --source winget --accept-package-agreements --accept-source-agreements --disable-interactivity`. If that fails, it prints a `[manual]` line with the vendor/winget fallback and exits with code 1.
- Apps that are already installed are shown as `[already installed]` and cleared from the recorded-removals list.
- `restore --all` and `restore --backup FILE` only reinstall what is recorded; they never remove anything.
- `restore <APP_ID>` only accepts catalog IDs. `--backup` reads the `removed` list from a backup file, and rejects backups made by the Android side.

State is stored per computer name (`platform.node()`). If you rename the PC, `restore --all` will not find the old records - use `restore --backup` with the file from `%USERPROFILE%\.debloat-kit\backups\`. The backup file also lets you restore on a replacement PC.

---

## Profiles, `--only`, and `--exclude`

| Profile | What it selects |
| --- | --- |
| `--profile safe` (default) | Only apps rated `safe`. |
| `--profile advanced` | Apps rated `safe` and `advanced`. |

Apps rated `unsafe` or `never` are never selected. On top of that, a hard-coded guard refuses core apps and frameworks even if a catalog entry were wrong or you passed `--only` - for example Microsoft Store, App Installer (winget), Store Purchase App, Windows Security, Windows Search, Shell Experience Host, Start Menu Experience Host, legacy Cortana search host, Microsoft Edge, AAD BrokerPlugin, AccountsControl, LockApp, and `Microsoft.VCLibs.*` / `Microsoft.UI.Xaml.*` / `Microsoft.NET.Native.*` / `Microsoft.WindowsAppRuntime.*`.

```powershell
# Preview and apply just two optional apps
debloat windows plan --profile advanced --only Microsoft.GamingApp --only Microsoft.YourPhone
debloat windows apply --profile advanced --only Microsoft.GamingApp --only Microsoft.YourPhone

# Safe profile, but keep Get Help and Feedback Hub
debloat windows plan --profile safe --exclude Microsoft.GetHelp --exclude Microsoft.WindowsFeedbackHub
debloat windows apply --profile safe --exclude Microsoft.GetHelp --exclude Microsoft.WindowsFeedbackHub

# Machine-readable plan
debloat windows plan --profile safe --json
```

- IDs are case-insensitive on Windows (`microsoft.bingnews` works).
- `--only` must use catalog IDs; unknown IDs are rejected. It narrows the plan but **does not upgrade a rating**: `--only Microsoft.GamingApp` still needs `--profile advanced`.
- `--exclude` always wins over `--only` and the profile.
- The `plan` and `apply` filters are identical, so copy the flags you previewed.

## Apps that came back

Windows feature updates and some OEM tools reinstall apps. When an app that
Debloat Kit removed is installed again, `scan` and `plan` list it under
"came back" with the date it was removed (`--json` adds a `came_back` list).
The **Apps** page shows a note and leaves those apps unticked, because you
may have reinstalled them on purpose; **Tick these** selects them. Removing
one again is a normal run and adds a new entry to History. Apps you restored
with `restore` never count as came back.

## Save and load your choices

Save the apps or ad settings you chose to a file, then load it on another PC or after a reinstall.

```powershell
debloat windows plan --profile advanced --save my-apps.json
debloat windows plan --from-file my-apps.json
debloat windows apply --from-file my-apps.json

debloat windows ads plan --save my-ads.json
debloat windows ads plan --from-file my-ads.json
debloat windows ads apply --from-file my-ads.json
```

On the browser page, use **Save choices** and **Load choices** on the **Apps** and **Block ads** pages.

- Loading a file only ticks choices. Nothing changes until you review and confirm.
- `plan --save` saves the apps the plan would remove. `ads plan --save` saves the settings Debloat Kit turned off.
- Missing catalog apps are skipped. Both lists are checked before loading either one. An unknown app, protected app or unknown setting rejects the whole file and leaves your choices intact.
- Files must be UTF-8 JSON, at most 512,000 bytes, with integer version `1`. Omit an unused list or use `[]`. Duplicate names count once.
- `--only` adds IDs to the imported list. For apps, `--exclude` wins over both sources. An empty list adds no choices.
- A file does not upgrade a rating: `advanced` apps still need `--profile advanced`.
- An empty file, or one whose apps are all missing, selects nothing.
- The file holds only IDs, with no computer or user names, so it is safe to share. Read a shared file before you load it.

---

## Doing it manually (without Debloat Kit)

Everything Debloat Kit does on Windows can also be done by hand in PowerShell. The tool's commands are shown for reference and for emergency fixes.

### Store (Appx) apps

```powershell
# List Store packages for your user (name + version, sorted)
Get-AppxPackage | Sort-Object Name | Select-Object Name, Version

# Find something specific (wildcards allowed)
Get-AppxPackage -Name "*xbox*"
Get-AppxPackage -Name "*zune*"
Get-AppxPackage -Name "*clipchamp*"

# Remove one Store app for your user (no admin needed)
Get-AppxPackage -Name "Microsoft.ZuneMusic" | Remove-AppxPackage

# Same thing written with the full package name
Remove-AppxPackage -Package (Get-AppxPackage -Name "Microsoft.ZuneMusic").PackageFullName

# Reinstall a Store app from its Microsoft Store product ID (example: Microsoft News)
winget install --id 9WZDNCRFHVFW --source msstore --exact --accept-package-agreements --accept-source-agreements

# Or reinstall with PowerShell directly? There is no reliable "Add-AppxPackage" undo without the original package;
# use winget / Microsoft Store instead of hunting for .appx files.
```

### Classic (Win32) apps

```powershell
# Check what winget knows for an exact ID
winget show --id Dropbox.Dropbox --exact --source winget

# Uninstall (this is what Debloat Kit runs)
winget uninstall --id Dropbox.Dropbox --exact --source winget --disable-interactivity --accept-source-agreements

# Install it again
winget install --id Dropbox.Dropbox --exact --source winget --accept-package-agreements --accept-source-agreements
```

- For any other classic program, use **Settings > Apps > Installed apps > ... > Uninstall**, or find its exact winget ID with `winget search <name>` and verify with `winget show --id <id> --exact` before uninstalling.
- **Do not guess winget IDs** - similar names can refer to different publishers or products.

### Manual safety notes

- Removing a Store app with `Remove-AppxPackage` affects **only your user**. Other accounts and new accounts are untouched.
- Never remove Microsoft Store, App Installer, Windows Security, Start Menu / Search / Shell hosts, Edge, AccountsControl, or framework packages (`VCLibs`, `UI.Xaml`, `WindowsAppRuntime`). Some of them cannot be reinstalled easily, and some cannot be removed at all without hacks.
- `Remove-AppxPackage` failing with an error usually means the app is protected or required by the system - leave it alone.

---

## Removing an app for all users and new accounts (optional)

> **This section is not part of Debloat Kit's CLI.** It requires an **elevated (Administrator)** PowerShell, affects **every account** on the PC including future accounts, and is **not** undone by `debloat windows restore`. Only do this if you understand it and can test on a spare account. Do not do it on a work/school PC.

Why does this exist? Some preinstalled apps are **provisioned**: Windows registers them for every new user account. If you only remove the app for your current user, the next account you create (or sometimes a feature update) can bring it back. Removing the *provisioned* copy and the all-users registration stops that.

In an **Administrator PowerShell** (right-click Start > Terminal (Admin) / PowerShell (Admin)), for one app ID at a time:

```powershell
# Example: Microsoft News. Pick an app you already removed with Debloat Kit
$name = "Microsoft.BingNews"

# 1. Remove it for all existing users
Get-AppxPackage -AllUsers -Name $name | Remove-AppxPackage -AllUsers

# 2. Remove the provisioned copy so new accounts don't get it
Get-AppxProvisionedPackage -Online |
    Where-Object { $_.DisplayName -eq $name } |
    Remove-AppxProvisionedPackage -Online

# 3. Verify: both commands should print nothing
Get-AppxPackage -AllUsers -Name $name
Get-AppxProvisionedPackage -Online | Where-Object { $_.DisplayName -eq $name }
```

Notes and warnings:

- Some inbox apps refuse all-users removal on recent Windows 11 builds, or are reinstalled by feature updates. If PowerShell returns an error like "deployment failed" or "package could not be removed", **stop** - do not try to force it by renaming folders, editing the registry, or mounting the install image.
- `Microsoft.WindowsStore`, `Microsoft.DesktopAppInstaller` (winget), `Microsoft.StorePurchaseApp`, `Microsoft.Windows.SecHealthUI`, `Microsoft.MicrosoftEdge.Stable`, shell/search hosts, and frameworks must **never** be deprovisioned: you lose the Store, winget, updates, security UI, or the Start menu.
- Removing the provisioned package is only worth it for **leaf apps** (News, Weather, Solitaire, Skype, Xbox companion-style preloads, OEM Store apps like Spotify/Netflix/Disney+/TikTok/Prime Video/LinkedIn/Facebook).
- To undo: reinstall the app for each account from the Microsoft Store (`winget install --id <store id> --source msstore`), or run `debloat windows restore --backup FILE` for the current user. New accounts will simply not have the app.
- On a personal PC, per-user removal is usually enough. Skip this section unless the app keeps coming back for new accounts.

---

## OEM trials: McAfee, Norton, Office, and friends

New PCs often ship with trial software. Debloat Kit's classic-app catalog only contains apps whose **exact winget IDs were verified**: Dropbox, Spotify, ExpressVPN, Mailbird, Webroot SecureAnywhere, WinZip, Microsoft OneDrive, and Opera. Other common OEM trials (McAfee, Norton, Office, vendor-specific bundles) are **not** in the catalog: they may be Store apps, be delivered by the OEM's own updater, or have several different winget IDs depending on the bundle, so they are left for careful manual removal.

### Find out what trial you have

- **Settings > Apps > Installed apps** - search for `McAfee`, `Norton`, `Office`, `Dropbox`, `ExpressVPN`, `Adobe`, etc. Store apps and classic apps both appear here.
- **`debloat windows scan --all`** - lists every Store package, including unknown ones, so an OEM Store app shows up with rating `unknown`.
- **The OEM's own app** (e.g., Dell SupportAssist, HP Support Assistant, Lenovo Vantage, ASUS MyASUS) - some trials are managed there and may come back after an OEM update.

### Removing a trial safely

1. Try **Settings > Apps > Installed apps > (app) > Uninstall**. For security suites this usually launches the vendor uninstaller, which is the cleanest route. Approve the UAC prompt and reboot if asked.
2. If winget knows the exact product, use it:
   ```powershell
   winget search mcafee            # read the results, don't guess
   winget show --id <exact-id> --exact
   winget uninstall --id <exact-id> --exact --source winget --disable-interactivity --accept-source-agreements
   ```
   (IDs vary between consumer products and trial bundles, which is why they are not in the catalog.)
3. If the vendor uninstaller is missing or fails, use the vendor's official removal tool - for example Norton's Remove & Reinstall tool from Norton's website, or McAfee's MCPR, which is available in winget as `McAfee.MCPR` (`winget install --id McAfee.MCPR --exact --source winget`) - and follow its instructions.
4. Reboot and confirm the app is gone from Settings > Apps and that no trial subscription prompt appears at sign-in.

### Office trials and Microsoft 365

- The **Microsoft 365 (Office) hub** Store app is `Microsoft.MicrosoftOfficeHub` and is rated `safe` - it is a web-wrapper hub, not desktop Office. Removing it does not uninstall a licensed desktop Microsoft 365 installation.
- **Desktop Microsoft 365 / Office** is a classic app. If you do not use it, uninstall "Microsoft 365 ..." / "Microsoft Office ..." from **Settings > Apps > Installed apps**.
- Keep Office if your license or school/work account needs it; you can always reinstall it from account.microsoft.com/services or your work portal.

### OEM updater tools

- Keep your OEM's update tool (SupportAssist, HP Support Assistant, Lenovo Vantage, MyASUS, Command Center, etc.) or know how you will get BIOS/driver updates without it. Debloat Kit does not remove these automatically.

---

## Deeper cleanup: what is safe and what to avoid

Debloat Kit stays deliberately narrow. After `apply`, the safest remaining improvements are **built-in Settings toggles**, not scripts. Labels vary a little between Windows 10 and Windows 11 builds.

### Safe: Settings toggles and manual app uninstalls

- **Start menu suggestions:** Settings > Personalization > Start > turn off **"Show recommendations for tips, shortcuts, new apps, and more"**.
- **Lock screen tips:** Settings > Personalization > Lock screen > turn off **"Get fun facts, tips, tricks, and more on your lock screen"**.
- **Notification suggestions:** Settings > System > Notifications > **Additional settings** > turn off the suggestion/reminder options you don't want.
- **Settings app suggestions:** Settings > Privacy & security > General > turn off **"Show me suggested content in the Settings app"**; you can also turn off the advertising ID options there.
- **Startup bloat:** Settings > Apps > Startup > turn off apps you don't need at sign-in (disable, don't uninstall, if unsure).
- **OneDrive:** catalog entry `Microsoft.OneDrive` (classic, `advanced`), so `--profile safe` leaves it alone. If you don't use it, remove it with `debloat windows apply --profile advanced --only Microsoft.OneDrive`, or uninstall **Microsoft OneDrive** from Settings > Apps > Installed apps. Unlink sync or back up files first if you have files in OneDrive; local files stay on disk.
- **Widgets / news feeds:** right-click the taskbar > Taskbar settings, or Settings > Personalization > Widgets (on Windows 11) to hide them.
- **Disk space (not bloatware):** Settings > System > Storage > **Storage Sense** / Temporary files, or Disk Cleanup. This removes junk files, not apps.
- **Review other preinstalled apps:** Settings > Apps > Installed apps > sort by install date and uninstall things you recognize and don't use (OEM trials, extra browsers, coupon/utility apps, duplicate PDF tools). If you don't recognize something, search its publisher first.

### Avoid: "debloat" scripts and tweaks

- **Do not** disable Windows Update, Defender, or the Windows Security services. Security and update breakage is the most common result of "debloat" scripts.
- **Do not** delete or edit registry keys to "remove ads everywhere", change telemetry levels via unknown scripts, unschedule Defender tasks, or set `AllowTelemetry = 0` on editions where it is unsupported. These are not reversible with `restore`, and they can break feature updates.
- **Do not** uninstall Edge, the Microsoft Store, App Installer/winget, WebView2, or the VC++ / .NET / Windows App Runtime frameworks; apps and games depend on them.
- **Do not** use "app removal" tools that delete folders under `C:\Windows\SystemApps` or modify `install.wim`. If a Store app refuses removal, that is the system saying "leave it".
- If you want to prevent Windows from suggesting tips/ads in more places, prefer **Settings and Group Policy** over third-party tweak tools.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `debloat` is not recognized | Python scripts folder or pipx bin folder is not on `PATH`. | Run `pipx ensurepath` (then reopen PowerShell), or use `python -m debloat` from the repo folder. |
| `python` is not recognized or opens Microsoft Store | Python not installed or not on PATH. | Install from <https://www.python.org/downloads/windows/> with "Add python.exe to PATH" ticked; reopen PowerShell; try `py --version`. |
| `[FAIL] Windows debloat commands only work on Windows.` / `error: Windows debloat commands only work on Windows...` | You are running the Windows subcommand on macOS/Linux, or inside WSL. | Run it in Windows PowerShell (not WSL); use `debloat android ...` for an Android phone from any OS. |
| `[WARN] winget was not found...` in `doctor` | App Installer/winget is missing or not on PATH. | Update **App Installer** from the Microsoft Store; reopen PowerShell; check `winget --version`. Store app removal still works without winget; restoring them needs manual Store links, and classic apps can't be automated. |
| `[FAIL] Windows PowerShell was not found on this PC.` | PowerShell missing from PATH (rare). | Run from a normal Windows install, or install PowerShell 7 (`winget install Microsoft.PowerShell`) and retry. |
| `Remove-AppxPackage` failed / `[failed]  <App>: ...` | App is protected by the system, in use, or the deployment service is busy. | Skip that app. Close it and sign out/in, retry once. Do not force removal via `SystemApps` folders. Protected apps are refused by design. |
| App says "Not installed for this user" or is gone from `scan` but still visible to another account | Store apps were removed per-user. | Expected. Use the all-users section manually if you want it gone for every account, or ignore it. |
| A removed app came back for a new user account / after a feature update | The app was provisioned for all users / re-registered by the update. | Normal for some apps. Rerun `scan`/`plan`/`apply`, or see the all-users section. Don't fight OS upgrades. |
| Removed app still shows in the Start menu or Search | Cached Start layout or search index. | Sign out and back in, or reboot. The app is gone from `Get-AppxPackage`. |
| `winget uninstall` says "no installed package found" | The program was installed outside winget (or already removed). | Uninstall it from Settings > Apps > Installed apps, or use the vendor's uninstaller. |
| `[failed]` during `apply` on a classic app (Dropbox, OneDrive, Webroot, ...) | winget couldn't find the exact installed product or UAC was cancelled. | Retry from an interactive PowerShell window; if it still fails, remove it from Settings > Apps. |
| `[manual]` lines after `restore` and exit code 1 | Store app has no recorded Store product ID, winget is missing, or the Store install failed; classic app winget install failed. | Follow the printed Microsoft Store search link or vendor/winget hint. Then rerun `restore --all` to clear it from the list. |
| `restore --all` says "Nothing to restore." after renaming the PC or on a new PC | State is keyed by computer name. | Use `restore --backup <path>` with a file from `%USERPROFILE%\.debloat-kit\backups\`. |
| `apply` seems to hang waiting | It is waiting for you to type `apply` at the prompt. | Type `apply` and press Enter, or run `plan` and use `--yes` only when you are sure. |
| UAC prompt during `apply` | A classic (Win32) app's uninstaller needs elevation. | Read and approve it, or cancel that app and rerun with `--exclude <ID>` (Store app removals never need admin). |
| Windows Update, Defender, or Store policies complain | Not caused by Debloat Kit (it doesn't touch them). | Undo any external "debloat" scripts/registry tweaks; run `restore --all` for apps. On a managed PC, contact IT. |
| PowerShell error about execution policy when running your own scripts | Your own `.ps1` scripts are blocked by policy. | Debloat Kit is unaffected (it bypasses policy per command). For your own scripts, run `powershell -ExecutionPolicy Bypass -File script.ps1` or adjust policy knowingly. |

---

## FAQ

**Do I need administrator rights?**
No for `doctor`, `scan`, `plan`, and for removing/restoring Store apps for your own user. Classic (Win32) app uninstalls may show a UAC prompt from winget or the vendor uninstaller, and the optional all-users deprovisioning section needs an Administrator PowerShell.

**Does it remove apps for other users on this PC?**
No. Store apps are removed for your user only. Classic apps are uninstalled machine-wide (for all users) because that is how Windows uninstalls Win32 programs. The optional all-users section is manual.

**Are Windows updates affected?**
Debloat Kit does not modify the system image, machine-wide registry, services, or Windows Update; the per-user ad settings do not affect updates. Feature updates can restore some preinstalled apps; rerun `scan` and `plan` after major updates. All-users deprovisioning and manual registry tweaks are the things that can affect updates - not the tool.

**Will removed apps free disk space?**
Store apps: yes, roughly the size of the app for your user, usually tens to a few hundred MB total. Classic apps: yes, whatever they occupied. It will not transform a full drive into an empty one - use Storage Sense and clean up large files for that.

**Will it make my PC faster?**
A little less background activity and clutter, maybe. No startup edits, services, or performance registry tweaks are done, so do not expect benchmark-level gains. Be skeptical of tools that promise more.

**Can I remove Xbox, Phone Link, Media Player, Copilot, or Teams?**
They are rated `advanced`, so `--profile safe` leaves them alone. Decide whether you use them, then remove them with `--profile advanced --only <ID>` if you don't. Removing Xbox Game Bar disables Win+G overlays and some game capture; removing Media Player may leave you without a default music/video player - install another player first. Phone Link breaks phone syncing.

**What about Microsoft Edge, OneDrive, Store, Defender, or winget?**
- Edge, Store, App Installer/winget, Windows Security, and shell components are protected and rated `never`. The tool will never remove them.
- OneDrive is the classic `Microsoft.OneDrive` entry, rated `advanced`: `--profile safe` leaves it alone. Use `--profile advanced --only Microsoft.OneDrive` (or Settings > Apps > Installed apps) if you don't use it. Uninstalling stops syncing but does not delete local files.

**What happens if I install one of the catalog apps myself (Spotify, Netflix, Dropbox)?**
It matches by ID/name, so it can appear in `plan` even though you installed it. Use `--exclude` for apps you chose to install, or run with `--only` for the OEM stuff you actually want gone.

**How do I restore after a factory reset / on a new PC?**
The backup files in `%USERPROFILE%\.debloat-kit\backups\` list what was removed with Debloat Kit. Copy the `backups` folder to the new PC and run `debloat windows restore --backup <file>`. Or just reinstall apps from the Store or winget.

**Can I use this on Windows 10?**
Yes, if it is still supported by Microsoft; you need Python and PowerShell 5.1. winget requires the modern App Installer, which is available on Windows 10 1809+ via the Store. Without winget, Store apps can still be removed and planned; restoring Store apps then falls back to manual Microsoft Store links, and classic apps are skipped.

**Does it support Windows on ARM?**
Python, PowerShell, and winget run on ARM64 Windows. Appx removal for your user is architecture-independent. If winget isn't available on your device, Store removal still works.

**Can I clean up temp files, old Windows installs, or junk with Debloat Kit?**
No. Debloat Kit only removes preinstalled apps. Use **Settings > System > Storage > Storage Sense / Temporary files** for junk.

**Why does the catalog only have 8 classic apps?**
Because classic app removal is delegated to winget, and every entry needs a verified exact winget ID. The verified apps are Dropbox, Spotify, ExpressVPN, Mailbird, Webroot SecureAnywhere, WinZip, Microsoft OneDrive, and Opera. More will be added as IDs are confirmed. Meanwhile, uninstall other classic programs from Settings > Apps > Installed apps.

**Why is app X not in the catalog?**
Catalog entries are added when reviewed. Store apps are easy to verify (package name + optional Microsoft Store product ID for restore). Open an issue with the exact app ID (from `debloat windows scan --all` or `Get-AppxPackage`), what it is, and why you think it should be rated `safe` or `advanced`. [CONTRIBUTING.md](../CONTRIBUTING.md) lists what to include.

---

## App reference

The full catalog is in [`debloat/data/windows_apps.json`](../debloat/data/windows_apps.json) - 159 entries: 151 Store (`appx`) + 8 classic (`win32`); 59 `safe`, 85 `advanced`, 15 `never`. Run `debloat windows scan` to see which are installed on your PC.

### Store (Appx) apps

| App ID | Name | Rating | Store ID for restore |
| --- | --- | --- | --- |
| `Microsoft.BingNews` | Microsoft News | `safe` | `9WZDNCRFHVFW` |
| `Microsoft.BingWeather` | MSN Weather | `safe` | `9WZDNCRFJ3Q2` |
| `Microsoft.BingFinance` | MSN Money | `safe` | `9WZDNCRFHV4V` |
| `Microsoft.BingSports` | MSN Sports | `safe` | - |
| `Microsoft.MicrosoftSolitaireCollection` | Microsoft Solitaire Collection | `safe` | - |
| `Microsoft.MicrosoftOfficeHub` | Microsoft 365 (Office) hub | `safe` | - |
| `Microsoft.SkypeApp` | Skype | `safe` | - |
| `Microsoft.windowscommunicationsapps` | Mail and Calendar | `safe` | - |
| `Microsoft.549981C3F5F10` | Cortana | `safe` | - |
| `Microsoft.MixedReality.Portal` | Mixed Reality Portal | `safe` | - |
| `Microsoft.Microsoft3DViewer` | 3D Viewer | `safe` | - |
| `Microsoft.Print3D` | Print 3D | `safe` | - |
| `Microsoft.Getstarted` | Tips | `safe` | - |
| `Microsoft.GetHelp` | Get Help | `safe` | - |
| `Microsoft.WindowsFeedbackHub` | Feedback Hub | `safe` | `9NBLGGH4R32N` |
| `Microsoft.XboxApp` | Xbox Console Companion | `safe` | - |
| `MicrosoftTeams` | Microsoft Teams (classic / personal) | `safe` | - |
| `SpotifyAB.SpotifyMusic` | Spotify | `safe` | `9NCBCSZSJRSB` |
| `Disney.37853FC22B2CE` | Disney+ | `safe` | - |
| `4DF9E0F8.Netflix` | Netflix | `safe` | `9WZDNCRFJ3TJ` |
| `BytedancePte.Ltd.TikTok` | TikTok | `safe` | - |
| `AmazonVideo.PrimeVideo` | Prime Video | `safe` | `9P6RC76MSMMJ` |
| `7EE7776C.LinkedInforWindows` | LinkedIn | `safe` | `9WZDNCRFJ4Q7` |
| `Facebook.Facebook` | Facebook | `safe` | `9WZDNCRFJ2WL` |
| `Microsoft.3DBuilder` | 3D Builder | `safe` | - |
| `Microsoft.MSPaint` | Paint 3D | `safe` | - |
| `Microsoft.BingFoodAndDrink` | MSN Food & Drink | `safe` | - |
| `Microsoft.BingHealthAndFitness` | MSN Health & Fitness | `safe` | - |
| `Microsoft.BingTravel` | MSN Travel | `safe` | - |
| `Microsoft.BingTranslator` | Translator | `safe` | - |
| `Microsoft.Messaging` | Messaging | `safe` | - |
| `Microsoft.OneConnect` | Mobile Plans | `safe` | - |
| `Microsoft.People` | People | `safe` | - |
| `Microsoft.NetworkSpeedTest` | Network Speed Test | `safe` | - |
| `Microsoft.Office.Sway` | Sway | `safe` | - |
| `Microsoft.MicrosoftPowerBIForWindows` | Power BI | `safe` | - |
| `Microsoft.Todos` | Microsoft To Do | `safe` | `9NBLGGH5R558` |
| `Microsoft.Windows.DevHome` | Dev Home | `safe` | - |
| `Microsoft.Windows.AIHub` | AI Hub | `safe` | - |
| `Microsoft.MicrosoftPCManager` | Microsoft PC Manager | `safe` | `9PM860492SZD` |
| `Microsoft.PCManager` | Microsoft PC Manager (other package) | `safe` | `9PM860492SZD` |
| `MicrosoftCorporationII.MicrosoftFamily` | Microsoft Family Safety | `safe` | `9PDJDJS743XF` |
| `AdobeSystemsIncorporated.AdobePhotoshopExpress` | Adobe Express Photos | `safe` | `9WZDNCRFJ27N` |
| `Amazon.com.Amazon` | Amazon | `safe` | - |
| `Facebook.Instagram` | Instagram | `safe` | - |
| `Facebook.InstagramBeta` | Instagram (beta) | `safe` | - |
| `HULULLC.HULUPLUS` | Hulu | `safe` | - |
| `king.com.CandyCrushSaga` | Candy Crush Saga | `safe` | - |
| `king.com.CandyCrushSodaSaga` | Candy Crush Soda Saga | `safe` | - |
| `king.com.BubbleWitch3Saga` | Bubble Witch 3 Saga | `safe` | - |
| `flaregamesGmbH.RoyalRevolt` | Royal Revolt | `safe` | - |
| `flaregamesGmbH.RoyalRevolt2` | Royal Revolt 2 | `safe` | - |
| `Sidia.LiveWallpaper` | Live Wallpaper | `safe` | - |
| `Microsoft.YourPhone` | Phone Link | `advanced` | - |
| `Microsoft.GamingApp` | Xbox | `advanced` | `9MV0B5HZVK9Z` |
| `Microsoft.XboxGamingOverlay` | Xbox Game Bar | `advanced` | - |
| `Microsoft.XboxSpeechToTextOverlay` | Xbox Speech-to-Text | `advanced` | - |
| `Microsoft.XboxGameOverlay` | Xbox Game Overlay | `advanced` | - |
| `Microsoft.ZuneMusic` | Media Player | `advanced` | `9WZDNCRFJ3PT` |
| `Microsoft.ZuneVideo` | Movies & TV | `advanced` | `9WZDNCRFJ3P2` |
| `Microsoft.WindowsMaps` | Windows Maps | `advanced` | - |
| `Microsoft.WindowsAlarms` | Alarms & Clock | `advanced` | `9WZDNCRFJ3PR` |
| `Microsoft.WindowsSoundRecorder` | Sound Recorder | `advanced` | `9WZDNCRFHWKN` |
| `Microsoft.WindowsCamera` | Camera | `advanced` | `9WZDNCRFJBBG` |
| `Microsoft.MicrosoftStickyNotes` | Microsoft Sticky Notes | `advanced` | `9NBLGGH4QGHW` |
| `Clipchamp.Clipchamp` | Microsoft Clipchamp | `advanced` | `9P1J8S7CCWWT` |
| `MSTeams` | Microsoft Teams (new) | `advanced` | - |
| `Microsoft.Copilot` | Copilot | `advanced` | - |
| `Microsoft.OutlookForWindows` | Outlook for Windows | `advanced` | `9NRX63209R7B` |
| `Microsoft.PowerAutomateDesktop` | Power Automate | `advanced` | `9NFTCH6J7FHV` |
| `Microsoft.Windows.Photos` | Photos | `advanced` | `9WZDNCRFJBH4` |
| `Microsoft.Paint` | Paint | `advanced` | `9PCFS5B6T72H` |
| `Microsoft.WindowsCalculator` | Calculator | `advanced` | `9WZDNCRFHVN5` |
| `Microsoft.WindowsNotepad` | Notepad | `advanced` | `9MSMLRH6LZF3` |
| `Microsoft.ScreenSketch` | Snipping Tool | `advanced` | `9MZ95KL8MR0L` |
| `Microsoft.MicrosoftJournal` | Microsoft Journal | `advanced` | `9N318R854RHH` |
| `Microsoft.Office.OneNote` | OneNote for Windows 10 | `advanced` | - |
| `Microsoft.BingSearch` | Microsoft Bing | `advanced` | - |
| `Microsoft.M365Companions` | Microsoft 365 companions | `advanced` | - |
| `Microsoft.StartExperiencesApp` | Start Experiences | `advanced` | - |
| `Microsoft.RemoteDesktop` | Remote Desktop (Store app) | `advanced` | - |
| `MicrosoftCorporationII.Windows365` | Windows App | `advanced` | `9N1F85V9T8BN` |
| `Microsoft.Whiteboard` | Microsoft Whiteboard | `advanced` | - |
| `Microsoft.SurfaceHub` | Surface Hub | `advanced` | - |
| `MicrosoftCorporationII.QuickAssist` | Quick Assist | `advanced` | `9P7BP5VNWKX5` |
| `MicrosoftWindows.Client.WebExperience` | Widgets | `advanced` | - |
| `MicrosoftWindows.CrossDevice` | Cross Device Experience Host | `advanced` | - |
| `5319275A.WhatsAppDesktop` | WhatsApp | `advanced` | `9NKSQGP7F2NH` |
| `AdobeSystemsIncorporated.AdobeCreativeCloudExpress` | Adobe Express | `advanced` | - |
| `AD2F1837.myHP` | myHP | `advanced` | - |
| `AD2F1837.HPSupportAssistant` | HP Support Assistant | `advanced` | - |
| `AD2F1837.HPPCHardwareDiagnosticsWindows` | HP PC Hardware Diagnostics | `advanced` | - |
| `AD2F1837.HPPowerManager` | HP Power Manager | `advanced` | - |
| `AD2F1837.OMENCommandCenter` | OMEN Gaming Hub | `advanced` | - |
| `AD2F1837.HPPrinterControl` | HP Smart | `advanced` | `9WZDNCRFHWLH` |
| `AD2F1837.HPAIExperienceCenter` | HP AI Companion | `advanced` | - |
| `AD2F1837.HPConnectedMusic` | HP Connected Music | `advanced` | - |
| `AD2F1837.HPConnectedPhotopoweredbySnapfish` | HP Connected Photo | `advanced` | - |
| `AD2F1837.HPDesktopSupportUtilities` | HP Desktop Support Utilities | `advanced` | - |
| `AD2F1837.HPEasyClean` | HP Easy Clean | `advanced` | - |
| `AD2F1837.HPFileViewer` | HP File Viewer | `advanced` | - |
| `AD2F1837.HPJumpStarts` | HP JumpStart | `advanced` | - |
| `AD2F1837.HPPrivacySettings` | HP Privacy Settings | `advanced` | - |
| `AD2F1837.HPQuickDrop` | HP QuickDrop | `advanced` | - |
| `AD2F1837.HPQuickTouch` | HP QuickTouch | `advanced` | - |
| `AD2F1837.HPRegistration` | HP Registration | `advanced` | - |
| `AD2F1837.HPSureShieldAI` | HP Sure Sense | `advanced` | - |
| `AD2F1837.HPSystemInformation` | HP System Information | `advanced` | - |
| `AD2F1837.HPWelcome` | HP Welcome | `advanced` | - |
| `AD2F1837.HPWorkWell` | HP WorkWell | `advanced` | - |
| `DellInc.DellSupportAssistforPCs` | Dell SupportAssist | `advanced` | - |
| `DellInc.DellDigitalDelivery` | Dell Digital Delivery | `advanced` | - |
| `DellInc.DellMobileConnect` | Dell Mobile Connect | `advanced` | - |
| `E046963F.LenovoCompanion` | Lenovo Vantage | `advanced` | `9WZDNCRFJ4MV` |
| `LenovoCompanyLimited.LenovoVantageService` | Lenovo Vantage Service | `advanced` | - |
| `E0469640.SmartAppearance` | Lenovo Smart Appearance | `advanced` | - |
| `AcerIncorporated.AcerCareCenterS` | Acer Care Center | `advanced` | - |
| `AcerIncorporated.AcerRegistration` | Acer Registration | `advanced` | - |
| `B9ECED6F.ASUSPCAssistant` | MyASUS | `advanced` | - |
| `B9ECED6F.Glidex` | GlideX | `advanced` | - |
| `B9ECED6F.ScreenPadMaster` | ScreenPad Master | `advanced` | - |
| `9426MICRO-STARINTERNATION.MSICenter` | MSI Center | `advanced` | - |
| `9426MICRO-STARINTERNATION.BusinessCenter` | MSI Center Pro | `advanced` | - |
| `LGElectronics.LGMonitorApp` | LG Monitor App | `advanced` | - |
| `SAMSUNGELECTRONICSCO.LTD.SamsungWelcome` | Samsung Welcome | `advanced` | - |
| `SAMSUNGELECTRONICSCO.LTD.Bixby` | Bixby | `advanced` | - |
| `SAMSUNGELECTRONICSCO.LTD.PCGallery` | Samsung Gallery | `advanced` | - |
| `SAMSUNGELECTRONICSCO.LTD.PENUP` | PENUP | `advanced` | - |
| `SAMSUNGELECTRONICSCO.LTD.SamsungStudio` | Samsung Studio | `advanced` | - |
| `SAMSUNGELECTRONICSCO.LTD.SamsungScreenRecording` | Samsung Screen Recorder | `advanced` | - |
| `SAMSUNGELECTRONICSCO.LTD.SmartThingsWindows` | SmartThings | `advanced` | - |
| `SAMSUNGELECTRONICSCoLtd.SamsungNotes` | Samsung Notes | `advanced` | `9NBLGGH43VHV` |
| `SAMSUNGELECTRONICSCoLtd.SamsungQuickShare` | Quick Share | `advanced` | - |
| `SAMSUNGELECTRONICSCoLtd.SamsungFlux` | Samsung Flow | `advanced` | - |
| `SAMSUNGELECTRONICSCoLtd.MultiControl` | Multi Control | `advanced` | - |
| `SAMSUNGELECTRONICSCoLtd.SecondScreen` | Second Screen | `advanced` | - |
| `Microsoft.WindowsStore` | Microsoft Store | `never` | - |
| `Microsoft.DesktopAppInstaller` | App Installer (winget) | `never` | - |
| `Microsoft.StorePurchaseApp` | Store Purchase App | `never` | - |
| `Microsoft.Windows.SecHealthUI` | Windows Security | `never` | - |
| `Microsoft.Windows.Search` | Windows Search | `never` | - |
| `Microsoft.Windows.ShellExperienceHost` | Shell Experience Host | `never` | - |
| `Microsoft.Windows.StartMenuExperienceHost` | Start Menu Experience Host | `never` | - |
| `Microsoft.Windows.Cortana` | Windows Search (legacy Cortana) | `never` | - |
| `Microsoft.MicrosoftEdge.Stable` | Microsoft Edge | `never` | - |
| `Microsoft.AAD.BrokerPlugin` | Microsoft Account Control | `never` | - |
| `Microsoft.AccountsControl` | User Account Control (UAC) | `never` | - |
| `Microsoft.LockApp` | Windows Lock Screen | `never` | - |
| `Microsoft.WindowsTerminal` | Windows Terminal | `never` | - |
| `Microsoft.XboxIdentityProvider` | Xbox Identity Provider | `never` | - |
| `Microsoft.Xbox.TCUI` | Xbox TCUI | `never` | - |

A `-` in the Store ID column means the app has no recorded Store product ID, so `restore` prints a Microsoft Store search link for a manual reinstall.

### Classic (Win32) apps

| App ID (winget ID) | Name | Rating | Matches display name containing |
| --- | --- | --- | --- |
| `Dropbox.Dropbox` | Dropbox | `safe` | `Dropbox` |
| `Spotify.Spotify` | Spotify (desktop) | `safe` | `Spotify` |
| `ExpressVPN.ExpressVPN` | ExpressVPN | `safe` | `ExpressVPN` |
| `Mailbird.Mailbird` | Mailbird | `safe` | `Mailbird` |
| `Webroot.SecureAnywhere` | Webroot SecureAnywhere | `safe` | `Webroot SecureAnywhere` |
| `Corel.WinZip` | WinZip | `safe` | `WinZip` |
| `Microsoft.OneDrive` | Microsoft OneDrive | `advanced` | `Microsoft OneDrive` |
| `Opera.Opera` | Opera | `advanced` | `Opera Stable` |

For the exact reason on any entry, read the JSON file or run `debloat windows plan --profile advanced`.

---

Back to the [guide hub](guide.md) · Android guide: [android.md](android.md) · [README](../README.md)

## Ad blocking

```powershell
debloat windows ads plan
debloat windows ads plan --check
debloat windows ads apply
debloat windows ads restore
```

These commands need PowerShell, but no administrator access or winget. Apply
previews 15 current-user preferences and asks you to type `apply`; `--yes` skips
confirmation. Use the **Block ads** page for the same preview and Undo flow.

The [catalog](../debloat/data/windows_ad_settings.json) covers Advertising ID,
Start/Settings and lock-screen suggestions, silently installed suggestions,
Explorer sync-provider notifications, Start recommendations, the finish-setup
reminder, and tailored experiences. Advertising ID controls personalization; it
does not remove every ad. These preferences do not block browser or third-party
app ads. Their registry representation is version-dependent and some Windows
builds may ignore them. See Microsoft's [recommendations and offers settings](https://support.microsoft.com/en-us/windows/privacy/privacy-settings-for-recommendations-offers-in-windows-11).

All writes stay under HKCU. Unexpected registry types are refused. Original DWORD
values and absence are recorded before writing; restore removes values created by
the kit and restores previous DWORDs. Empty keys may remain. Values already off
are left alone. Sign out or restart File Explorer for some changes to take effect.

Windows updates sometimes turn these settings back on. When a setting the kit
turned off is back at its saved original value, `ads plan` and the **Block ads**
page show it as turned back on (`reverted`). `ads apply` turns it off again
(`reapplied`) and keeps the saved original for undo; `--only` limits which ones.
A value changed to anything else counts as your own change and is left alone.

To check from Task Scheduler, run `debloat windows ads plan --check`. It changes nothing and
exits with code 1 when a setting is back on. It also exits with code 1 when the check itself fails.

A setting can carry `min_build` and `max_build` (Windows build numbers,
inclusive). Outside that range it shows as `not_on_this_windows` and is never
written; if the build cannot be read, limited settings show as `build_unknown`
and are skipped too. Restore still works after an upgrade. No setting has a
limit yet: each one is added only after it is checked on real Windows builds.

Restore preserves later user changes, reports failed or conflicting rows, and
retains those recovery records. Retry restore after an interrupted operation.
All commands support `--json`; JSON apply requires `--yes`.

### AI features

Debloat Kit does not change Windows AI settings. Most of them (Copilot,
Recall, Click to Do, and AI in Notepad, Paint and Edge) are Group Policy
values, and several exist only for the whole PC. Debloat Kit never writes
policy or machine-wide settings. Turning some of them off can also delete
data that undo cannot bring back.

What Debloat Kit can do is remove the **Copilot** app (`Microsoft.Copilot`,
`advanced`) and the Store's **AI Hub** showcase (`Microsoft.Windows.AIHub`,
`safe`) like any other catalog app.

To turn the rest off yourself:

- **Recall** (Copilot+ PCs): Settings > Privacy & security > Recall &
  snapshots. Deleting snapshots there is permanent.
- **Click to Do** (Copilot+ PCs): Settings > Privacy & security > Click to Do.
- **Notepad and Paint:** open the app's own settings and turn off its AI or
  Copilot features.
- **Edge:** Settings > Copilot and sidebar.

Menu names change between Windows builds. If a setting is not where this
list says, search for it in Settings.
