# Android workflow validation

The live OPPO CPH2363 running Android 14 completed a removal and restore of `com.facebook.appmanager`. Removal requested data retention. Package inventory confirmed its absence after removal and its presence after restore. The restore command returned success.

The user subsequently confirmed completion of the post-restart phone checks and the disposable Windows VM checks. These are user-reported results. The Windows version, tested app and executable digest were not supplied.

Automated verification passed with 271 tests and 51 subtests after fixing output to legacy Windows consoles. Earlier browser validation passed all nine simulated scenarios. Windows and POSIX rollback tests checked rejection of an incorrect device serial.

Validate the final packaged candidate separately and record its digest before publishing a new release.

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
