# Android app (APK) design

Date: 2026-12-28
Status: draft, waiting for approval (builder check done)

## Intent

Let people debloat an Android phone from the phone itself, with no PC, no cable and no root. Today Debloat Kit runs on a computer and drives the phone over ADB. The phone app must keep every promise the desktop app makes (PRODUCT.md): only reviewed catalog apps, nothing changes before the person confirms, everything can be undone, core system packages are refused.

Why: many people who need debloating own no PC, or cannot get ADB working. A phone app reaches them, but only if it is exactly as safe as the desktop app. One set of safety rules for both is the point.

## Goals

- One APK, attached to every GitHub release next to the Windows and macOS downloads.
- Works on the phone it is installed on, through Shizuku, with the shell rights `adb shell` has.
- Same catalog, same safety rules, same removal and restore commands as the desktop app, from the same Python code.
- Same four areas as the desktop page: this phone, Apps, History, Block ads.
- History and undo stored on the phone.

## Non-goals

- Root mode.
- Play Store listing (later, maybe; not now).
- Fetching catalog updates from the internet. The catalog ships inside the APK and updates with each release.
- Controlling other phones or Windows PCs from the phone.
- Starting Shizuku for the person. The app explains how; Shizuku does it.

## Anti-goals (failure even if it "works")

- The phone app removes anything the desktop app would refuse, or the rules drift between the two.
- The app can remove itself or Shizuku (removing Shizuku mid-run strands the person).
- Any change happens without the review-and-confirm step.
- The app makes network calls of its own.

## Constraints

- Shizuku runs commands as the `shell` user (uid 2000), the same rights as `adb shell`. `pm uninstall -k --user 0`, `cmd package install-existing`, `pm list packages` and `settings put global private_dns_*` all work at that level.
- Starting Shizuku without a PC needs Wireless debugging: Android 11 or newer. On Android 7 to 10 Shizuku must be started from a PC after every restart, and every removal round ends with a restart, so the phone app supports **Android 11 and newer only** (`minSdk 30`). Older phones keep using the desktop app.
- Desktop Android removal is not the simple `/api/review` → `/api/apply` path: `Api._apply` refuses Android, and all removal runs through the guided workflow (`/api/android` → `debloat/android/guided.py`), which restarts the phone, asks a health question and can undo the round. The phone app must keep that flow, adapted to a restart that also ends the app and Shizuku.
- Chaquopy embeds CPython in the APK. The project needs Python 3.10 or newer and has no third-party dependencies, so only the standard library and `debloat/` go in.
- The APK will be signed with a release key the maintainer creates. The key lives in GitHub Actions secrets, never in the repo.

## Approaches considered

1. **Embed the Python engine with Chaquopy (picked).** Reuse `debloat/` as is: catalog, `planner.py` protected list, `policy.py`, engine, `ui/api.py`. Add one small runner that sends shell commands to Shizuku instead of `adb`. Trade-off: APK about 25 to 35 MB and a slower first start, but one brain, one test suite.
2. **Port the engine to Kotlin.** Small native APK (about 5 MB), but every safety rule exists twice and must be tested twice. Rejected: drift between the two copies is the main way the phone app could remove something unsafe.
3. **Built-in ADB client (LADB style) instead of Shizuku.** No second app to install, but pairing is harder for non-technical people and the client is a large piece of code to maintain. Rejected for now.

The user picked approach 1.

## Design

### How the pieces fit

```
Android app (Kotlin)
 ├─ Setup screen (native)      checks Shizuku, asks permission
 ├─ ShellService (Shizuku UserService, runs as shell uid)
 │     exec(argv) -> exit code, stdout, stderr
 ├─ Chaquopy Python runtime
 │     debloat/  (unchanged engine, catalog, ui server)
 │     debloat/android/local.py  LocalAdb: Adb  -> calls ShellService
 └─ WebView  ->  http://127.0.0.1:<port>  (the existing page, phone mode)
```

### Shell bridge

