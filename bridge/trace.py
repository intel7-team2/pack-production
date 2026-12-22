"""Pack and cell lookup: type an ID, see its history (bridge/static/trace.html).

    in the hub      GET /trace and /trace.json?q=<pack, cell or box id>
    on its own      python -m bridge.trace [--outbox bridge/logs/outbox.sqlite3] [--port 8772]
                    the same page while a hub is already running: nothing to restart
    keep a run      python -m bridge.trace --save      copy the current run to logs/runs/ (Outbox.reset does this too)

Sources, all read-only: the outbox of the run under way, the kept runs next to it (logs/runs/*.sqlite3, logs/run*/),
and qr/cell_ids_detail.csv for where a labelled cell came from (its box and test values are the 2A digital twin's).
Screen only: nothing here reaches a PLC, and a failure shows on the page instead of stopping the bridge.
"""
from __future__ import annotations

import argparse
import csv
import json
import logging
import re
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path

log = logging.getLogger("bridge.trace")

ROOT = Path(__file__).resolve().parents[1]
CELLS_CSV = ROOT / "qr" / "cell_ids_detail.csv"
SORTED = {1: "GOOD", 101: "GOOD", 111: "GOOD", 2: "FINAL-NG", 102: "FINAL-NG", 112: "FINAL-NG",
          103: "RETRY-NG", 113: "RETRY-NG"}                  # D441. 201 = re-feed, not a verdict
WHY = {101: "셀 빠짐", 102: "극성 반대", 103: "확신도 낮음", 201: "뚜껑 없음", 202: "뚜껑 들뜸", 999: "비전 시스템 오류"}
PACK_ID = re.compile(r"(?:R(\d+)-)?(?:PK|#)?0*(\d+)", re.I)
Q_MAX, RECENT, LIST_MAX = 64, 30, 40
GOING_S = 600.0        # no result yet, but something happened to it this recently: still on the line


# ---- reading -------------------------------------------------------------------
def read_run(path: Path) -> tuple[int | None, list[dict]]:
    """One outbox file -> (run id, events oldest first)."""
    wal = path.with_name(path.name + "-wal")
    mode = "mode=ro" if wal.exists() and wal.stat().st_size else "mode=ro&immutable=1"   # a kept copy never changes
    db = sqlite3.connect(f"{path.resolve().as_uri()}?{mode}", uri=True, timeout=1.0)
    try:
        run = db.execute("SELECT v FROM meta WHERE k = 'run_id'").fetchone()
        rows = db.execute("SELECT body FROM event WHERE body LIKE '%\"event_type\": \"pack.%' ORDER BY seq").fetchall()
    finally:
        db.close()
    run_id = json.loads(run[0]) if run else None
    return (int(run_id) if run_id is not None else None), [json.loads(r[0]) for r in rows]


def save_run(outbox: Path) -> Path | None:
    """Copy the run in `outbox` to runs/ beside it. The outbox itself is only read. None when it has no packs."""
    run, events = read_run(outbox)
    if not events:
        return None
    first = datetime.fromisoformat(events[0]["occurred_at"]).astimezone()
    out = outbox.parent / "runs" / f"run{run or 0:04d}_{first:%Y%m%d_%H%M%S}.sqlite3"
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_suffix(".part")
    part.unlink(missing_ok=True)
    src = sqlite3.connect(f"{outbox.resolve().as_uri()}?mode=ro", uri=True, timeout=2.0)
    dst = sqlite3.connect(part)
    try:
        src.backup(dst)
        dst.execute("PRAGMA journal_mode=DELETE")
    finally:
        dst.close()
        src.close()
    part.replace(out)
    return out


def load_cells(path: Path = CELLS_CSV) -> dict[str, dict]:
    """Labelled cells. The csv's side column is left out: the labels sit on the opposite trays (12/22)."""
    num = lambda v: int(v) if v and v.strip().isdigit() else None
    try:
        with path.open(encoding="utf-8-sig", newline="") as f:
            return {r["cell_id"]: {"box": r.get("box_id") or None, "box_slot": num(r.get("slot")), "grade": r.get("grade") or None,
                                   "ocv_mv": num(r.get("ocv_mv")), "ir_mohm": num(r.get("ir_mohm"))}
                    for r in csv.DictReader(f) if r.get("cell_id")}
    except (OSError, KeyError, csv.Error) as e:
        log.warning("cell list %s: %s", path, e)
        return {}


