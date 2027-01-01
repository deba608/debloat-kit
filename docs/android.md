---
title: "Debloat Android Without Root: Shizuku and ADB Guide"
---

# Debloat an Android phone without root

This guide takes you from a stock Android phone with no tools installed to a reviewed selection of apps to remove. It uses **ADB** (Android Debug Bridge) and **Debloat Kit**, with **no root**, **no bootloader unlock**, and **no changes to the system partition**.

If you only read one section, read [Safety rules](#safety-rules) and [The five commands in order](#the-five-commands-in-order).

## Phone app

On Android 11 or newer, Debloat Kit can run on the phone itself, with no computer and no root. It uses [Shizuku](https://shizuku.rikka.app/) for the same rights a computer gets over USB debugging, and the same catalog, safety rules and undo as the computer app. Use the phone's main owner profile.

### Install

1. Install Shizuku from [Google Play](https://play.google.com/store/apps/details?id=moe.shizuku.privileged.api) or [GitHub](https://github.com/RikkaApps/Shizuku/releases).
2. Open the [Debloat Kit release](https://github.com/deba608/debloat-kit/releases) on the phone and choose the file ending in `-android.apk`. If Android asks, allow your browser or file manager to install unknown apps. You can turn that permission off again afterwards.

### Update with Obtainium

1. In [Obtainium](https://obtainium.imranr.dev/), choose **Add app** and paste `https://github.com/deba608/debloat-kit`. Use the stable release channel.
2. Select **Add**. Check that the app ID is `io.github.deba608.debloatkit`. If several files appear, filter APKs with `-android\.apk$`.
3. When a newer version appears, choose **Update** and confirm Android's update prompt. If prompted, allow Obtainium to install apps.
4. Reopen Debloat Kit and compare **History** with the entries you had before updating. See the [Android 14 upgrade test](validation-android-workflow.md#obtainium-upgrade).

Install updates over the existing app. Uninstalling or clearing storage erases local History. Debloat Kit is not listed on F-Droid. If Android reports a signing conflict, stop and check the source before uninstalling anything.

### First start

Debloat Kit opens on a setup screen until Shizuku is ready. Nothing on the phone changes here. The screen shows one of three steps:

- **Install Shizuku first**, with links to Google Play and GitHub.
- **Start Shizuku**: connect to Wi-Fi, turn on Developer options and **Wireless debugging**, then in Shizuku tap **Pair** and **Start**. [Shizuku setup guide](https://shizuku.rikka.app/guide/setup/)
- **Allow Debloat Kit**: Shizuku asks whether Debloat Kit may use it.

Then the app opens the same four areas as the computer app: **This phone**, **Apps**, **History** and **Block ads**. Switch between them with the tab bar at the bottom of the screen. The tab bar hides while a removal or restart check is running. The moon button at the top switches between light and dark.

### If Shizuku will not start or allow

Set these once. Each problem shows on a Shizuku screen, not in Debloat Kit.

**Before pairing**

Open Shizuku's **App info**, then set **Battery** to **No restrictions**. Also allow its notifications. Some phones cut off a hidden app's network, which stops pairing. The pairing code is typed into Shizuku's notification.

**Pairing: tap the words, not the switch**

In **Developer options**, tap the words **Wireless debugging** to open its page. Only turning on the switch is not enough. Then tap **Pair device with pairing code**. Type the 6-digit code into Shizuku's notification. The code expires quickly. If it fails, ask for a new one.

**Start fails with `SSLProtocolException` or `CERTIFICATE_UNKNOWN`**

The phone no longer trusts the old pairing. To pair again:

1. In **Wireless debugging**, under **Paired devices**, forget the Shizuku entry.
2. Turn Wireless debugging off and on again.
3. In Shizuku, tap **Pair** and enter a new code.
4. Tap **Start**.

**"The permission of adb is limited" when you tap Allow**

The phone maker limits what ADB may do. Turn on the setting for your phone in **Developer options**:

| Phone | Setting to turn on |
|---|---|
| OPPO, realme, OnePlus (ColorOS) | **Disable permission monitoring** |
| Xiaomi, Redmi, POCO (MIUI, HyperOS) | **USB debugging (Security settings)** and **Install via USB**. These may ask you to sign in to a Mi account and insert a SIM card. |

Then, in Shizuku, tap **Stop** and **Start** again: the new rights apply only after a restart. Then open Debloat Kit and tap **Allow**. Shizuku's [guide for these phones](https://shizuku.rikka.app/guide/setup/) has more.

**"Start Shizuku without root"**

Shizuku was started with root. Debloat Kit uses only the rights a computer gets over USB debugging, so it needs Shizuku started with **Wireless debugging**. In Shizuku, stop it and start it again with **Start via Wireless debugging**.

**After every phone restart**

Shizuku stops when the phone restarts. Open Shizuku and tap **Start**, with no new pairing needed. Then open Debloat Kit.

### Remove apps

<figure class="dk-shot dk-shot--phone" markdown>
![The Apps review in the Android app: tips, a search box, filters, a Continue with 1 app button and the tab bar](assets/screenshot-phone-apps.png){ width="390" loading="lazy" decoding="async" }
</figure>

1. Choose **Review apps**. Only lock-screen feeds, ads and stores start selected. Every app shows a rating and a reason, and core system apps, Debloat Kit and Shizuku are never offered.
2. Choose **Continue with 1 app** (the button counts your selection). Nothing is removed yet.
3. Debloat Kit asks **Remove 1 app?** and lists the apps. **Remove, keep data** removes them now. Ticking **Also delete app data and cache** changes the button to **Remove and delete data**: undo cannot bring that data back.
4. The apps are removed. Debloat Kit then asks before it restarts the phone:

<figure class="dk-shot dk-shot--phone" markdown>
![The restart question in the Android app, with Restart now, Remove more apps first and Restart later buttons](assets/screenshot-phone-restart.png){ width="390" loading="lazy" decoding="async" }
</figure>

- **Restart now** saves the check, then restarts the phone. Debloat Kit closes during the restart.
- **Remove more apps first** removes another group before one restart covers them all.
- **Restart later** keeps the apps removed and saves the check. Restart when you can.

### After the restart

Start Shizuku again (it stops at every restart) and open Debloat Kit. It asks **Check your phone** before anything else. If the phone has not restarted yet, it first offers **Restart now** or **Check without restarting**. Test calls, messages, the camera and any apps you rely on, then choose:

- **Everything works** to finish the round.
- **Undo this round** to put back every app removed since the last restart. Then restart the phone yourself.
- **Undo latest group** to restore only the last group. Debloat Kit restarts the phone again and asks the check once more.

Some phone makers put sponsored tiles in their app store settings. Debloat Kit cannot tap through those screens on the phone, so it tells you where to switch them off.

### History and Block ads

**History** lists what was removed, with **Restore**, and apps that were turned off, muted or limited, with **Undo**. Debloat Kit asks before it restores or undoes anything. Clearing Debloat Kit's storage or uninstalling the app deletes its history and any waiting check, so restore what you need first.

**Block ads** sets Private DNS, after a confirmation, and can put your earlier setting back.

When you are finished, you can stop Shizuku.

## Android in the browser

Start this checkout with `python -m debloat ui` or open the [Windows, macOS or Linux app](download.md). Choose **Devices**. Until a phone is ready, the page shows **Connect your Android phone**: three steps that tick themselves off as the computer sees progress, and the page checks again every few seconds, so plugging in the phone or tapping **Allow** on it needs no click here.

1. **Install ADB.** Review the [Android SDK license](https://developer.android.com/studio/terms) and choose **Agree and install ADB** to download stable Platform-Tools from Google. Debloat Kit checks the archive size and checksum against Google's repository, extracts it under your Debloat Kit home directory, saves the folder and scans again. It leaves the system PATH unchanged. The download requires internet access and only starts when you choose it.

   For offline setup or an existing installation, open **I already have ADB, or want to install it myself**. On macOS and Linux it lists the package manager command. Or extract the official ZIP and enter the absolute path to the folder containing `adb.exe` (Windows) or executable `adb` (Linux and macOS). Only use tools you trust.
2. **Turn on USB debugging** on the phone, as the page describes.
3. **Connect and allow.** Plug in the phone with a data cable and tap **Allow** on the phone. If the phone asks and nothing happens, the page says so. Without a cable, use **No cable? Connect over Wi-Fi** (Android 11 or later).

**Save folder and check** stores the path in `~/.debloat-kit/settings.json` (or under `DEBLOAT_HOME`). Both interfaces check the `ADB` environment variable first, then the saved folder, then `PATH`. Clear an outdated override before trying again.

Enable USB debugging, connect with a data cable, unlock the phone and approve this computer. Select **Check again**. If multiple phones have identical labels, disconnect the others before choosing **Use phone**. Only Group A starts selected. Other apps may be your own installations and may require a fresh download. Choose **Continue**. **Remove, keep data** is the default. **Remove and delete data** permanently deletes app data and cache for the selected uninstalls. The choice resets every round.

Keep the phone connected. If interrupted, reconnect the same phone and check **History**. Restart after removal, test calls and messages and turn off USB debugging when finished.

**Contents**

1. [Phone app](#phone-app)
2. [Android in the browser](#android-in-the-browser)
3. [What this does (and how undo works)](#what-this-does-and-how-undo-works)
4. [Safety rules](#safety-rules)
5. [What you need](#what-you-need)
6. [Step 1 - Install ADB (Platform-Tools)](#step-1---install-adb-platform-tools)
7. [Step 2 - Enable Developer options and USB debugging](#step-2---enable-developer-options-and-usb-debugging)
8. [Step 3 - Connect the phone and authorize it](#step-3---connect-the-phone-and-authorize-it)
9. [Step 4 - Install Debloat Kit](#step-4---install-debloat-kit)
10. [The five commands in order](#the-five-commands-in-order)
11. [Profiles, `--only`, and `--exclude`](#profiles---only-and---exclude)
12. [Wireless debugging (Android 11+)](#wireless-debugging-android-11)
13. [Restoring apps](#restoring-apps)
14. [Doing it manually (without Debloat Kit)](#doing-it-manually-without-debloat-kit)
15. [No PC? Other Shizuku apps](#no-pc-other-shizuku-apps)
16. [What to keep: OEM and carrier notes](#what-to-keep-oem-and-carrier-notes)
17. [Troubleshooting](#troubleshooting)
18. [FAQ](#faq)
19. [Manual package reference](#manual-package-reference)
20. [Ad blocking](#ad-blocking)

---

## What this does (and how undo works)

Debloat Kit removes apps for **your user (user 0)** with:

```text
adb shell pm uninstall -k --user 0 <package>
```

- `--user 0` removes the app **for the main user only**. The app's APK stays on the read-only system partition, and other users (like a work profile or guest account) are unaffected.
- `-k` keeps the app's data and cache on the device, but you may need to sign in again after reinstalling.
- The phone does **not** need root, the bootloader stays locked, and nothing in `/system` is modified.

Undo is the reverse:

```text
adb shell cmd package install-existing --user 0 <package>
```

This restores a system app for user 0 when the package still exists. Apps marked † require a fresh download. On older Android versions without install-existing, system apps are disabled or hidden instead.

**Storage:** The factory APK stays on the system partition. Keep data retains data and cache, so removal may free little or no space.

---

## Safety rules

Read these before touching anything:

1. **Start with `--profile safe` and `plan`.** Read the list. Exclude anything you use. Apply only after you are happy with the plan.
2. **Remove a few apps at a time, or one category at a time**, and use the phone normally between rounds. If something breaks, you know which step caused it.
3. **Never remove your only launcher, keyboard, dialer, SMS app, camera, or gallery.** Debloat Kit's catalog marks launchers and known core apps as `never`, and `safe`/`advanced` entries try to warn you, but if you do things manually this is the #1 way to lock yourself out.
4. **Do not debloat a phone you depend on for work, or one managed by an employer/MDM**, without checking with IT. Removing packages can break management profiles.
5. **Skip carrier apps you rely on** (VoLTE, Wi-Fi calling, visual voicemail). Carrier packages are not in the catalog, so the tool will not touch them - leave them alone manually too.
6. **Keep the phone unlocked and connected** while `apply` runs. If a USB connection drops, the operation simply stops at that package; reconnect and rerun `plan`/`apply` to continue with what is left.
7. **Do not use `pm uninstall` without `--user 0`**, and do not follow random lists of "safe to remove" packages from the internet without checking. Debloat Kit's guard exists for a reason.
8. **Back up what matters** (photos, messages, authenticator seeds) before maintenance. Delete data permanently erases the selected apps’ data and cache.
9. **Review first.** `plan` is always read-only. Keep raw inventories and backups private. Review app names before sharing any report.

---

## What you need

- A Windows, macOS, or Linux computer with a **USB data cable** (some cheap cables are charge-only).
- Python **3.10 or newer** on the computer (`python --version`).
- **Android SDK Platform-Tools** (the `adb` program) on the computer.
- An Android phone with **USB debugging** enabled.
- 10-15 minutes.

No root, no custom recovery, no factory reset, and no PC administrator rights are required.

> **Not supported:** iPhones (iOS). For a Windows PC, see the [Windows guide](windows.md).

---

## Step 1 - Install ADB (Platform-Tools)

### Windows

1. Download the Platform-Tools zip from Google: <https://developer.android.com/tools/releases/platform-tools> (section "SDK Platform-Tools for Windows").
2. Extract it to a simple location, for example `C:\platform-tools\`. You should see `adb.exe` inside that folder.
3. Make `adb` available to Debloat Kit in **one** of these ways:
   - **Easiest:** set the `ADB` environment variable to the full path of `adb.exe`:
     ```powershell
     setx ADB "C:\platform-tools\adb.exe"
     ```
     Then close and reopen PowerShell.
   - **Or** add `C:\platform-tools` to your `PATH` (System Properties > Environment Variables > Path > Edit > New), then reopen PowerShell.
   - Some people install Platform-Tools through winget (`winget search platform-tools`); if your winget source has it, that works too. Otherwise use the zip.
4. Verify in a new PowerShell window:
   ```powershell
   adb version
   ```
   If you set `ADB` instead of `PATH`, run `& $env:ADB version` or `& "C:\platform-tools\adb.exe" version`.

### macOS

```bash
brew install --cask android-platform-tools
adb version
```

(Without Homebrew, download the Platform-Tools zip for macOS, unzip it, and add the folder to `PATH` or point the `ADB` environment variable at the `adb` binary.)

### Linux

Install your distribution's package, for example:

```bash
sudo apt install adb            # Debian/Ubuntu
sudo dnf install android-tools  # Fedora
adb version
```

Make sure your user can access USB devices (on Debian/Ubuntu, `adb` usually works out of the box; if you get "no permissions", install the distribution's `android-sdk-platform-tools-common` package and replug the phone).

---

## Step 2 - Enable Developer options and USB debugging

The menu names vary slightly by phone maker:

**Most phones (Pixel, Motorola, OnePlus, Sony, Nothing, Oppo/Realme/OnePlus, many others):**

1. **Settings > About phone**.
2. Tap **Build number** seven times. Enter your PIN/pattern if asked. You'll see "You are now a developer".
3. Go back > **Settings > System > Developer options** (on some phones: **Settings > Developer options**).
4. Turn on **USB debugging**.

**Samsung:**

1. **Settings > About phone > Software information**.
2. Tap **Build number** seven times.
3. **Settings > Developer options > USB debugging** > on.

**Xiaomi / Redmi / POCO (MIUI / HyperOS):**

1. **Settings > About phone**.
2. Tap **OS version** (or **MIUI version**) seven times.
3. **Settings > Additional settings > Developer options > USB debugging** > on.

**Do not enable "OEM unlocking"** - Debloat Kit does not unlock the bootloader and does not need it.

---

## Step 3 - Connect the phone and authorize it

1. Plug the phone into the computer with the USB cable.
2. On the phone, a dialog should appear: **"Allow USB debugging?"** with an RSA fingerprint. Tick **"Always allow from this computer"** and tap **Allow**.
   - No dialog? See [Troubleshooting](#troubleshooting): revoke authorizations, replug, check the cable/mode.
3. On the computer, run:
   ```bash
   adb devices
   ```
   You want:
   ```text
   List of devices attached
   R58M123ABC      device
   ```
   - `device` = ready.
   - `unauthorized` = you have not accepted the prompt on the phone yet. Accept it and rerun.
   - `offline` = connection glitch. Replug the cable, or run `adb kill-server` then `adb devices` again.
   - Nothing listed = the computer doesn't see the phone. Try another USB port/cable and make sure the phone's USB mode is "File transfer / Android Auto" or similar rather than "Charging only".

**Windows drivers:** Most phones (Google, Motorola, Nokia, Sony) work with the drivers Windows installs automatically. Some Samsungs need the Samsung USB driver or Smart Switch; some other OEMs ship their own USB driver. If `adb devices` shows nothing but charging works, install the OEM's USB driver or try another cable/port.

Once `adb devices` lists your phone as `device`, you are done with the setup.

---

## Step 4 - Install Debloat Kit

Install the [PyPI package](https://pypi.org/project/debloat-kit/) with [pipx](https://pipx.pypa.io/stable/installation/) and Python 3.10 or newer. Run these commands in your terminal (PowerShell on Windows).

```bash
pipx install debloat-kit
debloat --version
```

Run `debloat ui` to open the browser interface. To upgrade, run `pipx upgrade debloat-kit`. If the command is missing, run `pipx ensurepath` and reopen your terminal.

---

## The five commands in order

All examples use `debloat`. If you did not install the command, replace `debloat` with `python -m debloat`.

### 1. `doctor` - check the setup

```bash
debloat android doctor
```

Expected output:

```text
Debloat Kit 2.2.1 - Android
[ OK ] ADB: C:\platform-tools\adb.exe
[ OK ] ADB version: Android Debug Bridge version 1.0.41
[ OK ] R58M123ABC: Samsung SM-G991B (Android 14)
```

If you see `[FAIL]`, fix that item first: ADB not found (step 1), no devices (step 3), `unauthorized` (accept the prompt), `offline` (replug / `adb kill-server`).

### 2. `scan` - see what is on the phone

```bash
debloat android scan
```

```text
Device: Samsung SM-G991B (Android 14) [R58M123ABC]
Installed catalog packages: 21 (of 389 packages installed)

RATING     PACKAGE                                    NAME
safe       com.facebook.katana                        Facebook
safe       com.facebook.appmanager                    Facebook App Manager
...
advanced   com.google.android.apps.photos            Google Photos
...
never      com.google.android.gms                    Google Play services
```

- Only packages present both on the phone and in the catalog are listed (sorted `safe` > `advanced` > `unsafe` > `never`).
- `--all` lists every installed package; ones not in the catalog are shown with rating `unknown`. The guided review may identify additional packages using its own rules.
- `--json` prints the same data as JSON for scripts.

### 3. `plan` - preview the guided review

```bash
debloat android plan --profile safe
```

The preview reads the phone and saves a local session report. It does not change the phone. The guided review checks installed apps, protected roles and the local catalog. It also tries to download the public UAD-ng list for ratings and dependency checks. If unavailable, the review flags the missing checks.

Group A contains the default actions for `go`. Other groups require an explicit selection. Read each action, including restrictions and changes to notifications. The JSON preview lists group A in `planned`. The `skipped` list includes optional choices and protected apps. See [Profiles and filters](#profiles---only-and---exclude).

### 4. `apply` - review and confirm

Use the same flags you previewed.

```bash
debloat android apply --profile safe
```

1. Review the fresh list. Use the IDs shown for this round, such as `R1 + R2`, or enter `go` for group A. Choose personal apps individually. Enter `cancel` to stop.
2. Check the exact packages and actions. Enter `apply` to keep data by default. **Delete data permanently removes app data and cache.** Rollback cannot recover them. Android requires fresh approval and rejects `--yes`.
3. Keep the phone connected. If an action fails, review any offered alternatives separately. Check the session's `removal_log.csv` for results. If disconnected, check the phone before retrying.
4. Allow the restart when ready, or choose `more` to review more apps first. Rounds chosen with `more` stay applied and share one restart and one check at the end. Check calls, messages, connectivity, camera, notifications and other essential functions. Choose `undo` to reverse supported actions from every round since the last restart, or `ok` to continue. Each additional round needs a new review.

Keep the session folder and the backups under `~/.debloat-kit` (or `DEBLOAT_HOME`). From the session folder, run `.\rollback-1.bat "SERIAL"` on Windows or `sh rollback-1.sh "SERIAL"` on macOS/Linux for round one. Replace the number with the intended round and SERIAL with the original serial from `adb devices`. Unnumbered scripts cover all rounds. Review the commands before use. Downloaded apps may need manual reinstallation. ADB recovery requires a reachable, authorized device.

### 5. `restore` - undo

After an interruption, reconnect the same phone and check **History**. **Outcome unknown** means the tool could not record the result. Check the app on the phone before trying recovery. Current installation status alone cannot establish what the interrupted run did. For a missing system app, review the targeted restore command below. For downloaded apps use the original store. If a backup is damaged, keep it and check History or another backup from that phone.

```bash
# What did this phone have removed?
debloat android restore --list

# Put everything recorded as removed back
debloat android restore --all

# Put back specific packages
debloat android restore com.google.android.apps.photos com.facebook.katana

# Reinstall using a backup file (for example on a new computer)
debloat android restore --backup ~/.debloat-kit/backups/backup-android-R58M123ABC-20261225T101500.json
```

- `restore --all` and `restore --backup FILE` only touch packages listed as removed; they never remove anything.
- `restore <package>` accepts any package name and skips packages that are already installed for user 0 (`[already installed]`).
- Restored apps come back at their factory version; open Play Store > Manage apps > Updates to update them again.
- Reboot after restoring if a feature still acts up.
- `restore` exits non-zero if any package could not be restored (`[failed] <package>: <message>`).

---

## Profiles, `--only`, and `--exclude`

| Profile | What it selects |
| --- | --- |
| `--profile minimal` | Only preinstalled, safe-rated ads and analytics. The current catalog covers Xiaomi MSA and MIUI Analytics. |
| `--profile safe` (default) | Excludes advanced and expert choices. Review each suggested action. |
| `--profile advanced` | Also offers advanced and expert choices. Protected apps stay locked. |

On Android, both `plan` and `apply` accept `--category NAME`. Repeat the flag to include any of the named categories. A package must also match the profile and any `--only` list. Exclusions always win. An unknown category stops the command. Use `debloat android scan --json` to see the category of each installed catalog app.

The minimal profile uses the `ads` category. It can return an empty plan, especially on other manufacturers' phones. Even with `--only`, minimal skips user-installed apps. Review the plan and use the suggested apply command to keep the same filters.

`unsafe` and `never` packages are never selected. On top of that, a hard-coded guard refuses core packages (System UI, Settings, Phone, Play services, Play Store, WebView, providers, Wi-Fi/network stack, firmware prefixes, and more) even if a catalog entry were wrong or you passed `--only`.

```bash
# Preview only preinstalled ads and analytics
debloat android plan --profile minimal

# Preview safe social or media apps, keeping Netflix
debloat android plan --category social --category media --exclude com.netflix.mediaclient

# Just one optional package, preview then apply
debloat android plan --profile advanced --only com.samsung.android.game.gamehome
debloat android apply --profile advanced --only com.samsung.android.game.gamehome

# Safe plan, but keep YouTube and Gmail
debloat android plan --profile safe --exclude com.google.android.youtube --exclude com.google.android.gm
debloat android apply --profile safe --exclude com.google.android.youtube --exclude com.google.android.gm

# Machine-readable plan for review or scripting
debloat android plan --profile safe --json
```

- `--only` and `--exclude` are repeatable.
- `--only` must use catalog package names; an unknown package is rejected with an error. It does not upgrade a rating: `--only com.google.android.apps.photos` still needs `--profile advanced`.
- `--exclude` always wins over `--only` and the profile.
- Android package names are **case-sensitive**; copy them from `scan`.

Multiple phones connected? Add `--device <serial>` to `scan`, `plan`, `apply`, and `restore` (the serial is shown by `debloat android doctor` or `adb devices`).

### Undo turned off, muted or limited apps later

In the browser page or the phone app, open **History** and choose **Undo** beside the app. It works after the restart check is finished. One **Undo** reverses every open change to that app, newest first, so it returns to how it was before Debloat Kit changed it. If Android refuses, the change stays listed so you can try again.

**Undo** needs the app to be installed. Changes made with version 2.2.0 or earlier have no saved undo data in History; on a computer, use the rollback script from that session. A change that Android only partly accepted is listed as **Failed** without **Undo**.

### Apps that came back

System updates and app stores can reinstall packages. When a package Debloat Kit removed is installed again, `scan` and `plan` list it under "came back" with the date it was removed (`--json` adds a `came_back` list). Review it before removing it again.

### Save and load your choices

```bash
debloat android plan --profile advanced --save my-phone.json
debloat android apply --from-file my-phone.json
```

`plan --save` saves the packages the review offers to remove. Use a UTF-8 JSON file of at most 512,000 bytes with integer version `1`. A protected or never-remove package, or an installed package that nothing describes, rejects the entire import. Packages this phone does not have, and packages this phone's review keeps (for example the app set as default for calls or texts), are skipped and listed at the top of the review.

`--from-file` and `--only` combine their choices. Profile and category restrictions still apply, and `--exclude` wins. An empty or unmatched list adds no choices. Review and confirm every removal. On a computer, the browser page has **Save choices** and **Load choices** on the Android review too. A file lists apps to remove, so ticked background limits are not saved. Loading only ticks apps. The phone app cannot open or save these files.


---

## Wireless debugging (Android 11+)

If you prefer not to use a cable, or your USB port is flaky:

1. Phone and computer must be on the same Wi-Fi network.
2. On the phone: **Developer options > Wireless debugging** > on.
3. Tap **Pair device with pairing code** and keep the popup open.
4. On the computer (first time only), enter the 6-digit code from the popup:
   ```bash
   debloat android pair 123456
   ```
   Debloat Kit finds the phone on the network, pairs, and connects. If it says no phone was found, type the address from the popup: `debloat android pair 192.168.1.50:37123 123456`.
5. Next time, connect without pairing:
   ```bash
   debloat android connect
   debloat android doctor
   ```
   If the phone is not found, add the address under "IP address & Port": `debloat android connect 192.168.1.50:37891`.
   The device appears as `192.168.1.50:37891  device`.
6. Run Debloat Kit normally. If more than one device is listed, add `--device 192.168.1.50:37891`.

In the local UI (`debloat ui`), open **Connect wirelessly** on the device screen, enter the pairing code (first time only), and choose **Pair and connect**. Addresses found on the network are filled in for you. Plain `adb pair` / `adb connect` also work.

Notes:

- The IP and **connect** port stay the same only while Wireless debugging stays on; after a reboot or toggle they may change, so reconnect with `debloat android connect`.
- The pairing port from step 3 is used only for pairing.
- Keep the phone unlocked while pairing.
- Some public/corporate Wi-Fi networks block device-to-device traffic; use a home network or hotspot.
- A VPN on the computer can hide the phone from discovery and block the connection. Turn it off while connecting.

---

## Restoring apps

For the full session use its rollback script from the session directory. Replace SERIAL with the original identifier printed by adb devices. The scripts check the target and undo the latest changes first. Use rollback-2 instead of rollback to undo only round 2.

    .\rollback.bat "SERIAL"           # Windows
    sh rollback.sh "SERIAL"           # macOS or Linux

If Android is stuck at startup and ADB still works, run rollback and reboot. A factory reset erases user data. Store settings and home shortcuts can require manual recovery. Check the comments in the script.

Three ways to restore, in order of convenience:

| Situation | Command |
| --- | --- |
| Removed with Debloat Kit on this computer | `debloat android restore --all` |
| Want only some apps back | `debloat android restore com.pkg.one com.pkg.two` |
| New computer, or reinstalled the tool | `debloat android restore --backup <path-to-backup.json>` |

`debloat android restore --list` shows everything recorded for the connected phone. If you have a backup file but no `state.json`, `--backup` reads the `removed` list from the file. Backups written by the Windows side are rejected with a clear error.

What if even `restore` fails? Use the manual command (next section) while the phone is connected:

```bash
adb shell cmd package install-existing --user 0 com.google.android.apps.photos
```

If that also fails, the package may not exist on this firmware build (anymore), or was not a system app on this phone. Your fallbacks are the Play Store (for normal apps) and, as a last resort, a factory reset - which brings back every preinstalled app.

---

## Doing it manually (without Debloat Kit)

Everything the tool does can be done by hand. This is useful to understand what is happening and for emergency fixes. Commands are the same on Windows/macOS/Linux once `adb` is in `PATH`.

```bash
# 1. Confirm the phone is connected and authorized
adb devices

# 2. List packages for user 0 (all of them)
adb shell pm list packages --user 0

# On Windows PowerShell, filter with Select-String:
adb shell pm list packages --user 0 | Select-String "facebook|samsung"
# On macOS/Linux:
adb shell pm list packages --user 0 | grep -E "facebook|samsung"

# 3. Remove one app for user 0
adb shell pm uninstall -k --user 0 com.facebook.katana


# 4. Restore it
adb shell cmd package install-existing --user 0 com.facebook.katana

# 5. Verify
adb shell pm list packages --user 0 | Select-String "com.facebook.katana"
```

Safety notes for manual commands:

- The output `Success` means removed for user 0. `Failure [DELETE_FAILED_INTERNAL_ERROR]` or `Failure [not installed for 0]` means the phone refused or it wasn't installed for user 0.
- **Never run `pm uninstall` on a package without knowing what it is.** Use Debloat Kit's catalog (`debloat android scan --all` shows ratings for catalog matches) or look the package up before removing it.
- **Never uninstall the launcher, Play services (`com.google.android.gms`), Play Store (`com.android.vending`), System UI, Settings, Phone, WebView, or anything starting with `com.android.providers`, `com.android.wifi`, `com.android.networkstack`, `com.qualcomm`, `com.mediatek`, or `org.codeaurora`.**
- If you removed your only launcher by accident and the phone still has USB debugging on, `adb shell cmd package install-existing --user 0 <launcher package>` from a computer can rescue it. Without USB debugging, a factory reset is the usual way out.
- Disabling an app (Settings > Apps > App info > Disable) is an alternative for some apps, but it is not equivalent: disabled apps can still receive updates and may re-enable after OS updates, and some cannot be disabled.

---

## No PC? Other Shizuku apps

Without a computer, use the [Debloat Kit phone app](#phone-app). **Canta** is a separate project that also removes apps for user 0 through Shizuku, with its own catalog and restore option. Shizuku stops at every restart in both cases. The removal mechanism is the same user-0 uninstall, so the same safety rules apply: remove only what you understand, and use the app's own restore option or a factory reset if something breaks.

---

## What to keep: OEM and carrier notes

The catalog is deliberately conservative, but "safe for the OS" still might mean "an app you use". Think twice before removing:

| Area | Keep these | Why |
| --- | --- | --- |
| **Samsung** | `com.samsung.android.app.spage` etc. are rated `safe`/`advanced`; keep Bixby packages if you use Bixby, Game Launcher/Game Booster if you play games. Keep Knox/Secure Folder (`com.samsung.knox.securefolder` is rated `unsafe`) if you use Secure Folder or a work profile. Keep Samsung Internet, Messages, Calendar, Notes, Wallet, Wearable, Health if they are your defaults or hold your data. | Samsung features are tied together; e.g. removing a default SMS/browser app without replacing it leaves a gap. |
| **Xiaomi / Redmi / POCO** | `com.miui.securitycenter` and `com.miui.home` are rated `never`; leave them alone. `com.xiaomi.account` is `unsafe` (Mi Cloud, Find Device). Keep `com.xiaomi.mipicks` (GetApps) on China-ROM phones where it is the app store. | MIUI/HyperOS depends on its security center and launcher; GetApps is the store on China ROMs. |
| **Google / Pixel** | Google Photos is `advanced` because on Pixel it is the default gallery - install another gallery before removing it. Google (`com.google.android.googlequicksearchbox`) powers Assistant, Discover, voice search and the home-screen search bar. Keep the Pixel Launcher and call-screening features (not in the catalog). | Removing the default gallery or search leaves empty/default slots in the UI. |
| **Carrier phones** | Carrier apps, "carrier settings", and services tied to VoLTE, Wi-Fi calling, or visual voicemail. | Carrier packages are not in the catalog and Debloat Kit will not touch them. Removing them manually can break calling/SMS on some networks. |
| **Any phone** | Your only launcher, keyboard, dialer, SMS app, camera, gallery; banking/2FA apps' dependencies; MDM/work-profile packages; password managers. | You will notice these missing, and some can lock you out of the phone or accounts. |

Other OEMs (Huawei/Honor, OPPO, vivo, Realme, OnePlus, Motorola, Sony, Nothing, etc.): the catalog contains generic (`"oems": ["any"]`) entries such as Facebook, Microsoft Office mobile apps, Google media apps, and Amazon apps, plus Samsung- and Xiaomi-specific entries. OEM-specific packages for other brands will show as `unknown` under `scan --all` and will **not** be removed - the tool errs on the side of caution.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `debloat` is not recognized / command not found | The Python scripts folder is not on `PATH`. | Run `python -m debloat ...` from the repo folder, or add your Python scripts folder to `PATH`. |
| `error: ADB not found...` or `[FAIL] ADB not found.` | `adb` is not on `PATH` and the `ADB` variable is not set. | Finish [Step 1](#step-1---install-adb-platform-tools); reopen the terminal; check `adb version`. |
| `adb` works in one terminal but not in the one running Debloat Kit | Environment variables are per-terminal. | Open a new terminal after `setx`, or set `$env:ADB = "C:\platform-tools\adb.exe"` in the current PowerShell window. |
| `error: No Android device found...` | Cable/mode/driver/USB debugging. | Unlock the phone, replug, choose "File transfer" mode, try another USB port/cable; on Windows install the OEM USB driver; `adb kill-server` then `adb devices`. |
| `Device ... is unauthorized` | The RSA prompt was not accepted. | Unlock the phone, accept **Allow USB debugging?**; if no prompt appears, **Developer options > Revoke USB debugging authorizations**, replug, and accept again. |
| `Device ... is offline` | Connection glitch or phone rebooting. | Replug the cable, unlock the phone, `adb kill-server`, retry. |
| `Multiple devices connected: ... Choose one with --device SERIAL.` | More than one phone or an emulator is connected. | Add `--device SERIAL` (from `adb devices`) to the command, or disconnect the others. |
| `error: Device '...' is not connected.` | Wrong `--device` serial. | Copy the serial exactly from `adb devices`. |
| `error: Unknown package(s) in --only: ...` | Typo or package not in the catalog. | Copy the exact package name from `scan`. Only catalog packages can be planned/applied. |
| `[failed] <package>: Failure [DELETE_FAILED_INTERNAL_ERROR]` | The package is protected by the firmware, is a device admin, or cannot be removed for user 0. | Skip it. Trying to force it needs root - out of scope and unsafe. |
| `[failed] <package>: Failure [not installed for 0]` | Already removed, or not installed for this user. | Nothing to do; it is already gone for user 0. |
| Phone feels broken after `apply` (a feature/app is missing) | Something useful was removed. | Run `debloat android restore --all` (or restore the specific package), reboot, test again. |
| `restore --all` says "Nothing to restore." | No removals recorded for this phone/serial (different computer, or `state.json` cleared). | Use `restore --backup <file>` from `~/.debloat-kit/backups/`, or the manual `install-existing` command. |
| `[failed]` during `restore` | Package not on this firmware, or USB dropped. | Replug and retry; try the manual `cmd package install-existing`; Play Store for normal apps; factory reset as a last resort. |
| Phone booted to a black screen / no launcher (manual removal only) | Launcher was removed by hand. | With USB debugging still enabled: `adb shell cmd package install-existing --user 0 <launcher-package>` from a PC. Otherwise a factory reset is usually needed. |
| Battery not charging / phone very warm during `apply` | Usually unrelated; ADB work is light. | Pause, let the phone cool, keep it away from launchers/optimizers. |
| PowerShell: `input` prompt looks stuck in some IDE terminals | `apply` waits for typing `apply`. | Run in a normal PowerShell or terminal window and follow the review prompts. |

---

## FAQ

**Do I need root?**
No. Debloat Kit uses only the normal ADB shell commands available with USB debugging.

**Does it void my warranty or trip Knox?**
It does not unlock the bootloader, flash anything, or root the phone, so it does not trip Samsung's Knox warranty fuse by itself. That said, OEMs and carriers have their own warranty terms about software changes; check yours if warranty matters to you. The tool only changes what is installed for your user, and everything it removes is restorable.

**Will Android updates still work?**
Removing packages for user 0 does not modify the system partition, so updates generally install fine. Two things to expect:
- Major OS upgrades can **bring removed apps back** (the new system image re-registers them for user 0). Run `scan` and `plan` again after a big update.
- If you removed critical components manually (outside the catalog), an update can fail. Debloat Kit's guard and catalog are designed to avoid that; stick to the catalog.

**Does it free storage?**
It depends. The factory APK stays on the system partition. Keep data retains data and cache, so free space may barely change.

**Will battery life improve?**
Maybe, slightly, if removed apps were waking in the background. Do not expect dramatic gains, and be skeptical of tools that promise them.

**Does it remove bloatware for all users on the phone?**
No - user 0 only. Guest profiles, secondary users, or a work profile are unaffected. To remove bloatware for all users on Android, you would need root or OEM-specific provisioning, which is out of scope.

**What happens to my data in a removed app?**
Each round defaults to **Keep data** (`-k`). **Delete data** permanently erases the selected apps’ data and cache. Recovery records contain no app data. A successful reinstall confirms package presence for user 0. You may need to sign in again.

**Can I use Debloat Kit on a second phone?**
Yes. Removals are recorded per device serial, so each phone has its own list and backups. If two phones are connected at once, choose one with `--device`.

**I ran `apply` but some apps are still on the phone.**
Check the `[failed]` lines and the backup's `failed` list. Apps that appear under a different package name than expected, or that are installed outside user 0, are not touched. Run `debloat android scan --all` and look at the package names.

**Does a factory reset keep my changes?**
No. A factory reset wipes user 0 completely and restores every preinstalled app. Re-run `debloat android apply` after setting the phone up again.

**Is there a GUI?**
Yes. Run `debloat ui`, or open the Windows, macOS or Linux app, for a browser page that only your computer can reach. It does everything the CLI does: choose the phone, review and remove apps, restore from **History**, and turn on ad blocking. The CLI stays available for scripting, with `--json` output.

**Why is app X missing from the catalog?**
The catalog only lists packages that were reviewed. New packages arrive through pull requests and issues. Run `debloat android scan --all` to see the full package name and open an issue with the name, what the app does, and why you think it should be rated `safe` or `advanced`. [CONTRIBUTING.md](../CONTRIBUTING.md) lists what to include.

---

## Manual package reference

The full catalog lives in [`debloat/data/android_packages.json`](../debloat/data/android_packages.json) (70 entries: 34 `safe`, 25 `advanced`, 2 `unsafe`, 9 `never`). Run `debloat android scan` to see which of them are installed on your phone. Highlights:

| Package | App | Rating |
| --- | --- | --- |
| `com.facebook.katana` | Facebook | `safe` |
| `com.facebook.orca` | Messenger | `safe` |
| `com.facebook.appmanager` / `com.facebook.services` / `com.facebook.system` | Facebook support services | `safe` |
| `com.instagram.android` | Instagram | `safe` |
| `com.microsoft.office.word` / `excel` / `powerpoint` / `outlook` | Microsoft Office mobile apps | `safe` |
| `com.microsoft.skydrive` | OneDrive | `safe` |
| `com.linkedin.android` | LinkedIn | `safe` |
| `com.netflix.mediaclient` | Netflix | `safe` |
| `com.spotify.music` | Spotify | `safe` |
| `com.amazon.mShop.android.shopping` / `com.amazon.avod.thirdpartyclient` / `com.amazon.kindle` | Amazon Shopping, Prime Video, Kindle | `safe` |
| `com.amazon.appmanager` | Amazon Appstore | `advanced` |
| `com.google.android.youtube` / `com.google.android.apps.youtube.music` / `com.google.android.videos` | YouTube, YouTube Music, Google TV | `safe` |
| `com.google.android.apps.magazines` | Google News | `safe` |
| `com.google.android.apps.podcasts` | Google Podcasts | `safe` |
| `com.google.android.apps.tachyon` | Google Meet | `safe` |
| `com.google.android.apps.maps` | Google Maps | `safe` |
| `com.google.android.gm` | Gmail | `safe` |
| `com.google.android.apps.docs` | Google Drive | `safe` |
| `com.google.android.apps.googlevoice` | Google Voice | `safe` |
| `com.google.android.apps.photos` | Google Photos | `advanced` |
| `com.google.android.apps.wellbeing` | Digital Wellbeing | `advanced` |
| `com.google.android.projection.gearhead` | Android Auto | `advanced` |
| `com.google.android.googlequicksearchbox` | Google (Assistant/search) | `advanced` |
| `com.samsung.android.app.spage` / `voc` / `app.tips` | Samsung Free, Members, Tips | `safe` (Samsung) |
| `com.samsung.android.bixby.agent` / `bixby.wakeup` | Bixby Voice, Voice Wake-Up | `advanced` (Samsung) |
| `com.samsung.android.game.gamehome` / `gametools` / `gos` | Game Launcher, Game Booster, Game Optimizing Service | `advanced` (Samsung) |
| `com.samsung.android.scloud` / `com.sec.android.app.sbrowser` / `com.samsung.android.messaging` / `email.provider` / `calendar` / `app.notes` / `spay` / `oneconnect` / `app.watchmanager` / `com.sec.android.app.shealth` | Samsung Cloud, Internet, Messages, Email, Calendar, Notes, Wallet, SmartThings, Wearable, Health | `advanced` (Samsung) |
| `com.samsung.knox.securefolder` | Secure Folder | `unsafe` (Samsung) |
| `com.miui.msa.global` / `com.miui.analytics` | MSA, MIUI Analytics | `safe` (Xiaomi) |
| `com.xiaomi.mipicks` / `com.mi.globalbrowser` / `com.miui.player` / `com.miui.videoplayer` / `com.xiaomi.glgm` | GetApps, Mi Browser, Mi Music, Mi Video, Xiaomi Games | `advanced` (Xiaomi) |
| `com.xiaomi.account` | Xiaomi Account | `unsafe` (Xiaomi) |
| `com.miui.securitycenter` / `com.miui.home` | Security, System Launcher | `never` (Xiaomi) |
| `com.android.systemui` / `com.android.settings` / `com.android.phone` / `com.google.android.gms` / `com.android.vending` / `com.google.android.webview` / `com.android.webview` | Core system and Google services | `never` |

To see the exact reason for any entry, run `debloat android plan --profile advanced` with only that package installed, or read the JSON file.

---

Back to the [guide hub](guide.md) · Windows guide: [windows.md](windows.md) · [README](../README.md)

## Ad blocking

```bash
debloat android ads plan --device SERIAL
debloat android ads apply --device SERIAL
debloat android ads restore --device SERIAL
```

Requires Android 9 (API 28) or later and an authorized ADB connection. This sets
**device-wide** Private DNS, including other Android users; it is separate from
app removal for user 0. Apply previews the change and asks you to type `apply`.
`--yes` skips that prompt. Use `--server dns.example.org` on plan and apply to
choose a DNS-over-TLS provider; use `--replace` on apply to replace existing custom
DNS intentionally. Restore first before switching an active Debloat Kit target.

The default provider is [AdGuard public DNS](https://adguard-dns.io/en/public-dns.html).
DNS queries go to your chosen provider. Filtering blocks matching domain requests,
not every ad: YouTube and similar apps can serve ads from their content domains.
VPNs or apps using their own DNS may bypass it. A blocked or unreachable resolver
can break apps or internet access. The verification checks stored settings, not
network reachability or filtering effectiveness.

If connectivity breaks, open Settings > Network & Internet (or Connections) >
Private DNS > Automatic. Reconnect with USB if wireless ADB is unavailable. A later
restore will report any manual change it cannot safely overwrite; the original
values remain in the state file for inspection.

Restore puts back exact original values, deleting settings that were absent. It
preserves later changes you made yourself. If apply or restore was interrupted,
retry restore; the saved record remains until restoration is verified. Commands
support `--json`; combine JSON apply with `--yes`.
