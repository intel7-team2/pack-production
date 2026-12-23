"""Local R1 + V1 console. Only read existing station HTTP APIs."""
import json
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGE = Path(__file__).with_name("static") / "r1_v1.html"
SIGNALS = {"v1_trig": "트리거", "v1_pass": "판정", "v1_done": "완료", "heartbeat": "하트비트"}


def read(port, path):
    conn = HTTPConnection("127.0.0.1", port, timeout=1.5)
    try:
        conn.request("GET", path)
        res = conn.getresponse()
        if res.status != 200:
            raise ValueError(res.status)
        return json.loads(res.read())
    finally:
        conn.close()


def robot():
    s = read(8781, "/api/state?since=999999999")
    return {k: s[k] for k in ("robot", "cam", "error", "ended", "boot", "grip")}


def vision():
    s = read(8500, "/api/bridge/status")
    p = s.get("plc") or {}
    online = bool(s["running"] and p.get("link") == "connected")
    result = dict(running=s["running"], online=online, error=p.get("error"),
                  mock=bool(p.get("mock_cam") or p.get("mock_plc")), signals=[])
    if online:
        devices = read(8500, "/api/config")["plc"]["devices"]
        for key, name in SIGNALS.items():
            dev = devices[key]
            seen = (p.get("seen") or {}).get(dev) or {}
            result["signals"].append([name, dev, (p.get("sent") or {}).get(dev), seen.get("value")])
    return result


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.headers.get("Host") != "127.0.0.1:8790":
            return self.send_error(403)
        kind = "application/json"
        try:
            if self.path == "/":
                kind = "text/html; charset=utf-8"
                body = PAGE.read_bytes()
            elif self.path == "/r1":
                body = json.dumps(robot()).encode()
            elif self.path == "/v1":
                body = json.dumps(vision()).encode()
            elif self.path == "/history":
                body = json.dumps(read(8500, "/api/bridge/history?limit=6")["items"]).encode()
            else:
                return self.send_error(404)
        except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
            return self.send_error(503)
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 8790), Handler) as server:
        print("R1 + V1   http://127.0.0.1:8790/   Ctrl+C to exit", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
