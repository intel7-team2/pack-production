"""실제 래더 CSV 다섯 개를 돌리는 라인 시뮬레이터 (line_ctl.py 시험용. 실물 · 서버와 무관, PLC에 접속하지 않는다).

래더 해석기는 docs/ladder-fixes-1221/sim/plcsim.py 를 그대로 쓴다. 이 브랜치에 없으면 git 의 origin/main 에서 읽는다.
벨트 위 팩은 자리(위치)로 움직인다: 그 구역 벨트가 돌 때만 나아가고, 올라온 스토퍼에 막힌다. 로봇 셋은 단계와 정지 · 재개를 흉내 낸다.
한 스캔 = 0.1초 (plcsim 의 타이머 단위).
"""
from __future__ import annotations

import io
import random
import subprocess
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
P = "PLC(R1~R3)/"
CSV = {"150": P + "R1/192.168.3.150/2026-12-22/PLC_150_1222.csv", "140": P + "R2/192.168.3.140/2026-12-21/PLC_140_1221_최종.csv",
       "130": P + "R2/192.168.3.130/2026-12-22/PLC_130_1222.csv", "120": P + "R3/192.168.3.120/2026-12-23/PLC_120_1223_STOP.csv",
       "110": P + "R3/192.168.3.110/2026-12-22/PLC_110_1222_ESTOP.csv"}      # 12/22 19:42 PLC 에 씀: 정지 줄에 OR M300 → M300 이 켜지면 벨트가 서고 팩 기억이 지워진다. .120 은 12/23 09:43 에 또 씀: .150 이 서면(↓B12C) 같이 선다 → .110 도 따라 선다
KEY = {"r1": "150", "v1": "140", "r2": "130", "vt": "120", "main": "110"}
SIM = "docs/ladder-fixes-1221/sim/plcsim.py"


def _file(path: str) -> bytes:
    f = ROOT / path
    if f.exists():
        return f.read_bytes()
    return subprocess.run(["git", "-C", str(ROOT), "show", "origin/main:" + path], capture_output=True, check=True).stdout


def _plcsim():
    if "plcsim" not in sys.modules:
        m = types.ModuleType("plcsim")
        exec(compile(_file(SIM).decode("utf-8"), SIM, "exec"), m.__dict__)
        sys.modules["plcsim"] = m
    return sys.modules["plcsim"]


_PROG: dict = {}


def programs() -> dict:
    if not _PROG:
        ps = _plcsim()
        ps.OPS.update({"DMOVP"})
        with tempfile.TemporaryDirectory() as d:
            for k, p in CSV.items():
                f = Path(d) / f"{k}.csv"
                f.write_bytes(_file(p))
                _PROG[k] = ps.load(str(f))
    return _PROG


# 구역: (벨트 정방향 출력, 길이, 센서 {번지: 자리}, 스토퍼 {출력: 자리})
ZONES = {
    "150": ("Y120", 3.0, {"X100": 0.3, "X101": 2.0}, {"Y20": 2.05}),
    "140": ("Y120", 2.0, {"X102": 1.0}, {"Y20": 1.05}),
    "130": ("Y120", 3.4, {"X100": 1.0, "X101": 2.4}, {"Y121": 1.05, "Y20": 2.45}),
    "120": ("Y123", 2.6, {"X101": 0.8}, {"Y28": 2.0}),
    "110": ("Y123", 3.4, {"X100": 0.8, "X101": 1.45, "X102": 3.0}, {"Y120": 1.5}),
}
ORDER = ("150", "140", "130", "120", "110")
SPEED, HALF = 0.04, 0.14            # 한 스캔에 나아가는 거리, 팩 반 길이 (센서가 켜져 있는 폭)


class Pack:
    def __init__(self, name: str, want: str):
        self.name, self.want = name, want        # want: ok · volt(전압 NG) · vis(비전 1 NG) · miss(셀 빠짐) · lid(비전 2 NG)
        self.zone, self.x = "150", 0.3              # 사람이 입구 센서(X100)에 올린다
        self.cells, self.lids, self.got, self.at_r3 = 0, 0, None, False
        self.hole = 2                               # 셀이 빠진 칸 (want = miss)
        self.log = []


