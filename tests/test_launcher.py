import unittest
from unittest.mock import patch

from tools import launcher


class LauncherTests(unittest.TestCase):
    def test_self_test_never_probes_devices(self):
        with patch("debloat.ui.api.Api._devices", side_effect=AssertionError), \
                patch("webbrowser.open", side_effect=AssertionError):
            self.assertEqual(launcher.main(["--self-test"]), 0)

    def test_failed_browser_launch_is_visible(self):
        with patch("webbrowser.open", return_value=False), patch.object(launcher, "show_error") as error:
            self.assertEqual(launcher.main([]), 1)
            self.assertIn("browser", error.call_args.args[0])

    def test_bundle_library_path_is_not_passed_on(self):
        environ = {"LD_LIBRARY_PATH": "/tmp/_MEI1", "LD_LIBRARY_PATH_ORIG": "/opt/lib"}
        launcher.restore_library_path(environ)
        self.assertEqual(environ, {"LD_LIBRARY_PATH": "/opt/lib"})
        environ = {"LD_LIBRARY_PATH": "/tmp/_MEI1"}
        launcher.restore_library_path(environ)
        self.assertEqual(environ, {})
