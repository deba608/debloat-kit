# Android Phone App (APK) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An APK that runs the existing Python Android engine and browser page on the phone itself, with Shizuku providing `adb shell` rights.

**Architecture:** Chaquopy embeds `debloat/`. A new `LocalAdb` (subclass of `Adb`) sends shell commands to a Shizuku UserService through a Kotlin bridge object. The existing local server and page run in a WebView in "phone mode". The guided workflow gains a phone path: the person chooses when to restart, and the health check resumes from a saved file after the restart.

**Tech Stack:** Python 3.10+ (stdlib only, `unittest`), Kotlin, Android Gradle Plugin, Chaquopy, Shizuku API (`dev.rikka.shizuku:api`, `dev.rikka.shizuku:provider`), GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-28-android-apk-design.md`

## Global Constraints

- Android 11 and newer only: `minSdk 30`. ABIs `arm64-v8a` and `armeabi-v7a`.
- Application ID `io.github.deba608.debloatkit`, app name "Debloat Kit".
- `versionName` = `version` in `pyproject.toml`.
- No third-party Python packages. Chaquopy Python version pinned (3.11, the newest Chaquopy runtime supporting armeabi-v7a).
- The app makes no network calls of its own. The `INTERNET` permission exists only so the WebView can reach `127.0.0.1`; cleartext is allowed for `127.0.0.1` only; any other URL opens in the phone's browser.
- Desktop behavior does not change. Every existing test keeps passing: `python -m unittest discover -s tests -t .`
- Commit straight to `main`, one commit per task, by path. Never stage the user's unrelated changes (`debloat/ui/api.py` and `tests/test_ui_api.py` may already be modified: commit only the hunks this plan adds, or ask the user first). No AI attribution in commits.
- Copy rules (PRODUCT.md): plain, calm, says what changes and how to undo it.

## Review Focus

1. **Shizuku stops mid-round** (person stops it, or it crashes). Expect `AdbError` with a plain message, the round's undo data already saved, no crash. Test: Task 2 `test_bridge_failure_becomes_adb_error`.
2. **The app is killed after changes but before the restart answer.** Expect the next open to ask the health question. Test: Task 4 `test_pending_saved_before_restart_prompt`.
3. **Pending-check file is corrupt or from another version.** Expect it to be ignored with a note, never a crash, never a removal. Test: Task 3 `test_corrupt_pending_is_ignored`.
4. **The reboot command fails** (`svc power reboot` refused). Expect a message asking the person to restart by hand; the pending check stays. Test: Task 4 `test_reboot_failure_keeps_pending`.
5. **A pending check exists and the person starts a new review.** Expect the health question first; no new removals until it is answered. Test: Task 5 `test_pending_check_comes_first`.

---

### Task 1: Never remove the app itself or Shizuku

**Files:**
- Modify: `debloat/android/planner.py` (`PROTECTED_EXACT`)
- Test: `tests/test_android.py`

**Interfaces:**
- Produces: `is_protected("io.github.deba608.debloatkit") is True`, `is_protected("moe.shizuku.privileged.api") is True`.

- [ ] **Step 1: Write the failing test** `test_phone_app_and_shizuku_are_protected`: both names return `True` from `is_protected`, and `build_plan(..., only={both})` marks neither as planned.
- [ ] **Step 2: Run it, expect FAIL:** `python -m unittest tests.test_android -k protected`
- [ ] **Step 3: Add both package names to `PROTECTED_EXACT`.**
- [ ] **Step 4: Run the full suite, expect PASS:** `python -m unittest discover -s tests -t .`
- [ ] **Step 5: Commit** `feat(android): protect the phone app and Shizuku from removal`

### Task 2: `LocalAdb`, the shell bridge on the Python side

**Files:**
- Create: `debloat/android/local.py`
- Test: `tests/test_local_adb.py`

**Interfaces:**
- Consumes: `Adb`, `AdbError`, `Device` from `debloat/android/adb.py`.
- Produces:
  - Bridge protocol (duck-typed; Kotlin implements it in Task 6): `bridge.exec(command: str, timeout_ms: int)` returns an object with `exitCode: int`, `stdout: str`, `stderr: str`; raises on failure. `bridge.ready() -> bool`.
  - `SERIAL = "local"`
  - `class LocalAdb(Adb)`: `__init__(self, bridge, timeout: int = 30)`; `executable = "adb"`; `available() -> bool` (= `bridge.ready()`); `run(*args, check=True, timeout=None) -> subprocess.CompletedProcess`; `devices() -> list[Device]`; `reboot() -> None`; `pair`, `connect`, `discover` raise `AdbError("Not available on the phone app")`.
  - `run` forms: `("-s", "local", "shell", command)` runs `command`; `("version",)` returns stdout `"Debloat Kit phone bridge"`; `("devices",)` returns `"List of devices attached\nlocal\tdevice\n"`. Anything else (including `reboot` and `wait-for-device`) raises `AdbError`.
  - `reboot()` runs `svc power reboot` through the bridge and raises `AdbError` if the exit code is not 0.

- [ ] **Step 1: Write failing tests** with a `FakeBridge` recording commands:
  - `test_shell_forwards_command_string`: `adb.shell("local", "pm", "list", "packages")` sends exactly `"pm list packages"` and returns its stdout.
  - `test_only_known_forms_are_accepted`: `run("-s", "local", "reboot")`, `run("wait-for-device")`, `run("-s", "other", "shell", "id")` each raise `AdbError`.
  - `test_devices_is_this_phone`: one `Device` with serial `"local"`, state `"device"`.
  - `test_version_for_guided_prepare`: `adb.version()` contains `"phone bridge"`.
  - `test_bridge_failure_becomes_adb_error`: bridge raises `RuntimeError("binder died")`; `adb.shell(...)` raises `AdbError` whose text says Shizuku stopped and to start it again.
  - `test_timeout_passed_in_ms`: `run(..., timeout=5)` calls `exec(cmd, 5000)`.
  - `test_reboot_reports_refusal`: exit code 1 from `svc power reboot` raises `AdbError`.
  - `test_wireless_calls_refused`: `pair`, `connect`, `discover` raise `AdbError`.
- [ ] **Step 2: Run, expect FAIL** (`ModuleNotFoundError`): `python -m unittest tests.test_local_adb`
- [ ] **Step 3: Implement `debloat/android/local.py`.** No import of Chaquopy's `java` module: the bridge is passed in. Convert the bridge result to `subprocess.CompletedProcess(args, exitCode, stdout, stderr)`; honour `check` the same way `Adb.run` does.
- [ ] **Step 4: Run, expect PASS**, then the full suite.
- [ ] **Step 5: Commit** `feat(android): add LocalAdb for running on the phone through Shizuku`

### Task 3: Saved pending check

**Files:**
- Create: `debloat/android/pending.py`
- Modify: `debloat/android/actions.py` (split `restart`; add `Actions.resume`)
- Test: `tests/test_pending.py`

**Interfaces:**
- Consumes: `Actions` (`successes`, `_undo`, `_buckets`, `info`, `folder`), `state.home_dir()`.
- Produces:
  - `pending_path() -> Path` = `state.home_dir() / "android" / "pending.json"`
  - `save(actions: Actions, report_round: int, options: dict, restored: list[str] | None = None) -> None`: atomic write (reuse `state._write_json`) of `{"version": 1, "folder", "info", "successes", "undo", "buckets", "report_round", "options", "restored"}`. `options` holds `o1` and `o2` from `choose`. Sets in `info` are stored as `{"__set__": [sorted items]}`.
  - `load() -> dict | None`: `None` when missing; `None` plus a renamed file `pending.bad.json` when unreadable or `version != 1`.
  - `clear() -> None`
  - `Actions.resume(adb, device, saved: dict) -> Actions` (classmethod): rebuilds an `Actions` without calling `_save([])`, so the rollback scripts stay intact.
  - `Actions.restart()` keeps its current behavior but is split into `_reboot_and_wait()` and `after_boot()` (the OEM bucket step after the boot). `restart()` calls both.

- [ ] **Step 1: Write failing tests:**
  - `test_round_trip_keeps_undo_data`: build `Actions` from the fake phone used in `tests/test_guided.py`, apply one removal, `save`, `load`, `Actions.resume`; `successes`, `_undo`, `_buckets` and `info` (including its sets) are equal to the originals.
  - `test_resume_does_not_reset_rollback_scripts`: `rollback.sh` has the same bytes before and after `Actions.resume`.
  - `test_corrupt_pending_is_ignored`: write `"{"` to `pending.json`; `load()` returns `None` and `pending.bad.json` exists. Same for `"version": 2`.
  - `test_restart_still_reboots_on_desktop`: existing `FakeAdb` sees `reboot` then `wait-for-device`, and `after_boot` runs (existing restart tests keep passing unchanged).
- [ ] **Step 2: Run, expect FAIL:** `python -m unittest tests.test_pending`
- [ ] **Step 3: Implement `pending.py` and the `Actions` changes.**
- [ ] **Step 4: Run, expect PASS**, then the full suite.
- [ ] **Step 5: Commit** `feat(android): save and resume the restart check`

### Task 4: Phone path in the guided workflow

**Files:**
- Modify: `debloat/android/guided.py`
- Test: `tests/test_guided_phone.py`

**Interfaces:**
- Consumes: `LocalAdb.reboot()` (Task 2); `pending.save/load/clear`, `Actions.resume`, `Actions.after_boot` (Task 3).
- Produces:
  - `phone(adb) -> bool`: `isinstance(adb, LocalAdb)`.
  - `workflow(adb, device, folder, args=None)`: same signature; branches on `phone(adb)`.
  - `resume(adb, device, saved: dict)`: generator. Calls `actions.after_boot()`, then the health check, then optimization and the report, the same as the desktop tail after `actions.restart()`. Ends with the `DONE` text for phones. To share code, move that tail out of `workflow` into `_after_restart(adb, device, actions, info, folder, a4, options, report_round)` (a generator returning the final message or `""`), used by both.
  - `health_check(actions, folder, on_phone=False, options=None, report_round=1)`.
  - Constants: `PHONE_RESTART` (restart prompt text), `RESTARTING = "Restarting the phone. After it starts, start Shizuku and open Debloat Kit to finish the check."`, `PHONE_DONE = "When you are finished, you can stop Shizuku."`, `PHONE_LATER = "Changes stay. The check waits: restart the phone when you can, then open Debloat Kit."`, `REBOOT_FAILED = "The phone did not restart. Restart it yourself, then open Debloat Kit to finish the check."`

Phone behavior (desktop unchanged):
- Checkpoint successful actions during apply and preserve outstanding undo data after partial recovery. Before the `restart` prompt is yielded: `pending.save(...)` with every round since the last restart.
- `restart` prompt text: `PHONE_RESTART` ("Restart your phone now to finish? Debloat Kit closes during the restart. After it, start Shizuku and open Debloat Kit."), same choices `restart`, `more`, `stop`; no folder or rollback-file text.
- `restart`: `adb.reboot()`, then return `RESTARTING`. On `AdbError`, return `REBOOT_FAILED` (pending kept).
- `more`: as desktop; pending is saved again after the next apply with all rounds.
- `stop`: return `PHONE_LATER` (pending kept).
- Health `ok`: `pending.clear()`, continue the tail.
- Health `undo`: `actions.recover()`, `pending.clear()`, return "Restored. Restart your phone to finish." (no automatic restart).
- Health `undo tier`: `actions.recover(tier)`, `pending.save(..., restored=tier)`, `adb.reboot()`, return `RESTARTING` (or `REBOOT_FAILED`).
- `screens(adb, device, actions, approved, tap=True)` gains `tap`; the phone path calls it with `tap=False`, which skips every `uiautomator` and `input tap` command and returns the written steps ("Open {path} and turn off {label}") for the existing `manual` prompt. Desktop calls are unchanged.
- Modify also: `debloat/android/screens.py`.
- Final message uses `PHONE_DONE` instead of `DONE`. No "Session files in {folder}" or "rollback files" text in any phone prompt.

- [ ] **Step 1: Write failing tests** (use `LocalAdb` with a fake bridge that answers like `tests.test_survey.Phone`):
  - `test_pending_saved_before_restart_prompt`: after `apply`, when the `restart` prompt is yielded, `pending.load()` is not `None` and lists the removed package.
  - `test_restart_reboots_once_and_stops`: answer `restart`; the bridge saw `svc power reboot` once; the generator returns `RESTARTING`; no `wait-for-device`.
  - `test_reboot_failure_keeps_pending`: reboot exit code 1; returns `REBOOT_FAILED`; pending still there.
  - `test_stop_keeps_pending`: answer `stop`; returns `PHONE_LATER`; pending still there.
  - `test_resume_ok_clears_pending`: `resume(...)` first yields the `health` prompt; `ok` clears pending.
  - `test_resume_undo_restores_every_round`: two rounds via `more`, restart, `resume`, `undo`; both packages get `cmd package install-existing`; pending cleared.
  - `test_resume_undo_tier_restarts_again`: `undo tier` restores only that tier, saves pending with `restored`, reboots.
  - `test_phone_prompts_have_no_pc_text`: no yielded text contains "USB", "rollback.", "Session files" or a folder path.
  - `test_screens_never_tap_on_phone`: no bridge command starts with `input tap` or `uiautomator`.
- [ ] **Step 2: Run, expect FAIL:** `python -m unittest tests.test_guided_phone`
- [ ] **Step 3: Implement** the branches and `_after_restart` extraction.
- [ ] **Step 4: Run, expect PASS**, then the full suite. `tests/test_guided.py` must pass unchanged.
- [ ] **Step 5: Commit** `feat(android): phone path for restart and check in the guided flow`

### Task 5: Phone mode for the API, page and a Python entry point

**Files:**
- Create: `debloat/phone.py`
- Modify: `debloat/ui/api.py`, `debloat/ui/static/js/main.js`, `debloat/ui/static/js/views.js`
- Test: `tests/test_phone_mode.py`, `tests/test_ui_static.py`

**Interfaces:**
- Consumes: `LocalAdb` (Task 2), `guided.resume`, `pending.load` (Tasks 3–4).
- Produces:
  - `Api(..., phone: bool = False)`. In phone mode:
    - `/api/devices` returns `{"devices": [<one android row for "local", stage "ready">], "wireless": [], "system": "android", "phone": true}`. No Windows row; `make_host` is never called.
    - `/api/adb-install`, `/api/adb-folder`, `/api/adb-wireless` return 400 "Not available on the phone app."
    - `/api/android` start: if `pending.load()` returns data, run `guided.resume(adb, device, saved)` instead of a new `workflow`.
    - Error text: "Stopped. {exc}" (no folder path).
  - `debloat.phone.start(bridge, home: str) -> str`: sets `os.environ["DEBLOAT_HOME"] = home`, builds `Api(threading.Event(), make_adb=lambda: LocalAdb(bridge), phone=True)`, starts `make_server` on a daemon thread with no idle exit, returns `http://127.0.0.1:<port>/#<launch token>`.
  - `/api/history` in phone mode adds `"note": "Clearing Debloat Kit's storage in Android Settings deletes this history. Restore works only while this history exists."`; the page shows it above the list.
  - Page: when `/api/devices` says `phone: true`, select the one phone automatically, hide the ADB setup guide, the Windows device and the Quit button, and label the device "This phone".