- Kotlin side: a Shizuku UserService (AIDL) running as the shell user with one call, `exec(String command, long timeoutMs)`, returning exit code, stdout and stderr. It runs the command with `sh -c`, exactly as `adb shell` does. The engine already sends whole command strings (`Adb.shell` joins its arguments; `Actions`, `survey` and `screens` pass command lines; settings values go through `shlex.quote`), so the phone app has the same quoting and the same exposure as the desktop app, no more.
- Python side: new `debloat/android/local.py` with `LocalAdb`, a subclass of `Adb` (`debloat/android/adb.py`). `LocalAdb.run` handles these forms and refuses everything else with `AdbError`:
  - `-s <serial> shell <command>`: run `<command>` through the service.
  - `version`: return a fixed "Debloat Kit phone bridge" line, so `guided.prepare` works.
  - `devices`: one line for the serial `local` in state `device`.
  - `-s <serial> reboot` and `wait-for-device`: never reached on the phone (see "Phone flow"); refused if called.
- It returns a `subprocess.CompletedProcess`, so the rest of the engine does not change. Calls go to Kotlin through Chaquopy's `java` module.
- `LocalAdb.devices()` returns exactly one `Device` with state `device` and serial `local`, filled by `hydrate()` as today. `available()` is true when Shizuku is running and permission is granted. `pair`, `connect` and `discover` raise `AdbError("Not available on the phone app")`.
- Timeouts and failures map to `AdbError`, exactly as `Adb.run` does for a missing or stuck `adb`.

### Phone flow: restart and check

The guided workflow stays the source of truth. On the phone, three steps change:

1. **Restart: the app asks, the person decides.** Where the desktop restarts the phone by itself, the phone app asks: "Restart your phone now to finish? After the restart, start Shizuku and open Debloat Kit." with the same choices the desktop offers (`restart`, `more`, `stop`).
   - **Restart:** the app saves the pending check to disk, then restarts the phone through the shell (`svc power reboot`).
   - **More:** remove another group first; one restart covers all groups, as on the desktop.
   - **Stop:** no restart now. The changes stay, and the pending check is saved. The next time the app opens, it asks the check question before anything else.
2. **Check after the restart: the person approves or reports a problem.** On the next open (Shizuku running), the app loads the saved check and asks the existing health question: everything works (`ok`) or something is wrong (`undo`). `undo` restores every group since the last restart, as on the desktop. The person can also open History later and restore any single app.
3. **Settings screen tapping (`screens.py`) is off on the phone.** It would tap over the app itself. Those steps are shown as written instructions instead (the existing `manual` prompt).

Saving the pending check: a small JSON file in `DEBLOAT_HOME` with the rounds since the last restart (packages, the undo commands `Actions` already records, and the step reached). `guided.workflow` gains a way to start at the health check from that file. Desktop behavior does not change.

Leaving the app mid-round: `Session.should_exit` stops the server after 120 s without a heartbeat. On the phone the server lives as long as the app process, and an in-progress round is saved at each prompt, so the person can come back to it.

### Desktop-only output in phone mode

- `rollback.sh` and `rollback.bat` are still written (harmless, used by nothing on the phone). Undo on the phone goes through the History screen and the saved check.
- Messages that point to "Session files in {folder}" or say "turn off USB debugging" are replaced in phone mode. Turning off debugging would stop Shizuku; the last step says "You can stop Shizuku now" instead.

### Safety additions (shared, so the desktop gets them too)

- Add the app's own package (`io.github.deba608.debloatkit`) and Shizuku (`moe.shizuku.privileged.api`) to `PROTECTED_EXACT` in `debloat/android/planner.py`. Refused even when named.
- No other rule changes. The phone app gets `is_protected`, ratings and the review step from the same code.

### Screens

