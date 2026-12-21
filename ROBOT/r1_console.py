"""R1 관제 프로그램: 이것 하나로 R1 자동 운전 + QR 카메라 실시간 + V1 판정을 한 화면(http://127.0.0.1:8785)에서

    python r1_console.py --robot                 실제 (켜기만 하면 로봇은 가만히, 화면의 [자동 운전 시작]으로 운전)
    python r1_console.py --robot --auto          켜자마자 자동 운전
    python r1_console.py --fake-plc --fake-robot --fake-qr    장비 없이
    run\\r1.bat -Console, START_R1_CONSOLE.bat, 바탕화면 "R1 관제"

r1_qr_plc.py와 같은 운전(같은 R1QRStation, 같은 PLC 핸드셰이크·번지)을 이 프로그램이 직접 돌린다. 옵션도 r1_qr_plc.py와 같다.
r1_qr_plc.py와 동시에 켜지 않는다 (QR 카메라와 .150 R1 포트는 한 프로그램만 쓴다).
다른 점:
  - QR 카메라를 켜 둔 채 계속 받아 화면에 보여 주고, QR은 그 화면에서 읽는다 (LiveCamera).
    로봇이 QR 자리에 선 뒤에 찍힌 화면만 읽는다 (앞 셀 화면으로 기록되지 않게, QR_DROP장 더 건너뜀).
  - 자동 운전은 화면의 [자동 운전 시작]/[정지]로. 정지는 하던 하우징을 끝낸 뒤 멈추고 READY를 끈다.
    급히 멈출 때는 지금처럼 비상정지, 또는 이 창 닫기 (로봇 정지 후 꺼짐).
  - 운전하지 않을 때도 로봇 위치와 PLC 신호를 읽어 화면에 보인다 (읽기만).
  - 운전하지 않는 동안은 HMI 버튼(M203 수동)을 받지 않는다.
  - 로봇 에러로 멈추면 (충돌, 통신 끊김 등) 화면에 멈춘 자리가 나오고, Conty에서 복구한 뒤 [재개]를 누르면 그 자리에서 이어 간다
    (R1QRStation.recover: 위로 빠짐 -> 든 셀은 원래 칸에 되돌리고 같은 칸을 다시 집음. HMI 재개 M228도 같다).

탭 두 개 (키보드 1·2):
  R1 펜던트  : 디지털 트윈, 자동 운전 시작/정지, 로봇 조작부(조깅 등은 아직 자리만), 셀 삽입 현황, 트레이, PLC 신호, 기록
  QR · 비전 : QR 카메라 실시간, QR 판독 결과와 지금 하우징의 셀 QR, 지난 하우징들, V1 판정 기록과 사진

V1 판정은 V1 스테이션(vision-ai station/app.py, 기본 http://127.0.0.1:8500)에서 읽기만 한다:
/api/bridge/history, /api/bridge/photo/{time}. V1이 꺼져 있거나 느려도 그 칸만 비고 운전은 그대로다.
Page: static/r1_console.html. r1_watch.py(HMI용 보는 화면)는 따로 그대로.
"""
import json
import re
import threading
import time
import urllib.parse
import urllib.request
from collections import deque

import r1_qr
import r1_watch
from common import stop_on_close
from r1_watch import SimRobot, quiet  # noqa: F401 - r1_qr_plc.py

V1_URL = "http://127.0.0.1:8500"     # V1 스테이션 (같은 PC). 다른 PC면 --console-v1 URL
V1_TIMEOUT = 1.5                     # s: V1이 답이 없으면 이만큼만 기다리고 빈칸
PHOTO_TIME = re.compile(r"^[0-9T:.\-]{10,40}$")
HOLD_S = 1.5                         # QR을 읽은 화면(초록 테두리)을 실시간 화면 대신 보여 주는 시간
IDLE_S = 0.25                        # 운전하지 않을 때 로봇·PLC를 읽는 간격


