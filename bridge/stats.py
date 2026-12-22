"""Numbers for the line data screen (bridge/static/data.html), computed from the events this hub collected.

Reads the outbox file through its own read-only connection, so a slow query never holds the collector's lock.
Screen only: nothing here writes, and a failure shows on the page instead of stopping the bridge.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path
from statistics import fmean, median, quantiles, stdev

log = logging.getLogger("bridge.stats")

STATIONS = (("PACK-R1", "R1 셀 삽입"), ("PACK-VIS1", "비전 1"), ("PACK-R2", "R2 뚜껑"),
            ("PACK-VIS2", "비전 2"), ("PACK-VT", "전압 측정"), ("PACK-R3", "R3 분류"))
SORTED = {1: "GOOD", 101: "GOOD", 2: "FINAL-NG", 102: "FINAL-NG", 103: "RETRY-NG",
          111: "GOOD", 112: "FINAL-NG", 113: "RETRY-NG"}   # D441. 11x = 6P. 201 = re-feed, not a verdict


def _at(body: dict) -> float:
    return datetime.fromisoformat(str(body["occurred_at"]).replace("Z", "+00:00")).timestamp()


def build_packs(events: list[dict]) -> list[dict]:
    """Event list (oldest first) -> one record per pack. Pallet numbers start over when the hub's zones are
    reset, so `pack.identified` always opens a new record."""
    packs, open_ = [], {}
    for e in events:
        p = e.get("payload") or {}
        no, kind = p.get("pallet_no"), e.get("event_type", "")
        if no is None or not kind.startswith("pack."):
            continue
        at = _at(e)
        if kind == "pack.identified" or no not in open_:
            open_[no] = {"no": no, "start": at, "cells": {}, "v1": None, "v1_cells": None, "retry": False, "six": False, "lid": None, "v2": None, "mv": None,
                         "volt": None, "sorted": None, "end": None,
                         "missing": None, "check": None, "why": None}
            packs.append(open_[no])
        r = open_[no]
        if kind == "pack.cell_placed" and p.get("slot"):
            r["cells"][str(p["slot"])] = p.get("phys_cell_id")
        elif kind == "pack.inspected":
            key = "v2" if e.get("station_code") == "PACK-VIS2" else "v1"
            r[key] = p.get("result")
            if key == "v1":
                r["confidence"] = p.get("confidence")
                r["v1_cells"], r["retry"] = p.get("cells"), bool(p.get("retry"))
        elif kind == "pack.lidded":
            r["lid"] = "OK" if p.get("result") == 1 else "NG"
        elif kind == "pack.voltage":
            r["mv"], r["volt"] = p.get("pack_voltage_mv"), p.get("result")
            r["six"] = r["six"] or p.get("cells") == 6
        elif kind == "pack.sorted" and p.get("job_code") in SORTED:
            r["sorted"], r["end"] = SORTED[p["job_code"]], at
            r["check"], r["why"] = p.get("check"), p.get("check_why")
        elif kind == "pack.missing":
            r["missing"] = p.get("what") or "사라짐"
        if kind != "pack.missing":          # found, or seen again at any station
            r["missing"] = None
    return packs


def ng_cause(pack: dict) -> str | None:
    """The first station that refused the pack."""
    for key, name in (("v1", "비전 1"), ("v2", "비전 2"), ("volt", "전압")):
        if pack[key] == "NG":
            return name
    return None


def summarize(events: list[dict], limits: tuple[int, int], target: int | None = None) -> dict:
    packs = build_packs(events)
    done = sorted((p for p in packs if p["sorted"]), key=lambda p: p["end"])
    good = sum(p["sorted"] == "GOOD" for p in done)

    cycles: dict[str, list[int]] = {}
    for e in events:
        ms = (e.get("payload") or {}).get("cycle_ms")
        if e.get("event_type") == "station.cycle" and ms:
            cycles.setdefault(e["station_code"], []).append(ms)
    stations = []
    for code, label in STATIONS:
        v = cycles.get(code, [])[-50:]
        stations.append({"code": code, "label": label, "n": len(v), "median_ms": round(median(v)) if v else None,
                         "p90_ms": round(quantiles(v, n=10, method="inclusive")[8]) if len(v) > 1 else None})
    slow = max((s for s in stations if s["median_ms"]), key=lambda s: s["median_ms"], default=None)
    for s in stations:
        s["bottleneck"] = s is slow

    gaps = [b["end"] - a["end"] for a, b in zip(done, done[1:])][-20:]
    leads = [p["end"] - p["start"] for p in done if p["end"] > p["start"]][-20:]
    volts = [{"no": p["no"], "mv": p["mv"], "result": p["volt"]} for p in packs if p["mv"]][-40:]
    mv = [v["mv"] for v in volts]
    sd = stdev(mv) if len(mv) >= 8 else None
    causes = {"비전 1": 0, "비전 2": 0, "전압": 0}
    for p in packs:
        c = ng_cause(p)
        if c:
            causes[c] += 1
    return {
        "done": len(done), "good": good, "ng": len(done) - good, "target": target,
        "yield_pct": round(100 * good / len(done), 1) if done else None,
        "takt_s": round(median(gaps), 1) if gaps else None, "lead_s": round(median(leads), 1) if leads else None,
        "stations": stations, "bottleneck": slow["label"] if slow else None,
        "voltage": {"points": volts, "lo": limits[0], "hi": limits[1], "mean": round(fmean(mv)) if mv else None,
                    "sd": round(sd) if sd is not None else None,
                    "cpk": round(min(limits[1] - fmean(mv), fmean(mv) - limits[0]) / (3 * sd), 2) if sd else None},
        "causes": [{"name": k, "n": n} for k, n in sorted(causes.items(), key=lambda x: -x[1])],
        "packs": [{**p, "cause": ng_cause(p)} for p in packs[-12:]][::-1],
        "cells": sum(len(p["cells"]) for p in packs),
        "missing": sum(bool(p["missing"]) for p in packs),
        "mismatch": sum(p["check"] == "mismatch" for p in packs),
    }


class Stats:
    def __init__(self, bridge, cfg: dict):
        c = bridge.collector
        self.path = Path(c.outbox.path) if c else None
        self.hours = float(cfg.get("hours", 12))
        self.limits = (int(cfg.get("voltage_min_mv", 14400)), int(cfg.get("voltage_max_mv", 16800)))   # 4S
        self.target = int(cfg["target"]) if cfg.get("target") else None
        # a fake run starts empty: the fake outbox keeps earlier runs
        self.since = time.time() if bridge.fake else 0.0
        self._lock, self._cached = threading.Lock(), (0.0, None)

    def body(self) -> dict:
        if self.path is None:
            return {"enabled": False}
        with self._lock:                                  # several screens poll this: one query a second is enough
            at, body = self._cached
            if body is None or time.monotonic() - at > 1.0:
                body = self._read()
                self._cached = (time.monotonic(), body)
            return body

    def _read(self) -> dict:
        try:
            db = sqlite3.connect(f"{self.path.resolve().as_uri()}?mode=ro", uri=True, timeout=1.0)
            try:
                rows = db.execute("SELECT body FROM event WHERE created_at > ? ORDER BY seq DESC LIMIT 20000",
                                  (max(self.since, time.time() - self.hours * 3600),)).fetchall()
            finally:
                db.close()
            return {"enabled": True, "hours": self.hours, "events": len(rows),
                    **summarize([json.loads(r[0]) for r in reversed(rows)], self.limits, self.target)}
        except Exception as e:  # noqa: BLE001 - the screen must not take the bridge down
            log.warning("stats: %s", e)
            return {"enabled": True, "error": f"{type(e).__name__}: {e}"}
