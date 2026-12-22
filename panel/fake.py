"""PLC 없이 패널을 시험하는 가짜 라인 (--fake).

허브의 가짜 라인(bridge/sim/fake_line.py: 센서 · 스토퍼 · 판정 흐름)에, 패널 화면에 필요한 것을 더한다:
  - 로봇 단계 워드 (R1 D152 · R2 D251 · R3 D157), 트레이 · 매거진 · 상자 수량, 전압
  - 로봇이 버튼을 받는 모습: 켜진 버튼 비트를 0.5초 뒤 끄고 그 일을 한다 (M220 → D208 = 16 …)
실물 래더 · 로봇의 모형이 아니다. 화면과 버튼 경로를 시험하는 용도.
"""
from __future__ import annotations

import threading

from bridge.devices import Device
from bridge.sim.fake_line import FakeLine


class FakePanelLine(FakeLine):
    def __init__(self, cfg: dict, line, base: int = 16010):
        super().__init__({"fake": {"port_base": base, "spawn_s": 14, "ng_rate": 0.1}}, line)
        self.skip: set[str] = set()   # 시험용: 이 버튼은 로봇이 안 받는 것처럼
        self.paused = False            # R3 공정 정지 (M280 → M279)
        self.n = {"tray_p": 9, "tray_m": 10, "lids": 3, "ok": 2, "fng": 1, "rng": 1}

    def set(self, qualified: str, value) -> None:
        """비전 신호를 실제 래더처럼: 완료 비트는 0.06초만 켜지고, 판정은 D153 · D155 가 팩이 떠날 때까지 붙잡는다 (12/22 실제 라인에서 배움)"""
        put = super().set
        put(qualified, value)
        for trig, done, ok, state, here in (("v1.trigger", "v1.done", "v1.pass", "v1.judge_state", "v1.arrive"),
                                            ("r2.v2_trigger", "r2.v2_done", "r2.v2_pass", "r2.v2_state", "r2.rear")):
            if qualified == trig and value:
                put(state, 1)
            elif qualified == done and value:
                put(state, 2 if self.get(ok) else 3)
                put(trig, 0)
                threading.Timer(0.06, put, (done, 0)).start()
            elif qualified == here and not value:
                put(state, 0)

    def get(self, q: str):
        if not self.line.has(q):
            return None
        plc, tag = self.line.resolve(q)
        return self.models[plc.name].read(tag.device, 1, tag.device.is_bit)[0]

    def _robots(self) -> None:
        """로봇 셋의 단계와 수량을 돌리고, 버튼을 받는다."""
        self.set("r1.perm", 0); self.set("r2.perm", 0); self.set("main.perm", 0)
        self.set("r1.pack_4p", 1); self.set("vt.lo", 1470); self.set("vt.hi", 1530)
        t = 0
        while not self._stop.is_set():
            # 버튼: 로봇은 받은 뒤 0.5초에 끈다
            for q, fn in (("r1.btn_tray_p", lambda: self.n.update(tray_p=16)), ("r1.btn_tray_m", lambda: self.n.update(tray_m=16)),
                          ("r1.btn_resume", lambda: None), ("r2.btn_refill", lambda: self.n.update(lids=4)),
                          ("r2.btn_resume", lambda: None), ("main.btn_ok_empty", lambda: self.n.update(ok=0)),
                          ("main.btn_fng_empty", lambda: self.n.update(fng=0)), ("main.btn_pal", lambda: None)):
                if self.get(q) and q not in self.skip:
                    fn()
                    threading.Timer(0.5, self.set, (q, 0)).start()
            ph = t % 30
            self.set("r1.state", 0 if ph < 4 else min(5, (ph - 4) // 4 + 1))
            self.set("r2.rstep", 0 if ph < 6 else min(6, (ph - 6) // 3 + 1))
            self.set("main.rstate", 3 if self.paused else 1 if 18 < ph < 26 else 0)
            if ph == 8: self.n["tray_p"] = max(0, self.n["tray_p"] - 1)
            if ph == 12: self.n["tray_m"] = max(0, self.n["tray_m"] - 1)
            if ph == 16: self.n["tray_p"] = max(0, self.n["tray_p"] - 1)
            if ph == 20: self.n["tray_m"] = max(0, self.n["tray_m"] - 1)
            if ph == 10: self.n["lids"] = max(0, self.n["lids"] - 1)
            if ph == 25:
                k = "fng" if t % 90 == 25 else "ok"
                self.n[k] = min(4, self.n[k] + 1)
            self.set("r1.tray_p", self.n["tray_p"]); self.set("r1.tray_m", self.n["tray_m"])
            self.set("r1.a_tray_p", int(self.n["tray_p"] == 0)); self.set("r1.a_tray_m", int(self.n["tray_m"] == 0))
            self.set("r2.lids", self.n["lids"]); self.set("r2.a_mag", int(self.n["lids"] == 0))
            self.set("main.box_ok", self.n["ok"]); self.set("main.box_fng", self.n["fng"]); self.set("main.box_rng", self.n["rng"])
            if ph == 22:
                self.set("vt.voltage", 1490 + (t * 7) % 30)
                self.set("vt.judge", 1)
            t += 1
            self.sleep(1)

    def _stops(self) -> None:
        """시작 M106 · 정지 M107 과 R3 긴급 정지 M300 (12/22 래더에서 읽은 대로).
        .120 · .110 은 M107 을 읽지 않는다. 켜지는 길: .150 M101 ↑ → B12C ↑ → .120 M101 → B20E ↑ → .110 M101, .120 이 서면 .110 도 선다"""
        was = {"r1": 1, "vt": 1}
        on = lambda plc, dev: self.models[plc].read(Device.parse(dev), 1, True)[0]
        while not self._stop.is_set():
            for n in ("r1", "v1", "r2"):
                if on(n, "M107") or (n == "r2" and on(n, "M257")):
                    self.set(f"{n}.running", 0)
                elif on(n, "M106"):
                    self.set(f"{n}.running", 1)
            for up, down in (("r1", "vt"), ("vt", "main")):
                now = on(up, "M101")
                if now and not was[up]:
                    self.set(f"{down}.running", 1)
                elif up == "vt" and was[up] and not now:
                    self.set(f"{down}.running", 0)
                was[up] = now
            if on("main", "M300") and on("main", "M442"):       # 하던 중에 서면 ERROR 로 남고, 'R3 재개' 로 풀린다
                self.set("main.robot_busy", 0)
                self.set("main.robot_error", 1)
            if on("main", "M280") and not on("main", "M442"):       # R3 는 사이클 끝에 읽는다
                self.paused = True
                self.set("main.rstate", 3)
                self.set("main.btn_pause", 0)
            if on("main", "M279"):
                self.paused = False
                self.set("main.rstate", 0)
                self.set("main.robot_error", 0)
                self.set("main.btn_resume", 0)
            self.set("main.perm", int((not on("main", "M101") or on("main", "M444")) and not on("main", "M442")))      # M266
            self._stop.wait(0.03)

    def start(self) -> None:
        super().start()
        threading.Thread(target=self._stops, name="fake-stops", daemon=True).start()
        threading.Thread(target=self._robots, name="fake-robots", daemon=True).start()
