"""Chaquopy entry point. One loopback server per app process."""

import os
import threading

from .ui.server import make_server
from .ui.session import Session

_lock = threading.Lock()
_server = None
_session = None
_bridge = None


def start(bridge, home: str) -> str:
    """Attach a WebView while retaining the API, running jobs and pending prompts."""
    global _bridge, _server, _session
    with _lock:
        os.environ["DEBLOAT_HOME"] = home
        from .android.local import LocalAdb
        from .ui.api import Api

        _bridge = bridge
        if _server is None:
            api = Api(threading.Event(), make_adb=lambda: LocalAdb(_bridge), phone=True)
            _session = Session()
            _server = make_server(_session, api)
            threading.Thread(target=_server.serve_forever, daemon=True, name="debloat-phone").start()
        return f"http://127.0.0.1:{_server.server_port}/#{_session.renew()}"
