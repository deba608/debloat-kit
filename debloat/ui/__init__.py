"""Local browser UI."""

from __future__ import annotations

import threading
import time
import webbrowser

from typing import Callable

from .api import Api
from .server import make_server
from .session import Session


def run_ui(open_browser: bool = True, api: Api | None = None, quit_event: threading.Event | None = None,
           *, opener: Callable[[str], bool] | None = None) -> int:
    """Serve the page until the user quits or no page has checked in for two minutes."""
    quit_event = quit_event or threading.Event()
    api = api or Api(quit_event)
    session = Session()
    server = make_server(session, api)
    url = f"http://127.0.0.1:{server.server_address[1]}/#{session.launch_token}"
    threading.Thread(target=server.serve_forever, name="debloat-ui", daemon=True).start()
    try:
        if open_browser and (opener or webbrowser.open)(url):
            print("Debloat Kit is open in your browser. Close the page or press Ctrl+C here to quit.")
        else:
            print(f"Open this address in a browser on this PC. It works once:\n{url}")
        while not quit_event.wait(5):
            if session.should_exit(time.monotonic(), api.busy):
                break
    except KeyboardInterrupt:
        job = api.jobs.current
        if job is not None and job.running:
            print("Finishing the current app, then closing...")
            job.stop.set()
            job.thread.join()
    finally:
        time.sleep(0.2)  # let the reply to "Quit" reach the page
        server.shutdown()
        server.server_close()
    return 0
