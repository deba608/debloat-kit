# Debloat Kit: reliability fixes and UI design

Status: approved 2026-12-25

## Intent

Let non-technical people remove preinstalled apps from a Windows PC or Android phone without a terminal, and understand what can be undone before they commit.

The user decided the audience: non-technical people. Everything else here is a proposal.

## Goals

- Double-click a Windows `.exe`, review, remove, and restore. No Python or commands needed.
- Tell the truth about undo for every app, before removal.
- Keep the CLI working, with the same safety rules as the UI.

## Non-goals

- Registry tweaks, service changes, all-users removal, or root.
- Accounts, telemetry, remote access, or a hosted service.
- macOS or Linux executables. `debloat ui` from Python still serves Android there.

## Anti-goals

- A one-click "clean everything" button.
- Removing something the person chose to install because it was ticked for them.
- Claiming an app can be restored when it may not be.

## Approaches

| Approach | For | Against |
| --- | --- | --- |
| **Local page in the default browser (proposed)** | No runtime dependencies; reuses the Python code; accessible controls | Needs local-server security; looks like a website |
| Desktop shell (Tauri or Electron) | Native window | Second toolchain, larger build, a bridge to Python |
| Tkinter window | Ships with Python | Weaker styling and accessibility |

A terminal UI was dropped because it does not suit this audience.

## Part 1: Reliability fixes

1. **Keep selections.** The `apply` command suggested by `plan` repeats every `--profile`, `--only`, `--exclude` and `--device` option used.
2. **Survive failures.** A timeout or tool error on one app is recorded as a failure, and the run continues. If the phone disconnects, stop and mark the remaining apps "not attempted". After a timeout, rescan before reporting the app's status. Restore saves state after each app.
3. **Honest undo.** Each planned app has one undo status, shown in CLI text, JSON and the UI:
   - `automatic`: Android system app, Store app with a Store ID, or classic app with a winget ID
   - `manual`: Store app without a Store ID
   - `uncertain`: Android app not reported as a system package

   Automatic means a restore method exists, not that success is guaranteed. Restore prints the underlying error when it fails.
4. **Protect Android data.** Add `-k` to the fallback uninstall. Skip user-installed apps unless explicitly selected.
5. **Warn about local data.** Add an optional `data_warning` catalog field, starting with Sticky Notes. Removing a Store app can delete its local data, and reinstalling does not bring it back.
6. **Docs and CI.** Correct the README counts and test them against the catalogs. Run tests on Windows and Linux in GitHub Actions.

## Part 2: Shared engine

Move scan, plan, apply and restore out of the printing functions into platform engines. They return data and report progress as events. The CLI prints the events; the UI displays them. Existing planners, catalogs, backends and state files stay in use.

Only one apply or restore may run at a time, enforced by a lock in the state folder shared by CLI and UI.

## Part 3: UI

### Screens

1. **Choose device:** This PC or Android phone, with a readiness check and a plain-language fix for each problem.
2. **Choose apps:** search, Safe / Optional / Protected groups, reason, undo status and data warning.
3. **Review:** exact list, items that cannot be restored automatically, and a "Remove N apps" button. This replaces typing `apply`.
4. **Progress:** per-app status. "Stop after this app" finishes the current app, then stops.
5. **Results:** removed, failed and not attempted, with reasons and Restore.
6. **History:** past removals for the current device, with Restore one or Restore all.

```
Debloat Kit    [This PC] [Android phone]    History
Safe 2 | Optional | Protected       Search...
[x] Get Help       Safe      Manual reinstall
[x] Feedback Hub   Safe      Undo: automatic
[ ] Sticky Notes   Optional  Back up notes first
2 selected                      [Review removal]
```

### Selection rules

- Safe Store apps and safe Android system apps start ticked.
- Classic Windows apps and user-installed Android apps start unticked, even when rated safe. The person may have chosen them, for example Dropbox or Webroot.
- Optional apps start unticked. Protected and unsafe apps are locked.

### Look and accessibility

Developer style (changed at the user's request): dark by default with a light toggle, monospace type, dense rows, visible package IDs, a live log and keyboard shortcuts. Wording stays plain for non-technical people. One accent colour. Status uses text and icon, never colour alone. Full keyboard use, visible focus, announced progress, and layouts down to 360 px.

### Android setup

If ADB is missing, link to Google's official Platform-Tools page and let the person enter its folder path. Do not download it silently. Guide them through USB debugging and the phone's approval prompt.

## Part 4: Local server and safety

- Python standard-library server on `127.0.0.1`, random port. Static HTML, CSS and JavaScript, with no external requests.
- The launch URL carries a one-time token in its fragment. The page exchanges it for a session token, kept in that tab's session storage and sent as a header on every API call. Reloading the page keeps working.
- Check `Host` and `Origin`, send no CORS headers, set a strict content security policy, and never change anything through GET.
- The browser sends app IDs only. The server rescans, reapplies ratings and guards, and rejects a removal if the reviewed plan no longer matches.
- The server exits after two minutes without a page heartbeat, but never during a removal or restore. A Quit button also closes it.

## Part 5: Packaging

- `debloat ui` in the Python package.
- A windowed PyInstaller `.exe` that opens the UI, attached to a GitHub release with a SHA-256 checksum.
- The first release is unsigned, so Windows SmartScreen may warn. Say this in the download instructions. Code signing is a later cost decision.
- Do not run as administrator. Classic app uninstallers may ask for permission themselves.

## Testing

- Regression tests for each reliability fix, written first.
- Engine tests with fake hosts, including timeout, disconnect, stop and stale plans.
- Server tests for missing tokens, wrong `Host` or `Origin`, and protected app IDs.
- Browser checks with a fake host for each screen, keyboard use, both themes and narrow width.
- Before release: a Windows virtual machine and one real Android phone. Never test removals on the developer's PC.

## Delivery order

Each step ships separately: 1) reliability fixes and CI, 2) shared engine, 3) Windows UI, 4) Android UI, 5) executable and release.

## Left to the builder

Module names, event format, icon drawing and exact copy, within the rules above.
