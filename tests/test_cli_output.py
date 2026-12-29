"""Freeze the CLI's output, exit codes and saved files.

Run with UPDATE_GOLDEN=1 to rewrite tests/golden after an intended change.
"""

import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from debloat.android.adb import AdbError
from debloat import selection
from debloat.windows.system import Win32App, WinHostError
from tests.fakes import SAFE_THREE, FakeAdb, FakeHost, run_cli

GOLDEN = Path(__file__).parent / "golden"
PHONE_APPS = SAFE_THREE | {"com.google.android.apps.photos", "com.google.android.gms"}
NEWS, NEWS_STORE_ID, DROPBOX = "Microsoft.BingNews", "9WZDNCRFHVFW", "Dropbox.Dropbox"
KATANA = "com.facebook.katana"


def pc(**kwargs):
    return FakeHost(
        appx=[NEWS, "Microsoft.GetHelp", "Microsoft.MicrosoftStickyNotes", "Microsoft.WindowsStore"],
        win32=[Win32App("Dropbox", "1.0")],
        **kwargs,
    )


def phone(**kwargs):
    return FakeAdb(installed=PHONE_APPS, system=PHONE_APPS - {"com.netflix.mediaclient"}, **kwargs)


# name: list of (device factory, arguments). Later steps reuse the same home folder.
WINDOWS = {
    "plan-from-file": [(pc, "plan --from-file choices.json")],
    "scan": [(pc, "scan")],
    "plan": [(pc, "plan")],
    "plan-advanced-json": [(pc, "plan --profile advanced --json")],
    "apply": [(pc, "apply --yes")],
    "apply-aborted": [(pc, "apply")],
    "apply-failure": [(lambda: pc(remove_fail={NEWS}), "apply --yes")],
    "apply-timeout": [(lambda: pc(uninstall_raise={NEWS: WinHostError("Command timed out")}), "apply --yes")],
    "apply-ctrl-c": [(lambda: pc(uninstall_raise={NEWS: KeyboardInterrupt()}), "apply --yes")],
    "restore": [(pc, "apply --yes"), (FakeHost, "restore --all")],
    "restore-failure": [
        (pc, "apply --yes"),
        (lambda: FakeHost(install_fail={NEWS_STORE_ID, DROPBOX}), "restore --all"),
    ],
    "restore-already-installed": [(pc, "apply --yes"), (pc, "restore --all")],
}
ANDROID = {
    "plan-from-file": [(phone, "plan --from-file choices.json")],
    "scan": [(phone, "scan")],
    "plan": [(phone, "plan")],
    "plan-advanced-json": [(phone, "plan --profile advanced --json")],
    "apply": [(phone, "apply")],
    "apply-aborted": [(phone, "apply --yes")],
    "apply-failure": [(lambda: phone(uninstall_fail={KATANA}), "apply")],
    "apply-timeout": [(lambda: phone(uninstall_raise={KATANA: AdbError("ADB command timed out")}), "apply")],
    "apply-ctrl-c": [(lambda: phone(uninstall_raise={KATANA: KeyboardInterrupt()}), "apply")],
    "apply-disconnect": [(lambda: phone(disconnect_on=KATANA), "apply")],
    "restore": [(phone, "apply"), (FakeAdb, "restore --all")],
    "restore-failure": [(phone, "apply"), (lambda: FakeAdb(install_fail={KATANA}), "restore --all")],
    "restore-already-installed": [(phone, "apply"), (phone, "restore --all")],
    "restore-disconnect": [(phone, "apply"), (lambda: FakeAdb(disconnect_on=KATANA), "restore --all")],
}


def normalize(text, home):
    text = text.replace(home.replace("\\", "\\\\"), "<HOME>").replace(home, "<HOME>")
    text = text.replace("<HOME>\\backups\\", "<HOME>/backups/")
    text = text.replace("<HOME>\\choices.json", "<HOME>/choices.json")
    text = re.sub(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00", "<TIME>", text)
    text = re.sub(r"<HOME>[/\\]android[/\\]session-[\w-]+[/\\]?", "<SESSION>/", text)
    text = re.sub(r"\d{4}-\d\d-\d\d", "<DATE>", text)
    return re.sub(r"\d{8}T\d{6}", "<TIME>", text)


class CliOutputTests(unittest.TestCase):
    maxDiff = None

    def run_case(self, platform, steps):
        factory = "debloat.windows.commands.get_host" if platform == "windows" else "debloat.android.commands.get_adb"
        parts = []
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {"DEBLOAT_HOME": home}):
            for make_device, arguments in steps:
                argv = arguments.split()
                if "--from-file" in argv:
                    path = Path(home) / "choices.json"
                    selection.write(path, platform, [NEWS if platform == "windows" else KATANA])
                    argv[-1] = str(path)
                def answer(prompt):
                    if prompt.startswith("Your selection"):
                        return next(replies)
                    return prompt.split(" / ")[0] if not prompt.startswith("yes") else "no"
                replies = iter(["go + all Recommended","none"])
                with patch(factory, return_value=make_device()), patch("builtins.input", side_effect=answer if platform=="android" else EOFError), patch("debloat.android.guided.load_uad",return_value={}), patch("debloat.android.survey.platform.system",return_value="Windows"):
                    code, out, err = run_cli([platform, *argv])
                parts.append(f"$ {platform} {arguments}\nexit {code}\n--- stdout\n{out}--- stderr\n{err}")
            for path in sorted(Path(home).rglob("*.json")):
                if "session-" in str(path):
                    continue
                parts.append(f"=== {path.relative_to(home).as_posix()}\n{path.read_text(encoding='utf-8')}")
            return normalize("\n".join(parts), home)

    def check(self, platform, cases):
        for name, steps in cases.items():
            with self.subTest(case=f"{platform}-{name}"):
                actual = self.run_case(platform, steps)
                path = GOLDEN / f"{platform}-{name}.txt"
                if os.environ.get("UPDATE_GOLDEN"):
                    GOLDEN.mkdir(exist_ok=True)
                    path.write_text(actual, encoding="utf-8")
                self.assertTrue(path.exists(), f"Missing {path}. Run with UPDATE_GOLDEN=1 and review the result.")
                self.assertEqual(actual, path.read_text(encoding="utf-8"))

    def test_windows(self):
        self.check("windows", WINDOWS)

    def test_android(self):
        self.check("android", ANDROID)


if __name__ == "__main__":
    unittest.main()
