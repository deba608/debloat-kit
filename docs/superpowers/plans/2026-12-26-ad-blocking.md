# Ad Blocking Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add reversible `ads plan|apply|restore` for Android (Private DNS) and Windows (per-user ad settings), plus a "Block ads" page in the browser UI.

**Architecture:** One logic module per platform (`debloat/android/ads.py`, `debloat/windows/ads.py`) holds read/plan/apply/restore and writes prior values to the existing state file (`bucket["ads"]`) while holding `RunLock`. Thin CLI handlers and three API routes call those modules. Device access goes through new small methods on `Adb` and `WindowsHost`, mirrored on the test fakes.

**Tech Stack:** Python 3.9+ stdlib, `unittest`, ADB `settings`, PowerShell with literal-safe .NET `Registry.CurrentUser` access, vanilla JS UI.

**Spec:** `docs/superpowers/specs/2026-12-26-ad-blocking-design.md`

## Global Constraints

- Python 3.9 compatible (`from __future__ import annotations`, no `match`).
- No root, no admin, HKCU only. Every registry key must start with `Software\Microsoft\Windows\CurrentVersion\`.
- Android default server `dns.adguard-dns.com`; Private DNS needs SDK >= 28.
- Every change is recorded before it is made; `restore` puts back the exact prior value (or deletes a value that was absent).
- Tests run with `python -m unittest discover -s tests -t .` and never touch a real device (use `tests/fakes.py`).
- Commit straight to `main`; use truthful author attribution; do not add an unrelated model identity.
- UI static rules (`tests/test_ui_static.py`): no inline styles/handlers, no external URLs, every `/api/...` route used in JS must exist in `Api.routes` and vice versa.

## Reviewed contracts (2026-12-26; authoritative corrections)

The design's Review corrections section is part of every task below. In particular:

1. **Primitives:** Android returns `str | None`, distinguishes empty/absent/literal
   null, and quotes shell arguments. Windows reads only DWORD/absence and rejects
   unexpected types, invalid paths, incomplete JSON and permission errors. Never
   coerce a string to DWORD. Explicitly create DWORD values. Test these failures.
2. **Android journal:** `ads = {server, previous: {mode, server}, applied_at}`;
   previous values are raw strings or null. Intended pair is `{mode: hostname,
   server: server}`. `DnsStatus` also exposes `recorded` for Undo after a failure.
   Mutation functions acquire RunLock before reading state. Validate hostname and
   SDK before changes. If a journal exists, only a matching target with matching
   current settings is an already-applied success; otherwise refuse and direct to
   restore. An existing custom hostname needs --replace even without our journal.
   Restore first checks the WHOLE pair: each field must equal original or target.
   If not, refuse without writes. Restore mode then server, skipping already-original
   values; verify the original pair before clearing state. Keep journal on all errors.
3. **Windows journal:** each previous item also records `off: 0`; restore uses that
   recorded target, never a future catalog. Preserve the first original. On reapply,
   outstanding records with externally changed values are `left` and untouched.
   Restore current==original is already restored; current==off may be restored;
   other values are `left`. Verify writes/deletions before removing records. Continue
   individual host failures, but abort on StateError. Tests must cover failures before
   write, after write, read-back mismatch, interrupted restore, and save failures.
4. **CLI:** all six commands support --json; apply --json requires --yes. Preview
   before interactive confirmation, with no settings writes if declined. Text and
   JSON convey conflicts/failures and the CLI returns 1 for either. Plan output
   includes provider/connectivity limitations; Windows text explains limited scope.
5. **UI/API:** dedicated synchronous routes (no Jobs redesign). `_exclusive` guards
   UI operations, platform modules supply RunLock. Response `rows` is the refreshed
   plan; separate `results` carries operation statuses and `ok` summarizes success.
   Android returns status plus target, message, recorded; use explicit replacement
   checkbox and server input. Undo depends on recorded state, not whether all values
   currently match. Busy screen disables navigation while a mutation runs. Validate
   server types and replace boolean. Render user values as text nodes only.
6. **Validation:** full baseline was 289 passing tests. Add malformed-hostname,
   partial-write/retry, wrong registry type, lock contention and failed-save tests.
   UI tests cover preview, refusal, partial results, recorded/Undo, and no double apply.
   Exercise the browser only against fakes; never apply changes to the developer PC.
7. **Documentation:** describe Windows values as version-dependent preferences,
   not a stable documented API. Explain Android device-wide scope, third-party DNS,
   VPN/custom-DNS limits, network failure and manual recovery. Include real completion
   support for nested ads commands. Use honest attribution in any commits.

Execution tracking: tasks remain unchecked until their implementation and review pass.

## Review Focus

1. **Apply run twice** - the second run must not overwrite the recorded original value with our own value; it reports "already on". (Tasks 2, 3)
2. **User changed the setting after apply** - `restore` must not clobber a DNS server or registry value the user set themselves; it leaves it and says so. (Tasks 2, 3)
3. **Custom DNS already set** - Android `apply` refuses without `--replace` and names the current server. (Task 2)
4. **Registry value absent before apply** - restore deletes it rather than writing 0/1. (Task 3)
5. **Phone older than Android 9** - clear refusal, nothing written. (Task 2)

---

### Task 1: Device access primitives and fakes

**Files:**
- Modify: `debloat/android/adb.py`, `debloat/windows/system.py`, `tests/fakes.py`
- Test: `tests/test_ads_primitives.py`

**Interfaces:**
- Produces on `Adb`:
  - `get_setting(serial: str, namespace: str, key: str) -> str | None` - preserve raw strings; return `None` only for an absent setting (use settings list to distinguish empty and literal null).
  - `put_setting(serial: str, namespace: str, key: str, value: str) -> None`
  - `delete_setting(serial: str, namespace: str, key: str) -> None`
  - `sdk(serial: str) -> int` - `getprop ro.build.version.sdk`, `0` if unparsable.
  - All call `self.shell(serial, "<one command string>")` so `FakeAdb.shell` sees the same string.
- Produces on `WindowsHost` (`key` is relative to HKCU):
  - `read_dwords(refs: list[tuple[str, str]]) -> dict[tuple[str, str], int | None]` - one PowerShell call, JSON out; `None` = key or value absent.
  - `set_dword(key: str, name: str, data: int) -> None` - creates the key if missing.
  - `delete_value(key: str, name: str) -> None` - no error if already absent.
  - Raise `WinHostError` on failure. Pass key/name to PowerShell as single-quoted literals with `'` doubled.
