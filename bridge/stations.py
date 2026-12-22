"""Station reports: what robot, vision and voltage programs know that the PLC never sees.

The PLC carries a handshake and a result word. The station program knows more: R1 reads each cell's QR
(phys_cell_id) and throws away cells that fail, V1/V2 know why a pack is NG (ng_code, confidence, the
evidence image), the voltage station has the real mV. Each program keeps its own PLC handshake (the line
never waits for this hub) and also posts what it did here. The hub puts it on the pallet it is tracking
and sends it through the same outbox as the PLC events.

    POST /station/reports    {"station": "R1", "sent_at": iso, "reports": [{report_id, event_type,
                              entity_id, payload, occurred_at}, ...]}       -> accepted / duplicates / rejected
    POST /station/heartbeat  {"station": "V1", "info": {...}}
    GET  /stations           who is online, counts, clock offset
    GET  /retry-box          RETRY-NG box: which slots of each pack are empty, and the last 201 (R1 reads it)

Per station (config [[stations.station]]), one of three things happens to a report:

    direct   event_type in `direct`: it becomes that event (station `payload` fills keys it leaves out). Its entity becomes the pallet in `zone` at the
             time it happened (the station's own pack counter is kept as payload station_pack_ref).
             Event types in `keep_entity` keep their entity (a cell id); a payload pack_id is replaced instead.
    attach   a [[collector.rule]] with attach = "<station>": the PLC edge is the event, and the station's
             nearest report (within attach_window_ms) adds its payload keys (ng_code, confidence, evidence).
             Held until a rule takes it; after hold_s it is sent alone as station.report (unmatched = true),
             or as the rule's own event when the rule has report_alone and its edge was never seen.
    other    anything else is sent as station.report. battery-db keeps it in event_log and projects nothing.

One source per event: an event type a station sends `direct` must not also come from an enabled rule
with the same station code (start fails), or the DB would get every slot twice.

Clock: the station's clock may be off. The client sends sent_at; the hub shifts occurred_at by
(received - sent_at), so a report about a pallet lands on that pallet even when it arrives late.
Reports are durable (outbox SQLite) and deduplicated by report_id, so a client may resend freely.
"""
from __future__ import annotations

import hmac
import ipaddress
import json
import logging
import os
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .httpbody import TIMEOUT_S, content_length, drain

log = logging.getLogger("bridge.stations")

MAX_BODY = 2 * 1024 * 1024
DRAIN_CAP = 2 * MAX_BODY  # a refused body is read (64 KiB at a time, not kept) up to this; larger ones close the connection
MAX_REPORTS = 500
STATION_REPORT = "station.report"


def parse_ts(text) -> float | None:
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return None  # a naive time is ambiguous (station PC timezone); the client always sends UTC
    return dt.timestamp()


class StationSpec:
    def __init__(self, cfg: dict, zones: set[str]):
        self.name = cfg["name"]
        self.station_code = cfg["station_code"]
        self.zone = cfg.get("zone")
        if self.zone is not None and self.zone not in zones:
            raise ValueError(f"[[stations.station]] {self.name}: zone {self.zone!r} is not a [[tracker.zone]]")
        self.direct = set(cfg.get("direct", []))
        self.keep_entity = set(cfg.get("keep_entity", []))
        if not self.keep_entity <= self.direct:
            raise ValueError(f"[[stations.station]] {self.name}: keep_entity must be a subset of direct")
        self.defaults = dict(cfg.get("payload", {}))  # added to direct events when the station leaves them out
        self.note = cfg.get("note", "")
        self.attached_by: list[str] = []  # rule names that take this station's reports
        self.attach_types: set[str] = set()  # their event types: only these reports are held for a rule
        self.last_seen: float | None = None
        self.info: dict = {}
        self.clock_offset_s: float | None = None
        self.counts = {"accepted": 0, "duplicates": 0, "rejected": 0, "direct": 0, "held": 0,
                       "attached": 0, "other": 0, "unmatched": 0}