# ---- one record per pack ---------------------------------------------------------
def build(run: int | None, events: list[dict], live: bool = False) -> list[dict]:
    """Events of one run -> its packs, oldest first. In the order things happened: a robot's report can be stored a
    moment before the tracker's `pack.identified`. `pack.identified` always opens a new record: pallet
    numbers can start over inside a run when the hub's zones are reset."""
    packs, open_ = [], {}
    when = lambda e: datetime.fromisoformat(e["occurred_at"].replace("Z", "+00:00")).timestamp()
    for e in sorted(events, key=when):
        p, kind = e.get("payload") or {}, e["event_type"]
        no = p.get("pallet_no")
        if no is None:
            continue
        at = when(e)
        if kind == "pack.identified" or no not in open_:
            open_[no] = {"id": f"R{run:04d}-PK{no:04d}" if run is not None else f"PK{no:04d}", "run": run, "no": no,
                         "live": live, "start": at, "end": None, "result": None, "missing": None, "check": None, "why": None,
                         "cause": None, "mv": None, "cells": {}, "steps": []}
            packs.append(open_[no])
        r = open_[no]
        r["last"] = at
        ok = {"1": "OK", "OK": "OK", "2": "NG", "NG": "NG"}.get(str(p.get("result")))
        why = WHY.get(p.get("ng_code"), f"코드 {p['ng_code']}" if p.get("ng_code") else None)
        step = None
        if kind == "pack.identified":
            step = {"key": "in", "ok": None}
        elif kind == "pack.cell_placed" and p.get("slot"):
            r["cells"][str(p["slot"])] = {"id": p.get("phys_cell_id"), "at": at}
        elif kind == "pack.inspected":
            v2 = e.get("station_code") == "PACK-VIS2"
            step = {"key": "v2" if v2 else "v1", "ok": ok, "why": why if ok == "NG" else None, "confidence": p.get("confidence")}
            if not v2 and isinstance(p.get("cells"), dict):
                r["seen"] = p["cells"]
        elif kind == "pack.lidded":
            step = {"key": "lid", "ok": ok}
        elif kind == "pack.voltage":
            r["mv"] = p.get("pack_voltage_mv")
            step = {"key": "volt", "ok": ok, "mv": r["mv"]}
        elif kind == "pack.sorted" and p.get("job_code") in SORTED:
            r.update(result=SORTED[p["job_code"]], end=at, check=p.get("check"), why=p.get("check_why"))
            step = {"key": "sort", "ok": "OK" if r["result"] == "GOOD" else "NG", "result": r["result"]}
        if kind == "pack.missing":
            r["missing"] = p.get("what") or "사라짐"
        else:                                             # found, or seen again at any station
            r["missing"] = None
        if step:
            step["at"] = at
            r["steps"] = [s for s in r["steps"] if s["key"] != step["key"]] + [step]      # judged twice: the last one holds
    for r in packs:
        ng = next((s for s in r["steps"] if s["ok"] == "NG" and s["key"] != "sort"), None)
        r["cause"] = {"key": ng["key"], "why": ng.get("why")} if ng else None
    return packs


# ---- lookup ----------------------------------------------------------------------
def brief(p: dict) -> dict:
    going = p["live"] and not p["end"] and not p["missing"] and time.time() - p["last"] < GOING_S
    return {"going": going, **{k: p[k] for k in ("id", "run", "no", "live", "start", "end", "result", "missing", "check", "why", "cause", "mv")},
            "cells": {k: c["id"] for k, c in sorted(p["cells"].items())}}


class Index:
    """All packs, newest first, and which packs each cell went through. Labelled cells are used again, so many."""

    def __init__(self, packs: list[dict], cells: dict[str, dict]):
        self.packs, self.origin = packs, cells
        self.used: dict[str, list[tuple[dict, str]]] = {}
        for p in packs:
            for slot, c in p["cells"].items():
                if c["id"]:
                    self.used.setdefault(c["id"], []).append((p, slot))
        self.boxes: dict[str, list[str]] = {}
        for cid, o in cells.items():
            if o["box"]:
                self.boxes.setdefault(o["box"], []).append(cid)

    def cell(self, cid: str) -> dict:
        return {"id": cid, **(self.origin.get(cid) or {}),
                "packs": [{**brief(p), "slot": slot, "placed": p["cells"][slot]["at"]} for p, slot in self.used.get(cid, [])]}

    def pack(self, p: dict) -> dict:
        out = {**brief(p), "steps": p["steps"], "seen": p.get("seen")}
        out["cells"] = {slot: {**c, **(self.origin.get(c["id"]) or {}), "times": len(self.used.get(c["id"], []))}
                        for slot, c in sorted(p["cells"].items())}
        return out

    def box(self, box: str) -> dict:
        ids = sorted(self.boxes[box], key=lambda c: self.origin[c]["box_slot"] or 0)
        return {"id": box, "cells": [self.cell(c) for c in ids]}

    def find(self, q: str) -> dict:
        q = q.strip()[:Q_MAX].upper()
        if not q:
            return {"kind": "recent", "packs": [brief(p) for p in self.packs[:RECENT]], "total": len(self.packs),
                    "cells": len(self.used)}
        cells = {c.upper(): c for c in [*self.origin, *self.used]}
        if q in cells:
            return self._cell(cells[q])
        box = next((b for b in self.boxes if b.upper() == q), None)
        if box:
            return {"kind": "box", "box": self.box(box)}
        m = PACK_ID.fullmatch(q)
        if m:
            run, no = m[1] and int(m[1]), int(m[2])
            hit = [p for p in self.packs if p["no"] == no and (run is None or p["run"] == run)]
            if len(hit) == 1:
                return {"kind": "pack", "pack": self.pack(hit[0])}
            if hit:
                return {"kind": "list", "packs": [brief(p) for p in hit[:LIST_MAX]], "cells": []}
        some = sorted({c for u, c in cells.items() if q in u})
        packs = [p for p in self.packs if q in p["id"].upper()]
        if len(some) == 1 and not packs:
            return self._cell(some[0])
        if len(packs) == 1 and not some:
            return {"kind": "pack", "pack": self.pack(packs[0])}
        if some or packs:
            return {"kind": "list", "packs": [brief(p) for p in packs[:LIST_MAX]],
                    "cells": [{"id": c, "times": len(self.used.get(c, []))} for c in some[:LIST_MAX]]}
        return {"kind": "none"}

    def _cell(self, cid: str) -> dict:
        box = (self.origin.get(cid) or {}).get("box")
        return {"kind": "cell", "cell": self.cell(cid), "box": self.box(box) if box else None}


