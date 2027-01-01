"""Rules for the page files: no outside requests and no way to inject HTML."""

import re
import unittest
from pathlib import Path

from debloat.ui.server import STATIC_FILES, read_static

STATIC = Path(__file__).parent.parent / "debloat" / "ui" / "static"
TEXT = {path.relative_to(STATIC).as_posix(): path.read_text(encoding="utf-8") for path in STATIC.rglob("*") if path.is_file()}


class StaticTests(unittest.TestCase):
    def test_phone_page_uses_local_device_and_history_notice(self):
        self.assertIn("state.phone", TEXT["js/main.js"])
        self.assertIn("This phone", TEXT["js/views.js"])
        self.assertIn("state.history.note", TEXT["js/views.js"])

    def test_phone_layout_classes_are_set_not_flipped(self):
        # The PC server sends no "phone" field, and classList.toggle(name, undefined) flips the class.
        main = TEXT["js/main.js"]
        for name in ("phone-app", "in-task"):
            self.assertIn(f'classList.toggle("{name}", Boolean(', main)

    def test_page_selection_limit_matches_server(self):
        from debloat.selection import MAX_BYTES
        found = re.search(r"const MAX_SELECTION_BYTES = (\d+);", TEXT["js/main.js"])
        self.assertIsNotNone(found)
        self.assertEqual(int(found.group(1)), MAX_BYTES)

    def test_no_html_injection(self):
        for name, text in TEXT.items():
            for banned in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "DOMParser"):
                self.assertNotIn(banned, text, name)

    def test_no_outside_addresses(self):
        for name, text in TEXT.items():
            # The two Google pages the ADB setup links to, opened in a new tab by the person.
            text = text.replace('const SDK_LICENSE = "https://developer.android.com/studio/terms";', "")
            text = text.replace('const PLATFORM_TOOLS = "https://developer.android.com/tools/releases/platform-tools";', "")
            text = text.replace("http://www.w3.org/2000/svg", "")
            self.assertIsNone(re.search(r"https?://|url\(\s*[\"']?//", text), name)

    def test_nothing_inline(self):
        html = TEXT["index.html"]
        self.assertIsNone(re.search(r"\sstyle\s*=|<style|\son\w+\s*=|javascript:", html))
        self.assertEqual(re.findall(r"<script(?![^>]*\ssrc=)[^>]*>", html), [])

    def test_every_file_and_reference_is_served(self):
        self.assertEqual({name for name, _ in STATIC_FILES.values()}, set(TEXT))
        used = re.findall(r'(?:src|href)="(/[^"]*)"', TEXT["index.html"])
        for name, text in TEXT.items():
            if name.endswith(".js"):
                used += ["/js/" + target for target in re.findall(r'from "\./([^"]+)"', text)]
        self.assertGreaterEqual(len(used), 5)
        for path in used:
            self.assertTrue(read_static(STATIC_FILES[path][0]))

    def test_routes_used_by_the_page_exist(self):
        import threading

        from debloat.ui.api import Api

        used = set(re.findall(r'"(/api/[a-z/-]+)"', "".join(TEXT.values())))
        self.assertEqual(used - {"/api/session"}, Api(threading.Event()).routes)


if __name__ == "__main__":
    unittest.main()