1. **Setup (native, Kotlin).** Shown until Shizuku is running and permission is granted. States: Shizuku not installed (link to its GitHub release and F-Droid pages), installed but not running (three steps to start it with Wireless debugging, with a note for Android 10 and older), running but no permission (button that asks). Rechecks when the app comes back to the front. Shown again if Shizuku stops while the app is open.
2. **Main page (WebView).** If a saved check is waiting (see "Phone flow"), it opens on that question first. The existing page from `debloat/ui/static`, served by the existing Python server on `127.0.0.1`, random port, with the existing token exchange. A new phone mode in the UI session:
   - The Devices area shows only "This phone" (model and Android version). No USB, pairing, Wi-Fi or Windows options.
   - Apps, History and Block ads work as on the desktop.
   - The page is already responsive down to 39rem, so no new layout is needed; fix only what breaks on a real phone.
3. **Links** in the page that point outside (`https://...`) open in the phone's browser, not inside the WebView.

### Storage

- `DEBLOAT_HOME` is set to the app's private files folder before the Python engine starts. `state.json`, backups and `settings.json` live there.
- History is per phone and separate from any desktop history of the same phone.
- Android's "Clear storage" for the app, or uninstalling it, deletes history. The removed apps stay on the phone (removal is per user), but the app no longer lists them for Restore. The History screen says this in one line. A backup export (share sheet) is left to a later release.

### Build and release

- New Gradle project in `android/` at the repo root. Kotlin, Android Gradle Plugin, Chaquopy plugin, Shizuku API library (`dev.rikka.shizuku:api` and `provider`).
- The Python source set points at the repo's `debloat/` package, so the APK always carries the same code and JSON the desktop build carries. The `windows/` subpackage and desktop launcher code may be excluded to save space.
- `versionName` comes from `pyproject.toml`; `versionCode` is derived from it.
- `minSdk 30`, `targetSdk` the current stable level. ABIs: `arm64-v8a` and `armeabi-v7a` (x86_64 only if the emulator test job needs it).
- New job in `.github/workflows/release.yml`: JDK 17, Gradle `assembleRelease`, sign with the key from secrets, upload `debloat-kit-<version>-android.apk` and its SHA-256 next to the other files.
- Website download area gets an Android button; `docs/android.md` gets a "Phone app" section (install Shizuku, start it, install the APK, allow unknown apps).

### Testing

- Python: unit tests for `LocalAdb` with a fake bridge (argv forwarding, refusal of non-shell commands, timeout and error mapping, `devices()`), and a test that the two new packages are protected. These run in the existing pytest suite on CI.
- Python: the phone flow in `guided.py` with a fake bridge: the restart prompt never calls `reboot` on its own, `stop` saves the pending check, a new workflow started from the saved file asks the health question first, and `undo` restores every round since the last restart.
- Python: phone mode in `ui/api.py` and the session (device list, refused pairing routes) through the existing `test_ui_api.py` style.
- Android: a CI build of the debug APK on every push that touches `android/` or `debloat/`. No device tests in CI.
- Manual check before the first release, on one real phone with Android 11 or newer: setup flow, remove a Safe app, restore it, Private DNS on and off, reboot with Shizuku stopped.

## Decided by the user

- Shizuku, not root and not a built-in ADB client.
- Restart: the app asks; the person restarts now, removes more first, or stops. After the restart the person approves (everything works) or reports a problem, which undoes the round.
- Python engine inside the APK (Chaquopy), not a Kotlin port.
- Screens: setup, Apps (preview and confirm), History with Restore, Block ads switch.
- GitHub releases only, catalog bundled, no network use.

## My calls (the user can change them)

- Reuse the existing browser page in a WebView instead of new native screens. Reason: same UI, same API, same tests; only setup is native because it must work before Python can do anything.
- Application ID `io.github.deba608.debloatkit`, app name "Debloat Kit".
- Protect the app itself and Shizuku in the shared planner.
- Android project lives in `android/` in this repo, built in the same release workflow.
- Android 11 and newer only (`minSdk 30`).
- Shell commands run through `sh -c`, as `adb shell` does.
- Rollback scripts still written but unused on the phone; desktop-only messages replaced in phone mode.

## Left to the builder

- Chaquopy, AGP and Kotlin versions, and the Python version Chaquopy bundles (3.10 or newer).
- AIDL details of the shell service.
- How the Kotlin side starts and stops the Python server (a foreground thread in the activity is enough; no background service).
- Compose or views for the single setup screen.
