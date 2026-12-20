"""R1 셀 투입 + 셀 QR (Indy7, 공압 그리퍼) - .150 PLC 연동판

r1_qr.py(단독 시험)의 동작을 그대로 쓰고, '한 벌 끝 -> Enter' 자리를 .150 PLC 핸드셰이크로 바꿨다.
좌표, 속도, 카메라 설정은 모두 r1_qr.py에서 가져온다. 좌표를 고칠 때는 r1_qr.py만 고치면 된다.
이 파일은 r1_qr.py, common.py와 같은 폴더에 둔다. r1_qr.py는 단독 시험용으로 그대로 남긴다.

한 사이클 = 하우징 1개 = 셀 4개
  슬롯 A: 노랑(+) -> Place1   슬롯 B: 파랑(-) -> Place1
  슬롯 C: 노랑(+) -> Place2   슬롯 D: 파랑(-) -> Place2
  셀마다 트레이에서 잡기 -> 카메라 앞 QR -> 슬롯에 놓기 (r1_qr.py의 pick / scan / place 그대로)
  QR을 못 읽어(6번 축을 돌려 봐도) 셀을 되돌리면 같은 색 다음 칸으로 다시 집는다.
  트레이 칸은 색마다 따로 센다 (1 -> 16). 남은 칸은 logs/r1_qr_plc_tray.json에 저장해 다시 켜도 이어 간다.

---------------------------------------------------------------- .150 PLC (2026-12-14 래더)
  M101 운전 중 (이 비트가 1일 때만 새 사이클)
  X101 하우징 감지   Y20 스토퍼 (M202 = 하우징 잡음)
  핸드셰이크  M400 READY  M401 START  M402 BUSY  M403 DONE  M404 ERROR
             D400 에러 코드 (1 잡기 실패, 2 트레이 빔, 3 타임아웃, 9 로봇)
             D401 결과 (1 셀 4개 투입 완료)
             D410~D413 슬롯 A~D에 넣은 셀의 트레이 칸 번호 (DB가 DONE 뒤에 읽는다)
  .150 래더 (12/14):  START = M101 · M202 · T1 · M400 · M403(b) · M404(b)
                      DONE↑ · ERROR(b) -> 스토퍼 내림 (RST M202, RST T1)
                      X107 버튼은 로봇이 READY가 아닐 때만 스토퍼 내림 (예비)
  내장 이더넷 오픈 설정: TCP / MC 프로토콜 / 5010, 바이너리, RUN 중 쓰기 허가

  HMI 표시 (R1 화면)
    D152 R1 상태 0 대기, 1~4 셀 A~D 투입 중, 5 완료    D201 단계 (= 지금 슬롯 1~4)
    D206 투입 완료 수량   D207 지금 집는 칸   D208 / D209 노랑(+) / 파랑(-) 남은 칸
  HMI 수동 버튼 (M203 수동 권한 = 운전 정지 중에만)
    M220 노랑(+) 트레이 교체 완료 -> 1번 칸부터   M221 파랑(-) 트레이 교체 완료
    M220·M221은 사이클 사이면 수동 권한 없이도 받는다. 나머지는 M203이 켜져 있어야 한다
    알람 비트 (로봇이 씀): M302 노랑(+) 트레이 빔   M303 파랑(-) 트레이 빔   M305 잡기·QR 실패
    M222 그리퍼 열기   M223 그리퍼 닫기   M227 홈으로 복귀   (번지 이름은 흡착 때의 VAC_OFF/VAC_ON 그대로)
    M228 재개: ERROR를 풀고 멈춘 슬롯부터 다시 (트레이 교체 뒤 누른다)
  프로그램을 다시 켜도 ERROR가 남아 있으면 풀고, 멈춘 슬롯(D201)부터 이어 간다 (놓인 셀 위에 또 놓지 않게)

실행
  python r1_qr_plc.py --fake-plc --fake-robot --fake-qr --cycles 2
        PC에서 순서만 확인 (장비 없이, 하우징 2개)
  python r1_qr_plc.py --fake-plc --robot --fake-qr --cycles 1 --speed 0.2
        PLC 없이 로봇만 하우징 1개 (좌표 확인용, 카메라 없이)
  python r1_qr_plc.py --robot --plc 192.168.3.150 --speed 0.3
        실제 운전 (.150 START를 기다림)

  --hub http://<허브 PC>:8771 : 셀마다 남긴 이벤트(logs/r1_events.jsonl)를 팩 라인 허브로 보냄 (덧붙임, 없어도 똑같이 돈다)

  --watch [포트] : 보는 화면 http://127.0.0.1:8781 (r1_watch.py, 읽기만. 이 프로그램이 주고받는 값과 카메라 화면을 옆에서 베낀다.
                   PLC·로봇·카메라에 따로 요청하지 않고, 화면이 고장 나도 로봇은 그대로 돈다)

  기록 (덧붙임, 라인 독립 원칙 bridge/README.md)
    logs/r1_events.jsonl  셀마다 battery-db 이벤트 한 줄: pack.cell_placed (phys_cell_id = QR, scan_attempts),
                          pack.cell_scan_failed (QR 실패로 트레이에 되돌림). r1.py와 같은 파일·모양이라 허브 설정 R1 그대로.
                          팩 번호는 허브가 그 시각 R1 구역의 팔레트로 붙인다 (.150에 팩 번호 번지가 없음).
    기록·저장이 실패해도(파일 잠김, 디스크 참) 출력만 하고 사이클은 계속한다.

  --console [포트] : PC 관제 화면 http://127.0.0.1:8785 (r1_console.py 화면, 읽기만). 관제 화면에서 운전까지 하려면 r1_console.py로 켠다
  --trays-full : 노랑·파랑 트레이를 16칸 다 채웠을 때 붙인다 (저장된 남은 칸을 무시하고 1번 칸부터)
  --new-housing : 빈 하우징이라 슬롯 A부터 (지난 ERROR가 남아 있어도 멈춘 슬롯에서 이어 가지 않는다)
  --yellow-start N / --blue-start N : 그 색을 N번 칸부터 (일부만 남은 트레이)

필요한 것: pip install pymcprotocol  (r1_qr.py와 같이 zxing-cpp, opencv-python)
"""
import argparse
import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

