# Reliability Fixes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** Complete. Merged in PR 1, with review fixes in PR 2.

**Goal:** Make plan, apply and restore truthful and resilient before a UI is built on them.

**Architecture:** Keep the current platform modules. Add small pure helpers for command hints and undo status, then change the apply and restore loops to record every outcome. The shared engine and run lock belong to the next plan.

**Tech Stack:** Python standard library, `unittest`, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-25-debloat-ui-design.md`, Part 1. Parts 2 to 5 each get their own plan.

**Baseline:** commit `af46b08`, 56 tests passing. That commit already corrected the README catalog counts.

## Global Constraints

- Python 3.9 or later; no runtime dependencies.
- Ratings and hard-coded guards must not be weakened. `--only` never upgrades a rating.
- Undo values are exactly `automatic`, `manual` and `uncertain`.
- Existing JSON keys, state files and backup files stay readable. New keys are additive.
- Tests use fakes. Never run `apply` or `restore` against the developer's PC or a real phone.
- Work on branch `fix/reliability`. Do not push without the user's approval.

## Review Focus

1. Ctrl+C during a removal: the current app's real status is checked and the rest are marked not attempted (Task 4).
2. The phone disconnects and ADB returns an error instead of raising: stop, do not fail every remaining app (Task 4).
3. The rescan after a timeout also fails: record a failure with unknown status, never a success (Task 4).
4. The phone reports no system packages: skip apps by default instead of assuming undo works (Task 3).
5. A wireless device serial contains spaces or parentheses: quote it in the suggested command (Task 1).

## Files

| File | Responsibility |
| --- | --- |
| `debloat/hints.py` (new) | Build the suggested apply command |
| `debloat/undo.py` (new) | Undo constants and display labels |
| `debloat/{android,windows}/planner.py` | Undo status and selection rules |
| `debloat/{android,windows}/commands.py` | Output, apply and restore loops |
| `debloat/android/adb.py`, `debloat/windows/system.py` | Backend behaviour |
| `debloat/windows/catalog.py`, `debloat/data/windows_apps.json` | `data_warning` |
| `debloat/state.py` | `not_attempted` in new backups |
| `.github/workflows/tests.yml` (new) | CI |

---

### Task 1: Keep selections in the suggested command

**Files:** Create `debloat/hints.py`, `tests/test_hints.py`. Modify both `commands.py` files (`cmd_plan`).

**Interfaces:** Produces `apply_command(platform: str, args) -> str`.

- [x] **Step 1: Write failing tests**

```python
import unittest
from types import SimpleNamespace

from debloat.hints import apply_command


class ApplyCommandTests(unittest.TestCase):
    def test_default(self):
        args = SimpleNamespace(profile="safe", only=None, exclude=None)
        self.assertEqual(apply_command("windows", args), "debloat windows apply")

    def test_all_options(self):
        args = SimpleNamespace(profile="advanced", only=["a.b", "c.d"], exclude=["e.f"], device="S1")
        self.assertEqual(
            apply_command("android", args),
            "debloat android apply --device S1 --profile advanced --only a.b --only c.d --exclude e.f",
        )

    def test_quotes_unusual_serial(self):
        args = SimpleNamespace(profile="safe", only=None, exclude=None, device="adb-X (2)._tcp")
        self.assertEqual(apply_command("android", args), 'debloat android apply --device "adb-X (2)._tcp"')
```

Add one CLI test per platform. Plan with `--exclude` naming one of two installed safe apps, then assert the output contains `apply --exclude <that ID>`.

- [x] **Step 2:** Run `python -m unittest tests.test_hints -v`. Expected: import error for `debloat.hints`.
- [x] **Step 3:** Implement `apply_command`. Leave a value bare when it fully matches `[A-Za-z0-9._:+-]+`; otherwise wrap it in double quotes. Omit the default `safe` profile. Use the helper in both `cmd_plan` functions.
- [x] **Step 4:** Run `python -m unittest discover -s tests -t .`. Expected: `OK`.
- [x] **Step 5:** Commit: `fix: keep plan options in suggested apply command`.

### Task 2: Show undo status and data warnings on Windows

**Files:** Create `debloat/undo.py`. Modify Windows `catalog.py`, `planner.py`, `commands.py` and `windows_apps.json`. Test in `tests/test_windows.py`.

**Interfaces:** Produces:
- `undo.AUTOMATIC = "automatic"`, `undo.MANUAL = "manual"`, `undo.UNCERTAIN = "uncertain"`
- `undo.LABELS: dict[str, str]`
- `windows.planner.undo_status(entry: WindowsApp) -> str`
- `WindowsApp.data_warning: str = ""`

- [x] **Step 1: Write failing tests**

```python
def test_undo_status(self):
    self.assertEqual(undo_status(self.catalog["Microsoft.BingNews"]), "automatic")
    self.assertEqual(undo_status(self.catalog["Microsoft.GetHelp"]), "manual")
    self.assertEqual(undo_status(self.catalog["Dropbox.Dropbox"]), "automatic")