- Produces on fakes: `FakeAdb(settings=None, sdk="34")` with `self.settings: dict[str, str]` keyed `"global/private_dns_mode"`; `FakeHost(registry=None)` with `self.registry: dict[tuple[str, str], int]`.

- [x] **Step 1: Write failing tests** in `tests/test_ads_primitives.py`:
  - `test_get_setting_absent_is_none`: `Adb` with `shell` patched to return missing settings-list entry -> `get_setting(...) is None`.
  - `test_put_setting_command`: patched `shell` called with `("S", "settings put global private_dns_mode hostname")`.
  - `test_sdk_parses`: stdout `"28\n"` -> `28`; stdout `"x"` -> `0`.
  - `test_fake_adb_settings_roundtrip`: `FakeAdb().put_setting("S","global","k","v")`, then `get_setting` -> `"v"`; `delete_setting` -> `None`.
  - `test_batch_read_requires_complete_typed_results`: mock `run_ps` with complete `key`, `name`, `value` rows for allowed HKCU-relative keys; assert DWORD/absent values and refusal of malformed or incomplete results.
  - `test_ps_literal_escapes_quote`: `set_dword("Software\Microsoft\Windows\CurrentVersion\Test's", "n", 0)` safely escapes the apostrophe in the script.
  - `test_fake_host_registry_roundtrip`.
- [x] **Step 2: Run** `python -m unittest tests.test_ads_primitives -v` - expect FAIL (attribute errors).
- [x] **Step 3: Implement** the methods above and the fake support (extend `FakeAdb.shell` to handle `settings list|put|delete` and use `self.sdk_value` for `getprop ro.build.version.sdk`).
- [x] **Step 4: Run** the new tests and the full suite - expect PASS.
- [x] **Step 5: Commit** `feat(ads): adb settings and HKCU dword helpers`.

