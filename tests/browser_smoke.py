"""Optional browser check. Run python -m tests.browser_smoke with Playwright and Chrome installed."""

from contextlib import ExitStack
import os
import tempfile
import threading

from playwright.sync_api import sync_playwright

from debloat.ui.api import Api
from debloat.ui.server import make_server
from debloat.ui.session import Session
from tests.ui_demo import DemoHost, demo_phone


def check(browser, mode, expected):
    with tempfile.TemporaryDirectory() as home:
        os.environ["DEBLOAT_HOME"] = home
        phone = demo_phone(mode)
        session = Session()
        api = Api(threading.Event(), make_host=lambda: DemoHost(appx=["Microsoft.GetHelp"]), make_adb=lambda: phone)
        with make_server(session, api) as server, ExitStack() as cleanup:
            cleanup.callback(server.shutdown)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            page = browser.new_page(viewport={"width": 360, "height": 780})
            page.set_default_timeout(5000)
            page.on("pageerror", lambda error: print(error))
            page.goto(f"http://127.0.0.1:{server.server_port}/#{session.launch_token}")
            click = lambda name: page.get_by_role("button", name=name, exact=True).click()
            see = lambda text: page.locator("main,footer").get_by_text(text).first.wait_for()
            see(expected)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            click("Light theme")
            click("Check again")
            see(expected)
            if mode == "missing":
                page.locator("#adb-folder").fill(home)
                click("Save folder and check")
                see("Enter the full path to the Platform-Tools")
            if mode in ("two", "disconnect"):
                click("Use phone SERIAL1")
                see("You may have installed this yourself")
                assert page.locator("input:checked").count() == 2
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                if mode == "two":
                    click("Clear")
                    click("Devices")
                    click("Use phone SERIAL2")
                    see("2 selected")
                click("Review removal")
                see("SERIAL2" if mode == "two" else "SERIAL1")
                click("Remove 2 apps")
                if mode == "two":
                    see("Restart the phone")
                    page.reload()
                    click("Restore removed apps")
                    see("Restored 2 of 2 apps")
                    assert len(phone.install_calls) == 2
                    click("Devices")
                    click("Use this PC")
                    see("Choose apps to remove")
                else:
                    see("device was disconnected")
            page.close()
        print(mode, "OK")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        for mode, expected in [("missing", "ADB was not found"), ("empty", "No phone detected"),
                               ("unauthorized", "Phone unauthorized"), ("offline", "Phone is offline"),
                               ("two", "Multiple phones"), ("disconnect", "Use phone SERIAL1")]:
            check(browser, mode, expected)
        browser.close()