def test_plan_shows_undo_and_data_warning(self):
    host = FakeHost(appx=["Microsoft.GetHelp", "Microsoft.MicrosoftStickyNotes"])
    payload = self.plan_json(host, ["--profile", "advanced"])
    rows = {row["id"]: row for row in payload["planned"]}
    self.assertEqual(rows["Microsoft.GetHelp"]["undo"], "manual")
    self.assertIn("Back up", rows["Microsoft.MicrosoftStickyNotes"]["data_warning"])
    with patch("builtins.input", side_effect=EOFError):
        _, out, _ = self.run_with(host, ["windows", "apply", "--profile", "advanced"])
    self.assertIn("Undo: manual reinstall from the Microsoft Store", out)
    self.assertIn("Warning: Back up", out)
```

The first test goes in `WindowsPlannerTests`, the second in `WindowsCliTests`.

- [x] **Step 2:** Run `python -m unittest tests.test_windows -v`. Expected: import error for `undo_status`.
- [x] **Step 3:** Implement. Classic apps are automatic; Store apps are automatic only with a `store_id`. Print undo and warning lines in both `plan` and the `apply` confirmation. Exact copy:
  - `automatic`: `Undo: automatic restore available`
  - `manual`: `Undo: manual reinstall from the Microsoft Store`
  - `uncertain`: `Undo: may not be restorable`
  - Sticky Notes: `Back up or sync your notes first. Removing the app can delete notes stored on this PC.`
- [x] **Step 4:** Run the full suite. Expected: `OK`.
- [x] **Step 5:** Commit: `feat(windows): show undo status and data warnings`.

### Task 3: Protect Android data and user-installed apps

**Files:** Modify Android `adb.py`, `planner.py`, `commands.py`. Test in `tests/test_android.py`.

**Interfaces:**
- Consumes: `undo` constants and labels from Task 2.
- Produces: `android.planner.undo_status(package: str, system: set[str]) -> str`; `build_plan(..., system: set[str] | None = None)`, where `None` disables the user-installed check.

- [x] **Step 1: Write failing tests**

```python
def test_uninstall_fallback_keeps_data(self):
    adb = RecordingShellAdb([proc("Failure"), proc("Success")])
    ok, _ = adb.uninstall_user("SERIAL", "com.facebook.katana")
    self.assertTrue(ok)
    self.assertEqual(
        adb.calls[1],
        ("cmd", "package", "uninstall", "-k", "--user", "0", "com.facebook.katana"),
    )

def test_user_installed_app_needs_explicit_selection(self):
    entries = [make_entry("com.test.a")]
    plan = build_plan(entries, {"com.test.a"}, system=set())
    self.assertFalse(plan[0].planned)
    self.assertEqual(plan[0].skip_reason, "not preinstalled - select it with --only")
    plan = build_plan(entries, {"com.test.a"}, system=set(), only={"com.test.a"})
    self.assertTrue(plan[0].planned)
    self.assertEqual(undo_status("com.test.a", set()), "uncertain")
    self.assertEqual(undo_status("com.test.a", {"com.test.a"}), "automatic")
