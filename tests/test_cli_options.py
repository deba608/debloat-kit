"""Exercise read-only aliases and filters without reaching a real device."""

import json
import os
import tempfile
import unittest
from unittest.mock import patch

from tests.fakes import FakeAdb, FakeHost, run_cli

NEWS = "Microsoft.BingNews"
WEATHER = "Microsoft.BingWeather"


class CliOptionsTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env = patch.dict(os.environ, DEBLOAT_HOME=home.name)
        env.start()
        self.addCleanup(env.stop)
        self.host = FakeHost(appx=[NEWS, WEATHER, "Microsoft.WindowsStore"])
        host = patch("debloat.windows.commands.get_host", return_value=self.host)
        host.start()
        self.addCleanup(host.stop)

    def test_dry_run_only_dispatches_to_plan(self):
        for platform in ("android", "windows"):
            module = f"debloat.{platform}.commands"
            with patch(module + ".cmd_plan", return_value=0) as plan, patch(module + ".cmd_apply") as apply:
                args = [platform, "apply", "--dry-run", "--yes", "--json", "--category", "news"]
                self.assertEqual(run_cli(args)[0], 0)
                apply.assert_not_called()
                passed = plan.call_args.args[0]
                self.assertTrue(passed.json)
                self.assertEqual(passed.category, ["news"])

    def test_android_preview_reads_inventory_without_starting_a_workflow(self):
        phone = FakeAdb(installed={"com.facebook.katana"})
        with patch("debloat.android.commands.get_adb", return_value=phone), \
                patch("debloat.android.guided.load_uad", return_value={}), \
                patch("builtins.input", side_effect=AssertionError("unexpected prompt")):
            code, out, err = run_cli(["android", "apply", "--dry-run", "--json", "--category", "social"])
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["categories"], ["social"])
        self.assertEqual(phone.uninstall_calls, [])

    def test_preview_matches_plan_and_filters_are_repeated_in_hint(self):
        flags = ["--category", "NEWS", "--category", "weather", "--exclude", WEATHER]
        preview = run_cli(["windows", "apply", "--dry-run", "--yes", *flags])
        self.assertEqual(preview, run_cli(["windows", "plan", *flags]))
        self.assertIn("--category news --category weather", preview[1])
        self.assertEqual(self.host.remove_calls, [])
        code, out, err = run_cli(["windows", "apply", "--dry-run", "--json", *flags])
        self.assertEqual(code, 0, err)
        self.assertEqual([row["id"] for row in json.loads(out)["planned"]], [NEWS])

    def test_apply_intersects_only_with_category(self):
        code, _, err = run_cli(["windows", "apply", "--category", "news", "--only", WEATHER, "--yes"])
        self.assertEqual(code, 0, err)
        self.assertEqual(self.host.remove_calls, [])
        code, _, err = run_cli(["windows", "apply", "--category", "weather", "--yes"])
        self.assertEqual(code, 0, err)
        self.assertEqual(self.host.remove_calls, [WEATHER])

    def test_invalid_category_blocks_entire_apply(self):
        code, _, err = run_cli(["windows", "apply", "--category", "news", "--category", "typo", "--yes"])
        self.assertEqual(code, 1)
        self.assertIn("typo", err)
        self.assertEqual(self.host.remove_calls, [])

    def test_json_without_preview_does_not_remove(self):
        with self.assertRaises(SystemExit):
            run_cli(["windows", "apply", "--yes", "--json"])
        self.assertEqual(self.host.remove_calls, [])

    def test_preview_completion_includes_json_only_after_dry_run(self):
        from debloat.completion import _words
        options = _words()
        for platform in ("android", "windows"):
            self.assertNotIn("--json", options[platform + ":apply"].split())
            self.assertIn("--json", options[platform + ":preview"].split())
            self.assertNotIn("--yes", options[platform + ":preview"].split())

    def test_shell_scripts_are_generated_offline(self):
        for shell, registration in (("bash", "complete -F"), ("powershell", "Register-ArgumentCompleter")):
            code, out, err = run_cli(["completion", shell])
            self.assertEqual(code, 0, err)
            for keyword in (registration, "minimal", "--category", "--dry-run", WEATHER):
                self.assertIn(keyword, out)