### Task 2: Android Private DNS logic and CLI

**Files:**
- Create: `debloat/android/ads.py`
- Modify: `debloat/android/commands.py`, `debloat/cli.py`
- Test: `tests/test_android_ads.py`

**Interfaces:**
- Consumes: Task 1 `Adb` methods; `state.load_state/ensure_bucket/get_bucket/save_state`; `commands.get_adb/resolve_device`.
- Produces in `debloat/android/ads.py`:
  - `DEFAULT_SERVER = "dns.adguard-dns.com"`, `MIN_SDK = 28`
  - `@dataclass DnsStatus: mode: str | None; server: str | None; ours: bool; recorded: bool` (`mode` in `off|opportunistic|hostname`; raw absent mode stays `None`; display may call it default/automatic; `ours` = a record exists in state and the phone matches it).
  - `status(adb, device) -> DnsStatus`
  - `apply(adb, device, server: str = DEFAULT_SERVER, replace: bool = False) -> str` - returns a one-line message; raises `AdsError(DebloatError)` for refusals.
  - `restore(adb, device) -> str`
  - State: `bucket["ads"] = {"server": str, "previous": {"mode": str | None, "server": str | None}, "applied_at": utc_now()}`, saved **before** the `put_setting` calls. Restore removes `bucket["ads"]` only after complete original-pair verification and saves.
  - Restore puts/deletes `previous.mode` according to presence; writes `previous.server` with `put_setting`, or `delete_setting` if it was `None`.
- CLI: `debloat android ads plan [--device S] [--server HOST] [--json]`, `ads apply [--device S] [--server HOST] [--replace] [--yes] [--json]`, `ads restore [--device S] [--json]`. Handlers `cmd_ads_plan/cmd_ads_apply/cmd_ads_restore` in `commands.py`. `apply` prompts `Type 'apply' to continue > ` unless `--yes`; any other reply prints `Aborted. Nothing changed.` and returns 1.
- Plan text must include: current mode/server, what it will become, and the line `Note: DNS blocking cannot remove ads that apps serve from their own servers (for example YouTube).`

- [x] **Step 1: Write failing tests** (unittest, `DEBLOAT_HOME` patched to a temp dir as in `tests/test_android.py:273`, `commands.get_adb` patched to return a `FakeAdb`):
  - `test_plan_shows_change`: default fake -> `run_cli(["android","ads","plan"])` code 0, output contains `dns.adguard-dns.com` and `Note: DNS blocking`.
  - `test_plan_json`: `--json` output parses; keys `mode`, `server`, `ours`, `target`.
  - `test_apply_sets_hostname_and_records_previous`: settings start `{"global/private_dns_mode":"off"}`; `apply --yes` -> fake settings mode `hostname`, specifier `dns.adguard-dns.com`; state bucket `ads.previous == {"mode":"off","server":null}`.
  - `test_apply_twice_keeps_original_previous` (Review 1): apply twice -> `previous.mode` still `"off"`, second output contains `already`.
  - `test_apply_refuses_custom_dns` (Review 3): mode `hostname`, specifier `dns.example.org` -> code 1, stderr contains `dns.example.org` and `--replace`; settings unchanged. With `--replace` -> succeeds and `previous.server == "dns.example.org"`.
  - `test_apply_refuses_old_android` (Review 5): `FakeAdb(sdk="27")` -> code 1, stderr contains `Android 9`; settings untouched.
  - `test_apply_prompt_rejects`: patch `builtins.input` to return `"no"` -> code 1, settings untouched.
  - `test_restore_puts_back_previous`: apply from `opportunistic` then restore -> mode `opportunistic`, specifier key deleted, `bucket` has no `ads`.
  - `test_restore_leaves_user_change` (Review 2): apply, then set specifier to `dns.other.net`, restore -> code 1, output names `dns.other.net`, settings unchanged, record kept.
  - `test_restore_nothing_recorded`: code 0, output `Ad blocking is not on for this phone.`