# ---------------------------------------------------------------- 카메라: 켜 둔 채 계속 받기
class LiveCamera(r1_qr.Camera):
    """r1_qr.Camera와 같이 열고 같은 decode()로 읽는다. 차이: 프레임을 한 스레드가 계속 받고, read()는 그중 새 것만 읽는다."""

    def __init__(self, index=None, backend=r1_qr.QR_BACKEND):
        super().__init__(index, backend)
        self.cond = threading.Condition()
        self.f, self.n, self.t = None, 0, 0.0
        self.show = []                 # 읽어 보는 프레임마다 부름 (관제 화면이 그 화면에 QR 테두리를 그린다)
        self.error, self._stop = "", False
        self.th = threading.Thread(target=self._loop, name="qr-camera", daemon=True)
        self.th.start()

    def _loop(self):
        while not self._stop:
            try:
                ok, f = self.cap.read()            # 다음 프레임까지 기다림 (약 30장/s)
            except Exception as e:  # noqa: BLE001 - 카메라가 빠져도 스레드는 남아 다시 받는다
                ok, f, self.error = False, None, f"{type(e).__name__}: {e}"
            if not ok:
                time.sleep(0.05)
                continue
            with self.cond:
                self.f, self.n, self.t = f, self.n + 1, time.time()
                self.cond.notify_all()

    def read(self, timeout=r1_qr.QR_TIMEOUT, keep_on=None):
        """r1_qr.Camera.read와 같은 약속: timeout 동안 QR 문자열, 못 읽으면 None. keep_on()이 False면 그만"""
        with self.cond:
            seen = self.n + r1_qr.QR_DROP          # 부르기 전(로봇이 서기 전) 화면과 바로 다음 몇 장은 읽지 않는다
        start = time.time()
        notice = start + r1_qr.QR_NOTICE
        frame = None
        while (timeout is None or time.time() < start + timeout) and (keep_on is None or keep_on()):
            if time.time() >= notice:
                print(f"  QR 아직 못 읽음 ({time.time() - start:.0f}초) - 계속 읽는 중 (Ctrl+C = 중지)")
                notice += r1_qr.QR_NOTICE
                if r1_qr.QR_SAVE_FAIL and frame is not None:
                    r1_qr.save_frame(self.cv2, frame, "qr_fail")
            with self.cond:
                if self.n <= seen:
                    self.cond.wait(0.2)
                if self.n <= seen:
                    continue
                frame, seen = self.f, self.n
            for h in self.show:
                quiet(h, frame)
            code = self.decode(self.cv2.cvtColor(frame, self.cv2.COLOR_BGR2GRAY))
            if code:
                return code
        if timeout is not None and r1_qr.QR_SAVE_FAIL and frame is not None:
            r1_qr.save_frame(self.cv2, frame, "qr_fail")
        return None

    def close(self):
        self._stop = True
        self.th.join(1.0)
        self.cap.release()