- [ ] **Step 1: Write failing tests:**
  - `test_devices_in_phone_mode_is_this_phone_only` (fake bridge; asserts `phone` is `true`, one row, `make_host` not called).
  - `test_adb_setup_routes_refused_in_phone_mode` (each returns 400).
  - `test_pending_check_comes_first`: save a pending file, call `/api/android` start; first page kind is `health`.
  - `test_phone_errors_have_no_folder_path`.
  - `test_history_note_in_phone_mode`.
  - `test_start_returns_loopback_url` for `debloat.phone.start` (tempdir home, fake bridge; URL starts with `http://127.0.0.1:`; `DEBLOAT_HOME` set; then shut the server down).
  - In `tests/test_ui_static.py`: the page source handles a `phone` flag (string check, the same style as the existing static tests).
- [ ] **Step 2: Run, expect FAIL:** `python -m unittest tests.test_phone_mode tests.test_ui_static`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run, expect PASS.** Then the full suite, and `python -m tests.browser_smoke` if Playwright is installed (desktop page unchanged).
- [ ] **Step 5: Commit** `feat(ui): phone mode for the local page and API`

### Task 6: Android project (Gradle, Shizuku service, setup screen, WebView)

**Files:**
- Create: `android/settings.gradle.kts`, `android/build.gradle.kts`, `android/gradle.properties`, Gradle wrapper, `android/app/build.gradle.kts`
- Create: `android/app/src/main/AndroidManifest.xml`, `res/xml/network_security_config.xml`, `res/values/strings.xml`
- Create: `android/app/src/main/aidl/io/github/deba608/debloatkit/IShellService.aidl`
- Create: `android/app/src/main/java/io/github/deba608/debloatkit/{ShellService.kt, ShellResult.kt, ShizukuBridge.kt, SetupActivity.kt, MainActivity.kt}`
- Create: `.github/workflows/android.yml`
- Modify: `.gitignore` (`android/.gradle/`, `android/build/`, `android/app/build/`, `android/local.properties`, `*.jks`)

