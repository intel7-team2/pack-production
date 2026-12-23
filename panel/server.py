"""웹 패널 서버: PLC 5대 읽기 + 버튼 비트 쓰기 + 화면(HTTP).

안전 규칙 (panel/README.md):
- 쓸 수 있는 번지는 panel.toml [[cmd]] 의 비트와 line_ctl.py WRITE 표(번지마다 쓸 수 있는 값까지)뿐. 그 밖의 쓰기 요청은 거부한다.
- 버튼 하나는 '켜고 → 받았는지 보고 → 반드시 끔'. 끄기에 실패하면 끌 때까지 다시 쓴다.
- 그 PLC가 연결 안 됨이면 버튼 잠금. need 조건이 안 맞으면 잠금 + 까닭.
- 같은 버튼은 끝나기 전에 다시 받지 않는다. 비상정지(M300)가 켜진 PLC는 알람 리셋만 받는다.
- 긴급 정지 · 이어서 돌리기 · 처음 상태로는 line_ctl.py. 정지는 조건을 따지지 않고 바로 보낸다. 소프트웨어 정지라 현장 비상정지 버튼을 대신하지 않는다.
- 누른 버튼은 logs/panel-YYYYMMDD.jsonl 에 남긴다.
- HTTP는 기본 127.0.0.1 (패널 PC 안에서만).
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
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

from . import __version__, keep
from .alarm import Alarms
from .cells import READ as CELL_READ, Cells
from .count import READ as COUNT_READ, Count
from .keep import save
from .line_ctl import PLCS, READ, WRITE, LineCtl
from .rack import READ as RACK_READ, WRITE as RACK_WRITE, Rack
from .rework import READ as RW_READ, WRITE as RW_WRITE, Rework
from .shots import Shots
from .stations import Stations
from .volts import READ as VOLT_READ, Volts
from .watch import Watch

log = logging.getLogger("panel")

ROBOT_ACK_S = 3.0     # 로봇이 버튼을 받아 끄기를 기다리는 시간 (로봇은 0.5초 뒤 끈다: ROBOT/common.py BTN_CLEAR_S)
WRITE_WAIT_S = 2.0    # 쓰기 한 번이 PLC에 닿기를 기다리는 시간
MONO = time.monotonic # 기다리는 시간은 이것으로 잰다: 윈도우가 시각을 맞추느라 벽시계가 뛰어도 흔들리지 않는다
OFF_RETRY = 20        # 끄기 실패 때 다시 쓰는 횟수 (0.25초 간격)


def merge_config(hub: dict, panel: dict, fake_base: int | None = None) -> dict:
    """허브 설정의 PLC · 태그 + 패널 태그로 Line 설정을 만든다. 포트는 패널 전용으로 바꾼다."""
    ports = panel.get("ports", {})
    plcs = []
    for i, p in enumerate(hub["plc"]):
        q = {k: v for k, v in p.items()}
        q["port"] = int(ports.get(p["name"], 5030))
        q["max_gap"] = 128            # 실제 PLC는 읽기 한 번에 15 ~ 20 ms (12/22 라인에서 잼). 가까운 번지는 사이까지 한 번에 읽어 횟수를 줄인다
        if fake_base is not None:
            q.update(host="127.0.0.1", port=fake_base + i)
        plcs.append(q)
    tags = [dict(t) for t in hub.get("tag", [])]
    have = {(t["plc"], t["name"]) for t in tags}
    for t in panel.get("tag", []):
        if (t["plc"], t["name"]) in have:
            raise ValueError(f"panel tag {t['plc']}.{t['name']} 이름이 허브 태그와 겹침")
        tags.append(dict(t))      # 허브가 같은 번지를 다른 이름으로 읽어도 둘 다 둔다 (읽기는 한 번)
    tags += [{"plc": p, "name": "k_" + d.lower(), "device": d, **({"kind": "word"} if d[0] == "D" else {})} for p, ds in READ.items() for d in dict.fromkeys(ds + (RACK_READ + RW_READ + COUNT_READ if p == "main" else CELL_READ if p == "r1" else []))]   # line_ctl 이 보는 것 (화면에는 안 보냄)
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


class Arms:
    """로봇 PC의 긴빠이모듈(tools/station_share v4). 정지는 언제든, 나머지는 긴급 정지로 세운 로봇에만. 묻고 기다리는 일은 전부 따로 도는 스레드에서"""

    def __init__(self, stations: Stations):
        self.stations = stations
        self.seen: dict[str, tuple] = {}
        self.quick = threading.Event()             # 정지 중에는 더 자주 본다
        self._stop = threading.Event()

    def start(self) -> None:
        for n in ("R1", "R2", "R3"):
            threading.Thread(target=self._look, args=(n,), name=f"arm-{n}", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _look(self, n: str) -> None:
        while not self._stop.wait(0.25 if self.quick.is_set() else 1.0):
            try:
                got = self.stations.get(n, "robot.json")
                if got:
                    self.seen[n] = (MONO(), json.loads(got[0].decode("utf-8")))
            except Exception as e:  # noqa: BLE001
                log.debug("%s 상태 못 읽음: %s", n, e)

    def info(self, n: str) -> dict | None:
        x = self.seen.get(n)
        return x[1] if x and MONO() - x[0] < 3.5 else None

    def ask(self, n: str, act: str) -> dict:
        box = {"done": False, "ok": False, "msg": "", "t": MONO()}

        def go():
            t0 = MONO()
            ok, msg = self.stations.do(n, act)
            box.update(ok=ok, msg=msg, done=True, t=MONO())
            log.warning("로봇 %s %s: %s (%.2f초)", n, act, "됨" if ok else msg, MONO() - t0)
        threading.Thread(target=go, name=f"ask-{n}-{act}", daemon=True).start()
        return box


# 시험 창의 버튼 가운데 [[cmd]] 가 아닌 것. 라인이 서 있을 때만.
#   M10 · M11 = 래더의 시험용 비트(/M101 일 때만 듣는다). 켜 두는 비트라 TEST_S 뒤 · 라인이 돌면 · 긴급 정지면 서버가 끈다
#   R2 = 비전 2 프로그램이 M250 ~ M254 를 읽지 않는다(재개 M255 만) → 그 프로그램의 자기 버튼을 긴빠이모듈로
TEST_S = 60.0
TEST = {"r1.stUp": ("r1", "M10", 1, "스토퍼 올림"), "r1.stDn": ("r1", "M10", 0, "스토퍼 내림"),
        "vt.stUp": ("vt", "M10", 1, "스토퍼 올림"), "vt.stDn": ("vt", "M10", 0, "스토퍼 내림"),
        "vt.cyDn": ("vt", "M11", 1, "탐침 내림"), "vt.cyUp": ("vt", "M11", 0, "탐침 올림"),
        "main.stUp": ("main", "M10", 1, "스토퍼 올림"), "main.stDn": ("main", "M10", 0, "스토퍼 내림"),
        "r2.open": ("r2", "manual_open", None, "그리퍼 열기"), "r2.close": ("r2", "manual_close", None, "그리퍼 닫기"), "r2.home": ("r2", "manual_home", None, "복구 위치")}


class R3Hold:
    """팔레트를 빼는 동안 R3 를 세운다 (rack.py 가 부른다)"""

    def __init__(self, p):
        self.p = p

    def stop(self) -> None:
        self.p._r3_stop()

    def held(self) -> bool:
        return self.p.held()

    def go(self) -> None:
        self.p._r3_go("선반")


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
        # 라인 전체 정지 · 이어서 · 처음 상태로 (line_ctl.py). 시뮬레이터와 같은 코드가 여기서는 진짜 PLC · 로봇을 만진다
        es = panel_cfg.get("estop", {})
        self.es_block, self.es_start = set(es.get("block", [])), es.get("start", [])
        self.ctl_w = {(p, str(Device.parse(d))): set(v) for p, ds in WRITE.items() for d, v in ds.items()}
        for d, v in [*RACK_WRITE.items(), *RW_WRITE.items()]:
            self.ctl_w.setdefault(("main", str(Device.parse(d))), set()).update(v)
        self.arms = Arms(self.stations)
        self.ctl_lock, self.done = threading.RLock(), threading.Event()
        self.ctl = LineCtl(self, self.arms, store=self.log_dir / "line_stop.json", clock=MONO)
        self.rack = Rack(self, R3Hold(self), store=self.log_dir / "rack.json", clock=MONO)
        self.ctl.rack = self.rack
        self.volts = Volts(self._volt, self.log_dir)
        self.count = Count(self, store=self.log_dir / "count.json")
        self.rework = Rework(self, self.arms, store=self.log_dir / "rework.json", clock=MONO)
        self.cells = Cells(self, self._refeed)
        self.watch = Watch(self, self.val_live, self.arms)
        self.want_arms = self.stations.enabled and (fake_base is None or bool(self.stations.hosts))      # 가짜 PLC 로 화면만 볼 때는 로봇 PC 를 찾지 않는다
        self.alarm = Alarms(self)
        self.r3_want, self.r3_since, self.r3_put = False, 0.0, 0.0      # R3 만 잡아 두기로 했나 · 잡힌 채 이어진 때 · 마지막으로 잡은 때
        self.z_busy: dict[str, str] = {}           # 구간마다 지금 하는 일 (이어서 · 풀기 …). 두 화면이 같은 것을 겹쳐 누르지 않게
        self.all_busy = ""                         # 전체 시작 · 정지를 하는 중
        self.now_at: dict[str, float] = {}         # '바로 정지' 를 누른 때 (로봇 에러 태그마다)
        self.t_until: dict[tuple, float] = {}      # 시험 창이 켜 둔 비트 → 끌 때
        self.t_last: dict[str, dict] = {}
        # 구간 정지 ↔ 재개
        self.zones = panel_cfg.get("zone", {})
        for z in self.zones.values():
            for k in ("run", "error", "paused", "step"):
                if z.get(k):
                    self.line.resolve(z[k])
            for k in ("stop", "start", "resume"):
                if z.get(k) and z[k] not in self.cmds:
                    raise ValueError(f"zone: 버튼 {z[k]} 없음")
        self.man_t: dict[str, float] = {}          # 자동 운전이 꺼져 있기 시작한 때
        self.r1_at = 0.0                           # 화면이 R1 자동 운전을 끈 때
        self.rest_tok = None                       # '전체 정지' 를 누른 뒤 벨트를 세우려고 기다리는 중 (그사이 무엇이든 다시 돌리면 그만둔다)
        self.z_end: dict[str, float] = {}      # 멈추는 중인 구간 → 안전한 상태가 이어지기 시작한 때 (0 = 아직)
        self.z_sent: set[str] = set()          # 멈추기 신호를 이미 보낸 구간. 그 뒤에 '계속' 을 누르면 다시 켠다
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

    # ---- 라인 전체 정지 · 이어서 · 처음 상태로 ---------------------------------------------------------
    # 소프트웨어 정지다. 네트워크 · 서버 · PLC · 로봇 PC가 살아 있어야 듣는다. 현장의 비상정지 버튼을 대신하지 않는다.
    def get(self, plc: str, dev: str):
        """line_ctl 이 읽는 값 (연결이 없으면 None)"""
        return self._bit(plc, dev)

    def put(self, plc: str, dev: str, vals: list) -> bool:
        """line_ctl 이 쓰는 값. 표에 없는 번지 · 값이면 쓰지 않는다. 기다리지 않는다 (한 PLC가 끊겨도 나머지를 세운다)"""
        d = Device.parse(dev)
        for i, v in enumerate(vals):
            if v not in self.ctl_w.get((plc, str(d.offset(i))), ()):
                raise PermissionError(f"{plc} {d.offset(i)} = {v} 는 쓰기 목록에 없음")
        if not self.online(plc):
            return False
        self.line.plcs[plc].engine.write(dev, vals, Priority.SAFETY, source="line")     # SAFETY = 다음 읽기를 기다리지 않고 바로
        return True

    def _volt(self):
        """전압 네 값을 한 번에 읽은 것에서 (따로따로 물으면 그 사이에 새로 읽은 값이 섞인다)"""
        s = self.line.plcs["vt"].engine.snapshot
        return [s.raw.get(Device.parse(d)) for d in VOLT_READ] if s.link is Link.ONLINE else None

    def _tick(self) -> None:
        was, n = "", 0
        while not self.done.wait(0.04):
            try:
                self.volts.step()
                self.count.step()
                self.watch.step()
                with self.ctl_lock:
                    self.ctl.step()
                    self._test_tick()
                    self.rack.step(self.ctl.on or bool(self.ctl.doing))
                    self.rework.step()
                    self.cells.step()
                    self._r3_tick()
                    self._r1_tick()
                    now, what, msg = self.ctl.on, self.ctl.doing, self.ctl.msg
                n += 1
                if n % 3 == 0:
                    self.alarm.tick(self.alarm.build(self.rework.state(), {k: self.zone_state(k) for k in ("r1", "r2", "r3")} if self.zones else {k: {"st": "off"} for k in ("r1", "r2", "r3")}))
                (self.arms.quick.set if now or what else self.arms.quick.clear)()
                if f"{now}{what}{msg}" != was:
                    if was:
                        self._line_log({"go": "이어서 돌리는 중", "reset": "처음 상태로 만드는 중"}.get(what) or ("전체 정지 · 벨트까지 섰음" if now and self.ctl.rest else "정지 중" if now else "풀림"), msg)
                    was = f"{now}{what}{msg}"
            except Exception:  # noqa: BLE001 — 이 스레드가 죽으면 정지가 안 듣는다
                log.exception("line_ctl 오류")

    def _line_log(self, what: str, msg: str = "", by: str = "server") -> None:
        self._record({"id": "line", "plc": "*", "device": "", "label": f"라인 · {what}"}, "done" if not msg else "info", msg or " / ".join(f"{x['name']} {x['msg']}" for x in self.ctl.steps), by)

    def estop_on(self) -> bool:
        return self.ctl.on

    # ---- R3 만 세우기 -------------------------------------------------------------------------------
    # 쉬는 때를 기다려 .110 M444(로봇 ERROR)를 켜 둔다. 래더: M444 가 켜져 있으면 START(M441)를 주지 않고, 스토퍼는 팩을 붙잡고 있고, 벨트와 팩 기억은 그대로다.
    #   공정 정지(M280)는 쓰지 않는다: READY(M440)가 꺼져서, 래더가 '로봇이 없다' 고 보고 5초 뒤 팩을 분류하지 않고 흘려보낸다.
    #   M300 도 쓰지 않는다 (V4.4 까지 썼음): 12/22 19:42 부터 .110 래더가 M300 에 벨트를 세우고 팩 기억을 지운다.
    # D440 = 0 이면 화면이 잡아 둔 것, 1 ~ 10 이면 R3 스스로 낸 에러 (R3 는 코드를 먼저 쓰고 M444 를 켠다)
    def held(self) -> bool:
        """R3 만 세워 둠 (서버가 다시 켜져도 PLC 값으로 안다)"""
        return self.r3_want and self.ctl.r3_held() and not self.ctl.on and not self.ctl.doing

    def _r3_tick(self) -> None:
        busy, on, now = self.val_live("main.robot_busy"), self.ctl.r3_held(), MONO()
        if busy is None:
            return
        self.r3_since = (self.r3_since or now) if on else 0.0
        if self.ctl.on or self.ctl.doing:
            self.r3_want, self.r3_since = False, 0.0           # 정지 중에는 line_ctl 이 잡고 푼다
        elif on and not self.r3_want and now - self.r3_since > 0.7:
            self.r3_want = True                                # 서버를 켜기 전부터 잡혀 있던 것
        elif self.r3_want and busy:                            # 잡는 순간 R3 가 막 시작했음 → 그 팩은 끝까지 (안 풀면 래더가 DONE 을 못 본다)
            if on:
                self.ctl.r3_hold(False)
            self.r3_want = False
            if "r3" not in self.z_end and self.rack.st != "idle":
                self._r3_stop()
        elif self.r3_want and not on and not self.ctl.r3_error() and now - self.r3_put > 1.0:
            self.r3_put = now                                  # R3 프로그램을 다시 켜는 등으로 지워짐: 화면에서 세운 것은 화면에서 푼다
            self.ctl.r3_hold(True)

    # rack.py 가 부르는 이름
    def _r3_stop(self) -> None:
        with self.lock:
            self.z_end["r3"] = 0.0
            self._st = None
        threading.Thread(target=self._zone_stop_r3, name="zone-r3", daemon=True).start()

    def _zone_stop_r3(self) -> None:
        since = 0.0
        while "r3" in self.z_end and not self.ctl.on:
            busy, start = self.val_live("main.robot_busy"), self.val_live("main.robot_start")
            if busy is None or self.ctl.r3_error():            # 끊김 · R3 스스로 멈춤: 잡을 것이 없다
                break
            since = (since or MONO()) if not busy and not start and not self._bit("main", "M471") else 0.0
            if since and MONO() - since > 0.4:
                with self.ctl_lock:
                    self.ctl.r3_hold(True)
                    self.r3_want, self.r3_put = True, MONO()
                end = MONO() + 0.8                             # 같은 순간에 시작했으면 _r3_tick 이 도로 푼다 → 그 팩을 끝낸 뒤 다시
                while self.r3_want and MONO() < end:
                    time.sleep(0.03)
                if self.r3_want:
                    break
                since = 0.0
            time.sleep(0.03)
        with self.lock:
            self.z_end.pop("r3", None)
            self._st = None

    def _r3_go(self, by: str = "panel") -> dict:
        """세워 둔 R3 를 다시. 기다리는 동안 켜진 알람(로봇 응답 없음 · 60초)도 지운다"""
        def run():
            with self.ctl_lock:
                self.r3_want, self.r3_since = False, MONO() + 1.0      # 방금 푼 것이 읽힐 때까지는 '잡혀 있다' 고 보지 않는다
                self.z_end.pop("r3", None)
                self.ctl.r3_hold(False)
                if self.val_live("main.estop") and not self.ctl.on:      # 남아 있던 정지 신호
                    self.put("main", "M300", [0])
            time.sleep(0.6)
            if self.ctl.r3_error() or self.val_live("main.rstate") == 3:
                self.press("r3Resume", by, skip_need=True)
            self.press("r3Reset", by)
        threading.Thread(target=run, name="r3-go", daemon=True).start()
        return {"ok": True, "msg": "보냄"}

    # ---- 리워크 (재투입 201) ---------------------------------------------------------------------------
    def rework_do(self, act: str, by: str) -> dict:
        """start 시작 · auto-on / auto-off 자동 · fill-<칸들|new|same> R1 이 물은 빈 칸 · clear 표시 지우기"""
        with self.ctl_lock:
            if act == "start":
                why = ("라인이 정지해 있음" if self.ctl.on or self.ctl.doing else "팔레트를 빼는 중" if self.rack.st != "idle" else "R3 를 세워 두었음 · 'R3 이어서' 먼저" if self.held() else "") or self.rework.start()
            elif act in ("auto-on", "auto-off"):
                why = self.rework.auto(act == "auto-on")
            elif act.startswith("fill-"):
                why = "라인이 정지해 있음" if self.ctl.on or self.ctl.doing else self.rework.fill(act[5:])
            elif act == "clear":
                why = self.rework.clear() or ""
            else:
                return {"ok": False, "msg": "없는 일"}
        self._line_log(f"리워크 {act}", why or f"보냄 ({by})")
        with self.lock:
            self._st = None
        return {"ok": not why, "msg": why or "보냄"}

    # ---- 펜던트 창 -----------------------------------------------------------------------------------
    PEN_MOVE = ("resume", "auto-on", "pass")                       # 로봇이 움직이기 시작할 수 있는 것

    def pen_do(self, r: str, act: str, by: str) -> dict:
        """로봇 프로그램의 자기 버튼을 긴빠이모듈을 거쳐 누른다. 되고 안 되고는 그 프로그램이 정한다"""
        if r not in ("R1", "R2", "R3") or not re.fullmatch(r"[a-z0-9_]+(-[a-z0-9_]+)*", act or ""):
            return {"ok": False, "msg": "없는 일"}
        if act in self.PEN_MOVE and (self.ctl.on or self.ctl.doing):
            why = "라인이 정지해 있음 · '이어서 돌리기' 로"
        else:
            box, end = self.arms.ask(r, "pen-" + act), MONO() + (32 if act == "pass" else 18)
            while not box["done"] and MONO() < end:
                time.sleep(0.03)
            why = "" if box["ok"] else box["msg"] or "대답 없음"
            why = "로봇 PC 의 긴빠이모듈이 옛 판" if why == "없는 일" else why
        self._line_log(f"펜던트 {r} {act}", why or f"보냄 ({by})")
        with self.lock:
            self._st = None
        return {"ok": not why, "msg": why or "보냄"}

    def pen_state(self) -> dict:
        return {n: ({**i["pen"], "leave": (i.get("rework") or {}).get("leave"), "out": (i.get("rework") or {}).get("out")} if i and i.get("pen") else {"old": True} if i else None) for n in ("R1", "R2", "R3") for i in [self.arms.info(n)]}

    def _refeed(self) -> list | None:
        """R1 자리의 하우징이 리워크로 돌아온 것이면 빈 칸 번호 (R1 관제가 안 것)"""
        if self.rework.st not in ("r1", "ask", "fill"):
            return None
        r = self.rework.r1() or {}
        see = (r.get("hint") or {}).get("slots") or []
        return self.rework.cur.get("fill") or (see if len(see) == 1 else None)

    # ---- 팔레트 선반 ----------------------------------------------------------------------------------
    def rack_do(self, act: str, by: str) -> dict:
        """take 꺼내기 자리로 · out/<칸> 뺐음 · mark/<칸> 있음 ↔ 빔 고치기 · close 다 뺌"""
        with self.ctl_lock:
            if act == "take":
                why = self._why_still() if self.ctl.on or self.ctl.doing else self.rack.take()
            elif act == "close" or act[:6] == "close/" and set(act[6:]) <= set("123"):
                why = self.rack.close(act[6:])
            elif act[:4] == "out/" and act[4:] in ("1", "2", "3"):
                why = self.rack.out(int(act[4:]))
            elif act[:5] == "mark/" and act[5:] in ("1", "2", "3"):
                why = self.rack.mark(int(act[5:]))
            else:
                return {"ok": False, "msg": "없는 일"}
            self._st = None
        self._record({"id": "rack", "plc": "main", "device": "", "label": f"팔레트 선반 · {act}"}, "blocked" if why else "done", why or "", by)
        return {"ok": not why, "msg": why or "보냄"}

    # ---- 시험 창 (공정 화면의 [시험]) ------------------------------------------------------------------
    def _why_still(self) -> str:
        return "라인이 정지해 있음 · " + ("'전체 시작' 뒤에" if self.ctl.rest else "'정지만 풀기' 뒤에")

    def test_why(self, tid: str) -> str:
        """지금 누를 수 있으면 "" """
        plc, act = TEST[tid][:2]
        if self.ctl.on or self.ctl.doing:
            return self._why_still()
        run = self.val_live(plc + ".running")
        if run is None:
            return "PLC 가 끊겼음"
        if run:
            return "R2 를 세워야 눌림" if plc == "r2" else "라인을 세워야 눌림"
        if act.startswith("manual"):
            if self.val_live("r2.robot_busy") or (self.t_last.get(tid) or {}).get("st") == "run":
                return "로봇이 일하는 중"
            if self.arms.info("R2") is None:
                return "R2 PC 가 끊겼음"
        return ""

    def test_do(self, tid: str, by: str) -> dict:
        if tid not in TEST:
            return {"ok": False, "msg": "없는 버튼"}
        plc, dev, val, label = TEST[tid]
        with self.ctl_lock:
            why = self.test_why(tid)
            if not why and val is not None:
                self.put(plc, dev, [val])
                self.t_until[plc, dev] = MONO() + TEST_S if val else 0.0
                self.t_last[tid] = {"st": "done", "msg": label, "t": time.time()}
            self._st = None
        if not why and val is None:
            box = self.arms.ask("R2", dev)
            self.t_last[tid] = {"st": "run", "msg": "하는 중", "t": time.time()}

            def wait_():
                end = MONO() + 35
                while not box["done"] and MONO() < end:
                    time.sleep(0.05)
                self.t_last[tid] = {"st": "done" if box["ok"] else "failed", "msg": label if box["ok"] else box["msg"] or "대답 없음", "t": time.time()}
                self._st = None
                self._record({"id": "test", "plc": plc, "device": dev, "label": f"시험 · {label}"}, self.t_last[tid]["st"], self.t_last[tid]["msg"], by)
            threading.Thread(target=wait_, name=f"test-{tid}", daemon=True).start()
        else:
            self._record({"id": "test", "plc": plc, "device": dev, "label": f"시험 · {label}"}, "blocked" if why else "done", why or label, by)
        return {"ok": not why, "msg": why or label}

    def _test_tick(self) -> None:
        for (plc, dev), until in list(self.t_until.items()):
            if self.ctl.on:                                    # 정지가 스토퍼를 붙잡고 있을 수 있다 → M10 은 line_ctl 에 맡긴다
                self.t_until.pop((plc, dev))
            elif MONO() > until or self.val_live(plc + ".running"):
                if self._bit(plc, dev):
                    self.put(plc, dev, [0])
                elif self._bit(plc, dev) == 0:
                    self.t_until.pop((plc, dev))

    def test_state(self) -> dict:
        now = time.time()
        return {"why": {t: self.test_why(t) for t in TEST}, "last": {t: x for t, x in self.t_last.items() if now - x["t"] < 6 or x["st"] == "run"},
                "on": {t: 1 for t, (p, d, v, _) in TEST.items() if v == 1 and self._bit(p, d)}}

    def estop(self, by: str) -> dict:
        with self.ctl_lock:
            self.ctl.stop()
            self._st = None
        self._line_log("긴급 정지", by=by)
        return {"ok": True, "msg": "긴급 정지 보냄"}

    def line_do(self, act: str, by: str) -> dict:
        """go 이어서 돌리기 · reset 처음 상태로 · off 돌리지 않고 정지만 풀기 · open/R2 · open/R3 그리퍼 열기"""
        with self.ctl_lock:
            if act == "go":
                why = self.ctl.go()
                if not why and any("선반" in t for t in self.ctl.need()["ask"]):      # 사람이 '선반을 비웠음' 을 확인하고 눌렀다
                    self.rack.empty()
            elif act == "reset":
                why = self.ctl.reset()
                if not why:
                    self.rack.empty()
            elif act == "off":
                why = self.ctl.release()
            elif act in ("open/R2", "open/R3"):
                why = self.ctl.open(act[-2:])
            else:
                return {"ok": False, "msg": "없는 일"}
            self._st = None
        name = {"go": "이어서 돌리기", "reset": "처음 상태로", "off": "정지만 풀기"}.get(act, act)
        self._line_log(name + (" 안 됨" if why else " 누름"), why, by)
        return {"ok": not why, "msg": why or "보냄"}

    def estop_state(self) -> dict:
        with self.ctl_lock:
            c = self.ctl
            left = bool((self.arms.info("R1") or {}).get("left"))      # R1 이 셀을 넣다 만 하우징을 기억하고 있음 (처음 상태로 만들어도 R1 관제는 이것을 잊지 못한다)
            return {"on": c.on, "rest": c.rest, "soft": self.rest_tok is not None, "left": left, "doing": c.doing, "msg": c.msg, "fresh": c.fresh, "rows": c.rows(), "need": c.need(), "hold": c.holding(), "belt": c.on_belt(), "steps": [dict(x) for x in c.steps]}

    # ---- 구간 정지 ↔ 재개 ----------------------------------------------------------------------------
    def zone_state(self, k: str) -> dict:
        d = self._zone_state(k)
        return {**d, "busy": self.z_busy[k]} if k in self.z_busy else d

    def _zone_state(self, k: str) -> dict:
        """run 도는 중 · end 하던 팩 끝나면 멈춤 · stop 멈춤 · error 로봇 에러로 멈춤 · off 연결 안 됨
        + 펜던트가 알려 주는 것: fault 충돌 상태(먼저 풀어야 함) · halt 펜던트에서 비상정지 · man 자동 운전이 꺼져 있음"""
        z = self.zones[k]
        err = self.val_live(z["error"])
        if err is None:
            return {"st": "off"}
        if self.ctl.on and self.ctl.rest and not (self.ctl.r3_error() if k == "r3" else err):      # R3 의 에러 신호(M444)는 화면이 잡아 둔 것일 수 있다
            return {"st": "stop"}
        pen = {} if self.ctl.on or self.ctl.doing else self.pen_state().get(k.upper()) or {}
        if pen.get("fault"):
            return {"st": "fault"}
        if pen.get("halt"):
            return {"st": "halt"}
        if k == "r3" and k not in self.z_end and not self.ctl.on and not self.ctl.doing and (self.held() or self.val_live("main.estop")):
            return {"st": "stop"}
        if k in self.z_end or (z.get("paused") and z["stop"] in self.busy):
            return {"st": "end"}
        if err:
            return {"st": "error"}
        idle = self.val_live(z["paused"]) == 3 if z.get("paused") else not self.val_live(z["run"]) or k == "r1" and self.ctl.r1_off      # R1 정지 = R1 만 쉰다. 벨트는 돈다
        if not idle and k != "r2" and pen.get("can") and not pen.get("auto"):
            if MONO() - self.man_t.setdefault(k, MONO()) > 3.0:      # 다시 켜는 사이의 1 ~ 2초는 빼고
                return {"st": "man"}
        else:
            self.man_t.pop(k, None)
        return {"st": "stop" if idle else "run"}

    def zone_do(self, k: str, act: str, by: str) -> dict:
        """세우는 것(stop · now)은 언제든 받는다. 나머지는 하던 일이 끝나야 다음 것을 받는다"""
        if act not in ("go", "free", "new", "ng"):
            return self._zone_do(k, act, by)
        with self.lock:
            if k in self.z_busy:
                return {"ok": False, "msg": "하는 중"}
            self.z_busy[k], self._st = act, None
        try:
            return self._zone_do(k, act, by)
        finally:
            with self.lock:
                self.z_busy.pop(k, None)
                self._st = None

    def _zone_do(self, k: str, act: str, by: str) -> dict:
        z = self.zones.get(k)
        if not z:
            return {"ok": False, "msg": "없는 구간"}
        st = self.zone_state(k)["st"]
        if st == "off":
            return {"ok": False, "msg": "PLC 가 끊겼음"}
        if act == "stop":
            if st == "end":
                return {"ok": True, "msg": "이미 멈추는 중"}
            if st not in ("run", "man"):
                return {"ok": False, "msg": "이미 멈춤"}
            if k == "r3":
                self._r3_stop()
                return {"ok": True, "msg": "하던 팩까지 하고 멈춤"}
            if k == "r1":                                      # R1 관제의 [정지]: 하던 하우징까지만. 벨트(.150)는 세우지 않는다: 12/23 부터 .150 이 서면 전압 · 분류까지 서고 R3 앞 팩의 판정이 지워진다
                r = self.pen_do("R1", "auto-off", by) if (self.pen_state().get("R1") or {}).get("can") else {"ok": False, "msg": "R1 프로그램이 대답하지 않음"}
                if not r["ok"]:
                    return {"ok": False, "msg": r["msg"] + " · 급하면 '긴급 정지'"}
                self.ctl.r1_off = True
            with self.lock:
                self.z_end[k] = 0.0
                self._st = None
            threading.Thread(target=self._zone_stop, args=(k, by), name=f"zone-{k}", daemon=True).start()
            return {"ok": True, "msg": f"하던 {'하우징' if k == 'r1' else '팩'}까지 하고 멈춤"}
        if act in ("cancel", "go", "new", "ng"):
            self.rest_tok = None                               # 무엇이든 다시 돌리면 '전체 정지' 의 벨트 세우기는 그만둔다
        if act in ("now", "free", "new", "ng"):
            if self.ctl.on or self.ctl.doing:
                return {"ok": False, "msg": "이미 라인이 정지해 있음"}
            return getattr(self, "_zone_" + act)(k, st, by)
        if act == "cancel" and k == "r1":
            with self.lock:
                self.z_end.pop(k, None)
            r = self.pen_do("R1", "auto-on", by)
            self.ctl.r1_off = self.ctl.r1_off and not r["ok"]
            return {"ok": r["ok"], "msg": "계속 돌림" if r["ok"] else r["msg"]}
        if act == "cancel":
            with self.lock:
                hit = k in self.z_sent or k == "r3" and self.r3_want      # 막 섰음: '멈추는 중' 으로 보였어도 신호는 이미 갔다
                if not hit:
                    self.z_end.pop(k, None)
                self._st = None
            if hit:
                end = MONO() + 4.0
                while (k in self.z_sent or z["stop"] in self.busy) and MONO() < end:
                    time.sleep(0.03)
                with self.lock:
                    self.z_end.pop(k, None)
                    self._st = None
                return self.zone_do(k, "go", by)
            return {"ok": True, "msg": "계속 돌림"}
        if act == "go":
            if self.estop_on():
                return {"ok": False, "msg": "라인이 정지해 있음 · " + ("'전체 시작' 으로 켜기" if self.ctl.rest else "'정지 중' 누르기")}
            n, pen = k.upper(), self.pen_state().get(k.upper()) or {}
            if st == "fault":
                return {"ok": False, "msg": "'수동' 칸의 '충돌 풀기' 먼저"}
            if st in ("halt", "error") and k == "r2":          # R2 가 멈추면 래더가 M518 을 켜고 .130 을 세운다(D420 = 9). 지우지 않고 이어 가면 뚜껑을 덮어도 다음으로 안 넘어간다
                self.put("r2", "D420", [0])
                self.press("r2Reset", by)
                end = MONO() + 2.5
                while self._bit("r2", "M102") and MONO() < end:
                    time.sleep(0.05)
                if self._bit("r2", "M102"):
                    return {"ok": False, "msg": "알람이 안 지워짐 · 위 알람 확인"}
            if st in ("halt", "man"):
                r = self.pen_do(n, "recover" if n == "R3" else "unhalt", by) if st == "halt" else {"ok": True}
                r = self.pen_do(n, "resume" if n == "R1" and self.val_live(z["error"]) else "auto-on", by) if r["ok"] else r
                if k == "r3" and r["ok"]:
                    self.press("r3Reset", by)                  # 서 있는 동안 켜진 '로봇 응답 없음'
                return r
            if k == "r3":
                if self.rack.st != "idle":
                    return {"ok": False, "msg": "팔레트를 빼는 중 · 선반 창에서 '다 뺐음' 먼저"}
                r = self._r3_go(by)
                return self.pen_do(n, "auto-on", by) if r["ok"] and pen.get("can") and not pen.get("auto") else r
            if st == "error" and pen.get("can") and (k == "r1" or self.val_live("r2.step") == 3):      # 펜던트의 [재개]: 라인이 도는 중에도 받고, R2 는 문 뚜껑을 마저 덮는다 (덮던 팩이 없으면 전처럼 M255 = 에러만 지움)
                if z.get("start") and not self.val_live(z["run"]):
                    r = self.press(z["start"], by)
                    if not r["ok"]:
                        return r
                    end = MONO() + 2.0
                    while not self.val_live(z["run"]) and MONO() < end:
                        time.sleep(0.05)
                    if k == "r1":
                        self._r1_wake(True)                    # R1 이 에러로 멈춘 하우징 = 하던 것
                return self.pen_do(n, "resume", by)
            if k == "r1" and st == "stop" and self.val_live(z["run"]):      # 벨트는 돌고 R1 만 쉬던 것
                r = self.pen_do("R1", "auto-on", by)
                self.ctl.r1_off = not r["ok"]
                return r
            if k == "r1" and st == "stop" and self.val_live("r1.robot_busy"):      # 벨트를 돌리면 넣던 하우징이 빠져나간다 (스토퍼는 정지할 때 내려갔다)
                return {"ok": False, "msg": "R1 이 셀을 넣는 중 · 끝난 뒤에 다시"}
            out = []
            if z.get("start") and not self.val_live(z["run"]):       # 시작을 먼저: 에러를 먼저 풀면 '덮던 팩이 있음' 으로 시작이 막힌다
                out.append(self.press(z["start"], by))
                if k == "r1" and out[-1]["ok"]:
                    w = self._r1_wake(False)
                    if w:
                        out.append({"ok": False, "msg": w})
            if st == "error" or z.get("paused"):
                out.append(self.press(z["resume"], by, skip_need=st == "stop"))      # 공정 정지를 푸는 것은 수동 권한이 없어도 됨 (r3_gripper.permitted)
            if k == "r1" and out and out[0]["ok"] and pen.get("can") and not pen.get("auto"):
                out.append(self.pen_do("R1", "auto-on", by))
                self.ctl.r1_off = self.ctl.r1_off and not out[-1]["ok"]
            bad = [r["msg"] for r in out if not r["ok"]]
            return {"ok": bool(out) and not bad, "msg": " / ".join(bad) or "보냄"}
        return {"ok": False, "msg": "없는 동작"}

    # ---- 전체 정지 · 전체 시작 (V4.5) -----------------------------------------------------------------
    # 전에는 세 PLC 에 정지(M107) · 시작(M106)을 바로 보냈다. 일하는 도중에 누르면 R1 자리 하우징 기억(M202)과 비전 1 단계(D700)가 지워져서,
    # 다시 시작하면 벨트는 도는데 아무것도 안 나갔다 (알람도 없음. 12/22 18:08 ~ 18:17 현장에서 '전체 시작' 을 다섯 번 누름, 시험대에서 그대로 확인).
    # 이제 로봇 셋을 저마다 하던 것까지 끝내고 세운다 = R1 · R2 · R3 정지를 한꺼번에. 셋이 다 쉬면 벨트 다섯도 세운다 (line_ctl 이 팩 기억을 적어 두고, 전체 시작 때 되돌린다).
    def all_do(self, act: str, by: str) -> dict:
        if act not in ("start", "stop"):
            return {"ok": False, "msg": "없는 일"}
        going = lambda: self.all_busy == "start" or "go" in self.z_busy.values() or self.ctl.doing == "go"
        if act == "stop" and going():                          # 켜는 중에 세우면 다 켜진 뒤에 세운다. 안 그러면 켜지다 만 구간이 뒤늦게 돈다
            def later():
                end = MONO() + 60.0
                while going() and MONO() < end:
                    time.sleep(0.05)
                self.all_do("stop", by)
            threading.Thread(target=later, name="stop-later", daemon=True).start()
            return {"ok": True, "msg": "다 켜지는 대로 멈춤"}
        if self.all_busy != "start" and (self.ctl.on or self.ctl.doing):
            if act == "stop":
                return {"ok": True, "msg": "이미 멈춤"}
            if not self._rest_ok():
                return {"ok": False, "msg": "라인이 정지해 있음", "open": 1}
        with self.lock:
            if self.all_busy and act == "start":
                return {"ok": False, "msg": "켜는 중"}
            self.all_busy, self._st = act, None
        try:
            bad = self._all_stop(by) if act == "stop" else self._rest_go(by) if self.ctl.on else self._all_start(by)
        finally:
            with self.lock:
                self.all_busy, self._st = "", None
        msg = " / ".join(dict.fromkeys(bad))
        self._line_log("전체 정지" if act == "stop" else "전체 시작", msg or f"보냄 ({by})")
        return {"ok": not bad, "msg": msg or ("하던 것까지 하고 멈춤" if act == "stop" else "라인을 켰음"), **({"open": 1} if act == "start" and self.ctl.on else {})}

    def _all_stop(self, by: str) -> list:
        bad, self.rest_tok = [], object()
        threading.Thread(target=self._rest, args=(self.rest_tok, by), name="rest", daemon=True).start()
        for k in ("r3", "r2", "r1"):                           # R1 은 R1 PC 의 대답을 기다리므로 맨 뒤에
            st = self.zone_state(k)["st"]
            if k == "r1" and st in ("run", "man") and not (self.pen_state().get("R1") or {}).get("can"):
                continue                                       # R1 관제와 말이 안 통함: 하우징 하나를 끝낸 틈에 벨트를 세운다 (_rest)
            if st in ("run", "man"):
                r = self.zone_do(k, "stop", by)
                if not r["ok"]:
                    bad.append(f"{k.upper()}: {r['msg']}")
            elif st == "off":
                bad.append(f"{k.upper()} PLC 가 끊겼음")
        return bad

    def _rest_idle(self) -> bool:
        """로봇 셋이 하던 것을 끝냈고 라인에 진행 중인 일이 없나"""
        v, st = self.val_live, {k: self.zone_state(k) for k in ("r1", "r2", "r3")}
        if not all(self.online(p) for p in ("r1", "v1", "r2", "vt", "main")) or any(x.get("busy") for x in st.values()):
            return False
        if any(st[k]["st"] in ("run", "end") for k in ("r2", "r3")) or st["r1"]["st"] == "end":
            return False
        if v("r1.robot_busy") or self._bit("r1", "M403") or v("r2.robot_busy") or v("main.robot_busy"):
            return False
        if self._bit("vt", "M132") and not self._bit("vt", "M134") and not self._bit("vt", "M138"):      # 전압을 재는 중
            return False
        return self.rack.st == "idle" and not self._bit("main", "M470") and not self._bit("main", "M471") and not self.rack.moving()

    def _rest(self, tok, by: str) -> None:
        """전체 정지의 끝: 다 쉬면 벨트 다섯을 세운다. 빈 팔레트가 선반까지 가는 것은 20초까지만 기다린다"""
        since, again = 0.0, MONO() + 1.5
        while self.rest_tok is tok and not self.ctl.on and not self.ctl.doing and not self.done.is_set():
            if MONO() > again:                                 # 막 켜지던 중이라 정지를 못 받은 구간이 있으면 다시 (그 구간을 사람이 다시 돌렸으면 이 줄은 이미 그만뒀다)
                for k in ("r3", "r2", "r1"):
                    if self.rest_tok is tok and self.zone_state(k)["st"] == "run" and (k != "r1" or (self.pen_state().get("R1") or {}).get("can")):
                        self.zone_do(k, "stop", by)
                again = MONO() + 1.5
            since = (since or MONO()) if self._rest_idle() else 0.0
            if since and MONO() - since > (0.6 if self.rack.settled() else 20.0):
                with self.ctl_lock:
                    if self.rest_tok is tok and self._rest_idle():
                        self.ctl.stop(rest=True)
                        self.rest_tok, self._st = None, None
            time.sleep(0.05)
        if self.rest_tok is tok:
            self.rest_tok = None

    PEOPLE = "로봇 셋 주변에 사람이 없음"

    def _rest_ok(self) -> bool:
        """전체 정지로 세운 라인을 창 없이 바로 켜도 되나: 사람이 치울 것 · 풀 것이 없음"""
        if not self.ctl.rest or self.ctl.doing or self.ctl.fresh:
            return False
        with self.ctl_lock:
            n = self.ctl.need()
        return not n["bad"] and n["ask"] == [self.PEOPLE] and not self.val_live("r1.robot_error") and not self.val_live("r2.robot_error") and not self.ctl.r3_error() and not any(x and (x.get("fault") or x.get("halt")) for x in self.pen_state().values())

    def _rest_go(self, by: str) -> list:
        r = self.line_do("go", by)
        end = MONO() + 60
        while r["ok"] and self.ctl.doing and MONO() < end:
            time.sleep(0.05)
        return [r["msg"]] if not r["ok"] else [self.ctl.msg or "아직 켜는 중"] if self.ctl.msg or self.ctl.on or self.ctl.doing else []

    def _all_start(self, by: str) -> list:
        self.rest_tok = None
        if self._bit("r1", "M612") == 0 and self._bit("r1", "M613") == 0:
            return ["4P · 6P 를 먼저 고르기"]
        bad, zs, box = [], {k: self.zone_state(k)["st"] for k in ("r1", "r2", "r3")}, {}
        for k, st in zs.items():
            if st == "end":                                    # 멈추는 중이었으면 그냥 계속
                r = self.zone_do(k, "cancel", by)
                if not r["ok"]:
                    bad.append(f"{k.upper()}: {r['msg']}")
        if not self.val_live("v1.running"):
            r = self.press("v1Start", by)
            if not r["ok"] and r["msg"] != "보내는 중":
                bad.append(f"비전 1: {r['msg']}")
        jobs = [threading.Thread(target=lambda k=k: box.update({k: self.zone_do(k, "go", by)}), name=f"start-{k}", daemon=True) for k, st in zs.items() if st in ("stop", "man")]
        for t in jobs:
            t.start()
        end = MONO() + 25
        for t in jobs:
            t.join(max(0.1, end - MONO()))
        for k, st in zs.items():
            n = k.upper()
            if st in ("stop", "man"):
                r = box.get(k) or {"ok": False, "msg": "대답 없음"}
                if not r["ok"] and r["msg"] != "하는 중":
                    bad.append(f"{n}: {r['msg']}")
            elif st in ("error", "halt", "fault"):
                bad.append(f"{n}: '{n} 이어서' 로 따로 풀기" if st != "fault" else f"{n}: '수동' 칸의 '충돌 풀기' 먼저")
            elif st == "off":
                bad.append(f"{n} PLC 가 끊겼음")
        end = MONO() + 4.0                                     # 전압 · 분류 벨트는 래더가 이어서 켠다. 켠 것이 다 켜졌다고 읽힐 때까지
        while MONO() < end and not (self.val_live("vt.running") and self.val_live("main.running") and all(self.zone_state(k)["st"] not in ("stop", "error") for k, st in zs.items() if st in ("stop", "man") and (box.get(k) or {}).get("ok"))):
            time.sleep(0.05)
        for k, t in (("vt", "전압 측정 벨트가 안 켜짐 · 전압 판넬의 시작 버튼"), ("main", "분류 벨트가 안 켜짐 · R3 판넬의 시작 버튼")):
            if self.val_live(k + ".running") == 0:
                bad.append(t)
                break
        return bad

    # ---- 로봇 하나만: 바로 정지 · 충돌 풀기 · 새로 시작 · 이 팩 넘기기 (펜던트의 같은 버튼)
    def _zone_now(self, k: str, st: str, by: str) -> dict:
        """펜던트의 비상정지와 같다: 그 로봇만 그 자리에서 선다. 벨트와 다른 로봇은 그대로 돈다"""
        if st not in ("run", "end"):
            return {"ok": False, "msg": "이미 멈춤"}
        self.now_at[("main" if k == "r3" else k) + ".robot_error"] = MONO()
        r = self.pen_do(k.upper(), "halt", by)
        if r["ok"]:
            with self.lock:
                self.z_end.pop(k, None)
                self._st = None
        return {"ok": r["ok"], "msg": f"{k.upper()} {'을' if k == 'r1' else '를'} 바로 세웠음" if r["ok"] else f"안 섬! '긴급 정지' 를 누르세요 · {r['msg']}"}

    def _zone_free(self, k: str, st: str, by: str) -> dict:
        """펜던트의 [로봇 복구]: 충돌 상태만 푼다. 팔은 움직이지 않는다"""
        if st != "fault":
            return {"ok": False, "msg": "충돌 상태가 아님"}
        r = self.pen_do(k.upper(), "recover", by)
        return {"ok": r["ok"], "msg": "풀림 · 이제 '이어서'" if r["ok"] else r["msg"]}

    def _r1_wake(self, sure: bool) -> str:
        """R1 구간을 다시 켠 뒤: 운전 정지(M107)가 지운 두 기억을 되돌린다 (12/22 래더로 확인. 안 하면 라인이 그대로 선다)
        M202 = R1 자리에 하우징이 있음. 래더는 센서가 올라가는 순간만 보므로, 서 있는 동안 와 있던 하우징을 모른다 → R1 이 시작하지 않는다
        M205 = 입구 벨트를 돌림. 입구 센서(X100)를 지날 때만 켜지므로, 이미 지나온 하우징은 R1 이 다 넣어도 나가지 못한다. 비어 있으면 래더가 10초 뒤 끈다 (T6)
        sure = 그 하우징에 셀을 넣어도 되는 것이 확실함 (R1 이 하던 것이거나, 앞 팩이 나간 뒤에 온 것). '전체 정지' 처럼 아무 때나 섰으면 다 찬 하우징이
        나가던 중일 수 있다 → 또 넣으면 부딪힌다. 그때는 되돌리지 않고 사람에게 알린다"""
        end = MONO() + 2.5
        while not self.val_live("r1.running") and MONO() < end:
            time.sleep(0.05)
        time.sleep(0.4)
        if self.val_live("r1.running"):
            if self._bit("r1", "X101") and not self._bit("r1", "M202"):
                if not sure:                                   # 벨트도 돌리지 않는다: 스토퍼가 내려가 있어 하우징이 빠져나간다
                    return "R1 자리의 하우징을 뺐다가 입구에 다시 올리기"
                self.put("r1", "M202", [1])
            self.put("r1", "M205", [1])
        return ""

    def _zone_new(self, k: str, st: str, by: str) -> dict:
        """R1 만: 하던 하우징을 잊고 다음 하우징은 첫 칸부터. 하우징을 뺀 뒤에"""
        if k != "r1" or st not in ("error", "halt"):
            return {"ok": False, "msg": "지금은 안 됨"}
        if self._bit("r1", "X101"):
            return {"ok": False, "msg": "R1 자리의 하우징을 먼저 빼기"}
        for a in (["halt"] if st == "error" else []) + ["fresh", "unhalt"]:
            r = self.pen_do("R1", a, by)
            if not r["ok"]:
                return r
        for d in ("M207", "M202"):                             # .150 이 붙잡고 있던 하우징 기억. 운전 정지(M107)로 지우면 전압 · 분류까지 선다
            self.put("r1", d, [0])
        r = {"ok": True} if self.val_live("r1.running") else self.press("r1Start", by)
        self._r1_wake(True)                                    # 누를 때 자리가 비어 있었으니, 있다면 그 뒤에 온 새 하우징
        r = self.pen_do("R1", "auto-on", by) if r["ok"] else r
        self.ctl.r1_off = self.ctl.r1_off and not r["ok"]
        return {"ok": r["ok"], "msg": "새로 시작 · 다음 하우징은 첫 칸부터" if r["ok"] else r["msg"]}

    def _zone_ng(self, k: str, st: str, by: str) -> dict:
        """R2 만: 이 팩의 뚜껑 작업을 끝낸 것으로 치고 비전 2 로 넘긴다. 뚜껑이 없으면 비전 2 가 NG 로 거른다 (래더는 D421 을 보지 않는다)"""
        if k != "r2" or st not in ("error", "halt") or self.val_live("r2.step") != 3:
            return {"ok": False, "msg": "뚜껑을 덮던 팩이 없음"}
        if self.val_live("r2.holding"):
            return {"ok": False, "msg": "뚜껑을 물고 있음 · 받치고 '그리퍼 열기' 로 먼저 빼기"}
        if not self.val_live("r2.running"):
            return {"ok": False, "msg": "R2 구간이 서 있음 · 라인을 먼저 켜기"}
        r = self.pen_do("R2", "pass", by)
        return {"ok": r["ok"], "msg": "넘김 · 판정은 비전 2 가 함" if r["ok"] else r["msg"]}

    def _zone_stop(self, k: str, by: str) -> None:
        z = self.zones[k]
        while k in self.z_end:
            vals = [self.val_live(q) for q in z["idle"]]
            safe = all(v == 0 for v in vals) and (not z.get("step") or self.val_live(z["step"]) in z["steps_ok"]) and not (k == "r1" and (self.pen_state().get("R1") or {}).get("auto"))
            now = MONO()
            if None in vals or not self.val_live(z["run"]) or self.ctl.on:       # 끊김 · 이미 멈춤 · 긴급 정지 → 그만 기다림
                break
            with self.lock:
                if k not in self.z_end:
                    return
                since = self.z_end[k] = (self.z_end[k] or now) if safe else 0.0
                hit = safe and now - since >= z.get("quiet_s", 0)
                if hit and k == "r1":
                    self.r1_at = now
                    break
                if hit:
                    self.z_sent.add(k)
            if hit:
                self.press(z["stop"], by)
                end = MONO() + 2
                while self.val_live(z["run"]) and MONO() < end:
                    time.sleep(0.05)
                break
            time.sleep(0.05)
        with self.lock:
            self.z_end.pop(k, None)
            self.z_sent.discard(k)
            self._st = None

    def _r1_tick(self) -> None:
        """화면이 꺼 둔 R1 자동 운전을 R1 관제에서 다시 켰으면, 세워 둔 것이 아니다"""
        if self.ctl.r1_off and "r1" not in self.z_end and not self.ctl.on and not self.ctl.doing and MONO() - self.r1_at > 3.0 and (self.pen_state().get("R1") or {}).get("auto"):
            self.ctl.r1_off = False

    def check(self, cid: str, skip_need: bool = False) -> str | None:
        """버튼을 지금 누를 수 있으면 None, 아니면 까닭."""
        c = self.cmds[cid]
        if cid in self.es_block and (self.estop_on() or self.ctl.doing):
            return "라인이 정지해 있음"
        if not self.online(c["plc"]):
            return "PLC 가 끊겼음"
        if cid in self.busy:
            return "보내는 중"
        est = f"{c['plc']}.estop"
        if self.line.has(est) and self.val(est) and c["device"] != "M141":
            return "라인이 정지해 있음"
        if cid == "r2Start" and self.val_live("r2.step") in (2, 3) and not self.val_live("r2.running") and not self.val_live("r2.robot_error"):
            return "뚜껑 덮던 팩이 있음 · 팩을 빼고 '처음 상태로'"      # 그냥 켜면 같은 팩에 뚜껑을 또 덮는다
        if cid == "r2Resume" and self.val_live("r2.holding"):
            return "R2 가 뚜껑을 물고 있음 · 'R2 이어서' 로"      # 이 버튼(M255)으로 풀면 새 사이클이 그리퍼부터 열어 뚜껑을 떨어뜨린다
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
        with self.lock:
            hit = getattr(self, "_st", None)
            if hit and MONO() - hit[0] < 0.1:
                return dict(hit[1])
        st = self._state()
        with self.lock:
            self._st = (MONO(), st)
        return dict(st)

    def _state(self) -> dict:
        v = {}
        for name, p in self.line.plcs.items():
            snap = p.engine.snapshot
            on = snap.link is Link.ONLINE
            for t in p.engine.tags:
                if t.name.startswith("k_"):
                    continue
                x = snap.value(t) if on else None
                v[f"{name}.{t.name}"] = (1 if x else 0) if isinstance(x, bool) else x
        rw = self.rework.state()
        with self.lock:
            cmds = {}
            for cid in self.cmds:
                why = self.check(cid)
                cmds[cid] = {"ok": why is None, "why": why, "busy": self.busy.get(cid, {}).get("st"), "last": self.last.get(cid)}
        return {"t": time.time(), "ver": __version__, "plc": self.line.status(), "v": v, "alarms": self.alarm.now, "log": self.alarm.rows[-24:], "look": self.watch.state(), "all": self.all_busy, "cmds": cmds, "st": self.stations.status(),
                "shots": self.shots.status(), "estop": self.estop_state(), "test": self.test_state(), "rack": self.rack.state(), "volts": self.volts.rows, "count": {k: self.count.d[k] for k in ("ok", "fng", "rng", "last")}, "rework": rw, "cells": self.cells.state(), "pen": self.pen_state(),
                "zones": {k: self.zone_state(k) for k in self.zones}}

    # ---- 쓰기 ---------------------------------------------------------------------------------------
    def _write(self, plc: str, dev: str, val: int) -> str | None:
        if (plc, str(Device.parse(dev))) not in self.allowed:          # 마지막 방어선: 목록 밖 번지는 절대 안 씀
            raise PermissionError(f"{plc} {dev} 는 쓰기 목록에 없음")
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
                end = MONO() + float(c.get("ack_s", ROBOT_ACK_S))
                while MONO() < end:
                    if cid in self.cancel or (self.ctl.on and c.get("ack_s")):
                        res, msg = "done", "취소"
                        return
                    snap = eng.wait_for(rev, 0.3)
                    if snap.revision <= rev:
                        continue
                    rev = snap.revision
                    if self._bit(c["plc"], c["device"]) == 0:
                        res, msg = "done", "받음"
                        return
                msg = "로봇이 안 받음 · 로봇 프로그램 살펴보기"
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
        keep.add(self.log_dir / f"panel-{datetime.now():%Y%m%d}.jsonl", json.dumps(row, ensure_ascii=False))

    # ---- 시작 · 끝 ------------------------------------------------------------------------------------
    def start(self) -> None:
        self.line.start()
        self.done.clear()
        threading.Thread(target=self._tick, name="line-ctl", daemon=True).start()
        self.arms.start()
        self.stations.start()
        self.shots.start()

    def stop(self) -> None:
        for cid in list(self.busy):       # 끝나는 중에 켜져 있던 버튼은 끈다
            self._off(self.cmds[cid])
        self.done.set()
        if self.ctl.on and self.ctl.rest and self.online("main"):      # 전체 정지로 세워 둔 채 서버를 끔: 서버 없이도 현장 버튼으로 켤 수 있게 R3 를 막은 신호를 풀어 둔다 (기억은 파일에 남아, 서버를 다시 켜면 이어받는다)
            time.sleep(0.15)
            for d in ("M300", *(["M444"] if self.ctl.r3_held() else [])):
                self.line.plcs["main"].engine.write(d, [0], Priority.SAFETY, source="line").done.wait(1.0)
        self.arms.stop()
        self.shots.stop()
        self.stations.stop()
        self.line.stop()
        keep.flush(3.0)


def tz_s() -> int:
    """이 PC의 시간대 (초). 패널 윈도우의 시계 · 시간대가 틀려도 화면은 서버의 벽시계를 보인다"""
    return -(time.altzone if time.localtime().tm_isdst > 0 else time.timezone)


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
        try:                                       # 이 PC 의 자기 주소: 서버 PC 에서 http://192.168.3.179 로 열어 본 화면은 '패널' 이 아니다
            self.mine = {a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
        except OSError:
            self.mine = set()
        try:
            self.ok = set(json.loads(path.read_text(encoding="utf-8")).get("ok", []))
        except Exception:  # noqa: BLE001 — 없으면 빈 목록
            self.ok = set()

    def on_net(self, ip: str) -> bool:
        return ip in LOCAL or any(ip.startswith(p) for p in self.prefixes)

    def poll(self, ip: str) -> None:
        with self.lock:
            self.seen[ip] = MONO()

    def ago(self, ip: str) -> float | None:
        t = self.seen.get(ip)
        return round(MONO() - t, 1) if t else None

    def allowed(self, ip: str) -> bool:
        return ip in LOCAL or ip in self.ok

    def report(self, ip: str, d: dict) -> None:
        """화면의 자기 보고. 'bye'면 스스로 닫은 것(멈춤으로 치지 않음). 'ui'는 누름 기록(짧게 뗌 · 거절)."""
        now = MONO()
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
        keep.add(self.log_dir / f"{name}-{datetime.now():%Y%m%d}.jsonl", json.dumps(row, ensure_ascii=False))

    def set(self, ip: str, ok: bool) -> None:
        with self.lock:
            (self.ok.add if ok else self.ok.discard)(ip)
            save(self.path, json.dumps({"ok": sorted(self.ok)}, ensure_ascii=False))
        logging.getLogger("panel").warning("화면 %s 버튼 %s", ip, "허용" if ok else "막음")

    def view(self) -> dict:
        now = MONO()
        with self.lock:
            live = {ip for ip, t in self.seen.items() if ip not in LOCAL and ip not in self.mine and now - t < 30}
            # 멈춘 패널: 15분 안에 보이던 화면이 20초 넘게 안 물음 (메모리 부족 · 멈춤). 스스로 닫은 화면(bye)은 빠짐
            lost = sorted(ip for ip, t in self.seen.items() if ip not in LOCAL and ip not in self.mine and 20 < now - t < 900)
            panels = [{"ip": ip, "ago": round(now - self.seen.get(ip, 0), 1), **{k: v for k, v in i.items() if k in ("page", "up_s", "heap_mb", "nodes", "mem_gb")},
                       **{k: v for k, v in self.os.get(ip, {}).items() if k in ("ram_mb", "free_mb", "commit_free_mb", "br_mb", "br_n")}}
                      for ip, i in sorted(self.info.items()) if ip in self.seen]
            return {"pending": sorted(live - self.ok), "ok": sorted(self.ok), "live": sorted(live), "lost": lost, "panels": panels}


class Http(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False           # 윈도우에서는 이것이 켜져 있으면 같은 포트를 두 프로그램이 같이 잡는다 → 서버를 두 번 켜면 PLC 를 놓고 다툰다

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
            core = [st["v"], st["alarms"], st["cmds"], st["st"], st["shots"], st["estop"], st["zones"], st["test"], st["rack"], st["cells"], st["volts"], st["count"], st["log"], st["look"], st["all"], st["rework"], st["pen"], st["me"], [(p["name"], p["link"], "[port closed]" in str(p.get("error")), "[no answer]" in str(p.get("error"))) for p in st["plc"]],
                    scr.get("pending"), scr.get("lost"), scr.get("ok")]
            sig = hashlib.md5(json.dumps(core, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:12]
            if "sig=" + sig in self.path:
                return self._send(200, json.dumps({"same": 1, "now": time.time(), "tz": tz_s()}).encode(), "application/json")
            st["sig"], st["now"], st["tz"] = sig, time.time(), tz_s()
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
        if not (path.startswith("/api/cmd/") or path in ("/api/quit", "/api/client", "/api/estop") or path.startswith(("/api/line/", "/api/test/", "/api/rack/", "/api/rework/", "/api/pen/", "/api/all/")) or path.startswith("/api/zone/") or path.startswith("/api/screens/")):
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
        # 긴급 정지만은 '보기 전용' 화면에서도 받는다: 버튼이 보이는데 안 듣는 것이 더 위험하고, 세우는 것은 잘못 눌러도 안전한 쪽이다
        if path.startswith(("/api/cmd/", "/api/line/", "/api/test/", "/api/rack/", "/api/rework/", "/api/pen/", "/api/zone/", "/api/all/")) and not sc.allowed(ip):
            return self._json({"ok": False, "msg": "보기 전용 화면"})
        if path == "/api/quit":
            self._json({"ok": True, "msg": "패널 끔 (라인은 그대로)"})
            self.server.quit.set()
            return
        by = "panel" if ip in LOCAL else f"screen {ip}"
        if path == "/api/estop":
            return self._json(self.server.panel.estop(by))
        if path.startswith("/api/all/"):                  # /api/all/<start|stop>
            return self._json(self.server.panel.all_do(path[9:], by))
        if path.startswith("/api/pen/"):
            return self._json(self.server.panel.pen_do(*(path[9:].split("/", 1) + [""])[:2], by))
        if path.startswith("/api/rework/"):
            return self._json(self.server.panel.rework_do(path[12:], by))
        if path.startswith("/api/rack/"):
            return self._json(self.server.panel.rack_do(path[10:], by))
        if path.startswith("/api/test/"):
            return self._json(self.server.panel.test_do(path[10:], by))
        if path.startswith("/api/line/"):                 # /api/line/<go|reset|off|open/R2|open/R3>
            return self._json(self.server.panel.line_do(path[10:], by))
        if path.startswith("/api/zone/"):                 # /api/zone/<r1|r2|r3>/<stop|cancel|go>
            parts = path.split("/")
            return self._json(self.server.panel.zone_do(parts[3], parts[4], by) if len(parts) == 5 else {"ok": False, "msg": "없는 주소"})
        cid = path.rsplit("/", 1)[1]
        self._json(self.server.panel.press(cid, by=by))
