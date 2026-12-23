"""팔레트 회수 선반 (.110 끝, 서보로 오르내리는 3칸). V4.3.

- 칸마다 센서가 없다. 래더는 팔레트가 들어가면(끝 센서 X102 + 2초) 다음 칸 번호 D720 을 하나 올리고 선반을 옮긴다 → 그것을 보고 센다.
  '들어온 것을 이 서버가 봤다' 는 뜻이지 칸이 비었다는 증거는 아니다. 사람이 뺀 것은 화면에서 '뺐음' 을 눌러야 안다.
- **1칸 = 맨 아래, 3칸 = 맨 위** (PLC110_서보회로_정리_1210.md, 12/22 실물: 첫 팔레트가 맨 아래로 들어감. V4.3 은 거꾸로 만들어 '꺼내기' 가 가장 낮은 자리로 내려갔다).
  선반은 아래 칸부터 채우며 내려간다. 1층 위치(D703 379.3 mm)가 가장 높은 자리다: 맨 아래 칸이 벨트 높이, 위 두 칸은 벨트 위 → 어느 칸이든 이 자리로 올려서 뺀다 (OUT).
- 래더는 차도 멈추지 않는다: 3칸 다음은 다시 1칸이라, 안 빼면 겹친다 → full() 이면 알람.
- 손 안전: 라인이 도는 중이면 R3 를 먼저 세운다. 그러면 빈 팔레트가 오지 않고, 선반도 저절로 움직이지 않는다.
옮기는 방법은 팀의 ROBOT/r3_rack.py 와 같다 (도는 중 D720 + M720, 서 있을 때 1 · 2 · 3층 버튼 M606 · M607 · M605).
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from .keep import has, load, save

log = logging.getLogger("panel.rack")

READ = ["D703", "D704", "D720", "D724", "M101", "M102", "M103", "M104", "M300", "M470", "M471", "M605", "M606", "M607", "M700", "M703", "M720", "M721", "M722", "M730", "X80", "X88", "X8C", "X102", "Y123", "Y124"]
WRITE = {"M605": (0, 1), "M606": (0, 1), "M607": (0, 1), "M720": (1,), "M722": (0,), "D720": (0, 1, 2)}
MM = (379.2888, 317.3481, 258.7185)       # 1 · 2 · 3층 위치 (작업 정리 12-11)
NEAR = 1.0
OUT = 1                                    # 빼는 자리 = 가장 높은 자리
STOPPED = {1: "M606", 2: "M607", 3: "M605"}        # 라인이 서 있을 때 층 버튼
FLOOR = {1: "맨 아래 칸", 2: "가운데 칸", 3: "맨 위 칸"}


class Rack:
    def __init__(self, io, hold, store: Path | None = None, clock=time.time):
        """io.get / put 은 line_ctl 과 같음 (PLC 이름 main). hold.stop() R3 세우기 · hold.held() 섰나 · hold.go() 다시"""
        self.io, self.hold, self.store, self.clock = io, hold, store, clock
        self.got: list = [None, None, None]        # 들어온 시각 "HH:MM" 또는 None
        self.prev = None
        self.transit = False                       # R3 가 보낸 빈 팔레트가 아직 선반에 안 닿음
        self.st, self.msg, self.gen = "idle", "", None      # idle · wait(R3 서기 기다림) · up(올리는 중) · out(빼는 중) · back(돌아가는 중)
        self.ours = False                          # R3 를 우리가 세웠나
        self.quiet = 0.0
        self.blind, self.n = None, None            # 이 서버가 못 본 사이에 팔레트가 들어갔을 수 있음 (None = 아직 모름) · 마지막으로 본 다음 칸 번호
        try:
            d = json.loads(load(store)) if store and has(store) else {}
            self.got = [x if isinstance(x, str) else None for x in d.get("got", self.got)][:3]
            self.n = d.get("n")
        except Exception as e:  # noqa: BLE001
            log.warning("선반 기억 읽기 실패: %s", e)

    def g(self, dev: str):
        return self.io.get("main", dev)

    def put(self, dev: str, v: int) -> None:
        self.io.put("main", dev, [v])

    def _save(self) -> None:
        if self.store:
            try:
                save(self.store, json.dumps({"got": self.got, "n": self.n}))
            except OSError as e:
                log.warning("선반 기억 저장 실패: %s", e)

    # ---- 지금 자리 · 다음 칸
    def at(self) -> int | None:
        """벨트 높이에 있는 칸 1 ~ 3 (사이에 있거나 원점이 안 잡혔으면 None)"""
        lo, hi = self.g("D703"), self.g("D704")
        if lo is None or hi is None or not self.g("M700"):
            return None
        raw = (lo & 0xFFFF) | ((hi & 0xFFFF) << 16)
        mm = (raw - (1 << 32) if raw & 0x80000000 else raw) / 10000.0
        i = min(range(3), key=lambda k: abs(MM[k] - mm))
        return i + 1 if abs(MM[i] - mm) <= NEAR else None

    def moving(self) -> bool:
        return bool(self.g("X8C") or self.g("M720") or self.g("M721"))

    def next(self) -> int | None:
        n = self.g("D720")
        return n + 1 if n in (0, 1, 2) else None

    def settled(self) -> bool:
        """R3 가 보낸 빈 팔레트가 선반에 다 들어갔고 선반도 멈춰 있음"""
        return not self.transit and self._still()

    def free(self) -> int | None:
        """빈 칸 중 맨 아래 (다 찼으면 None)"""
        return next((i + 1 for i in range(3) if not self.got[i]), None)

    def unsure(self) -> bool:
        """라인을 다시 켤 때 사람이 선반을 보아야 하나: 다 찼음 · R3 가 보낸 팔레트가 아직 안 닿음 · 서버가 꺼져 있던 동안 들어간 것이 있음"""
        return self.transit or all(self.got) or self.blind is not False

    def full(self) -> str:
        """다음 팔레트가 들어갈 칸이 비어 있지 않으면 그 까닭"""
        n = self.next()
        if all(self.got):
            return "팔레트 선반이 다 찼음"
        return f"다음에 들어갈 {FLOOR[n]}에 팔레트가 있음" if n and self.got[n - 1] else ""

    def why(self) -> str:
        """지금 선반을 올릴 수 없는 까닭 ("" = 됨)"""
        g = self.g
        if g("M101") is None:
            return "분류 PLC 연결 안 됨"
        if not g("X80") or g("X88"):
            return "선반 서보 에러 · 준비 안 됨"
        if not g("M700"):
            return "선반 원점이 안 잡힘"
        if g("M470") or g("M471"):
            return "재투입 중"
        return ""

    # ---- 보기 (0.04초마다)
    def step(self, stopped: bool) -> None:
        g = self.g
        run, n = g("M101"), g("D720")
        if run is not None and n is not None:
            if self.blind is None:                             # 서버를 켠 뒤 처음 읽음: 꺼져 있던 동안 칸 번호가 달라졌으면 어느 칸이 찼는지 모른다
                self.blind = n != self.n if self.n is not None else any(not x for x in self.got[:n])
            p, self.prev = self.prev, (n, run)
            if n != self.n:
                self.n = n
                self._save()
            if p and p[1] and run and n != p[0] and n == (p[0] + 1) % 3 and self.st not in ("up", "back"):      # 라인이 도는 중에 하나 올라감 = 팔레트 하나 들어감
                self.got[p[0]] = time.strftime("%H:%M")
                self.transit = False
                self._save()
        if g("M104"):
            self.transit = True
        if g("Y123") or g("X102") or g("M703") or self.moving():
            self.quiet = self.clock()
        if stopped and self.gen and self.st != "out":          # 긴급 정지: 하던 것을 그만둔다
            self._end("긴급 정지로 그만둠")
        if self.gen:
            try:
                next(self.gen)
            except StopIteration:
                self.gen = None

    def _end(self, msg: str = "") -> None:
        self.gen, self.st, self.msg = None, "idle", msg
        for d in STOPPED.values():
            if self.g(d):
                self.put(d, 0)
        if self.ours:
            self.ours = False
            self.hold.go()

    def _wait(self, cond, s: float):
        end = self.clock() + s
        while self.clock() < end:
            if cond():
                return True
            yield
        return bool(cond())

    # ---- 꺼내기
    def take(self) -> str:
        if self.st != "idle":
            return ""
        w = self.why()
        if w:
            return w
        self.msg = ""
        self.st = "wait" if self.g("M101") else "up"
        self.gen = self._take()
        return ""

    def _still(self) -> bool:
        return self.clock() - self.quiet > 1.5

    def _take(self):
        if self.g("M101"):
            if not self.hold.held():
                self.ours = True
                self.hold.stop()
            ok = yield from self._wait(lambda: self.hold.held() and self._still() and not self.transit, 200)
            if not ok:
                return self._end("R3 뒤 벨트에 팔레트가 있음 · 손으로 빼고 다시" if self.transit else "R3 가 서지 않음")
        self.st = "up"
        yield from self._move(OUT)
        if self.at() != OUT:
            return self._end("선반이 안 움직임 · 서보 확인")
        self.st = "out"
        while self.st == "out":
            yield
        # ---- 다 뺌: 다음에 들어갈 칸으로
        if self.g("M101"):
            n = next((i for i in range(3) if not self.got[i]), 0) + 1
            yield from self._move(n)
            if self.at() != n:
                return self._end("선반이 안 돌아감 · 서보 확인")
        self._end("")

    def _move(self, n: int):
        """n칸으로. 래더가 제 일로(첫 팩이 오면 맨 아래 칸으로) 같은 순간에 옮기기 시작하면 이쪽 것은 묻힌다 → 자리가 안 맞으면 다시"""
        for _ in range(3):
            yield from self._move1(n)
            if self.at() == n:
                return

    def _move1(self, n: int):
        if self.at() == n and not self.g("M101"):
            return
        if self.g("M101"):
            self.put("M722", 0)                    # 안 끄면 첫 팩이 올 때 래더가 한 번 더 보낸다
            self.put("D720", n - 1)
            if self.at() == n:
                yield from self._wait(lambda: self.g("D720") == n - 1, 2)
                return
            self.put("M720", 1)                    # 래더가 다 옮기면 끈다
        else:
            self.put(STOPPED[n], 1)
            yield from self._wait(lambda: False, 0.5)
            self.put(STOPPED[n], 0)
        yield from self._wait(lambda: self.moving(), 2)
        end, still = self.clock() + 15, None
        while self.clock() < end:
            still = None if self.moving() else still or self.clock()
            if still is not None and (self.at() == n or self.clock() - still > 1.5):      # 다 왔거나, 다른 칸에 가서 섰음
                return
            yield

    def out(self, n: int) -> str:
        """n칸을 뺐다"""
        if not 1 <= n <= 3:
            return "없는 칸"
        self.got[n - 1] = None
        self._save()
        return ""

    def mark(self, n: int) -> str:
        """화면과 실물이 다를 때 사람이 고친다 (빈 칸 ↔ 있음)"""
        if not 1 <= n <= 3:
            return "없는 칸"
        self.got[n - 1], self.blind = None if self.got[n - 1] else time.strftime("%H:%M"), False
        self._save()
        return ""

    def empty(self) -> None:
        """사람이 선반을 비웠다고 확인함 (이어서 돌리기 · 처음 상태로)"""
        self.got, self.transit, self.blind = [None, None, None], False, False
        self._save()

    def close(self, keep: str = "") -> str:
        """다 뺐다 → 선반을 제자리로, R3 다시. keep: 안 뺀 칸 번호들 ("23")"""
        if self.st == "wait":
            self._end("")
            return ""
        if self.st != "out":
            return "꺼내는 중이 아님"
        self.got, self.blind = [g if str(i + 1) in keep else None for i, g in enumerate(self.got)], False
        self._save()
        self.st = "back"
        return ""

    def state(self) -> dict:
        return {"got": self.got, "at": self.at(), "next": self.next(), "moving": self.moving(), "st": self.st, "msg": self.msg, "why": self.why(), "full": self.full(), "ours": self.ours}
