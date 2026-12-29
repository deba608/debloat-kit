"""Optional fake-device UI check: uv run --with playwright python -m tests.browser_ads_smoke."""

from contextlib import ExitStack
import os
import tempfile
import threading
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect

from debloat.ui.api import Api
from debloat.selection import dump, MAX_BYTES
from debloat.ui.server import make_server
from debloat.ui.session import Session
from tests.fakes import FakeHost, FakeAdb


def check(browser):
    with tempfile.TemporaryDirectory() as home, ExitStack() as cleanup:
        cleanup.enter_context(patch.dict(os.environ, DEBLOAT_HOME=home))
        cleanup.enter_context(patch("debloat.android.guided.load_uad", return_value={}))
        host = FakeHost()
        phone = FakeAdb(settings={"global/private_dns_mode": "hostname",
                                  "global/private_dns_specifier": "dns.example.org"})
        session = Session()
        api = Api(threading.Event(), make_host=lambda: host, make_adb=lambda: phone)
        server = make_server(session, api)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cleanup.callback(server.server_close)
        cleanup.callback(server.shutdown)
        page = browser.new_page(viewport={"width": 360, "height": 780})
        cleanup.callback(page.close)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(5000)
        page.goto(f"http://127.0.0.1:{server.server_port}/#{session.launch_token}")
        page.get_by_role("button", name="Use this PC", exact=True).click()
        page.get_by_role("button", name="Block ads", exact=True).click()
        page.get_by_role("heading", name="Block ads", exact=True).wait_for()
        assert host.registry == {}, "Preview wrote settings"
        picker = page.get_by_label("Selection file")
        def load_file(raw):
            picker.set_input_files({"name": "choices.json", "mimeType": "application/json", "buffer": raw})

        load_file(dump("windows", [], ["start-suggestions"]).encode().ljust(MAX_BYTES))
        expect(page.get_by_role("button", name="Apply 1 change", exact=True)).to_be_visible()
        page.get_by_label("Start suggestions", exact=True).uncheck()
        load_file(dump("windows", ["No.Such.App"], ["advertising-id"]).encode())
        expect(page.get_by_role("alert")).to_contain_text("No.Such.App")
        expect(page.locator("main input[type=checkbox]:checked")).to_have_count(0)
        load_file(b" " * (MAX_BYTES + 1))
        expect(page.get_by_role("alert")).to_contain_text("512000")
        expect(page.locator("main input[type=checkbox]:checked")).to_have_count(0)
        assert host.registry == {}
        page.get_by_role("button", name="Block ads", exact=True).click()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Mobile overflow"
        gate = threading.Event()
        original_set = host.set_dword
        def slow_set(key, name, value):
            gate.wait(5)
            original_set(key, name, value)
        with patch.object(host, "set_dword", side_effect=slow_set):
            page.get_by_role("button", name="Apply 15 changes", exact=True).click()
            expect(page.locator("#nav-device")).to_be_disabled()
            expect(page.locator("#nav-ads")).to_be_disabled()
            gate.set()
        expect(page.get_by_role("status").filter(has_text="No changes")).to_be_visible()
        page.wait_for_function("() => !document.querySelector('#nav-device').disabled")
        assert len(host.registry) == 15
        # Undo is per setting: untick one, then a group's Clear link, then the rest.
        page.get_by_label("Start suggestions", exact=True).uncheck()
        page.get_by_role("button", name="Apply 1 change", exact=True).click()
        expect(page.get_by_role("status").filter(has_text="No changes")).to_be_visible()
        assert len(host.registry) == 14
        page.get_by_role("button", name="Clear", exact=True).last.click()
        checked = page.locator("main input[type=checkbox]:checked")
        while checked.count():
            checked.first.uncheck()
        page.get_by_role("button", name="Apply 14 changes", exact=True).click()
        page.wait_for_function("() => !document.querySelector('#nav-device').disabled")
        expect(page.get_by_role("button", name="Apply 15 changes", exact=True)).to_be_visible()  # back to first-visit defaults
        assert host.registry == {}
        page.get_by_role("button", name="Devices", exact=True).click()
        page.get_by_role("button", name="Use phone", exact=True).click()
        page.get_by_role("button", name="Block ads", exact=True).click()
        page.get_by_role("heading", name="Block ads", exact=True).wait_for()
        assert phone.settings["global/private_dns_specifier"] == "dns.example.org"
        page.get_by_role("button", name="Apply", exact=True).click()
        expect(page.get_by_role("alert")).to_contain_text("dns.example.org")
        assert phone.settings["global/private_dns_specifier"] == "dns.example.org"
        page.get_by_label("Replace my current custom DNS provider").check()
        page.get_by_label("Private DNS provider hostname", exact=True).fill("dns.adguard-dns.com")
        page.get_by_role("button", name="Apply", exact=True).click()
        page.get_by_role("button", name="Undo", exact=True).wait_for(state="visible")
        assert phone.settings["global/private_dns_specifier"] == "dns.adguard-dns.com"
        page.get_by_role("button", name="Undo", exact=True).click()
        page.wait_for_function("() => !document.querySelector('#nav-device').disabled")
        assert phone.settings == {"global/private_dns_mode": "hostname", "global/private_dns_specifier": "dns.example.org"}
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Android mobile overflow"
        print("Windows apply/undo, loading navigation lock, Android custom-DNS refusal/replacement/undo OK")
        assert not errors, errors


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.environ.get("DEBLOAT_TEST_BROWSER", "chrome"))
        try:
            check(browser)
        finally:
            browser.close()

