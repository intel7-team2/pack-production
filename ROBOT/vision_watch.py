"""Read-only screen for Vision 1 and Vision 2: python vision_watch.py V1 (or V2)

The vision programs (branches vision-ai, vision-v2) are not changed. This separate program asks their station server
(V1 http://127.0.0.1:8500, V2 :8510) with GET only and draws the verdicts in the look of the robot screens. It never
talks to the PLC or the camera, so closing it changes nothing on the line.
    V1 screen http://127.0.0.1:8783   V2 screen http://127.0.0.1:8784
"""
import argparse
import json
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime

from robot_watch import WatchBase, quiet

STATIONS = {"V1": ("http://127.0.0.1:8500", 8783), "V2": ("http://127.0.0.1:8510", 8784)}
NG = {101: "셀 빠짐", 102: "극성 반대", 103: "인식 불확실", 201: "뚜껑 없음", 202: "뚜껑 들뜸", 203: "방향 틀림", 999: "시스템 오류"}
KEEP = 12                                            # verdicts on the page
ASK_S = 0.4


def new_lines(old, new):
    """Lines of `new` that were not in `old`; both are the tail of the same growing log."""
    for k in range(min(len(old), len(new)), 0, -1):
        if old[-k:] == new[:k]:
            return new[k:]
    return new