- [x] **Step 2: Run** `python -m unittest tests.test_android_ads -v` - expect FAIL.
- [x] **Step 3: Implement** `debloat/android/ads.py`, handlers, and the nested `ads` subparser in `build_parser` (under `android_cmds`, its own `add_subparsers(dest="ads_command", required=True)`).
- [x] **Step 4: Verify read-back**: after `apply`, re-read both settings; if they differ, raise `AdsError("The phone did not accept the DNS change ...")` and leave the record (so restore still works). Add `test_apply_readback_failure` with a fake whose `put_setting` is a no-op.
- [x] **Step 5: Run** new tests + full suite - expect PASS.
- [ ] **Step 6: Commit** `feat(android): block ads with Private DNS`.

### Task 3: Windows ad settings catalog, logic and CLI

**Files:**
- Create: `debloat/data/windows_ad_settings.json`, `debloat/windows/ads.py`
- Modify: `debloat/windows/commands.py`, `debloat/cli.py`
- Test: `tests/test_windows_ads.py`

**Interfaces:**
- Consumes: Task 1 `WindowsHost` methods; `commands._host_for_command`; state helpers; `WindowsBackend(host).target.device_id` for the bucket id (or `host.host_info()["machine"] or "windows-pc"`, same rule).
- JSON entries: `{"id": str, "label": str, "group": "privacy"|"start"|"lockscreen"|"explorer"|"setup", "key": str, "name": str, "off": int}`. Contents: exactly the 15 values listed in the spec's Windows section, with `off` = `0` for each.
- Produces in `debloat/windows/ads.py`:
  - `@dataclass(frozen=True) AdSetting(id, label, group, key, name, off)`
  - `load_settings() -> list[AdSetting]` - raises `ValueError` if any key lacks the `Software\Microsoft\Windows\CurrentVersion\` prefix or ids repeat.
  - `@dataclass SettingRow: setting: AdSetting; current: int | None; status: str` (`status` in `will_change|already_off|changed|restored|left|failed`; optional `message: str = ""`).
  - `plan(host) -> list[SettingRow]`
  - `apply(host) -> list[SettingRow]` - for each `will_change` row: if `id` not already in the record, append `{"id","key","name","data": current,"off": setting.off}` to `bucket["ads"]["previous"]` and `save_state` **before** `set_dword`. One host failure does not stop the others; state save failures stop the run.
  - `restore(host) -> list[SettingRow]` - per recorded item: if current equals recorded original, reconcile without writing; if it equals recorded `off`, restore original data or delete an originally absent value. Otherwise mark `left` and keep its record. Verify original read-back before dropping the item, saving after each. Remove `bucket["ads"]` when empty.
- CLI: `debloat windows ads plan [--json]`, `ads apply [--yes] [--json]`, `ads restore [--json]`. Apply prompts like Task 2. After apply/restore print `Some changes show after you sign out or restart File Explorer.`

- [x] **Step 1: Write failing tests** (`windows.commands.get_host` patched to `FakeHost(registry=...)`, temp `DEBLOAT_HOME`):
  - `test_catalog_loads_and_is_hkcu_only`: 15 settings, unique ids, all keys have the prefix.
  - `test_catalog_rejects_hklm_key`: `load_settings` on a temp file with key `SYSTEM\X` raises `ValueError` (give `load_settings` an optional `path` param for this).
  - `test_plan_marks_already_off`: one value preset to `0` -> that row `already_off`, others `will_change`; `--json` lists ids and statuses.
  - `test_apply_writes_zero_and_records_previous`: preset `AdvertisingInfo\Enabled = 1` -> after `apply --yes`, registry has `0` for all 15; record has `data: 1` for that id and `data: None` for absent ones.
  - `test_apply_twice_keeps_original` (Review 1).
  - `test_restore_deletes_absent_and_restores_present` (Review 4): after restore the absent ones are gone from `fake.registry`, the preset one is `1`; bucket has no `ads`.
  - `test_restore_leaves_user_change` (Review 2): starting with an absent value, apply then set that value to `1` manually -> that row `left`, value still `1`, its record kept.
  - `test_apply_continues_after_failure`: fake raising `WinHostError` on one `set_dword` -> that row `failed`, others `changed`, code 1.
- [x] **Step 2: Run** `python -m unittest tests.test_windows_ads -v` - expect FAIL.
- [x] **Step 3: Implement** catalog JSON, `debloat/windows/ads.py`, handlers, and the nested `ads` subparser under `windows_cmds`.
- [x] **Step 4: Run** new tests + full suite - expect PASS.
- [ ] **Step 5: Commit** `feat(windows): turn off built-in Windows ads per user`.

### Task 4: Browser UI "Block ads" page

**Files:**
- Modify: `debloat/ui/api.py`, `debloat/ui/static/index.html`, `debloat/ui/static/js/views.js`, `debloat/ui/static/js/main.js`, `debloat/ui/static/app.css` (only if a new class is needed)
- Test: `tests/test_ui_api.py` (add cases)

**Interfaces:**
- Consumes: Task 2 `status/apply/restore`, Task 3 `plan/apply/restore`.
- API routes (all take `{platform, device_id}`; device resolution reuses the checks in `Api._backend`):
  - `/api/ads` -> Android `{"platform":"android","mode","server","ours","target"}`; Windows `{"platform":"windows","rows":[{"id","label","group","current","status"}]}`.
  - `/api/ads/apply` -> same shape as `/api/ads` after the change, plus `"message"`. Android body may carry `server` and `replace`.
  - `/api/ads/restore` -> same shape, plus `"message"`.
  - Apply/restore wrapped with the existing `_exclusive` decorator. `AdsError` maps to 400 with its message.
- UI: new nav tab `nav-ads` ("Block ads") next to History; `views.ads(state, actions)` shows status, the list (Windows) or current -> new server (Android), the DNS-limits note, and Apply / Undo buttons; `main.js` `openAds()` loads `/api/ads`.

- [x] **Step 1: Write failing tests** in `tests/test_ui_api.py`:
  - `test_ads_routes_registered`: `{"/api/ads","/api/ads/apply","/api/ads/restore"} <= Api(threading.Event()).routes`.
  - `test_ads_windows_apply_and_restore`: `Api(..., make_host=lambda: FakeHost(registry={}))` -> apply returns 200 and all `results` are `changed` (refreshed `rows` are `already_off`); restore returns 200 and `fake.registry == {}`.
  - `test_ads_android_custom_dns_is_400`: `make_adb` returns `FakeAdb(settings={"global/private_dns_mode":"hostname","global/private_dns_specifier":"dns.example.org"})` -> apply status 400, error mentions `dns.example.org`.
- [x] **Step 2: Run** `python -m unittest tests.test_ui_api -v` - expect FAIL.
- [x] **Step 3: Implement** API handlers, then the nav tab, view and `openAds()`.
- [x] **Step 4: Run** full suite (includes `tests/test_ui_static.py` route/style checks) - expect PASS.
- [x] **Step 5: Manual check**: `python -m tests.ui_demo`, open Block ads on the fake PC and phone; exercise Apply and Undo only on these fakes. A real Windows plan may be read without applying.
- [ ] **Step 6: Commit** `feat(ui): Block ads page`.

### Task 5: Docs and completion

**Files:**
- Modify: `README.md`, `docs/android.md`, `docs/windows.md`, `docs/guide.md`, `debloat/completion.py`, `CHANGELOG.md` (Unreleased section)
- Test: existing `tests/test_cli_options.py` / completion tests

- [ ] **Step 1:** If completion tests enumerate subcommands, add `ads` (and `plan|apply|restore` under it) to the expected list first; run - expect FAIL; then update `debloat/completion.py`; run - expect PASS.
- [ ] **Step 2:** README: change tagline `No root, no registry hacks.` to `No root or admin. Reversible app and ad settings.`; add an `## Ad blocking` section with the six commands and the DNS-limits note; add to the top nav links.
- [ ] **Step 3:** `docs/android.md` and `docs/windows.md`: what each change does, how to undo, limits (Android 9+, sign-out for Start/Explorer).
- [ ] **Step 4:** Full suite - expect PASS.
- [ ] **Step 5: Commit** `docs: ad blocking`.

Implementation verification (2026-12-26): Android, Windows, and UI reviewed; `python -m unittest discover -s tests -t .` passed 328 tests. Fake-browser smoke passed Windows Apply/Undo, navigation lock, and Android custom DNS refusal/replacement/Undo at mobile width. Commit checkboxes are not inferred from implementation checks.
