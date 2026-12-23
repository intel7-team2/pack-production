"""라인 전체 정지 · 이어서 돌리기 · 처음 상태로 (V4.3, 12/22).

세 가지 일을 한 파일에 모았다. PLC는 io 로만, 로봇 PC는 arms 로만 만진다 → 실제 래더 CSV를 돌리는 시뮬레이터(test_line_ctl.py)가
같은 코드를 그대로 시험한다. 일은 전부 '한 걸음씩'(제너레이터)이라 서버에서는 스레드가, 시험에서는 래더 스캔이 밀어 준다.

정지      다섯 PLC의 운전 비트 M101 을 0 으로 (0 만 쓴다. 래더의 RST M101 과 같다) + 로봇 셋 + 측정 실린더 올림 + 승강기 축 정지.
          운전 정지 버튼(M107)을 쓰지 않는 까닭: .140 은 단계 D700 을, .150 은 하우징 잡음 M202 를 지워서 이어서 돌릴 수 없게 된다.
          풀 때까지 지켜보다가 누가 현장 시작 버튼을 눌러 다시 돌면 또 세운다.
          stop(rest=True) = '전체 정지' 의 끝. 로봇 셋이 하던 것을 끝내고 쉬는 때 같은 길로 벨트만 세운다 (팔은 세우지 않는다).
          12/23 09:43 부터 .150 이 서면 .120 · .110 도 따라 서고, .110 은 서면 팩 기억을 지운다 → R1 구간만 M107 로 세우는 길이 없어졌다.
이어서    M101 이 꺼질 때 래더가 스스로 지우는 기억만 되돌려 놓고 시작한다.
            .150 M205 · .120 M139 · .110 M102~M104 · M730 · M470 · M471 (D312 는 남고, 앞 센서가 켜져 있으면 D724 로 다시 넣는다)
            측정 실린더를 올리려고 지운 .120 M130~M132
          로봇이 일을 마친 신호(DONE)를 래더가 멈춰 있어 못 본 경우도 대신 넣는다 (안 넣으면 같은 팩에 셀 · 뚜껑을 또 넣는다).
처음      벨트를 비운 뒤, 켠 직후와 같게: 단계 · 팩 기억 · 판정 · 알람을 지운다. 남기는 것 = 자재 수량 · 생산 수량 · 4P/6P · 서보 원점.

근거 래더: .150 12-22 · .140 12-21 최종 · .130 12-22 · .120 12-23 STOP · .110 12-22 ESTOP. 래더가 바뀌면 test_line_ctl.py 를 다시 돌린다.
  .110 은 12/22 19:42 부터 M300 이 켜져 있으면 벨트가 서고 팩 기억이 지워진다 (정지 줄에 OR M300) → 벨트를 켜기 전에 M300 을 먼저 풀고,
  그동안 R3 는 M444(로봇 ERROR)로 잡아 둔다: START 가 막히고 스토퍼는 팩을 붙잡고 있다. D440 = 0 이면 화면이 잡아 둔 것, 1 ~ 10 이면 R3 스스로 낸 에러 (R3 는 코드를 먼저 쓴다).
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from .keep import drop, has, load, save

log = logging.getLogger("panel.line")

PLCS = ("r1", "v1", "r2", "vt", "main")
NAME = {"r1": "셀 투입", "v1": "비전 1", "r2": "뚜껑 결합", "vt": "전압 측정", "main": "분류"}
CODES = (101, 102, 103, 111, 112, 113)            # .110 작업 코드 (판정). D724 를 되돌릴 때 이 값만

# 읽는 번지 (서버가 태그로 더한다)
READ = {
    "r1": ["M101", "M10", "M202", "M204", "M205", "M206", "M207", "M304", "M301", "M400", "M401", "M402", "M403", "M404", "M410", "M612", "M613",
           "X100", "X101", "D400", "D405"],
    "v1": ["M101", "M102", "M520", "M526", "M529", "M531", "X102", "D700", "D153"],
    "r2": ["M101", "M102", "M300", "M421", "M422", "M423", "M424", "M526", "M527", "M528", "M529", "X100", "X101", "D251", "D253", "D420", "D710"],
    "vt": ["M101", "M10", "M11", "M126", "M127", "M130", "M131", "M132", "M133", "M134", "M135", "M136", "M138", "M139", "M145", "M146", "M300", "M316",
           "X0", "X101", "X106", "Y120", "D312", "D800"],
    "main": ["M101", "M10", "M102", "M103", "M104", "M300", "M440", "M441", "M442", "M443", "M444", "M450", "M451", "M470", "M471", "M700", "M703", "M722", "M730",
             "X100", "X101", "X102", "X8C", "D312", "D440", "D720", "D724"],
}
_01, _0 = (0, 1), (0,)
# 쓰는 번지와 쓸 수 있는 값. 이 표 밖은 서버가 거부한다. 운전 비트 M101 은 0 만 (화면이 라인을 직접 돌리는 일은 없다. 시작은 M106 으로 래더가)
WRITE = {
    "r1": {"M101": _0, "M10": _01, "M106": _01, "M141": _01, "M202": _01, "M205": _01, "M207": _01, "M410": _01, "M204": _0, "M206": _0},
    "v1": {"M101": _0, "M106": _01, "M141": _01, "M520": _0, "M526": _0, "M529": _0, "M531": _0, "D700": _0, "D153": _0},
    "r2": {"M101": _0, "M106": _01, "M141": _01, "M423": _01, "M424": _0, "M526": _0, "M527": _0, "M528": _0, "M529": _0,
           "D153": _0, "D154": _0, "D155": _0, "D253": _0, "D420": _0, "D710": _0},
    "vt": {"M101": _0, "M10": _01, "M11": _01, "M141": _01, "M126": _0, "M127": _0, "M130": _01, "M131": _01, "M132": _01, "M133": _0, "M134": _0, "M135": _0, "M136": _0,
           "M138": _0, "M139": _01, "M145": _0, "M146": _0, "M300": _0, "D306": _0, "D312": _0, "D800": _0},
    "main": {"M101": _0, "M10": _01, "M141": _01, "M274": _01, "M279": _01, "M300": _01, "M102": _01, "M103": _01, "M104": _01, "M470": _01, "M471": _01, "M720": (1,),
             "M703": _0, "M722": _0, "M730": _01, "Y84": _01, "M444": _01, "D440": _0, "D312": (0,) + CODES, "D720": _0, "D724": (0,) + CODES},
}
# '처음 상태로' 가 0 으로 만드는 것
ZERO = {
    "r1": ["M207", "M202", "M204", "M205", "M206", "M410"],
    "v1": ["D700", "D153", "M520", "M526", "M529", "M531"],
    "r2": ["D710", "D153", "D154", "D155", "D420", "M424", "M526", "M527", "M528", "M529"],
    "vt": ["D800", "M126", "M127", "M130", "M131", "M132", "M133", "M134", "M135", "M136", "M138", "M139", "M145", "M146", "M300", "D306", "D312"],
    "main": ["D724", "D312", "D720", "M703", "M722"],
}
# 자리마다 팩을 보는 센서. 비웠는지 · 정지한 사이에 빠졌는지 본다
SENSE = [("r1", "X100", "R1 입구"), ("r1", "X101", "R1 자리"), ("v1", "X102", "비전 1 자리"), ("r2", "X100", "R2 뚜껑 자리"), ("r2", "X101", "비전 2 자리"),
         ("vt", "X101", "전압 측정 앞"), ("main", "X100", "R3 앞"), ("main", "X101", "R3 자리"), ("main", "X102", "팔레트 선반 입구")]

# 스토퍼에 서 있던 팩: (PLC, 정지한 순간 서 있었나, 센서, 이름)
STAND = [("r1", lambda w: w.get("M202"), "X101", "R1 자리"), ("v1", lambda w: w.get("D700") in (1, 2, 3), "X102", "비전 1 자리"),
         ("r2", lambda w: w.get("D710") in (2, 3), "X100", "R2 뚜껑 자리"), ("r2", lambda w: w.get("D710") in (5, 6, 7) and not w.get("M526"), "X101", "비전 2 자리"),
         ("vt", lambda w: w.get("M132"), "X0", "전압 측정 자리"), ("main", lambda w: w.get("M103") and not w.get("M104"), "X101", "R3 자리")]

WORK = (("R1", "r1", "M402"), ("R2", "r2", "M422"), ("R3", "main", "M442"))      # 로봇이 일하는 중


class LineCtl:
    def __init__(self, io, arms, store: Path | None = None, clock=time.time):
        """io.get(plc, dev) → 지금 값(연결 없으면 None) · io.put(plc, dev, [값…]) → True / False
        arms.ask(로봇, 일) → 답을 담을 상자 {"done": bool, "ok": bool, "msg": str} (바로 돌아온다) · arms.info(로봇) → 상태 dict 또는 None"""
        self.io, self.arms, self.store, self.clock = io, arms, store, clock
        self.on = False                      # 정지 중
        self.rest = False                    # 그 정지가 '전체 정지' 임 (로봇은 쉬고 있고 벨트만 세움)
        self.keep: dict[str, dict] = {}      # 되돌릴 기억 (PLC마다). 하나 되돌릴 때마다 지운다
        self.was: dict[str, dict] = {}       # 정지한 순간의 값
        self.worked: set[str] = set()        # 정지할 때 · 그 뒤에 일하던 로봇
        self.arm: dict[str, dict] = {}       # 로봇 정지 답
        self.cyl = self.axis = False         # 이번 정지에서 실린더를 올렸나 · 승강기에 축 정지 신호를 켜 두었나
        self.seat: list = []                 # 멈췄을 때 스토퍼에 서 있던 팩 [PLC, 센서, 이름]
        self.lost = False                    # PLC는 정지 중인데 이 서버에 정지한 순간의 기억이 없음 → 이어서 못 함
        self.slip = False                    # 멈춘 사이에 팩 순서가 섞였을 수 있음 → 이어서 못 함
        self.r1_off = False                 # R1 의 자동 운전을 화면이 꺼 두었음 → 이어서 돌릴 때 다시 켠다
        self.fresh = False                   # 처음 상태로 만든 뒤 (이어 갈 것이 없음)
        self.gen, self.what = None, ""
        self.rack = None                     # 팔레트 선반 (rack.py). 이어서 돌릴 때 선반이 제자리에 온 뒤 R3 를 푼다
        self.steps: list[dict] = []          # 화면에 보일 진행 {"name", "st": run·ok·bad, "msg"}
        self.msg = ""
        self._load()

    # ---- 밀어 주기 ----
    def step(self) -> None:
        """0.03 ~ 0.1초마다 부른다"""
        if not self.gen:
            return
        try:
            next(self.gen)
        except StopIteration:
            self.gen = None
        except Exception as e:  # noqa: BLE001 — 하다가 오류: 멈춘 채로 두고 알린다
            log.exception("라인 %s 오류", self.what)
            self.msg, self.gen = f"오류: {e}", None
            if self.on:
                self._run("watch", self._watch())

    def _run(self, what: str, gen) -> None:
        if self.gen:
            self.gen.close()
        self.what, self.gen = what, gen

    @property
    def doing(self) -> str:
        return self.what if self.gen and self.what in ("go", "reset", "open") else ""

    # ---- 저장 (서버가 다시 켜져도 이어서 돌릴 수 있게) ----
    def _save(self) -> None:
        if not self.store:
            return
        try:
            if self.on:
                save(self.store, json.dumps({"keep": self.keep, "was": self.was, "worked": sorted(self.worked), "fresh": self.fresh, "slip": self.slip, "rest": self.rest, "r1_off": self.r1_off, "seat": self.seat,
                                             "arm": sorted(r for r, a in self.arm.items() if a["ok"])}))
            else:
                drop(self.store)
        except OSError as e:
            log.warning("정지 기억 저장 실패: %s", e)

    def _load(self) -> None:
        try:
            d = json.loads(load(self.store)) if self.store and has(self.store) else None
        except Exception as e:  # noqa: BLE001
            log.warning("정지 기억 읽기 실패: %s", e)
            d = None
        self._run("boot", self._boot(d))

    def _boot(self, d):
        """서버를 켰을 때: PLC가 아직 정지 중(.110 M300 = 1)일 때만 정지를 이어받는다.
        기억 파일만 보고 세우면, 정지 중에 서버가 꺼지고 사람이 라인을 돌려 놓은 뒤 서버를 켜는 순간 도는 라인이 선다."""
        while self.g("main", "M300") is None:
            yield
        rest = bool(d and d.get("rest"))
        if rest:                                               # 전체 정지로 세워 두고 서버를 껐다 켬: 끌 때 M300 을 풀어 두었다 (서버 없이도 현장에서 켤 수 있게) → 벨트 다섯이 다 서 있으면 그대로 이어받는다
            yield from self._wait(lambda: all(self.g(p, "M101") is not None for p in PLCS), 20.0)
            rest = all(self.g(p, "M101") == 0 for p in PLCS)
        if not (self.g("main", "M300") or rest) or any(self.g(p, "M101") for p in PLCS):      # 벨트가 도는데 M300 만 켜져 있으면 'R3 정지' 로 세워 둔 것
            if d:
                log.warning("지난 정지 기억은 버림 (PLC는 정지 중이 아님)")
                self._save()
            for p, dev in (("r1", "M10"), ("vt", "M10"), ("vt", "M11"), ("main", "M10")):      # 지난번에 켜 둔 채 꺼졌으면 끈다
                if self.g(p, dev):
                    self.put(p, dev, 0)
            if self.g("main", "M300"):                         # V4.4 까지의 'R3 정지' 는 M300 을 켜 두었다. 새 래더에서는 그 신호가 분류 벨트까지 세운다 → R3 만 잡는 것으로 바꾼다
                self.r3_hold(True)
                self.put("main", "M300", 0)
            return
        self.on = True
        if d:
            self.keep, self.was, self.worked, self.fresh, self.slip = d["keep"], d["was"], set(d["worked"]), d["fresh"], d.get("slip", False)
            self.seat, self.rest, self.r1_off = d.get("seat", []), rest, d.get("r1_off", False)
            self.arm = {r: {"done": True, "ok": True, "msg": "", "t": self.clock()} for r in d.get("arm", [])}
        else:
            self.lost = True
        yield from self._watch()

    # ---- 도우미 ----
    def g(self, plc: str, dev: str):
        return self.io.get(plc, dev)

    def put(self, plc: str, dev: str, *vals: int) -> bool:
        return self.io.put(plc, dev, list(vals))

    # ---- R3 만 잡아 두기 (벨트 · 팩 기억은 그대로). 래더: START M441 = … /M444, 스토퍼는 M444 가 켜져 있으면 안 내려간다
    def r3_held(self) -> bool:
        return bool(self.g("main", "M444")) and self.g("main", "D440") == 0

    def r3_error(self) -> bool:
        """R3 프로그램이 스스로 낸 에러"""
        return bool(self.g("main", "M444")) and self.g("main", "D440") != 0

    def r3_hold(self, on: bool) -> None:
        if on and not self.r3_error():
            self.put("main", "D440", 0)
            self.put("main", "M444", 1)
        elif not on and self.r3_held():
            self.put("main", "M444", 0)

    def _wait(self, cond, s: float):
        """cond() 가 참이 되면 True, s 초 지나면 False"""
        end = self.clock() + s
        while self.clock() < end:
            if cond():
                return True
            yield
        return bool(cond())

    def _sleep(self, s: float):
        end = self.clock() + s
        while self.clock() < end:
            yield

    def _row(self, name: str, st: str, msg: str = "") -> dict:
        r = next((x for x in self.steps if x["name"] == name), None)
        if not r:
            r = {"name": name}
            self.steps.append(r)
        r.update(st=st, msg=msg)
        return r

    # ================================================================ 정지
    def stop(self, rest: bool = False) -> None:
        """누르는 즉시: 로봇 → 스토퍼 붙잡기 → 운전 비트. 여기서 곧바로 쓰고, 확인은 뒤에서 이어서"""
        g = self.g
        if rest and (self.on or self.doing):
            return
        if self.on and self.doing != "go" and self.what != "boot":      # 이미 서 있다 (또 누름 · 처음 상태로 만드는 중): 정지만 다시 보내고 하던 것은 둔다
            was_rest, self.rest = self.rest, False
            for p in PLCS:
                self.put(p, "M101", 0)
            if was_rest:                                       # 전체 정지로 서 있던 것을 긴급 정지로: 팔도 세운다
                self._save()
            if self.doing not in ("reset", "open"):
                self.put("main", "M300", 1)
                for r in ("R1", "R2"):
                    if not (self.arm.get(r) or {}).get("ok"):
                        self.arm[r] = self.arms.ask(r, "stop")
            return
        first = not self.on
        busy_with = self.doing == "go"
        self.on, self.fresh, self.rest = True, self.fresh and not first, rest
        self.arm = {} if rest else {r: self.arms.ask(r, "stop") for r in ("R1", "R2")}
        self.put("main", "M300", 1)
        if first or busy_with:
            for p in PLCS:                       # 정지 직전 값. 이어서 돌리던 중이었으면 아직 못 되돌린 것이 남아 있다 → 그것이 이긴다
                self.was[p] = {d: g(p, d) for d in READ[p]}
            self._remember()
            self.worked = {r for r, p, d in WORK if g(p, d)}
        w = self.was
        # 스토퍼: M101 이 꺼지면 같이 내려가는 것(.150 · .110)과, 실린더를 올리려고 기억을 지우면 내려가는 것(.120)을 시험용 비트 M10(정지 중에만 듣는다)으로 잡아 둔다
        if w["r1"].get("M202"):
            self.put("r1", "M10", 1)
        if w["main"].get("M103") and not w["main"].get("M104"):
            self.put("main", "M10", 1)
        if w["vt"].get("M131") and not w["vt"].get("M134"):
            self.put("vt", "M10", 1)
        self.put("vt", "M11", 0)                               # 시험 창에서 내려 둔 실린더 (서 있을 때만 듣는 비트라, 안 끄면 서는 순간 내려온다)
        for p in PLCS:
            self.put(p, "M101", 0)
        self.cyl = False
        self._cylinder(w["vt"].get)
        self._lifter()
        self.steps, self.msg, self.seat = [], "", []
        self._save()
        self._run("stop", self._stop())

    def _firm(self) -> None:
        """전체 정지로 서 있던 것을 팔까지 세운 것으로 바꾼다. 로봇 PC 의 중계는 스스로 세운 로봇에게만 '지우기 · 홈 · 이어서 · 열기' 를 시켜 주기 때문 (로봇은 쉬고 있어 움직이지 않는다)"""
        if self.rest:
            self.stop()

    def _armed(self):
        yield from self._wait(lambda: all(a["done"] for a in self.arm.values()), 8.0)

    def _remember(self) -> None:
        w, k = self.was, self.keep
        new = {
            "r1": {"M205": w["r1"].get("M205")},
            "vt": {"M139": w["vt"].get("M139")},
            "main": {d: w["main"].get(d) for d in ("M102", "M103", "M104", "M730", "M470", "M471")},
        }
        if w["main"].get("M102") and w["main"].get("D312") in CODES:
            new["main"]["D312"] = w["main"]["D312"]
        for p, d in new.items():
            old = k.setdefault(p, {})
            for dev, v in d.items():
                if v:
                    old[dev] = v

    def _stop(self):
        g, t0 = self.g, self.clock()
        while self.clock() - t0 < 1.0:                         # 막 보낸 팩 신호(B120)가 뒤늦게 닿으면 래더가 .120 · .110 을 다시 켠다 → 읽어 보지 않고 0.6초 동안 되풀이해 끈다
            for p in PLCS:
                if self.clock() - t0 < 0.6 or g(p, "M101"):
                    self.put(p, "M101", 0)
            self._cylinder(lambda d: g("vt", d))
            self._lifter()
            self._arms_again()
            yield
        # 스토퍼에 서 있는 팩을 적어 둔다. 선 뒤의 값으로 본다 (정지 직전 값은 묵어 있어, 막 떠난 팩을 서 있는 것으로 본다). .110 은 서면 기억이 지워져 직전 값으로
        self.seat = [[p, d, n] for p, here, d, n in STAND if g(p, d) and here(self.was[p] if p == "main" or (p == "vt" and self.cyl) else {x: g(p, x) for x in READ[p]})]
        self._save()
        yield from self._watch()

    def _cylinder(self, v) -> None:
        """측정 실린더를 바로 올린다. 팩이 측정 자리에 있으면(M132) 그 기억을 지워야 올라간다. 기억은 따로 두었다가 이어서 돌릴 때 되돌린다 (다시 잰다).
        오는 중인 팩(M130 만)은 그대로 둔다: 벨트가 서 있으면 측정 자리에 못 닿으니 실린더가 내려오지 않는다. M138 = 뚜껑 없는 NG 팩: 재지 않고 지나간다"""
        if self.cyl or not v("M132") or v("M134") or v("M138"):
            return
        self.cyl = True
        self.keep.setdefault("vt", {})["M130"] = [1, 1, 1]
        self.put("vt", "M10", 1)                               # 기억을 지우면 스토퍼도 내려간다 → 붙잡아 둔다
        self.put("vt", "D800", 0)
        self.put("vt", "M130", 0, 0, 0, 0)
        self._save()

    def _arms_again(self) -> None:
        """로봇 정지가 안 들었으면 다시. 정지를 받은 바로 뒤에 (운전 비트가 꺼지기 전의) START 를 보고 새 사이클을 시작하는 수가 있다 → 일하는 중(BUSY)이면 0.5초마다 또 세운다"""
        now = self.clock()
        for r, p, d in WORK[:2]:
            a = self.arm.get(r)
            if a and a["done"] and ((not a["ok"] and now - a.get("t", 0) > 3.0 and self.arms.info(r) is not None) or (a["ok"] and self.g(p, d) and now - a.get("t", 0) > 0.5)):
                self.arm[r] = self.arms.ask(r, "stop")

    def _lifter(self) -> None:
        """승강기가 층을 옮기는 중이면 설 때까지만 축 정지 신호 (계속 켜 두지 않는다)"""
        busy = bool(self.g("main", "X8C"))
        if busy or self.axis:
            self.axis = busy
            self.put("main", "Y84", int(busy))

    def _r3_code(self) -> None:
        """R3 앞 팩의 판정을 잃지 않게. 래더는 팩이 앞 센서에 닿을 때 D724 를 D312 로 옮기고 D724 를 지운다.
        정지하는 순간(읽은 값은 0.2초쯤 묵어 있다)이나 멈춘 사이 누가 현장 시작을 누른 때에 그 일이 일어났으면 기억에 넣고,
        앞 센서에 걸린 팩은 판정을 D724 에 다시 넣어 둔다 (안 그러면 시작하는 순간 0 이 D312 로 넘어가 '판정 없는 팩' 이 된다)"""
        g, w, m = self.g, self.was.get("main", {}), self.keep.setdefault("main", {})
        if not m.get("M102") and w.get("D724") in CODES and g("main", "D724") == 0 and g("main", "D312") in CODES:
            m.update(M102=1, M730=1, D312=g("main", "D312"))
            self._save()
        if m.get("D312") and not m.get("M104") and g("main", "X100") and g("main", "D724") == 0 and not g("main", "M101"):
            self.put("main", "D724", m["D312"])

    def _watch(self):
        """풀 때까지: 다시 돌면 세우고, 로봇이 언제 일을 마쳤는지 본다"""
        g, held = self.g, None
        while self.on:
            now = sorted(r for r, a in self.arm.items() if a["ok"])
            if now != held:                                    # 어느 로봇을 세웠는지도 남긴다 (서버가 다시 켜지면 그 로봇을 풀어야 한다)
                held = now
                self._save()
            for p in PLCS:
                if g(p, "M101"):
                    self.put(p, "M101", 0)
                    if p == "vt" and "M130" in self.keep.get("vt", {}):
                        self.slip = True                       # 측정 팩의 기억을 지운 사이에 전압 판넬 시작을 누름 → R2 가 '비었다' 고 보고 다음 팩을 보낸다
                        self._save()
            if not self.fresh:
                self._r3_code()
            self._lifter()
            if not g("main", "M300") and g("main", "M300") is not None:
                self.put("main", "M300", 1)
            for r, p, d in WORK:
                if g(p, d) and r not in self.worked:
                    self.worked.add(r)
                    self._save()
            self._arms_again()
            yield

    # ================================================================ 화면에 보일 것
    def rows(self) -> list[dict]:
        """구역마다 벨트 · 로봇이 정말 섰는지. st: stop · run · off(연결 안 됨) · none(없음)"""
        g, out = self.g, []
        for p in PLCS:
            r = g(p, "M101")
            row = {"k": p, "name": NAME[p], "belt": "off" if r is None else "run" if r else "stop"}
            if p in ("r1", "r2"):
                n = "R1" if p == "r1" else "R2"
                a, i = self.arm.get(n), self.arms.info(n)
                busy = g(p, "M402" if p == "r1" else "M422")
                if self.on:
                    row["arm"] = "wait" if a and not a["done"] else "stop" if a and a["ok"] or self.rest and not busy else "free" if busy else "nolink"
                    row["why"] = "" if not a or a["ok"] else a["msg"]
                else:
                    row["arm"] = "off" if i is None else "run"
            elif p == "main":
                row["arm"] = "off" if r is None else ("stop" if g(p, "M300") and not g(p, "M442") else "wait") if self.on else "run"
            elif p == "vt":
                row["arm"] = "off" if r is None else ("wait" if g(p, "Y120") else "stop") if self.on else "run"      # 측정 실린더
            out.append(row)
        return out

    def holding(self) -> list[dict]:
        """로봇이 손에 들고 있는 것 (처음 상태로 만들기 전에 사람이 빼야 하는 것)"""
        out = []
        i = self.arms.info("R2") or {}
        if self.g("r2", "D253") or i.get("grip"):
            out.append({"k": "R2", "text": "R2 가 뚜껑을 물고 있음"})
        i = self.arms.info("R3") or {}
        if (i.get("job") or {}).get("holding"):
            out.append({"k": "R3", "text": "R3 가 팩을 들고 있음"})
        i = self.arms.info("R1") or {}
        if i.get("man_held"):
            out.append({"k": "R1", "text": "R1 이 손으로 집은 셀을 들고 있음 · R1 관제에서 되돌리기"})
        return out

    def on_belt(self) -> list[str]:
        return [n for p, d, n in SENSE if self.g(p, d)]

    def need(self) -> dict:
        """이어서 돌리기 전에: bad = 이어서 못 함(까닭), ask = 사람이 확인할 것"""
        g, bad, ask = self.g, [], []
        off = [NAME[p] for p in PLCS if g(p, "M101") is None]
        if off:
            bad.append({"t": " · ".join(off) + " PLC 연결 안 됨 · 정지만 풀고 현장 버튼으로", "reset": False})
        if g("r1", "M612") == 0 and g("r1", "M613") == 0:
            bad.append({"t": "4P · 6P 먼저 고르기", "reset": False})
        if g("r2", "M300"):
            bad.append({"t": "R2 현장 비상정지 버튼 풀기", "reset": False})
        if g("vt", "M300"):                                   # .120 판넬의 정지(X103)는 스스로 물고 있다. 화면이 까닭도 묻지 않고 풀지 않는다
            ask.append("전압 판넬의 정지를 누른 까닭을 치웠음")
        if not self.fresh:
            r3_put = self._r3_put()
            for p, d, n in self.seat:                   # 스토퍼에 서 있던 팩이 그대로 있나 (지나가던 팩은 센서로 알 수 없다)
                if p == "main" and r3_put:              # R3 가 이미 상자에 놓았다: 남은 것은 빈 팔레트
                    continue
                if g(p, d) == 0:
                    bad.append({"t": f"{n} 팩이 빠졌음", "reset": True})
            if r3_put and g("main", "X101"):
                bad.append({"t": "R3 앞의 빈 팔레트 빼기", "reset": False})
            if self.lost:
                bad.append({"t": "정지한 순간의 기억이 없음 (서버가 바뀜)", "reset": True})
            if self.slip:
                bad.append({"t": "멈춘 사이에 전압 판넬 시작을 눌러 팩 순서를 모름", "reset": True})
            if g("r2", "D710") == 0 and (g("r2", "X100") or g("r2", "X101")):
                bad.append({"t": "뚜껑 결합이 팩을 잊음", "reset": True})
        elif self.on_belt():
            bad.append({"t": "아직 팩이 있음: " + " · ".join(self.on_belt()), "reset": False})
        i = self.arms.info("R1") or {}
        if i.get("why"):
            bad.append({"t": "R1 · " + i["why"], "reset": False})
        w = self.was.get("main", {})
        half = g("main", "X102") or g("main", "D720") != w.get("D720") or w.get("M703") or w.get("X102")      # 선반 입구에 걸쳐 섰음. 서 있는 동안에도 래더는 2초를 세고 다음 칸 번호로 넘긴다
        if g("main", "M700") and (not self.fresh and half or (self.rack.unsure() if self.rack else w.get("D720"))):
            ask.append("팔레트 선반과 R3 뒤 벨트를 비웠음")       # 들어가던 팔레트가 있거나, 어느 칸이 찼는지 모르거나, 다 찼음. 아니면 켠 뒤 다음 빈 칸으로 맞춘다 (_rack_ready)
        if self._r3_put():
            ask.append("R3 앞의 빈 팔레트를 뺐음")
        if self._rework():                                     # 거꾸로 돌던 중: 어디까지 왔는지 센서로 알 수 없다 → 사람이 빼고 새로 시작한다
            ask.append("리워크하던 팩을 벨트에서 뺐음")
            if ((self.arms.info("R3") or {}).get("job") or {}).get("holding"):
                bad.append({"t": "R3 가 리워크 팩을 들고 있음", "reset": True})
        ask.append("로봇 셋 주변에 사람이 없음")
        return {"bad": bad, "ask": ask}

    def _rework(self) -> bool:
        k = self.keep.get("main", {})
        return bool(k.get("M470") or k.get("M471"))

    def _r3_put(self) -> bool:
        """R3 가 팩을 상자에 이미 놓았나 (돌아오다 멈춤 · DONE 을 래더가 못 봄 · 막 내보내던 중) → R3 앞에 남은 것은 빈 팔레트다.
        그대로 이어 가면 선반이 제자리에 오기 전에 선반으로 가 버리므로 사람이 뺀다. 안 빼면 래더가 '남은 팩' 알람(M450)으로 멈춘다"""
        g, k = self.g, self.keep.get("main", {})
        if not k.get("M102"):
            return False
        err = self.r3_error()
        return bool(k.get("M104") or (err and ((self.arms.info("R3") or {}).get("job") or {}).get("placed")) or (not err and "R3" in self.worked and not g("main", "M442")))

    # ================================================================ 이어서 돌리기
    def go(self) -> str:
        """시작했으면 "" , 못 하면 까닭"""
        if self.doing:
            return "하는 중"
        n = self.need()
        if n["bad"]:
            return " / ".join(x["t"] for x in n["bad"])
        if self.g("r1", "M404") or self.g("r2", "M424"):      # 로봇이 에러로 서 있음: 홈 · 이어서를 시켜야 한다
            self._firm()
        self.steps, self.msg = [], ""
        self._run("go", self._go())
        return ""

    def _go(self):
        g, put, keep = self.g, self.put, self.keep
        info = lambda r: self.arms.info(r) or {}
        put("main", "Y84", 0)
        yield from self._armed()
        # ---- 1. 알람 지우기 · R3 풀기
        r1_err, r2_err, r3_err = g("r1", "M404"), g("r2", "M424"), self.r3_error()
        if r2_err:
            put("r2", "D420", 0)                              # 에러 코드 9 가 남아 있으면 알람 리셋이 바로 다시 켜진다. M424 는 켜 둔다 (START 를 막는다)
        for p in PLCS:
            put(p, "M141", 1)
        yield from self._sleep(0.6)
        for p in PLCS:
            put(p, "M141", 0)
        r3_put = self._r3_put()
        if self._rework():                                     # 리워크는 되돌리지 않는다 (팩을 뺐다). R3 가 하다 만 201 도 지운다
            for x in ("M470", "M471"):
                keep["main"].pop(x, None)
            b = self.arms.ask("R3", "fresh")
            yield from self._wait(lambda: b["done"], 6.0)
        # ---- 2. R1: 비상정지 풀고 이어서 (홈으로 간 뒤 START 를 기다린다)
        r1_done = self._r1_finished()
        a = self.arm.get("R1")
        if (a and a["ok"]) or info("R1").get("halt"):
            self._row("R1 로봇", "run", "대기 위치로")
            b = self.arms.ask("R1", "resume" if r1_err else "auto")
            yield from self._wait(lambda: b["done"], 12.0)
            ok = b["done"] and b["ok"] and (yield from self._wait(lambda: not g("r1", "M404"), 5.0))
            self._row("R1 로봇", "ok" if ok else "bad", "준비됨" if ok else b["msg"] or "대답 없음")
            if not ok:
                return self._fail("R1: " + (b["msg"] or "재개 안 됨"))
        r1_no = ""
        pen = info("R1").get("pen") or {}
        if self.r1_off and not r1_err and pen.get("can") and not pen.get("auto"):      # '전체 정지' · 'R1 정지' 가 꺼 둔 자동 운전. 못 켜도 라인은 돌린다 (그 자리에 'R1 이어서' 가 뜬다)
            b = self.arms.ask("R1", "pen-auto-on")
            yield from self._wait(lambda: b["done"], 8.0)
            r1_no = "" if b["ok"] else b["msg"] or "대답 없음"
            self._row("R1 로봇", "bad" if r1_no else "ok", r1_no or "준비됨")
        # ---- 3. 래더 기억: 돌기 전에 되돌릴 것
        self._r3_code()
        if r1_done:                                            # 다 넣었는데 래더가 DONE 을 못 봄 → 래더가 하던 대로
            put("r1", "M410", 1 if g("r1", "D405") == 6 else 0)
            put("r1", "M207", 1)
        elif g("r1", "X101") and not g("r1", "M202") and not self.was["r1"].get("X101"):
            put("r1", "M202", 1)                               # 멈추는 순간 도착한 하우징 (올라가는 순간을 래더가 놓침)
        blk = keep.get("vt", {}).get("M130")
        if blk:
            put("vt", "M130", *blk)
        late = {p: {d: v for d, v in keep.get(p, {}).items() if d not in ("M130", "D312")} for p in ("r1", "vt", "main")}
        if g("vt", "X101") and not g("vt", "M130") and not blk and not g("vt", "M136"):
            late["vt"]["M130"] = 1
        late["r1"]["M205"] = 1                                 # 입구 벨트: 막 올려 둔 하우징을 래더가 놓쳤을 수 있다. 비어 있으면 래더가 10초 뒤 스스로 끈다 (T6)
        if not r2_err and not self.rest:
            self.arms.ask("R2", "auto")                        # 하던 일이 없었다: 긴빠이모듈의 '세워 둠' 표시만 푼다
        if any(g("vt", d) for d in ("M135", "M130", "M136", "M138")) or blk:
            late["vt"]["M139"] = 1                             # 전압 벨트에 팩이 있으면 벨트가 돌아야 한다
        m = late["main"]
        code = keep.get("main", {}).get("D312")
        if r3_put:                                             # 빈 팔레트는 사람이 뺐다: R3 자리는 빈 채로 시작
            for x in ("M102", "M103", "M104", "M730"):
                m.pop(x, None)
                keep["main"].pop(x, None)
            code = 0
            keep["main"].pop("D312", None)
            put("main", "D312", 0)
        if m.get("M102") and not g("vt", "M136"):
            m["M103"] = 1                                      # 스토퍼를 바로 올린다 (래더는 1초 뒤). '팩 받음' 을 .120 이 아직 못 봤으면 래더에 맡긴다
        if code:
            put("main", "D312", code)                          # 멈추는 순간이나 멈춘 사이에 잠깐 돌아 판정이 지워졌을 수 있다 → 그 팩의 판정을 돌려놓는다
            if g("main", "X100"):
                put("main", "D724", code)                      # 앞 센서가 켜져 있으면 래더가 시작하자마자 D724 를 D312 로 옮긴다 (0 이 넘어가지 않게)
        # R2: 뚜껑을 이미 놓고 돌아오다 멈췄거나, 다 했는데 래더가 DONE 을 못 봄 → DONE 을 대신 넣는다 (안 그러면 뚜껑을 또 덮는다)
        r2_placed = g("r2", "D710") == 3 and ((r2_err and g("r2", "D251") == 6 and not g("r2", "D253")) or (not r2_err and "R2" in self.worked and not g("r2", "M422")))
        if r2_err and (r2_placed or g("r2", "D710") != 3):
            self._row("R2 로봇", "run", "대기 위치로")
            b = self.arms.ask("R2", "home")
            yield from self._wait(lambda: b["done"], 25.0)
            self._row("R2 로봇", "ok" if b["ok"] else "bad", "준비됨" if b["ok"] else b["msg"] or "대답 없음")
            if not b["ok"]:
                return self._fail("R2: " + (b["msg"] or "대답 없음"))
        if r2_placed:
            put("r2", "M423", 1)
        if r2_err and (r2_placed or g("r2", "D710") != 3):
            put("r2", "M424", 0)
        ok = yield from self._wait(lambda: not g("r2", "M102") and not g("v1", "M102"), 2.0)
        if not ok:
            put("r2", "M423", 0)
            return self._fail("알람이 안 지워짐 · 화면 위 알람 확인")
        # ---- 4. 시작: .150 · .140 · .130 은 화면 시작(M106), .120 · .110 은 래더가 이어서 켠다
        # M300 이 켜져 있으면 .110 이 안 켜진다 → 먼저 푼다. R3 는 그 전에 M444 로 잡는다 (벨트가 서 있어 어차피 START 는 없다)
        self.r3_hold(True)
        put("main", "M300", 0)
        if g("vt", "M300"):
            put("vt", "M300", 0)
        ok = yield from self._wait(lambda: g("main", "M300") == 0 and not g("vt", "M300"), 3.0)
        if not ok:
            return self._fail("정지 신호가 안 풀림 · 분류 · 전압 PLC 확인")
        yield from self._sleep(0.3)
        self.on = False
        self._row("벨트", "run", "시작")
        for p in ("v1", "r2", "r1"):
            put(p, "M106", 1)
        t0, up, off = self.clock(), set(), False
        want = set(PLCS)
        try:
            while self.clock() - t0 < 4.0 and (up != want or not off):
                for p in PLCS:
                    if p in up:
                        continue
                    seen = g(p, "M101")
                    if p == "main" and late["main"]:           # 스토퍼가 내려가 있는 시간을 줄이려고, 켜졌다고 읽히기 전부터 되풀이해 쓴다
                        self._late(p, late[p])
                    elif seen and late.get(p):
                        self._late(p, late[p])
                    if seen:
                        up.add(p)
                        keep.pop(p, None)
                if not off and self.clock() - t0 > 0.5:
                    off = True
                    for p in ("v1", "r2", "r1"):
                        put(p, "M106", 0)
                yield
        finally:
            if not off:
                for p in ("v1", "r2", "r1"):
                    put(p, "M106", 0)
        if code and "main" in up:
            put("main", "D724", 0)                             # 옮겨졌거나, 쓸 일이 없었다
        for p in ("r1", "vt", "main"):
            put(p, "M10", 0)
        bad = [NAME[p] for p in PLCS if p not in up]
        self._row("벨트", "bad" if bad else "ok", (" · ".join(bad) + " 안 켜짐") if bad else "도는 중")
        if r1_no:
            bad.append("R1")
        # ---- 5. 선반이 제자리에 온 뒤 R3 를 푼다. 래더는 켜질 때 선반을 3층으로 보내고, 그사이 팩이 R3 에 닿으면 '1층으로' 가 묻힌다
        #   (M721 이 켜 둔 위치결정 시작 Y90 이 아직 켜져 있어 M720 의 새 시작이 안 나간다) → 자리가 안 맞으면 래더의 층 이동(M720)을 한 번 더 켠다
        fit = True
        if "main" in up and self.rack:
            fit = yield from self._rack_ready()
        if not fit:                                            # 팔레트를 엉뚱한 칸에 넣지 않게 R3 는 잡아 둔 채로 둔다
            bad.append("팔레트 선반 · 자리를 보고 'R3 이어서'")
        elif "main" in up:
            if r3_err:
                self._row("R3 로봇", "run", "이어서")
                yield from self._sleep(0.6)
                put("main", "M279", 1)                         # 로봇이 받아서 끈다
                ok = yield from self._wait(lambda: not g("main", "M444"), 5.0)
                put("main", "M279", 0)
                self._row("R3 로봇", "ok" if ok else "bad", "이어서 하는 중" if ok else "R3 대시보드에서 재개")
                if not ok:
                    bad.append("R3")
            else:
                self.r3_hold(False)
            put("main", "M141", 1)                             # 기다리는 동안 켜진 '로봇 응답 없음'
            yield from self._sleep(0.4)
            put("main", "M141", 0)
        # ---- 6. R2 이어서: 라인이 돈 뒤에 (그래야 비전 2 프로그램이 끝났다고 PLC에 알린다)
        if r2_placed:
            yield from self._wait(lambda: g("r2", "D710") != 3, 2.0)
            put("r2", "M423", 0)
        elif r2_err and g("r2", "D710") == 3 and "r2" in up:
            self._row("R2 로봇", "run", "이어서")
            b = self.arms.ask("R2", "resume")
            yield from self._wait(lambda: b["done"], 12.0)
            self._row("R2 로봇", "ok" if b["ok"] else "bad", "이어서 하는 중" if b["ok"] else b["msg"] or "대답 없음")
            if not b["ok"]:
                bad.append("R2")
        self.keep, self.worked, self.arm, self.fresh, self.slip, self.lost, self.rest, self.r1_off = {}, set(), {}, False, False, False, False, False
        self._save()
        self.msg = "" if not bad else "안 된 것: " + " · ".join(bad)
        # 오래 서 있으면 .150 이 '하우징 30초 넘음'(M304)을 켜 둔다. R1 이 다시 일을 시작하면 지운다
        if g("r1", "M304"):
            self.what = "tidy"
            yield from self._wait(lambda: g("r1", "M402") or not g("r1", "M202"), 15.0)
            put("r1", "M141", 1)
            yield from self._sleep(0.4)
            put("r1", "M141", 0)

    def _rack_ready(self):
        """선반이 다음 팔레트가 들어갈 칸에 서 있게 (True = 맞음 · 볼 것 없음). 첫 팩이 아직 안 왔으면(M722) 래더가 알아서 하니 두고 간다"""
        k = self.rack
        yield from self._wait(lambda: not k.moving(), 12.0)
        yield from self._sleep(0.5)
        n = k.free()
        if self.g("main", "M700") and any(k.got) and n:      # 래더는 켜질 때마다 맨 아래 칸부터 다시 센다 → 남아 있는 팔레트와 겹치지 않게 다음 빈 칸으로
            self._row("팔레트 선반", "run", "다음 빈 칸으로")
            yield from self._wait(lambda: not k.moving() and k.at() is not None, 15.0)      # 그사이 첫 팩이 와서 래더가 맨 아래 칸으로 옮기는 중일 수 있다
            yield from k._move(n)
            ok = k.at() == n and self.g("main", "D720") == n - 1
            self._row("팔레트 선반", "ok" if ok else "bad", "제자리" if ok else "자리가 안 맞음")
            return ok
        if not self.g("main", "M700") or self.g("main", "M722") or k.at() is None or k.at() == k.next():
            return True
        self._row("팔레트 선반", "run", "자리 맞추는 중")
        self.put("main", "M720", 1)
        yield from self._wait(k.moving, 2.0)
        ok = yield from self._wait(lambda: not k.moving() and k.at() == k.next(), 15.0)
        self._row("팔레트 선반", "ok" if ok else "bad", "제자리" if ok else "자리가 안 맞음")
        return ok

    def _late(self, p: str, d: dict) -> None:
        if p == "main":
            if d.get("M102"):
                self.put(p, "M102", 1, 1 if d.get("M103") else 0, 1 if d.get("M104") else 0)
            for x in ("M730", "M470", "M471"):
                if d.get(x) and (x != "M730" or d.get("M102")):
                    self.put(p, x, 1)
            return
        for x, v in d.items():
            if v:
                self.put(p, x, 1)

    def _r1_finished(self) -> bool:
        g = self.g
        return bool("R1" in self.worked and g("r1", "M202") and not g("r1", "M207") and not g("r1", "M402") and not g("r1", "M404"))

    def _fail(self, why: str) -> None:
        """중간에 안 됨: 다시 정지 상태로 두고 까닭을 보인다"""
        self.msg = why
        self.arm = {} if self.rest else {r: self.arms.ask(r, "stop") for r in ("R1", "R2")}
        self.put("main", "M300", 1)
        self.on = True
        self._save()
        self._run("watch", self._watch())

    # ================================================================ 처음 상태로
    def reset(self) -> str:
        if self.doing:
            return "하는 중"
        if not self.on or any(self.g(p, "M101") for p in PLCS):
            return "라인을 먼저 세우기"
        off = [NAME[p] for p in PLCS if self.g(p, "M101") is None]
        if off:
            return " · ".join(off) + " PLC 연결 안 됨"
        left = self.on_belt()
        if left:
            return "아직 팩이 있음: " + " · ".join(left)
        hold = [h["text"] for h in self.holding()]
        if hold:
            return " / ".join(hold)
        self._firm()
        self.steps, self.msg = [], ""
        self._run("reset", self._reset())
        return ""

    def _reset(self):
        g, put = self.g, self.put
        yield from self._armed()
        # ---- 로봇 프로그램이 기억하는 것부터 (PLC를 지운 뒤에 옛 일을 이어서 하지 않게)
        bad = []
        who = ["R1", "R2"] + (["R3"] if (self.arms.info("R3") or {}).get("job") else [])
        for r in who:
            self._row(f"{r} 로봇", "run", "하던 일 지우기")
        box = {r: self.arms.ask(r, "fresh") for r in who}
        yield from self._wait(lambda: all(b["done"] for b in box.values()), 10.0)
        for r, b in box.items():
            if r == "R1" and "옛 판" in b["msg"]:               # R1 관제에 '잊기' 가 아직 없음: 하던 칸부터 이어서 넣으므로 첫 하우징은 셀이 덜 들어간다 → 비전 1 이 NG 로 뺀다 (위험하지는 않다)
                self._row("R1 로봇", "warn", "첫 팩만 하던 칸부터 → NG 로 빠짐")
                continue
            self._row(f"{r} 로봇", "ok" if b["ok"] else "bad", "지움" if b["ok"] else b["msg"] or "대답 없음")
            if not b["ok"]:
                bad.append(r)
        # ---- PLC: 두 번 지운다 (첫 번째 뒤에 타이머가 다시 켜는 것이 있다)
        for p in PLCS:
            self._row(NAME[p], "run", "지우는 중")
        for p in ("r1", "vt", "main"):
            put(p, "M10", 0)
        for _ in range(2):
            for p in PLCS:
                for d in ZERO[p]:
                    put(p, d, 0)
                put(p, "M141", 1)
            yield from self._sleep(0.4)
        for p in PLCS:
            put(p, "M141", 0)
        # ---- R3: 정지를 풀고 에러를 지운다 (라인이 서 있어 START 가 없으니 움직이지 않는다)
        self.r3_hold(False)
        if self.r3_error():
            self._row("R3 로봇", "run", "하던 일 지우기")
            put("main", "M300", 0)
            yield from self._sleep(0.8)
            put("main", "M279", 1)
            ok = yield from self._wait(lambda: not g("main", "M444"), 5.0)
            put("main", "M279", 0)
            put("main", "M300", 1)
            self._row("R3 로봇", "ok" if ok else "bad", "지움" if ok else "R3 대시보드에서 재개")
            if not ok:
                bad.append("R3")
        yield from self._sleep(0.3)
        for p in PLCS:
            left = [d for d in ZERO[p] if d in READ[p] and g(p, d)]
            self._row(NAME[p], "bad" if left else "ok", "안 지워짐: " + " ".join(left) if left else "처음 상태")
            if left:
                log.warning("%s 안 지워짐 %s", p, left)
                bad.append(NAME[p])
        self.keep, self.worked, self.slip, self.lost, self.what = {}, set(), False, False, "watch"
        self.was, self.seat = {p: {} for p in PLCS}, []
        self.fresh = not bad
        self.msg = "" if not bad else "안 된 것: " + " · ".join(bad)
        self._save()
        yield from self._watch()

    # ================================================================ 로봇이 문 것 놓기 (처음 상태로 만들기 전, 사람이 받치고)
    def open(self, r: str) -> str:
        if self.doing:
            return "하는 중"
        if not self.on:
            return "라인을 먼저 세우기"
        self._firm()
        self.steps, self.msg = [], ""
        self._run("open", self._open(r))
        return ""

    def _open(self, r: str):
        put, g = self.put, self.g
        self._row(f"{r} 그리퍼", "run", "여는 중")
        yield from self._armed()
        if r == "R2":
            b = self.arms.ask("R2", "open")
            yield from self._wait(lambda: b["done"], 8.0)
            ok, msg = b["ok"], b["msg"]
            if ok:
                put("r2", "D253", 0)
        else:                                                  # R3 는 정지(M300)를 풀어야 버튼을 읽는다. 라인이 서 있고 에러라 START 가 없으니 팔은 안 움직인다
            put("main", "M300", 0)
            yield from self._sleep(0.8)
            put("main", "M274", 1)
            ok, msg = False, "R3 가 안 받음 · R3 대시보드에서"
            end = self.clock() + 4.0
            yield from self._sleep(0.4)
            while self.clock() < end and not ok:
                i = self.arms.info("R3")
                ok = i is not None and not (i.get("job") or {}).get("holding")
                yield
            put("main", "M274", 0)
            put("main", "M300", 1)
        self._row(f"{r} 그리퍼", "ok" if ok else "bad", "열림" if ok else msg or "대답 없음")
        self.what = "watch"
        yield from self._watch()

    # ================================================================ 돌리지 않고 정지만 풀기 (사람이 PLC · 로봇 화면에서 직접 할 때)
    def release(self) -> str:
        if self.doing:
            return "하는 중"
        for p in ("r1", "vt", "main"):
            self.put(p, "M10", 0)
        self.put("main", "Y84", 0)
        self.r3_hold(False)
        ok = self.put("main", "M300", 0)
        if not ok:
            return "분류 PLC에 못 씀"
        self.on, self.keep, self.worked, self.fresh, self.slip, self.lost, self.rest = False, {}, set(), False, False, False, False
        self.steps, self.msg = [], ""
        self._run("", None) if self.gen else None
        self.gen = None
        self._save()
        return ""
