import shutil
import tempfile
import unittest
from pathlib import Path

from tools.release import bump_version, prepare, FILES


class ReleaseTests(unittest.TestCase):
    def test_android_asset_reaches_publish_and_verification(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github/workflows/release.yml").read_text(encoding="utf-8")
        for job in ("preview", "publish"):
            self.assertRegex(workflow, rf"  {job}:\s+needs: \[[^\]]*android")
        publish = (root / "tools/publish.sh").read_text(encoding="utf-8")
        self.assertIn('apk="DebloatKit-$TAG-android.apk"', publish)
        self.assertIn('check_digest "$apk"', publish)
        self.assertIn("[$apk.sha256]", publish)
        self.assertIn('--pattern "$apk" --pattern "$apk.sha256"', publish)
        self.assertIn('"dist/$apk" "dist/$apk.sha256"', publish)

    def test_every_build_records_its_source_tree_and_publish_checks_them(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github/workflows/release.yml").read_text(encoding="utf-8")
        publish = (root / "tools/publish.sh").read_text(encoding="utf-8")
        self.assertEqual(workflow.count("bash tools/source_tree.sh"), 3)  # verify matrix, macOS, Android
        for build in ("windows", "linux", "macos", "android"):
            self.assertIn(build, workflow[workflow.index("source-tree-"):])
        self.assertIn("for build in windows linux macos android; do", publish)
        self.assertIn('fail "The $build build used different sources than the release commit"', publish)
        # The Android tree is recorded before Gradle generates anything.
        android = workflow[workflow.index("  android:"):workflow.index("  preview:")]
        self.assertLess(android.index("source_tree.sh"), android.index("gradlew"))

    def test_only_publish_attests_and_publication_verifies_attestations(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github/workflows/release.yml").read_text(encoding="utf-8")
        publish_job = workflow[workflow.index("  publish:"):]
        self.assertEqual(workflow.count("actions/attest-build-provenance@"), 1)
        self.assertIn("actions/attest-build-provenance@", publish_job)
        self.assertIn("id-token: write", publish_job)
        self.assertEqual(workflow.count("id-token: write"), 2)  # publish, and the opt-in PyPI job
        preview_job = workflow[workflow.index("  preview:"):workflow.index("  publish:")]
        self.assertNotIn("id-token", preview_job)
        self.assertRegex(workflow, r"attest-build-provenance@[0-9a-f]{40} ")
        for name in ("}}.exe", "}}-linux-x86_64", "}}-macos-arm64", "}}-android.apk"):
            self.assertIn(name + "\n", publish_job)
        script = (root / "tools/publish.sh").read_text(encoding="utf-8")
        self.assertIn('--signer-workflow "$GITHUB_REPOSITORY/.github/workflows/release.yml"', script)
        self.assertLess(script.index("gh attestation verify"), script.index("--draft=false"))

    def test_no_tracked_text_file_is_stored_with_crlf(self):
        """source_tree.sh normalises to LF, so a CRLF blob can never match its own tag."""
        import subprocess
        root = Path(__file__).resolve().parents[1]
        try:
            listing = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], check=True,
                                     capture_output=True, text=True).stdout
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("needs a Git checkout")
        offenders = []
        for name in filter(None, listing.split("\0")):
            blob = subprocess.run(["git", "-C", str(root), "cat-file", "-p", f"HEAD:{name}"],
                                  check=True, capture_output=True).stdout
            if b"\r\n" in blob and b"\0" not in blob:  # NUL means Git treats it as binary
                offenders.append(name)
        self.assertEqual(offenders, [], "commit these with LF endings; see .gitattributes")

    def test_source_tree_matches_the_commit_of_the_same_files(self):
        import os
        import subprocess
        bash = shutil.which("bash")
        if not bash or "system32" in bash.lower():
            self.skipTest("needs Git Bash or a Unix shell")
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            clone = Path(folder) / "repo"
            def git(*args):
                return subprocess.run(["git", "-C", str(clone), *args], check=True,
                                      capture_output=True, text=True).stdout.strip()

            subprocess.run(["git", "clone", "-q", "--local", "--no-hardlinks", str(root), str(clone)], check=True)
            script = str(root / "tools" / "source_tree.sh")
            env = {**os.environ, "RUNNER_TEMP": folder}

            def record(name):
                subprocess.run([bash, script, f"dist/{name}.txt"], cwd=clone, env=env, check=True,
                               capture_output=True)
                return (clone / "dist" / f"{name}.txt").read_text().strip()

            self.assertEqual(record("clean"), git("rev-parse", "HEAD^{tree}"))
            readme = clone / "README.md"
            readme.write_text(readme.read_text(encoding="utf-8") + "\nprepared\n", encoding="utf-8")
            prepared = record("prepared")
            self.assertNotEqual(prepared, git("rev-parse", "HEAD^{tree}"))
            self.assertEqual(git("status", "--porcelain", "--", "README.md"), "M README.md")  # index untouched
            git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qam", "release")
            self.assertEqual(prepared, git("rev-parse", "HEAD^{tree}"))

    def test_pypi_job_is_opt_in_and_uses_trusted_publishing(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github/workflows/release.yml").read_text(encoding="utf-8")
        job = workflow[workflow.index("  pypi:"):]
        build = workflow[workflow.index("  pypi_build:"):workflow.index("  pypi:")]
        self.assertIn("needs: [prepare, publish]", build)
        self.assertIn("if: vars.PYPI_PUBLISH == 'true'", build)
        self.assertIn("ref: ${{ needs.prepare.outputs.tag }}", build)
        self.assertNotIn("id-token:", build)
        self.assertIn("needs: pypi_build", job)
        self.assertIn("environment: pypi", job)
        self.assertIn("id-token: write", job)
        self.assertNotIn("actions/checkout", job)
        self.assertIn("actions/download-artifact@", job)
        for stage in (build, job):
            self.assertIn("name: python-distributions", stage)
        self.assertRegex(job, r"pypa/gh-action-pypi-publish@[0-9a-f]{40} ")
        self.assertNotIn("secrets.", job)
        self.assertIn("tools/channel_manifests.py", workflow[workflow.index("  publish:"):workflow.index("  pypi:")])

    def test_bumps_reset_lower_components(self):
        for part, expected in [("major", "2.0.0"), ("minor", "1.10.0"), ("patch", "1.9.11")]:
            self.assertEqual(bump_version("1.9.10", part), expected)
        for bad in ("1.0", "v1.2.3", "1.2.3-rc1", "1.02.3"):
            with self.assertRaises(ValueError):
                bump_version(bad, "patch")
        with self.assertRaises(ValueError):
            bump_version("1.2.3", "other")

    def test_prepare_updates_current_metadata_and_preserves_history(self):
        from debloat import __version__
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in FILES:
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(Path(__file__).resolve().parents[1] / name, root / name)
            log = root / "CHANGELOG.md"
            previous = log.read_text(encoding="utf-8")
            old_entry = previous.split("## [" + __version__ + "]", 1)[1].split("[Unreleased]:")[0]
            with self.assertRaises(ValueError):
                prepare(root, "patch", "2026-12-26", "v0.0.0")
            self.assertEqual(previous, log.read_text(encoding="utf-8"))
            new = prepare(root, "minor", "2026-12-26", "v" + __version__)
            for name in FILES:
                self.assertIn(new, (root / name).read_text(encoding="utf-8"))
            for name in ("README.md", "docs/packaging.md"):
                text = (root / name).read_text(encoding="utf-8")
                self.assertIn(f"DebloatKit-v{new}.exe", text)
                self.assertNotIn(f"DebloatKit-v{__version__}.exe", text)
                self.assertNotIn("DebloatKit.exe", text)
            updated = log.read_text(encoding="utf-8")
            self.assertIn(old_entry, updated)
            self.assertIn(f"## [Unreleased]\n\n## [{new}] - 2026-12-26", updated)
            self.assertIn(f"compare/v{__version__}...v{new}", updated)
            self.assertIn(f"compare/v{new}...HEAD", updated)
