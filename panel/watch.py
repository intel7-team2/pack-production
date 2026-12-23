"""화면에 보일 "지금" 을 PLC · 로봇 값에서 만든다 (V4.5, 12/23). 읽기만 한다.

왜 서버에서 하나: 화면마다 따로 기억하면 화면이 새로고침될 때(30분마다) 지워지고 네 화면이 서로 달라진다. 서버가 한 번만 적어 같은 것을 보인다.

  판정    비전 1 (.140 D153) · 비전 2 (.130 D155) 의 최근 판정과 까닭. 비전 1 NG 의 까닭은 .140 M529 로 안다 (켜져 있으면 셀이 빠진 것뿐 → R-NG, 아니면 F-NG: docs/ng-sorting.md)
  전압    팩이 재는 자리에 있는 동안의 단계. 전에는 뒤 센서(X101)만 봐서, 정작 재는 동안(끝단 X0)에는 '팩 기다리는 중' 이라고 나왔다 (12/22 실물 녹화로 확인)
  뚜껑    R2 카메라가 매거진에서 본 것 (긴빠이모듈 v4.3). 전에는 .130 D159 를 보였는데, 래더가 20 을 넣고 아무도 줄이지 않아 '20 / 4', '-15번 자리' 로 나왔다
"""
from __future__ import annotations

import time

READ = {"vt": ["M130", "M132", "M134", "M136", "M138", "X106", "D800"], "v1": ["M529"]}      # line_ctl.READ 에 있는 것만 쓴다
KEEP = 5


class Watch:
    def __init__(self, io, val, arms, clock=time.monotonic, wall=time.time):
        """io.get(plc, dev) · val("plc.tag") 연결이 없으면 None · arms.info(로봇)"""
        self.io, self.val, self.arms, self.clock, self.wall = io, val, arms, clock, wall
        self.was: dict = {}
        self.hist: dict[str, list] = {"v1": [], "v2": []}      # 오래된 것부터 {"r": ok · rng · fng · ng, "code", "t"}
        self.lid: dict | None = None                            # {"seat": [뒤왼 · 뒤오 · 앞오 · 앞왼], "six": 0/1}
        self.lid_new = None
        self.held = None

    # ---- 판정
    def _verdict(self, k: str, tag: str) -> None:
        now = self.val(tag)
        old, self.was[k] = self.was.get(k, "?"), now
        if now in (2, 3) and old not in (2, 3, None):           # 켠 뒤 첫 값도 받는다: 지금 자리에 있는 팩의 판정이다
            if now == 2:
                r, code = "ok", 0
            elif k == "v1":
                r, code = ("rng" if self.io.get("v1", "M529") else "fng"), 0
            else:
                r, code = "fng", self.val("r2.v2_ng_code") or 0      # 201 뚜껑 없음 · 202 들뜸 / 방향
            self.hist[k] = (self.hist[k] + [{"r": r, "code": code, "t": None if old == "?" else round(self.wall(), 1)}])[-KEEP:]
        elif now == 3 and k == "v1" and self.hist[k] and self.hist[k][-1]["r"] == "fng" and self.io.get("v1", "M529"):
            self.hist[k][-1]["r"] = "rng"                        # 까닭(M529)이 한 바퀴 늦게 읽혔을 때

    # ---- 뚜껑 매거진
    def _lids(self) -> None:
        i = self.arms.info("R2") or {}
        d = i.get("lids")
        if not isinstance(d, dict):
            self.lid, self.lid_new = (None, None) if i else (self.lid, None)      # 옛 긴빠이모듈 · 뚜껑을 안 알려 줌
            return
        if d.get("ok"):                                          # R2 가 쉬는 자리에 있어 매거진이 다 보임
            seen = {"seat": [int(bool(x)) for x in (d.get("seat") or [0] * 4)][:4], "six": int(bool(d.get("six")))}
            if seen == self.lid_new:                             # 두 번 이어서 같을 때만 (한 장씩 흔들리는 것은 버린다)
                self.lid = seen
            self.lid_new = seen
        now = self.val("r2.holding")
        old, self.held = self.held, now
        if now and old == 0 and self.lid:                        # 방금 집음: 카메라가 다시 볼 때까지 그 자리를 비운 것으로 (집는 순서 = 뒤왼 → 뒤오 → 앞오 → 앞왼)
            s = list(self.lid["seat"])
            if self.six():
                self.lid = {**self.lid, "six": 0}
            elif 1 in s:
                s[s.index(1)] = 0
                self.lid = {**self.lid, "seat": s}
            self.lid_new = None

    def six(self) -> bool:
        return bool(self.val("r1.pack_6p")) or self.val("vt.cells") == 6 and not self.val("r1.pack_4p")

    def left(self) -> int | None:
        """지금 팩에 쓸 뚜껑이 몇 개 남았나"""
        return None if not self.lid else self.lid["six"] if self.six() else sum(self.lid["seat"])

    def step(self) -> None:
        self._verdict("v1", "v1.judge_state")
        self._verdict("v2", "r2.v2_state")
        self._lids()

    # ---- 전압 측정 단계
    def volt(self) -> str:
        """"" 팩 없음 · in 들어오는 중 · down 탐침 내리는 중 · meas 재는 중 · done 끝 · out 분류로 보냄 · skip 앞에서 NG 라 재지 않음 · off 연결 없음"""
        g = lambda d: self.io.get("vt", d)
        if g("M101") is None:
            return "off"
        if g("M138") and (g("M130") or g("M136")):
            return "skip"
        if g("M134"):
            return "done"
        if g("D800") == 1:
            return "meas"
        if g("M132"):
            return "meas" if g("X106") else "down"
        if g("M130"):
            return "in"
        return "out" if g("M136") else ""

    def state(self) -> dict:
        r1, r3 = self.arms.info("R1") or {}, self.arms.info("R3") or {}
        j = r3.get("job") or {}
        return {"judge": self.hist, "volt": self.volt(), "lids": self.lid, "left": self.left(),
                "r1": str(r1.get("phase") or ""),                # scan QR 읽는 중 · place 칸에 넣는 중 · back 못 읽어 되돌리는 중
                "r3": "hold" if j.get("holding") else "put" if j.get("placed") else ""}