**Interfaces:**
- Consumes: `debloat.phone.start(bridge, home)` (Task 5); bridge protocol (Task 2).
- Produces:
  - `IShellService.exec(String command, long timeoutMs): ShellResult` (parcelable `exitCode`, `stdout`, `stderr`); `ShellService` runs `/system/bin/sh -c command` in the Shizuku UserService process, kills it on timeout.
  - `ShizukuBridge` (Kotlin class passed to Python): `exec(command: String, timeoutMs: Long): ShellResult`, `ready(): Boolean`. Binds the UserService through `Shizuku.bindUserService`; throws `IllegalStateException` when Shizuku is not running or permission is missing.
  - `SetupActivity` (launcher): states "Shizuku not installed" (buttons to Shizuku's GitHub releases and F-Droid pages, opened in the browser), "Shizuku not running" (three steps to start it with Wireless debugging), "Allow Debloat Kit" (permission request). Rechecks in `onResume` and on Shizuku binder listeners. Goes to `MainActivity` when ready.
  - `MainActivity`: starts Chaquopy, calls `debloat.phone.start` on a background thread when attaching a WebView. Reuse the process-wide server and issue a fresh single-use login URL on reattach, loads the URL in a WebView. `shouldOverrideUrlLoading`: keep only the server's exact origin inside the WebView. Open user-selected external HTTPS links in the browser and block other schemes and remote subresources. Returns to `SetupActivity` when the Shizuku binder dies.
  - Chaquopy source: `../debloat` copied into the Python source set by a Gradle `Sync` task, excluding `__pycache__/` and bytecode. Include Windows modules imported by the shared API, catalog JSON and all static assets.
  - `versionName` read from `../pyproject.toml`; `versionCode` = major*10000 + minor*100 + patch.
- `android.yml`: on push and pull request touching `android/**`, `debloat/**`; JDK 17; `./gradlew assembleDebug`; upload the debug APK as an artifact (14 days).

- [ ] **Step 1: Scaffold the Gradle project** with the manifest (`minSdk 30`, `INTERNET` only, Shizuku `provider` entry, `networkSecurityConfig` allowing cleartext for `127.0.0.1` only).
- [ ] **Step 2: Build:** `cd android && ./gradlew assembleDebug`. Expected: `BUILD SUCCESSFUL`, APK in `app/build/outputs/apk/debug/`. If no Android SDK is installed locally, push and use the `android.yml` run as the check.
- [ ] **Step 3: Add the AIDL, `ShellService`, `ShizukuBridge`, both activities.** Build again: `BUILD SUCCESSFUL`.
- [ ] **Step 4: Check that the APK carries the engine:** `unzip -l app/build/outputs/apk/debug/*.apk | grep -c "android_packages"` prints at least `1` (Chaquopy packs Python sources into an asset zip; inspect that zip if the direct grep finds nothing).
- [ ] **Step 5: Commit** `feat(android): add the phone app project with Shizuku bridge`

### Task 7: Release, download page and docs

**Files:**
- Modify: `.github/workflows/release.yml` (new `android` job; `preview` and `publish` `needs` it)
- Modify: `tools/publish.sh` (`apk="DebloatKit-$TAG-android.apk"` in checksum check, release notes table, download verify, upload)
- Modify: `website/overrides/download.html` (Android button and checksum link), `docs/android.md` ("Phone app" section), `README.md` (one line in downloads), `CHANGELOG.md`
- Test: `tests/test_release.py`

**Interfaces:**
- Consumes: Task 6 Gradle project.
- Produces: release asset `DebloatKit-<tag>-android.apk` and `DebloatKit-<tag>-android.apk.sha256` (same checksum format as the others: `<hex>  <name>`).
- `android` job: `ubuntu-24.04`, JDK 17, `assembleRelease` signed from secrets `ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD`. On pull requests and dry runs with no secrets, build unsigned and name the artifact the same, so `preview` still rehearses. On a real publish, a missing secret fails the job.

- [ ] **Step 1: Write the failing test** in `tests/test_release.py` (same style as its existing checks): `publish.sh` lists the `-android.apk` asset and its `.sha256` in all four places, and `release.yml` `publish.needs` includes `android`.
- [ ] **Step 2: Run, expect FAIL:** `python -m unittest tests.test_release`
- [ ] **Step 3: Implement the workflow, script, page and docs changes.** Docs say: Android 11 or newer; install Shizuku; start it with Wireless debugging (again after every restart); allow installs from the browser; the app never removes itself or Shizuku; removed apps come back from History; clearing the app's storage loses its History.
- [ ] **Step 4: Run, expect PASS**, then the full suite, and `mkdocs build --strict` if MkDocs is installed.
- [ ] **Step 5: Commit** `feat(release): ship the Android app with each release`

### Task 8: Signing key and first device check (the user)

Not code. Hand these to the user in order:

- [ ] **Step 1:** Create the release key (keep the file and passwords safe; losing it means users must uninstall to update):
  `keytool -genkeypair -v -keystore debloat-kit.jks -alias debloatkit -keyalg RSA -keysize 4096 -validity 10000`
- [ ] **Step 2:** Add the four secrets in GitHub → Settings → Secrets and variables → Actions (`ANDROID_KEYSTORE_BASE64` is the base64 of the `.jks` file).
- [ ] **Step 3:** On one phone with Android 11+, install the debug APK from the `android.yml` run and check: setup screens; remove one Safe app; Stop at the restart prompt, reopen, see the check; restart from the app, start Shizuku, reopen, answer "undo", app is back; Private DNS on and off; links open in the browser.
- [ ] **Step 4:** Run Release (dry run first) and confirm the APK and its checksum appear.