```

Extend `FakeAdb` with `system=None` and `system_packages(serial)`, which returns `system`, or every originally installed package when it is `None`. Add a CLI test with `system=set()`: the default JSON plan is empty, and `--only com.facebook.katana` plans it with `undo == "uncertain"`. Update any existing fallback assertion that expects no `-k`.

- [x] **Step 2:** Run `python -m unittest tests.test_android -v`. Expected: the new tests fail.
- [x] **Step 3:** Implement. Apply the user-installed check last, after protection, selection, exclusion and rating. Add `--user 0` to the `system_packages` query. Show undo status in plan text, plan JSON and the apply confirmation.
- [x] **Step 4:** Run the full suite. Expected: `OK`.
- [x] **Step 5:** Commit: `fix(android): protect app data and user-installed apps`.

### Task 4: Keep applying after a failure

**Files:** Modify both `commands.py` files, `windows/system.py`, `state.py`. Test in both platform test files.

**Interfaces:** Produces backup key `not_attempted: list[dict]`, holding records in the same shape as `planned`. `remove_appx` now raises `WinHostError` on timeout instead of returning `False`.

- [x] **Step 1:** Extend the fakes. `FakeHost` gets `uninstall_raise: dict[str, BaseException]`; `FakeAdb` gets the same for packages. Raise the mapped exception after recording the call. `FakeAdb` also gets `disconnect_on: str | None`: for that package, empty `device_list` and return `(False, "error: device not found")`.
- [x] **Step 2: Write failing tests**

| Test | Setup | Required result |
| --- | --- | --- |
| `test_apply_continues_after_timeout` (both) | First of two apps raises the platform error and stays installed | Exit 1; first in `failed`, second in `removed` |
| `test_timeout_but_app_gone_is_removed` (both) | App raises and is absent on rescan | Exit 0; app in `removed` and state |
| `test_timeout_and_rescan_fails` (both) | App raises, then inventory raises | Exit 1; in `failed`; error contains `status unknown` |
| `test_disconnect_stops_apply` (Android) | First of three apps disconnects the phone | One uninstall call; one `failed`; two `not_attempted`; output contains `Phone disconnected` |
| `test_ctrl_c_records_status` (both) | First of two apps raises `KeyboardInterrupt` and stays installed | Exit 130; first in `failed`; second in `not_attempted` |

- [x] **Step 3:** Run both platform test modules. Expected: the new tests fail.
- [x] **Step 4:** Implement these rules:
  - Catch only `AdbError` or `WinHostError` as an app failure. Rescan, and count the app as removed only when it is confirmed absent.
  - After any Android failure, check that the serial is still listed with state `device`. If not, stop.
  - On `KeyboardInterrupt`, reconcile the current app, record the rest as not attempted, save, then re-raise.
  - Let `StateError` stop the run. Nothing more may be removed when it cannot be recorded.
  - Save the backup and state after each app. The summary includes the not-attempted count.
- [x] **Step 5:** Run the full suite. Expected: `OK`.
- [x] **Step 6:** Commit: `fix: record every apply outcome and continue after failures`.

### Task 5: Make restore resilient

**Files:** Modify both `commands.py` files (`cmd_restore`). Test in both platform test files.

**Interfaces:** Consumes the fake exception pattern from Task 4. Add `install_raise` to both fakes, keyed by Store ID, winget ID or package.

- [x] **Step 1: Write failing tests**

| Test | Setup | Required result |
| --- | --- | --- |
| `test_restore_continues_after_timeout` (both) | First of two recorded apps raises | Exit 1; second restored; state keeps only the first |
| `test_restore_saves_after_each_app` (both) | First restores; second raises `KeyboardInterrupt` | Exit 130; state keeps only the second |
| `test_restore_prints_reason` (Windows) | `install_fail` for News | Output contains `Reason: Store install failed` |
| `test_restore_stops_on_disconnect` (Android) | Phone disconnects on the first of two | One install call; both stay in state; output contains `Phone disconnected` |

- [x] **Step 2:** Run both platform test modules. Expected: the new tests fail.
- [x] **Step 3:** Implement. Save state immediately after each change. Convert platform errors to that app's failure. Keep the Windows manual link and print `Reason: <message>` below it.
- [x] **Step 4:** Run the full suite. Expected: `OK`.
- [x] **Step 5:** Commit: `fix: make restore continue and save progress`.

### Task 6: Documentation and CI

**Files:** Create `.github/workflows/tests.yml`. Modify `README.md`, `CHANGELOG.md`, `docs/android.md`, `docs/windows.md`, `tests/test_catalog.py`.

- [x] **Step 1:** Add `test_readme_counts_match_catalogs`. Build these strings from the loaded catalogs and assert that each appears in `README.md`:
  - `{total} catalog packages: {safe} `safe`, {advanced} `advanced`, {unsafe} `unsafe`, {never} `never``
  - `{total} catalog apps: {appx} Store (Appx) packages + {win32} classic Win32 apps; {safe} `safe`, {advanced} `advanced`, {never} `never``
- [x] **Step 2:** Run `python -m unittest tests.test_catalog -v`. Expected: PASS, because the baseline counts are correct. Temporarily change one README count, confirm the test fails, then change it back.
- [x] **Step 3:** Update the docs. Explain the three undo statuses, the data warning, `not_attempted`, and that user-installed Android apps need `--only`. Replace the README's fixed unit test number with "Unit tests". Add an `Unreleased` changelog section.
- [x] **Step 4:** Add the workflow. Trigger on `push` and `pull_request`, with `permissions: contents: read`. Matrix: `ubuntu-latest` and `windows-latest`, Python `3.9` and `3.14`. Run `python -m unittest discover -s tests -t .`.
- [x] **Step 5:** Run the full suite, then `python -m debloat windows plan` (read-only). Expected: `OK`, and an undo line for each planned app.
- [x] **Step 6:** Commit: `ci: test on Windows and Linux and document undo status`.

CI is verified only after the user approves a push and the workflow passes on GitHub.
