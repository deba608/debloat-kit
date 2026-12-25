# Shared Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move scan, plan, apply and restore out of the printing code so the CLI and the UI run the same logic.

**Architecture:** Each platform gets a small backend adapter with the same methods. One runner owns the apply and restore loops, saves state, and reports progress as events. The CLI prints those events; the UI will show them.

**Tech Stack:** Python standard library, `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-25-debloat-ui-design.md`, Part 2, plus the Part 3 selection rules.

**Status:** Complete on `feat/shared-engine`, including review fixes: `run_apply` takes IDs and reviews them under the lock, an outcome is reported even when saving fails, and saving retries while Windows has the file open.

**Prerequisite:** `fix/reliability`, including its review fixes, is merged or is the base of this branch.

## Global Constraints

- Python 3.9 or later; no runtime dependencies.
- CLI text, JSON keys, exit codes, state files and backup files do not change. The only addition is the "already running" error.
- Existing tests pass without edits, except imports and patch targets.
- Ratings and guards stay in the planners. The engine never bypasses `build_plan`.
- Tests use fakes. Never run `apply` or `restore` against the developer's PC or a real phone.
- Work on branch `feat/shared-engine`. Do not push without the user's approval.

## Review Focus

1. An empty selection: today `build_plan(only=set())` selects every safe app. The engine must reject it (Task 2).
2. An app disappears or changes between review and apply: reject the whole run before removing anything (Task 2).
3. The process is killed mid-run: the lock must not block the next run (Task 3).
4. A backup file in the history folder is damaged: skip it and show the rest (Task 5).
5. The progress listener raises an error: finish recording the current app before the error continues (Task 3).

## Files

| File | Responsibility |
| --- | --- |
| `debloat/engine/__init__.py` | Public exports |
| `debloat/engine/model.py` | Data types and errors |
| `debloat/engine/windows.py`, `android.py` | Platform backends |
| `debloat/engine/runner.py` | Apply and restore loops |
| `debloat/engine/lock.py` | One run at a time |
| `debloat/engine/history.py` | Read past removals |
| `debloat/{android,windows}/commands.py` | Argument handling and printing only |
| `tests/fakes.py` | `FakeAdb` and `FakeHost`, moved from the platform tests |

---

### Task 1: Freeze the current CLI output

**Files:** Create `tests/fakes.py`, `tests/test_cli_output.py`, `tests/golden/*.txt`. Modify both platform test files to import the fakes.

**Interfaces:** Produces `tests.fakes.FakeAdb`, `tests.fakes.FakeHost` and `tests.fakes.run_cli(argv)`, with their current behaviour.

- [x] **Step 1:** Move the fakes and `run_cli`. Run `python -m unittest discover -s tests -t .`. Expected: `OK`, same test count.
- [x] **Step 2:** Write `test_cli_output.py`. For each case, compare exit code, stdout and stderr with a golden file, after replacing the temporary folder with `<HOME>` and timestamps with `<TIME>`. Cases, for both platforms:
  - `plan`, `plan --json` and `scan`, with safe, advanced and protected apps installed
  - `apply --yes`: full success, one failure, one timeout, Ctrl+C
  - `apply` aborted at the prompt
  - `restore --all`: success, one failure, already installed
  - Android only: disconnect during `apply` and during `restore`
- [x] **Step 3:** Generate the golden files from the current code with `UPDATE_GOLDEN=1`. Read each one and confirm that it matches the case. Without that variable, a missing golden file fails the test.
- [x] **Step 4:** Run the suite twice. Expected: `OK` both times.
- [x] **Step 5:** Commit: `test: freeze CLI output before engine extraction`.

### Task 2: Data types and platform backends

**Files:** Create `engine/__init__.py`, `model.py`, `windows.py`, `android.py`, `tests/test_engine_plan.py`.

**Interfaces:** Produces:

