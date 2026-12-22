"""LAN portal for WinGP panels, and read-only relays for station PCs."""

import argparse
from collections import defaultdict, deque
from getpass import getpass
from http import HTTPStatus
from http.client import HTTPConnection, HTTPException
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
from ipaddress import IPv4Address, IPv4Network
import os
from pathlib import Path
import re
import secrets
import ssl
from threading import Lock
import time
from urllib.parse import parse_qs, urlsplit


HERE = Path(__file__).resolve().parent
ROBOT_STATIC = HERE.parents[1] / "ROBOT" / "static"
WATCH_PORTS = {"1": 8781, "2": 8782, "3": 8780}
WATCH_ASSETS = {"watch.css", "three.min.js", "OrbitControls.js", "watch.js", "indy7_cad.js", "indy7_cad.bin", "watch_twin.js"}
API_ROUTES = {"/api/layout": "application/json", "/api/state": "application/json", "/api/frame": "image/jpeg"}
COOKIE_NAME = "pack_hmi_session"
SESSION_SECONDS = 365 * 24 * 60 * 60
LOGIN_WINDOW = 300
LOGIN_LIMIT = 5
MAX_FEED_BYTES = 4 * 1024 * 1024


class Session:
    def __init__(self, pin, key):
        self.pin = pin
        self.key = key
        self.attempts = defaultdict(deque)
        self.lock = Lock()

    def _signature(self, payload):
        return hmac.digest(self.key, f"{self.pin}:{payload}".encode(), "sha256").hex()

    def from_cookie(self, header):
        try:
            morsel = SimpleCookie(header).get(COOKIE_NAME)
        except CookieError:
            return False
        if not morsel:
            return False
        match = re.fullmatch(r"([0-9]{1,12})\.([0-9a-f]{32})\.([0-9a-f]{64})", morsel.value)
        return bool(match and int(match[1]) > time.time()
                    and hmac.compare_digest(match[3], self._signature(f"{match[1]}.{match[2]}")))

    def login(self, address, pin, secure):
        now = time.monotonic()
        with self.lock:
            for ip, attempts in list(self.attempts.items()):
                while attempts and attempts[0] <= now - LOGIN_WINDOW:
                    attempts.popleft()
                if not attempts:
                    del self.attempts[ip]
            attempts = self.attempts[address]
            if len(attempts) >= LOGIN_LIMIT:
                return HTTPStatus.TOO_MANY_REQUESTS, None
            if not re.fullmatch(r"[0-9]{4}", pin) or not hmac.compare_digest(self.pin, pin):
                attempts.append(now)
                return HTTPStatus.UNAUTHORIZED, None
            del self.attempts[address]
        payload = f"{int(time.time()) + SESSION_SECONDS}.{secrets.token_hex(16)}"
        cookie = f"{COOKIE_NAME}={payload}.{self._signature(payload)}; Path=/; Max-Age={SESSION_SECONDS}; HttpOnly; SameSite=Strict"
        return HTTPStatus.SEE_OTHER, cookie + ("; Secure" if secure else "")


def session_key(directory):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "session.key"
    try:
        with path.open("xb") as file:
            file.write(secrets.token_bytes(32))
    except FileExistsError:
        pass
    key = path.read_bytes()
    if len(key) != 32:
        raise ValueError(f"Invalid session key: {path}")
    return key


def feed_url(value):
    try:
        url = urlsplit(value)
        if (url.scheme != "http" or not url.hostname or not url.port or url.username is not None
                or url.path not in ("", "/") or url.query or url.fragment):
            raise ValueError
        return url.hostname, url.port
    except ValueError:
        raise argparse.ArgumentTypeError("use http://STATION-PC:PORT") from None


def read_feed(source, path, query):
    kind = API_ROUTES[path]
    connection = HTTPConnection(*source, timeout=1.5)
    try:
        connection.request("GET", path + ("?" + query if query else ""))
        with connection.getresponse() as reply:
            if path == "/api/frame" and reply.status == 404:
                return 404, kind, b""
            if reply.status == 200 and reply.headers.get_content_type() == kind:
                body = reply.read(MAX_FEED_BYTES + 1)
                if len(body) <= MAX_FEED_BYTES:
                    return 200, kind, body
    except (OSError, HTTPException):
        pass
    finally:
        connection.close()
    return 503, "application/json", b'{"online":false}'


def relay_request(station, path, query):
    if path not in API_ROUTES or (path == "/api/frame" and station != "1"):
        return False
    return (not query or path == "/api/state" and re.fullmatch(r"since=[0-9]{1,16}", query)
            or path == "/api/frame" and re.fullmatch(r"n=[0-9]{1,16}", query))


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def log_message(self, *_):
        pass

    def respond(self, status, content_type="text/plain; charset=utf-8", content=b"", **headers):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                         "style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'self'; "
                         "form-action 'self'; base-uri 'none'")
        for key, value in headers.items():
            self.send_header(key.replace("_", "-"), value)
        try:
            self.end_headers()
            self.wfile.write(content)
        except OSError:
            pass  # a panel can close a tab while a frame is being served


def source_handler(station, gateway_ip, port):
    class Source(Handler):
        def do_GET(self):
            if self.client_address[0] != gateway_ip:
                return self.respond(403)
            path, _, query = self.path.partition("?")
            if not relay_request(station, path, query):
                return self.respond(404)
            self.respond(*read_feed(("127.0.0.1", port), path, query))

        def do_POST(self):
            self.respond(405)

    return Source


