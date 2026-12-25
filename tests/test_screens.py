import unittest
from types import SimpleNamespace
from subprocess import CompletedProcess

from debloat.android.screens import screens


VIVO = "com.vivo.appstore"
OPPO = "com.heytap.market"
WARNING = "App recommendations provided by V-Appstore will be unavailable"


def screen(pkg, nodes):
    return (
        f'<hierarchy><node package="{pkg}" bounds="[0,0][1080,2400]">'
        + "".join(f'<node package="{pkg}" {attrs}/>' for attrs in nodes)
        + "</node></hierarchy>"
    )


def settings(on, extra=None):
    return screen(
        VIVO,
        [
            'text="Settings"',
            'text="Create Apps on the home screen" bounds="[10,30][700,90]"',
            'checkable="true" checked="false" bounds="[0,10][1080,100]"',
            f'checkable="true" checked="{on}" bounds="[800,40][920,80]"',
            'text="Create Games on the home screen" bounds="[10,150][700,210]"',
            'checkable="true" checked="false" bounds="[860,140][920,220]"',
        ]
        + (extra or []),
    )


class TestScreens(unittest.TestCase):
    def setUp(self):
        self.info = {"brand": "vivo"}
        self.logs, self.comments, self.calls, self.xml = [], [], [], []
        self.actions = SimpleNamespace(
            info=self.info, log=lambda *args: self.logs.append(args), comment=self.comments.append
        )
        self.installed = VIVO

    def check(self, pkg=VIVO):
        return screens(self, SimpleNamespace(serial="device"), self.actions, {pkg})

    def shell(self, serial, cmd, check=False):
        self.calls.append(cmd)
        out = ""
        if cmd == "pm list packages --user 0 " + self.installed:
            out = "package:" + self.installed
        elif cmd.startswith("uiautomator"):
            out = "UI hierchary dumped to: /sdcard/ui.xml"
        elif cmd.startswith("cat "):
            out = self.xml.pop(0)
        return CompletedProcess([], 0, out, "")

    def test_small_switch_and_only_expected_confirmation(self):
        self.xml = [
            settings("true"),
            screen(VIVO, [f'text="{WARNING}"', 'text="Cancel"', 'text="Close" bounds="[100,600][300,700]"']),
            settings("false"),
            settings("false"),
        ]
        self.xml += [screen("com.bbk.launcher2", ['content-desc="Apps,Folder,"'])] * 5
        self.assertFalse(self.check())
        self.assertEqual(
            [x for x in self.calls if x.startswith("input tap")], ["input tap 860 60", "input tap 200 650"]
        )
        self.assertEqual(self.calls.count("rm /sdcard/ui.xml"), self.calls.count("cat /sdcard/ui.xml"))
        self.assertTrue(self.comments)

    def test_overlay_or_ambiguous_switch_no_tap(self):
        for extra in ('text="Sign in"', 'checkable="true" checked="true" bounds="[950,40][1060,70]"'):
            self.xml = [settings("true", [extra])]
            self.assertTrue(self.check())
        self.assertFalse(any(x.startswith("input tap") for x in self.calls))

    def test_no_action_on_absent_store(self):
        self.installed = "com.other"
        self.assertFalse(self.check())
        self.assertEqual(self.calls, ["pm list packages --user 0 " + VIVO])

    def test_exact_tile_not_folder(self):
        self.info["brand"] = "realme"
        self.installed = OPPO
        page = screen(
            OPPO,
            [
                'text="Settings"',
                'text="Security test for apps not from App Market" bounds="[10,10][700,100]"',
                'checkable="true" checked="true" bounds="[800,10][900,100]"',
                'text="Hot apps &amp; hot games" bounds="[10,200][700,300]"',
                'checkable="true" checked="false" bounds="[800,200][900,300]"',
            ],
        )
        folder = 'content-desc="Folder: Games" bounds="[20,20][100,140]"'
        home = "com.android.launcher"
        remove = 'text="Remove" bounds="[20,120][180,200]"'
        dialog = 'text="The shortcut will disappear from the Home screen"'
        self.xml = [
            page,
            screen(home, [folder, 'content-desc="AppLong" bounds="[200,200][300,300]"']),
            screen(home, [remove]),
            screen(home, [remove, dialog, 'text="Remove" bounds="[200,600][400,700]"']),
        ]
        self.xml += [screen(home, [folder])] * 6
        self.assertFalse(self.check(OPPO))
        self.assertEqual([x for x in self.calls if x.endswith(" 1200")], ["input swipe 250 250 250 250 1200"])
        self.assertEqual(
            [x for x in self.calls if x.startswith("input tap")], ["input tap 100 160", "input tap 300 650"]
        )
