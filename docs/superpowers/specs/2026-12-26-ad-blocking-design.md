# Ad blocking - design

Status: approved 2026-12-26 (short design; approach and design agreed in chat).

## Intent

Debloat Kit removes preinstalled apps. Users also want fewer ads across the
whole device. Add an `ads` feature for both platforms that follows the kit's
existing rules: preview first, back up before changing anything, and undo with
one `restore`. No root, no admin, nothing outside the current user.

## Goals

- **Android:** block ads phone-wide by switching Android's built-in Private DNS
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
   no admin, one-setting undo on Android, documented per-user values on Windows.
2. **Hosts file** - rejected. Needs root on Android and admin on Windows, and
   blocklists go stale.
3. **Remove ad-serving system packages only** - rejected as the main mechanism.
   Already partly covered by the catalog (e.g. Xiaomi MSA) and does not stop ads
   from regular apps.

## Design

### Android: `debloat android ads plan|apply|restore`

- Reads `settings get global private_dns_mode` and `private_dns_specifier`.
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
- Done through the existing PowerShell runner (`Set-ItemProperty`), no admin.
- Some changes (Start, Explorer) take effect after sign-out or Explorer
  restart; the output says so.

### Browser UI

A "Block ads" card per platform showing current status (on / off / custom DNS),
the plan list, and Apply / Restore buttons using the existing jobs API.

### Docs

- README: replace "no registry hacks" with "no system tweaks: only documented
  per-user settings"; add an Ad blocking section.
- `docs/android.md` / `docs/windows.md`: what each change does and its limits.

## Left to the builder

- Exact state-bucket shape for DNS and registry records.
- Whether `ads` commands accept `--json` (they should, matching other commands).
- UI layout details within the existing views.
- Test approach, using the existing fakes in `tests/fakes.py`.