# VS Code가 indy312가 아닌 파이썬으로 실행하면(neuromeka 없음) indy312 파이썬으로 다시 실행한다 (r1_qr.py와 같음)
INDY_PY = Path(r"E:\kjw\envs\indy312\Scripts\python.exe")
if __name__ == "__main__":
    try:
        import neuromeka  # noqa: F401
    except ImportError:
        if INDY_PY.exists() and Path(sys.executable).resolve() != INDY_PY.resolve():
            import subprocess
            print(f"neuromeka가 없는 파이썬({sys.executable}) -> {INDY_PY} 로 다시 실행")
            sys.exit(subprocess.call([str(INDY_PY), *sys.argv]))

import r1_qr                                   # common.py 경로도 r1_qr.py가 잡아 준다
from r1_qr import (R1QR, Camera, FakeCamera, ROBOT_IP, HOME, PLACES, ROWS, COLS,
                   make_robot, print_tray_info, log)
from common import PLC, FakePLC, FakeRobot, Station, StationError, fmt

# ======================================================== PLC 번지 (.150)
PLC_IP = "192.168.3.150"
PLC_PORT = 5010
HS = dict(READY="M400", START="M401", BUSY="M402", DONE="M403", ERROR="M404",
          CODE="D400", RESULT="D401")
TRAY_POS = ("D410", "D411", "D412", "D413")    # 슬롯 A~D에 넣은 셀의 트레이 칸
RESULT_OK = 1

RUN = "M101"             # .150 운전 중
HOUSING_SEN = "X101"     # .150 하우징 감지
STOPPER_UP = "Y20"       # .150 스토퍼 출력 (상승 확인 센서가 없어 출력으로 대신)

