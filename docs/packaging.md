---
title: "Build Debloat Kit for Windows, macOS and Linux"
---

# Build Debloat Kit from source

The Windows, macOS and Linux builds open the local browser interface: on Windows for this PC and Android phones, on macOS and Linux for Android phones. Python is included. ADB, PowerShell and winget are external tools. The [v2.3.0 Windows x64 executable](https://github.com/deba608/debloat-kit/releases/tag/v2.3.0) is **unsigned**. Removal and restore have been tested with simulated devices. The Android removal and restore test passed on an OPPO CPH2363. The user confirmed post-restart phone checks and Windows VM checks. See the [validation record](validation-android-workflow.md) for evidence and remaining candidate verification.

## Verify and open

For local builds, open the `dist` folder. For a release that offers binaries, get `DebloatKit-v2.3.0.exe` and `DebloatKit-v2.3.0.exe.sha256` together from the [same release](https://github.com/deba608/debloat-kit/releases). In PowerShell in that folder, run

```powershell
$expected = ((Get-Content .\DebloatKit-v2.3.0.exe.sha256 -Raw) -split '\s+')[0]
$actual = (Get-FileHash .\DebloatKit-v2.3.0.exe -Algorithm SHA256).Hash
if ($actual -ne $expected) { throw "Checksum mismatch. Do not run this file." }
"Checksum matches"
```

A match checks file integrity. It cannot establish who published the files. Windows SmartScreen may warn because the build is unsigned. Stop if the source is unfamiliar or your organization blocks the file. Keep Windows protections enabled.

1. Double-click **DebloatKit-v2.3.0.exe** as a standard user. A classic app uninstaller may separately ask for permission.
2. Choose **Use this PC** or [connect a phone](android.md#android-in-the-browser). Check the device name and serial before reviewing any removal.
3. Read the restore status for each app and back up personal data. Reinstalling an app may leave its data missing.
4. Open **History** on the same device to try a restore. Use **Quit** to close the local server. Keep the records in `%USERPROFILE%\.debloat-kit` (`~/.debloat-kit` on Linux) or your custom `DEBLOAT_HOME`.

If the page does not open, check your default browser. With the Python version, `python -m debloat ui --no-browser` prints a one-time local address. Keep it private.

## Publish from GitHub Actions

Merge reviewed changes into main first. Open [Actions > Release](https://github.com/deba608/debloat-kit/actions/workflows/release.yml), choose **Run workflow**, leave the branch on **main** and confirm. The default publishes the next patch version. Choose minor for new features or major for breaking changes. Select **Preview only** for a rehearsal with downloadable artifacts and no remote changes.

The workflow updates package versions, download links and the changelog. It moves Unreleased entries into a dated section or links to generated notes if there are none. It runs tests on Windows and Ubuntu, exercises the browser with simulated devices, builds the Windows x64 executable, the Linux x64 app and the macOS Apple silicon app, runs each one's self-test and checks the checksums. Only the publishing job gets write access. It pushes the version commit and tag together, creates a draft with GitHub release notes, verifies every download, publishes and verifies again. Then it starts the Website workflow, so the site's download links move to the new version. The workflow uses the built-in GitHub token. It needs permission to update main and create tags and releases.

If main advances before publication, start a fresh run. If the tag was pushed but uploading failed, choose **Re-run failed jobs** on the same run to reuse the tested artifact. Do not start a new version or replace a published asset to retry an upload. Artifacts are retained for 14 days. If the release is already public and verification fails, inspect the downloaded files and workflow log before taking further action.

Real-device testing and code signing remain separate from these automated checks.

## Other install channels

Scoop is live. [WinGet submission #524240](https://github.com/microsoft/winget-pkgs/pull/524240) passed the contributor agreement check and is awaiting package approval. Keep WinGet installation commands out of the user download table until the package is available.

### winget and Scoop

Each published release has a **Manifests-vX.Y.Z** artifact on its workflow run, made by `tools/channel_manifests.py`. To make it for an older release, run `python tools/channel_manifests.py vX.Y.Z --sha256 <hash from the .exe.sha256 file> --date YYYY-MM-DD`; files go to `dist/manifests`.

- **winget:** check the folder with `winget validate --manifest <folder>`, test it with `winget install --manifest <folder>`, then open a pull request that adds `manifests/d/deba608/DebloatKit/<version>/` to [microsoft/winget-pkgs](https://github.com/microsoft/winget-pkgs). The package ID is `deba608.DebloatKit` (winget requires the publisher prefix); its moniker `debloatkit` lets people run `winget install debloatkit`. The installed command is also `debloatkit`.
- **Scoop:** the [bucket workflow](https://github.com/deba608/scoop-bucket/actions/workflows/update.yml) checks hourly at minute 17 UTC. For an immediate check, select **Run workflow** on `main`. Before updating, it verifies the executable against the GitHub asset digest, the published checksum and the release workflow attestation. It uses the bucket’s own GitHub token. No cross-repository write token is needed. If GitHub disables scheduling after 60 days of inactivity, [enable the workflow again](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows).

### Android distribution review

Use the [F-Droid submission checklist](https://f-droid.org/docs/Submitting_to_F-Droid_Quick_Start_Guide/) and target a [reproducible build](https://f-droid.org/docs/Reproducible_Builds/) with the upstream signature. This keeps the same application ID and signing identity as GitHub and Obtainium. Do not advertise F-Droid until an independent rebuild verifies against the published APK.

| Input | Review and remaining evidence |
| --- | --- |
| Gradle | The Android project uses AGP 9.5.3, SDK 37, Google Maven, Maven Central and the plugin portal. Record a compatible JDK and Gradle build environment and resolve the transitive artifacts in a clean builder. |
| Python | Chaquopy 17.2.0 embeds Python 3.11 for two ARM ABIs. No extra pip runtime dependencies are declared. Trace the plugin and native interpreter binaries to source and confirm their acceptability before submission. |
| Shizuku | Both API and provider are pinned to 13.1.5. Verify their transitive dependencies and licenses. The separate Shizuku service is required on the device. |
| Data | Gradle calls `tools/bundle_uad.py`, which downloads the pinned GPL-3.0 list, verifies SHA-256 and writes a notice. Supply that exact input before the offline build, retain the license and notice, and verify the packaged bytes. |

The release workflow signs with `apksigner`. The app ID is `io.github.deba608.debloatkit`. The signing certificate SHA-256 digest for both 2.2.0 and 2.2.1 is `b5de4f1611ebe4762eeb34eb73d8dfffd5985cad9ed3373ad28f56cf1d0a2e59`. A different signing key would prevent a normal in-place update.

### Reproduce and verify an Android release

Open [Verify Android distribution](https://github.com/deba608/debloat-kit/actions/workflows/android-verify.yml), choose **Run workflow** on `main`, and set the current and previous stable tags. Choose **both** for a current release. Choose **rebuild** for a historical tag because Obtainium tracks the latest stable version.

- **repeatable** builds the workflow revision in two clean directories. The second build uses the first build's dependency cache, Gradle offline mode and a local UAD-ng file. Both unsigned APKs must match byte for byte.
- **rebuild** checks out the specified tag and verifies the release download and provenance. A disposable signing key reproduces Android's ZIP alignment. `apksigcopier compare` tests the upstream signature against the rebuilt contents. No production signing secret is available to the job.
- **upgrade** checks the APK identities and performs an [Obtainium update on an emulator](validation-android-workflow.md#obtainium-upgrade).

For the offline build, prefetch the pinned catalog with `python -m tools.bundle_uad /tmp/catalog`. With JDK 17, Python 3.11, Android SDK 37 and Gradle dependencies already cached, run from `android/` on Linux.

```bash
SOURCE_DATE_EPOCH=1704067200 ./gradlew --offline --no-daemon --no-build-cache -PuadList=/tmp/catalog/uad_lists.json assembleRelease
```

The local input must pass the same SHA-256 check as a download. Future releases use hash-based Python bytecode and a sorted Chaquopy asset map. Version 2.2.1 predates those fixes. Its verification recipe restores the original timestamp and JSON key order before packaging. It takes no code or resource contents from the release APK.

F-Droid has not reviewed or published Debloat Kit. A successful GitHub rebuild does not establish acceptance by the F-Droid build server. Before submission, check the transitive dependencies and native runtime against the [inclusion policy](https://f-droid.org/docs/Inclusion_Policy/) and run the metadata recipe in an F-Droid build environment.

### PyPI

The release workflow uses [PyPI Trusted Publishing](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/). The GitHub environment `pypi` permits deployments from `main` and requires approval from `deba608`. No PyPI token is stored.

1. The [first PyPI release](https://pypi.org/project/debloat-kit/2.2.1/) came from [GitHub Actions](https://github.com/deba608/debloat-kit/actions/runs/53114677041). Keep the trusted publisher set to `deba608/debloat-kit`, workflow `release.yml`, environment `pypi`.
2. With the GitHub repository variable `PYPI_PUBLISH` set to `true`, a successful non-preview release builds a wheel and source archive from the release tag. The build installs the wheel in a clean environment and checks the version. Only the subsequent upload job has PyPI publishing permissions.
3. Open the Release run in GitHub Actions. Check the tag and `python-distributions` artifact, then select **Review deployments**, **pypi** and **Approve and deploy**. The GitHub release is already public at this point.
4. Compare both files on [PyPI](https://pypi.org/project/debloat-kit/#files) with the SHA-256 values in the build summary. Install the published version in a clean environment and check `debloat --version` before advertising it.

If the upload fails, inspect the error and the files already on PyPI before retrying. Do not rerun the entire release to retry an upload.

## Build from source

### Windows

From a Windows checkout with Python 3.14, use a virtual environment. In PowerShell run

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install PyInstaller==6.22.1
.\tools\build.ps1
```

The script runs the unit suite, bundles the catalogs and UI, then runs the executable with `--self-test` from the temporary directory. This check starts the loopback server, loads every UI asset and both catalogs, authenticates and quits. It never scans a device. A successful build writes the executable and checksum to `dist`.

### Linux and macOS

From a Linux x64 or Apple silicon Mac checkout with Python 3.14 and `binutils` (PyInstaller needs `objdump`), run

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install PyInstaller==6.22.1
bash tools/build.sh
```

It runs the same tests and self-test and writes `dist/DebloatKit-vX.Y.Z-linux-x86_64` or `dist/DebloatKit-vX.Y.Z-macos-arm64` and its checksum. On macOS, use Python 3.14 from python.org or Homebrew; `binutils` is not needed. The app needs the glibc of the system that built it or newer: the release build runs on Ubuntu 24.04, so it needs glibc 2.39. The macOS app is not signed or notarized, so Gatekeeper blocks it until the user clears the download mark with `xattr`. On Linux and macOS the app only works with Android phones, and it reports errors in the terminal instead of a dialog.

For optional browser regression tests, install Chrome and run `python -m pip install playwright` followed by `python -m tests.browser_smoke`. These checks use simulated devices and temporary history. For a manual demo, run `python -m tests.ui_demo --phone two` and open the printed address.

See the [packaging checklist](superpowers/plans/2026-12-25-packaging.md) for the remaining release checks. Never test removals on a development PC.
