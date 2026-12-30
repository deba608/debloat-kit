"""Local HTTP server for the UI. Reachable from this PC only."""

from __future__ import annotations

import json
import socket
import socketserver
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources

from ..selection import MAX_BYTES
from .session import Session

MAX_BODY = 64 * 1024
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
_JS = "text/javascript; charset=utf-8"
# Request paths are looked up here and never joined to a folder.
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/laptop.svg": ("laptop.svg", "image/svg+xml"),
    "/phone.svg": ("phone.svg", "image/svg+xml"),
    "/logo-mark.svg": ("logo-mark.svg", "image/svg+xml"),
    "/js/api.js": ("js/api.js", _JS),
    "/js/main.js": ("js/main.js", _JS),
    "/js/theme.js": ("js/theme.js", _JS),
    "/js/views.js": ("js/views.js", _JS),
}


def read_static(name: str) -> bytes:
    return (resources.files("debloat.ui") / "static").joinpath(*name.split("/")).read_bytes()


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows, address reuse would let another program take over the port.
    allow_reuse_address = False

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        # Skip HTTPServer.server_bind: its reverse DNS lookup can take seconds.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def handle_error(self, request, client_address) -> None:
        pass  # a closed tab is normal, and requests must not be logged


def make_server(session: Session, api) -> ThreadingHTTPServer:
    """``api`` has ``routes`` and ``handle(route, body) -> (status, dict)``."""

    class Handler(BaseHTTPRequestHandler):
        timeout = 15
        server_version = "DebloatKit"
        sys_version = ""

        def log_message(self, *args) -> None:
            pass

        def end_headers(self) -> None:
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def _send(self, status: int, data: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _json(self, status: int, body: dict) -> None:
            self._send(status, json.dumps(body).encode(), "application/json")

        def _error(self, status: int, message: str) -> None:
            self._json(status, {"error": message})

        @property
        def _address(self) -> str:
            return f"127.0.0.1:{self.server.server_address[1]}"

        def _host_ok(self) -> bool:
            # Stops other websites from reaching this server through DNS tricks.
            return self.headers.get_all("Host") == [self._address]

        def _read_body(self) -> bytes | None:
            """The body, or None when its length is invalid or too large."""
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return None
            if length < 0:
                return None
            # A valid selection's quotes, backslashes and whitespace can double in the JSON envelope.
            limit = 2 * MAX_BYTES + MAX_BODY if self.path == "/api/selection/load" else MAX_BODY
            if length > limit:
                # Read some of it, or Windows drops the connection before the reply arrives.
                self.rfile.read(min(length, 1024 * 1024))
                return None
            return self.rfile.read(length)

        def do_GET(self) -> None:
            if not self._host_ok():
                return self._error(403, "Forbidden")
            if self.path in STATIC_FILES:
                name, content_type = STATIC_FILES[self.path]
                return self._send(200, read_static(name), content_type)
            if self.path == "/api/session" or self.path in api.routes:
                return self._error(405, "Use POST")
            return self._error(404, "Not found")

        def do_POST(self) -> None:
            raw = self._read_body()
            if not self._host_ok() or self.headers.get_all("Origin") != [f"http://{self._address}"]:
                return self._error(403, "Forbidden")
            is_login = self.path == "/api/session"
            if not is_login and self.path not in api.routes:
                return self._error(404, "Not found")
            if not is_login and not session.valid(self.headers.get("X-Debloat-Token")):
                return self._error(403, "Forbidden")
            if raw is None:
                too_large = self.headers.get("Content-Length", "").isdigit()
                return self._error(413 if too_large else 400, "Invalid request size")
            try:
                body = json.loads(raw)
            except ValueError:
                body = None
            if not isinstance(body, dict):
                return self._error(400, "Expected a JSON object")
            session.beat()
            if is_login:
                token = session.exchange(body.get("token"))
                return self._json(200, {"token": token}) if token else self._error(403, "Forbidden")
            status, reply = api.handle(self.path, body)
            return self._json(status, reply)

    return _Server(("127.0.0.1", 0), Handler)