PERM = "M203"            # 수동 권한 (HMI)
STEP = "D201"            # 단계 = 지금 슬롯 1~4
STATE = "D152"           # 0 대기, 1~4 셀 A~D 투입 중, 5 완료
INSERT_CNT = "D206"      # 투입 완료 수량
CUR_CELL = "D207"        # 지금 집는 트레이 칸
REMAIN = {"yellow": "D208", "blue": "D209"}    # 남은 칸 (+ / -)
BTN = dict(YELLOW_NEW="M220", BLUE_NEW="M221", VAC_OFF="M222", VAC_ON="M223", HOME="M227",
           RESUME="M228")
TRAY_EMPTY = {"yellow": "M302", "blue": "M303"}      # HMI 알람 (래더는 안 씀)
GRIP_FAIL = "M305"

# 슬롯 A~D: (트레이 색, PLACES 안의 자리 0 = Place1, 1 = Place2)
SLOTS = (("yellow", 0), ("blue", 0), ("yellow", 1), ("blue", 1))
SLOT_NAME = "ABCD"
QR_RETRY = 3             # QR을 못 읽어 되돌렸을 때 같은 색 다음 칸으로 몇 번까지 다시 집을지

TRAY_CELLS = ROWS * COLS
STATE_FILE = r1_qr.HERE / "logs" / "r1_qr_plc_tray.json"

# ======================================================== 기록 (덧붙임: 실패해도 사이클은 계속)
STATION_CODE = "PACK-R1"
EVENT_FILE = r1_qr.HERE / "logs" / "r1_events.jsonl"   # r1.py와 같은 파일 (허브 R1 스풀)
ORIENT = {"yellow": 1, "blue": 2}                    # battery-db orientation: 1 = + 극 위(노랑), 2 = - 극 위(파랑)


def log_event(event_type, payload, entity_id=None):
    """battery-db POST /events 한 건 모양으로 한 줄. 예외를 밖으로 내보내지 않는다"""
    event = {"event_id": str(uuid.uuid4()), "source": "PACK", "station_code": STATION_CODE,
             "event_type": event_type, "entity_id": entity_id, "payload": payload,
             "occurred_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds")}
    try:
        EVENT_FILE.parent.mkdir(parents=True, exist_ok=True)
        with EVENT_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")
    except Exception as e:  # noqa: BLE001
        print(f"  [기록 실패, 계속 진행] {event_type}: {type(e).__name__}: {e}")


def safe(what, fn, *args, **kw):
    """기록·저장 같은 덧붙임 호출: 실패하면 출력만"""
    try:
        fn(*args, **kw)
    except Exception as e:  # noqa: BLE001
        print(f"  [{what} 실패, 계속 진행] {type(e).__name__}: {e}")