class Trace:
    def __init__(self, outbox: str | Path | None, fake: bool = False, cells_csv: Path = CELLS_CSV, cache_s: float = 1.0):
        self.outbox = Path(outbox) if outbox else None
        self.fake, self.cache_s = fake, cache_s
        self.cells = {} if fake else load_cells(cells_csv)
        self.errors: list[str] = []
        self.since = time.time() if fake else 0.0          # the fake outbox keeps earlier runs
        self._lock, self._at, self._index = threading.Lock(), 0.0, None
        self._kept: dict[Path, tuple[tuple, int | None, list[dict]]] = {}      # kept files never change: read once

    def _files(self) -> list[Path]:
        if self.fake or self.outbox is None:
            return []
        d = self.outbox.parent
        return sorted({*d.glob("runs/*.sqlite3"), *d.glob("run[0-9]*/**/outbox.sqlite3")})

    def _build(self) -> Index:
        self.errors, runs = [], {}
        if self.outbox is not None and self.outbox.exists():
            try:
                run, events = read_run(self.outbox)
                runs[run if run is not None else "live"] = build(run, events, live=True)
            except (sqlite3.Error, ValueError, KeyError) as e:
                self.errors.append(f"{self.outbox.name}: {e}")
        for f in self._files():
            try:
                st = f.stat()
                sig = (st.st_size, st.st_mtime_ns)
                if self._kept.get(f, (None,))[0] != sig:
                    self._kept[f] = (sig, *read_run(f))
                _, run, events = self._kept[f]
                key = run if run is not None else str(f)
                packs = build(run, events)
                if key not in runs or len(packs) > len(runs[key]):       # several copies of one run: the fullest
                    runs[key] = packs
            except (OSError, sqlite3.Error, ValueError, KeyError) as e:
                self.errors.append(f"{f.name}: {e}")
        return Index(sorted((p for v in runs.values() for p in v if p["start"] >= self.since), key=lambda p: p["start"], reverse=True), self.cells)

    def find(self, q: str) -> dict:
        try:
            with self._lock:
                if self._index is None or time.monotonic() - self._at > self.cache_s:
                    self._index, self._at = self._build(), time.monotonic()
                index, errors = self._index, list(self.errors)
            return {**index.find(q), "q": q.strip()[:Q_MAX], "fake": self.fake, "errors": errors}
        except Exception as e:  # noqa: BLE001 - the screen must not take the bridge down
            log.warning("trace: %s", e)
            return {"kind": "error", "error": f"{type(e).__name__}: {e}", "q": q[:Q_MAX], "fake": self.fake, "errors": []}


# ---- on its own ------------------------------------------------------------------
def serve(trace: Trace, host: str, port: int):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import parse_qs, urlsplit

    static = Path(__file__).parent / "static"
    files = {"/": ("trace.html", "text/html"), "/trace": ("trace.html", "text/html"),
             "/hub/hub.css": ("hub.css", "text/css"), "/hub/hub.js": ("hub.js", "text/javascript")}

    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def log_message(self, *a):
            pass

        def do_GET(self):
            u = urlsplit(self.path)
            if u.path in files:
                name, ctype = files[u.path]
                status, data = 200, (static / name).read_bytes()
            elif u.path == "/trace.json":
                body = {**trace.find((parse_qs(u.query).get("q") or [""])[0]), "alone": True}
                status, data, ctype = 200, json.dumps(body, ensure_ascii=False).encode(), "application/json"
            else:
                status, data, ctype = 404, b'{"error": "not found"}', "application/json"
            try:
                self.send_response(status)
                self.send_header("Content-Type", f"{ctype}; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    return server


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="bridge.trace", description="pack and cell lookup, read-only")
    p.add_argument("--outbox", default=str(ROOT / "bridge" / "logs" / "outbox.sqlite3"))
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8772)
    p.add_argument("--save", action="store_true", help="copy the current run to logs/runs/ and stop")
    a = p.parse_args(argv)
    outbox = Path(a.outbox)
    if not outbox.exists():
        print(f"no outbox at {outbox}")
        return 2
    if a.save:
        print(save_run(outbox) or "no packs in this run yet")
        return 0
    server = serve(Trace(outbox), a.host, a.port)
    print(f"lookup on http://{a.host}:{a.port}/  (reads {outbox}, Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
