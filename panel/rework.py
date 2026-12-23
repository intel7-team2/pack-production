"""리워크 (재투입 201): 셀이 하나 빠진 팩을 R-NG 상자에서 다시 라인에 올려 그 칸만 채운다. V4.3 (12/22).

흐름 (래더 .110 B306 묶음 · docs/ladder-fixes-1221 "C", R1 = ROBOT/r1_qr_plc.py)
  시작 M285↑ (또는 자동 M286 켬 + 20초 빔) → M471: R3 가 팔레트와 하우징을 .120 벨트 끝에 올림 (D312 = 201)
  → M470: .120 ~ .150 벨트 넷이 거꾸로 돎 (90초 넘으면 M451) → .150 X101 도착 (M206) → R1 이 빈 칸만 채움 → 새 팩처럼 비전 1 · 뚜껑 · 측정 · 분류를 다시
  빈 칸은 비전 1 이 보고 → 허브가 상자 칸과 이어 둠 → R1 이 읽어서 스스로 안다. 사람이 고를 일이 없다.
  그 기록이 없거나(허브 꺼짐) 어긋날 때만 R1 이 멈추고 묻는다(ask). 이미 셀이 있는 칸에 넣으면 부딪히기 때문이다.
여기서 하는 일: PLC · R1 이 알려 주는 것으로 지금 어디인지 보이고, 시작 · 자동 · 빈 칸 고르기를 넘긴다. 순서는 래더와 로봇이 정한다 (이 서버가 꺼져도 리워크는 끝까지 간다).
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime
from pathlib import Path

from .keep import add, has, load, save

log = logging.getLogger("panel.rework")
READ = ["M285", "M286", "D165", "D166", "M440", "M442", "M443", "M444", "M451", "M470", "M471", "D312", "D440"]      # .110 (나머지는 line_ctl.READ 에 있음)
WRITE = {"M285": (0, 1), "M286": (0, 1)}
CODES = {101: "OK", 102: "F-NG", 103: "R-NG", 111: "OK", 112: "F-NG", 113: "R-NG"}
TRACK_S = 900.0
KEEP = 5


class Rework:
    def __init__(self, io, arms, store: Path | None = None, clock=time.time):
        """io.get / put 은 line_ctl 과 같음, arms.info("R1")["rework"] = R1 관제가 아는 것 (긴빠이모듈 v4.2)"""
        self.io, self.arms, self.store, self.clock = io, arms, store, clock
        self.st, self.t0, self.msg = "idle", 0.0, ""      # idle · pull 상자에서 꺼냄 · back 거꾸로 이동 · r1 도착 · ask 빈 칸 물음 · fill 채움 · check 다시 검사 · fail
        self.cur: dict = {}                                # 지금 하는 것: {"t", "fill", "v1", "code"}
        self.hist: list[dict] = []
        self.gen = None                                    # 시작 신호를 주는 중
        self.lost = 0.0
        self.was_done = self.was_busy = 0
        self.fill_box: dict | None = None                  # R1 에 보낸 답
        try:
            if store and has(store):
                self.hist = json.loads(load(store))["hist"][-KEEP:]
        except Exception as e:  # noqa: BLE001
            log.warning("리워크 기록 읽기 실패: %s", e)

    def g(self, p: str, d: str):
        return self.io.get(p, d)

    def r1(self) -> dict | None:
        return (self.arms.info("R1") or {}).get("rework")

    # ---- 시작할 수 있나
    def conds(self) -> list[dict]:
        """래더의 시작 조건을 사람 말로. t = 되어 있을 때의 말, n = 안 되어 있을 때의 말 (무엇 때문인지 바로 알게)"""
        g = self.g
        run = [g(p, "M101") for p in ("r1", "v1", "r2", "vt", "main")]
        r3 = "R3 가 멈춰 있음" if g("main", "M444") else "R3 프로그램이 꺼져 있음" if not g("main", "M440") else "R3 가 일하는 중"
        return [
            {"t": "라인이 도는 중", "n": "라인이 서 있음", "ok": all(run)},
            {"t": "R-NG 상자에 팩 있음", "n": "R-NG 상자가 비었음", "ok": bool(g("main", "D165"))},
            {"t": "빈 팔레트 있음", "n": "빈 팔레트가 없음", "ok": bool(g("main", "D166"))},                 # 없으면 R3 가 에러 5 로 선다 (12/22 16:37 · 16:38 실제로 남)
            {"t": "R3 가 쉬는 중", "n": r3, "ok": bool(g("main", "M440") and not g("main", "M444") and not g("main", "M442") and not g("main", "M102") and not g("main", "M103"))},
            {"t": "전압 측정 비었음", "n": "전압 측정에 팩 있음", "ok": not any(g("vt", d) for d in ("M130", "M135", "M136", "M138", "X101", "X0"))},
            {"t": "뚜껑 결합 비었음", "n": "뚜껑 결합에 팩 있음", "ok": g("r2", "D710") == 0 and not any(g("r2", d) for d in ("M102", "X100", "X101"))},
            {"t": "비전 1 비었음", "n": "비전 1 에 팩 있음", "ok": g("v1", "D700") == 0 and not any(g("v1", d) for d in ("M102", "M520", "X102"))},
            {"t": "R1 자리 비었음", "n": "R1 자리에 하우징 있음", "ok": not any(g("r1", d) for d in ("X101", "M202"))},
        ]

    def why(self) -> str:
        if self.g("main", "M101") is None:
            return "분류 PLC 연결 안 됨"
        if self.st not in ("idle", "fail"):
            return "리워크 중"
        no = [c["n"] for c in self.conds() if not c["ok"]]
        return " · ".join(no)

    # ---- 누르는 것
    def start(self) -> str:
        w = self.why()
        if w or self.gen:
            return w or "보내는 중"
        self.msg, self.gen = "", self._start()
        return ""

    def _start(self):
        put = lambda v: self.io.put("main", "M285", [v])
        put(0)                                             # 래더는 켜지는 순간만 본다. 켜진 채 남아 있으면 한 번 끈다
        yield from self._wait(lambda: self.g("main", "M285") == 0, 1.0)
        yield from self._wait(lambda: False, 0.25)
        put(1)
        ok = yield from self._wait(lambda: self.g("main", "M471") or self.g("main", "M470"), 2.0)
        put(0)
        if not ok:
            self.st, self.msg = "fail", "PLC 가 시작을 받지 않음 · 구역 알람 확인"

    def _wait(self, cond, s: float):
        end = self.clock() + s
        while self.clock() < end:
            if cond():
                return True
            yield
        return bool(cond())

    def auto(self, on: bool) -> str:
        if self.g("main", "M101") is None:
            return "분류 PLC 연결 안 됨"
        self.io.put("main", "M286", [int(on)])
        return ""

    def fill(self, spec: str) -> str:
        """R1 이 물은 것에 답한다. spec: '1' ~ '4' 빠진 칸 하나 · 'new' 새 하우징(전부) · 'same' 넣다 멈춘 그 하우징"""
        r = self.r1()
        if not r or not r.get("ask"):
            return "R1 이 묻고 있지 않음"
        if spec not in ("new", "same", "1", "2", "3", "4"):      # 리워크는 셀 하나 빠진 팩만 (12/22 사용자)
            return "칸이 잘못됨"
        if self.fill_box and not self.fill_box["done"]:
            return "보내는 중"
        self.msg, self.fill_box = "", self.arms.ask("R1", "fill-" + spec)
        return ""

    def clear(self) -> None:
        """실패 표시를 지운다 (사람이 봤다)"""
        if self.st in ("fail", "check"):
            self.st, self.msg, self.cur = "idle", "", {}

    # ---- 보기 (0.04초마다)
    def _go(self, st: str, msg: str = "") -> None:
        if st == self.st:
            return
        log.info("리워크 %s → %s %s", self.st, st, msg)
        if st == "pull" or (st == "back" and self.st in ("idle", "fail")):
            self.cur = {"t": time.time(), "fill": [], "v1": "", "code": 0}
        self.st, self.msg, self.t0, self.lost = st, msg, self.clock(), 0.0

    def step(self) -> None:
        if self.gen:
            try:
                next(self.gen)
            except StopIteration:
                self.gen = None
        g = self.g
        if g("main", "M101") is None:
            return
        r1 = self.r1() or {}
        busy, done = g("r1", "M402"), g("r1", "M403")
        done_now, self.was_done = bool(done and not self.was_done), done
        r3_busy, r3_end = g("main", "M442"), False
        r3_end, self.was_busy = bool(self.was_busy and not r3_busy and not g("main", "M444")), r3_busy
        if self.fill_box and self.fill_box["done"]:
            if not self.fill_box["ok"]:
                self.msg = "R1: " + (self.fill_box["msg"] or "거절")
            self.fill_box = None
        if g("main", "M471"):
            return self._go("pull")
        if g("main", "M470"):
            return self._go("back")
        if self.st in ("pull", "back"):
            if g("r1", "M206") or (self.st == "back" and g("r1", "X101")):
                return self._go("r1")
            self.lost = self.lost or self.clock()
            if self.clock() - self.lost < 1.5:             # M471 이 꺼지고 M470 이 켜지는 사이 · 도착 신호가 오는 사이
                return
            if not g("main", "M101"):
                self.msg = "라인이 서서 멈춤"                  # 이어서 돌리면 계속 간다 (line_ctl 이 되돌려 놓는다)
                return
            code = g("main", "D440")
            return self._go("fail", "이동 90초 넘음 · 벨트의 팩을 빼고 알람 리셋" if g("main", "M451") else
                            "R3: R-NG 상자가 비어 있다고 함 · R3 펜던트에서 수량 맞추기" if code == 6 else "빈 팔레트가 없음 · 놓고 '빈 팔레트 놓음' 누른 뒤 다시" if code == 5 else f"R3 가 꺼내지 못함 (코드 {code})" if g("main", "M444") else "중간에 끊김 · 팩을 R-NG 상자에 되돌리고 다시")
        if self.st in ("r1", "ask", "fill"):
            if r1.get("fill") and r1.get("kind") == "refeed":
                self.cur["fill"] = r1["fill"]
            if done_now:
                return self._go("check")
            if r1.get("ask"):
                return self._go("ask")
            if busy:
                return self._go("fill")
            if not g("r1", "X101") and not g("r1", "M202") and g("r1", "M101"):       # 사람이 하우징을 뺐다
                self.lost = self.lost or self.clock()
                if self.clock() - self.lost > 3.0:
                    # R1 의 완료 신호(M403)는 0.1초도 안 돼서 자주 놓친다 (12/23 실물에서 세 번 다). R1 이 넣다가 에러 없이 일을 마쳤고 하우징이 떠났으면 비전 1 로 간 것이다
                    if self.st == "fill" and not g("r1", "M404"):
                        return self._go("check")
                    return self._go("fail", "R1 자리의 하우징이 빠졌음")
            else:
                self.lost = 0.0
            if self.st == "ask" and not r1.get("ask"):
                self._go("r1")
            return
        if self.st == "check":
            j = g("v1", "D153")
            if not self.cur.get("v1") and j in (2, 3) and self.clock() - self.t0 > 1.0:
                self.cur["v1"] = "OK" if j == 2 else "NG"
            if self.cur.get("v1") and r3_busy and g("main", "D312") in CODES:
                self.cur["code"] = g("main", "D312")
            if self.cur.get("code") and r3_end:
                return self._finish()
            if self.clock() - self.t0 > TRACK_S:
                return self._go("fail", "다시 검사하는 팩을 놓침 · 상자 확인")

    def _finish(self) -> None:
        row = {"t": self.cur["t"], "fill": self.cur["fill"], "v1": self.cur["v1"], "res": CODES[self.cur["code"]], "s": round(time.time() - self.cur["t"])}
        self.hist = (self.hist + [row])[-KEEP:]
        self._go("idle")
        self.cur = {}
        if self.store:
            try:
                save(self.store, json.dumps({"hist": self.hist}))
                add(self.store.with_name(f"rework-{datetime.now():%Y%m%d}.jsonl"), json.dumps({**row, "t": datetime.fromtimestamp(row["t"]).isoformat(timespec="seconds")}, ensure_ascii=False))
            except OSError as e:
                log.warning("리워크 기록 저장 실패: %s", e)

    def state(self) -> dict:
        r = self.r1()
        a = r if r and r.get("ask") else None
        h = (r or {}).get("hint") or {}
        see = h.get("slots") or []
        w = self.why()
        return {"st": "send" if self.gen and self.st in ("idle", "fail") else self.st, "n": self.g("main", "D165"), "auto": self.g("main", "M286"), "ok": not w, "why": w,
                "conds": self.conds() if self.st in ("idle", "fail") else [], "s": round(self.clock() - self.t0) if self.st not in ("idle", "fail") else 0, "msg": self.msg,
                "ask": a and {"t": a["ask"], "same": bool(a.get("same")), "hint": h.get("slots") or ([a["out"]] if a.get("out") else []), "sending": bool(self.fill_box)},
                "fill": self.cur.get("fill") or [], "see": see if len(see) == 1 and self.st in ("back", "r1", "ask") else [], "v1": self.cur.get("v1") or "", "link": r is not None, "hist": self.hist[::-1]}