```python
@dataclass(frozen=True)
class Target:
    platform: str        # "windows" or "android"
    device_id: str
    label: str
    info: dict

@dataclass(frozen=True)
class AppItem:
    id: str              # app ID or Android package
    kind: str            # "appx", "win32" or "android"
    name: str
    vendor: str
    category: str
    rating: str
    reason: str
    version: str
    undo: str            # a debloat.undo constant
    data_warning: str
    selectable: bool     # rating is safe or advanced, and not protected
    preselected: bool
    locked_reason: str   # empty when selectable

class SelectionError(DebloatError): ...   # .ids: list[str]

class Backend(Protocol):
    target: Target
    def items(self) -> list[AppItem]: ...
    def review(self, ids: list[str]) -> list[AppItem]: ...
    def remove(self, item: AppItem) -> tuple[bool, str]: ...
    def is_present(self, item: AppItem) -> bool | None: ...   # None means unknown
    def prepare_restore(self, records: list[dict]) -> list[dict]: ...  # reads inventory, fills names
    def restore(self, record: dict) -> tuple[str, str, str]: ...   # (status, message, link)
    def connected(self) -> bool: ...
    def record(self, item: AppItem) -> dict: ...              # current state-file shape

class WindowsBackend:  # __init__(self, host: WindowsHost)
class AndroidBackend:  # __init__(self, adb: Adb, device: Device)
```

- [x] **Step 1: Write failing tests**

| Test | Required result |
| --- | --- |
| `test_preselected_rules` | News (safe Store) is ticked. Dropbox (safe classic) and Xbox (advanced) are selectable but not ticked. Microsoft Store is locked. |
| `test_android_preselected_rules` | Facebook is ticked when preinstalled. When user-installed, it is selectable, not ticked, and `undo == "uncertain"`. |
| `test_review_rejects_empty_selection` | `review([])` raises `SelectionError` |
| `test_review_rejects_locked_unknown_and_missing` | A protected, an uncatalogued and an uninstalled ID each raise `SelectionError`, with that ID in `.ids` |
| `test_review_returns_exact_selection` | Two valid IDs return exactly those two items, in catalog order |
| `test_empty_inventory_is_unknown` | `is_present` returns `None` when the inventory is empty or raises |

- [x] **Step 2:** Run `python -m unittest tests.test_engine_plan -v`. Expected: import error for `debloat.engine`.
- [x] **Step 3:** Implement. `review` re-reads the inventory, calls `build_plan` with `profile="advanced"` and the given IDs, then requires every ID to be planned. Move the logic of both `_status_after_error` functions into `is_present`.
- [x] **Step 4:** Run the full suite. Expected: `OK`.
- [x] **Step 5:** Commit: `feat(engine): add platform backends and safe selection`.

### Task 3: Apply runner and run lock

**Files:** Create `engine/runner.py`, `engine/lock.py`, `tests/test_engine_run.py`.

**Interfaces:** Produces:

```python
@dataclass(frozen=True)
class Event:
    type: str      # "started", "app_started", "app_done" or "finished"
    index: int     # zero-based; -1 for run-level events
    total: int
    app_id: str
    name: str
    status: str    # "removed", "restored", "already_installed", "manual", "failed" or ""
    message: str
    link: str      # Store search link for a manual restore

class RunInterrupted(KeyboardInterrupt): ...   # .result: RunResult

@dataclass
class RunResult:
    done: list[dict]
    failed: list[dict]
    not_attempted: list[dict]
    stopped: str          # "", "user", "disconnected" or "interrupted"
    backup_path: Path | None

def run_apply(backend, ids: list[str], profile, on_event=lambda event: None,
              should_stop=lambda: False) -> RunResult: ...

class RunLock:            # context manager; raises BusyError when held
class BusyError(DebloatError): ...
```

`BusyError` text: `Another Debloat Kit removal or restore is running. Wait for it to finish, then try again.`

- [x] **Step 1: Write failing tests**

| Test | Required result |
| --- | --- |
| `test_event_order` | Two apps give `started`, then `app_started` and `app_done` for each, then `finished` |
| `test_stop_after_current_app` | `should_stop` turns true during the first of three: one done, two not attempted, `stopped == "user"` |
| `test_disconnect_stops` | One failed, the rest not attempted, `stopped == "disconnected"` |
| `test_interrupt_records_then_raises` | `KeyboardInterrupt` propagates after backup and state are saved |
| `test_interrupt_during_check_is_recorded` | Ctrl+C during `is_present` or `connected`: current app and the rest are saved, then it propagates |
| `test_returned_failure_but_gone` | `remove` returns failure and `is_present` is `False`: status is `removed` |
| `test_listener_error_keeps_record` | `on_event` raises on the first `app_done`; that app is already in state and backup |
| `test_state_error_stops_run` | Saving state fails: no further removal call is made |
| `test_second_run_is_busy` | A held lock raises `BusyError`, and no removal call is made |
| `test_lock_released_when_process_dies` | A child process takes the lock and is killed; a new `RunLock` succeeds |