class AdsCompletionTests(unittest.TestCase):
    def test_nested_ads_options_are_platform_specific(self):
        from debloat.completion import _words
        options = _words()
        for platform in ("android", "windows"):
            self.assertIn("ads", options[platform].split())
            self.assertEqual(set(options[platform + ":ads"].split()), {"plan", "apply", "restore", "--help"})
            for action in ("plan", "apply", "restore"):
                flags = options[platform + ":ads:" + action].split()
                self.assertIn("--json", flags)
                self.assertEqual("--device" in flags, platform == "android")
                self.assertEqual("--yes" in flags, action == "apply")
                self.assertEqual("--server" in flags, platform == "android" and action != "restore")
                self.assertEqual("--replace" in flags, platform == "android" and action == "apply")

    def test_powershell_nested_completion_executes(self):
        import shutil
        import subprocess
        from debloat.completion import script
        ps = shutil.which("powershell") or shutil.which("pwsh")
        if not ps:
            self.skipTest("PowerShell unavailable")
        with tempfile.TemporaryDirectory() as folder:
            from pathlib import Path
            path = Path(folder) / "complete.ps1"
            path.write_text(script("powershell") + "\n" + r'''
$lines = @('debloat android ads ', 'debloat android ads apply --s', 'debloat windows ads restore --j', 'debloat android ads apply --server ')
foreach ($line in $lines) {
    $result = [System.Management.Automation.CommandCompletion]::CompleteInput($line, $line.Length, $null)
    ConvertTo-Json -Compress -InputObject @($result.CompletionMatches | ForEach-Object { $_.CompletionText })
}
''', encoding="utf-8")
            result = subprocess.run([ps, "-NoProfile", "-File", str(path)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertIn("apply", rows[0])
        self.assertIn("--server", rows[1])
        self.assertIn("--json", rows[2])
        self.assertNotIn("--server", rows[2])
        self.assertNotIn("--replace", rows[3])


class FileCompletionTests(unittest.TestCase):
    """Options that take a file must offer file names, never flags."""

    LINES = (
        "debloat windows plan --from-file my",
        "debloat android plan --save my",
        "debloat windows restore --backup my",
        "debloat windows ads plan --from-file my",
    )

    def setUp(self):
        from pathlib import Path
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        (self.folder / "my choices.json").write_text("{}", encoding="utf-8")
        (self.folder / "other.json").write_text("{}", encoding="utf-8")

    def test_bash_offers_files(self):
        import shutil
        import subprocess
        from debloat.completion import script
        bash = shutil.which("bash")
        # On Windows, bash can be the WSL launcher without any Linux installed.
        if not bash or subprocess.run([bash, "-c", "exit 0"], capture_output=True, check=False).returncode:
            self.skipTest("Bash unavailable")
        calls = "".join(
            f"COMP_WORDS=({line}); COMP_CWORD={len(line.split()) - 1}; _debloat_complete; "
            "printf '%s|' \"${COMPREPLY[@]}\"; echo\n" for line in self.LINES
        )
        # WSL can keep its launch directory locked after bash exits. Enter the
        # fixture inside bash so Windows can remove it immediately on cleanup.
        source = 'cd -- "$1" || exit 1\n' + script("bash") + "\n" + calls
        result = subprocess.run([bash, "-s", "--", self.folder.name], input=source.encode(), cwd=self.folder.parent,
                                capture_output=True, check=False)
        self.assertEqual((result.returncode, result.stderr), (0, b""))
        self.assertEqual(result.stdout.decode().split("\n")[:-1], ["my choices.json|"] * len(self.LINES))

    def test_powershell_offers_files(self):
        import shutil
        import subprocess
        from debloat.completion import script
        ps = shutil.which("powershell") or shutil.which("pwsh")
        if not ps:
            self.skipTest("PowerShell unavailable")
        path = self.folder / "complete.ps1"
        # With nothing typed yet, PowerShell must not offer flags as the file name.
        empty = [line.removesuffix("my") for line in self.LINES]
        lines = ",".join(f"'{line}'" for line in [*self.LINES, *empty])
        path.write_text(script("powershell") + "\nforeach ($line in @(" + lines + r''')) {
    $result = [System.Management.Automation.CommandCompletion]::CompleteInput($line, $line.Length, $null)
    ConvertTo-Json -Compress -InputObject @($result.CompletionMatches | ForEach-Object { $_.CompletionText })
}
''', encoding="utf-8")
        result = subprocess.run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(path)], cwd=self.folder,
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(len(rows), 2 * len(self.LINES))
        for line, row in zip([*self.LINES, *empty], rows):
            with self.subTest(line=line):
                self.assertIn("my choices.json", " ".join(row))
                self.assertEqual(any(name.startswith("--") for name in row), False)
                self.assertEqual("other.json" in " ".join(row), line in empty)
