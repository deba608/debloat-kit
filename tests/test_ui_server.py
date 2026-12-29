import http.client
import json
import threading
import unittest

from debloat.ui.server import CSP, STATIC_FILES, make_server
from debloat.ui.session import Session


class StubApi:
    """Accepts one route and records what reaches it."""

    routes = {"/api/echo"}

    def __init__(self):
        self.calls = []

    def handle(self, route, body):
        self.calls.append((route, body))
        return 200, {"echo": body}


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0
        self.session = Session(clock=lambda: self.now)

    def run_until(self, seconds, busy=False):
        """Check every 5 seconds, as the real loop does. Returns the first exit answer."""
        end = self.now + seconds
        while self.now < end:
            self.now += 5
            if self.session.should_exit(self.now, busy):
                return True
        return False

    def test_launch_token_works_once(self):
        self.assertIsNone(self.session.exchange("wrong"))
        token = self.session.exchange(self.session.launch_token)
        self.assertTrue(self.session.valid(token))
        self.assertIsNone(self.session.exchange(self.session.launch_token))
        for bad in ("", None, "wrong", "\u00e9", self.session.launch_token):
            self.assertFalse(self.session.valid(bad), bad)

    def test_no_token_is_valid_before_exchange(self):
        self.assertFalse(self.session.valid(""))
        self.assertFalse(self.session.valid(None))

    def test_exit_after_two_minutes(self):
        self.assertFalse(self.run_until(120))
        self.assertTrue(self.run_until(5))

    def test_heartbeat_once_a_minute_is_enough(self):
        for _ in range(5):
            self.assertFalse(self.run_until(60))
            self.session.beat()

    def test_never_exits_while_busy(self):
        self.assertFalse(self.run_until(600, busy=True))
        self.assertFalse(self.run_until(120))

    def test_sleep_resets_deadline(self):
        self.run_until(100)
        self.now += 3600
        self.assertFalse(self.session.should_exit(self.now, False))
        self.assertFalse(self.run_until(115))
        self.assertTrue(self.run_until(10))


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.session, self.api = Session(), StubApi()
        self.server = make_server(self.session, self.api)
        self.port = self.server.server_address[1]
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, body=None, headers=None, raw=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(connection.close)
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        connection.putrequest(method, path, skip_host=True)
        sent = {"Host": f"127.0.0.1:{self.port}", **(headers or {})}
        if data is not None:
            sent.setdefault("Content-Length", str(len(data)))
        for name, value in sent.items():
            if value is not None:
                connection.putheader(name, value)
        connection.endheaders(data)
        response = connection.getresponse()
        return response, response.read()

    def post(self, path, body=None, token=None, raw=None, **headers):
        base = {"Origin": f"http://127.0.0.1:{self.port}", "X-Debloat-Token": token}
        return self.request("POST", path, {} if body is None else body, {**base, **headers}, raw)

    def login(self):
        response, data = self.post("/api/session", {"token": self.session.launch_token})
        self.assertEqual(response.status, 200)
        return json.loads(data)["token"]

    def test_session_route(self):
        self.login()
        for token in (self.session.launch_token, "wrong", 5, None):
            self.assertEqual(self.post("/api/session", {"token": token})[0].status, 403)

    def test_api_requires_token(self):
        token = self.login()
        for bad in (None, "", "wrong"):
            self.assertEqual(self.post("/api/echo", token=bad)[0].status, 403)
        self.assertEqual(self.api.calls, [])
        response, data = self.post("/api/echo", {"a": 1}, token)
        self.assertEqual((response.status, json.loads(data)), (200, {"echo": {"a": 1}}))

    def test_rejects_wrong_host(self):
        for host in ("evil.example", f"localhost:{self.port}", "127.0.0.1", None):
            for path in ("/", "/app.css"):
                self.assertEqual(self.request("GET", path, headers={"Host": host})[0].status, 403, host)
            self.assertEqual(self.post("/api/echo", token=self.session.launch_token, Host=host)[0].status, 403)

    def test_rejects_wrong_origin(self):
        token = self.login()
        for origin in (None, "null", "http://evil.example", f"https://127.0.0.1:{self.port}"):
            self.assertEqual(self.post("/api/echo", token=token, Origin=origin)[0].status, 403, origin)
        self.assertEqual(self.api.calls, [])

    def test_get_never_reaches_post_routes(self):
        token = self.login()
        for path in ("/api/echo", "/api/session"):
            self.assertEqual(self.request("GET", path, headers={"X-Debloat-Token": token})[0].status, 405)
        self.assertEqual(self.api.calls, [])

    def test_security_headers(self):
        for response, _ in (self.request("GET", "/"), self.request("GET", "/missing"), self.post("/api/echo")):
            self.assertEqual(response.getheader("Content-Security-Policy"), CSP)
            self.assertEqual(response.getheader("X-Content-Type-Options"), "nosniff")
            self.assertEqual(response.getheader("Referrer-Policy"), "no-referrer")
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            self.assertFalse([name for name, _ in response.getheaders() if name.lower().startswith("access-control")])
        for part in ("default-src 'none'", "script-src 'self'", "frame-ancestors 'none'", "form-action 'none'"):
            self.assertIn(part, CSP)

    def test_serves_every_static_file(self):
        for path in STATIC_FILES:
            response, data = self.request("GET", path)
            self.assertEqual(response.status, 200, path)
            self.assertTrue(data, path)

    def test_static_path_cannot_escape(self):
        for path in ("/../session.py", "/%2e%2e/session.py", "/..\\session.py", "/js/../../session.py", "/js"):
            self.assertEqual(self.request("GET", path)[0].status, 404, path)

    def test_only_selection_load_accepts_a_full_sized_escaped_file(self):
        from debloat.selection import MAX_BYTES
        self.api.routes = {*self.api.routes, "/api/selection/load"}
        token = self.login()
        body = {"text": "{}" + "\t" * (MAX_BYTES - 2)}
        self.assertEqual(self.post("/api/selection/load", body, token)[0].status, 200)
        self.assertEqual(self.post("/api/echo", body, token)[0].status, 413)

    def test_large_or_invalid_body(self):
        token = self.login()
        self.assertEqual(self.post("/api/echo", token=token, raw=b'"' + b"x" * 70000 + b'"')[0].status, 413)
        for raw in (b"{not json", b"[]", b"", b"\xff\xfe"):
            self.assertEqual(self.post("/api/echo", token=token, raw=raw)[0].status, 400, raw)
        for length in ("-1", "abc"):
            self.assertEqual(self.post("/api/echo", token=token, raw=b"", **{"Content-Length": length})[0].status, 400)
        self.assertEqual(self.api.calls, [])

    def test_only_reachable_from_this_pc(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")


if __name__ == "__main__":
    unittest.main()