- [x] **Step 2:** Run `python -m unittest tests.test_engine_run -v`. Expected: import error for `debloat.engine.runner`.
- [x] **Step 3:** Implement. Use an operating-system file lock on `<home>/run.lock` (`msvcrt.locking` on Windows, `fcntl.flock` elsewhere), because the system releases it if the process dies. Hold it for the whole run. After any failed removal, returned or raised, call `is_present`: `False` means removed, and `None` adds `; status unknown` to the message. Ctrl+C during that check or the connection check still records the current app and the rest. Write state first, then the backup, attempting both even if one fails. Save each app's outcome before sending its `app_done` event.
- [x] **Step 4:** Run the full suite. Expected: `OK`.
- [x] **Step 5:** Commit: `feat(engine): add apply runner and run lock`.

### Task 4: Restore runner

**Files:** Modify `engine/runner.py`, both backends. Test in `tests/test_engine_run.py`.

**Interfaces:** Produces `run_restore(backend, records: list[dict], on_event=..., should_stop=...) -> RunResult`. `done` holds restored and already installed apps. Apps with status `manual` go in `failed`, with a `link` key when a Store search link exists.

- [x] **Step 1:** Write failing tests for: restored, already installed, manual with link and reason, timeout then continue, disconnect, stop after the current app, and state saved after each app.
- [x] **Step 2:** Run `python -m unittest tests.test_engine_run -v`. Expected: the new tests fail.
- [x] **Step 3:** Implement `run_restore` with `RunLock` and `state.save_restored`. Move the Store link construction into `WindowsBackend.restore`.
- [x] **Step 4:** Run the full suite. Expected: `OK`.
- [x] **Step 5:** Commit: `feat(engine): add restore runner`.

### Task 5: Removal history

**Files:** Create `engine/history.py`, `tests/test_engine_history.py`.

**Interfaces:** Produces `list_history(target: Target) -> list[HistoryRun]`, newest first.

```python
@dataclass(frozen=True)
class HistoryRun:
    created_at: str
    removed: list[dict]        # each record gains "restorable": bool
    failed: list[dict]
    not_attempted: list[dict]
```

`restorable` is true while the app is still in the recorded removals in `state.json`.

- [x] **Step 1:** Write failing tests: newest first; other devices left out; a damaged backup skipped; an old backup without `not_attempted` gives `[]`; a restored app has `restorable == False`; an app removed twice is restorable only in the newest run.
- [x] **Step 2:** Run `python -m unittest tests.test_engine_history -v`. Expected: import error.
- [x] **Step 3:** Implement. Match on the backup's `platform` and `device_id`, not its filename.
- [x] **Step 4:** Run the full suite. Expected: `OK`.
- [x] **Step 5:** Commit: `feat(engine): list removal history`.

### Task 6: Move the CLI onto the engine

**Files:** Modify both `commands.py` files, `CHANGELOG.md`.

**Interfaces:** Consumes everything above. `get_host()` and `get_adb()` remain, so existing patches keep working.

- [x] **Step 1:** Write a failing test per platform: with the lock held, `apply --yes` exits 1 and stderr contains `Another Debloat Kit removal or restore is running`.
- [x] **Step 2:** Replace the loops in `cmd_apply` and `cmd_restore` with `run_apply` and `run_restore`, printing from events. Pass the planned IDs; `run_apply` reviews them again under the lock. The CLI keeps its own `--profile`, `--only` and `--exclude` planning. Delete the replaced helpers.
- [x] **Step 3:** Run the full suite without `UPDATE_GOLDEN`. Expected: `OK`, with no golden file changed (`git status --short tests/golden` prints nothing).
- [x] **Step 4:** Run `python -m debloat windows plan` (read-only). Expected: same layout as before.
- [x] **Step 5:** Commit: `refactor: run CLI apply and restore through the engine`.
