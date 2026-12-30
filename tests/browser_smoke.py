"""Optional browser check. Run python -m tests.browser_smoke with Playwright and Chrome installed."""

from contextlib import ExitStack
from unittest.mock import patch
import os
import tempfile
import threading

from playwright.sync_api import sync_playwright

from debloat.ui.api import Api
from debloat.ui.server import make_server
from debloat.ui.session import Session
from tests.fakes import LimitAdb
from tests.ui_demo import DemoHost, demo_phone


def check(browser, mode, expected):
    with tempfile.TemporaryDirectory() as home:
        os.environ["DEBLOAT_HOME"] = home
        os.environ.pop("ADB", None)
        phone = demo_phone(mode)
        session = Session()
        api = Api(threading.Event(), make_host=lambda: DemoHost(appx=["Microsoft.GetHelp"]), make_adb=lambda: phone,
                  installer=lambda: setattr(phone, "available", True))
        with make_server(session, api) as server, ExitStack() as cleanup:
            cleanup.callback(server.shutdown)
            cleanup.enter_context(patch("debloat.android.guided.load_uad",return_value={}))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            page = browser.new_page(viewport={"width": 360, "height": 780})
            page.set_default_timeout(5000)
            page.on("pageerror", lambda error: print(error))
            page.goto(f"http://127.0.0.1:{server.server_port}/#{session.launch_token}")
            def click(name):
                page.get_by_role("button", name=name, exact=True).click()

            def see(text):
                page.locator("main,footer").get_by_text(text).first.wait_for()

            see(expected)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert page.locator("html").get_attribute("data-theme") == "light"
            if mode == "missing":
                assert page.get_by_role("button", name="Show setup steps").bounding_box()["y"] < 730
                page.set_viewport_size({"width": 1200, "height": 760})
                assert page.locator("nav").bounding_box()["x"] < page.locator("main").bounding_box()["x"]
                page.set_viewport_size({"width": 360, "height": 780})
            click("Dark theme")
            page.locator('html[data-theme="dark"]').wait_for()
            click("Check again")
            see(expected)
            if mode == "missing":
                assert not page.locator("#adb-folder").is_visible()
                click("Show setup steps")
                page.get_by_text("I already have ADB").click()
                page.locator("#adb-folder").fill(home)
                click("Save folder and check")
                see("Enter the full path to the Platform-Tools")
                click("Agree and install ADB")
                see("Use phone")
                assert not page.locator("#phone-guide").count()
            if mode == "empty":
                # The setup steps watch for the phone, so plugging it in needs no click.
                see("Waiting for your phone")
                phone.device_list = demo_phone("ready").device_list
                page.get_by_role("button", name="Use phone", exact=True).wait_for(timeout=10000)
            if mode in ("before","stale","unplug","two","disconnect"):
                page.get_by_role("button", name="Use phone", exact=True).last.click()
                see("Review Android apps")
                assert not page.get_by_text("SERIAL1").count()
                assert page.locator("input[type=checkbox]:checked").count()==1
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                if mode=="before":
                    phone.system.clear()
                if mode == "two":
                    boxes = page.locator("main input[type=checkbox]")
                    with page.expect_download() as saved:
                        click("Save choices")
                    file = saved.value.path()
                    assert saved.value.suggested_filename == "debloat-kit-android-apps.json"
                    for box in boxes.all():
                        box.set_checked(False)
                    picker = page.get_by_label("Selection file")
                    picker.set_input_files({"name": "bad.json", "mimeType": "application/json", "buffer": b"{"})
                    page.get_by_role("alert").wait_for()
                    assert page.locator("main input[type=checkbox]:checked").count() == 0
                    picker.set_input_files({"name": "my.json", "mimeType": "application/json", "buffer": file.read_bytes()})
                    see("Ticked 1 from my.json")
                    assert page.locator("main input[type=checkbox]:checked").count() == 1
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                click("Continue with 1 app")
                see("Remove 1 app?")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                erase = page.get_by_role("checkbox", name="Also delete app data and cache", exact=False)
                assert not erase.is_checked()
                erase.check()
                see("Remove and delete data")
                erase.uncheck()
                if mode=="stale":
                    phone.system.clear()
                if mode=="unplug":
                    phone.device_list=[]
                click("Remove, keep data")
                if mode=="two":
                    see("Restart your phone")
                    page.get_by_role("button", name="Restart and check").click()
                    see("Check your phone")
                    page.reload()  # the check and its undo must survive a reload
                    see("Check your phone")
                    for box in page.locator(".checks input[type=checkbox]").all():
                        box.check()
                    click("Everything works")
                    see("Your Android report")
                    click("Finish")
                    click("History")
                    click("Restore all 1")
                    see("Restored 1 of 1")
                    assert len(phone.install_calls)==1
                elif mode=="disconnect":
                    see("Phone disconnected")
                else:
                    see("Stopped.")
                    assert not phone.uninstall_calls
            page.close()
        print(mode, "OK")


