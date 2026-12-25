import unittest
from types import SimpleNamespace

from debloat.hints import apply_command


class ApplyCommandTests(unittest.TestCase):
    def test_default(self):
        args = SimpleNamespace(profile="safe", only=None, exclude=None)
        self.assertEqual(apply_command("windows", args), "debloat windows apply")

    def test_all_options(self):
        args = SimpleNamespace(profile="advanced", only=["a.b", "c.d"], exclude=["e.f"], device="S1")
        self.assertEqual(
            apply_command("android", args),
            "debloat android apply --device SERIAL --profile advanced --only a.b --only c.d --exclude e.f",
        )

    def test_redacts_unusual_serial(self):
        args = SimpleNamespace(profile="safe", only=None, exclude=None, device="adb-X (2)._tcp")
        self.assertEqual(apply_command("android", args), 'debloat android apply --device SERIAL')


if __name__ == "__main__":
    unittest.main()