def watch_page(station):
    page = (ROBOT_STATIC / f"r{station}_watch.html").read_bytes()
    page = page.replace(b"'/api/", f"'/view/{station}/api/".encode())
    if station == "1":
        # Keep the existing QR canvas, including the decoded text and bounding box.
        camera_style = b"""<style>
        body.camera {height:100vh;overflow:hidden}
        body.camera #hd,body.camera main>:not(.side),body.camera .side>:not(#camc) {display:none}
        body.camera main,body.camera .side {display:block;height:100vh;padding:0}
        body.camera #camc {height:100vh;border-radius:0}
        </style><script>
        if (new URLSearchParams(location.search).get('only') === 'camera') document.body.classList.add('camera');
        </script>"""
        page = page.replace(b"</body>", camera_style + b"</body>")
    return page


def portal_handler(feeds, lan, session):
    pages = {station: watch_page(station) for station in feeds}
    html = "text/html; charset=utf-8"
    panel_template = (HERE / "panel.html").read_bytes()
    login_template = (HERE / "login.html").read_bytes()

    class Portal(Handler):
        def access(self):
            return IPv4Address(self.client_address[0]) in lan

        def login_page(self, station, status=200, message=""):
            body = login_template.replace(b"{{PANEL}}", station.encode()).replace(b"{{ERROR}}", message.encode())
            headers = {"Retry_After": str(LOGIN_WINDOW)} if status == 429 else {}
            self.respond(status, html, body, **headers)

        def do_GET(self):
            if not self.access():
                return self.respond(403)
            path, _, query = self.path.partition("?")
            if path == "/overlay.css":
                return self.respond(200, "text/css; charset=utf-8", (HERE / "overlay.css").read_bytes())
            if path == "/":
                return self.respond(303, Location="/hmi/1")
            authorized = session.from_cookie(self.headers.get("Cookie", ""))
            panel = re.fullmatch(r"/hmi/([123])", path)
            if panel:
                station = panel[1]
                if not authorized:
                    return self.login_page(station)
                return self.respond(200, html, panel_template.replace(b"{{PANEL}}", station.encode()))
            if not authorized:
                return self.respond(401)
            view = re.fullmatch(r"/view/([123])(/.*)", path)
            if view:
                station, suffix = view.groups()
                if suffix == "/watch":
                    return self.respond(200, html, pages[station])
                if relay_request(station, suffix, query):
                    return self.respond(*read_feed(feeds[station], suffix, query))
            if path.startswith("/static/") and (name := path.removeprefix("/static/")) in WATCH_ASSETS:
                kind = "text/css" if name.endswith(".css") else "application/octet-stream" if name.endswith(".bin") else "text/javascript"
                return self.respond(200, kind, (ROBOT_STATIC / name).read_bytes())
            self.respond(404)

        def do_POST(self):
            if not self.access():
                return self.respond(403)
            login = re.fullmatch(r"/login/([123])", self.path)
            if not login:
                return self.respond(405)
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                return self.respond(403)
            size = self.headers.get("Content-Length", "")
            if self.headers.get_content_type() != "application/x-www-form-urlencoded" or not re.fullmatch(r"[1-9][0-9]?", size):
                return self.respond(400)
            form = parse_qs(self.rfile.read(int(size)).decode("ascii", errors="replace"))
            pin = form.get("pin", [""])[0]
            result, cookie = session.login(self.client_address[0], pin, isinstance(self.connection, ssl.SSLSocket))
            if cookie:
                return self.respond(result, Location=f"/hmi/{login[1]}", Set_Cookie=cookie)
            message = "입력이 너무 많습니다. 잠시 뒤 다시 시도하세요." if result == 429 else "PIN을 다시 확인하세요."
            self.login_page(login[1], result, message)

    return Portal


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    portal = modes.add_parser("portal", help="one address for the WinGP panels")
    portal.add_argument("--host", type=IPv4Address, default="127.0.0.1")
    portal.add_argument("--port", type=int, default=8790)
    portal.add_argument("--lan", type=IPv4Network, default="127.0.0.0/8")
    portal.add_argument("--state-dir", type=Path, default=Path.home() / ".pack-hmi-overlay")
    portal.add_argument("--cert", type=Path, help="optional HTTPS certificate (PEM)")
    portal.add_argument("--key", type=Path, help="HTTPS certificate key (PEM)")
    for station, port in WATCH_PORTS.items():
        portal.add_argument(f"--r{station}", type=feed_url, default=f"http://127.0.0.1:{port}")
    source = modes.add_parser("source", help="relay an existing local dashboard to the portal only")
    source.add_argument("--station", choices=WATCH_PORTS, required=True)
    source.add_argument("--host", type=IPv4Address, required=True)
    source.add_argument("--gateway-ip", type=IPv4Address, required=True)
    source.add_argument("--port", type=int)
    source.add_argument("--watch-port", type=int)
    args = parser.parse_args()
    if args.mode == "portal":
        if args.host not in args.lan or bool(args.cert) != bool(args.key):
            parser.error("portal host must be in --lan, and --cert and --key must be set together")
        pin = os.environ.get("PACK_HMI_PIN") or getpass("HMI PIN (4 digits): ")
        if not re.fullmatch(r"[0-9]{4}", pin):
            parser.error("HMI PIN must be exactly 4 digits")
        feeds = {station: getattr(args, f"r{station}") for station in WATCH_PORTS}
        handler = portal_handler(feeds, args.lan, Session(pin, session_key(args.state_dir)))
    else:
        args.port = args.port or 8790 + int(args.station)
        handler = source_handler(args.station, str(args.gateway_ip), args.watch_port or WATCH_PORTS[args.station])

    with ThreadingHTTPServer((str(args.host), args.port), handler) as server:
        scheme = "http"
        if args.mode == "portal" and args.cert:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(args.cert, args.key)
            server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
            scheme = "https"
        print(f"{args.mode}: {scheme}://{args.host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