class R1QRStation(Station):
    name = "R1"
    perm = PERM
    always = (BTN["YELLOW_NEW"], BTN["BLUE_NEW"])
    step_dev = STEP
    run_dev = RUN
    emg_dev = None           # .150에는 비상정지 번지가 아직 없음 (X104는 정지)
    retreat_on_error = True  # 에러면 위로 빠진 뒤 HOME (그리퍼는 닫은 채)
    retreat_lift = r1_qr.RETREAT_LIFT

    def __init__(self, plc, robot, camera, speed_scale, next_cell):
        super().__init__(plc, robot, HS, HOME, speed_scale)
        self.qr = R1QR(robot, camera, speed_scale=speed_scale, wait_after_place=False)
        self.next_cell = next_cell          # {"yellow": 다음에 집을 칸, "blue": ...}
        self.inserted = 0
        self.show_trays()
        self.plc.set_word(STATE, 0)
        if self.plc.bit(HS["ERROR"]):          # 지난번 에러로 끝났으면: 멈춘 슬롯부터, ERROR 해제
            print("  지난 ERROR가 남아 있음 -> 해제하고 멈춘 슬롯부터 이어 감")
            self.resume()

    # ---- 트레이 칸
    def save_trays(self):
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(self.next_cell), encoding="utf-8")

    def show_trays(self):
        for tray, dev in REMAIN.items():
            self.plc.set_word(dev, max(0, TRAY_CELLS - self.next_cell[tray] + 1))

    def take_cell(self, tray):
        idx = self.next_cell[tray]
        if idx > TRAY_CELLS:
            raise StationError(2, f"{tray} 트레이 빔 - 채운 뒤 HMI 트레이 교체 완료(M220/M221)")
        self.next_cell[tray] = idx + 1
        safe("트레이 칸 저장", self.save_trays)   # 못 저장하면 다시 켤 때 --yellow/blue-start로 맞춘다
        self.show_trays()
        return idx

    def on_button(self, dev, result, reason=""):
        log_event("operator.result", {"device": dev, "result": result, "reason": reason, "by": "hmi"})

    def on_error(self, e):
        for tray, dev in TRAY_EMPTY.items():
            self.plc.set_bit(dev, e.code == 2 and self.next_cell[tray] > TRAY_CELLS)
        self.plc.set_bit(GRIP_FAIL, e.code == 1)

    def clear_alarms(self):
        for dev in (*TRAY_EMPTY.values(), GRIP_FAIL):
            self.plc.set_bit(dev, False)

    def resume(self):
        super().resume()
        self.clear_alarms()

    def new_tray(self, tray):
        self.next_cell[tray] = 1
        self.plc.set_bit(TRAY_EMPTY[tray], False)
        safe("트레이 칸 저장", self.save_trays)
        self.show_trays()
        o = ORIENT[tray]                            # 로봇이 받은 뒤에만 남긴다 (막힌 버튼은 기록 없음). bind = scan: 셀은 QR로 정한다
        log_event("tray.loaded", {"orientation": o, "capacity": TRAY_CELLS, "bind": "scan"},
                  f"TRAY{'+-'[o - 1]}:{datetime.now(timezone.utc):%Y%m%d%H%M%S}")
        print(f"  {tray} 트레이 교체: 1번 칸부터")

    # ---- 한 슬롯: 집기 -> QR -> 놓기
    def one_slot(self, n):
        tray, place = SLOTS[n - 1]
        for attempt in range(1, QR_RETRY + 1):
            idx = self.take_cell(tray)
            self.plc.set_word(CUR_CELL, idx)
            p = self.qr.pick(tray, idx)                 # 잡기 실패면 StationError(1)
            code = self.qr.scan()
            if code is None:
                self.qr.put_back(p)
                safe("기록", log, tray, idx, None, "qr_fail", scan_s=self.qr.scan_s, spin_deg=self.qr.spin_deg)
                log_event("pack.cell_scan_failed", {"orientation": ORIENT[tray], "tray_pos": idx, "attempts": 1,
                                                    "slot": n, "action": "put_back"})
                continue
            q = PLACES[tray][place]
            print(f"  QR: {code} -> 슬롯 {SLOT_NAME[n - 1]} ({tray} Place{place + 1}) {fmt(q)}")
            self.qr.place(q)
            self.plc.set_word(TRAY_POS[n - 1], idx)     # PLC 먼저, 기록은 그다음
            safe("기록", log, tray, idx, code, "placed", place + 1, scan_s=self.qr.scan_s, spin_deg=self.qr.spin_deg)
            log_event("pack.cell_placed", {"slot": n, "orientation": ORIENT[tray], "tray_pos": idx,
                                           "phys_cell_id": str(code), "scan_attempts": attempt})
            return
        raise StationError(1, f"슬롯 {SLOT_NAME[n - 1]}: QR {QR_RETRY}번 연속 실패")

    # ---- Station이 부르는 부분
    def cycle(self, start):
        # 래더 START 조건에 스토퍼(M202)가 있지만, 출력도 한 번 더 본다
        self.wait(STOPPER_UP, timeout=5)
        if start == 1:
            for dev in TRAY_POS:
                self.plc.set_word(dev, 0)
        for n in range(start, len(SLOTS) + 1):
            self.step(n)
            self.plc.set_word(STATE, n)
            self.one_slot(n)
            self.inserted += 1
            self.plc.set_word(INSERT_CNT, self.inserted)
        self.qr.safe_home()                             # 위로 빠진 뒤 HOME (하우징 위에서 빠져야 PLC가 보내도 안전)
        self.plc.set_word(STATE, 5)
        return RESULT_OK

    def move_j(self, pose, speed=50):
        # Station.run이 시작할 때 HOME으로 보내는 이동: 바로 가지 않고 먼저 위로 똑바로 올라간다
        if pose == self.home:
            self.qr.safe_home(speed)
            return
        super().move_j(pose, speed)

    def retreat(self):
        # 에러·HMI 홈 버튼: r1_qr.py와 같은 높이 규칙으로 위로 빠진 뒤 HOME (그리퍼 닫은 채)
        self.qr.retreat()

    def buttons(self):
        return {
            BTN["YELLOW_NEW"]: lambda: self.new_tray("yellow"),
            BTN["BLUE_NEW"]: lambda: self.new_tray("blue"),
            BTN["VAC_OFF"]: lambda: self.qr.grip(False),
            BTN["VAC_ON"]: lambda: self.qr.grip(True),
            BTN["HOME"]: self.retreat,
            BTN["RESUME"]: self.resume,
        }

    def do_cycle(self):
        super().do_cycle()
        self.plc.set_word(STATE, 0)


