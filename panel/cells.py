"""R1 자리의 하우징에 지금 몇 번 칸까지 셀이 들어갔나 (V4.4, 12/22). 읽기만 한다.

전에는 화면이 D152 (0 대기 · 1~4 넣는 칸 · 5 끝) 하나로 셌다. 그래서
  - 마지막 셀이 안 보였다: R1 은 다 넣고 홈까지 간 뒤에야 5 를 쓰고, DONE 을 받자마자 0 으로 지운다 → 0.1 ~ 0.3초만 보이고 빈 하우징으로 돌아감
  - 6P 는 3칸에서 멈췄다: r1_qr_plc.py 가 5 · 6번째 칸도 4 로 적는다 (min(n, 4))
이제 지금 칸은 D201 (6P 도 1~6), 넣은 순간은 D206 (놓을 때마다 1 늘어남) 으로 본다. 다 넣은 하우징은 R1 자리를 떠날 때까지 그대로 보인다.
리워크로 돌아온 하우징은 빈 칸만 비어 있다.
"""
from __future__ import annotations

import time

READ = ["X101", "M402", "M612", "M613", "D152", "D201", "D206", "D405"]
GONE_S = 0.4                               # 센서가 잠깐 깜빡이는 것은 떠난 것으로 보지 않는다


class Cells:
    def __init__(self, io, refeed=lambda: None, clock=time.time):
        """refeed() = 지금 R1 자리의 하우징이 리워크로 돌아온 것이면 빈 칸 번호들, 아니면 (모르면) None"""
        self.io, self.refeed, self.clock = io, refeed, clock
        self.of, self.gone_at, self.saw_empty = 4, None, False
        self._clear()

    def _clear(self) -> None:
        self.on: set[int] = set()
        self.slot, self.base, self.fill = 0, None, None

    def step(self) -> None:
        g = lambda d: self.io.get("r1", d)
        busy, here = g("M402"), g("X101")
        if busy is None or here is None:
            self.saw_empty = self.saw_empty and self.slot > 0      # 끊긴 사이에 온 하우징은 처음부터 본 것이 아니다
            return
        if not busy and not here:
            now = self.clock()
            self.gone_at = self.gone_at or now
            if now - self.gone_at >= GONE_S:
                self._clear()
                self.saw_empty = True
                self.of = self._of(g)
            return
        self.gone_at = None
        st, slot, ins = g("D152") or 0, g("D201") or 0, g("D206")
        if not self.slot:
            self.of = self._of(g)
            back = self.refeed()
            if back:
                self.fill = [n for n in back if 1 <= n <= self.of]
                self.on = set(range(1, self.of + 1)) - set(self.fill)
        if busy and 1 <= st <= 4 and 1 <= slot <= self.of:
            if slot != self.slot:
                if slot < self.slot:                               # 처음부터 다시: 새 하우징
                    self.on, self.fill = set(), None
                elif not self.slot and slot > 1 and self.saw_empty and not self.fill:
                    self.fill = [slot]                             # 첫 칸이 아닌 데서 시작 = 리워크 (한 칸만 빠진 팩)
                    self.on = set(range(1, self.of + 1)) - {slot}
                self.slot, self.base = slot, ins
            self.on |= {n for n in (self.fill or range(1, self.of + 1)) if n < slot}
            if ins != self.base:
                self.on.add(slot)
        elif st == 5 and self.slot:
            self.on = set(range(1, self.of + 1))

    @staticmethod
    def _of(g) -> int:
        return 6 if g("M613") else 4 if g("M612") else 6 if g("D405") == 6 else 4

    def state(self) -> dict:
        left = [n for n in range(1, self.of + 1) if n not in self.on]
        now = 0 if not self.slot or not left else self.slot if self.slot in left else left[0]      # 놓은 순간 ~ 다음 칸을 적기 전: 다음 칸
        return {"of": self.of, "in": [int(n in self.on) for n in range(1, self.of + 1)], "now": now}
