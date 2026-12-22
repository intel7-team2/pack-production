"""판정 순간의 사진 한 장씩 (V4.2, 12/22). 영상은 받지 않는다.

    V1  비전 1  : .140 D153 이 2(PASS) · 3(NG)이 되는 순간 → 방금 판정한 사진 (셀이 제대로 들어갔는지)
    V2  비전 2  : .130 D155 가 2(PASS) · 3(NG)이 되는 순간 → 방금 판정한 사진 (뚜껑이 제대로 결합됐는지)
    QR  R1 카메라: 셀 QR 을 읽은 순간        → 읽은 화면 (R1 프로그램이 읽은 뒤 1.5초 동안 그 화면을 들고 있다)
    R2  R2 카메라: 뚜껑을 찾은 순간 (D251 1 → 2) → 그때 화면

왜 바꿨나: 전에는 중계의 영상 연결을 계속 열어 두었다. 판정 사진은 가끔 한 장씩만 와서 5초 동안 새 사진이 없으면 연결이 끊겼고,
화면은 90초 뒤에야 다시 붙었다. 브라우저는 지나간 장면을 1,000장까지 들고 있어 메모리도 300 MB 넘게 썼다.

완료 비트(M461 · M463)를 보지 않는 까닭 (12/22 실제 라인): 래더가 완료를 받는 즉시 다음 단계로 가고 비전이 곧 끄므로 0.1초도 안 켜져 있다.
0.15초마다 읽으면 놓친다. D153 · D155 는 팩이 떠날 때까지 판정을 붙잡고 있다.

지키는 것: 읽기만 한다. PLC · 비전 · 로봇에 아무것도 쓰지 않는다. 사진이 안 와도 판정 글자 · 버튼 · 라인은 그대로다.
중계(tools/station_share)는 옛것 그대로여도 된다. 새 중계면 '새 사진이 생기면 바로 답하기'(?after=)를 써서 더 빠르다.
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from datetime import datetime
from pathlib import Path

log = logging.getLogger("panel.shots")

TICK_S = 0.04          # PLC 읽은 값을 들여다보는 간격 (읽기 자체는 scan_ms 마다)
LATE_S = 6.0           # 판정 뒤 이만큼 기다려도 새 사진이 없으면 '사진 안 옴'
RETRY_S = 0.12         # 옛 중계: 새 사진이 됐는지 다시 묻는 간격
POLL_S = 2.0           # PLC 연결이 없을 때: 판정 순간을 모르니 이 간격으로 새 사진이 있나만 본다

# 이름: (판정 상태 태그, 비전을 안 쓰는 시험 스위치). 상태 0 없음 · 1 찍는 중 · 2 PASS · 3 NG · 4 건너뜀(비전 1 NG)
JUDGE = {"V1": ("v1.judge_state", ("v1.bypass",)), "V2": ("r2.v2_state", ("r2.bypass_v2", "r2.bypass_alone"))}
LID_STEP = "r2.rstep"                 # 1 찾기 → 2 집기 = 뚜껑을 찾음
CAMS = ("QR", "V1", "R2", "V2")
LIVE = ("QR", "R2")                    # 판정 사진이 아니라 그 순간의 카메라 화면


class Cam:
    """카메라 하나. 사진을 받는 일은 자기 스레드에서 한다 (느린 중계가 다른 카메라를 막지 않게)."""

    def __init__(self, name: str, shots: "Shots"):
        self.name, self.shots = name, shots
        self.n, self.t, self.st = 0, 0.0, "off"      # 사진 번호 · 받은 때 · off(중계 없음) wait(찍는 중) get(받는 중) ok late
        self.img, self.ctype, self.key, self.hash = b"", "image/jpeg", "", ""
        self.cv = threading.Condition()
        self.job: tuple | None = None                  # (까닭, 사건 시각, 새 사진이어야 하나)
        threading.Thread(target=self._loop, name=f"shot-{name}", daemon=True).start()

    def ask(self, why: str, fresh: bool = True) -> None:
        with self.cv:
            self.job = (why, time.time(), fresh)
            self.st = "get" if self.n else self.st
            self.cv.notify()

    def _take(self, got, fresh: bool) -> bool:
        body, ctype, key = got
        h = hashlib.md5(body).hexdigest()
        if fresh and (key == self.key if key else h == self.hash):
            return False                               # 아직 앞 사진
        with self.cv:
            self.img, self.ctype, self.key, self.hash = body, ctype, key, h
            self.n, self.t, self.st = self.n + 1, time.time(), "ok"
        return True

    def _loop(self) -> None:
        while not self.shots.stopped.is_set():
            with self.cv:
                self.cv.wait_for(lambda: self.job or self.shots.stopped.is_set(), timeout=1.0)
                job, self.job = self.job, None
            if not job:
                continue
            why, at, fresh = job
            done, warm = False, fresh or self.name not in LIVE
            while not done and time.time() - at < LATE_S and not self.job and not self.shots.stopped.is_set():
                try:
                    got = self.shots.fetch(self.name, self.key if fresh else "", min(2.0, max(0.2, LATE_S - (time.time() - at))))
                except Exception as e:  # noqa: BLE001 — 중계가 꺼짐: 다음 번에 다시
                    got = None
                    log.debug("%s 사진 못 받음: %s", self.name, e)
                if got and not got[2] and not warm:     # 옛 중계의 실시간 카메라: 첫 답은 묵은 장면일 수 있다 → 깨우고 다시
                    warm = True
                    time.sleep(0.3)
                    continue
                done = bool(got) and self._take(got, fresh)
                if not done:
                    time.sleep(RETRY_S)
            if done:
                self.shots.record(self.name, why, time.time() - at, len(self.img))
            elif not self.job and why != "poll":
                with self.cv:
                    self.st = "late" if self.n else "off"
                self.shots.record(self.name, why, None, 0)


class Shots:
    def __init__(self, val, stations, log_dir: Path | None = None):
        """val(태그) = 지금 값 (PLC 연결이 없으면 None), stations = 중계 찾기 · 받기"""
        self.val, self.stations, self.log_dir = val, stations, log_dir
        self.stopped = threading.Event()
        self.cams = {n: Cam(n, self) for n in CAMS}
        self.was: dict[str, object] = {}
        self.next_poll: dict[str, float] = {}

    def fetch(self, name: str, after: str, wait: float):
        return self.stations.shot(name, after, wait)

    def start(self) -> None:
        threading.Thread(target=self._run, name="shots", daemon=True).start()

    def stop(self) -> None:
        self.stopped.set()
        for c in self.cams.values():
            with c.cv:
                c.cv.notify_all()

    # ---- 순간 찾기 ----
    def _edge(self, key: str, now) -> tuple:
        old, self.was[key] = self.was.get(key), now
        return old, now

    def _run(self) -> None:
        qr_next = 0.0
        while not self.stopped.wait(TICK_S):
            try:
                have = {n for n, c in self.stations.status()["cams"].items() if c.get("ok")}
                for n, c in self.cams.items():
                    if n not in have:
                        if c.st != "off":
                            with c.cv:
                                c.st = "off"
                    elif not c.n and time.time() >= self.next_poll.get(n, 0) and not c.job:
                        self.next_poll[n] = time.time() + POLL_S          # 켠 뒤 첫 사진: 지금 있는 것
                        c.ask("poll", fresh=False)
                    elif c.st == "off":
                        with c.cv:
                            c.st = "ok"
                for n, (state, bypass) in JUDGE.items():
                    if n in have:
                        self._judge(n, state, bypass)
                if "R2" in have:
                    self._lid()
                if "QR" in have and time.time() >= qr_next:
                    busy = self.val("r1.robot_busy")
                    qr_next = time.time() + (0.2 if busy or busy is None else 1.0)
                    self._qr()
            except Exception:  # noqa: BLE001 — 사진 때문에 패널이 서면 안 된다
                log.exception("사진 순간 찾기 오류")
                time.sleep(1.0)

    def _slow(self, n: str, fresh: bool = True) -> None:
        if time.time() >= self.next_poll.get(n, 0) and self.cams[n].n and not self.cams[n].job:
            self.next_poll[n] = time.time() + POLL_S
            c = self.cams[n]
            with c.cv:
                c.job = ("poll", time.time() - LATE_S + 0.3, fresh)       # 한 번만 묻고 만다
                c.cv.notify()

    def _judge(self, n: str, state: str, bypass: tuple) -> None:
        s0, s1 = self._edge(state, self.val(state))
        if s1 is None:                                     # PLC 연결 없음
            return self._slow(n)
        if s1 == 1 and s0 not in (1, None):
            self._waiting(n)
        elif s1 in (2, 3) and s0 not in (2, 3, None):
            if any(self.val(b) for b in bypass):           # 우회 중: 비전이 본 것이 아니다
                self._idle(n)
            else:
                self.cams[n].ask("판정")
        elif s1 in (0, 4):
            self._idle(n)

    def _waiting(self, n: str) -> None:
        with self.cams[n].cv:
            self.cams[n].st = "wait"
        threading.Thread(target=self._wake, args=(n,), daemon=True).start()

    def _idle(self, n: str) -> None:
        """찍기만 하고 결과 없이 끝남 (멈춤 · 건너뜀): '찍는 중' 을 남기지 않는다"""
        c = self.cams[n]
        with c.cv:
            if c.st == "wait" and not c.job:
                c.st = "ok"

    def _wake(self, n: str) -> None:
        """옛 중계는 누가 물은 뒤에야 비전 프로그램을 보기 시작한다 → 찍기 시작할 때 미리 깨운다"""
        try:
            self.stations.shot(n, "", 0)
        except Exception:  # noqa: BLE001
            pass

    def _lid(self) -> None:
        s0, s1 = self._edge(LID_STEP, self.val(LID_STEP))
        if s1 is None:
            return self._slow("R2")
        if s1 == 1 and s0 not in (1, None):
            self._waiting("R2")
        elif s0 == 1 and s1 >= 2:
            self.cams["R2"].ask("뚜껑 찾음", fresh=False)
        elif s1 != 1:
            self._idle("R2")

    def _qr(self) -> None:
        got = self.stations.get("R1", "robot.json")
        try:
            d = json.loads(got[0].decode("utf-8")) if got else {}
        except ValueError:
            d = {}
        p0, p1 = self._edge("qr.phase", d.get("phase") if d else None)
        c = self.cams["QR"]
        if p1 is None:
            return self._slow("QR")
        if p1 == "scan" and p0 not in ("scan", None):
            self._waiting("QR")
        elif p0 == "scan" and p1 in ("place", "back"):
            c.ask("QR 읽음" if p1 == "place" else "QR 못 읽음", fresh=False)
        elif p1 != "scan":
            self._idle("QR")

    # ---- 화면 · 기록 ----
    def status(self) -> dict:
        return {n: {"n": c.n, "st": c.st, "t": round(c.t, 1)} for n, c in self.cams.items()}

    def picture(self, name: str):
        c = self.cams.get(name.upper())
        if not c:
            return None
        with c.cv:
            return (c.img, c.ctype) if c.img else None

    def record(self, name: str, why: str, took: float | None, size: int) -> None:
        if why == "poll" or not self.log_dir:
            return
        row = {"t": datetime.now().isoformat(timespec="milliseconds"), "cam": name, "why": why,
               "ms": None if took is None else round(took * 1000), "kb": round(size / 1024)}
        try:
            with open(self.log_dir / f"shots-{datetime.now():%Y%m%d}.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        except OSError:
            pass