class Line:
    def __init__(self, seed: int = 0):
        ps = _plcsim()
        self.r = random.Random(seed)
        self.ps = {k: ps.P(p) for k, p in programs().items()}
        self.link = ps.link
        self.m = {k: p.m for k, p in self.ps.items()}
        self.t = 0
        self.packs: list[Pack] = []
        self.err: list[str] = []
        self.sorted: list[tuple] = []
        for k, p in self.ps.items():
            p.m["SM402"], p.m["SM400"] = 1, 1
            p.scan()
            p.m["SM402"] = 0
        self.m["150"].update(M612=1, M400=1)
        self.m["130"].update(M420=1)
        self.m["110"].update(M440=1, M700=1, X80=1, D166=1)
        self.r1_home = 0             # 다 넣고 홈까지 가는 데 (0.1초)
        self.r1 = {"ins": 0, "home": 0, "n": 0, "left": 0, "halt": False, "err": False, "slot": 1, "busy": False, "auto": True, "pack": None, "done": 0}
        self.r2 = {"step": 0, "left": 0, "busy": False, "grip": False, "abort": False, "err": False, "done": 0, "home": True, "pack": None, "sync": True}
        self.r3 = {"step": 0, "left": 0, "busy": False, "err": False, "job": None, "code": 0, "emg": False, "done": 0, "clear": False, "pack": None}
        self.servo = {"busy": 0, "floor": 3, "to": 3}
        self.shelf = {1: None, 2: None, 3: None}
        self.rng: list = []                              # R-NG 상자에 든 팩 (리워크로 다시 나온다)
        self.rw = {"back": False, "ask": "", "fill": 0, "hint": 0, "kind": ""}      # R1 관제의 리워크 기억. hint: 허브가 아는 빈 칸 (0 = 모름 → 묻는다)
        self.coast: dict = {}
        self.esp: list = []                              # ESP32 가 적은 것 (횟수, mV, 판정)
        self.v = {"V1": 0, "V2": 0, "ESP": 0}
        self.stopped_at = None           # 정지한 때 (정지 뒤 움직임 검사)
        self.r3_time, self.r1_time, self.r2_time = self.r.randint(5, 9), self.r.randint(2, 4), self.r.randint(1, 3)
        self.moves: list[str] = []

    # ---- 자리 ----
    def at(self, zone: str, dev: str):
        x = ZONES[zone][2][dev]
        return next((p for p in self.packs if p.zone == zone and abs(p.x - x) <= HALF), None)

    def _belts(self) -> None:
        before = {id(p): (p.zone, p.x) for p in self.packs}
        for k in reversed(ORDER):
            m = self.m[k]
            fwd, length, _, stops = ZONES[k]
            on = m.get(fwd, 0)
            step = SPEED * (0.35 if k == "120" and m.get("Y122") else 1)
            here = sorted((p for p in self.packs if p.zone == k), key=lambda p: -p.x)
            self.coast[k] = 3 if m.get("Y124") else max(0, self.coast.get(k, 0) - 1)      # 거꾸로 돌다 꺼지면 관성으로 0.3초 더 (그래야 스토퍼 앞쪽에 선다)
            for p in reversed(here) if self.coast[k] and not on else ():       # 거꾸로 (리워크): 구역 앞끝을 넘으면 앞 구역의 뒤끝으로
                p.x -= step
                if p.x < 0:
                    i = ORDER.index(k)
                    if i:
                        p.zone, p.x = ORDER[i - 1], ZONES[ORDER[i - 1]][1] - 0.01
                    else:
                        p.x = 0.0
                        self.err.append(f"{p.name} 이 라인 앞으로 떨어짐")
            for p in here:
                if not on:
                    continue
                nx = p.x + step
                for y, sx in stops.items():                       # 올라온 스토퍼: 앞에 있으면 막힘
                    if m.get(y) and p.x <= sx and nx > sx:
                        nx = p.x
                ahead = [q.x for q in self.packs if q.zone == k and q is not p and q.x > p.x]
                if ahead and nx > min(ahead) - 2 * HALF:          # 앞 팩에 닿음
                    nx = max(p.x, min(ahead) - 2 * HALF)
                if nx >= length:
                    i = ORDER.index(k)
                    if i + 1 < len(ORDER):
                        q = [o.x for o in self.packs if o.zone == ORDER[i + 1]]
                        if q and min(q) < 2 * HALF:
                            continue
                        p.zone, p.x = ORDER[i + 1], 0.0
                    else:
                        self.packs.remove(p)
                        p.zone = "done"
                        f = self.servo["floor"]
                        if self.servo["busy"] or self.shelf[f]:
                            self.err.append(f"팔레트가 {'움직이는 선반' if self.servo['busy'] else f'이미 찬 {f}칸'}에 들어감")
                        self.shelf[f] = p.name
                    continue
                p.x = nx
        for k in ORDER:
            m = self.m[k]
            for dev, x in ZONES[k][2].items():
                m[dev] = int(any(p.zone == k and abs(p.x - x) <= HALF for p in self.packs))
        self.m["150"]["X0"] = int(self.m["150"].get("X101", 0) and self.m["150"].get("Y20", 0))       # 스토퍼 앞에 멈춘 하우징
        self.m["120"]["X0"] = int(any(p.zone == "120" and abs(p.x - 2.0) <= HALF for p in self.packs))
        self.m["120"]["X106"] = self.m["120"].get("Y120", 0)
        if self.stopped_at is not None and self.t - self.stopped_at > 6:
            moved = [p.name for p in self.packs if before.get(id(p)) not in (None, (p.zone, p.x))]
            if moved:
                self.moves.append(f"{self.t / 10:.1f}s 벨트가 {moved} 을 옮김")

    # ---- 로봇 셋 · 비전 둘 · 측정기 ----
    def _r1(self) -> None:
        m, s, w = self.m["150"], self.r1, self.rw
        if m.get("B15D"):
            w["back"] = True
        if s["busy"]:
            if s["halt"]:
                s["busy"], s["err"] = False, True
                m.update(M402=0, M404=1, D400=9)
                return
            N = 6 if m.get("M613") else 4
            if s["home"]:                                  # 마지막 셀까지 넣음 → 홈 → 5 (끝) → DONE. 그때까지 D152 는 4 (r1_qr_plc.py _cycle)
                s["home"] -= 1
                if s["home"] <= 0:
                    s.update(busy=False, slot=1, done=3, pack=None)
                    m.update(M402=0, D405=N, M403=1, D152=5)
                return
            now = w["fill"] if w["kind"] else s["slot"]
            m.update(D201=now, D152=min(now, 4))             # 5 는 끝이라서 6P 의 5 · 6번째도 4 로 적는다 (r1_qr_plc.py 615줄)
            s["left"] -= 1
            if s["left"] <= 0:
                p = self.at("150", "X101")
                s["ins"] += 1
                m["D206"] = s["ins"]
                if not p:
                    self.err.append(f"R1 이 빈자리에 셀을 놓음 (t={self.t})")
                else:
                    if p is not s["pack"]:
                        self.err.append(f"R1 이 하던 하우징이 아닌 {p.name} 에 이어서 넣음")
                        s["pack"] = p
                    p.cells += 1
                    if p.cells > N:
                        self.err.append(f"R1 이 {p.name} 에 셀을 또 넣음")
                s["slot"] += 1
                s["left"] = self.r1_time
                if w["kind"]:                              # 리워크: 빠진 칸 하나만
                    if p and w["fill"] != p.hole:
                        self.err.append(f"R1 이 {p.name} 의 {w['fill']}번 칸에 넣음 (빈 칸은 {p.hole}번)")
                    w.update(back=False, fill=0, hint=0, kind="")
                    s["slot"] = N + 1
                if s["slot"] > N:
                    s["home"] = 1 + self.r1_home
            return
        if s["done"]:                                    # DONE 은 START 가 꺼질 때까지
            s["done"] -= 1
            if s["done"] <= 0:
                if m.get("M401"):
                    s["done"] = 1
                else:
                    m["M403"] = m["D152"] = 0
            return
        m["M400"] = int(s["auto"] or s["busy"])                # R1 관제: 자동 운전이 꺼져 있으면 READY 도 끈다 → 래더가 START 를 주지 않는다
        if m.get("M401") and m.get("M101") and s["auto"] and not s["halt"] and not s["err"]:
            if w["back"] and not w["fill"]:
                if not w["hint"]:
                    w["ask"], s["err"] = "재투입으로 돌아온 하우징인데 어느 칸이 비었는지 모름", True
                    m.update(M404=1, D400=9)
                    return
                w["fill"] = w["hint"]
            if w["back"]:
                w["kind"] = "refeed"
            s.update(busy=True, left=self.r1_time)
            if s["slot"] == 1:
                s["pack"] = self.at("150", "X101")
            m.update(M402=1)

    def _r2(self) -> None:
        m, s = self.m["130"], self.r2
        if s["done"]:                                    # _wait_plc_done_ack
            s["done"] += 1
            if s["done"] > 6 and (not m.get("M421") and m.get("D710") != 3 or s["done"] > 150):
                s["done"] = 0
                m["M423"] = 0
                m["D251"] = 0
            return
        if s["busy"]:
            if s["abort"]:
                s.update(busy=False, err=True, home=False)
                if s["sync"]:
                    m.update(M422=0, M424=1, D420=9, D421=2)
                return
            s["left"] -= 1
            if s["left"] > 0:
                return
            s["step"] += 1
            s["left"] = self.r2_time
            if s["step"] == 3:
                s["grip"] = True
                m["D253"] = 1
            if s["step"] == 6:                           # 놓음
                p = self.at("130", "X100")
                if not p:
                    self.err.append(f"R2 가 빈자리에 뚜껑을 놓음 (t={self.t})")
                else:
                    p.lids += 1
                    if p.lids > 1:
                        self.err.append(f"R2 가 {p.name} 에 뚜껑을 또 덮음")
                s["grip"] = False
                m["D253"] = 0
            if s["step"] <= 6:
                if s["sync"]:
                    m["D251"] = s["step"]
                return
            s.update(busy=False, home=True, step=0)
            if s["sync"]:
                m.update(M422=0, M423=1, D421=1)
                s["done"] = 1
            return
        if m.get("M421") and m.get("M101") and not m.get("M424") and not m.get("M423"):
            self.r2_start(False)

    def r2_start(self, resume: bool) -> None:
        m, s = self.m["130"], self.r2
        s["abort"] = s["err"] = False
        if resume and s["grip"]:
            s["step"] = 3
        else:
            if s["grip"]:
                self.err.append("R2 가 물고 있던 뚜껑을 떨어뜨림")
                s["grip"] = False
            s["step"] = 1
        s["sync"] = bool(m.get("M101") and m.get("D710") == 3) if resume else True
        s.update(busy=True, left=self.r2_time, home=False)
        if s["sync"]:
            m.update(M424=0, D420=0, M422=1, D251=s["step"], D253=int(s["grip"]))

    def _r3(self) -> None:
        m, s = self.m["110"], self.r3
        if s["emg"]:                                     # 비상정지가 풀릴 때까지 그 자리
            if not m.get("M300"):
                s["emg"], s["quiet"] = False, 3
                m["M279"] = 0 if m.get("M279") else 0    # drop_stale
            return
        if m.get("M300"):
            if s["busy"]:
                s.update(busy=False, err=True)
                m.update(M442=0, M444=1, D440=10)
            s["emg"] = True
            return
        if s.get("quiet"):
            s["quiet"] -= 1
            return
        if m.get("M279"):
            if m.get("M266") or not m.get("M444"):
                m.update(M279=0, M444=0, D440=0)
                s["err"] = False
            return
        if s["done"]:
            if not m.get("M441"):
                s["done"] = 0
                m["M443"] = 0
            return
        if s["busy"]:
            s["left"] -= 1
            if s["left"] > 0:
                return
            s["step"] += 1
            s["left"] = self.r3_time
            if s["code"] == 201:                         # 리워크: 팔레트를 벨트에 놓고, R-NG 상자의 팩을 그 위에
                if s["step"] == 2 and not self.rng:
                    s.update(busy=False, err=True)
                    m.update(M442=0, M444=1, D440=6)
                elif s["step"] == 3:
                    old = self.rng.pop()
                    if getattr(self, "known", False):
                        self.rw["hint"] = old.hole
                    p = Pack(old.name + "r", "ok")
                    p.zone, p.x, p.cells, p.hole = "120", 2.3, 3, old.hole      # .120 벨트 끝 (r3_gripper CONVEYOR_PALLET_DROP: 집는 자리에서 711 mm 뒤). .110 은 거꾸로 돌지 않는다
                    self.packs.append(p)
                    m["D165"] = len(self.rng)
                elif s["step"] == 4:
                    s.update(busy=False, job=None, done=1)
                    m.update(M442=0, M443=1)
                return
            if s["step"] == 2:                           # 집음
                p = self.at("110", "X101")
                if not p or p.at_r3:
                    self.err.append(f"R3 가 빈자리를 집음 (t={self.t})")
                    s.update(busy=False, err=True)
                    m.update(M442=0, M444=1, D440=1)
                    return
                p.at_r3, s["pack"] = True, p
                s["job"] = {"code": s["code"], "op": 0, "holding": True}
            elif s["step"] == 3:                         # 놓음
                self.sorted.append((s["pack"].name, s["pack"].want, s["job"]["code"]))
                s["pack"].got = s["job"]["code"]
                if s["job"]["code"] == 103:
                    self.rng.append(s["pack"])
                    m["D165"] = len(self.rng)
                s["job"] = {"code": s["job"]["code"], "op": 1, "holding": False}
            elif s["step"] == 4:                         # 집에 옴
                m["D441"] = s["code"]
                s.update(busy=False, job=None, done=1)
                m.update(M442=0, M443=1)
            return
        if m.get("M441") and m.get("M101") and not s["err"]:
            hold = s["job"] and s["job"]["holding"]
            s.update(busy=True, left=self.r3_time, step=2 if hold else 1, code=s["job"]["code"] if hold else m.get("D312", 0))
            m.update(M444=0, D440=0, M442=1)                 # common.Station.do_cycle: 시작할 때 ERROR · 코드를 지운다

    def _others(self) -> None:
        a, b, c = self.m["140"], self.m["130"], self.m["120"]
        a["M465"] = b["M465"] = self.t // 10 % 2
        c["D804"] = self.t // 5
        for k, m, trig, done, res, dev, zone in (("V1", a, "M460", "M461", "M121", "X102", "140"), ("V2", b, "M462", "M463", "M122", "X101", "130")):
            if self.v[k] < 0:                            # 완료 0.1초
                m[done] = 0
                self.v[k] = 0 if not m.get(trig) else -1
            elif m.get(trig):
                self.v[k] += 1
                if self.v[k] >= 8:
                    p = self.at(zone, dev)
                    if p:
                        ok = p.want not in ("vis", "miss") if k == "V1" else p.want != "lid" and p.lids == 1
                        if k == "V1":
                            m["M467"] = int(p.want == "miss")
                            if p.cells != (6 if self.m["150"].get("M613") else 4):
                                ok = False
                        m[res] = int(ok)
                        m[done] = 1
                        self.v[k] = -1
            else:
                self.v[k] = 0
        if c.get("D800") == 1:
            self.v["ESP"] += 1
            if self.v["ESP"] == 9:
                p = next((p for p in self.packs if p.zone == "120" and abs(p.x - 2.0) <= HALF), None)
                if p and c.get("Y120"):
                    six = self.m["150"].get("M613")
                    n = c.get("D801", 0) + 1
                    c.update(D803=2 if p.want == "volt" else 1, D802=((20900 if six else 14120) if p.want == "volt" else (22180 if six else 15020)) + n * 7 % 90)      # 팩마다 조금씩 다르게
                    c["D801"] = n
                    self.esp.append((n, c["D802"], c["D803"]))
        else:
            self.v["ESP"] = 0
        m, s = self.m["110"], self.servo                 # 승강기
        if m.get("Y84"):
            s["busy"] = 0
        if m.get("Y90") and not s.get("y90"):
            s["busy"], s["to"] = 25, m.get("U8\\G1500", 3)
        s["y90"] = m.get("Y90", 0)
        m["X94"] = 0
        if s["busy"]:
            s["busy"] -= 1
            if not s["busy"]:
                m["X94"], s["floor"] = 1, s["to"]
        m["X8C"] = int(s["busy"] > 0)
        raw = round((379.2888, 317.3481, 258.7185)[s["floor"] - 1] * 10000) + (90000 if s["busy"] else 0)
        s["raw"] = (raw & 0xFFFF, raw >> 16)

    def scan(self) -> None:
        self.t += 1
        self._belts()
        self._r1(); self._r2(); self._r3(); self._others()
        for p in self.ps.values():
            p.scan()
        self.m["110"].update(D703=self.servo["raw"][0], D704=self.servo["raw"][1])
        self.link(self.ps)
        if self.stopped_at is not None and self.t - self.stopped_at > 8:
            for k, dev, n in (("120", "Y120", "측정 실린더"),):
                if self.m[k].get(dev):
                    self.moves.append(f"{self.t / 10:.1f}s {n} 켜짐")
            if self.servo["busy"]:
                self.moves.append(f"{self.t / 10:.1f}s 승강기 움직임")
            if self.r1["busy"] or self.r2["busy"] or self.r3["busy"]:
                self.moves.append(f"{self.t / 10:.1f}s 로봇 움직임")

    def run(self, s: float, each=None) -> None:
        for _ in range(int(s * 10)):
            self.scan()
            if each:
                each()

    def press(self, k: str, dev: str) -> None:
        self.m[k][dev] = 1
        self.run(0.5)
        self.m[k][dev] = 0

    def start(self) -> None:
        for k in ("140", "130", "150"):
            self.press(k, "M106")
        self.run(1)

    def add(self, name: str, want: str) -> Pack:
        p = Pack(name, want)
        self.packs.append(p)
        return p