def check_theme(browser):
    """Every start of the page uses a new port, so a choice must not depend on the address."""
    def visit(context, theme, button):
        session = Session()
        api = Api(threading.Event(), make_host=DemoHost, make_adb=lambda: demo_phone("empty"))
        with make_server(session, api) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            page = context.new_page()
            page.set_default_timeout(5000)
            page.add_init_script("""new MutationObserver((seen, watcher) => {
                if (!document.body) return;
                window.bodyTheme = document.documentElement.dataset.theme;
                watcher.disconnect();
            }).observe(document, { childList: true, subtree: true });""")
            page.goto(f"http://127.0.0.1:{server.server_port}/#{session.launch_token}")
            page.get_by_role("button", name=button, exact=True).wait_for()
            shown = page.locator("html").get_attribute("data-theme")
            assert shown == theme, shown
            assert page.evaluate("window.bodyTheme") == theme, "the page must not flash the other theme"
            yield page
            page.close()
            server.shutdown()

    with tempfile.TemporaryDirectory() as home:
        os.environ["DEBLOAT_HOME"] = home
        context = browser.new_context(color_scheme="dark")
        for page in visit(context, "dark", "Light theme"):  # follows the system
            page.emulate_media(color_scheme="light")
            page.locator('html[data-theme="light"]').wait_for()
            page.emulate_media(color_scheme="dark")
            page.locator('html[data-theme="dark"]').wait_for()
            page.get_by_role("button", name="Light theme", exact=True).click()
            page.locator('html[data-theme="light"]').wait_for()
        for page in visit(context, "light", "Dark theme"):  # remembers the choice
            page.get_by_role("button", name="Dark theme", exact=True).click()
            page.locator('html[data-theme="dark"]').wait_for()
            page.emulate_media(color_scheme="light")  # back on the system theme, so it follows again
            page.locator('html[data-theme="light"]').wait_for()
        context.close()
    print("theme OK")


def check_history_undo(browser):
    """A background limit can be undone from History after its session ended."""
    with tempfile.TemporaryDirectory() as home:
        os.environ["DEBLOAT_HOME"] = home
        phone, session = LimitAdb(), Session()
        api = Api(threading.Event(), make_host=DemoHost, make_adb=lambda: phone)
        with make_server(session, api) as server, patch("debloat.android.guided.load_uad", return_value={}):
            threading.Thread(target=server.serve_forever, daemon=True).start()
            page = browser.new_page(viewport={"width": 360, "height": 780})
            page.set_default_timeout(5000)
            page.goto(f"http://127.0.0.1:{server.server_port}/#{session.launch_token}")

            def click(name):
                page.get_by_role("button", name=name, exact=True).click()

            page.get_by_role("button", name="Use phone", exact=True).last.click()
            page.get_by_text("Background limits").first.wait_for()
            for box in page.locator("main input[type=checkbox]:checked").all():
                box.uncheck()
            page.locator("label.row", has_text=LimitAdb.APP).last.locator("input").check()
            click("Continue with 1 app")
            click("Apply")
            page.get_by_role("button", name="Stop without checking").click()
            page.get_by_text("Session ended").first.wait_for()
            assert phone.limited()
            click("History")
            page.get_by_text("1 changed", exact=True).wait_for()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.get_by_role("button", name="Undo changes to").click()
            page.get_by_role("heading", name="Changes undone for 1 of 1 app").wait_for()
            assert set(phone.modes.values()) == {"allow"} and phone.bucket == "10"
            click("History")
            page.get_by_text("Undone", exact=True).wait_for()
            assert not page.get_by_role("button", name="Undo changes to").count()
            page.close()
            server.shutdown()
    print("history undo OK")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.environ.get("DEBLOAT_TEST_BROWSER", "chrome"))
        for mode, expected in [("before", "Use phone"), ("stale", "Use phone"), ("unplug", "Use phone"),
                               ("missing", "ADB is not installed yet"), ("empty", "No phone detected"),
                               ("unauthorized", "Phone unauthorized"), ("offline", "Phone is offline"),
                               ("two", "Multiple phones"), ("disconnect", "Use phone")]:
            check(browser, mode, expected)
        check_theme(browser)
        check_history_undo(browser)
        browser.close()
