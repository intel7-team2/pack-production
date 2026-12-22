"""Events from the pack line into battery-db through the API (POST /events, scope write:pack).

    [[collector.rule]]    a tag edge on one PLC -> one event (or one per item with `each`)
    [[collector.alarms]]  alarm bits on one PLC -> alarm.raised / alarm.cleared
    pallet tracker        a new pallet -> pack.identified (the DB needs the pack row before anything else)
    station reports       robot / vision / voltage programs post what the PLC never sees (stations.py);
                          `attach = "<station>"` on a rule merges the station's report into the PLC event

Events go to a local outbox (SQLite) first; a sender posts them in batches. If the API, the internet or
the key is missing they wait there and go out later, oldest first. Event ids follow the API rule
uuid5(run, seq), so a resend is a duplicate, not a second row. Payloads follow battery-db
schema/13_pack_projection.sql (result 1/2 or OK/NG, pack_voltage_mv, ng_code ...).

Outbox and API client are the 2A bridge's (digital-twin-a bridge/collect.py, 90d8ff5). Standard library only.
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

from .core import Link
from .devices import Device
from .line import Line
from .retry_box import RetryBox

log = logging.getLogger("bridge.collect")

EVENT_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "https://github.com/intel7-team2/battery-db/event")
PRIORITIES = {"EMERGENCY", "HIGH", "MEDIUM", "LOW"}
TRACK_ALARM = {"code": "A-TRK-01", "station": "팔레트 추적",
               "what": "팔레트 추적 끊김 (놓침·유령): 이 뒤 팩 번호가 틀릴 수 있음. 라인을 비우고 RESET"}

STATION_REPORT_TYPE = "station.report"   # = stations.STATION_REPORT: what a station report becomes when no rule takes it
MISSING_ALARM = "A-TRK-02"     # a pallet that never reached the next zone, or was lifted off a station
RESTORE_S = 600.0       # the hub was down longer than this: the packs on the line are not the same ones
VERDICT_ALARM = "A-QC-01"      # R3 put a pack in a box its own inspections do not allow
CHECKS = (("v1", "비전1"), ("lid", "뚜껑"), ("v2", "비전2"), ("volt", "전압"))


def event_uuid(run_id: int, seq: int) -> str:
    return str(uuid.uuid5(EVENT_NAMESPACE, f"run:{run_id}/seq:{seq}"))


def iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="milliseconds")


class Outbox:
    """seq -> event body. `sent` 0 pending, 1 sent, -1 dead (API refused it; kept for inspection)."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS event (
            seq INTEGER PRIMARY KEY, body TEXT NOT NULL, sent INTEGER NOT NULL DEFAULT 0,
            created_at REAL NOT NULL, sent_at REAL, error TEXT)""")
        self.db.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT)")
        # station reports (stations.py): every report_id once. state direct | held | attached | other | unmatched
        self.db.execute("""CREATE TABLE IF NOT EXISTS report (
            report_id TEXT PRIMARY KEY, station TEXT NOT NULL, state TEXT NOT NULL, body TEXT NOT NULL,
            at REAL NOT NULL, received_at REAL NOT NULL, seq INTEGER)""")
        self.db.execute("CREATE INDEX IF NOT EXISTS report_held ON report (station, state, at)")
        self.lock = threading.Lock()

    def meta(self, key: str, default=None):
        with self.lock:
            row = self.db.execute("SELECT v FROM meta WHERE k = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set_meta(self, key: str, value) -> None:
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, json.dumps(value)))

    def add(self, body: dict) -> int:
        with self.lock:
            return self._add(body)

    def _add(self, body: dict) -> int:
        seq = (self.db.execute("SELECT coalesce(max(seq), 0) FROM event").fetchone()[0]) + 1
        self.db.execute("INSERT INTO event (seq, body, created_at) VALUES (?, ?, ?)",
                        (seq, json.dumps(body, ensure_ascii=False), time.time()))
        return seq

    # ---- station reports ------------------------------------------------------
    def report_seen(self, report_id: str) -> bool:
        with self.lock:
            return self.db.execute("SELECT 1 FROM report WHERE report_id = ?", (report_id,)).fetchone() is not None

    def add_report(self, report_id: str, station: str, state: str, body: dict, at: float, received: float,
                   event: dict | None = None) -> None:
        """The report and its event (if any) in one transaction: a crash never leaves one without the other."""
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                seq = self._add(event) if event is not None else None
                self.db.execute("INSERT INTO report VALUES (?, ?, ?, ?, ?, ?, ?)",
                                (report_id, station, state, json.dumps(body, ensure_ascii=False), at, received, seq))
                self.db.execute("COMMIT")
            except BaseException:
                self.db.execute("ROLLBACK")
                raise

    def take_report(self, station: str, at: float, window_s: float,
                    event_type: str | None = None) -> tuple[str, dict, float] | None:
        with self.lock:
            rows = self.db.execute(
                "SELECT report_id, body, at FROM report WHERE station = ? AND state = 'held' AND at BETWEEN ? AND ? "
                "ORDER BY abs(at - ?)", (station, at - window_s, at + window_s, at)).fetchall()
            row = next(((rid, json.loads(b), t) for rid, b, t in rows
                        if event_type is None or json.loads(b).get("event_type") == event_type), None)
            if row is None:
                return None
            self.db.execute("UPDATE report SET state = 'attached' WHERE report_id = ?", (row[0],))
        return row

    def held_before(self, received_before: float) -> list[tuple[str, str, dict, float]]:
        with self.lock:
            rows = self.db.execute("SELECT report_id, station, body, at FROM report WHERE state = 'held' "
                                   "AND received_at < ? ORDER BY at", (received_before,)).fetchall()
        return [(r, st, json.loads(b), at) for r, st, b, at in rows]

    def settle_report(self, report_id: str, state: str, event: dict) -> None:
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                seq = self._add(event)
                self.db.execute("UPDATE report SET state = ?, seq = ? WHERE report_id = ?", (state, seq, report_id))
                self.db.execute("COMMIT")
            except BaseException:
                self.db.execute("ROLLBACK")
                raise

    def held_counts(self) -> dict[str, int]:
        with self.lock:
            return dict(self.db.execute("SELECT station, count(*) FROM report WHERE state = 'held' GROUP BY station"))

    def pending(self, limit: int) -> list[tuple[int, dict]]:
        with self.lock:
            rows = self.db.execute("SELECT seq, body FROM event WHERE sent = 0 ORDER BY seq LIMIT ?",
                                   (limit,)).fetchall()
        return [(s, json.loads(b)) for s, b in rows]

    def recent(self, limit: int = 30) -> list[dict]:
        with self.lock:
            rows = self.db.execute("SELECT seq, body, sent, error FROM event ORDER BY seq DESC LIMIT ?",
                                   (limit,)).fetchall()
        return [{"seq": s, **json.loads(b), "sent": st, "error": err} for s, b, st, err in rows]

    def mark(self, seqs: list[int], sent: int, error: str | None = None) -> None:
        with self.lock:
            self.db.executemany("UPDATE event SET sent = ?, sent_at = ?, error = ? WHERE seq = ?",
                                [(sent, time.time(), error, s) for s in seqs])

    def counts(self) -> dict:
        with self.lock:
            rows = dict(self.db.execute("SELECT sent, count(*) FROM event GROUP BY sent").fetchall())
        return {"pending": rows.get(0, 0), "sent": rows.get(1, 0), "dead": rows.get(-1, 0)}

    def dead(self, limit: int = 1000) -> list[dict]:
        with self.lock:
            rows = self.db.execute("SELECT seq, body, error, created_at FROM event WHERE sent = -1 ORDER BY seq LIMIT ?",
                                   (limit,)).fetchall()
        return [{"seq": s, **json.loads(b), "error": e, "created_at": c} for s, b, e, c in rows]

    def retry_dead(self) -> int:
        """Refused events back to pending (after the API or schema is fixed). Same seq, so the same event_id:
        resending is safe."""
        with self.lock:
            return self.db.execute("UPDATE event SET sent = 0, error = NULL WHERE sent = -1").rowcount

    def reset(self, run_id: int | None = None) -> None:
        """New run: seq starts again at 1 (event ids are per run). Refused events are kept in a file first."""
        with self.lock:
            # one transaction: a `bridge.outbox retry` from another process can't slip in between check and delete
            self.db.execute("BEGIN IMMEDIATE")
            try:
                left = self.db.execute("SELECT count(*) FROM event WHERE sent = 0").fetchone()[0]
                if left:
                    raise RuntimeError(f"{left} events of the previous run are not sent yet")
                dead = self.db.execute("SELECT seq, body, error FROM event WHERE sent = -1 ORDER BY seq").fetchall()
                if dead:
                    f = self.path.parent / f"dead_run{run_id or 0}_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"
                    with f.open("a", encoding="utf-8") as out:
                        for seq, body, error in dead:
                            out.write(json.dumps({"run_id": run_id, "seq": seq, "error": error, **json.loads(body)},
                                                 ensure_ascii=False) + "\n")
                    log.warning("run %s: %d refused events kept in %s", run_id, len(dead), f)
                self.db.execute("DELETE FROM event")
                self.db.execute("DELETE FROM report WHERE state <> 'held'")  # held ones still wait for a rule
                self.db.execute("COMMIT")
            except BaseException:
                self.db.execute("ROLLBACK")
                raise


class ApiClient:
    def __init__(self, base_url: str, key: str, timeout_s: float = 10.0):
        self.base_url, self.key, self.timeout_s = base_url.rstrip("/"), key, timeout_s

    def call(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base_url + path, data=data, method=method, headers={
            "Authorization": f"Bearer {self.key}", "Content-Type": "application/json",
            "User-Agent": "pack-bridge"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read() or b"{}")
            except ValueError:
                return e.code, {}


def _norm(v) -> str | None:
    """Value -> map key: True/1/1.0 -> "1"."""
    if v is None:
        return None
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _verdict(v) -> str | None:
    """1/OK/PASS -> OK, 2/NG -> NG (the same words battery-db 13 takes)."""
    return {"1": "OK", "OK": "OK", "PASS": "OK", "2": "NG", "NG": "NG"}.get(str(_norm(v)).upper())


def _expr(text: str) -> tuple[str, float]:
    tag, _, factor = str(text).partition("*")
    return tag.strip(), float(factor) if factor else 1.0


class Rule:
    """
    when    = "r2.robot_done"            # 0 -> 1 ("!tag" for 1 -> 0, "~tag" when a word's value changes:
                                         #   a completion counter such as .120 D801. Not on start or reconnect)
    event   = "pack.lidded"
    station = "PACK-R2"
    entity  = "zone:r2" | "tag:<plc.tag>" | "counter:<name>" | "none"
    values  = { result = "r2.result", pack_voltage_mv = "vt.voltage*10" }
    map     = { result = { "1" = "OK", "2" = "NG" } }
    payload = { kind = "assembly_vision" }   # literal extras
    each    = [ { slot = 1, tray_pos = "r1.tray_a" }, ... ]   # one event per item; strings are tags
    attach  = "V1"                           # merge that station's nearest report (stations.py) into the event
    attach_window_ms = 5000                  #   how far apart the report and the PLC edge may be
    attach_wait_ms = 3000                    #   how long to wait for the report after the edge
    report_alone = { job_code = "job_code", result = "job_code" }
                                             # the scan can miss a short DONE. With attach: a report no edge took
                                             #   becomes this event, values read from these report keys (then map/skip)
    skip_zero = "tray_pos"                   # with each: skip items whose value is 0 or missing
    skip = { job_code = [201] }              # no event when the value is one of these
    enabled = true                           # false: kept in the config, shown as disabled
    """

    def __init__(self, cfg: dict, line: Line):
        self.cfg = cfg
        self.name = cfg.get("name") or cfg["event"]
        self.falling = cfg["when"].startswith("!")
        self.changed = cfg["when"].startswith("~")
        self.when = cfg["when"].lstrip("!~")
        self.event_type = cfg["event"]
        self.station = cfg["station"]
        self.entity = cfg.get("entity", "none")
        self.entity_format = cfg.get("entity_format", "{value}")
        self.values = {k: _expr(v) for k, v in cfg.get("values", {}).items()}
        self.maps = {k: {str(a): b for a, b in m.items()} for k, m in cfg.get("map", {}).items()}
        self.extra = dict(cfg.get("payload", {}))
        self.each = list(cfg.get("each", []))
        self.skip_zero = cfg.get("skip_zero")
        self.skip = {k: {_norm(x) for x in v} for k, v in cfg.get("skip", {}).items()}
        self.enabled = self.configured = bool(cfg.get("enabled", True))
        self.note = cfg.get("note", "")
        self.attach = cfg.get("attach")
        self.attach_window_s = float(cfg.get("attach_window_ms", 5000)) / 1000
        self.attach_wait_s = float(cfg.get("attach_wait_ms", 3000)) / 1000
        self.attached = self.attach_missing = 0
        self.report_alone = {str(k): str(v) for k, v in cfg.get("report_alone", {}).items()}
        if self.report_alone and (not self.attach or self.each or self.entity.split(":", 1)[0] != "zone"):
            raise ValueError(f"rule {self.name}: report_alone needs attach and entity = zone:, and no each")
        self.edges: deque[float] = deque(maxlen=50)   # when the PLC edge was seen: those events exist already
        self.from_report = 0
        self.pending = None  # (edge snapshot, all snapshots) waiting one scan for fresh values
        self.prev = None   # bool for edges, the last value for "~"
        self.fired = 0
        names = [self.when] + [t for t, _ in self.values.values()]
        names += [v for item in self.each for v in item.values() if isinstance(v, str)]
        if self.entity.startswith("tag:"):
            names.append(self.entity[4:])
        for n in names:
            line.resolve(n)  # KeyError with a clear message on a typo
        kind = self.entity.split(":", 1)[0]
        if kind not in ("zone", "tag", "counter", "none"):
            raise ValueError(f"rule {self.name}: entity must be zone:/tag:/counter:/none, not {self.entity!r}")


class AlarmGroup:
    """
    [[collector.alarms]]
    plc = "v1"
    station = "PACK-VIS1"
    bits = { M300 = { code = "A-SYS-01", what = "비상정지", priority = "EMERGENCY" }, M306 = { code = "A-V1-01" } }
    A bit may name a word that says why (robot ERROR + its error code). The word is read one scan after
    the rise, like rule results (the PLC reads its blocks in separate requests):
      M404 = { code = "A-R1-ERR", what = "R1 로봇 에러", detail = "r1.error_code", detail_map = { "1" = "잡기 실패" } }
    """

    def __init__(self, cfg: dict, line: Line):
        self.plc = cfg["plc"]
        if self.plc not in line.plcs:
            raise ValueError(f"[[collector.alarms]] plc {self.plc!r} is not a [[plc]] name")
        self.station = cfg["station"]
        self.bits: dict[Device, dict] = {}
        for dev, spec in cfg.get("bits", {}).items():
            d = Device.parse(dev)
            if not d.is_bit:
                raise ValueError(f"[[collector.alarms]] {dev} is not a bit device")
            spec = {"code": spec} if isinstance(spec, str) else dict(spec)
            spec.setdefault("priority", "MEDIUM")
            if spec["priority"].upper() not in PRIORITIES:
                raise ValueError(f"[[collector.alarms]] {dev}: priority must be one of {sorted(PRIORITIES)}")
            if spec.get("detail"):
                line.resolve(spec["detail"])  # KeyError with a clear message on a typo
                spec["detail_map"] = {str(k): str(v) for k, v in (spec.get("detail_map") or {}).items()}
            self.bits[d] = spec
        polled = {Device(b, s + i) for b, s, n in line.plcs[self.plc].engine.blocks for i in range(n)}
        missing = [str(d) for d in self.bits if d not in polled]
        if missing:  # Line was built without alarm_devices(cfg)
            raise ValueError(f"[[collector.alarms]] {self.plc}: {missing} are not polled")
        self.prev: dict[Device, bool | None] = {d: None for d in self.bits}
        self.active: set[Device] = set()
        self.pending: dict[Device, tuple[int, float, dict]] = {}   # raised: (revision, at, edge snaps), waiting a scan


class OperatorGroup:
    """
    [[collector.operator]]        buttons people press (HMI touch switches, panel push buttons)
    plc = "r1"
    station = "PACK-R1"
    buttons = { M106 = "운전 시작", X104 = "정지", M140 = "알람 확인" }
    ack = "M140"                  optional: this press also acknowledges the open alarms of this PLC
    Every rise becomes operator.action {device, what, by}. Read only, like everything else here: the
    bridge records the press, the ladder or the robot acts on it.
    """

    def __init__(self, cfg: dict, line: Line):
        self.plc = cfg["plc"]
        if self.plc not in line.plcs:
            raise ValueError(f"[[collector.operator]] plc {self.plc!r} is not a [[plc]] name")
        self.station = cfg["station"]
        self.buttons = {Device.parse(d): str(what) for d, what in cfg.get("buttons", {}).items()}
        self.ack = Device.parse(cfg["ack"]) if cfg.get("ack") else None
        for d in self.buttons:
            if not d.is_bit:
                raise ValueError(f"[[collector.operator]] {d} is not a bit device")
        if self.ack is not None and self.ack not in self.buttons:
            raise ValueError(f"[[collector.operator]] ack {self.ack} is not in buttons")
        self.clears = {str(Device.parse(d)) for d in cfg.get("clears_verdict", [])}   # e.g. alarm reset on the R3 panel
        if not self.clears <= {str(d) for d in self.buttons}:
            raise ValueError(f"[[collector.operator]] clears_verdict {sorted(self.clears)}: must be in buttons")
        self.prev: dict[Device, bool | None] = {d: None for d in self.buttons}
        self.count = 0

    def pressed(self, snap) -> list[Device]:
        if snap.link is not Link.ONLINE:
            self.prev = {d: None for d in self.buttons}   # a press during the drop is unknown, not new
            return []
        out = []
        for d in self.buttons:
            on = bool(snap.raw.get(d, 0))
            if self.prev[d] is False and on:
                out.append(d)
            self.prev[d] = on
        return out


class Cycle:
    """
    Station cycle times for the MES (battery-db 14_mes_plan.sql). One station.cycle event per DONE rise:
      cycle_ms     start rise -> DONE rise (null when the start was not seen: bridge started mid-cycle, link drop)
      interval_ms  previous DONE rise -> this one (the station's real pace, waiting included)
    [[collector.cycle]]
    station = "PACK-R1"
    start   = "r1.robot_busy"     # rise = work starts (robot BUSY, vision trigger, voltage cylinder)
    done    = "r1.robot_done"     # rise = work ends
    zone    = "r1"                # tracker zone: which pallet it was (optional)
    result  = "r1.result"         # optional, robots: DONE is on for only 30-50 ms and most scans miss it. The robot
    error   = "r1.robot_error"    #   zeroes the result at the start and writes it just before DONE, so start falling
                                  #   with a result and no error is the same end (plc_edge = "missed")
    A cycle that stopped half way (error, STOP) and was resumed has no cycle_ms: its last part is not a work time.
    The DB keeps these in event_log only ('skip' in 08) until 14 is applied; the line never waits on them.
    """

    def __init__(self, cfg: dict, line: Line):
        self.station = cfg["station"]
        self.start_tag, self.done_tag = cfg["start"], cfg["done"]
        self.zone = cfg.get("zone")
        self.enabled = bool(cfg.get("enabled", True))
        line.resolve(self.start_tag)
        line.resolve(self.done_tag)
        self.prev_start: bool | None = None
        self.prev_done: bool | None = None
        self.started_at: float | None = None
        self.last_done_at: float | None = None
        self.result_tag, self.error_tag = cfg.get("result"), cfg.get("error")
        for t in (self.result_tag, self.error_tag):
            if t:
                line.resolve(t)
        self.fell: tuple[int, float] | None = None      # start fell without DONE: (revision, at), judged a scan later
        self.broken = False
        self.count = 0

    def observe(self, line: Line, snaps) -> dict | None:
        """The event payload when DONE rose on this scan, else None."""
        sp, _ = line.resolve(self.start_tag)
        dp, _ = line.resolve(self.done_tag)
        s, d = snaps[sp.name], snaps[dp.name]
        if s.link is not Link.ONLINE or d.link is not Link.ONLINE:
            self.prev_start = self.prev_done = self.started_at = self.last_done_at = self.fell = None
            self.broken = False
            return None
        start, done = bool(line.value(self.start_tag, snaps)), bool(line.value(self.done_tag, snaps))
        out = None
        end = d.at if self.prev_done is False and done else None
        missed = False
        if end is None and self.fell is not None and s.revision > self.fell[0]:
            at, self.fell = self.fell[1], None
            if line.value(self.result_tag, snaps) and not (self.error_tag and line.value(self.error_tag, snaps)):
                end, missed = at, True
            else:
                self.broken = True                      # stopped before the end: a resume starts in the middle
        if end is not None and self.enabled:
            cycle = None
            if self.started_at is not None and end > self.started_at and not self.broken:
                cycle = round((end - self.started_at) * 1000)
            interval = None if self.last_done_at is None else round((end - self.last_done_at) * 1000)
            self.last_done_at, self.started_at, self.fell, self.broken = end, None, None, False
            if cycle is not None or interval is not None:
                self.count += 1
                out = {"cycle_ms": cycle, "interval_ms": interval, "at": end}
                if missed:
                    out["plc_edge"] = "missed"
        if self.prev_start is False and start:
            self.started_at = s.at
        if self.result_tag and self.prev_start and not start and self.started_at is not None:
            self.fell = (s.revision, s.at)
        self.prev_start, self.prev_done = start, done
        return out


def alarm_devices(cfg: dict) -> dict[str, set[Device]]:
    """Alarm and button bits each PLC must poll even without a tag name (Line needs them before the collector)."""
    out: dict[str, set[Device]] = {}
    for g in cfg.get("collector", {}).get("alarms", []):
        out.setdefault(g["plc"], set()).update(Device.parse(d) for d in g.get("bits", {}))
    for g in cfg.get("collector", {}).get("operator", []):
        out.setdefault(g["plc"], set()).update(Device.parse(d) for d in g.get("buttons", {}))
    return out


class Collector:
    def __init__(self, line: Line, cfg: dict, tracker=None, fake: bool = False):
        self.line, self.cfg, self.tracker = line, cfg, tracker
        self.rules = [Rule(r, line) for r in cfg.get("rule", [])]
        if fake and cfg.get("fake_enables_all", True):
            for r in self.rules:
                r.enabled = True
        self.alarms = [AlarmGroup(g, line) for g in cfg.get("alarms", [])]
        self.operators = [OperatorGroup(g, line) for g in cfg.get("operator", [])]
        self._track_resets = tracker.stats["resets"] if tracker is not None else 0
        self.cycles = [Cycle(c, line) for c in cfg.get("cycle", [])]
        self.outbox = Outbox(cfg.get("outbox_path", "bridge/logs/outbox.sqlite3"))
        self.url = os.environ.get("BATTERY_API_URL") or cfg.get("api_url", "")
        key = os.environ.get("BATTERY_API_KEY", "")
        self.api = ApiClient(self.url, key, float(cfg.get("timeout_s", 10))) if self.url and key else None
        self.send_enabled = bool(cfg.get("send", True)) and not fake
        self.purpose = cfg.get("purpose", "test")
        self.pack_station = cfg.get("pack_station", "PACK-R1")
        self.pack_id_format = cfg.get("pack_id_format", "R{run:04d}-PK{no:04d}")
        self.flush_s = float(cfg.get("flush_ms", 1000)) / 1000
        self.poll_s = float(cfg.get("poll_ms", 20)) / 1000
        self.batch_max = int(cfg.get("batch_max", 500))
        self.health_s = float(cfg.get("health_s", 30))
        self.run_id: int | None = self.outbox.meta("run_id")
        self._track_open = bool(self.outbox.meta("tracker_alarm_open", 0))   # survives a bridge restart
        # what each pack's own stations said, so R3's box can be checked against it
        self._book_lock = threading.Lock()
        # a line that was emptied meanwhile must not get yesterday's numbers and results back
        self._fresh = time.time() - float(self.outbox.meta("alive_at", 0) or 0) <= RESTORE_S
        self._alive_saved = 0.0
        self.book: dict[str, dict] = dict(self.outbox.meta("book", {}) or {}) if self._fresh and not fake else {}
        self._book_saved = 0.0
        self.hub_alarms: dict[str, dict] = {} if fake else dict(self.outbox.meta("hub_alarms", {}) or {})
        # RETRY-NG box slot -> pack and the cells it still needs. The box keeps its packs over a restart
        # or a night, so this is restored whatever _fresh says (r3.box_count starts it over)
        self.retry_box = RetryBox(cfg.get("retry_box"), None if fake else self.outbox.meta("retry_box", {}),
                                  cfg.get("pack_id_format", "R{run:04d}-PK{no:04d}"))
        self._qc: list[tuple[str, str, float]] = []      # (entity, what, at) from _judge, raised by the loop
        self.counters: dict[str, int] = dict(self.outbox.meta("counters", {}) or {})
        if tracker is not None:
            tracker.next_no = max(tracker.next_no, int(self.outbox.meta("pallet_no", 0)))
            if not fake:
                tracker.restore(self.outbox.meta("tracker", {}) or {}, pallets=self._fresh)
        self.stats = {"events": 0, "posted": 0, "inserted": 0, "duplicates": 0, "values_missing": 0}
        self.stations = None   # StationHub, set by the app after both exist
        self.awaiting: list[tuple] = []   # (rule, event bodies, edge time, deadline) waiting for a station report
        self.expire_s = 1.0
        self.last_error: str | None = None
        self.blocked: str | None = None
        self.health_supported = True
        self.started_at = time.time()
        self.loops = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ---- making events --------------------------------------------------------
    def event_body(self, event_type: str, station: str, entity: str | None, payload: dict, at: float) -> dict:
        """What the outbox stores. Station reports build theirs here too, then store it with the report."""
        self.stats["events"] += 1
        if entity and entity.startswith("#"):
            self._judge(event_type, station, entity, payload, at)
        self._retry(event_type, entity, payload, at)
        return {"event_type": event_type, "station_code": station, "entity": entity,
                "payload": payload, "occurred_at": iso(at)}

    def _judge(self, event_type: str, station: str, entity: str, p: dict, at: float) -> None:
        """Keep each pack's results. At pack.sorted compare them with the box R3 chose:
        check = ok | mismatch (an NG pack in GOOD, or a pack with no NG thrown out) | incomplete (no record)."""
        with self._book_lock:
            b = self.book.setdefault(entity, {})
            if event_type == "pack.cell_placed" and p.get("slot"):
                cells = b.setdefault("cells", [])
                if p["slot"] not in cells:
                    cells.append(p["slot"])
            elif event_type == "pack.inspected":
                b["v2" if station == "PACK-VIS2" else "v1"] = _verdict(p.get("result"))
                if station != "PACK-VIS2" and "cells" in p:
                    b["v1_slots"] = {"result": _verdict(p.get("result")), "cells": p.get("cells"), "fill": p.get("fill")}
            elif event_type == "pack.lidded":
                b["lid"] = _verdict(p.get("result"))
            elif event_type == "pack.voltage":
                b["volt"] = _verdict(p.get("result"))
            elif event_type == "pack.sorted":
                ng = [name for k, name in CHECKS if b.get(k) == "NG"]
                none = [name for k, name in CHECKS if not b.get(k)]
                if len(b.get("cells", [])) < 4:
                    none.insert(0, "셀")
                sorted_as = _verdict(p.get("result"))
                if sorted_as is None:
                    p["check"], p["check_why"] = "incomplete", "R3 결과 없음"
                elif sorted_as == "OK" and ng:
                    p["check"], p["check_why"] = "mismatch", f"{'·'.join(ng)} NG인데 GOOD 박스로 감"
                elif sorted_as == "NG" and not ng and not [n for n in none if n != "셀"]:
                    p["check"], p["check_why"] = "mismatch", "검사는 모두 OK인데 NG 박스로 감"
                elif sorted_as == "OK" and none:
                    p["check"], p["check_why"] = "incomplete", f"기록 없음: {'·'.join(none)}"
                else:
                    p["check"] = "ok"
                if p["check"] == "mismatch":
                    self._qc.append((entity, p["check_why"], at))
            else:
                return
            while len(self.book) > 50:
                self.book.pop(next(iter(self.book)))

    def _retry(self, event_type: str, entity: str | None, p: dict, at: float) -> None:
        """RETRY-NG box map (retry_box.py). R3's refeed and box count come as station.report. So do a V1 or R3
        report that no rule took in time (unmatched): its slots and box still count, on the pallet it names."""
        rb = self.retry_box
        inner = (p.get("payload") or {}) if event_type == STATION_REPORT_TYPE else {}
        if event_type == STATION_REPORT_TYPE:
            pallet = f"#{p['pallet_no']}" if p.get("pallet_no") is not None else None
            if p.get("station") == "V1" and p.get("event_type") == "pack.inspected" and "cells" in inner:
                if pallet:
                    with self._book_lock:
                        self.book.setdefault(pallet, {})["v1_slots"] = {
                            "result": _verdict(inner.get("result")), "cells": inner.get("cells"), "fill": inner.get("fill")}
                rb.saw(pallet, inner.get("cells"), inner.get("fill"), at)
            if p.get("station") == "R3" and p.get("event_type") == "pack.sorted":
                event_type, entity, p = "pack.sorted", pallet, inner
        if event_type == "pack.inspected" and "cells" in p:
            rb.saw(entity, p.get("cells"), p.get("fill"), at)
        elif event_type == "pack.sorted" and p.get("box") == rb.box:
            with self._book_lock:
                v1 = dict((self.book.get(entity or "") or {}).get("v1_slots") or {})
            rb.sorted_in(p.get("slot"), entity, v1, at, self.run_id)
        elif event_type == STATION_REPORT_TYPE and p.get("station") == "R3":
            if p.get("event_type") == "r3.refeed":
                p.update(rb.refeed(inner.get("slot"), at, self.run_id))
            elif p.get("event_type") == "r3.box_count" and inner.get("box") == rb.box:
                rb.counted(inner.get("count"), inner.get("by"), at)
        if rb.changed:
            rb.changed = False
            self.outbox.set_meta("retry_box", rb.state())

    def _save_state(self) -> None:
        """Pallets and results survive a bridge restart (crash, Windows update). Once a second at most."""
        t = self.tracker
        now = time.monotonic()
        if now - self._alive_saved >= 10.0 or not self._alive_saved:
            self._alive_saved = now
            self.outbox.set_meta("alive_at", time.time())
            if not self._fresh:
                self._fresh = True
                self._hub_clear(time.time(), by="restart")
        if t is None or now - self._book_saved < 1.0:
            return
        self._book_saved = now
        if t.changed:
            self.outbox.set_meta("tracker", t.state())
        with self._book_lock:
            book = json.loads(json.dumps(self.book))
        if book != getattr(self, "_book_last", None):
            self._book_last = book
            self.outbox.set_meta("book", book)

    # ---- alarms the bridge itself raises ----------------------------------------
    def _hub_raise(self, code: str, station: str, entity: str, what: str, at: float, **extra) -> None:
        key = f"{code}/{entity}"
        if key in self.hub_alarms:
            return
        self.hub_alarms[key] = {"code": code, "priority": "HIGH", "station": station, "entity": entity, "what": what, **extra}
        self.outbox.set_meta("hub_alarms", self.hub_alarms)
        self._add("alarm.raised", station, entity, {k: v for k, v in self.hub_alarms[key].items() if k != "entity"}, at)

    def _hub_clear(self, at: float, code: str | None = None, entity: str | None = None, by: str = "hub", **match) -> None:
        for key, a in list(self.hub_alarms.items()):
            if (code and a["code"] != code) or (entity and a["entity"] != entity) or any(a.get(k) != v for k, v in match.items()):
                continue
            del self.hub_alarms[key]
            self.outbox.set_meta("hub_alarms", self.hub_alarms)
            self._add("alarm.cleared", a["station"], a["entity"],
                      {**{k: v for k, v in a.items() if k != "entity"}, "by": by}, at)

    def _zone_label(self, zone: str) -> str:
        return (self.cfg.get("zone_labels") or {}).get(zone, zone)

    def _zone_station(self, zone: str) -> str:
        z = self.tracker.by_name.get(zone)
        plc = self.line.plcs.get(z.enter.split(".", 1)[0]) if z else None
        return (plc.cfg.get("station") if plc else None) or self.pack_station

    def _missing(self, no: int, at: float) -> None:
        m = next((x for x in reversed(self.tracker.missing) if x["no"] == no), None)
        if m is None:           # found again within the same scan
            return
        a, b = self._zone_label(m["zone"]), self._zone_label(m["next"])
        what = (f"팩 #{no} 사라짐: {a}에서 들어 올림" if m["reason"] == "station"
                else f"팩 #{no} 사라짐: {a} → {b} 이동 중")
        st = self._zone_station(m["zone"])
        self._add("pack.missing", st, f"#{no}", {"pallet_no": no, "last_zone": m["zone"], "next_zone": m["next"],
                                                 "reason": m["reason"], "transit_s": m["transit_s"], "what": what}, at)
        self._hub_raise(MISSING_ALARM, st, f"#{no}", what, at, next_zone=m["next"])

    def _add(self, event_type: str, station: str, entity: str | None, payload: dict, at: float) -> None:
        self.outbox.add(self.event_body(event_type, station, entity, payload, at))

    def _read(self, text: str, snaps) -> int | float | bool | None:
        tag, factor = _expr(text)
        v = self.line.value(tag, snaps)
        if v is None or factor == 1.0 or isinstance(v, bool):
            return v
        return round(v * factor)

    def _payload(self, r: Rule, snaps, item: dict | None = None) -> dict:
        p = dict(r.extra)
        for name, (tag, factor) in r.values.items():
            p[name] = self._read(f"{tag}*{factor}" if factor != 1.0 else tag, snaps)
        for k, v in (item or {}).items():
            p[k] = self._read(v, snaps) if isinstance(v, str) else v
        for name, m in r.maps.items():
            key = _norm(p.get(name))
            if key in m:
                p[name] = m[key]
        missing = [k for k, v in p.items() if v is None]
        if missing:
            p["values_missing"] = missing
            self.stats["values_missing"] += 1
        return p

    def _entity(self, r: Rule, snaps, payload: dict) -> str | None:
        kind, _, arg = r.entity.partition(":")
        if kind == "zone":
            no = self.tracker.at(arg) if self.tracker else None
            if no is None:
                payload["pack_missing"] = f"no pallet in zone {arg}"
                return None
            payload["pallet_no"] = no
            return f"#{no}"
        if kind == "tag":
            v = self.line.value(arg, snaps)
            return None if v in (None, 0) else r.entity_format.format(value=_norm(v))
        if kind == "counter":
            n = self.counters.get(arg, 0) + 1
            self.counters[arg] = n
            self.outbox.set_meta("counters", self.counters)
            return f"%{arg}:{n}"
        return None

    def event_from_report(self, name: str, event_type: str, report: dict, no: int | None, at: float):
        """(rule, entity, payload) when a station report stands in for a PLC edge the scan missed, else None.
        None when the edge was seen (its event is out: a second one would count the pack twice), when the hub
        was not running yet at that time (it cannot know), or when the report lacks a value the rule maps."""
        for r in self.rules:
            if not (r.enabled and r.report_alone and r.attach == name and r.event_type == event_type):
                continue
            if at - r.attach_window_s < self.started_at or any(abs(at - e) <= r.attach_window_s for e in tuple(r.edges)):
                return None
            p = dict(r.extra)
            for k, src in r.report_alone.items():
                v = report.get(src)
                if v is None or _norm(v) in r.skip.get(k, ()):
                    return None
                if k in r.maps and (v := r.maps[k].get(_norm(v))) is None:
                    return None
                p[k] = v
            for k, v in report.items():
                if k not in p:
                    p[k] = v
                elif _norm(p[k]) != _norm(v):
                    p[f"station_{k}"] = v
            if no is None:
                p["pack_missing"] = f"no pallet in zone {r.entity.partition(':')[2]}"
            else:
                p["pallet_no"] = no
            p["plc_edge"] = "missed"
            r.from_report += 1
            return r, None if no is None else f"#{no}", p
        return None

    def _fire(self, r, snaps, at) -> None:
        r.edges.append(at)
        bodies = []
        for item in r.each or [None]:
            payload = self._payload(r, snaps, item)
            if r.each and r.skip_zero and payload.get(r.skip_zero) in (None, 0):
                continue
            if any(_norm(payload.get(k)) in v for k, v in r.skip.items()):
                continue
            entity = self._entity(r, snaps, payload)  # now: the pallet is at the station now, not later
            bodies.append((entity, payload))
        if r.attach and self.stations is not None and bodies:
            self.awaiting.append((r, bodies, at, time.monotonic() + r.attach_wait_s))
            self._settle()
            return
        for entity, payload in bodies:
            self._add(r.event_type, r.station, entity, payload, at)

    def _settle(self) -> None:
        """Rules with attach: send once the station's report is here, or without it after attach_wait_ms."""
        if not self.awaiting:
            return
        now, left = time.monotonic(), []
        for r, bodies, at, deadline in self.awaiting:
            detail = self.stations.take(r.attach, at, r.attach_window_s, r.event_type)
            # wait only for a station that is up; an offline one would delay every event by attach_wait_ms
            if detail is None and now < deadline and self.stations.online(r.attach):
                left.append((r, bodies, at, deadline))
                continue
            if detail is None:
                r.attach_missing += 1
            else:
                r.attached += 1
            for entity, payload in bodies:
                p = dict(payload)
                if detail is None:
                    p["station_report"] = f"none from {r.attach}"
                else:
                    for k, v in detail["payload"].items():
                        if k not in p:
                            p[k] = v
                        elif _norm(p[k]) != _norm(v):
                            p[f"station_{k}"] = v  # the PLC value stays; a disagreement stays visible
                    p.update(report_id=detail["report_id"], station_lag_s=detail["lag_s"])
                self._add(r.event_type, r.station, entity, p, at)
        self.awaiting = left

    def observe(self, snaps) -> None:
        self._settle()
        broke_at = None
        if self.tracker is not None:
            self.tracker.observe(snaps)
            while self.tracker.events:
                kind, zone, no, at = self.tracker.events.popleft()
                if kind in ("lost", "phantom") and broke_at is None:
                    broke_at = at
                if kind == "missing":
                    self._missing(no, at)
                elif kind == "found":
                    st = self._zone_station(zone)
                    self._add("pack.found", st, f"#{no}", {"pallet_no": no, "zone": zone}, at)
                    self._hub_clear(at, MISSING_ALARM, f"#{no}")
                elif kind == "entered":         # the next pack came through: the section is fine again
                    self._hub_clear(at, MISSING_ALARM, next_zone=zone)
                if kind == "created":
                    self.outbox.set_meta("pallet_no", no)
                    self._add("pack.identified", self.pack_station, f"#{no}",
                              {"pallet_no": no, "pack_id_source": "bridge_tracker", "zone": zone}, at)
        for r in self.rules:
            plc, tag = self.line.resolve(r.when)
            s = snaps[plc.name]
            if r.pending is not None:
                # The PLC reads its blocks in separate requests, so the scan that saw DONE rise may hold a
                # result written just after it (robot: result, then DONE). Read the values one scan later.
                edge, edge_snaps = r.pending
                if s.revision > edge.revision and s.link is Link.ONLINE:
                    r.pending = None
                    self._fire(r, snaps, edge.at)
                elif s.link is not Link.ONLINE:
                    r.pending = None
                    self._fire(r, edge_snaps, edge.at)  # link dropped: best we have
            if s.link is not Link.ONLINE:
                r.prev = None
                continue
            if r.changed:
                v = s.value(tag)
                if r.prev is not None and v != r.prev and r.enabled:
                    r.fired += 1
                    r.pending = (s, snaps)
                r.prev = v
                continue
            on = bool(s.value(tag)) != r.falling
            if r.prev is False and on and r.enabled:
                r.fired += 1
                r.pending = (s, snaps)
            r.prev = on
        for c in self.cycles:
            got = c.observe(self.line, snaps)
            if got is not None:
                at = got.pop("at")
                payload = {**got, "station": c.station}
                entity = None
                if c.zone and self.tracker is not None:
                    no = self.tracker.at(c.zone)
                    if no is not None:
                        payload["pallet_no"], entity = no, f"#{no}"
                self._add("station.cycle", c.station, entity, payload, at)
        for o in self.operators:
            s = snaps[o.plc]
            for d in o.pressed(s):
                o.count += 1
                self._add("operator.action", o.station, f"plc:{o.plc}",
                          {"what": o.buttons[d], "device": str(d), "plc": o.plc,
                           "by": "panel" if d.bank == "X" else "hmi"}, s.at)
                if str(d) in o.clears:
                    self._hub_clear(s.at, VERDICT_ALARM, by="hmi" if d.bank != "X" else "panel")
                if d == o.ack:
                    for g in self.alarms:
                        for a in sorted(g.active) if g.plc == o.plc else ():
                            self._add("alarm.acked", g.station, f"plc:{g.plc}",
                                      {"code": g.bits[a]["code"], "what": g.bits[a].get("what", ""), "by": "hmi"}, s.at)
        for g in self.alarms:
            s = snaps[g.plc]
            if s.link is not Link.ONLINE:
                for d, (_, at, edge) in list(g.pending.items()):   # raised before the drop: best we have
                    self._alarm(g, d, True, at, edge)
                g.pending.clear()
                # keep what we last told the DB, so an alarm that cleared while the link was down
                # is cleared on reconnect; bits that were on at startup still stay silent
                for d in g.bits:
                    if g.prev[d] is not None:
                        g.prev[d] = d in g.active
                continue
            for d, spec in g.bits.items():
                on = bool(s.raw.get(d, 0))
                if d in g.pending and (s.revision > g.pending[d][0] or not on):
                    _, at, edge = g.pending.pop(d)
                    # the robot writes the code before ERROR and zeroes it before clearing: once the bit is
                    # off, the code is gone, so use the edge scan's value
                    self._alarm(g, d, True, at, snaps if on else edge, edge)
                if g.prev[d] is not None and on != g.prev[d]:
                    if on and spec.get("detail"):
                        g.pending[d] = (s.revision, s.at, snaps)
                        g.active.add(d)
                    else:
                        self._alarm(g, d, on, s.at, None)
                g.prev[d] = on
        self._tracker_alarm(broke_at)
        while self._qc:
            entity, why, at = self._qc.pop(0)
            self._hub_raise(VERDICT_ALARM, "PACK-R3", entity, f"팩 {entity} 판정 불일치: {why}. 꺼내서 확인", at)
        self._save_state()

    def _alarm(self, g: AlarmGroup, d: Device, on: bool, at: float, snaps, fallback=None) -> None:
        spec = g.bits[d]
        payload = {"code": spec["code"], "priority": spec["priority"].upper(),
                   "station": self.line.plcs[g.plc].label, "what": spec.get("what", ""),
                   "plc": g.plc, "device": str(d)}
        if on and spec.get("detail"):
            v = self.line.value(spec["detail"], snaps) if snaps is not None else None
            if not v and fallback is not None:
                v = self.line.value(spec["detail"], fallback)
            v = v or None                                   # 0 = no code
            payload["detail"] = v
            if v is not None:
                payload["what"] = f"{payload['what']}: {spec['detail_map'].get(str(v), f'코드 {v}')}"
        if on and payload["priority"] == "EMERGENCY" and self.tracker is not None:
            payload["packs"] = {z["name"]: z["pallets"] for z in self.tracker.status()["zones"] if z["pallets"]}
        self._add("alarm.raised" if on else "alarm.cleared", g.station, f"plc:{g.plc}", payload, at)
        (g.active.add if on else g.active.discard)(d)

    def _tracker_alarm(self, broke_at: float | None) -> None:
        """Pallet tracking broke (lost / phantom): alarm until RESET, since pack numbers after it may be wrong.
        Open/closed is kept in the outbox meta, so a RESET after a bridge restart still clears it."""
        t = self.tracker
        if t is None:
            return
        if t.stats["resets"] != self._track_resets:
            self._track_resets = t.stats["resets"]
            self._hub_clear(time.time(), by="reset")
            if self._track_open:
                self._set_track_open(False)
                self._add("alarm.cleared", self.pack_station, "tracker", {**TRACK_ALARM, "priority": "MEDIUM"},
                          time.time())
        if broke_at is not None and not self._track_open:
            self._set_track_open(True)
            self._add("alarm.raised", self.pack_station, "tracker",
                      {**TRACK_ALARM, "priority": "MEDIUM", "lost": t.stats["lost"], "phantom": t.stats["phantom"]},
                      broke_at)

    def _set_track_open(self, on: bool) -> None:
        self._track_open = on
        self.outbox.set_meta("tracker_alarm_open", 1 if on else 0)

    # ---- sending --------------------------------------------------------------
    def _ensure_run(self) -> bool:
        if self.run_id is not None:
            return True
        if self.api is None:
            return False
        try:
            status, body = self.api.call("POST", "/runs", {"line": self.line.name, "purpose": self.purpose,
                                                          "note": "pack bridge (pack-production/bridge)"})
        except (OSError, ValueError) as e:
            self.last_error = f"POST /runs: {e}"
            return False
        if status != 201:
            self.last_error = f"POST /runs -> {status} {body}"
            if status in (401, 403):
                self.blocked = self.last_error
            return False
        self.run_id = int(body["run_id"])
        self.outbox.set_meta("run_id", self.run_id)
        log.info("DB run %d started (%s)", self.run_id, self.purpose)
        return True

    def _entity_id(self, ent: str | None) -> str | None:
        if not ent:
            return ent
        if ent[0] == "#":
            return self.pack_id_format.format(run=self.run_id, no=int(ent[1:]))
        if ent[0] == "%":
            name, _, n = ent[1:].partition(":")
            return f"R{self.run_id:04d}-{name}-{int(n):03d}"
        return ent

    def _event(self, seq: int, b: dict) -> dict:
        payload = b["payload"]
        ref = payload.get("pack_id")
        if isinstance(ref, str) and ref.startswith("#"):  # a station report naming the tracked pallet
            payload = {**payload, "pack_id": self._entity_id(ref)}
        return {"event_id": event_uuid(self.run_id, seq), "run_id": self.run_id, "seq": seq,
                "source": self.line.name, "station_code": b["station_code"], "event_type": b["event_type"],
                "entity_id": self._entity_id(b.get("entity")), "payload": payload,
                "occurred_at": b["occurred_at"]}

    def _post(self, batch: list[tuple[int, dict]]) -> int:
        try:
            status, body = self.api.call("POST", "/events", {"events": [self._event(s, b) for s, b in batch]})
        except (OSError, ValueError) as e:
            self.last_error = f"POST /events: {e}"
            return 0
        seqs = [s for s, _ in batch]
        if status == 200:
            self.outbox.mark(seqs, 1)
            self.stats["posted"] += len(seqs)
            self.stats["inserted"] += body.get("inserted", 0)
            self.stats["duplicates"] += body.get("duplicates", 0)
            self.last_error = None
        elif status in (401, 403):
            self.blocked = self.last_error = f"POST /events -> {status}: check BATTERY_API_KEY (write:pack)"
            log.error(self.last_error)
        elif status == 422 and len(batch) == 1:
            self.outbox.mark(seqs, -1, json.dumps(body, ensure_ascii=False)[:500])
            log.warning("event %s refused by API: %s", seqs, body)
        elif status != 422:
            self.last_error = f"POST /events -> {status} {body}"
        return status

    def send(self) -> None:
        if not self.send_enabled or self.api is None or self.blocked or not self._ensure_run():
            return
        while True:
            batch = self.outbox.pending(self.batch_max)
            if not batch:
                return
            status = self._post(batch)
            if status == 422:  # one bad event refuses the batch: one by one, keep the good ones
                for item in batch:
                    if self._post([item]) not in (200, 422):
                        return
            elif status != 200:
                return

    def report_health(self) -> None:
        if not self.send_enabled or self.api is None or self.blocked or not self.health_supported or self.run_id is None:
            return
        c = self.outbox.counts()
        links = {p["name"]: p["link"] for p in self.line.status()}
        body = {"line": self.line.name, "run_id": self.run_id, "started_at": iso(self.started_at),
                "last_poll_at": iso(time.time()), "polls": self.loops, "events": self.stats["events"],
                "outbox_pending": c["pending"], "outbox_dead": c["dead"],
                "detail": {"source": "pack bridge", "plc_links": links,
                           "plcs_offline": sorted(n for n, v in links.items() if v != "ONLINE"),
                           "tracker": {k: v for k, v in (self.tracker.stats.items() if self.tracker else [])},
                           "stations": ({s["name"]: s["online"] for s in self.stations.status()["stations"]}
                                        if self.stations is not None else {}),
                           "inserted": self.stats["inserted"], "duplicates": self.stats["duplicates"],
                           "last_error": self.last_error}}
        try:
            status, _ = self.api.call("POST", "/collector/health", body)
        except (OSError, ValueError) as e:
            self.last_error = f"POST /collector/health: {e}"
            return
        if status == 404:
            self.health_supported = False

    def end_run(self) -> None:
        if self.run_id is None or self.api is None or not self.send_enabled:
            return
        self._hub_clear(time.time(), by="run_end")       # numbers start again: #3 will be another pack
        self.retry_box.pin_run(self.run_id)              # the RETRY-NG box keeps its packs into the next run
        if self.retry_box.changed:
            self.retry_box.changed = False
            self.outbox.set_meta("retry_box", self.retry_box.state())
        self.send()
        if self.outbox.counts()["pending"]:
            log.warning("run %d not ended: events still pending in the outbox", self.run_id)
            return
        try:
            status, _ = self.api.call("POST", f"/runs/{self.run_id}/end", {"note": "bridge stopped"})
        except (OSError, ValueError) as e:
            log.warning("run %d end failed: %s", self.run_id, e)
            return
        if status in (200, 409):
            self.outbox.reset(self.run_id)
            for k, v in (("run_id", None), ("counters", {}), ("pallet_no", 0), ("tracker", {"transits": self.tracker.state()["transits"]} if self.tracker else {}), ("book", {})):
                self.outbox.set_meta(k, v)
            self.run_id, self.counters = None, {}
            self.book = {}

    # ---- loop -----------------------------------------------------------------
    def _loop(self) -> None:
        last_expire = 0.0
        while not self._stop.is_set():
            try:
                self.observe(self.line.snapshots())
                self.loops += 1
                if self.stations is not None and time.monotonic() - last_expire >= self.expire_s:
                    last_expire = time.monotonic()
                    self.stations.expire()
            except Exception:  # the collector must never take the bridge down
                log.exception("collector step failed")
            self._stop.wait(self.poll_s)

    def _send_loop(self) -> None:
        """Apart from _loop: a slow API (10 s timeout) must not make the hub miss a 1 s PLC signal."""
        last_health = 0.0
        while not self._stop.is_set():
            try:
                self.send()
                if time.monotonic() - last_health >= self.health_s:
                    last_health = time.monotonic()
                    self.report_health()
            except Exception:
                log.exception("sending failed")
            self._stop.wait(self.flush_s)

    def status(self) -> dict:
        return {"api_configured": bool(self.url), "key_set": bool(self.api), "sending": self.send_enabled,
                "run_id": self.run_id, "purpose": self.purpose, "outbox": self.outbox.counts(), **self.stats,
                "blocked": self.blocked, "last_error": self.last_error,
                "rules": [{"name": r.name, "event": r.event_type, "when": ("!" if r.falling else "~" if r.changed else "") + r.when,
                           "station": r.station, "enabled": r.enabled, "configured": r.configured,
                           "fired": r.fired, "note": r.note, "attach": r.attach,
                           "attached": r.attached, "attach_missing": r.attach_missing}
                          for r in self.rules],
                "cycles": [{"station": c.station, "start": c.start_tag, "done": c.done_tag, "count": c.count,
                            "enabled": c.enabled} for c in self.cycles],
                "operators": [{"plc": o.plc, "buttons": len(o.buttons), "count": o.count} for o in self.operators],
                "alarms_active": [{"plc": g.plc, **g.bits[d], "device": str(d)}
                                  for g in self.alarms for d in sorted(g.active)]
                                 + ([{**TRACK_ALARM, "priority": "MEDIUM", "plc": None, "device": "tracker"}]
                                    if self._track_open else [])
                                 + [{**a, "plc": None, "device": "hub"} for a in list(self.hub_alarms.values())]}

    def start(self) -> None:
        if not self.send_enabled:
            log.info("collector: sending off (fake line or send = false), events stay in the outbox")
        elif self.api is None:
            log.warning("collector: BATTERY_API_URL / BATTERY_API_KEY not set, events stay in the outbox")
        self._thread = threading.Thread(target=self._loop, name="collector", daemon=True)
        self._thread.start()
        self._sender = threading.Thread(target=self._send_loop, name="collector-send", daemon=True)
        self._sender.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)
            self._sender.join(timeout=12)       # one API call at most (10 s): two senders would race
        try:
            self.report_health()
            if self.cfg.get("end_run_on_stop", True):
                self.end_run()
        except Exception:
            log.exception("collector: stopping failed")