WANT = {"ok": 101, "volt": 102, "vis": 102, "lid": 102, "miss": 103}


class SimIO:
    """line_ctl 이 보는 PLC. 서버처럼 0.2초 묵은 값을 읽고, 쓰기는 바로 닿는다"""

    def __init__(self, line: Line, read: dict, write: dict, lag: int = 2):
        self.line, self.read, self.write, self.lag = line, read, write, lag
        self.hist: list[dict] = []
        self.tick()

    def tick(self) -> None:
        self.hist.append({(p, d): self.line.m[KEY[p]].get(d, 0) for p, ds in self.read.items() for d in ds})
        del self.hist[:-self.lag - 1]

    def get(self, plc: str, dev: str):
        assert dev in self.read[plc], (plc, dev, "읽기 표에 없음")
        return self.hist[0][plc, dev]

    def put(self, plc: str, dev: str, vals: list) -> bool:
        n = int(dev[1:], 16) if dev[0] in "XY" else int(dev[1:])
        for i, v in enumerate(vals):
            d = dev[0] + (f"{n + i:X}" if dev[0] in "XY" else str(n + i))
            assert v in self.write[plc].get(d, ()), (plc, d, v, "쓰기 표에 없음")
            self.line.m[KEY[plc]][d] = v
        return True


