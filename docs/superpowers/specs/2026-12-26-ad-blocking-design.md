# Ad blocking - design

Status: approved 2026-12-26 (short design; approach and design agreed in chat).

## Intent

Debloat Kit removes preinstalled apps. Users also want fewer ads across the
whole device. Add an `ads` feature for both platforms that follows the kit's
existing rules: preview first, back up before changing anything, and undo with
one `restore`. No root or admin. Windows changes are current-user only; Android Private DNS is a device-wide global setting.

## Goals

- **Android:** filter DNS requests device-wide by switching Android's built-in Private DNS
  to an ad-blocking DNS server over ADB.
- **Windows:** turn off the built-in Windows ad and suggestion settings for the
  current user.
- Same `plan` / `apply` / `restore` flow as app removal, plus a "Block ads"
  card in the browser UI.

## Non-goals

- Hosts-file editing, browser extensions, firewall rules.
- Blocking ads inside apps that serve ads from their own domains (YouTube,
  Instagram). DNS blocking cannot do that; say so in docs and in the plan output.
- All-users or machine-wide (HKLM / Group Policy) Windows settings.

## Anti-goals

- Any change that `restore` cannot put back exactly as it was.
- Silently overwriting a DNS server the user already set up themselves.
- Needing root or an elevated prompt.

## Approaches considered

1. **Private DNS (Android) + per-user ad settings (Windows)** - chosen. No root,
   no admin, two-value undo on Android, per-user preference values on Windows.
2. **Hosts file** - rejected. Needs root on Android and admin on Windows, and
   blocklists go stale.
3. **Remove ad-serving system packages only** - rejected as the main mechanism.
   Already partly covered by the catalog (e.g. Xiaomi MSA) and does not stop ads
   from regular apps.

## Design

### Android: `debloat android ads plan|apply|restore`

- Reads raw `private_dns_mode` and `private_dns_specifier` from `settings list global`, preserving absent and empty values.
- `apply` sets mode `hostname` and specifier to the chosen server.
  Default `dns.adguard-dns.com`; `--server HOST` picks another.
- Before applying, saves the previous mode and specifier in the device's state
  bucket. `restore` writes them back (`off` / `opportunistic` / old hostname).
- Requires Android 9+ (API 28); older phones get a clear refusal.
- If the phone already uses a custom hostname that is not ours, `plan` shows it
  and `apply` refuses unless `--replace` is given.
- `apply` asks the user to type `apply`, like app removal; `--yes` skips it.
- After applying, check the setting reads back as set; report if not.

### Windows: `debloat windows ads plan|apply|restore`

A catalog file `debloat/data/windows_ad_settings.json` lists each HKCU value,
its "ads off" data, a plain-English label, and a group. Initial set:

- Advertising ID - `AdvertisingInfo\Enabled`
- Start / Settings / lock-screen suggestions - `ContentDeliveryManager` values
  (`SubscribedContent-338388Enabled`, `-338389Enabled`, `-310093Enabled`,
  `-338393Enabled`, `-353694Enabled`, `-353696Enabled`,
  `SystemPaneSuggestionsEnabled`, `SoftLandingEnabled`,
  `RotatingLockScreenOverlayEnabled`, `SilentInstalledAppsEnabled`)
- File Explorer sync-provider ads - `Explorer\Advanced\ShowSyncProviderNotifications`
- Windows 11 Start recommendations - `Explorer\Advanced\Start_IrisRecommendations`
- "Finish setting up" nag - `UserProfileEngagement\ScoobeSystemSettingEnabled`
- Tailored experiences - `Privacy\TailoredExperiencesWithDiagnosticDataEnabled`

