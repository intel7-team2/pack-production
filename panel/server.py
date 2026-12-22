"""웹 패널 서버: PLC 5대 읽기 + 버튼 비트 쓰기 + 화면(HTTP).

안전 규칙 (panel/README.md):
- 쓸 수 있는 번지는 panel.toml [[cmd]] · [estop] 에 적힌 비트뿐. 그 밖의 쓰기 요청은 거부한다 (워드 쓰기 없음).
- 버튼 하나는 '켜고 → 받았는지 보고 → 반드시 끔'. 끄기에 실패하면 끌 때까지 다시 쓴다.
- 그 PLC가 연결 안 됨이면 버튼 잠금. need 조건이 안 맞으면 잠금 + 까닭.
- 같은 버튼은 끝나기 전에 다시 받지 않는다. 비상정지(M300)가 켜진 PLC는 알람 리셋만 받는다.
- 긴급 정지([estop])는 조건을 따지지 않고 바로 보낸다. 소프트웨어 정지라 현장 비상정지 버튼을 대신하지 않는다.
- 누른 버튼은 logs/panel-YYYYMMDD.jsonl 에 남긴다.
- HTTP는 기본 127.0.0.1 (패널 PC 안에서만).
"""
from __future__ import annotations

import hashlib
import json
import logging
import socket
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from bridge.core import Link, Priority
from bridge.devices import Device
from bridge.drivers import DriverError
from bridge.drivers.mc import McDriver
from bridge.line import Line

from . import __version__
from .shots import Shots
from .stations import Stations

log = logging.getLogger("panel")

ROBOT_ACK_S = 3.0     # 로봇이 버튼을 받아 끄기를 기다리는 시간 (로봇은 0.5초 뒤 끈다: ROBOT/common.py BTN_CLEAR_S)
WRITE_WAIT_S = 2.0    # 쓰기 한 번이 PLC에 닿기를 기다리는 시간
OFF_RETRY = 20        # 끄기 실패 때 다시 쓰는 횟수 (0.25초 간격)


def merge_config(hub: dict, panel: dict, fake_base: int | None = None) -> dict:
    """허브 설정의 PLC · 태그 + 패널 태그로 Line 설정을 만든다. 포트는 패널 전용으로 바꾼다."""
    ports = panel.get("ports", {})
    plcs = []
    for i, p in enumerate(hub["plc"]):
        q = {k: v for k, v in p.items()}
        q["port"] = int(ports.get(p["name"], 5030))
        if fake_base is not None:
            q.update(host="127.0.0.1", port=fake_base + i)
        plcs.append(q)
    tags = [dict(t) for t in hub.get("tag", [])]
    have = {(t["plc"], t["name"]) for t in tags}
    for t in panel.get("tag", []):
        if (t["plc"], t["name"]) in have:
            raise ValueError(f"panel tag {t['plc']}.{t['name']} 이름이 허브 태그와 겹침")
        tags.append(dict(t))      # 허브가 같은 번지를 다른 이름으로 읽어도 둘 다 둔다 (읽기는 한 번)
    defaults = dict(hub.get("defaults", {}))
    defaults["scan_ms"] = int(panel.get("panel", {}).get("scan_ms", 150))
    defaults["read_only"] = False
    return {"line": hub.get("line", "PACK"), "defaults": defaults, "plc": plcs, "tag": tags}


class PanelDriver(McDriver):
    """연결이 안 될 때 까닭을 가린다 (30초에 한 번). 윈도우는 '거절'을 2초 넘게 다시 해 보고 알려 주므로 기본 2초로는 늘 '시간 초과'로만 보인다.
    [port closed] PLC가 바로 거절 = 전원 · 랜선은 정상, 오픈 설정에 이 포트가 없음   [no answer] 대답이 없음 = 전원 · 랜선"""
    PROBE_S = 3.5

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._why, self._probe_at = "", 0.0

    def _c(self):
        try:
            return super()._c()
        except DriverError as e:
            if time.time() >= self._probe_at:
                self._probe_at = time.time() + 30
                try:
                    socket.create_connection((self.host, self.port), timeout=self.PROBE_S).close()
                    self._why = ""
                except ConnectionRefusedError:
                    self._why = "[port closed]"
                except OSError:
                    self._why = "[no answer]"
            raise DriverError(f"{e} {self._why}".strip()) from e


def panel_driver(pc: dict):
    """패널은 쓴다 (허브 make_driver는 쓰기를 거부하므로 따로). 무엇을 쓸지는 Panel이 허용 목록으로 막는다."""
    return PanelDriver(pc["host"], int(pc["port"]), float(pc.get("timeout_s", 2.0)), read_only=False)


