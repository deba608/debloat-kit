# Windows packaging implementation plan

> For agentic workers, use superpowers:executing-plans to follow the steps in order.

**Goal** Build a single windowed Windows executable with a verifiable SHA-256 digest.

**Architecture** Reuse the Python UI and its authenticated loopback server. Bundle both catalogs and all static files. Keep ADB, PowerShell and winget external.

**Tech stack** Python 3.14, PyInstaller 6.22.1 and PowerShell.

### Build and verify

- [x] Test the launcher through its public main function. Check browser failure reporting and a headless self-test that starts the server, reads every page asset and both catalogs, signs in and quits without scanning devices.
- [x] Implement `tools/launcher.py` and `tools/build.ps1`. Run the unit suite and build with onefile, windowed and collect-data for debloat. Run the frozen self-test outside the checkout and write the checksum only on success.
- [x] Document normal launch, checksum verification, SmartScreen and troubleshooting. Confirm the executable digest and the Windows GUI subsystem.

### Release artifacts and device validation

- [x] User confirmed completion. On a disposable Windows VM without Python, open the executable as a standard user, remove one expendable catalog app and restore it. Record the app, OS and result.
- [x] OPPO CPH2363 Android 14 removal and restore verified. User confirmed post-restart checks. With an authorized test phone and backups, check the serial, remove one unneeded system app, restore it and verify calls and messages after restart. Record model, Android version and result.
- [x] Verify the published [v1.3.1 assets](https://github.com/deba608/debloat-kit/releases/tag/v1.3.1). The downloaded DebloatKit.exe matches DebloatKit.exe.sha256 and GitHub's SHA-256 digest, `f920c97d1b73c4071d401769db35bd2379e4c15169f1181a463881f9273e183a`.
- [ ] Repeat both device checks on the final candidate before the next release. Record its version and digest with the results.
