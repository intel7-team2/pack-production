"""Portal and relay contract with fake station HTTP servers, no line equipment."""

from contextlib import contextmanager
from http.client import HTTPConnection
from ipaddress import IPv4Network
import json
from threading import Thread
import unittest

import overlay


class Station(overlay.Handler):
    def do_GET(self):
        path, _, _ = self.path.partition("?")
        if path == "/api/frame":
            return self.respond(200, "image/jpeg", b"example camera frame")
        self.respond(200, "application/json", json.dumps({"path": self.path}).encode())


@contextmanager
def serving(handler):
    with overlay.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        thread.start()
        try:
            yield server.server_address
        finally:
            server.shutdown()
            thread.join()


def send(address, path, *, method="GET", cookie="", body=None):
    headers = {"Cookie": cookie}
    if body is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    connection = HTTPConnection(*address, timeout=3)
    try:
        connection.request(method, path, body, headers)
        with connection.getresponse() as response:
            return response.status, response.headers, response.read()
    finally:
        connection.close()


class OverlayTest(unittest.TestCase):
    def test_one_session_at_all_panels_and_only_read_only_routes(self):
        lan = IPv4Network("127.0.0.0/8")
        key = b"0" * 32
        with serving(Station) as station:
            relay = overlay.source_handler("1", "127.0.0.1", station[1])
            with serving(relay) as source:
                feeds = {"1": source, "2": station, "3": station}
                with serving(overlay.portal_handler(feeds, lan, overlay.Session("0123", key))) as portal:
                    self.assertIn(b'action="/login/2"', send(portal, "/hmi/2")[2])
                    for path in ("/view/1/api/frame", "/view/2/watch", "/static/three.min.js"):
                        self.assertEqual(send(portal, path)[0], 401)
                    code, headers, _ = send(portal, "/login/2", method="POST", body="pin=0123")
                    self.assertEqual((code, headers["Location"]), (303, "/hmi/2"))
                    self.assertIn("HttpOnly", headers["Set-Cookie"])
                    cookie = headers["Set-Cookie"].split(";", 1)[0]
                    for number in (1, 2, 3):
                        code, _, page = send(portal, f"/hmi/{number}", cookie=cookie)
                        self.assertEqual(code, 200)
                        self.assertIn(f'data-home="{number}"'.encode(), page)
                        code, _, view = send(portal, f"/view/{number}/watch?only=twin", cookie=cookie)
                        self.assertEqual(code, 200)
                        self.assertIn(f"'/view/{number}/api/state".encode(), view)
                    code, _, body = send(portal, "/view/1/api/state?since=4", cookie=cookie)
                    self.assertEqual((code, json.loads(body)), (200, {"path": "/api/state?since=4"}))
                    self.assertEqual(send(portal, "/view/1/api/frame?n=1", cookie=cookie)[2], b"example camera frame")
                    self.assertEqual(send(portal, "/view/3/api/frame", cookie=cookie)[0], 404)
                    self.assertEqual(send(portal, "/view/3/api/auto", method="POST", cookie=cookie)[0], 405)
                    self.assertEqual(send(source, "/api/stop", method="POST")[0], 405)
                    self.assertEqual(send(source, "/watch")[0], 404)
                with serving(overlay.portal_handler(feeds, lan, overlay.Session("0123", key))) as restarted:
                    self.assertIn(b'data-home="3"', send(restarted, "/hmi/3", cookie=cookie)[2])
                with serving(overlay.portal_handler(feeds, lan, overlay.Session("3210", key))) as changed:
                    self.assertEqual(send(changed, "/view/1/api/state", cookie=cookie)[0], 401)

    def test_failed_feed_isolated_and_pin_attempts_limited(self):
        session = overlay.Session("0123", b"1" * 32)
        with serving(Station) as dead:
            pass
        with serving(Station) as live:
            feeds = {"1": live, "2": live, "3": dead}
            with serving(overlay.portal_handler(feeds, IPv4Network("127.0.0.0/8"), session)) as portal:
                _, headers, _ = send(portal, "/login/2", method="POST", body="pin=0123")
                cookie = headers["Set-Cookie"].split(";", 1)[0]
                self.assertEqual(send(portal, "/view/3/api/layout", cookie=cookie)[0], 503)
                self.assertEqual(send(portal, "/view/2/api/layout", cookie=cookie)[0], 200)
                for _ in range(overlay.LOGIN_LIMIT):
                    self.assertEqual(send(portal, "/login/2", method="POST", body="pin=9999")[0], 401)
                self.assertEqual(send(portal, "/login/2", method="POST", body="pin=0123")[0], 429)


if __name__ == "__main__":
    unittest.main()
