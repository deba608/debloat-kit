# Android workflow validation

The live OPPO CPH2363 running Android 14 completed a removal and restore of `com.facebook.appmanager`. Removal requested data retention. Package inventory confirmed its absence after removal and its presence after restore. The restore command returned success.

The user subsequently confirmed completion of the post-restart phone checks and the disposable Windows VM checks. These are user-reported results. The Windows version, tested app and executable digest were not supplied.

Automated verification passed with 271 tests and 51 subtests after fixing output to legacy Windows consoles. Earlier browser validation passed all nine simulated scenarios. Windows and POSIX rollback tests checked rejection of an incorrect device serial.

Validate the final packaged candidate separately and record its digest before publishing a new release.
