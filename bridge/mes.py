"""MES screen data (bridge/static/mes.html): plan vs actual from battery-db schema 14.

Two sources, one shape (see `bundle`):
  api     BATTERY_API_URL / BATTERY_API_KEY set: GET /mes/*, /work-orders from battery-db. The key needs
          scope read for the GETs and write:pack for replan.
  replay  no API (or --fake): plays a recorded day (bridge/sim/mes_day.json, made from battery-db
          schema/test/fake_pack_day.sql) in fast-forward. Replan is refused: the recording already has
          the operator's replans.

Screen only. Nothing here touches a PLC, and a failed API call shows as an error on the page.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import urllib.parse
from datetime import datetime
from pathlib import Path

log = logging.getLogger("bridge.mes")

ACTIVE = ("released", "loaded", "running", "held", "suspended")
TRIGGERS = ("manual", "drift", "slow_station", "ng_streak", "held", "resumed", "initial")


def _ts(text: str) -> float:
    return datetime.fromisoformat(str(text).replace(" ", "T")).timestamp()


class Mes:
    def __init__(self, bridge, cfg: dict):
        self.bridge, self.cfg = bridge, cfg
        c = bridge.collector
        self.api = c.api if c is not None and c.api is not None and not bridge.fake else None
        self.cache_s = float(cfg.get("cache_ms", 2000)) / 1000
        self._lock = threading.Lock()
        self._cached: tuple[float, dict] | None = None
        self.frames: list[dict] = []
        self.stations: list[dict] = []
        self.speed = float(cfg.get("replay_speed", 20))
        self.hold_s = float(cfg.get("replay_end_hold_s", 15))
        self.started = time.monotonic()
        path = Path(cfg["replay"]) if cfg.get("replay") else Path(__file__).parent / "sim" / "mes_day.json"
        if self.api is None:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                self.frames = data["frames"]
                self.stations = data.get("stations") or []
                self.source = data.get("source", str(path))
                for f in self.frames:
                    f["_t"] = _ts(f["t"])
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
                self.frames = []
                log.warning("MES replay %s not loaded: %s", path, e)
                self.source = None
        self.mode = "api" if self.api else ("replay" if self.frames else "off")

    # ---- replay ---------------------------------------------------------------
    def restart(self) -> None:
        self.started = time.monotonic()

    def _frame(self) -> tuple[dict, float, float]:
        first = next((f["_t"] for f in self.frames if f.get("active")), self.frames[0]["_t"])
        t0, t1 = max(self.frames[0]["_t"], first - 30), self.frames[-1]["_t"]   # skip the quiet time before the first job
        span = (t1 - t0) / self.speed + self.hold_s
        el = (time.monotonic() - self.started) % span
        at = min(t0 + el * self.speed, t1)
        pick = self.frames[0]
        for f in self.frames:
            if f["_t"] > at:
                break
            pick = f
        return pick, at, (at - t0) / max(t1 - t0, 1)

    def _replay(self) -> dict:
        f, at, progress = self._frame()
        active = f.get("active")
        job = active["job_id"] if active else None
        plans = [p for p in f["plans"] if p["job_id"] == job] if job else []
        return {"mode": "replay", "source": self.source, "speed": self.speed, "progress": round(progress, 3),
                "at": datetime.fromtimestamp(at).astimezone().isoformat(), "active": active,
                "advice": f["advice"], "plans": plans, "accuracy": f["accuracy"],
                "jobs": f.get("jobs") or [], "stations": f.get("stations") or self.stations, "error": None}

    # ---- api ------------------------------------------------------------------
    def _get(self, path: str):
        status, body = self.api.call("GET", path)
        if status != 200:
            raise RuntimeError(f"GET {path} -> {status} {body.get('detail', '') if isinstance(body, dict) else ''}")
        return body

    def _live(self) -> dict:
        out = {"mode": "api", "at": datetime.now().astimezone().isoformat(), "active": None, "advice": [],
               "plans": [], "accuracy": [], "jobs": [], "stations": [], "error": None}
        try:
            fc = self._get("/mes/forecast")
            act = next((f for f in fc if f["status"] in ("loaded", "running", "held", "suspended")), None) \
                or (fc[0] if fc else None)
            out["active"] = act
            if act:
                out["plans"] = self._get(f"/mes/forecast/{act['job_id']}")["plans"]
            out["advice"] = self._get("/mes/advice")
            out["accuracy"] = self._get("/mes/accuracy?limit=100")
            out["stations"] = self._get("/mes/stations")
            ws = self._get("/work-orders?limit=500")   # history is never deleted: pick here, newest first
            ws.sort(key=lambda w: str(w.get("last_change") or w.get("created_at") or ""), reverse=True)
            ws = [w for w in ws if w["status"] in ACTIVE] + [w for w in ws if w["status"] not in ACTIVE]
            out["jobs"] = [{"job_id": w["job_id"], "status": w["status"], "target_qty": w["target_qty"],
                            "ok": w["packs_ok"], "ng": w["packs_ng"]} for w in ws[:10]]
        except (OSError, ValueError, RuntimeError, KeyError, TypeError) as e:
            out["error"] = str(e)
        return out

    # ---- page -----------------------------------------------------------------
    def bundle(self) -> dict:
        if self.mode == "off":
            return {"mode": "off", "error": "no API key and no replay file", "active": None, "advice": [],
                    "plans": [], "accuracy": [], "jobs": [], "stations": []}
        if self.mode == "replay":
            return self._replay()
        with self._lock:
            if self._cached and time.monotonic() - self._cached[0] < self.cache_s:
                return self._cached[1]
            b = self._live()
            self._cached = (time.monotonic(), b)
            return b

    def replan(self, job_id: str, trigger: str) -> tuple[int, dict]:
        if trigger not in TRIGGERS:
            return 422, {"error": f"trigger must be one of {TRIGGERS}"}
        if self.mode != "api":
            return 409, {"error": "기록 재생 중: 재계획은 실시간 API에서만"}
        try:
            status, body = self.api.call("POST", f"/mes/replan/{urllib.parse.quote(job_id, safe='')}", {"trigger": trigger})
        except (OSError, ValueError) as e:
            return 502, {"error": str(e)}
        with self._lock:
            self._cached = None
        return status, body