class VisionWatch(WatchBase):
    page = "vision_watch.html"

    def __init__(self, name, url):
        super().__init__({"id": name})
        self.name, self.url, self.items, self.photos, self.lines = name, url, [], {}, None
        self.st = {"alive": False, "running": False, "link": False, "mock": False, "why": "", "busy": False}
        self.signals, self.counts, self.seen, self.due = [], {"ok": 0, "ng": 0}, None, 0.0

    def get(self, path, timeout=4):
        with urllib.request.urlopen(self.url + path, timeout=timeout) as r:
            return r.read()

    def js(self, path):
        return json.loads(self.get(path))

    # ---- Vision 1: status + history of verdicts
    def ask_v1(self):
        s = self.js("/api/bridge/status")
        p = s.get("plc") or {}
        if "cw" not in self.meta:
            cfg = self.js("/api/config")
            self.meta.update(cw=cfg["v1"]["expected_cw"], dev=cfg["plc"]["devices"], need=cfg["v1"]["conf_thresh"])
        d, sent, seen = self.meta["dev"], p.get("sent") or {}, p.get("seen") or {}
        val = lambda k: (seen.get(d[k]) or {}).get("value")
        self.signals = [["트리거", d["v1_trig"], None, val("v1_trig")]] + [
            [n, d[k], sent.get(d[k]), val(k)] for n, k in (("판정", "v1_pass"), ("완료", "v1_done"), ("하트비트", "heartbeat"))]
        self.st = {"alive": True, "running": bool(s["running"]), "link": p.get("link") == "connected", "why": str(p.get("error") or ""),
                   "mock": bool(p.get("mock_plc") or p.get("mock_cam")), "busy": bool(val("v1_trig")) and not sent.get(d["v1_done"])}
        self.tail([("info", x) for x in s.get("logs") or []])
        top = (self.js("/api/bridge/history?limit=1")["items"] or [{}])[0].get("time")
        if top == self.seen:
            return
        rows = self.js("/api/bridge/history?limit=500")["items"]
        day = datetime.now().strftime("%Y-%m-%d")
        now = [r for r in rows if r["time"].startswith(day)]
        self.counts = {"ok": sum(r["res"] == 1 for r in now), "ng": sum(r["res"] != 1 for r in now)}
        self.items = [{"id": r["time"], "t": r["time"][11:19], "res": r["res"], "ng": r["ng"], "why": NG.get(r["ng"], ""), "ms": r.get("ms"),
                       "conf": r.get("min_conf"), "reason": r.get("reason") or "", "match": r.get("ok"), "mock": r.get("mock_plc") or r.get("mock_cam")}
                      for r in rows[:KEEP]]
        self.photos = {r["time"]: "/api/bridge/photo/" + urllib.parse.quote(r["time"]) for r in rows[:KEEP]}
        self.seen = top

    # ---- Vision 2: PLC trace + saved pictures. Listing the pictures reads every saved file, so only after a verdict
    def ask_v2(self):
        s = self.js("/api/plc/trace")
        d = s["devices"]
        self.meta["dev"] = d
        tx, real = s.get("tx") or {}, s.get("actual") or {}
        trig = (s.get("rx") or {}).get(d["v2_trig"])
        self.signals = [["트리거", d["v2_trig"], None, trig]] + [
            [n, d[k], tx.get(d[k]), real.get(d[k])] for n, k in (("판정", "v2_pass"), ("완료", "v2_done"), ("하트비트", "heartbeat"),
                                                                 ("종합 판정", "v2_result"), ("NG 코드", "v2_ng_code")) if d.get(k)]
        self.st = {"alive": True, "running": bool(s.get("bridge_running")), "link": bool(s.get("connected")), "why": str(s.get("last_error") or ""),
                   "mock": bool(s.get("mock_plc") or s.get("mock_cam")), "busy": bool(trig) and not tx.get(d["v2_done"])}
        self.tail([({"RX": "plc_r", "TX": "plc_w", "READ": "plc_r"}.get(e["dir"], "info"), e["summary"]) for e in s.get("events") or []])
        key = (s.get("last_trig_at"), json.dumps(s.get("last_verdict")))
        if key != self.seen:
            self.seen, self.due = key, time.time() + 0.5                     # the picture is written right after the PLC answer
        if not self.due or time.time() < self.due:
            return
        self.due = 0.0
        x = self.js(f"/api/logs/ng?limit={KEEP}")
        c = x.get("counts") or {}
        self.counts = {"ok": c.get("pass", 0), "ng": c.get("ng", 0)}
        out, photos, last = [], {}, s.get("last_verdict") or {}
        for i, r in enumerate(x["items"]):
            m, rel = r["meta"], r["relpath"]
            g, ts = m.get("dbg") or {}, str(m.get("ts") or "000000")
            out.append({"id": rel, "t": f"{ts[:2]}:{ts[2:4]}:{ts[4:6]}", "res": m.get("res"), "ng": m.get("ng"), "why": NG.get(m.get("ng"), ""),
                        "ms": last.get("cycle_ms") if i == 0 and last.get("ng") == m.get("ng") else None, "reason": g.get("error") or "",
                        "dbg": {k: g.get(k) for k in ("mid_fill_pct", "lift_px", "lift_mm", "lift_max_px", "tilt_px", "ref_edge_y", "profile")}})
            photos[rel] = f"/api/logs/ng/image/{urllib.parse.quote(rel)}?overlay=1"
        self.items, self.photos = out, photos

    def tail(self, rows):
        if self.lines is None:                        # what was printed before this screen opened has no known time
            self.lines = rows
            return
        for kind, text in new_lines(self.lines, rows):
            bad = any(w in text for w in ("[V1-ERR]", "[V2-ERR]", "[RECONNECT", "오류", "불일치", "실패"))
            self.log("err" if bad else kind, text)
        self.lines = rows

    def run(self):
        ask, pics = {"V1": self.ask_v1, "V2": self.ask_v2}[self.name], {}
        while True:
            try:
                ask()
                for k in [k for k in self.photos if k not in pics]:          # newest first; keep the bytes, the page asks often
                    pics[k] = quiet(self.get, self.photos[k]) or b""
                for k in [k for k in pics if k not in self.photos]:
                    del pics[k]
                self.pics = dict(pics)
            except Exception as e:  # noqa: BLE001 - station not started yet, restarting, ...
                self.st = {**self.st, "alive": False, "running": False, "link": False, "why": f"{type(e).__name__}"}
            time.sleep(ASK_S)

    pics = {}

    def frame_jpeg(self, query):
        return self.pics.get(urllib.parse.parse_qs(query).get("id", [""])[0], b"")

    def snapshot(self, since):
        return {**self.base(since, None), "st": self.st, "signals": self.signals, "counts": self.counts,
                "items": [{**i, "photo": bool(self.pics.get(i["id"]))} for i in self.items]}


def main():
    ap = argparse.ArgumentParser(description="비전 보는 화면 (읽기 전용)")
    ap.add_argument("station", choices=list(STATIONS))
    ap.add_argument("--url", help="비전 스테이션 주소")
    ap.add_argument("--port", type=int)
    a = ap.parse_args()
    url, port = STATIONS[a.station]
    w = VisionWatch(a.station, (a.url or url).rstrip("/"))
    threading.Thread(target=w.run, daemon=True).start()
    w.serve(a.port or port)
    print(f"{a.station} 보는 화면: http://127.0.0.1:{a.port or port}", flush=True)
    while True:
        time.sleep(60)


if __name__ == "__main__":
    main()
