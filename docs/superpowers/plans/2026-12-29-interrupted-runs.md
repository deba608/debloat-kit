# Interrupted app runs — item 13

Scope this first pass to the shared runner. Keep the existing backup format and explicit restore flow.

- [x] In `tests/test_engine_history.py`, exit a subprocess before removal, after removal, between writes and during restore. Persist only fake inventory under the temporary test home.
- [x] Reproduce a same-second retry overwriting the interrupted plan. Preserve distinct runs in `debloat/state.py` while keeping explicit path updates in place.
- [x] Verify History after restart and idempotent restore with the focused tests, then run discovery and Ruff. Track guided Android, settings and hardware separately in the roadmap.
