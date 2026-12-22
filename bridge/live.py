"""Live API and the line overview page.

    GET /              line overview (bridge/static/overview.html)
    GET /overview.json everything the page shows, in one call
    GET /health        PLC links; HTTP 503 only when every PLC is down
    GET /snapshot      values by "<plc>.<tag>", per-PLC link and age
    GET /tags          tag table
    GET /tracker       pallet zones
    GET /collector     rules, outbox, recent events
    GET /stations      robot / vision / voltage programs that report to the hub (stations.py)
    GET /data          line data screen: yield, cycle times, voltage, pack history (bridge/static/data.html)
    GET /data.json     its numbers, from the events this hub collected (bridge/stats.py)
    GET /voltage       voltage test screen, from the .120 values this hub reads (bridge/static/voltage.html)
    GET /mes           MES screen: plan vs actual (bridge/static/mes.html, data from bridge/mes.py)
    GET /mes.json      what the MES screen shows: battery-db /mes API, or a recorded day replayed
    POST /tracker/reset  clear all zones (line empty). Refused from browsers other than the page itself.
    POST /mes/replan     {"job_id", "trigger"} -> battery-db POST /mes/replan (API mode only). Same-origin, and only
                         from this PC (127.0.0.1): it writes to the shared DB with the bridge's write:pack key.
    POST /mes/restart    replay from the start

Binds to 127.0.0.1 by default; `[live] host = "0.0.0.0"` opens it to the line LAN (read-only except reset and the MES replay restart).
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .core import Link
from .httpbody import TIMEOUT_S, content_length, drain
from .mes import Mes
from .stats import Stats

log = logging.getLogger("bridge.live")
JOB_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
STATIC = Path(__file__).parent / "static"
# the hub pages' own look; the HMI and robot watch pages keep ROBOT/static/watch.*
UI_FILES = {"/hub/hub.css": "text/css; charset=utf-8", "/hub/hub.js": "text/javascript; charset=utf-8"}


TAG_KEYS = ("conveyor", "busy", "done", "error", "result", "value", "tag")
KINDS = ("robot", "camera", "meter")


def check_diagram(diagram: dict, line, tracker_cfg: dict) -> dict:
    """[diagram] names tags and zones, never addresses. A typo stops the bridge at start, not the page later."""
    zones = {z["name"] for z in tracker_cfg.get("zone", [])}
    bad, keys = [], set()
    for seg in diagram.get("segment", []):
        if seg.get("key") in keys or not seg.get("key"):
            bad.append(f"segment key {seg.get('key')!r} missing or used twice")
        keys.add(seg.get("key"))
        st = seg.get("station")
        if st and st.get("kind") not in KINDS:
            bad.append(f"{seg.get('key')}: station kind {st.get('kind')!r} (one of {', '.join(KINDS)})")
        if seg.get("plc") not in line.plcs:
            bad.append(f"{seg.get('key')}: plc {seg.get('plc')!r}")
        items = [seg, seg.get("station") or {}]
        for group in ("sensors", "stoppers", "counters"):
            items += seg.get(group, [])
        for it in items:
            for k in TAG_KEYS:
                if isinstance(it.get(k), str) and not line.has(it[k]):
                    bad.append(f"{seg.get('key')}: {k} = {it[k]!r}")
        bad += [f"{seg.get('key')}: zone {z.get('name')!r}" for z in seg.get("zones", []) if z.get("name") not in zones]
    if bad:
        raise ValueError("[diagram] refers to unknown names: " + "; ".join(bad))
    return diagram


class StationWatch:
    """Watches each diagram station between page polls.

    A robot's DONE is on for about one ladder scan (ROBOT/common.py), far shorter than the page's 0.5 s
    poll, so the page would almost never see it. This runs on every snapshot instead and keeps, per
    station, when DONE last rose and the result read one scan later (same reason as the collector:
    the result word and the DONE bit come from separate requests).
    """

    def __init__(self, diagram: dict, line):
        self.line = line
        self.stations = []
        for seg in diagram.get("segment", []):
            st = seg.get("station") or {}
            if st.get("done"):
                self.stations.append((seg["key"], st))
        self.result_bit = {k: bool(st.get("result")) and line.resolve(st["result"])[1].kind == "bit"
                           for k, st in self.stations}
        self.prev: dict[str, bool | None] = {k: None for k, _ in self.stations}
        self.pending: dict[str, int] = {}
        self.prev_busy: dict[str, bool | None] = {k: None for k, _ in self.stations}
        self.fell: dict[str, tuple[int, float]] = {}     # robots: BUSY fell and DONE was not seen (30-50 ms on)
        self.state: dict[str, dict] = {k: {"done_at": None, "result": None} for k, _ in self.stations}
        self._stop = threading.Event()
        self._lock = threading.Lock()

    def observe(self, snaps) -> None:
        now = time.time()
        for key, st in self.stations:
            plc, tag = self.line.resolve(st["done"])
            s = snaps[plc.name]
            if s.link is not Link.ONLINE:
                self.prev[key] = self.prev_busy[key] = None
                self.pending.pop(key, None)
                self.fell.pop(key, None)
                continue
            if key in self.pending and s.revision > self.pending[key]:
                del self.pending[key]
                if st.get("result"):
                    v = self.line.value(st["result"], snaps)
                    with self._lock:
                        self.state[key]["result"] = int(v) if v is not None else None
            on = bool(s.value(tag))
            if self.prev[key] is False and on:
                self.pending[key] = s.revision
                with self._lock:
                    self.state[key]["done_at"] = now
                self.fell.pop(key, None)
            self.prev[key] = on
            if st.get("kind") != "robot" or not (st.get("busy") and st.get("result")):
                continue
            if key in self.fell and s.revision > self.fell[key][0]:
                _, at = self.fell.pop(key)
                v = self.line.value(st["result"], snaps)       # zeroed at the start, written just before DONE
                if v and not (st.get("error") and self.line.value(st["error"], snaps)):
                    with self._lock:
                        self.state[key].update(done_at=at, result=int(v))
            busy = bool(self.line.value(st["busy"], snaps))
            if self.prev_busy[key] and not busy and not on and now - (self.state[key]["done_at"] or 0) > 1.0:
                self.fell[key] = (s.revision, now)
            self.prev_busy[key] = busy

    def status(self) -> dict:
        now = time.time()
        with self._lock:
            return {k: {"done_ago_s": None if v["done_at"] is None else round(now - v["done_at"], 1),
                        "result": v["result"], "result_bit": self.result_bit[k]} for k, v in self.state.items()}

    def _run(self) -> None:
        while not self._stop.wait(0.02):
            try:
                self.observe(self.line.snapshots())
            except Exception:  # the page must not take the bridge down
                log.exception("station watch")

    def start(self) -> None:
        if self.stations:
            threading.Thread(target=self._run, name="station-watch", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()


class LiveApi:
    def __init__(self, bridge, cfg: dict):
        self.diagram = check_diagram(bridge.cfg.get("diagram", {}), bridge.line, bridge.cfg.get("tracker", {}))
        self.watch = StationWatch(self.diagram, bridge.line)
        self.bridge, self.cfg = bridge, cfg
        self.mes = Mes(bridge, bridge.cfg.get("mes", {}))
        self.stats = Stats(bridge, bridge.cfg.get("stats", {}))
        api = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            timeout = TIMEOUT_S

            def log_message(self, *a):  # quiet: the page polls twice a second
                pass

            def do_GET(self):
                path = self.path.split("?", 1)[0].rstrip("/") or "/"
                try:
                    if path == "/":
                        return api.send_file(self, STATIC / "overview.html", "text/html; charset=utf-8")
                    if path == "/mes":
                        return api.send_file(self, STATIC / "mes.html", "text/html; charset=utf-8")
                    if path == "/voltage":
                        return api.send_file(self, STATIC / "voltage.html", "text/html; charset=utf-8")
                    if path == "/data":
                        return api.send_file(self, STATIC / "data.html", "text/html; charset=utf-8")
                    if path == "/demo":
                        return api.send_file(self, STATIC / "demo.html", "text/html; charset=utf-8")
                    if path in UI_FILES:
                        return api.send_file(self, STATIC / path.rsplit("/", 1)[1], UI_FILES[path])
                    routes = {"/data.json": api.stats.body, "/overview.json": api.overview, "/health": api.health, "/snapshot": api.snapshot,
                              "/tags": api.tags, "/tracker": api.tracker, "/collector": api.collector,
                              "/stations": api.stations, "/mes.json": api.mes.bundle,
                              "/retry-box": api.retry_box}
                    if path not in routes:
                        return api.send(self, 404, {"error": "not found", "paths": ["/"] + sorted(routes)})
                    body = routes[path]()
                    status = 503 if path == "/health" and body["status"] == "down" else 200
                    api.send(self, status, body)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def do_POST(self):
                path = self.path.split("?", 1)[0].rstrip("/")
                n = content_length(self.headers)

                def refuse(status, body):
                    drain(self, n, 1 << 20)     # read the body first, or Windows resets instead of answering
                    api.send(self, status, body)
                try:
                    origin = self.headers.get("Origin")
                    host = self.headers.get("Host", "")
                    if origin is not None and origin.split("//", 1)[-1] != host:
                        return refuse(403, {"error": "cross-origin requests are not accepted"})
                    if n is None:
                        return refuse(411, {"error": "Content-Length required"})
                    if n > 4096:
                        return refuse(413, {"error": "body too large"})
                    if path == "/mes/replan":
                        if self.client_address[0] not in ("127.0.0.1", "::1"):
                            return refuse(403, {"error": "재계획은 브리지 PC에서만"})
                        try:
                            body = json.loads(self.rfile.read(n) or b"{}")
                            job, trigger = str(body["job_id"]), str(body.get("trigger", "manual"))
                            if not JOB_ID.fullmatch(job):
                                raise ValueError(job)
                        except (ValueError, KeyError, TypeError, AttributeError):
                            return api.send(self, 400, {"error": "body: {\"job_id\": ..., \"trigger\": ...}"})
                        return api.send(self, *api.mes.replan(job, trigger))
                    drain(self, n, 4096)            # the other POSTs take no body
                    if path == "/mes/restart":
                        api.mes.restart()
                        return api.send(self, 200, {"ok": True})
                    if path != "/tracker/reset" or api.bridge.tracker is None:
                        return api.send(self, 404, {"error": "not found"})
                    api.bridge.tracker.reset()
                    log.info("tracker reset from %s", self.client_address[0])
                    api.send(self, 200, api.tracker())
                except (BrokenPipeError, ConnectionResetError, TimeoutError):
                    self.close_connection = True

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

    def retry_box(self) -> dict:
        """RETRY-NG box: which pack is in which slot and, after a 201 refeed, which cells to put back."""
        c = self.bridge.collector
        return c.retry_box.status() if c is not None else {"error": "collector off"}

    def stations(self) -> dict:
        s = self.bridge.stations
        return s.status() if s else {"enabled": False}

    def overview(self) -> dict:
        b = self.bridge
        values, units = {}, {}
        for p in b.line.plcs.values():
            s = p.engine.snapshot
            for t in p.engine.tags:
                values[f"{p.name}.{t.name}"] = s.value(t) if s.link is Link.ONLINE else None
                if t.unit:
                    units[f"{p.name}.{t.name}"] = t.unit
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
        return {"line": b.line.name, "fake": b.fake, "now": time.time(), "plcs": plcs, "values": values, "units": units, "stations": self.watch.status(),
                "diagram": self.diagram,
                "tracker": self.tracker(), "collector": self.collector(), "hub": self.stations(),
                "retry_box": self.retry_box()}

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
        self.watch.start()
        threading.Thread(target=self.server.serve_forever, name="live", daemon=True).start()
        host, port = self.server.server_address[:2]
        log.info("live API on http://%s:%d/", host, port)

    def stop(self) -> None:
        self.watch.stop()
        self.server.shutdown()
        self.server.server_close()