class StationHub:
    def __init__(self, cfg: dict, collector, tracker=None, fake: bool = False):
        self.cfg, self.collector, self.tracker = cfg, collector, tracker
        zones = {z.name for z in tracker.zones} if tracker else set()
        self.stations: dict[str, StationSpec] = {}
        for s in cfg.get("station", []):
            spec = StationSpec(s, zones)
            if spec.name in self.stations:
                raise ValueError(f"[[stations.station]] name {spec.name!r} used twice")
            self.stations[spec.name] = spec
        self.hold_s = float(cfg.get("hold_s", 30))
        self.online_s = float(cfg.get("online_s", 15))
        self.outbox = collector.outbox
        self.lock = threading.Lock()
        self._check_sources(fake)
        self.server: ThreadingHTTPServer | None = None
        self.token = os.environ.get("PACK_HUB_TOKEN", "")
        self.host = cfg.get("host", "127.0.0.1")
        self.port = int(cfg.get("port", 8771))
        if not _loopback(self.host) and not self.token:
            raise ValueError(f"[stations] host = {self.host!r} opens the hub to the LAN: set $env:PACK_HUB_TOKEN "
                             "(the stations send the same token)")

    # ---- config checks --------------------------------------------------------
    def _check_sources(self, fake: bool) -> None:
        for r in self.collector.rules:
            name = r.attach
            if name is None:
                continue
            if name not in self.stations:
                raise ValueError(f"rule {r.name}: attach = {name!r} is not a [[stations.station]]")
            if r.enabled:
                self.stations[name].attached_by.append(r.name)
                self.stations[name].attach_types.add(r.event_type)
        clash = []
        for r in self.collector.rules:
            if not r.enabled:
                continue
            for s in self.stations.values():
                if s.station_code == r.station and r.event_type in s.direct:
                    if fake and not r.configured:  # the fake line enables every rule; the station wins
                        r.enabled = False
                        log.info("fake: rule %s off, %s sends %s directly", r.name, s.name, r.event_type)
                    else:
                        clash.append(f"{r.event_type} at {r.station} (rule {r.name!r}, station {s.name!r})")
        if clash:
            raise ValueError("two sources for one event (the DB would get it twice): " + "; ".join(clash)
                             + ". Turn the rule off or drop the type from the station's direct list.")

    # ---- reports --------------------------------------------------------------
    def ingest(self, body: dict, received: float | None = None) -> tuple[int, dict]:
        received = time.time() if received is None else received
        spec = self.stations.get(str(body.get("station")))
        if spec is None:
            return 404, {"error": f"unknown station {body.get('station')!r}", "stations": sorted(self.stations)}
        reports = body.get("reports")
        if not isinstance(reports, list) or len(reports) > MAX_REPORTS:
            return 422, {"error": f"reports must be a list of at most {MAX_REPORTS}"}
        sent = parse_ts(body.get("sent_at"))
        offset = (received - sent) if sent is not None else 0.0
        out = {"accepted": 0, "duplicates": 0, "rejected": []}
        with self.lock:
            spec.last_seen = received
            spec.clock_offset_s = round(offset, 3)
            for rep in reports:
                err = self._one(spec, rep, offset, received)
                if err == "duplicate":
                    out["duplicates"] += 1
                    spec.counts["duplicates"] += 1
                elif err:
                    out["rejected"].append({"report_id": rep.get("report_id") if isinstance(rep, dict) else None,
                                            "error": err})
                    spec.counts["rejected"] += 1
                else:
                    out["accepted"] += 1
                    spec.counts["accepted"] += 1
        return 200, out

    def _one(self, spec: StationSpec, rep, offset: float, received: float) -> str | None:
        if not isinstance(rep, dict):
            return "report must be an object"
        rid = rep.get("report_id")
        et = rep.get("event_type")
        payload = rep.get("payload", {})
        if not isinstance(rid, str) or not 8 <= len(rid) <= 80:
            return "report_id: a string of 8 to 80 characters"
        if not isinstance(et, str) or not 1 <= len(et) <= 64:
            return "event_type: a string of 1 to 64 characters"
        if not isinstance(payload, dict):
            return "payload must be an object"
        occurred = parse_ts(rep.get("occurred_at"))
        if occurred is None:
            return "occurred_at: an ISO time with a timezone"
        entity_id = rep.get("entity_id")
        entity_id = None if entity_id is None else str(entity_id)[:64]
        if self.outbox.report_seen(rid):
            return "duplicate"
        at = occurred + offset
        if et in spec.direct:
            ent, p = self._place(spec, et, entity_id, {**spec.defaults, **payload}, at)
            p.update(via=f"station:{spec.name}", report_id=rid)
            self.outbox.add_report(rid, spec.name, "direct", rep, at, received,
                                   event=self.collector.event_body(et, spec.station_code, ent, p, at))
            spec.counts["direct"] += 1
        elif et in spec.attach_types:
            # held for the rule that attaches it. Other reports of the same station (R3's r3.refeed, r3.log)
            # go on now: held, they waited hold_s and could be attached to the wrong event
            self.outbox.add_report(rid, spec.name, "held", {**rep, "entity_id": entity_id}, at, received)
            spec.counts["held"] += 1
        else:
            self.outbox.add_report(rid, spec.name, "other", rep, at, received,
                                   event=self._other(spec, rid, et, entity_id, payload, at, unmatched=False))
            spec.counts["other"] += 1
        return None

    def _pallet(self, spec: StationSpec, at: float) -> int | None:
        return self.tracker.at_time(spec.zone, at) if self.tracker and spec.zone else None

    def _place(self, spec: StationSpec, et: str, entity_id, p: dict, at: float) -> tuple[str | None, dict]:
        if et in spec.keep_entity:
            if "pack_id" in p and spec.zone:
                no = self._pallet(spec, at)
                p["station_pack_ref"] = p["pack_id"]
                p["pack_id"] = f"#{no}" if no is not None else None
                if no is None:
                    p["pack_missing"] = f"no pallet in zone {spec.zone}"
            return entity_id, p
        if not spec.zone:
            return entity_id, p
        if entity_id is not None:
            p["station_pack_ref"] = entity_id
        no = self._pallet(spec, at)
        if no is None:
            p["pack_missing"] = f"no pallet in zone {spec.zone}"
            return None, p
        p["pallet_no"] = no
        return f"#{no}", p

    def _other(self, spec, rid, et, entity_id, payload, at, unmatched: bool) -> dict:
        no = self._pallet(spec, at)
        p = {"station": spec.name, "event_type": et, "entity_id": entity_id, "report_id": rid,
             "payload": payload, "unmatched": unmatched}
        if no is not None:
            p["pallet_no"] = no
        return self.collector.event_body(STATION_REPORT, spec.station_code, f"#{no}" if no is not None else None, p, at)

    def take(self, name: str, at: float, window_s: float, event_type: str | None = None) -> dict | None:
        """For a rule with attach: the held report of this station (of the rule's event type) nearest to the
        PLC edge, consumed."""
        with self.lock:
            row = self.outbox.take_report(name, at, window_s, event_type)
            if row is None:
                return None
            self.stations[name].counts["attached"] += 1
            rid, rep, rep_at = row
            return {"report_id": rid, "event_type": rep.get("event_type"), "payload": rep.get("payload", {}),
                    "lag_s": round(rep_at - at, 3)}

    def expire(self, now: float | None = None) -> None:
        """Held reports no rule took: send them alone, so nothing a station said is lost."""
        now = time.time() if now is None else now
        with self.lock:
            for rid, name, rep, at in self.outbox.held_before(now - self.hold_s):
                spec = self.stations.get(name)
                if spec is None:
                    continue
                et, payload = rep.get("event_type"), rep.get("payload", {})
                made = self.collector.event_from_report(name, et, payload, self._pallet(spec, at), at)
                if made is not None:            # the PLC edge was too short for the scan: the report is the event
                    rule, ent, p = made
                    p.update(via=f"station:{name}", report_id=rid)
                    self.outbox.settle_report(rid, "direct", self.collector.event_body(et, rule.station, ent, p, at))
                    spec.counts["direct"] += 1
                    log.info("station %s report %s sent as %s: its PLC edge was not seen", name, rid, et)
                    continue
                ev = self._other(spec, rid, et, rep.get("entity_id"), payload, at, unmatched=True)
                self.outbox.settle_report(rid, "unmatched", ev)
                spec.counts["unmatched"] += 1
                log.warning("station %s report %s not taken by any rule within %.0f s, sent as %s",
                            name, rid, self.hold_s, STATION_REPORT)

    def online(self, name: str) -> bool:
        s = self.stations.get(name)
        return s is not None and s.last_seen is not None and time.time() - s.last_seen <= self.online_s

    def heartbeat(self, body: dict) -> tuple[int, dict]:
        spec = self.stations.get(str(body.get("station")))
        if spec is None:
            return 404, {"error": f"unknown station {body.get('station')!r}"}
        with self.lock:
            spec.last_seen = time.time()
            if isinstance(body.get("info"), dict):
                spec.info = {k: v for k, v in list(body["info"].items())[:20]}
        return 200, {"ok": True}

    def status(self) -> dict:
        now = time.time()
        held = self.outbox.held_counts()
        with self.lock:
            return {"listen": f"{self.host}:{self.port}", "token": bool(self.token), "hold_s": self.hold_s,
                    "stations": [{"name": s.name, "station_code": s.station_code, "zone": s.zone,
                                  "direct": sorted(s.direct), "attached_by": s.attached_by,
                                  "online": s.last_seen is not None and now - s.last_seen <= self.online_s,
                                  "last_seen_s": None if s.last_seen is None else round(now - s.last_seen, 1),
                                  "clock_offset_s": s.clock_offset_s, "info": s.info, "note": s.note,
                                  **s.counts, "held_now": held.get(s.name, 0)}
                                 for s in self.stations.values()]}

    # ---- HTTP -----------------------------------------------------------------
    def start(self) -> None:
        hub = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            timeout = TIMEOUT_S

            def log_message(self, *a):
                pass

            def _send(self, status: int, body) -> None:
                data = json.dumps(body, ensure_ascii=False, default=str).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _authorized(self) -> bool:
                if not hub.token:
                    return True
                got = self.headers.get("Authorization", "")
                return hmac.compare_digest(got.encode(), f"Bearer {hub.token}".encode())

            def do_GET(self):
                try:
                    path = self.path.split("?", 1)[0].rstrip("/")
                    if path == "/retry-box":
                        if not self._authorized():
                            return self._send(401, {"error": "Authorization: Bearer <PACK_HUB_TOKEN>"})
                        return self._send(200, hub.collector.retry_box.status())
                    if path != "/stations":
                        return self._send(404, {"error": "not found"})
                    self._send(200, hub.status())
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def _refuse(self, n, status: int, body) -> None:
                drain(self, n, DRAIN_CAP)        # read the body first, or Windows resets instead of answering
                self._send(status, body)

            def do_POST(self):
                try:
                    path = self.path.split("?", 1)[0].rstrip("/")
                    n = content_length(self.headers)
                    if path not in ("/station/reports", "/station/heartbeat"):
                        return self._refuse(n, 404, {"error": "not found"})
                    if self.headers.get("Origin") is not None:
                        return self._refuse(n, 403, {"error": "browsers may not post station reports"})
                    if not self._authorized():
                        return self._refuse(n, 401, {"error": "Authorization: Bearer <PACK_HUB_TOKEN>"})
                    if n is None:
                        return self._refuse(n, 411, {"error": "Content-Length required"})
                    if n == 0 or n > MAX_BODY:
                        return self._refuse(n, 413 if n else 400, {"error": "body size"})
                    try:
                        body = json.loads(self.rfile.read(n))   # only an accepted request reads its body
                    except ValueError:
                        return self._send(400, {"error": "body is not JSON"})
                    if not isinstance(body, dict):
                        return self._send(400, {"error": "body must be an object"})
                    if path == "/station/heartbeat":
                        return self._send(*hub.heartbeat(body))
                    try:
                        self._send(*hub.ingest(body))
                    except Exception:
                        log.exception("station report failed")
                        self._send(500, {"error": "hub could not store the reports; resend later"})
                except (BrokenPipeError, ConnectionResetError, TimeoutError):
                    self.close_connection = True

        self.server = ThreadingHTTPServer((self.host, self.port), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, name="stations", daemon=True).start()
        host, port = self.server.server_address[:2]
        self.port = port
        log.info("station reports on http://%s:%d/station/reports (%d stations, token %s)",
                 host, port, len(self.stations), "on" if self.token else "off")

    def stop(self) -> None:
        if self.server:
            self.server.shutdown()
            self.server.server_close()


def _loopback(host: str) -> bool:
    if host in ("localhost", ""):
        return host == "localhost"
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False