def load_trays(a):
    """남은 칸: --trays-full -> 1번 칸부터, 아니면 저장 파일, 그것도 없으면 1번 칸부터. --yellow/blue-start가 우선"""
    cells = {"yellow": 1, "blue": 1}
    if not a.trays_full and STATE_FILE.exists():
        try:
            saved = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            cells.update({k: int(saved[k]) for k in cells if k in saved})
            print(f"저장된 트레이 칸에서 이어 감: {cells}")
        except (ValueError, KeyError) as e:
            print(f"트레이 저장 파일을 못 읽음 ({e}) - 1번 칸부터")
    if a.yellow_start:
        cells["yellow"] = a.yellow_start
    if a.blue_start:
        cells["blue"] = a.blue_start
    return cells


def make_fake_plc():
    """PLC 없이 시험: .150 래더 흉내. DONE이 켜지면 START를 끄고, DONE이 꺼지면 다음 하우징 START.
    ERROR가 켜져 있는 동안은 START를 내지 않는다 (실제 래더의 M404(b))"""
    def ladder(plc, dev, value):
        if dev in (HS["DONE"], HS["ERROR"]):
            plc.mem[HS["START"]] = 0 if plc.mem.get(HS["DONE"]) or plc.mem.get(HS["ERROR"]) else 1
    init = {RUN: 1, HS["START"]: 1, HOUSING_SEN: 1, STOPPER_UP: 1}
    return FakePLC(init, on_set=ladder)


