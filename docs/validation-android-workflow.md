# Android workflow validation

The live OPPO CPH2363 running Android 14 completed a removal and restore of `com.facebook.appmanager`. Removal requested data retention. Package inventory confirmed its absence after removal and its presence after restore. The restore command returned success.

The user subsequently confirmed completion of the post-restart phone checks and the disposable Windows VM checks. These are user-reported results. The Windows version, tested app and executable digest were not supplied.

Automated verification passed with 271 tests and 51 subtests after fixing output to legacy Windows consoles. Earlier browser validation passed all nine simulated scenarios. Windows and POSIX rollback tests checked rejection of an incorrect device serial.

Validate the final packaged candidate separately and record its digest before publishing a new release.

## Android build verification

The [v2.2.1 rebuild](https://github.com/deba608/debloat-kit/actions/runs/53117888121) passed the release signature comparison with the [historical build settings](packaging.md#reproduce-and-verify-an-android-release). The published APK SHA-256 was `d97e269d69b68a7db0af6120eed40bcf9fadfed5931ce813ac6dcf5625c5787f`. This was a project-run check on GitHub Actions. There is no F-Droid listing or independent F-Droid server result yet.

## Obtainium upgrade

The [Android 14 emulator run](https://github.com/deba608/debloat-kit/actions/runs/53117419604) installed the signed 2.2.0 APK, then used Obtainium 1.7.6 to discover and install 2.2.1 from GitHub. Android reported `dev.imranr.obtainium` as installer. The installed APK matched the release download byte for byte. The setup activity opened, the UID stayed the same, and the sample state and backup files remained byte-identical.

The disposable emulator used elevated ADB access to seed and compare fixtures. This did not test Shizuku, a real removal, History rendering or a physical OEM device. To repeat with real data, use an older signed installation on a test phone with an existing History entry. Record the version and entry, follow the [Obtainium steps](android.md#update-with-obtainium), then compare the original entry after restarting the app. Never downgrade or clear app storage to prepare the test.

## Interrupted-run validation

The earlier OPPO and VM reports cover ordinary use. This matrix tracks interruption and retry separately. Record only build, connection method, observed changes and recovery result. Omit device identifiers, usernames, private inventories and backup contents.

| Platform and route | Before and after | Recovery result |
|---|---|---|
| Windows 10 with WinGet | Untested | Untested |
| Windows 10 without WinGet | Untested | Untested |
| Windows 11 with WinGet | Build 26300, WinGet 1.30.320 detected. No changes made. | Untested |
| Windows 11 without WinGet | Untested | Untested |
| Android owner profile over ADB | No authorized phone connected | Untested |
| Android owner profile through Shizuku | Untested | Untested |
| OEM Android variant, including OPPO | Untested for interruption | Untested |

Use disposable test profiles with a recoverable, nonessential catalog app and no personal data. Test a normal restore first. Use the simulated tests for exact write boundaries. On hardware, close the tool during a confirmed operation, then reopen it without accepting any new changes.

1. Record the initial app presence and recovery route. On Windows compare a Store app with a known ID on images with and without WinGet. Verify the manual route when automatic installation is unavailable. On Android select keep data and verify the owner profile. Repeat via Shizuku after restarting its service.
2. Compare History with the actual inventory. Disconnect Android and check that missing inventory never counts as successful removal. Reconnect the same phone. Confirm that opening History alone changes nothing. A different device must have independent History.
3. Explicitly restore a confirmed removal, interrupt the first restore and retry. Check the app is present once and the completed installation is skipped. For an uncertain outcome, check the app directly before using a reviewed recovery command or reinstalling manually.
4. Separately record one Windows setting and the Android Private DNS mode and provider, including absent values. On a test network, apply a reviewed change and interrupt recovery. Retry restore and compare the exact originals. Check connectivity. A later manual change must survive and its recovery record must remain available.
5. Record the observed result for each row. A missing tool, inaccessible device or skipped step remains untested.