All under `HKCU\Software\Microsoft\Windows\CurrentVersion\`.

- `plan` lists each setting with its current value and what it would become;
  already-off settings are shown as such and skipped.
- `apply` records each value's prior state (data or "absent") before writing,
  updating the backup after every value, like app removal.
- `restore` puts back each prior value, deleting values that were absent.
- Done through the existing PowerShell runner and literal-safe .NET CurrentUser registry access, no admin.
- Some changes (Start, Explorer) take effect after sign-out or Explorer
  restart; the output says so.

### Browser UI

A "Block ads" card per platform showing current status (on / off / custom DNS),
the plan list, and Apply / Restore buttons using dedicated synchronous API routes with the existing busy screen and operation guard. Platform mutations also hold the cross-process RunLock.

#### Windows: choose settings one by one (added 2026-12-27, user request)

Applying all 15 values at once left no manual control, and raw values ("0 -> 0")
were unreadable. The Windows page now:

- Groups settings (Start and Settings, Lock screen, Tips and setup, File Explorer,
  Privacy), each with a Select all / Clear link, as on the Apps page.
- Gives each setting a checkbox where a tick means "off". Ticking a setting that
  shows ads turns it off; unticking one Debloat Kit turned off puts its recorded
  original back. There is no separate all-or-nothing Undo on Windows.
- Shows plain state: "Showing", "Off by Debloat Kit", "Off already" (no box: no
  original to restore), "Changed outside Debloat Kit" (no box: left as is).
- Starts every showing setting ticked only before the first apply; after that,
  settings the user kept stay unticked so a later Apply does not turn them off.
- Has one button that counts changes ("Apply 4 changes"), disabled at zero, and a
  result message saying what happened ("Turned off 2 settings and turned 1 back on.").

Backend: `apply(host, ids=None)` and `restore(host, ids=None)` take setting IDs
(None means all, as before); unknown IDs are refused before any write. The API's
`/api/ads/apply` takes `ids` to turn off and `undo` to put back in one call; the
same ID in both is refused. The CLI has a repeatable `--only ID` on `windows ads
apply` and `restore`. Plan rows carry `ours` (a record exists for that setting).

### Docs

- README: replace "no registry hacks" with "no root or admin; reversible app and ad settings"; add an Ad blocking section.
- `docs/android.md` / `docs/windows.md`: what each change does and its limits.

## Left to the builder

- Exact state-bucket shape for DNS and registry records.
- All `ads` commands accept `--json`; JSON apply requires `--yes`.
- UI layout details within the existing views.
- Test approach, using the existing fakes in `tests/fakes.py`.

## Review corrections (2026-12-26)

These requirements resolve ambiguities in the initial design:

- Save Android raw values, including absence (`null` in JSON) versus an empty
  string. Normalize only display text. Restore absent mode and specifier with
  `settings delete`; never replace an absent mode with `opportunistic`.
- Validate custom servers as DNS hostnames, not URLs, addresses with ports, IP
  literals, or shell input. Quote every ADB argument, including restored values.
  Set the specifier before enabling hostname mode. Restore mode before specifier.
- Journal the prior pair and intended pair before writing. On interrupted apply
  or restore, retain the journal. Restore accepts each field only when it equals
  either its recorded original or intended value; otherwise leave the pair alone.
  Verify the complete original pair before deleting the journal. A second apply
  must never replace an outstanding original backup; restore first to change targets.
- Windows only edits absent or REG_DWORD values. Unexpected types and read errors
  cause refusal, never conversion or treatment as absence. Write REG_DWORD
  explicitly and verify every mutation. Restore original values or delete formerly
  absent values. Empty registry keys may remain; unrelated contents are untouched.
- Record the intended Windows value with each original, so restoration does not
  depend on a future catalog. Values already at their original state are reconciled
  without writing. Preserve records for failures or external changes.
- Both platform mutation functions hold RunLock from state read through final save.
  A state write failure stops further mutations. Plan performs no setting writes.
- All six CLI commands accept --json. Interactive apply previews before confirmation;
  JSON apply requires --yes so stdout remains a single JSON value. Restore conflicts
  and partial failures return a nonzero exit status.
- API mutations return operation outcomes separately from refreshed status: Windows
  `results` retains changed/restored/left/failed while `rows` describes current plan.
  Expected refusals map to 400, lock contention to 409, transport failures to 502.
  UI shows failed/left outcomes, explicit custom-DNS replacement consent, and Undo
  whenever a journal exists, including after partial failures.
- The initial catalog contains 15 values, but these registry implementation details
  are not a documented stable Microsoft API and may be ignored by some releases.
  Disabling Advertising ID limits personalization; it does not remove every ad.
  Windows settings do not block browser or third-party app ads.
- Android DNS filtering sends DNS queries to the selected provider, may break some
  apps or connectivity if the resolver is unreachable, and may be bypassed by VPNs
  or apps using their own DNS. Read-back proves settings, not DNS reachability or
  successful ad filtering. Show manual recovery: Settings > Network & Internet
  (or Connections) > Private DNS > Automatic, then retry restore when connected.

Reference behavior: [AdGuard public DNS](https://adguard-dns.io/en/public-dns.html)
and [Microsoft recommendations and offers](https://support.microsoft.com/en-us/windows/privacy/privacy-settings-for-recommendations-offers-in-windows-11).