def main(argv=None, standalone=False):
    """standalone = r1_console.py가 부름: 관제 화면이 이 프로그램의 본체 (카메라 실시간, 화면의 자동 운전 시작/정지)"""
    ap = argparse.ArgumentParser(description="R1 관제 (셀 투입 + 셀 QR + V1, .150 PLC 연동)" if standalone
                                 else "R1 셀 투입 + 셀 QR, .150 PLC 연동")
    ap.add_argument("--robot", nargs="?", const=ROBOT_IP, default=ROBOT_IP,
                    help=f"Indy7 IP. 안 주면 r1_qr.py의 ROBOT_IP ({ROBOT_IP})")
    ap.add_argument("--fake-robot", action="store_true", help="로봇 없이 동작을 화면에 출력")
    ap.add_argument("--plc", default=PLC_IP, help=f".150 IP (기본 {PLC_IP})")
    ap.add_argument("--port", type=int, default=PLC_PORT, help=f"MC 프로토콜 포트 (기본 {PLC_PORT})")
    ap.add_argument("--fake-plc", action="store_true", help="PLC 없이 (래더 흉내)")
    ap.add_argument("--camera", type=int, default=None, help="카메라 번호로 직접 고르기. 안 주면 r1_qr.QR_CAMERA 장치를 찾음")
    ap.add_argument("--camera-backend", choices=["msmf", "dshow"], default=r1_qr.QR_BACKEND,
                    help=f"카메라 여는 방식 (기본 {r1_qr.QR_BACKEND}. 12/18까지는 dshow)")
    ap.add_argument("--fake-qr", action="store_true", help="카메라 없이 가짜 QR ID")
    ap.add_argument("--speed", type=float, default=0.4, help="속도 배율 (12/20: 0.3 -> 0.4)")
    ap.add_argument("--cycles", type=int, default=None, help="하우징 몇 개만 하고 끝 (기본: 계속)")
    ap.add_argument("--trays-full", action="store_true", help="노랑·파랑 트레이를 16칸 다 채웠을 때")
    ap.add_argument("--new-housing", action="store_true",
                    help="빈 하우징: 지난 ERROR가 남아 있어도 첫 슬롯부터 (셀이 든 하우징에는 쓰지 않는다)")
    ap.add_argument("--yellow-start", type=int, default=0, help="노랑(+)을 N번 칸부터")
    ap.add_argument("--blue-start", type=int, default=0, help="파랑(-)을 N번 칸부터")
    ap.add_argument("--hub", help="팩 라인 허브 주소 (예: http://192.168.3.x:8771). 주면 logs/r1_events.jsonl을 허브로 보냄")
    ap.add_argument("--watch", nargs="?", type=int, const=8781, default=None, metavar="포트",
                    help="보는 화면 (읽기만) http://127.0.0.1:8781")
    ap.add_argument("--console", nargs="?", type=int, const=8785, default=None, metavar="포트",
                    help="PC 관제 화면 (읽기만) http://127.0.0.1:8785: R1 펜던트 + QR · V1 판정 (r1_console.py)")
    ap.add_argument("--console-v1", default=None, metavar="URL",
                    help="관제 화면이 V1 판정을 읽을 V1 스테이션 주소 (기본 http://127.0.0.1:8500)")
    ap.add_argument("--no-torque-log", action="store_true",
                    help="충돌 여유 기록(logs/r1_torque.csv, 동작마다 바깥 힘 최대값) 끄기. 실제 로봇일 때 기본으로 켜짐")
    ap.add_argument("--pick-down", type=float, default=r1_qr.PICK_DOWN,
                    help=f"트레이 칸에서 티칭 좌표보다 더 내려가는 깊이 mm (기본 {r1_qr.PICK_DOWN})")
    if standalone:
        ap.set_defaults(console=8785)
        ap.add_argument("--auto", action="store_true", help="켜자마자 자동 운전 시작 (안 주면 화면의 [자동 운전 시작]을 누를 때)")
    a = ap.parse_args(argv)

    global EVENT_FILE, STATE_FILE
    fake = EVENT_FILE.parent / "fake"
    if a.fake_plc or a.fake_robot or a.fake_qr:   # 시험 기록이 허브 스풀에 섞이면 DB에 가짜 셀이 들어간다
        EVENT_FILE = fake / EVENT_FILE.name
        r1_qr.LOG_FILE = fake / r1_qr.LOG_FILE.name
        print(f"가짜 장비 시험: 기록은 {fake} (실제 허브 스풀과 따로)")
    if a.fake_robot:   # 로봇이 실제로 집으면 (가짜 QR·PLC여도) 트레이 칸은 실제로 비므로 실제 파일에 남긴다
        STATE_FILE = fake / STATE_FILE.name
        print(f"가짜 로봇: 트레이 칸도 {fake}")

    for n in (a.yellow_start, a.blue_start):
        if n and not 1 <= n <= TRAY_CELLS:
            ap.error(f"--yellow-start / --blue-start는 1~{TRAY_CELLS}")

    r1_qr.PICK_DOWN = a.pick_down          # cell_pose()가 r1_qr 쪽 값을 읽는다
    print(f"트레이 픽 높이: 티칭 좌표 - {a.pick_down} mm")
    print_tray_info()

    if a.fake_robot:
        robot = FakeRobot()
        if a.watch or a.console:
            from r1_watch import SimRobot
            robot = SimRobot(HOME)
    else:
        robot = make_robot(a.robot)

    if a.fake_plc:
        plc = make_fake_plc()
    else:
        print(f"PLC {a.plc}:{a.port} 연결")
        plc = PLC(a.plc, a.port)

    watches = []    # 덧붙임: 화면을 못 띄워도 로봇은 그대로 돈다
    conn = {"robot": not a.fake_robot, "plc": not a.fake_plc, "speed": a.speed}
    if a.watch:
        try:
            import r1_watch
            w, plc = r1_watch.start(plc, a.watch, r1_qr, conn)
            watches.append(w)
        except Exception as e:  # noqa: BLE001
            print(f"보는 화면 준비 실패, 화면 없이 진행: {type(e).__name__}: {e}")
    if a.console:
        try:
            import r1_console
            w, plc = r1_console.start(plc, a.console, r1_qr, conn, a.console_v1 or r1_console.V1_URL)
            watches.append(w)
        except Exception as e:  # noqa: BLE001
            print(f"관제 화면 준비 실패, 화면 없이 진행: {type(e).__name__}: {e}")

    hub = None
    if a.hub:  # 덧붙임: 허브가 꺼져 있거나 여기서 실패해도 로봇은 그대로 돈다
        try:
            sys.path.insert(0, str(r1_qr.HERE.parent))
            from bridge.hub_client import HubClient
            hub = HubClient(a.hub, "R1", EVENT_FILE, info={"script": "r1_qr_plc.py"}).start()
            print(f"허브로 보냄: {a.hub} (station R1, {EVENT_FILE.name})")
        except Exception as e:  # noqa: BLE001
            hub = None
            print(f"허브 연결 준비 실패, 허브 없이 진행: {type(e).__name__}: {e}")

    live = standalone and a.console and "r1_console" in sys.modules
    if a.fake_qr:
        cam = FakeCamera()
    elif live:   # 관제: 카메라를 켜 둔 채 계속 받고, QR은 그 화면에서 읽는다
        cam = sys.modules["r1_console"].LiveCamera(a.camera, a.camera_backend)
    else:
        cam = Camera(a.camera, a.camera_backend)
    torque = None
    try:
        station = R1QRStation(plc, robot, cam, a.speed, load_trays(a))
        for w in watches:
            w.hub = hub
            safe("보는 화면 연결", w.attach, station, cam, r1_qr.QR_ROI)
        if not a.fake_robot and not a.no_torque_log:   # 덧붙임: 읽기만, 실패해도 로봇은 그대로
            try:
                import r1_torque
                torque = r1_torque.attach(station)
            except Exception as e:  # noqa: BLE001
                print(f"충돌 여유 기록 준비 실패, 기록 없이 진행: {type(e).__name__}: {e}")
        if a.new_housing:
            station.resume_step = 1            # 첫 사이클만. 도는 중 에러가 나면 다시 멈춘 슬롯부터
            print("  빈 하우징: 단계 1부터 시작")
        console = next((w for w in watches if hasattr(w, "serve_station")), None) if standalone else None
        if console:
            console.serve_station(station, a.cycles, a.auto)
        elif standalone and not a.auto:
            print("관제 화면을 띄우지 못해 [자동 운전 시작] 버튼이 없습니다. 바로 운전하려면 --auto, 또는 r1_qr_plc.py로 실행")
        else:
            station.run(a.cycles)
    finally:
        if torque:
            torque.close()
        cam.close()
        if hub:
            try:
                hub.stop()
            except Exception:  # noqa: BLE001
                pass


if __name__ == "__main__":
    main()