# ---------------------------------------------------------------- 화면 + 운전
class Console(r1_watch.Watch):
    page = "r1_console.html"

    def __init__(self, meta, v1_url=V1_URL):
        super().__init__(meta)
        self.v1 = (v1_url or V1_URL).rstrip("/")
        self.reads = deque(maxlen=40)      # QR을 읽을 때마다 한 줄 (못 읽은 것도)
        self.packs = deque(maxlen=12)      # 끝난 하우징마다 슬롯 A~D의 셀 QR
        self.hold = 0.0                    # 이때까지는 실시간 화면 대신 QR을 읽은 화면
        self.live = False                  # 카메라를 계속 받는지 (LiveCamera)
        self.auto_want = self.auto_on = False
        self.can_auto = False              # serve_station()이 돌 때만 버튼이 듣는다
        self.resume_req = False            # 화면 [재개]: 운전 스레드가 다음 틈에 station.resume() (HMI 재개 M228과 같다)
        self.idle_err = ""

    # ---- what goes by (r1_watch.Watch가 하는 일에 기록만 더한다)
    def attach(self, station, cam, roi):
        super().attach(station, cam, roi)
        if isinstance(getattr(cam, "show", None), list):
            self.live = True
            cam.show.append(self.on_decode)

    def on_frame(self, ok, frame):
        """카메라 스레드의 모든 프레임. QR을 읽는 동안과 읽은 직후에는 on_decode의 화면을 둔다"""
        if not self.live:
            return super().on_frame(ok, frame)
        if ok and not self.reading and time.time() >= self.hold:
            self.frame, self.frame_n, self.hit = frame, self.frame_n + 1, None

    def on_decode(self, frame):
        self.frame, self.frame_n, self.hit = frame, self.frame_n + 1, None    # 곧 on_codes가 이 화면에 테두리를 단다

    def on_read_end(self, *a, **kw):
        super().on_read_end(*a, **kw)
        self.hold = time.time() + HOLD_S

    def on_scanned(self, code):
        super().on_scanned(code)
        s = self.slots.get(self.slot) or {}
        self.reads.appendleft({"at": time.time(), "slot": self.slot, "tray": s.get("tray"), "idx": s.get("idx"),
                               "code": code, "scan_s": self.scan_s, "spin": self.spin})

    def on_cycle_end(self, *a):
        full = len(self.slots) == 4 and all(s.get("done") or s.get("old") for s in self.slots.values())
        if self.t1 is None and full:              # 에러로 멈춘 사이클은 하우징 기록에 넣지 않는다 (재개해서 끝나면 그때)
            self.packs.appendleft({"housing": self.housing, "t0": self.t0, "t1": time.time(),
                                   "slots": {str(n): {k: s.get(k) for k in ("tray", "idx", "code", "scan_s", "done", "old")}
                                             for n, s in self.slots.items()}})
        super().on_cycle_end(*a)

    # ---- 운전 (main thread)
    def serve_station(self, station, cycles=None, auto=False):
        """r1_qr_plc.main()의 station.run() 자리. [자동 운전 시작]이면 station.run(), [정지]면 하던 하우징을 끝내고 여기로."""
        self.auto_want, self.can_auto = bool(auto), True
        real_manual = station.manual

        def manual():                                    # 운전 루프가 사이클 사이마다 부른다 (PLC를 쓰는 스레드가 하나로)
            self.take_resume(station)
            real_manual()
        station.manual = manual
        stop_on_close()
        print("관제: 자동 운전 대기. 화면의 [자동 운전 시작]을 누르면 대기 위치로 간 뒤 PLC START를 받습니다"
              if not auto else "관제: 자동 운전 시작 (--auto)")
        try:
            while True:
                if not self.auto_want:
                    self.take_resume(station)
                    self.idle_poll(station)
                    time.sleep(IDLE_S)
                    continue
                self.auto_on = True
                print("자동 운전 시작")
                try:
                    station.run(cycles, keep_going=lambda: self.auto_want)
                finally:
                    self.auto_on = False
                if getattr(station, "interrupted", False):
                    break                                    # Ctrl+C·창 닫기
                if self.auto_want:
                    print(f"하우징 {cycles}개 끝")
                    break                                    # --cycles
                print("자동 운전 정지 (화면). 다시 시작하려면 [자동 운전 시작]")
        except KeyboardInterrupt:
            print("\n끝")
        finally:
            self.can_auto = self.auto_want = False

    def take_resume(self, station):
        if self.resume_req:
            self.resume_req = False
            print("화면: 재개 (ERROR 해제, 멈춘 자리에서 다시)")
            station.resume()

    def idle_poll(self, station):
        """운전하지 않을 때: 화면이 멈춰 보이지 않게 로봇 위치와 PLC 핸드셰이크를 읽기만 한다 (같은 스레드라 운전과 겹치지 않음)"""
        try:
            for d in [station.run_dev] + list(station.hs.values()):
                if d:
                    (station.plc.word if d.startswith("D") else station.plc.bit)(d)
            if getattr(station.robot, "indy", None) is not None:
                station.robot.indy.get_robot_data()
            if self.idle_err:
                print("관제: 다시 읽힘")
            self.idle_err = ""
        except Exception as e:  # noqa: BLE001 - 읽기 실패는 화면에만
            msg = f"{type(e).__name__}: {e}"
            if msg != self.idle_err:
                print(f"관제: 로봇·PLC 읽기 실패 ({msg})")
            self.idle_err = msg

    # ---- for the page
    def snapshot(self, since):
        return {**super().snapshot(since), "reads": list(self.reads), "packs": list(self.packs), "v1_url": self.v1,
                "auto": {"can": self.can_auto, "want": self.auto_want, "on": self.auto_on, "idle_err": self.idle_err,
                         "resume": self.resume_req},
                "cur": getattr(self.station, "cur", None),
                "live": self.live}

    def post(self, path, body):
        if path == "/api/auto":
            on = bool(json.loads(body or b"{}").get("on"))
            if not self.can_auto:
                return json.dumps({"ok": False, "error": "운전 준비 중"}).encode(), "application/json", 409
            if on != self.auto_want:
                print(f"화면: 자동 운전 {'시작' if on else '정지 (하던 하우징을 끝낸 뒤)'}")
            self.auto_want = on
            return json.dumps({"ok": True, "want": on}).encode(), "application/json", 200
        if path == "/api/resume":
            if not self.can_auto:
                return json.dumps({"ok": False, "error": "운전 준비 중"}).encode(), "application/json", 409
            self.resume_req, self.auto_want = True, True
            return json.dumps({"ok": True}).encode(), "application/json", 200
        return None

    def _v1_get(self, path):
        with urllib.request.urlopen(self.v1 + path, timeout=V1_TIMEOUT) as r:   # noqa: S310 - our own V1 station
            return r.read(), r.headers.get("Content-Type", "")

    def extra(self, path, query):
        if path == "/api/v1/history":
            m = re.search(r"limit=(\d+)", query)
            n = min(int(m[1]) if m else 30, 200)
            try:
                body, _ = self._v1_get(f"/api/bridge/history?limit={n}")
                json.loads(body)
            except Exception as e:  # noqa: BLE001 - V1 off: the page shows a blank, nothing else changes
                body = json.dumps({"items": [], "error": f"{type(e).__name__}: {e}"}).encode()
            return body, "application/json", 200
        if path.startswith("/api/v1/photo/"):
            t = urllib.parse.unquote(path.removeprefix("/api/v1/photo/"))
            if not PHOTO_TIME.match(t):
                return b"", "image/jpeg", 404
            try:
                body, ctype = self._v1_get("/api/bridge/photo/" + urllib.parse.quote(t))
                return body, ctype or "image/jpeg", 200
            except Exception:  # noqa: BLE001
                return b"", "image/jpeg", 404
        return None


def start(plc, port, q, conn, v1_url=V1_URL):
    """q = the r1_qr module (taught points). Returns (console, plc to use from now on)."""
    trays = {t: [q.cell_pose(t, i)[:3] for i in range(1, q.ROWS * q.COLS + 1)] for t in q.TRAYS}
    w = Console({"trays": trays, "places": {t: [p[:3] for p in v] for t, v in q.PLACES.items()}, "qr": q.QR_POSE[:3],
                 "home": q.HOME[:3], "grip_len": q.GRIPPER_LEN, "qr_drop": q.QR_DROP, "conn": conn,
                 "v1": v1_url}, v1_url)
    return w, w.go(port, plc)


def main():
    import r1_qr_plc
    r1_qr_plc.main(standalone=True)


if __name__ == "__main__":
    main()
