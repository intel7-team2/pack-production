"""Live API and the line overview page.

    GET /              line overview (bridge/static/overview.html)
    GET /overview.json everything the page shows, in one call
    GET /health        PLC links; HTTP 503 only when every PLC is down
    GET /snapshot      values by "<plc>.<tag>", per-PLC link and age
    GET /tags          tag table
    GET /tracker       pallet zones
    GET /collector     rules, outbox, recent events
    POST /tracker/reset  clear all zones (line empty). Refused from browsers other than the page itself.

Binds to 127.0.0.1 by default; `[live] host = "0.0.0.0"` opens it to the line LAN (read-only except reset).
"""
from __future__ import annotations

import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .core import Link

log = logging.getLogger("bridge.live")
STATIC = Path(__file__).parent / "static"


class LiveApi:
    def __init__(self, bridge, cfg: dict):
        self.bridge, self.cfg = bridge, cfg
        api = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):  # quiet: the page polls twice a second
                pass

            def do_GET(self):
                path = self.path.split("?", 1)[0].rstrip("/") or "/"
                try:
                    if path == "/":
                        return api.send_file(self, STATIC / "overview.html", "text/html; charset=utf-8")
                    routes = {"/overview.json": api.overview, "/health": api.health, "/snapshot": api.snapshot,
                              "/tags": api.tags, "/tracker": api.tracker, "/collector": api.collector}
                    if path not in routes:
                        return api.send(self, 404, {"error": "not found", "paths": ["/"] + sorted(routes)})
                    body = routes[path]()
                    status = 503 if path == "/health" and body["status"] == "down" else 200
                    api.send(self, status, body)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def do_POST(self):
                path = self.path.split("?", 1)[0].rstrip("/")
                try:
                    if path != "/tracker/reset" or api.bridge.tracker is None:
                        return api.send(self, 404, {"error": "not found"})
                    origin = self.headers.get("Origin")
                    host = self.headers.get("Host", "")
                    if origin is not None and origin.split("//", 1)[-1] != host:
                        return api.send(self, 403, {"error": "cross-origin requests are not accepted"})
                    api.bridge.tracker.reset()
                    log.info("tracker reset from %s", self.client_address[0])
                    api.send(self, 200, api.tracker())
                except (BrokenPipeError, ConnectionResetError):
                    pass

        self.server = ThreadingHTTPServer((cfg.get("host", "127.0.0.1"), int(cfg.get("port", 8770))), Handler)
        self.server.daemon_threads = True

    # ---- bodies ---------------------------------------------------------------
    def health(self) -> dict:
        plcs = self.bridge.line.status()
        up = sum(p["link"] == "ONLINE" for p in plcs)
        status = "ok" if up == len(plcs) else ("down" if up == 0 else "degraded")
        return {"status": status, "line": self.bridge.line.name, "fake": self.bridge.fake,
                "online": up, "plcs": plcs}

    def snapshot(self) -> dict:
        out = {"values": {}, "plcs": {}}
        for p in self.bridge.line.plcs.values():
            s = p.engine.snapshot
            out["plcs"][p.name] = {"link": s.link.value, "quality": s.quality.value, "revision": s.revision,
                                   "age_ms": round(s.age_s() * 1000) if s.raw else None}
            for t in p.engine.tags:
                v = s.value(t)
                out["values"][f"{p.name}.{t.name}"] = v
        return out

    def tags(self) -> list[dict]:
        return [{"name": f"{p.name}.{t.name}", "plc": p.name, "device": str(t.device), "kind": t.kind,
                 "writer": t.writer, "label": t.label, "unit": t.unit, "note": t.note}
                for p in self.bridge.line.plcs.values() for t in p.engine.tags]

    def tracker(self) -> dict:
        t = self.bridge.tracker
        return t.status() if t else {"enabled": False}

    def collector(self) -> dict:
        c = self.bridge.collector
        if c is None:
            return {"enabled": False}
        return {**c.status(), "recent": c.outbox.recent(30)}

    def overview(self) -> dict:
        b = self.bridge
        plcs = []
        for p in b.line.plcs.values():
            s = p.engine.snapshot
            show = [t for t in p.engine.tags if t.label][: int(self.cfg.get("tags_per_card", 14))]
            plcs.append({"name": p.name, "label": p.label, "address": p.address, "station": p.cfg.get("station"),
                         "link": s.link.value, "scan_ms": round(s.scan_ms, 1), "error": s.error,
                         "age_s": round(s.age_s(), 1) if s.raw else None,
                         "tags": [{"name": t.name, "label": t.label, "device": str(t.device), "unit": t.unit,
                                   "kind": t.kind, "note": t.note,
                                   "value": s.value(t) if s.link is Link.ONLINE else None} for t in show]})
        return {"line": b.line.name, "fake": b.fake, "now": time.time(), "plcs": plcs,
                "tracker": self.tracker(), "collector": self.collector()}

    # ---- plumbing -------------------------------------------------------------
    def send(self, h, status: int, body) -> None:
        data = json.dumps(body, ensure_ascii=False, default=str).encode()
        h.send_response(status)
        h.send_header("Content-Type", "application/json; charset=utf-8")
        h.send_header("Content-Length", str(len(data)))
        h.send_header("Cache-Control", "no-store")
        h.end_headers()
        h.wfile.write(data)

    def send_file(self, h, path: Path, ctype: str) -> None:
        data = path.read_bytes()
        h.send_response(200)
        h.send_header("Content-Type", ctype)
        h.send_header("Content-Length", str(len(data)))
        h.end_headers()
        h.wfile.write(data)

    def start(self) -> None:
        threading.Thread(target=self.server.serve_forever, name="live", daemon=True).start()
        host, port = self.server.server_address[:2]
        log.info("live API on http://%s:%d/", host, port)

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
