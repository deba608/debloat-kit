# Interrupted app runs — item 13

Scope this first pass to the shared runner. Keep the existing backup format and explicit restore flow.

- [x] In `tests/test_engine_history.py`, exit a subprocess before removal, after removal, between writes and during restore. Persist only fake inventory under the temporary test home.
- [x] Reproduce a same-second retry overwriting the interrupted plan. Preserve distinct runs in `debloat/state.py` while keeping explicit path updates in place.
- [x] Verify History after restart and idempotent restore with the focused tests, then run discovery and Ruff. Track guided Android, settings and hardware separately in the roadmap.

## Follow-up results

- [x] Guided Android records the start before making a change. Tests distinguish interrupted, completed, and never-started actions. History preserves readable backup rows. Explicit restore validates the full removal list first.
- [x] A fresh reader checks persisted fake inventory and target identity. Six subprocess exits in `tests/test_settings_restart.py` cover apply and restore for a Windows DWORD and both Android DNS settings. Repeated recovery skips completed writes.
- [x] 451 tests passed, along with Ruff 0.14.10 and both simulated Chrome suites. See the [manual checks](../../validation-android-workflow.md#interrupted-run-validation) for hardware coverage still outstanding.