class Panel:
    def __init__(self, hub_cfg: dict, panel_cfg: dict, root: Path, fake_base: int | None = None):
        self.root = root
        self.pcfg = panel_cfg
        self.cfg = merge_config(hub_cfg, panel_cfg, fake_base)
        self.line = Line(self.cfg, panel_driver)
        self.cmds = {c["id"]: c for c in panel_cfg.get("cmd", [])}
        self.alarms = panel_cfg.get("alarm", [])
        self.allowed = {(c["plc"], str(Device.parse(c["device"]))) for c in self.cmds.values()}
        for c in self.cmds.values():
            if not Device.parse(c["device"]).is_bit:
                raise ValueError(f"cmd {c['id']}: 비트만 쓴다 ({c['device']})")
            if c["plc"] not in self.line.plcs:
                raise ValueError(f"cmd {c['id']}: plc {c['plc']!r} 없음")
            for n in c.get("need", []):
                self.line.resolve(n.lstrip("!"))
        for a in self.alarms:
            self.line.resolve(a["tag"])
            if a.get("code"):
                self.line.resolve(a["code"])
        self.busy: dict[str, dict] = {}       # 지금 처리 중인 버튼
        self.last: dict[str, dict] = {}       # 버튼마다 마지막 결과
        self.lock = threading.Lock()
        self.log_dir = root / panel_cfg.get("panel", {}).get("log_dir", "panel/logs")
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.stations = Stations(panel_cfg, [p.get("host", "") for p in hub_cfg.get("plc", [])])   # 가짜 PLC여도 훑는 곳은 실제 라인 망
        self.shots = Shots(self.val_live, self.stations, self.log_dir)
        # 긴급 정지: 켰다 끄는 곳(벨트) · 켜 두는 곳(R3 로봇). 버튼과 같은 쓰기 목록 방어선을 지난다
        es = panel_cfg.get("estop", {})
        self.es_send, self.es_clear, self.es_hold, self.es_block = es.get("send", []), es.get("clear", []), es.get("hold", []), set(es.get("block", []))
        self.es_all = self.es_send + self.es_clear + self.es_hold
        self.zero_only = {(x["plc"], str(Device.parse(x["device"]))) for x in self.es_clear}       # 끄기만 하는 비트 (운전 비트)
        if self.zero_only & self.allowed:
            raise ValueError("estop.clear 번지가 버튼 번지와 겹침")
        for x in self.es_all:
            if not Device.parse(x["device"]).is_bit or x["plc"] not in self.line.plcs:
                raise ValueError(f"estop: {x}")
            self.line.resolve(x["run"])
            self.allowed.add((x["plc"], str(Device.parse(x["device"]))))
        self.es_at = 0.0                       # 마지막으로 누른 때 (0 = 풀림)
        self.es_busy: set[str] = set()
        self.es_guard = False
        self.es_start = es.get("start", [])
        # 구간 정지 ↔ 재개
        self.zones = panel_cfg.get("zone", {})
        for z in self.zones.values():
            for k in ("run", "error", "paused", "step"):
                if z.get(k):
                    self.line.resolve(z[k])
            for k in ("stop", "start", "resume"):
                if z.get(k) and z[k] not in self.cmds:
                    raise ValueError(f"zone: 버튼 {z[k]} 없음")
        self.z_end: dict[str, float] = {}      # 멈추는 중인 구간 → 안전한 상태가 이어지기 시작한 때 (0 = 아직)
        self.cancel: set[str] = set()

    # ---- 읽기 ---------------------------------------------------------------------------------------
    def online(self, plc: str) -> bool:
        return self.line.plcs[plc].engine.snapshot.link is Link.ONLINE

    def val(self, q: str):
        try:
            return self.line.value(q)
        except KeyError:
            return None

    def val_live(self, q: str):
        """val 과 같지만 그 PLC 연결이 없으면 None (끊기기 전 값을 지금 값으로 보지 않게)"""
        return self.val(q) if self.online(q.split(".", 1)[0]) else None

    # ---- 긴급 정지 ----------------------------------------------------------------------------------
    # 소프트웨어 정지다. 네트워크 · 서버 · PLC가 살아 있어야 듣는다. 현장의 비상정지 버튼을 대신하지 않는다.
    def estop_on(self) -> bool:
        return bool(self.es_at) or any(self.val_live(x["state"]) for x in self.es_hold)

    def estop(self, by: str) -> dict:
        """세울 수 있는 곳을 모두 세운다. 조건 · 권한을 따지지 않고 바로 보내고, 멈췄다고 읽힐 때까지 세 번 보낸다."""
        self.es_at = time.time()
        with self.lock:
            self._st = None
            new = [x for x in self.es_all if f"{x['plc']} {x['device']}" not in self.es_busy]
            self.es_busy |= {f"{x['plc']} {x['device']}" for x in new}
        for x in new:
            threading.Thread(target=self._estop_one, args=(x, by), name="estop", daemon=True).start()
        if not self.es_guard:
            self.es_guard = True
            threading.Thread(target=self._estop_watch, name="estop-watch", daemon=True).start()
        return {"ok": True, "msg": "긴급 정지 보냄"}

    def _estop_watch(self) -> None:
        """풀 때까지 지켜본다. 벨트가 다시 돌면 또 세운다 (예: R2 PLC가 끊겨 못 세웠으면 팩이 넘어오는 순간 .120 래더가 M101 을 다시 켠다)."""
        try:
            while self.es_at:
                time.sleep(0.2)
                for x in self.es_send + self.es_clear:
                    k = f"{x['plc']} {x['device']}"
                    if self.es_at and self.val_live(x["run"]) and time.time() - self.es_at > 1.0:
                        with self.lock:
                            if k in self.es_busy:
                                continue
                            self.es_busy.add(k)
                        self._estop_one(x, "다시 돌아서")
        finally:
            self.es_guard = False

    def _estop_one(self, x: dict, by: str) -> None:
        res, msg, t0 = "failed", "", time.time()
        row = {"id": "estop", "plc": x["plc"], "device": x["device"], "label": f"긴급 정지 · {x['name']}"}
        try:
            for _ in range(3):
                if not self.es_at:                # 그사이 풀었음: 재개를 막지 않는다
                    msg = "풀어서 그만둠"
                    break
                err = self._write(x["plc"], x["device"], 0 if x in self.es_clear else 1)
                if err:
                    msg = f"쓰기 실패: {err}"
                    continue
                time.sleep(0.5)
                if x in self.es_send:
                    self._off(row)
                run = self.val_live(x["run"])
                res, msg = ("done", "멈춤") if run == 0 else ("sent", "보냈지만 아직 도는 중")
                if run == 0:
                    break
        except Exception as e:  # noqa: BLE001
            msg = f"오류: {e}"
        finally:
            with self.lock:
                self.es_busy.discard(f"{x['plc']} {x['device']}")
                self._st = None
            self._record(row, res, f"{msg} ({(time.time() - t0) * 1000:.0f} ms)", by)

    def estop_release(self, by: str) -> dict:
        """켜 둔 비트를 끄고 잠금을 푼다. 라인은 저절로 다시 돌지 않는다 (시작 · 재개는 사람이 따로 누름)."""
        bad = []
        was, self.es_at = self.es_at, 0.0                  # 먼저 지켜보기를 멈춘다 (안 그러면 다시 켜는 것을 또 끈다)
        for x in self.es_hold:
            if self.val_live(x["state"]) is None:
                bad.append(x["name"])
                continue
            row = {"id": "estop_off", "plc": x["plc"], "device": x["device"], "label": f"긴급 정지 풀기 · {x['name']}"}
            ok = self._off(row)
            self._record(row, "done" if ok else "failed", "풀음" if ok else "끄기 실패 — PLC 확인", by)
            if not ok:
                bad.append(x["name"])
        with self.lock:
            self._st = None
        if bad:
            self.es_at = was or time.time()
            return {"ok": False, "msg": f"{' · '.join(bad)} 못 풀음"}
        end = time.time() + 2.0                             # 보내던 정지 신호가 다 꺼진 뒤에 답한다
        while time.time() < end and (self.es_busy or any(self.val_live(x["state"]) for x in self.es_hold)):    # 꺼진 것이 읽힐 때까지
            time.sleep(0.05)
        with self.lock:
            self._st = None
        return {"ok": True, "msg": "풀음"}

    def estop_state(self) -> dict:
        on, rows = self.estop_on(), []
        for x in self.es_send + self.es_clear:
            run = self.val_live(x["run"])
            st = "off" if run is None else "run" if run else "stop"
            for h in self.es_hold:
                if on and h["plc"] == x["plc"] and st == "stop" and (self.val_live(h["run"]) or not self.val_live(h["state"])):
                    st = "run"                                  # 벨트는 섰지만 로봇이 아직 (R3)
            todo = self.todo(x["plc"]) if st == "stop" else ""
            rows.append({"k": x["plc"], "name": x["name"], "st": st, "todo": todo, "wait": todo.startswith("로봇이")})
        return {"on": on, "rows": rows}

    def todo(self, plc: str) -> str:
        """멈춘 구간을 다시 돌리기 전에 사람이 할 일. 없으면 "" (PLC에서 읽은 값으로만)"""
        v = self.val_live
        if plc == "r1":
            if v("r1.robot_busy"):
                return "로봇이 하던 동작을 끝내는 중"
            if v("r1.housing") and not v("r1.stopper_hold"):
                return "하우징 빼기 · 돌기 시작하면 다시 올리기"
        if plc == "v1" and v("v1.alarm"):
            return "알람 리셋"
        if plc == "r2":
            if v("r2.robot_busy"):
                return "로봇이 하던 동작을 끝내는 중"
            if v("r2.step") in (2, 3) and not v("r2.robot_error"):
                return "팩 빼고 R2 판넬 정지 버튼"
            if v("r2.alarm"):
                return "알람 리셋"
        if plc == "vt":
            if v("vt.p_rear") or v("vt.p_stop") or v("vt.p_in") or v("vt.handed"):
                return "팩 빼고 전압 판넬 정지 → 시작"
            if v("vt.estop"):
                return "전압 판넬 시작 버튼"
        return ""

    def restart(self, by: str) -> dict:
        """'전체 다시 돌리기' 한 번: 할 일이 남았으면 안 하고, 없으면 긴급 정지를 풀고 → 시작 → R3 가 하던 중에 섰으면 재개."""
        left = [f"{r['name']}: {r['todo']}" for r in self.estop_state()["rows"] if r["todo"]]
        if left:
            return {"ok": False, "msg": " / ".join(left)}
        if self.estop_on():
            r = self.estop_release(by)
            if not r["ok"]:
                return r
        bad = []
        for cid in self.es_start:
            if self.val_live(self.cmds[cid]["plc"] + ".running"):
                continue
            r = self.press(cid, by)
            if not r["ok"]:
                bad.append(r["msg"])
        if self.val_live("main.robot_error"):
            r = self.press("r3Resume", by)
            if not r["ok"]:
                bad.append(r["msg"])
        return {"ok": len(bad) < len(self.es_start), "msg": " / ".join(bad) or "보냄"}

    # ---- 구간 정지 ↔ 재개 ----------------------------------------------------------------------------
    def zone_state(self, k: str) -> dict:
        """run 도는 중 · end 하던 팩 끝나면 멈춤 · stop 멈춤 · error 로봇 에러로 멈춤 · off 연결 안 됨"""
        z = self.zones[k]
        err = self.val_live(z["error"])
        if err is None:
            return {"st": "off"}
        if k in self.z_end or (z.get("paused") and z["stop"] in self.busy):
            return {"st": "end"}
        if err:
            return {"st": "error"}
        idle = self.val_live(z["paused"]) == 3 if z.get("paused") else not self.val_live(z["run"])
        return {"st": "stop" if idle else "run"}

    def zone_do(self, k: str, act: str, by: str) -> dict:
        z = self.zones.get(k)
        if not z:
            return {"ok": False, "msg": "없는 구간"}
        st = self.zone_state(k)["st"]
        if st == "off":
            return {"ok": False, "msg": "PLC 연결 안 됨"}
        if act == "stop":
            if st != "run":
                return {"ok": False, "msg": "이미 멈춤"}
            if z.get("paused"):
                return self.press(z["stop"], by)            # 로봇 프로그램이 사이클 끝에 읽는다
            with self.lock:
                self.z_end[k] = 0.0
                self._st = None
            threading.Thread(target=self._zone_stop, args=(k, by), name=f"zone-{k}", daemon=True).start()
            return {"ok": True, "msg": "하던 팩 끝나면 멈춤"}
        if act == "cancel":
            with self.lock:
                self.z_end.pop(k, None)
                self._st = None
            if z["stop"] in self.busy:
                self.cancel.add(z["stop"])
            return {"ok": True, "msg": "계속 돌림"}
        if act == "go":
            if self.estop_on():
                return {"ok": False, "msg": "긴급 정지 중"}
            out = []
            if z.get("start") and not self.val_live(z["run"]):       # 시작을 먼저: 에러를 먼저 풀면 '덮던 팩이 있음' 으로 시작이 막힌다
                out.append(self.press(z["start"], by))
            if st == "error" or z.get("paused"):
                out.append(self.press(z["resume"], by, skip_need=st == "stop"))      # 공정 정지를 푸는 것은 수동 권한이 없어도 됨 (r3_gripper.permitted)
            bad = [r["msg"] for r in out if not r["ok"]]
            return {"ok": bool(out) and not bad, "msg": " / ".join(bad) or "보냄"}
        return {"ok": False, "msg": "없는 동작"}

    def _zone_stop(self, k: str, by: str) -> None:
        z = self.zones[k]
        while k in self.z_end:
            vals = [self.val_live(q) for q in z["idle"]]
            safe = all(v == 0 for v in vals) and (not z.get("step") or self.val_live(z["step"]) in z["steps_ok"])
            now = time.time()
            if None in vals or not self.val_live(z["run"]) or self.es_at:       # 끊김 · 이미 멈춤 · 긴급 정지 → 그만 기다림
                break
            with self.lock:
                if k not in self.z_end:
                    return
                since = self.z_end[k] = (self.z_end[k] or now) if safe else 0.0
            if safe and now - since >= z.get("quiet_s", 0):
                self.press(z["stop"], by)
                end = time.time() + 2
                while self.val_live(z["run"]) and time.time() < end:
                    time.sleep(0.05)
                break
            time.sleep(0.05)
        with self.lock:
            self.z_end.pop(k, None)
            self._st = None

    def check(self, cid: str, skip_need: bool = False) -> str | None:
        """버튼을 지금 누를 수 있으면 None, 아니면 까닭."""
        c = self.cmds[cid]
        if cid in self.es_block and self.estop_on():
            return "긴급 정지 중 · 먼저 풀기"
        if not self.online(c["plc"]):
            return f"{self.line.plcs[c['plc']].label} PLC 연결 안 됨"
        if cid in self.busy:
            return "처리 중"
        est = f"{c['plc']}.estop"
        if self.line.has(est) and self.val(est) and c["device"] != "M141":
            return "비상정지 중 · 알람 리셋만 됨"
        if cid == "r2Start" and self.val_live("r2.step") in (2, 3) and not self.val_live("r2.running") and not self.val_live("r2.robot_error"):
            return "뚜껑 덮던 팩이 있음 · 팩 빼고 R2 판넬 정지 버튼"      # 그냥 켜면 같은 팩에 뚜껑을 또 덮는다
        why = c.get("why", {})
        for n in [] if skip_need else c.get("need", []):
            v = self.val(n.lstrip("!"))
            if v is None:
                return f"{n.lstrip('!')} 값 모름"
            if bool(v) == n.startswith("!"):
                return why.get(n, f"조건 {n} 안 맞음")
        return None

    def state(self) -> dict:
        """화면 여러 대가 같은 0.1초 안에 물으면 한 번만 만든다 (PLC 읽기는 150 ms마다라 더 자주 만들 까닭 없음)."""
        now = time.time()
        with self.lock:
            hit = getattr(self, "_st", None)
            if hit and now - hit[0] < 0.1:
                return dict(hit[1])
        st = self._state()
        with self.lock:
            self._st = (now, st)
        return dict(st)

    def _state(self) -> dict:
        v = {}
        for name, p in self.line.plcs.items():
            snap = p.engine.snapshot
            on = snap.link is Link.ONLINE
            for t in p.engine.tags:
                x = snap.value(t) if on else None
                v[f"{name}.{t.name}"] = (1 if x else 0) if isinstance(x, bool) else x
        al = []
        for a in self.alarms:
            if self.val(a["tag"]):
                x = {"tag": a["tag"], "text": a["text"], "lv": a.get("level", "a"), "page": a.get("page", "01"), "fix": a.get("fix", [])}
                if a.get("code"):
                    code = self.val(a["code"])
                    x["code"] = code
                    x["why"] = a.get("codes", {}).get(str(code), "")
                al.append(x)
        with self.lock:
            cmds = {}
            for cid in self.cmds:
                why = self.check(cid)
                cmds[cid] = {"ok": why is None, "why": why, "busy": self.busy.get(cid, {}).get("st"), "last": self.last.get(cid)}
        return {"t": time.time(), "ver": __version__, "plc": self.line.status(), "v": v, "alarms": al, "cmds": cmds, "st": self.stations.status(),
                "shots": self.shots.status(), "estop": self.estop_state(),
                "zones": {k: self.zone_state(k) for k in self.zones}}

    # ---- 쓰기 ---------------------------------------------------------------------------------------
    def _write(self, plc: str, dev: str, val: int) -> str | None:
        if (plc, str(Device.parse(dev))) not in self.allowed:          # 마지막 방어선: 목록 밖 번지는 절대 안 씀
            raise PermissionError(f"{plc} {dev} 는 쓰기 목록에 없음")
        if val and (plc, str(Device.parse(dev))) in self.zero_only:     # 운전 비트는 끄기만. 화면이 라인을 돌리는 일은 없다
            raise PermissionError(f"{plc} {dev} 는 끄기만 됨")
        req = self.line.plcs[plc].engine.write(dev, [val], Priority.COMMAND, source="panel")
        if not req.done.wait(WRITE_WAIT_S):
            return "PLC 응답 없음"
        return req.error

    def _bit(self, plc: str, dev: str):
        snap = self.line.plcs[plc].engine.snapshot
        if snap.link is not Link.ONLINE:
            return None
        return snap.raw.get(Device.parse(dev))

    def _off(self, c: dict) -> bool:
        for _ in range(OFF_RETRY):
            try:
                if self._write(c["plc"], c["device"], 0) is None:
                    return True
            except Exception as e:  # noqa: BLE001 — 끄기는 끝까지 시도
                log.warning("끄기 실패 %s: %s", c["id"], e)
            time.sleep(0.25)
        log.error("버튼 %s(%s %s)를 끄지 못함 — PLC에서 확인", c["id"], c["plc"], c["device"])
        return False

    def press(self, cid: str, by: str = "panel", skip_need: bool = False) -> dict:
        if cid not in self.cmds:
            return {"ok": False, "msg": "없는 버튼"}
        c = self.cmds[cid]
        with self.lock:
            why = self.check(cid, skip_need)
            if why:
                self._record(c, "blocked", why, by)
                return {"ok": False, "msg": why}
            self.busy[cid] = {"st": "sent", "t": time.time()}
            self._st = None
        threading.Thread(target=self._run, args=(c, by), name=f"cmd-{cid}", daemon=True).start()
        return {"ok": True, "msg": "보냄"}

    def _run(self, c: dict, by: str) -> None:
        cid, res, msg = c["id"], "failed", ""
        try:
            eng = self.line.plcs[c["plc"]].engine
            err = self._write(c["plc"], c["device"], 1)
            if err:
                msg = f"쓰기 실패: {err}"
                return
            rev = eng.snapshot.revision          # 쓴 뒤의 읽기부터 본다 (쓰기 전에 읽은 0을 '받음'으로 보지 않게)
            with self.lock:
                self.busy[cid]["st"] = "run"
            if c.get("kind") == "robot":
                end = time.time() + float(c.get("ack_s", ROBOT_ACK_S))
                while time.time() < end:
                    if cid in self.cancel or (self.es_at and c.get("ack_s")):
                        res, msg = "done", "취소"
                        return
                    snap = eng.wait_for(rev, 0.3)
                    if snap.revision <= rev:
                        continue
                    rev = snap.revision
                    if self._bit(c["plc"], c["device"]) == 0:
                        res, msg = "done", "받음"
                        return
                msg = "로봇이 안 받음 (로봇 프로그램 · 수동 권한 확인)"
            else:
                time.sleep(int(c.get("pulse_ms", 500)) / 1000)
                res, msg = "done", "보냄"
        except Exception as e:  # noqa: BLE001
            msg = f"오류: {e}"
        finally:
            off = self._off(c)
            if not off:
                res, msg = "failed", "끄기 실패 — PLC 확인"
            with self.lock:
                self.busy.pop(cid, None)
                self.cancel.discard(cid)
                self.last[cid] = {"res": res, "msg": msg, "t": time.time()}
                self._st = None
            self._record(c, res, msg, by)

    def _record(self, c: dict, res: str, msg: str, by: str) -> None:
        row = {"t": datetime.now().isoformat(timespec="milliseconds"), "id": c["id"], "plc": c["plc"], "device": c["device"],
               "label": c.get("label", ""), "res": res, "msg": msg, "by": by}
        log.info("버튼 %s %s %s: %s %s", c["id"], c["plc"], c["device"], res, msg)
        try:
            with open(self.log_dir / f"panel-{datetime.now():%Y%m%d}.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        except OSError as e:          # 기록 실패는 버튼 동작을 막지 않는다
            log.warning("기록 실패: %s", e)

    # ---- 시작 · 끝 ------------------------------------------------------------------------------------
    def start(self) -> None:
        self.line.start()
        self.stations.start()
        self.shots.start()

    def stop(self) -> None:
        for cid in list(self.busy):       # 끝나는 중에 켜져 있던 버튼은 끈다
            self._off(self.cmds[cid])
        self.shots.stop()
        self.stations.stop()
        self.line.stop()


LOCAL = ("127.0.0.1", "::1", "::ffff:127.0.0.1")


class Screens:
    """다른 패널(화면만)의 목록. 같은 라인 망이면 화면은 볼 수 있고, 버튼은 메인 패널에서 '허용'한 패널만 누른다.
    허용한 목록은 exe 옆 screens.json 에 남는다 (껐다 켜도 그대로)."""

    def __init__(self, path: Path, prefixes: list[str]):
        self.path, self.prefixes = path, prefixes
        self.lock = threading.Lock()
        self.seen: dict[str, float] = {}           # IP → 마지막으로 값(/api/state)을 물은 때
        self.info: dict[str, dict] = {}            # IP → 화면이 스스로 보고한 것 (쪽 · 켠 시간 · JS 힙 · 노드 수 · 기기 메모리)
        self.logged: dict[str, float] = {}         # IP → 마지막으로 파일에 적은 때 (1분에 한 줄)
        self.os: dict[str, dict] = {}              # IP → 패널 윈도우가 잰 메모리 (전체 · 남은 · 브라우저가 쓰는)
        self.log_dir: Path | None = None
        try:
            self.ok = set(json.loads(path.read_text(encoding="utf-8")).get("ok", []))
        except Exception:  # noqa: BLE001 — 없으면 빈 목록
            self.ok = set()

    def on_net(self, ip: str) -> bool:
        return ip in LOCAL or any(ip.startswith(p) for p in self.prefixes)

    def poll(self, ip: str) -> None:
        with self.lock:
            self.seen[ip] = time.time()

    def ago(self, ip: str) -> float | None:
        t = self.seen.get(ip)
        return round(time.time() - t, 1) if t else None

    def allowed(self, ip: str) -> bool:
        return ip in LOCAL or ip in self.ok

    def report(self, ip: str, d: dict) -> None:
        """화면의 자기 보고. 'bye'면 스스로 닫은 것(멈춤으로 치지 않음). 'ui'는 누름 기록(짧게 뗌 · 거절)."""
        now = time.time()
        if d.get("bye"):
            with self.lock:
                self.seen.pop(ip, None)
                self.info.pop(ip, None)
            return
        keep = {k: d[k] for k in ("page", "up_s", "heap_mb", "limit_mb", "nodes", "mem_gb", "cores", "ua", "w", "h", "loads", "ui", "key", "why",
                                  "os", "ram_mb", "free_mb", "commit_mb", "commit_free_mb", "br_mb", "br_n", "note")
                if k in d and isinstance(d[k], (int, float, str)) and len(str(d[k])) <= 300}
        if "ui" in keep:                                   # 누름 기록: 바로 적음
            self._log("ui", {"t": datetime.now().isoformat(timespec="seconds"), "ip": ip, **keep})
            return
        if "os" in keep:                                   # 패널의 지킴이(watch.js)가 윈도우에서 읽은 메모리 · 다시 연 기록
            with self.lock:
                self.os[ip] = {**keep, "t": now}
            self._log("screens", {"t": datetime.now().isoformat(timespec="seconds"), "ip": ip, **keep})
            return
        with self.lock:
            self.info[ip] = {**keep, "t": now}
            due = now - self.logged.get(ip, 0) >= 55
            if due:
                self.logged[ip] = now
        if due:
            self._log("screens", {"t": datetime.now().isoformat(timespec="seconds"), "ip": ip, **keep})

    def _log(self, name: str, row: dict) -> None:
        if not self.log_dir:
            return
        try:
            with open(self.log_dir / f"{name}-{datetime.now():%Y%m%d}.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        except OSError:                                    # 기록 실패는 화면을 막지 않는다
            pass

    def set(self, ip: str, ok: bool) -> None:
        with self.lock:
            (self.ok.add if ok else self.ok.discard)(ip)
            self.path.write_text(json.dumps({"ok": sorted(self.ok)}, ensure_ascii=False), encoding="utf-8")
        logging.getLogger("panel").warning("화면 %s 버튼 %s", ip, "허용" if ok else "막음")

    def view(self) -> dict:
        now = time.time()
        with self.lock:
            live = {ip for ip, t in self.seen.items() if ip not in LOCAL and now - t < 30}
            # 멈춘 패널: 15분 안에 보이던 화면이 20초 넘게 안 물음 (메모리 부족 · 멈춤). 스스로 닫은 화면(bye)은 빠짐
            lost = sorted(ip for ip, t in self.seen.items() if ip not in LOCAL and 20 < now - t < 900)
            panels = [{"ip": ip, "ago": round(now - self.seen.get(ip, 0), 1), **{k: v for k, v in i.items() if k in ("page", "up_s", "heap_mb", "nodes", "mem_gb")},
                       **{k: v for k, v in self.os.get(ip, {}).items() if k in ("ram_mb", "free_mb", "commit_free_mb", "br_mb", "br_n")}}
                      for ip, i in sorted(self.info.items()) if ip in self.seen]
            return {"pending": sorted(live - self.ok), "ok": sorted(self.ok), "live": sorted(live), "lost": lost, "panels": panels}


class Http(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, panel: Panel, static: Path, host: str, port: int, screens: Screens | None = None):
        self.panel, self.static = panel, static
        self.screens = screens or Screens(Path("screens.json"), [])
        self.quit = threading.Event()      # 화면의 '종료' 버튼 → __main__ 이 서버 · 화면을 닫는다
        self.last_poll = 0.0                # 화면이 마지막으로 /api/state 를 물은 때 (화면 지킴이)
        super().__init__((host, port), Handler)


class Handler(BaseHTTPRequestHandler):
    server: Http
    protocol_version = "HTTP/1.1"     # 연결을 다시 씀 (모든 응답에 Content-Length)
    timeout = 60                      # 쉬는 연결은 1분 뒤 닫음
    TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
             ".png": "image/png", ".webp": "image/webp", ".json": "application/json", ".svg": "image/svg+xml", ".woff2": "font/woff2"}

    def log_message(self, fmt, *args):  # 요청마다 찍지 않는다
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def _ip(self) -> str:
        return self.client_address[0]

    def do_GET(self):
        ip, sc = self._ip(), self.server.screens
        if not sc.on_net(ip):                               # 라인 망 밖은 아무것도 안 줌
            return self._send(403, b"forbidden", "text/plain")
        path = self.path.split("?")[0].split("#")[0]
        if path == "/api/state":
            sc.poll(ip)
            if ip in LOCAL:
                self.server.last_poll = time.time()         # 화면 지킴이는 메인 패널 자기 화면만 본다
            st = self.server.panel.state()
            st["me"] = {"local": ip in LOCAL, "ok": sc.allowed(ip), "ip": ip}
            if ip in LOCAL:
                st["screens"] = sc.view()
            # 표시: 화면에 영향 주는 값만 (시각 · 읽기 통계 · 패널 보고 숫자는 뺌). 같으면 {"same": 1} 만 보냄
            scr = st.get("screens") or {}
            core = [st["v"], st["alarms"], st["cmds"], st["st"], st["shots"], st["estop"], st["zones"], st["me"], [(p["name"], p["link"], "[port closed]" in str(p.get("error")), "[no answer]" in str(p.get("error"))) for p in st["plc"]],
                    scr.get("pending"), scr.get("lost"), scr.get("ok")]
            sig = hashlib.md5(json.dumps(core, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:12]
            if "sig=" + sig in self.path:
                return self._send(200, b'{"same":1}', "application/json")
            st["sig"] = sig
            return self._json(st)
        if path == "/api/robots":                           # 로봇 위치 한 번에 (전에는 화면이 로봇마다 따로 물음)
            stn, out = self.server.panel.stations, {}
            for n, r in (stn.status().get("robots") or {}).items():
                got = stn.get(n, "robot.json") if r.get("ok") else None
                try:
                    d = json.loads(got[0]) if got else None
                except ValueError:
                    d = None
                if d:
                    rb = d.get("robot") or {}
                    out[n] = {"q": rb.get("q"), "p": rb.get("p"), "do0": rb.get("do0"), "do1": rb.get("do1"), "grip": d.get("grip")}
            return self._json(out)
        if path == "/api/hello":                            # 화면만 패널이 메인 패널을 찾을 때
            return self._json({"main": True, "ver": __version__})
        if path == "/api/seen":                             # 화면만 패널: 내 화면이 마지막으로 값을 물은 뒤 몇 초
            return self._json({"ago": sc.ago(ip)})
        if path.startswith("/api/shot/") and path.endswith(".jpg"):        # 판정 순간의 사진 (shots.py). 네 화면이 같은 것을 받는다
            got = self.server.panel.shots.picture(path[10:-4])
            return self._send(200, *got) if got else self._send(404, b"no picture", "text/plain")
        if path.startswith("/api/station/"):            # 스테이션 중계에서 받은 사진 · 로봇 위치 (읽기만)
            parts = path.split("/")
            got = self.server.panel.stations.get(parts[3], parts[4]) if len(parts) == 5 else None
            return self._send(200, *got) if got else self._send(404, b"no data", "text/plain")
        if path == "/api/config":
            p = self.server.panel
            return self._json({"cmds": {k: {x: c.get(x) for x in ("label", "page", "plc", "device", "kind", "hold")} for k, c in p.cmds.items()},
                               "ver": __version__})
        rel = "index.html" if path in ("/", "") else path.lstrip("/")
        f = (self.server.static / rel).resolve()
        if self.server.static.resolve() not in f.parents and f != self.server.static.resolve() or not f.is_file():
            return self._send(404, b"not found", "text/plain")
        stt = f.stat()
        tag = f'"{stt.st_mtime_ns:x}-{stt.st_size:x}"'
        if self.headers.get("If-None-Match") == tag:
            self.send_response(304)
            self.send_header("ETag", tag)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body = f.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", self.TYPES.get(f.suffix, "application/octet-stream"))
        self.send_header("Cache-Control", "no-cache")      # 쓰기 전에 매번 바뀌었는지 물음
        self.send_header("ETag", tag)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        path = self.path.split("?")[0]
        ip, sc = self._ip(), self.server.screens
        if not sc.on_net(ip):
            return self._json({"ok": False, "msg": "거부"}, 403)
        try:
            ln = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            ln = 0
        if ln > 4096:
            self.close_connection = True
            return self._json({"ok": False, "msg": "너무 큼"}, 413)
        body = self.rfile.read(ln) if ln else b""
        if not (path.startswith("/api/cmd/") or path in ("/api/quit", "/api/client", "/api/estop", "/api/estop/off", "/api/restart") or path.startswith("/api/zone/") or path.startswith("/api/screens/")):
            return self._json({"ok": False, "msg": "없는 주소"}, 404)
        if self.headers.get("X-Panel") != "1":           # 다른 사이트가 몰래 보내는 요청 막기 (브라우저는 이 헤더를 못 붙임)
            return self._json({"ok": False, "msg": "거부"}, 403)
        if path == "/api/client":                        # 화면의 자기 보고 (메모리 · 켠 시간 · 누름 기록). PLC와 무관
            try:
                d = json.loads(body or b"{}")
            except ValueError:
                d = {}
            if isinstance(d, dict):
                sc.report(ip, d)
            return self._json({"ok": True})
        if path.startswith("/api/screens/"):             # /api/screens/allow/<ip> · /deny/<ip> : 메인 패널 화면에서만
            parts = path.split("/")
            if ip not in LOCAL or len(parts) != 5 or parts[3] not in ("allow", "deny"):
                return self._json({"ok": False, "msg": "메인 패널에서만"}, 403)
            sc.set(parts[4], parts[3] == "allow")
            return self._json({"ok": True, "msg": "허용" if parts[3] == "allow" else "막음"})
        if path == "/api/quit" and ip not in LOCAL:
            return self._json({"ok": False, "msg": "메인 패널은 여기서 못 끔"}, 403)
        if path.startswith(("/api/cmd/", "/api/estop", "/api/restart", "/api/zone/")) and not sc.allowed(ip):
            return self._json({"ok": False, "msg": "메인 패널에서 이 화면을 허용해야 버튼이 됨"})
        if path == "/api/quit":
            self._json({"ok": True, "msg": "패널 끔 (라인은 그대로)"})
            self.server.quit.set()
            return
        by = "panel" if ip in LOCAL else f"screen {ip}"
        if path == "/api/estop":
            return self._json(self.server.panel.estop(by))
        if path == "/api/estop/off":
            return self._json(self.server.panel.estop_release(by))
        if path == "/api/restart":
            return self._json(self.server.panel.restart(by))
        if path.startswith("/api/zone/"):                 # /api/zone/<r1|r2|r3>/<stop|cancel|go>
            parts = path.split("/")
            return self._json(self.server.panel.zone_do(parts[3], parts[4], by) if len(parts) == 5 else {"ok": False, "msg": "없는 주소"})
        cid = path.rsplit("/", 1)[1]
        self._json(self.server.panel.press(cid, by=by))
