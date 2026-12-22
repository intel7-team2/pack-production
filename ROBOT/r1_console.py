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
  - 화면 [비상정지]: 로봇을 바로 멈추고 하던 작업을 끝낸다 (r1_manual.Halt, 소프트웨어 정지 - 실제 비상정지 버튼을 대신하지 않는다).
  - 자동 운전을 끈 동안 조깅·그리퍼·단계별 동작(집기, QR, 놓기, 한 셀, 4셀)을 화면에서 (r1_manual.Manual). 자동 운전과 같은 함수라 같은 시퀀스다.
  - 트레이 초기화(1번 칸부터)도 화면에서. HMI 트레이 교체 완료(M220/M221)와 같다.
  - 운전하지 않는 동안은 HMI 버튼(M203 수동)을 받지 않는다.
  - 로봇 에러로 멈추면 (충돌, 통신 끊김 등) 화면에 멈춘 자리가 나온다. [로봇 복구]로 충돌·위반 상태를 풀고(로봇을 움직이는 명령은 없음),
    [재개]를 누르면 그 자리에서 이어 간다. 비상정지·전원 꺼짐은 여기서 풀지 않는다 (현장과 Conty에서)
    (R1QRStation.recover: 위로 빠짐 -> 든 셀은 원래 칸에 되돌리고 같은 칸을 다시 집음. HMI 재개 M228도 같다).

탭 두 개 (키보드 1·2):
  R1 펜던트  : 디지털 트윈, 자동 운전 시작/정지, 로봇 조작부(조깅 등은 아직 자리만), 셀 삽입 현황, 트레이, PLC 신호, 기록
  QR · 비전 : QR 카메라 실시간, QR 판독 결과와 지금 하우징의 셀 QR, 지난 하우징들, V1 판정 기록과 사진

