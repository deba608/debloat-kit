"""Offline safety regressions for the Android review."""

import hashlib

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from debloat.android.policy import classify, dependencies, load_uad


def entry(removal="Recommended", description="Optional demo app", **kwargs):
    return dict(
        {"list": "Oem", "description": description, "dependencies": [], "neededBy": [], "removal": removal},
        **kwargs,
    )


def review(packages, catalog=None, **kwargs):
    packages = set(packages)
    info = dict(installed=packages, sdk=35, system=packages - kwargs.get("downloaded", set()))
    info.update(kwargs)
    return classify(info, catalog if catalog is not None else {p: entry() for p in packages})


def groups(rows, group):
    return {r["package"]: r["action"] for r in rows if r["group"] == group}


class PolicyTests(unittest.TestCase):
    def test_safety_overrides_every_tier(self):
        safe = set(
            """com.oem.new_OTA com.android.systemuioverlay com.android.providers.media
            com.android.vending com.google.android.gms com.sec.spp.push com.vivo.daemonService
            com.oplus.securepay com.mediatek.wfo.impl com.motorola.launcherconfig com.oem.siminfo
            com.oem.knoxservice com.oem.themeManager com.lge.faceglance.trustagent
            com.oplus.keyguard.clock.magazine com.samsung.android.samsungpass.foo com.glance.internet
            com.oem.wifihelper com.iqoo.secure com.huawei.photos""".split()
        )
        rows = review(
            safe | {"com.oem.rotation"}, protected={"com.glance.internet"}, busy=safe, overlays=safe
        )
        self.assertEqual(groups(rows, "Keep").keys(), safe)
        self.assertEqual(groups(rows, "Recommended"), {"com.oem.rotation": "uninstall"})
        self.assertFalse(groups(rows, "C"))
        self.assertFalse(groups(rows, "A3"))

    def test_feed_exceptions_and_protected_roles(self):
        data = {
            "com.glance.lockscreenM": entry(),
            "com.oem.panel": entry("Unsafe", "Lock-screen magazine"),
            "com.coloros.pictorial": entry(),
            "com.samsung.android.dynamiclock": entry("Advanced"),
            "com.google.android.apps.magazines": entry(),
            "com.heytap.browser": entry(),
            "com.samsung.android.service.pentastic": entry(),
        }
        rows = review(data, data, unresolved_roles={"browser"})
        self.assertEqual(
            groups(rows, "A1"),
            {
                "com.glance.lockscreenM": "uninstall",
                "com.oem.panel": "restrict",
                "com.coloros.pictorial": "restrict",
                "com.samsung.android.dynamiclock": "uninstall",
            },
        )
        self.assertIn("com.heytap.browser", groups(rows, "Keep"))

    def test_ad_and_store_precedence(self):
        store = "com.vivo.appstore"
        data = {
            store: entry(description="App store with ads"),
            "com.oem.promo": entry("Advanced", "Shows ads"),
            "com.oem.cool": entry("Expert", "Shows ads"),
            "com.motorola.smartfeed": entry(),
        }
        rows = review(data, data, overlays={store})
        self.assertEqual(
            groups(rows, "A2"), {"com.oem.promo": "uninstall", "com.motorola.smartfeed": "uninstall"}
        )
        self.assertEqual(groups(rows, "Expert"), {"com.oem.cool": "disable"})
        self.assertEqual(groups(rows, "A4"), {store: "mute"})
        self.assertEqual(groups(rows, "A3"), {store: "restrict"})
        rows = review(set(data) | {"com.android.vending"}, data, overlays={store})
        self.assertEqual(groups(rows, "A4"), {store: "uninstall"})
        self.assertFalse(groups(rows, "A3"))

    def test_only_known_user_facing_overlays(self):
        names = {
            "com.vivo.weather",
            "com.vivo.screenrecorder",
            "com.truecaller",
            "com.miui.powerkeeper",
            "com.oem.calculator",
            "com.whatsapp",
            "com.unknown",
        }
        rows = review(names, {}, overlays=names, launchable=names)
        self.assertEqual(groups(rows, "A3"), {"com.vivo.weather": "restrict"})
        self.assertIn("com.unknown", groups(rows, "Keep"))

    def test_personal_and_partner_precedence(self):
        personal = set(
            """com.google.android.gm com.google.android.apps.mapslite com.jio.myjio
            com.google.android.apps.nbu.paisa.user com.whatsapp com.netflix.mediaclient
            com.vivo.assistantfunction net.oneplus.clock com.dot.app.sancharsaathi
            com.google.android.apps.photos com.samsung.android.forest com.facebook.orca""".split()
        )
        partner = {
            "com.katanlabs.matchballgame",
            "com.facebook.katana",
            "com.phonepe.app",
            "com.spotify.music",
        }
        rows = review(personal | partner, downloaded=partner, preloaded=partner)
        self.assertEqual(groups(rows, "Personal").keys(), personal)
        self.assertEqual(groups(rows, "Recommended").keys(), partner)
        for row in rows:
            if row["group"] == "Recommended":
                self.assertIn("Partner preload", row["reason"])

    def test_background_exclusions(self):
        names = {
            "com.google.android.gm",
            "com.whatsapp",
            "com.phonepe.app",
            "com.nebula.arrows",
            "com.oem.vpn",
            "com.oem.clock",
            "com.oem.health",
            "com.oem.news",
            "com.oem.shopping",
        }
        options = dict(downloaded=names, busy=names, buckets={"com.oem.news": 5, "com.oem.shopping": 50})
        rows = review(names, **options)
        self.assertEqual(groups(rows, "C").keys(), {"com.google.android.gm", "com.nebula.arrows"})
        self.assertFalse(groups(review(names, sdk=23, **options), "C"))

    def test_old_device_undo_and_case(self):
        data = {"com.demo.basic": entry(), "com.demo.extra": entry("Expert"), "com.nebula.arrows": entry()}
        for sdk, restore, basic, extra in [
            (21, False, "hide", "hide"),
            (24, False, "disable", "disable"),
            (25, True, "uninstall", "disable"),
            (33, True, "uninstall", "disable"),
        ]:
            rows = review(
                {"com.Demo.basic", "com.demo.extra", "com.nebula.arrows"},
                data,
                sdk=sdk,
                restore=restore,
                downloaded={"com.nebula.arrows"},
            )
            self.assertEqual(
                groups(rows, "Recommended"), {"com.Demo.basic": basic, "com.nebula.arrows": "uninstall"}
            )
            self.assertEqual(groups(rows, "Expert"), {"com.demo.extra": extra})

    def test_dependency_closure_both_directions_and_recheck(self):
        data = {
            "com.base": entry(neededBy=["com.MIDDLE"]),
            "com.middle": entry(),
            "com.top": entry(dependencies=["com.middle"]),
        }
        self.assertEqual(dependencies(set(data), set(data), data), {})
        blocked = dependencies({"com.base", "com.middle"}, set(data), data)
        self.assertIn("com.top", blocked["com.middle"])
        self.assertIn("com.middle", blocked["com.base"])
        self.assertEqual(groups(review(data, data, protected={"com.top"}), "Keep").keys(), data.keys())

    def test_session_cache_preserves_case_and_rejects_invalid_dependency_data(self):
        catalog = {"com.demo": entry(), "com.Demo": entry("Unsafe")}
        body = json.dumps(catalog).encode()
        with tempfile.TemporaryDirectory() as folder, patch("debloat.android.policy.urlopen") as fetch, \
                patch("debloat.android.policy.UAD_SHA256", hashlib.sha256(body).hexdigest()):
            path = Path(folder)
            fetch.return_value = io.BytesIO(body)
            self.assertEqual(load_uad(path), catalog)
            fetch.side_effect = OSError("offline")
            self.assertEqual(load_uad(path), catalog)
            (path / "uad_lists.json").write_text(json.dumps({"com.demo": entry(dependencies="bad")}))
            self.assertEqual(load_uad(path), {})
            self.assertIn("com.demo", groups(review(["com.demo"], catalog), "Keep"))

    def test_incidental_terms_are_not_preselected(self):
        catalog = {
            "com.google.android.apps.weather": entry(description="Weather at a glance"),
            "com.miui.core": entry("Unsafe", "Required by the app store and other components"),
            "com.android.keyboard": entry(description="Keyboard with ads"),
            "com.user.social": entry(description="No ads here"),
            "com.netflix.mediaclient": entry("Expert"),
        }
        rows = review(catalog, catalog)
        self.assertFalse([r for r in rows if r["group"].startswith("A")])
        self.assertEqual(groups(rows, "Personal")["com.netflix.mediaclient"], "disable")

    def test_android_go_apps_stay_probably_yours(self):
        go = {"com.google.android.apps.searchlite", "com.google.android.apps.navlite"}
        self.assertEqual(groups(review(go, go=True), "Personal").keys(), go)
        self.assertFalse(groups(review(go), "Personal").keys() & go)


class FriendlyNameTests(unittest.TestCase):
    def test_package_ids_become_readable_names(self):
        from debloat.android.policy import friendly_name
        cases = {
            "com.google.android.as": "Android System Intelligence",
            "com.oppo.engineermode": "OPPO Engineer Mode",
            "com.oppo.engineermode.camera": "OPPO Engineer Mode Camera",
            "com.coloros.weather2": "ColorOS Weather",
            "com.android.bluetoothmidiservice": "Bluetooth MIDI Service",
            "com.google.android.overlay.gmsconfig.photos": "Google Photos overlay",
            "com.android.settings.auto_generated_rro_product__": "System settings overlay",
            "com.sprd.validationtools": "Unisoc Validation Tools",
        }
        for package, name in cases.items():
            self.assertEqual(friendly_name(package), name)
        self.assertEqual(friendly_name("com.example.x1", "Google One (https://play.google.com/x) Manage storage."), "Google One")
        # A sentence is not a name.
        self.assertEqual(friendly_name("com.example.tracker", "This is the tracker (https://x)"), "Tracker")