class SimArms:
    """긴빠이모듈 대신. ask 는 0.3초 뒤에 답한다"""

    def __init__(self, line: Line, link=("R1", "R2", "R3")):
        self.line, self.q, self.linked = line, [], set(link)

    def info(self, r: str):
        if r not in self.linked:
            return None
        if r == "R3":
            j = self.line.r3["job"]
            return {"job": j and {**j, "placed": not j["holding"] and j["op"] >= 1}}
        if r == "R2":
            return {"grip": self.line.r2["grip"]}
        return {"halt": self.line.r1["halt"]}

    def ask(self, r: str, act: str) -> dict:
        b = {"done": False, "ok": False, "msg": "", "t": self.line.t / 10}
        if r not in self.linked:
            b.update(done=True, msg="연결 안 됨")
        elif act == "stop":                              # 정지는 바로
            self._do(r, act, b)
        else:
            self.q.append([3, r, act, b])
        return b

    def tick(self) -> None:
        for x in list(self.q):
            x[0] -= 1
            if x[0] <= 0:
                self.q.remove(x)
                self._do(*x[1:])

    def _do(self, r: str, act: str, b: dict) -> None:
        L, m1 = self.line, self.line.m["150"]
        ok, msg = True, ""
        if r == "R1":
            s = L.r1
            if act == "stop":
                s["halt"], s["was_auto"], s["auto"] = True, s["auto"], False
            elif act in ("resume", "auto"):
                s["halt"], s["auto"] = False, True
                if act == "resume":
                    s["err"] = False
                    m1.update(M404=0, D400=0)
            elif act == "fresh" and getattr(self, "old", False):
                ok, msg = False, "R1 관제가 옛 판"
            elif act == "fresh":
                s.update(slot=1, err=False, pack=None, home=0)
                m1.update(M404=0, D400=0)
        elif r == "R2":
            s = L.r2
            if act == "stop":
                if s["busy"]:
                    s["abort"] = True
            elif act == "resume":
                if s["busy"]:
                    ok, msg = False, "이미 도는 중"
                else:
                    L.r2_start(True)
            elif act == "home":
                s.update(home=True, err=False)
            elif act == "fresh":
                s.update(err=False)
                L.m["130"].update(M424=0, D420=0)
        b.update(done=True, ok=ok, msg=msg, t=L.t / 10)