V1 판정은 V1 스테이션(vision-ai station/app.py, 기본 http://127.0.0.1:8500)에서 읽는다:
/api/bridge/history, /api/bridge/photo/{time}, /api/bridge/status. [V1 복구] 버튼만 /api/bridge/restart로 판독을 껐다 켠다. V1이 꺼져 있거나 느려도 그 칸만 비고 운전은 그대로다.
Page: static/r1_console.html. r1_watch.py(HMI용 보는 화면)는 따로 그대로.
"""
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque

import r1_qr
import r1_watch
import robot_watch
from common import StationError, stop_on_close
from r1_watch import SimRobot, quiet  # noqa: F401 - r1_qr_plc.py

V1_URL = "http://127.0.0.1:8500"     # V1 스테이션 (같은 PC). 다른 PC면 --console-v1 URL
V1_TIMEOUT = 1.5                     # s: V1이 답이 없으면 이만큼만 기다리고 빈칸
PHOTO_TIME = re.compile(r"^[0-9T:.\-]{10,40}$")
SENT_S = 3.0                         # QR을 읽은 뒤 이만큼은 HMI 중계에 그 화면(초록 테두리 + ID)을 준다. 패널 서버는 읽은 직후 한 장만 가져간다
HOLD_S = 1.5                         # QR을 읽은 화면(초록 테두리)을 실시간 화면 대신 보여 주는 시간
RECOVER_OPS = (2, 8, 15)             # [로봇 복구]가 푸는 상태: 위반, 충돌, 위반(HARD). 꺼짐·비상정지(0, 1, 9)는 현장에서
RECOVER_S = 15                       # 복구 명령 뒤 대기 상태가 되기를 기다리는 시간 s
IDLE_S = 0.25                        # 운전하지 않을 때 로봇·PLC를 읽는 간격
SPEED_MIN = 10                       # 화면에서 내릴 수 있는 로봇 속도 % (위 끝은 로봇 최대 100%)


# ---------------------------------------------------------------- 카메라: 켜 둔 채 계속 받기
CAM_LOST = 2.0      # 이만큼 새 화면이 없으면 끊긴 것으로 본다 s (보통 초당 27장)
CAM_RETRY = 2.0     # 끊긴 동안 다시 열어 보는 간격 s
CAM_SETTLE = 1.0    # 다시 연 뒤 밝기가 맞을 때까지 QR을 읽지 않는 시간 s
CAM_WAIT = 30.0     # QR을 읽으려는데 끊겨 있으면 로봇이 선 채 기다리는 시간 s. 넘으면 에러 3 (셀을 다 못 읽은 것으로 돌리지 않는다)


class LiveCamera(r1_qr.Camera):
    """r1_qr.Camera와 같이 열고 같은 decode()로 읽는다. 차이: 프레임을 한 스레드가 계속 받고, read()는 그중 새 것만 읽는다.
    USB가 빠졌다 꽂히면 같은 스레드가 다시 연다 (OpenCV는 한 번 끊긴 카메라를 스스로 되살리지 못한다, 12/22)."""

    def __init__(self, index=None, backend=r1_qr.QR_BACKEND):
        super().__init__(index, backend)
        self.again = None if index is not None else lambda: r1_qr.Camera(None, backend).cap    # 번호로 고른 카메라는 빠지면 번호가 바뀌므로 다시 열지 않는다
        self.check = lambda: None      # 기다리는 동안 부름 (화면 비상정지면 예외)
        self.settle = 0.0
        self.cond = threading.Condition()
        self.f, self.n, self.t = None, 0, time.monotonic()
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
                if self.lost and self.again:
                    self._reopen()
                time.sleep(0.05)
                continue
            if time.monotonic() < self.settle:
                continue
            with self.cond:
                self.f, self.n, self.t = f, self.n + 1, time.monotonic()
                self.cond.notify_all()

    @property
    def lost(self):
        return time.monotonic() - self.t > CAM_LOST

    def _reopen(self):
        """카메라 스레드에서만. 같은 장치가 다시 보일 때까지 CAM_RETRY마다. 로봇·PLC는 기다리지 않는다"""
        print("QR 카메라 끊김 - USB를 확인하세요. 다시 꽂으면 저절로 연결됩니다")
        quiet(self.cap.release)
        while not self._stop:
            try:
                new = self.again()
            except (Exception, SystemExit) as e:  # noqa: BLE001 - 아직 없거나 안 열림: 계속 해 본다
                self.error = str(e).split("\n")[0]
                time.sleep(CAM_RETRY)
                continue
            if hasattr(self.cap, "_w"):            # 보는 화면이 감싼 것(r1_watch.TapCap)은 두고 속만 바꾼다
                self.cap._real = new
            else:
                self.cap = new
            self.error, self.settle = "", time.monotonic() + CAM_SETTLE
            self.t = self.settle                   # 다시 연 뒤에도 화면이 안 나오면 CAM_LOST 뒤에 또 연다
            print("QR 카메라 다시 연결됨")
            return

    def wait_back(self):
        """로봇이 카메라 앞에 선 채: 끊겨 있으면 돌아올 때까지. CAM_WAIT를 넘으면 StationError(3) -> [재개]"""
        if not self.lost and time.monotonic() >= self.settle:
            return
        print(f"  QR 카메라가 끊겨 있음 - 다시 연결될 때까지 {CAM_WAIT:g}초까지 기다림")
        n, end = self.n, time.monotonic() + CAM_WAIT
        while self.n == n:
            self.check()
            if time.monotonic() > end:
                raise StationError(3, "QR 카메라 끊김 - USB를 꽂고 화면이 나오면 [재개]")
            with self.cond:
                self.cond.wait(0.1)

    def read(self, timeout=r1_qr.QR_TIMEOUT, keep_on=None):
        """r1_qr.Camera.read와 같은 약속: timeout 동안 QR 문자열, 못 읽으면 None. keep_on()이 False면 그만"""
        if keep_on is None:                        # 도는 중(keep_on)에는 기다리지 않는다. 다 돈 뒤의 read()가 기다린다
            self.wait_back()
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


def mark_qr(cv2, frame, hit, code):
    """판독 화면에 관제 화면과 같은 초록 테두리와 ID 표를 그린 JPEG. 받은 화면(frame)은 바꾸지 않는다"""
    import numpy as np
    green, dark = (74, 224, 139), (24, 32, 16)           # BGR. 관제 화면의 #8BE04A
    h, w = frame.shape[:2]
    im = cv2.resize(frame, (r1_watch.FRAME_W, round(h * r1_watch.FRAME_W / w)), interpolation=cv2.INTER_AREA)
    h, w = im.shape[:2]
    q = np.array([[round(x * w), round(y * h)] for x, y in hit], np.int32)
    fill = im.copy()
    cv2.fillPoly(fill, [q], green)
    im = cv2.addWeighted(fill, 0.18, im, 0.82, 0)
    cv2.polylines(im, [q], True, green, 4, cv2.LINE_AA)
    font, size, thick, pad = cv2.FONT_HERSHEY_SIMPLEX, 1.1, 3, 10    # HMI에서는 폭 640으로 줄고 칸도 작다
    (tw, th), base = cv2.getTextSize(code, font, size, thick)
    bw, bh = tw + 2 * pad, th + base + 2 * pad
    (x0, y0), (x1, y1) = q.min(0), q.max(0)
    x = int(min(max(0, (x0 + x1 - bw) // 2), max(0, w - bw)))
    y = int(y0 - bh - 10 if y0 - bh - 10 >= 0 else min(y1 + 10, h - bh))    # 테두리 위, 자리가 없으면 아래
    cv2.rectangle(im, (x, y), (x + bw, y + bh), green, -1)
    cv2.putText(im, code, (x + pad, y + pad + th), font, size, dark, thick, cv2.LINE_AA)
    ok, buf = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 82])
    if not ok:
        raise ValueError("JPEG")
    return buf.tobytes()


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
        self.sent = None                   # HMI로 갈 마지막 판독 화면: (화면, 테두리, ID, 때)
        self.sent_jpg = (None, b"")
        self.auto_want = self.auto_on = False
        self.can_auto = False              # serve_station()이 돌 때만 버튼이 듣는다
        self.resume_req = False            # 화면 [재개]: 운전 스레드가 다음 틈에 station.resume() (HMI 재개 M228과 같다)
        self.idle_err = ""
        self.recover_req = False           # 화면 [로봇 복구]: 운전 스레드가 다음 틈에 do_recover()
        self.tray_req = []                 # 화면 [트레이 초기화]: 하우징 사이에 station.new_tray()
        self.cells_req = None              # 화면 [4셀/6셀]
        self.order_req = []                # 화면 집는 차례·시작 칸 (tray, "swap"/"start", 칸들, 누를 때 이미 집은 칸이었는지)
        self.tray_msg = None
        self.halt = self.man = None        # r1_manual (serve_station에서)
        self.halt_msg = ""
        self.recover_msg = None            # {"ok": bool|None, "text": ...} 마지막 복구 결과 (화면)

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
        code = a[0] if a else None
        self.sent = (self.frame, self.hit, code, time.time()) if isinstance(code, str) and code and self.hit else None

    def frame_jpeg(self, query):
        """화면은 n=을 붙여 부르고 테두리를 직접 그린다. n= 없이 부르는 것은 HMI로 보내는 중계(station_share)라 그려서 준다"""
        s = self.sent
        if "n=" in query or not s or self.reading or time.time() - s[3] > SENT_S:
            return self.picture()
        try:
            if self.sent_jpg[0] is not s:
                self.sent_jpg = (s, mark_qr(self.cv2, *s[:3]))
            return self.sent_jpg[1]
        except Exception:  # noqa: BLE001 - 못 그리면 전처럼 그냥 화면
            return self.picture()

    def on_scanned(self, code):
        super().on_scanned(code)
        s = self.slots.get(self.slot) or {}
        self.reads.appendleft({"at": time.time(), "slot": self.slot, "tray": s.get("tray"), "idx": s.get("idx"),
                               "code": code, "scan_s": self.scan_s, "spin": self.spin})

    def on_cycle_end(self, *a):
        full = len(self.slots) == len(self.station.slots) and all(s.get("done") or s.get("old") or s.get("skip") for s in self.slots.values())
        if self.t1 is None and full:              # 에러로 멈춘 사이클은 하우징 기록에 넣지 않는다 (재개해서 끝나면 그때)
            self.packs.appendleft({"housing": self.housing, "t0": self.t0, "t1": time.time(),
                                   "slots": {str(n): {k: s.get(k) for k in ("tray", "idx", "code", "scan_s", "done", "old", "skip")}
                                             for n, s in self.slots.items()}})
        super().on_cycle_end(*a)

    # ---- 운전 (main thread)
    def serve_station(self, station, cycles=None, auto=False):
        """r1_qr_plc.main()의 station.run() 자리. [자동 운전 시작]이면 station.run(), [정지]면 하던 하우징을 끝내고 여기로."""
        import r1_manual                                 # r1_qr_plc를 부르므로 여기서
        self.halt = r1_manual.Halt(station)
        self.man = r1_manual.Manual(station, self.halt, self)
        station.skip_check = self.halt.check
        if self.live:
            station.qr.cam.check = self.halt.check           # 카메라를 기다리는 동안에도 화면 비상정지가 바로 듣는다
        robot_watch.tap(station, "take_cell", lambda *_a: self.take_order(station, True))   # 도는 중이면 다음 셀을 집기 직전에
        self.auto_want, self.can_auto = bool(auto), True
        real_manual = station.manual

        def manual():                                    # 운전 루프가 사이클 사이마다 부른다 (PLC를 쓰는 스레드가 하나로)
            self.take_recover(station)
            self.take_trays(station)
            self.take_resume(station)
            real_manual()
        station.manual = manual
        stop_on_close()
        print("관제: 자동 운전 대기. 화면의 [자동 운전 시작]을 누르면 대기 위치로 간 뒤 PLC START를 받습니다"
              if not auto else "관제: 자동 운전 시작 (--auto)")
        try:
            while True:
                if not self.auto_want:
                    self.take_recover(station)
                    self.take_trays(station)
                    self.take_resume(station)
                    if not self.auto_want:
                        self.take_cells(station)
                        self.man.take()
                    self.idle_poll(station)
                    time.sleep(IDLE_S)
                    continue
                self.auto_on, self.man.ready = True, False
                print("자동 운전 시작")
                try:
                    station.run(cycles, keep_going=lambda: self.auto_want)
                except StationError as e:                    # HOME으로 가다 충돌 등: 프로그램은 켜 둔 채 자동 운전만 끈다
                    print(f"자동 운전 중단: {e}")
                    self.recover_msg = {"ok": False, "text": f"자동 운전 중단: {e}"}
                    self.auto_want = False
                    station.after_error = True
                    continue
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

    @staticmethod
    def used(station, tray, cells):
        return [station.turn_of(tray, c) < station.next_cell[tray] for c in cells]

    def take_order(self, station, picking=False):
        """운전 스레드에서. 멈춘 셀이 남은 트레이는 그 셀을 끝낼 때까지 기다린다 (recover가 차례를 되돌리므로)"""
        wait = []
        while self.order_req:
            r = self.order_req.pop(0)
            tray, kind, cells, used = r
            name = {"yellow": "노랑", "blue": "파랑"}[tray]
            if not picking and station.cur and station.cur["tray"] == tray:
                wait.append(r)
            elif self.used(station, tray, cells) != used or (kind == "move" and station.has_cell(tray, cells[1])):
                self.tray_msg = {"ok": False, "text": f"{name}: 그사이 집은 칸이라 안 바꿈"}
            else:
                try:
                    if kind == "move":
                        station.move_cell(tray, *cells)
                    elif kind == "swap":
                        station.swap_cells(tray, *cells)
                    else:
                        station.start_at(tray, cells[0])
                    self.tray_msg = {"ok": True, "text": f"{name} {cells[0]}→{cells[1]} 옮김" if kind == "move" else f"{name} {cells[0]}↔{cells[1]} 바꿈" if kind == "swap" else f"{name} {cells[0]}번부터"}
                except Exception as e:  # noqa: BLE001 - PLC 쓰기 실패 등: 화면에만
                    self.tray_msg = {"ok": False, "text": f"트레이 변경 오류: {e}"}
                    print(f"  {self.tray_msg['text']}")
        self.order_req += wait

    def ask_order(self, x):
        tray, st = x.get("tray"), self.station
        kind = next(k for k in ("move", "swap", "start") if k in x)
        cells = [x["start"]] if kind == "start" else x[kind]
        if (tray not in st.order or not isinstance(cells, list) or len(set(cells)) != (1 if kind == "start" else 2)
                or any(type(c) is not int or c not in st.order[tray] for c in cells)):
            return self.reply("칸 번호가 잘못됨", 400)
        if tray in self.tray_req:
            return self.reply("이 트레이는 초기화를 기다리는 중입니다. 초기화된 뒤에 바꾸세요")
        used = self.used(st, tray, cells)
        if kind == "swap" and all(used):
            return self.reply("둘 다 이미 집은 칸입니다")
        if kind == "move" and (not st.has_cell(tray, cells[0]) or st.has_cell(tray, cells[1])):
            return self.reply(f"{cells[0]}번에 셀이 있고 {cells[1]}번이 비어 있어야 합니다")
        if st.cur and st.cur["tray"] == tray and st.cur["idx"] in cells:
            return self.reply("지금 로봇이 다루는 칸입니다")
        self.order_req.append((tray, kind, cells, used))
        self.tray_msg = None
        return self.reply()

    def take_cells(self, station):
        n, self.cells_req = self.cells_req, None
        if n:
            try:
                station.set_cells(n)
                self.slots = {}                 # 화면의 지난 하우징 표시도 비운다
                self.tray_msg = {"ok": True, "text": f"{n}셀 하우징"}
            except Exception as e:  # noqa: BLE001
                self.tray_msg = {"ok": False, "text": str(e)}

    def take_trays(self, station):
        self.take_order(station)
        while self.tray_req:
            tray = self.tray_req.pop(0)
            try:
                print(f"화면: {tray} 트레이 초기화")
                station.new_tray(tray)
                self.tray_msg = None
            except Exception as e:  # noqa: BLE001 - PLC 쓰기 실패 등: 화면에만
                print(f"  트레이 초기화 실패: {type(e).__name__}: {e}")

    def take_recover(self, station):
        if not self.recover_req:
            return
        self.recover_req = False
        try:
            text, ok = self.do_recover(station), True
        except (Exception, SystemExit) as e:  # noqa: BLE001 - 복구 실패는 화면에만, 프로그램은 그대로
            text, ok = f"복구 실패: {e}", False
        self.recover_msg = {"ok": ok, "text": text}
        print(f"화면 로봇 복구: {text}")

    def do_recover(self, station):
        """충돌·위반 상태를 풀고 툴·감도를 맞춘다. 이동 명령은 내지 않는다 (움직이는 것은 [재개]부터)"""
        robot = station.robot
        indy = getattr(robot, "indy", None)
        if indy is None:
            return "가짜 로봇: 복구할 것 없음"
        op = int(indy.get_robot_data()["op_state"])
        name = robot.OP_NAMES.get(op, str(op))
        if op in RECOVER_OPS:
            print(f"로봇 복구 시작 (상태 {op} {name})")
            if hasattr(indy, "recover"):
                indy.recover()
            end = time.time() + RECOVER_S
            while (op := int(indy.get_robot_data()["op_state"])) != robot.OP_IDLE:
                if time.time() > end:
                    raise RuntimeError(f"{RECOVER_S}초가 지나도 대기 상태가 아님 (상태 {op} {robot.OP_NAMES.get(op, '')}) - Conty에서 확인")
                time.sleep(0.2)
        elif op != robot.OP_IDLE:
            raise RuntimeError(f"상태 {op} {name}은(는) 여기서 풀 수 없음 - 비상정지·전원을 보고 Conty에서 복구")
        station.prepare_robot()                     # 복구하면 툴 z가 210으로 돌아가는 일이 있다 -> 0으로, 감도도 평소 값
        station.after_error = True
        return f"{name}에서 대기 상태로 돌아옴" if name != robot.OP_NAMES.get(robot.OP_IDLE) else "이미 대기 상태 (툴·감도 확인함)"

    def take_resume(self, station):
        if self.resume_req:
            self.resume_req = False
            print("화면: 재개 (ERROR 해제, 멈춘 자리에서 다시)")
            station.resume()

    def idle_poll(self, station):
        """운전하지 않을 때: 화면이 멈춰 보이지 않게 로봇 위치와 PLC 핸드셰이크를 읽기만 한다 (같은 스레드라 운전과 겹치지 않음)"""
        try:
            station.look_refeed()
            if not (self.man.busy or self.man.req or self.man.held or self.man.placed):
                station.show_hmi_pack()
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

    # ---- 로봇 속도 (화면 [−] [+])
    def speed_view(self):
        s = self.station
        return {"now": round(s.speed_scale * 100), "min": SPEED_MIN, "max": 100, "ok": s.speed_ok} if s else None

    def ask_speed(self, x):
        v, pct = self.speed_view(), x.get("pct")
        if not v:
            return self.reply("운전 준비 중")
        if type(pct) is not int or not v["min"] <= pct <= v["max"]:
            return self.reply(f"속도는 {v['min']}~{v['max']}%", 400)
        if pct != v["now"]:
            self.station.set_speed(pct)
            print(f"화면: 로봇 속도 {v['now']}% -> {pct}% (다음 이동부터)")
        return self.reply()

    # ---- for the page
    def snapshot(self, since):
        return {**super().snapshot(since), **({"failed": {k: list(v) for k, v in self.station.unread.items()}} if self.station else {}),
                "reads": list(self.reads), "packs": list(self.packs), "v1_url": self.v1,
                "auto": {"can": self.can_auto, "want": self.auto_want, "on": self.auto_on, "idle_err": self.idle_err,
                         "resume": self.resume_req, "recover": self.recover_req, "recover_msg": self.recover_msg,
                         "recover_ops": RECOVER_OPS},
                "halt": {"on": bool(self.halt and self.halt.on), "text": self.halt_msg}, "tray_req": list(self.tray_req), "order_req": len(self.order_req), "tray_msg": self.tray_msg,
                "man": self.man.view() if self.man else None,
                "cur": getattr(self.station, "cur", None),
                "hmi_pack": getattr(self.station, "hmi_pack", None), "rework": self.rework_view(),
                "cells": getattr(self.station, "cells", 4),
                "layout": [[t, list(p[:3])] for t, p in self.station.slots] if self.station else None,
                "live": self.live, "cam_lost": bool(self.live and self.station.qr.cam.lost), "speed": self.speed_view()}

    def rework_view(self):
        s = self.station
        if not s:
            return None
        h = s.refeed_hint() if s.rework["back"] else None
        return {**s.rework, "hint": h, "ask": s.ask, "wait": s.skip_wait, "wait_msg": s.skip_msg, "same": bool(s.ask and s.gone), "look_err": s.look_err}

    def ask_rework(self, x):
        """셀 넣기 생략(skip)과 보내기(send), 한 칸 비우기(leave), 나간 하우징 잊기(forget), 와 있는 하우징이 무엇인지 고르기(fill) -> 이어서 재개"""
        s, every = self.station, list(range(1, len(self.station.slots) + 1))
        if x.get("send"):
            if not s.skip_wait:
                return self.reply("보낼 하우징이 아직 스토퍼에 없습니다")
            s.skip_msg, s.skip_go = "", True
            print("화면: 보내기")
            return self.reply()
        if "skip" in x:
            on = x["skip"]
            if type(on) is not bool:
                return self.reply("값이 잘못됨", 400)
            if on and (s.rework["out"] or s.rework["back"] or s.ask):
                return self.reply("재투입 하우징이 끝나거나 와 있는 하우징을 고른 뒤에 하세요")
            print(f"화면: {'다음 하우징 셀 넣기 생략 (이미 채운 하우징)' if on else '셀 넣기 생략 취소'}")
            if not on and s.skip_wait:                       # 하우징이 와 있다: 운전 스레드가 멈추고 무엇인지 묻는다
                s.skip_cancel = True
                return self.reply()
            s.set_rework(skip=on, **({"leave": 0} if on else {}))
            return self.reply()
        if "leave" in x:
            n = x["leave"]
            if n and s.rework["skip"]:
                return self.reply("셀 넣기 생략을 먼저 취소하세요")
            if type(n) is not int or n not in (0, *every):
                return self.reply("슬롯이 잘못됨", 400)
            if n and s.cells != 4:
                return self.reply("6셀 하우징은 RETRY-NG 박스 자리가 없어 R3가 에러로 멈춥니다. 4셀만 됩니다")
            if n and (s.rework["out"] or s.rework["kind"] == "leave"):
                return self.reply("한 칸 비운 하우징이 이미 나가 있습니다. 돌아와서 끝난 뒤에 하세요")
            s.set_rework(leave=n)
            print(f"화면: 다음 하우징 {'한 칸 비움: ' + 'ABCDEF'[n - 1] if n else '한 칸 비우기 취소'}")
            return self.reply()
        if x.get("forget"):
            if s.rework["kind"] == "refeed":
                return self.reply("돌아온 하우징을 채우는 중입니다")
            if s.ask:
                return self.reply("와 있는 하우징이 무엇인지 먼저 고르세요")
            s.set_rework(out=0, back=False)
            s.blind = False
            print("화면: 비운 채 나간 하우징을 잊음")
            return self.reply()
        same = x.get("fill") == "same"
        new, f = x.get("fill") == "new", x.get("fill")
        fill = every if new else [] if same else f if isinstance(f, list) and f else [f]    # 여러 칸이면 목록 (허브 추천)
        if len(fill) != len({str(n) for n in fill}) or any(type(n) is not int or n not in every for n in fill):
            return self.reply("슬롯이 잘못됨", 400)
        if not s.ask:
            return self.reply("지금은 고를 하우징이 없습니다")
        if same and not s.gone:
            return self.reply("넣다 멈춘 하우징이 없습니다. 빈 칸이나 새 하우징을 고르세요")
        why = self.start_block(x) or ("로봇 복구를 먼저 하세요" if (self.robot or {}).get("op") in RECOVER_OPS else "")
        if why:
            return self.reply(why)
        print(f"화면: 와 있는 하우징은 {'넣다 멈춘 그 하우징' if same else '새 하우징' if new else '재투입, 빈 칸 ' + '·'.join('ABCDEF'[n - 1] for n in fill)}")
        s.answer, s.ask = "same" if same else sorted(fill), ""
        self.resume_req, self.auto_want = True, True
        return self.reply()

    def stop_now(self):
        """화면 스레드에서 바로: 정지가 먼저, 나머지는 그다음"""
        self.auto_want = self.resume_req = self.recover_req = False
        self.man.req = None
        try:
            s = self.halt.stop()
        except Exception as e:  # noqa: BLE001
            self.halt_msg = f"정지 확인 실패: {e}"
            print(f"화면 비상정지: {self.halt_msg}")
            return self.reply("로봇이 멈췄는지 확인하지 못했습니다. 실제 비상정지 버튼을 누르세요! " + str(e), 500)
        self.halt_msg = f"{s:.2f}초 만에 멈춤"
        print(f"화면 비상정지: {self.halt_msg}")
        return self.reply()

    @staticmethod
    def reply(error="", code=409):
        return json.dumps({"ok": not error, "error": error}).encode(), "application/json", code if error else 200

    def start_block(self, x):
        """자동 운전·재개를 받을 수 없는 이유"""
        m = self.man
        if self.cells_req:
            return "하우징 종류를 바꾸는 중입니다. 잠시 뒤 다시 누르세요"
        if m.busy or m.req:
            return "수동 동작이 끝난 뒤에 누르세요"
        if m.held:
            return "수동으로 집은 셀을 들고 있습니다. [놓기] 또는 [되돌리기]를 먼저 하세요"
        if m.placed and not x.get("cleared"):
            return "수동으로 놓은 셀이 하우징에 있습니다. 셀을 빼고 [하우징 비움]을 누르세요"
        return ""

    def post(self, path, body):
        x = json.loads(body or b"{}")
        if path == "/api/v1/recover":
            return self.v1_recover()
        if path == "/api/stop":
            return self.stop_now() if self.halt else self.reply("운전 준비 중")
        if path == "/api/speed":
            return self.ask_speed(x)
        if path in ("/api/auto", "/api/resume", "/api/recover", "/api/tray", "/api/manual", "/api/unhalt", "/api/cleared", "/api/cells", "/api/rework"):
            if not self.can_auto:
                return self.reply("운전 준비 중")
            if self.halt.on and path not in ("/api/unhalt", "/api/tray") and not (path == "/api/rework" and "fill" not in x) and x.get("on") is not False:
                return self.reply("비상정지 중입니다. [비상정지 해제]를 먼저 누르세요")
        if path == "/api/unhalt":
            if self.auto_on or self.man.busy:
                return self.reply("하던 작업이 아직 정리되는 중입니다. 잠시 뒤 다시 누르세요")
            self.halt.on, self.halt_msg = False, ""
            print("화면: 비상정지 해제")
            return self.reply()
        if path == "/api/cleared":
            self.man.placed.clear()
            print("화면: 하우징 비움 확인 (수동으로 놓은 셀을 뺌)")
            return self.reply()
        if path == "/api/rework":
            return self.ask_rework(x)
        if path == "/api/cells":
            m, c = self.man, self.station.cur
            if x.get("n") not in (4, 6):
                return self.reply("셀 수가 잘못됨", 400)
            if self.station.hmi_pack:
                return self.reply(f"HMI 1에서 {self.station.hmi_pack}P를 골랐습니다. 라인을 정지하고 HMI 1에서 바꾸세요")
            if self.auto_on or self.auto_want or self.resume_req:
                return self.reply("자동 운전을 끈 뒤에 바꿀 수 있습니다")
            if m.busy or m.req or m.held or m.placed:
                return self.reply("수동 동작을 끝내고, 놓은 셀이 있으면 빼고 [하우징 비움]을 누른 뒤에 바꾸세요")
            if (c and (c["slot"] > 1 or c["stage"] not in ("pick", "back"))) or (not c and self.station.resume_step > 1):
                return self.reply("하던 하우징이 남아 있습니다. [재개]로 끝낸 뒤에 바꾸세요")
            self.cells_req = x["n"]
            return self.reply()
        if path == "/api/tray":
            trays = {"yellow": ["yellow"], "blue": ["blue"], "both": ["yellow", "blue"]}.get(x.get("tray"))
            if not trays:
                return self.reply("트레이 이름이 잘못됨", 400)
            held = self.man.held or (self.station.cur if not self.auto_on else None)
            if held and held["tray"] in trays:
                return self.reply("이 트레이에서 집다가 멈춘 셀이 있습니다. [재개] 또는 [되돌리기]로 끝낸 뒤에 하세요")
            if "move" in x or "swap" in x or "start" in x:
                return self.ask_order(x)
            self.order_req = [r for r in self.order_req if r[0] not in trays]
            self.tray_req += [t for t in trays if t not in self.tray_req]
            return self.reply()
        if path == "/api/manual":
            if self.auto_on or self.auto_want:
                return self.reply("자동 운전을 끈 뒤에 쓸 수 있습니다")
            return self.reply(self.man.ask(x))
        if path == "/api/auto":
            on = bool(x.get("on"))
            why = self.start_block(x) if on else ""
            if on and not why and x.get("cells", self.station.cells) != self.station.cells:
                why = "화면과 프로그램의 하우징 종류가 다릅니다. 새로고침(F5) 후 다시 누르세요"
            if why:
                return self.reply(why)
            if on != self.auto_want:
                print(f"화면: 자동 운전 {'시작' if on else '정지 (하던 하우징을 끝낸 뒤)'}")
            self.auto_want = on
            return json.dumps({"ok": True, "want": on}).encode(), "application/json", 200
        if path == "/api/recover":
            if not self.can_auto:
                return json.dumps({"ok": False, "error": "운전 준비 중"}).encode(), "application/json", 409
            self.recover_msg, self.recover_req = {"ok": None, "text": "복구 중"}, True
            return json.dumps({"ok": True}).encode(), "application/json", 200
        if path == "/api/resume":
            if not self.can_auto:
                return json.dumps({"ok": False, "error": "운전 준비 중"}).encode(), "application/json", 409
            op = (self.robot or {}).get("op")
            if op in RECOVER_OPS:
                return json.dumps({"ok": False, "error": "로봇이 아직 충돌·위반 상태입니다. [로봇 복구]를 먼저 누르세요"}).encode(), "application/json", 409
            why = self.start_block(x)
            if why:
                return self.reply(why)
            self.recover_msg = None
            self.resume_req, self.auto_want = True, True
            return json.dumps({"ok": True}).encode(), "application/json", 200
        return None

    def _v1_get(self, path):
        with urllib.request.urlopen(self.v1 + path, timeout=V1_TIMEOUT) as r:   # noqa: S310 - our own V1 station
            return r.read(), r.headers.get("Content-Type", "")

    def v1_state(self):
        """V1 판독 프로그램과 카메라 상태. 못 읽으면 None (화면 칸만 빈다)"""
        try:
            s = json.loads(self._v1_get("/api/bridge/status")[0])
            p = s.get("plc") or {}
            return {"running": s.get("running"), "link": p.get("link"), "camera": p.get("camera")}
        except Exception:  # noqa: BLE001
            return None

    def v1_recover(self):
        """[V1 복구]: V1 스테이션에 판독 프로그램을 껐다 켜라고 한다. 로봇과 .150은 건드리지 않는다"""
        try:
            req = urllib.request.Request(self.v1 + "/api/bridge/restart", data=b"", method="POST")
            with urllib.request.urlopen(req, timeout=15):   # noqa: S310 - our own V1 station
                print("화면: V1 복구 (판독 프로그램 다시 시작)")
                return self.reply()
        except urllib.error.HTTPError as e:
            if e.code in (404, 405):
                return self.reply("V1 스테이션이 예전 버전입니다. V1 스테이션 창을 닫고 다시 켜세요")
            try:
                why = json.loads(e.read())["detail"]
            except Exception:  # noqa: BLE001
                why = f"V1 스테이션 오류 {e.code}"
            return self.reply(str(why))
        except Exception as e:  # noqa: BLE001
            return self.reply(f"V1 스테이션 응답 없음 ({type(e).__name__})")

    def extra(self, path, query):
        if path == "/api/v1/state":
            return json.dumps(self.v1_state()).encode(), "application/json", 200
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
