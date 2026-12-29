# Contributing to Debloat Kit

Thanks for helping make Debloat Kit safer and more useful. Issues and pull requests are welcome.

Please follow the [Code of Conduct](CODE_OF_CONDUCT.md). Report security problems privately, as described in [SECURITY.md](SECURITY.md), not in public issues.

## What helps most

| Contribution | Include |
| --- | --- |
| **Catalog entry** | The exact package or app ID, a proposed rating (`safe`, `advanced`, `unsafe` or `never`), what the app does, what stops working without it, and the device or Windows build you checked. |
| **Device report** | Brand, model, Android version, region or OEM build, what you removed, and whether anything broke or came back after restore. |
| **Windows app ID** | A verified winget ID or Microsoft Store product ID, so restores work. |
| **Bug report** | `debloat --version`, the command or page you used, the printed error, and whether `restore` worked. |

Rate an entry `safe` only when the system does not depend on it. `safe` means safe for the system, not "nobody uses it". When unsure, choose `advanced`.

Never paste serial numbers, account names or a full `state.json` without checking them for personal information first.

## Development setup

Debloat Kit and its unit tests need only Python 3.10 or newer, with no third-party packages.

```bash
git clone https://github.com/deba608/debloat-kit.git
cd debloat-kit
python -m unittest discover -s tests -t .     # unit tests, on fake phones and PCs
python -m tests.ui_demo                        # browser page with fake devices
```

Tests never touch a real phone or PC. Use the fakes in [`tests/fakes.py`](tests/fakes.py) for new tests.

## Before you open a pull request

CI runs these checks on Windows and Linux with Python 3.10 and 3.14. Run them locally first:

```bash
python -m pip install -e ".[dev]"
python -m ruff check debloat tests tools                                                   # lint
python -m coverage run -m unittest discover -s tests -t . && python -m coverage report     # coverage, 85% minimum
python -m tests.browser_smoke                                                              # browser tests (need Google Chrome)
python -m tests.browser_ads_smoke
```

The optional `dev` extra pins Ruff, coverage and Playwright to the CI versions. If your virtual environment uses uv without pip, run `uv pip install -e ".[dev]"`. The browser checks use Google Chrome by default, as in CI. To use Playwright's Chromium instead, run `python -m playwright install chromium` and set `DEBLOAT_TEST_BROWSER` to `chromium` before starting either browser check.

Then:

- Add a line under **Unreleased** in [CHANGELOG.md](CHANGELOG.md) for anything users will notice, written for users rather than developers.
- Update the [README](README.md) and the guides in [`docs/`](docs/) when behavior or wording changes. A test checks that the catalog counts in the README match the catalogs.
- Use a [Conventional Commits](https://www.conventionalcommits.org/) title that says what changed, such as `fix(android): keep history after reconnecting over Wi-Fi`.
- Keep each pull request to one change.

## Catalog files

| File | What it holds |
| --- | --- |
| [`debloat/data/android_packages.json`](debloat/data/android_packages.json) | Android packages with rating, label and reason |
| [`debloat/data/android_rules.json`](debloat/data/android_rules.json) | Protected Android packages and roles |
| [`debloat/data/windows_apps.json`](debloat/data/windows_apps.json) | Windows Store and classic apps with winget and Store IDs |
| [`debloat/data/windows_ad_settings.json`](debloat/data/windows_ad_settings.json) | Windows ad and suggestion settings |

### Review UAD-ng updates

Run `python tools/update_uad_pin.py --check` from the root. The default is also read-only. Add `--json` for a structured report. A successful comparison exits 0 with status `changed` or `unchanged`. A failed download, invalid list or baseline checksum mismatch exits 1 with status `error`.

1. Compare the candidate with the verified pin. Review every addition, removal, rating and dependency change, including `neededBy`. Inspect changed descriptions upstream because the Android policy uses them. Check local catalog ratings, protected packages and rules even when the overall package count stays constant.
2. Investigate any `conflict` or `relaxed` flag. Preserve local protections. Record the decision and any changed upstream license terms in the pull request. Keep upstream descriptions out of the MIT catalog.
3. After review, run `python tools/update_uad_pin.py --reviewed FULL_COMMIT` with the full candidate SHA. If upstream moved, compare again. Review the pin diff, update the changelog and run `python -m unittest discover -s tests -t .`. Verify the Android bundle and its notice before release.

The monthly GitHub workflow checks the default branch and updates one bot issue per candidate, including closed issues without reopening them. It never commits a pin. The APK carries the list revision and source in `debloat/data/UAD-NOTICE.txt` and the upstream license in `assets/UAD-LICENSE.txt`.

## Releases

The maintainer publishes releases with the **Release** workflow in GitHub Actions. It bumps the version, builds and checks the Windows, macOS and Linux apps, and writes release notes from the changelog. See [docs/packaging.md](docs/packaging.md).

## License

By contributing, you agree that your contributions are released under the [MIT License](LICENSE).
