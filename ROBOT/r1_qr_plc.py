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
             D405 이 팩에 넣은 셀 수 4 / 6 (DONE 전에 쓴다. 래더가 DONE↑에서 보고 .120 D807까지 넘긴다)
             M612 / M613 HMI 1에서 고른 4P / 6P (12/21 6P 래더). 새 하우징 START 때 읽어 셀 수로 쓴다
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
from common import PLC, EmergencyStop, FakePLC, FakeRobot, Station, StationError, fmt

# ======================================================== PLC 번지 (.150)
PLC_IP = "192.168.3.150"
PLC_PORT = 5010
HS = dict(READY="M400", START="M401", BUSY="M402", DONE="M403", ERROR="M404",
          CODE="D400", RESULT="D401")
TRAY_POS = ("D410", "D411", "D412", "D413")    # 슬롯 A~D에 넣은 셀의 트레이 칸
CELL_COUNT = "D405"      # 이 팩의 셀 수 4 / 6. .150 래더가 DONE↑에서 6이면 M410을 켠다 (docs/ladder-fixes-1221/cells)
RESULT_OK = 1
PACK_4P = "M612"         # HMI 1에서 고른 팩 종류 (.150 6P 래더, 정지 중에만 바뀜). 새 하우징 START 때 읽는다
PACK_6P = "M613"

RUN = "M101"             # .150 운전 중
HOUSING_SEN = "X101"     # .150 하우징 감지
REFEED = "B15D"          # .110 B25D: 재투입 역회전 중 (R3가 RETRY-NG 하우징을 R1로 되돌려 보냄). 읽기만
HOUSING_HELD = "M202"    # .150 하우징 잡음 (래치)
SEND_BTN = "X107"        # .150 작업완료 버튼: 셀 넣기를 생략하고 기다리는 하우징 보내기 (READY 중이라 래더는 무시한다)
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
SLOT_NAME = "ABCDEF"
V1_NAME = "ABCD"         # 비전 1의 4셀 칸 이름. R1과 같은 시계 방향이지만 시작 칸이 다르다 (docs/pack-tracking.md)
# 하우징 종류: 셀 수 -> 슬롯마다 (트레이 색, 놓는 자세). HMI 1 4P/6P(M612/M613)가 있으면 그것을 따르고,
# 없으면 관제 화면이나 --cells 6으로 고른다
HOUSINGS = {4: tuple((t, PLACES[t][i]) for t, i in SLOTS), 6: r1_qr.PLACES6}
QR_RETRY = 3             # QR을 못 읽어 되돌렸을 때 같은 색 다음 칸으로 몇 번까지 다시 집을지

TRAY_CELLS = ROWS * COLS
STATE_FILE = r1_qr.HERE / "logs" / "r1_qr_plc_tray.json"
GONE_S = 0.5             # s: 넣던 하우징이 이만큼 안 보이면 빠진 것으로 본다
SAME = "same"            # 화면의 답: 넣다 멈춘 그 하우징이다 (이어서)
REFEED_MAX_S = 300.0     # 허브의 201 기록이 이보다 오래됐으면 지금 하우징 것으로 보지 않는다 (역회전은 90초 안에 끝난다)
REFEED_EARLY_S = 60.0    # 201 기록은 역회전 시작 무렵에 생긴다. 그보다 이만큼 넘게 앞선 기록은 지난 재투입 것
LOOK_GAP_S = 2.0         # REFEED를 이보다 오래 못 봤으면 그 사이에 온 하우징은 재투입인지 모른다 (역회전은 네 대를 지나오므로 훨씬 길다)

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


SPEED_OK = 40       # 실물에서 확인한 속도 배율 % (12/21). 화면은 100%까지 올릴 수 있고, 넘으면 노랗게 보인다


class R1QRStation(Station):
    name = "R1"
    perm = PERM
    always = (BTN["YELLOW_NEW"], BTN["BLUE_NEW"])
    step_dev = STEP
    run_dev = RUN
    emg_dev = None           # .150에는 비상정지 번지가 아직 없음 (X104는 정지)
    retreat_on_error = True  # 에러면 위로 빠진 뒤 HOME (그리퍼는 닫은 채)
    retreat_lift = r1_qr.RETREAT_LIFT

    def __init__(self, plc, robot, camera, speed_scale, next_cell, order=None, unread=None, cells=4):
        super().__init__(plc, robot, HS, HOME, speed_scale)
        self.qr = R1QR(robot, camera, speed_scale=speed_scale, wait_after_place=False)
        self.turn_cap = r1_qr.TURN_SPEED               # 켤 때의 가로 이동 상한 (--turn-speed)
        self.speed_ok = SPEED_OK
        self.next_cell = next_cell          # {"yellow": 다음이 몇 번째인지, "blue": ...}. order가 기본이면 칸 번호와 같다
        self.order = order or {k: list(range(1, TRAY_CELLS + 1)) for k in next_cell}   # 집는 순서대로 실제 칸 번호 (관제 화면에서 바꾼다)
        self.unread = unread or {k: [] for k in next_cell}    # QR을 못 읽어 되돌린 칸: 차례는 지났지만 셀이 있다
        self.cells = cells                  # 하우징 셀 수 (HOUSINGS)
        self.inserted = 0
        self.after_error = False            # 에러 뒤 첫 사이클: Conty 복구로 바뀐 툴·감도부터 맞춘다
        self.cur = load_cur()               # 멈춘 슬롯 (집던/든/놓던 셀). 다시 켜도 이어 가게 파일에도 남긴다
        if self.cur:
            print(f"  멈춘 자리: 슬롯 {SLOT_NAME[self.cur['slot'] - 1]}, {self.cur['tray']} {self.cur['idx']}번 칸, "
                  f"{STAGE_NAME.get(self.cur['stage'], self.cur['stage'])} -> 거기서 이어 감")
            self.resume_step = self.cur["slot"]    # DONE을 안 보냈으니 하우징은 그대로 R1에 있다
        # 재투입 (한 칸 비워 보내고, 돌아오면 그 칸만). 다시 켜도 이어 가게 파일에 남긴다
        #   leave: 다음 하우징에서 비울 슬롯(0 = 다 넣음)  out: 비운 채 나가 있는 하우징의 빈 슬롯(0 = 없음)
        #   trays: 나가 있는 하우징의 D410~D413 (돌아오면 다시 쓴다)
        #   skip: 다음 하우징은 셀이 이미 차 있음 -> 로봇은 넣지 않고, 사람이 [보내기]를 누르면 DONE만 (DONE을 보낸 뒤에만 지운다)
        #   kind/fill: 지금 하우징의 종류(full, leave, refeed, skip)와 넣을 슬롯들. back: 재투입 하우징이 오는 중이거나 와 있음
        self.rework = load_rework()
        self.skip_wait = self.skip_go = self.skip_cancel = False    # [보내기]를 기다리는 중 / 화면에서 누름 / 화면에서 취소
        self.skip_msg = ""
        self.skip_check = lambda: None      # 기다리는 동안에도 화면 비상정지를 본다 (r1_console.py가 넣는다)
        self.answer = None                  # 화면에서 사람이 고른 답: 넣을 슬롯 목록
        self.ask = ""                       # 사람에게 물을 것 (화면)
        self.refeeds = None                 # --hub: refeed_lookup.RefeedLookup (비전1이 본 빈 칸 조회). 없으면 전과 같다
        self.back_at = None                 # 재투입 역회전을 처음 본 때: 그보다 한참 전의 201 기록은 이 하우징 것이 아니다
        self.finished = False
        self.hmi_pack = None                # HMI 1에서 고른 셀 수 4 / 6, 안 골랐으면 None
        self.looked_at, self.was_here, self.blind, self.look_err = 0.0, False, False, ""
        self.gone, self.gone_at = False, None    # 셀을 넣다 멈춘 하우징이 자리에서 빠졌었다: 지금 있는 것이 그것인지 모른다
        if self.rework["kind"] == "full" and not self.cur:
            self.rework.update(kind="", fill=[])
        self.show_trays()
        self.plc.set_word(STATE, 0)
        if self.plc.bit(HS["ERROR"]):          # 지난번 에러로 끝났으면: 멈춘 슬롯부터, ERROR 해제
            print("  지난 ERROR가 남아 있음 -> 해제하고 멈춘 슬롯부터 이어 감")
            self.resume()

    # ---- 트레이 칸
    def save_trays(self):
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps({**self.next_cell, "order": self.order, "unread": self.unread, "cells": self.cells}), encoding="utf-8")

    def show_trays(self):
        for tray, dev in REMAIN.items():
            self.plc.set_word(dev, max(0, TRAY_CELLS - self.next_cell[tray] + 1))

    def take_cell(self, tray):
        turn = self.next_cell[tray]
        if turn > TRAY_CELLS:
            raise StationError(2, f"{tray} 트레이 빔 - 채운 뒤 HMI 트레이 교체 완료(M220/M221)")
        idx = self.order[tray][turn - 1]
        self.drop_unread(tray)
        self.next_cell[tray] = turn + 1
        safe("트레이 칸 저장", self.save_trays)   # 못 저장하면 다시 켤 때 --yellow/blue-start로 맞춘다
        self.show_trays()
        return idx

    @property
    def slots(self):
        return HOUSINGS[self.cells]

    def set_cells(self, n):
        """하우징 종류 바꾸기. 빈 하우징에서만: 놓던 하우징이 있으면 거절"""
        if n not in HOUSINGS:
            raise StationError(9, f"{n}셀 하우징은 없음")
        if n == self.cells:
            return
        c = self.cur
        if c and c["slot"] == 1 and c["stage"] in ("pick", "back") and not self.gripper_closed():
            if c["stage"] == "pick":                # 첫 셀을 잡기 전에 멈춤: 셀은 칸에, 하우징은 비어 있다
                self.next_cell[c["tray"]] = self.turn_of(c["tray"], c["idx"])
            self.clear_cur()
            self.resume_step = 1
        if self.cur or self.resume_step > 1:
            raise StationError(9, "하던 하우징이 남아 있음 - [재개]로 끝낸 뒤에 바꾸세요")
        if self.rework["out"] or self.rework["back"]:
            raise StationError(9, "한 칸 비운 4셀 하우징이 아직 안 돌아옴 - 끝낸 뒤에 바꾸거나 [잊기]를 누르세요")
        self.set_rework(leave=0, kind="", fill=[])
        self.cells = n
        self.plc.set_word(STEP, 1)                  # 6셀을 끝낸 뒤의 6이 남아 있지 않게
        safe("하우징 종류 저장", self.save_trays)
        self.show_trays()
        print(f"  하우징: {n}셀")

    # ---- 재투입: 한 칸 비워 보내고, RETRY-NG로 돌아오면 그 칸만
    def set_rework(self, **kw):
        self.rework = {**self.rework, **kw}
        safe("재투입 상태 저장", save_rework, self.rework)

    @property
    def busy(self):
        """셀을 넣던 하우징이 있다 (아직 DONE을 안 보냄)"""
        return bool(self.cur or self.resume_step > 1 or self.rework["fill"])

    def look_refeed(self):
        """사이클 사이마다(운전하지 않을 때도): 재투입 역회전이 켜졌었는지 본다. 읽기만.
        못 본 사이에 온 하우징은 새것인지 돌아온 것인지 모르므로 blind -> 넣기 전에 사람에게 묻는다"""
        now, gap = time.monotonic(), time.monotonic() - self.looked_at > LOOK_GAP_S
        try:
            coming = self.plc.bit(REFEED)           # 이것부터: 꺼진 것을 봤으면 하우징은 이미 와 있다
            here = self.plc.bit(HOUSING_HELD) or self.plc.bit(HOUSING_SEN)
            self.look_err = ""
        except Exception as e:  # noqa: BLE001 - 나가 있는 하우징이 있으면 넣기 전에 묻는다
            self.blind = self.blind or (bool(self.rework["out"]) and not self.busy)
            if not self.look_err:
                print(f"  재투입 신호 {REFEED}를 못 읽음: {type(e).__name__}: {e}")
            self.look_err = str(e) or type(e).__name__
            return
        if coming and not self.rework["back"]:
            print("  재투입: 하우징이 돌아오는 중 (역회전)")
            self.back_at = now
            self.set_rework(back=True)
        if here and gap and not self.was_here and self.rework["out"] and not self.rework["back"] and not self.busy:
            self.blind = True
        if self.rework["back"] and not coming and not here and not self.busy:   # 오다 멈췄거나 손으로 뺌: 다음에 오는 것이 무엇인지 모른다
            self.blind = True
        # 재투입이 얽힌 때(한 칸 비운 하우징이 나가 있거나 여기 있음)만: 넣던 하우징을 손으로 바꿨을 수 있다. 센서 깜빡임은 뺀다
        rw = self.rework
        if here or not self.busy or not (rw["out"] or rw["back"] or rw["kind"] in ("leave", "refeed")):
            self.gone_at = None
        elif self.gone_at is None:
            self.gone_at = now
        elif now - self.gone_at >= GONE_S and not self.gone:
            self.gone = True
            print("  넣던 하우징이 자리에서 빠짐 -> 다음에 이어서 넣기 전에 묻는다")
        self.looked_at, self.was_here = now, here

    def manual(self):
        self.look_refeed()
        self.show_hmi_pack()
        super().manual()

    def refeed_hint(self):
        """허브가 아는 이 재투입 하우징의 빈 칸 (비전1 판정 -> R-NG 박스 칸 -> 201). 없거나 지난 것이면 None.
        slots: R1 슬롯 번호 (칸 대응 v1_to_r1이 아직 없으면 None)  sure: 묻지 않고 넣어도 되는 기록"""
        r = self.refeeds.last() if self.refeeds and self.cells == 4 else None
        if not r or str(r.get("at")) == self.rework["used"] or not -5 <= r["age_s"] <= REFEED_MAX_S:
            return None
        if self.back_at is not None and r["age_s"] > time.monotonic() - self.back_at + REFEED_EARLY_S:
            return None
        fill = r.get("fill")
        known = isinstance(fill, list) and r.get("refeed_check") == "ok"    # by_hand: 박스를 손으로 고친 뒤라 추천만
        colors = [{"pos": "yellow", "neg": "blue"}.get(f.get("want")) for f in fill or []]
        slots = [f.get("r1_slot") for f in fill or []]
        if not slots or any(type(n) is not int or not 1 <= n <= len(self.slots) for n in slots) or len(set(slots)) < len(slots):
            slots = None
        elif any(self.slots[n - 1][0] != c for n, c in zip(slots, colors)):    # 그 칸에 들어갈 극성이 아님: 칸 대응 설정이 틀렸다
            slots = None
        return {"at": str(r.get("at")), "slots": sorted(slots) if slots else None, "colors": colors, "known": known,
                "v1": str(fill[0].get("slot")) if known and len(fill) == 1 else "",
                "sure": known and bool(slots), "text": str(r.get("refeed_what") or "")}

    def plan(self):
        """새로 온 하우징에 넣을 슬롯을 정한다. 이미 셀이 있는 칸에 넣으면 부딪히므로, 모르면 넣지 않고 묻는다"""
        rw, every = self.rework, list(range(1, len(self.slots) + 1))
        hint = self.refeed_hint() if rw["back"] else None
        # 허브 기록과 R1이 비워 보낸 칸이 어긋난다: 박스에서 다른 팩이 먼저 나왔을 수 있다 (칸을 몰라도 개수·극성으로 안다)
        clash = bool(hint and hint["known"] and rw["out"] in every and
                     (hint["slots"] != [rw["out"]] if hint["slots"] else hint["colors"] != [self.slots[rw["out"] - 1][0]]))
        if self.answer:
            fill = [n for n in self.answer if n in every]
            kind = "full" if fill == every else "refeed"
        elif rw["back"] and not self.blind and not clash and hint and hint["sure"]:
            kind, fill = "refeed", hint["slots"]
            print(f"  재투입: 허브 기록으로 빈 칸을 앎 ({hint['text']})")
        elif rw["back"] and not self.blind and not clash and rw["out"] in every:
            kind, fill = "refeed", [rw["out"]]
            if hint and hint["known"]:              # 칸 대응(v1_to_r1)을 정할 때 쓰는 기록
                print(f"  재투입: R1이 비운 칸 {SLOT_NAME[rw['out'] - 1]} = {hint['text']}")
                if not hint["slots"] and hint["v1"] in V1_NAME:     # 둘 다 시계 방향이라 한 칸을 알면 넷을 안다
                    d = rw["out"] - 1 - V1_NAME.index(hint["v1"])
                    print("  칸 대응 (박스에 이 팩만 있었다면 확인됨), pack_line.toml에: v1_to_r1 = { "
                          + ", ".join(f"{k} = {(i + d) % 4 + 1}" for i, k in enumerate(V1_NAME)) + " }")
        elif rw["back"] or self.blind:
            self.ask = (f"R1이 비워 보낸 칸({SLOT_NAME[rw['out'] - 1]})과 허브 기록이 다름, 다른 팩일 수 있음" if clash and not self.blind
                        else "재투입으로 돌아온 하우징인데 어느 칸이 비었는지 모름" if rw["back"] and not self.blind
                        else "새 하우징인지 재투입으로 돌아온 하우징인지 모름")
            raise StationError(9, self.ask + " - 하우징을 보고 관제 화면에서 고르세요")
        elif rw["skip"]:                            # 셀이 찬 하우징: 하나라도 넣으면 부딪힌다
            kind, fill = "skip", []
        elif rw["leave"] in every:
            kind, fill = "leave", [n for n in every if n != rw["leave"]]
        else:
            kind, fill = "full", every
        self.answer, self.ask, self.blind = None, "", False
        self.set_rework(kind=kind, fill=fill, back=kind == "refeed", **({"leave": 0} if kind == "leave" else {}),
                        **({"used": hint["at"]} if hint and kind == "refeed" else {}))   # 같은 201 기록을 다음 하우징에 쓰지 않게
        if kind == "skip":
            print("  셀 넣기 생략: 이미 채운 하우징이라 로봇은 넣지 않음")
        elif kind != "full":
            print(f"  {'한 칸 비움: ' if kind == 'leave' else '재투입: '}{', '.join(SLOT_NAME[n - 1] for n in fill)}에 넣음")
        return kind, fill

    def finish_rework(self):
        """DONE을 보낸 뒤: 비운 채 나간 하우징을 기억하거나, 돌아온 하우징이 끝났다"""
        kind, fill = self.rework["kind"], self.rework["fill"]
        new = {"kind": "", "fill": []}
        if kind == "leave":
            new["out"] = next(n for n in range(1, len(self.slots) + 1) if n not in fill)
            new["trays"] = self.read_tray_pos()
        elif kind == "refeed":
            self.back_at = None
            new.update(out=0, back=False, trays=[])           # 사람이 새 하우징이라고 고른 full이면 out은 그대로: 아직 밖에 있다
        elif kind == "skip":
            new["skip"] = False
        self.set_rework(**new)

    def wait_send(self):
        """셀 넣기 생략: 스토퍼가 하우징을 잡은 채 [보내기](화면 또는 X107)를 기다린다. BUSY라 래더의 30초 알람(T3)은 안 뜬다"""
        self.skip_go = self.skip_cancel = False
        self.skip_msg = ""
        was, self.skip_wait = self.plc.bit(SEND_BTN), True
        print("  스토퍼가 하우징을 잡음 -> [보내기]를 기다림 (화면 또는 X107)")
        try:
            while True:
                self.skip_check()
                if self.emg_dev and self.plc.bit(self.emg_dev):
                    raise EmergencyStop()
                if self.skip_cancel:
                    self.set_rework(skip=False, kind="", fill=[])
                    self.blind, self.ask = True, "셀 넣기 생략을 취소함 - 지금 있는 하우징에 셀이 있는지 모름"
                    raise StationError(9, self.ask + " - 하우징을 보고 관제 화면에서 고르세요")
                now = self.plc.bit(SEND_BTN)
                pressed, was, self.skip_go = self.skip_go or (now and not was), now, False
                if pressed:
                    # 라인이 서 있거나 하우징이 안 잡혀 있으면 래더가 DONE을 버린다 -> 그대로 두면 다음에 찬 하우징에 넣는다
                    if self.plc.bit(RUN) and self.plc.bit(HOUSING_HELD):
                        print("  보내기")
                        return
                    self.skip_msg = "라인이 서 있거나 하우징이 스토퍼에 안 잡혀 있어 보내지 않았습니다"
                    print("  " + self.skip_msg)
                time.sleep(0.05)
        finally:
            self.skip_wait = False

    def read_tray_pos(self):
        """D410~D413을 읽는다. 못 읽으면 빈 목록 (기록만 비고 운전은 그대로)"""
        try:
            return [int(self.plc.word(dev)) for dev in TRAY_POS]
        except Exception as e:  # noqa: BLE001
            print(f"  트레이 칸 번호를 못 읽음: {type(e).__name__}: {e}")
            return []

    def start_tray_pos(self, fill):
        """D410~D413을 이 하우징 것으로 시작한다: 새 하우징은 0, 돌아온 하우징은 나갈 때 값 (사이에 다른 하우징이 지나갔을 수 있다)"""
        rw, old = self.rework, [0] * len(TRAY_POS)
        if rw["kind"] == "refeed" and fill == [rw["out"]] and len(rw["trays"]) == len(old):
            old = rw["trays"]
        for n, dev in enumerate(TRAY_POS, 1):
            self.plc.set_word(dev, 0 if n in fill else old[n - 1])

    def turn_of(self, tray, idx):
        """실제 칸 번호 -> 몇 번째로 집는지"""
        return self.order[tray].index(idx) + 1

    def drop_unread(self, tray):
        """앞으로 집을 칸은 '되돌린 칸'이 아니다"""
        self.unread[tray] = [i for i in self.unread[tray] if self.turn_of(tray, i) < self.next_cell[tray]]

    def has_cell(self, tray, idx):
        return self.turn_of(tray, idx) >= self.next_cell[tray] or idx in self.unread[tray]

    def move_cell(self, tray, a, b):
        """a번 칸 셀이 빈 b번 칸으로 갔다: b는 a의 차례를 받고 a는 빈 칸이 된다 (번호만. 로봇은 r1_manual.Manual.do_move)"""
        if not self.has_cell(tray, a) or self.has_cell(tray, b):
            raise StationError(9, f"{tray} {a}번에 셀이 있고 {b}번이 비어 있어야 함")
        if a in self.unread[tray]:
            self.unread[tray] = [b if i == a else i for i in self.unread[tray]]
            self.trays_changed()
        else:
            self.swap_cells(tray, a, b)

    def swap_cells(self, tray, a, b):
        """집는 차례만 맞바꾼다 (로봇이 셀을 옮기지는 않는다)"""
        self.unread[tray] = [{a: b, b: a}.get(i, i) for i in self.unread[tray]]
        o, i, j = self.order[tray], self.turn_of(tray, a) - 1, self.turn_of(tray, b) - 1
        o[i], o[j] = b, a
        self.trays_changed()
        print(f"  {tray} 트레이: {a}번 칸과 {b}번 칸의 집는 차례를 바꿈")

    def start_at(self, tray, idx):
        """이 칸부터. 이보다 앞 차례는 집은 것으로 친다"""
        self.next_cell[tray] = self.turn_of(tray, idx)
        self.drop_unread(tray)
        self.trays_changed()
        print(f"  {tray} 트레이: {idx}번 칸부터 집음")

    def trays_changed(self):
        safe("트레이 칸 저장", self.save_trays)
        for tray, dev in TRAY_EMPTY.items():
            if self.next_cell[tray] <= TRAY_CELLS:
                self.plc.set_bit(dev, False)
        self.show_trays()

    def on_button(self, dev, result, reason=""):
        log_event("operator.result", {"device": dev, "result": result, "reason": reason, "by": "hmi"})

    def on_error(self, e):
        self.after_error = True
        for tray, dev in TRAY_EMPTY.items():
            self.plc.set_bit(dev, e.code == 2 and self.next_cell[tray] > TRAY_CELLS)
        self.plc.set_bit(GRIP_FAIL, e.code == 1)

    def clear_alarms(self):
        for dev in (*TRAY_EMPTY.values(), GRIP_FAIL):
            self.plc.set_bit(dev, False)

    def resume(self):
        super().resume()
        if self.cur:                                # D201보다 정확하다: 슬롯 안에서 어디였는지까지 안다
            self.resume_step = self.cur["slot"]
            print(f"  {self.name} 다음 사이클은 슬롯 {SLOT_NAME[self.cur['slot'] - 1]}부터 (멈춘 자리에서)")
        self.clear_alarms()

    # ---- 멈춘 자리에서 다시 (12/21)
    def set_cur(self, **kw):
        self.cur = {**(self.cur or {}), **kw}
        safe("멈춘 자리 저장", save_cur, self.cur)

    def clear_cur(self):
        self.cur = None
        safe("멈춘 자리 지움", save_cur, None)

    def gripper_closed(self):
        """그리퍼가 닫혀 있는지: 로봇 출력(DO)을 읽는다. 다시 켠 뒤에도 맞다. 못 읽으면 프로그램이 기억하는 값"""
        indy = getattr(self.robot, "indy", None)
        if indy is not None:
            try:
                sig = list(indy.get_do().values())[0]
                return any(int(x["address"]) == self.robot.do_close and int(x["state"]) == 1 for x in sig)
            except Exception as e:  # noqa: BLE001
                print(f"  그리퍼 상태를 못 읽음 ({e}) - 프로그램이 기억하는 값으로")
        return bool(self.qr.holding_cell)

    def prepare_robot(self):
        """에러 뒤: 로봇이 대기 상태인지, Conty 복구로 툴 z가 210으로 돌아갔으면 0으로, 충돌 감도도 평소 값으로"""
        if getattr(self.robot, "indy", None) is None:
            return
        try:
            r1_qr.check_robot(self.robot)
        except SystemExit as e:                     # 켤 때는 멈추지만, 도는 중에는 에러로 (Conty에서 고친 뒤 다시 재개)
            raise StationError(9, str(e)) from None

    def pull_out(self):
        """셀을 문 채 칸에서 빼다 멈췄으면 (12/21 파랑 4번) 처음 뺄 때와 같이 감도를 둔하게, 가속도를 낮춰 똑바로 뺀다.
        그냥 HOME으로 올라가면 평소 감도라 같은 자리에서 또 알람이 난다. 다시 켠 뒤 첫 HOME 이동에서도 부른다"""
        at = self.robot.pose()
        if self.cur and self.cur["stage"] == "pick" and at is not None and at[2] < r1_qr.TRAVEL_Z - 1 and self.gripper_closed():
            print("  셀을 문 채 칸 안에 멈춰 있음 -> 똑바로 천천히 빼기")
            self.qr.holding_cell = True
            self.qr.lift_out((*at[:2], r1_qr.TRAVEL_Z, *at[3:]), at)

    def recover(self, start):
        """멈춘 슬롯을 마무리하고 몇 번 슬롯부터 할지 돌려준다.
        든 셀은 원래 칸에 되돌려 놓고 같은 칸을 다시 집는다. 그리퍼가 열린 채 놓는 중이었으면 놓은 것으로 친다."""
        c = self.cur
        n, tray, idx, stage = c["slot"], c["tray"], c["idx"], c["stage"]
        closed = self.gripper_closed()
        print(f"{self.name} 멈춘 자리에서 다시: 슬롯 {SLOT_NAME[n - 1]}, {tray} {idx}번 칸, "
              f"{STAGE_NAME.get(stage, stage)}, 그리퍼 {'닫힘' if closed else '열림'}")
        self.qr.holding_cell = closed
        self.pull_out()
        self.qr.safe_home()                         # 멈춘 자리(칸·하우징 안일 수도)에서 위로 똑바로 빠진 뒤 HOME
        if stage == "placed":                       # 이 슬롯은 다 끝나고 빠지다 멈춤: 다시 넣지 않는다
            start = n + 1
        elif closed:
            print(f"  든 셀을 {tray} {idx}번 칸에 되돌려 놓고 다시 집음")
            self.qr.return_cell(r1_qr.cell_pose(tray, idx))   # put_back()이 아님: QR 실패 칸으로 치지 않는다
            self.next_cell[tray] = self.turn_of(tray, idx)
        elif stage == "pick":                       # 잡기 전에 멈춤: 셀은 칸에 그대로
            self.next_cell[tray] = self.turn_of(tray, idx)
        elif stage == "placing" and n == start:     # 놓고(그리퍼 열림) 올라오다 멈춤: 이 슬롯은 끝
            print(f"  슬롯 {SLOT_NAME[n - 1]}: 놓인 것으로 봄 ({c.get('code')}) - 하우징을 눈으로 확인")
            self.slot_done(n, tray, idx, c.get("code"), c.get("attempt", 1))
            start = n + 1
        elif stage == "held":
            print(f"  셀을 든 단계인데 그리퍼가 열려 있음 - {tray} {idx}번 셀이 떨어졌는지 확인")
        safe("트레이 칸 저장", self.save_trays)
        self.show_trays()
        self.clear_cur()
        return start

    def slot_done(self, n, tray, idx, code, attempt):
        place = (n - 1) // 2
        if n <= len(TRAY_POS):                      # 6셀의 5, 6번째는 .150에 번지가 없다 (번지를 정하기 전에는 쓰지 않는다)
            self.plc.set_word(TRAY_POS[n - 1], idx)     # PLC 먼저, 기록은 그다음
        safe("기록", log, tray, idx, code, "placed", place + 1, scan_s=self.qr.scan_s, spin_deg=self.qr.spin_deg)
        if self.cells != 4:                         # 허브·battery-db는 슬롯 1~4만 안다. 6셀은 r1_qr.jsonl에만 남긴다
            return
        log_event("pack.cell_placed", {"slot": n, "orientation": ORIENT[tray], "tray_pos": idx,
                                       "phys_cell_id": str(code), "scan_attempts": attempt})

    def new_tray(self, tray):
        self.next_cell[tray] = 1
        self.order[tray] = list(range(1, TRAY_CELLS + 1))
        self.unread[tray] = []
        self.plc.set_bit(TRAY_EMPTY[tray], False)
        safe("트레이 칸 저장", self.save_trays)
        self.show_trays()
        o = ORIENT[tray]                            # 로봇이 받은 뒤에만 남긴다 (막힌 버튼은 기록 없음). bind = scan: 셀은 QR로 정한다
        log_event("tray.loaded", {"orientation": o, "capacity": TRAY_CELLS, "bind": "scan"},
                  f"TRAY{'+-'[o - 1]}:{datetime.now(timezone.utc):%Y%m%d%H%M%S}")
        print(f"  {tray} 트레이 교체: 1번 칸부터")

    # ---- 한 슬롯: 집기 -> QR -> 놓기
    def one_slot(self, n):
        tray, q = self.slots[n - 1]
        for attempt in range(1, QR_RETRY + 1):
            idx = self.take_cell(tray)
            self.plc.set_word(CUR_CELL, idx)
            self.set_cur(slot=n, tray=tray, idx=idx, stage="pick", code=None, attempt=attempt)
            p = self.qr.pick(tray, idx)                 # 잡기 실패면 StationError(1)
            self.set_cur(stage="held")
            code = self.qr.scan()
            if code is None:
                self.qr.put_back(p)
                self.set_cur(stage="back")
                self.unread[tray].append(idx)
                safe("트레이 칸 저장", self.save_trays)
                safe("기록", log, tray, idx, None, "qr_fail", scan_s=self.qr.scan_s, spin_deg=self.qr.spin_deg)
                if self.cells == 4:
                    log_event("pack.cell_scan_failed", {"orientation": ORIENT[tray], "tray_pos": idx, "attempts": 1,
                                                        "slot": n, "action": "put_back"})
                continue
            print(f"  QR: {code} -> 슬롯 {SLOT_NAME[n - 1]} ({tray} Place{(n + 1) // 2}) {fmt(q)}")
            self.set_cur(stage="placing", code=code)
            self.qr.place(q)
            self.slot_done(n, tray, idx, code, attempt)
            self.set_cur(stage="placed")                # 지우지 않는다: HOME으로 빠지다 멈추면 같은 칸에 또 넣게 된다 (12/22)
            return
        raise StationError(1, f"슬롯 {SLOT_NAME[n - 1]}: QR {QR_RETRY}번 연속 실패")

    # ---- Station이 부르는 부분
    def cycle(self, start):
        try:
            return self._cycle(start)
        except StationError:
            raise
        except Exception as e:  # noqa: BLE001 - 로봇 통신 끊김 등: 프로그램이 꺼지지 않고 ERROR로 멈춰 재개를 기다린다
            raise StationError(9, f"로봇 통신·동작 오류 {type(e).__name__}: {e} - 확인 후 재개") from e

    def _cycle(self, start):
        busy = self.busy or start > 1                   # 셀을 넣던 하우징: 묻지 않고 이어서 (12-21 검토)
        if busy and self.gone:                          # 단, 그 사이 자리에서 빠졌었으면 다른 하우징일 수 있다
            if not self.answer:
                self.ask = "넣다 멈춘 하우징이 자리에서 빠졌었음 - 지금 있는 것이 그 하우징인지 모름"
                raise StationError(9, self.ask + " - 하우징을 보고 관제 화면에서 고르세요")
            if self.answer == SAME:
                self.answer = None
            else:                                       # 다른 하우징: 든 셀부터 정리하고 새로 정한다
                self.wait(STOPPER_UP, timeout=5)
                if self.cur:
                    self.prepare_robot()
                    self.recover(start)
                start, busy, self.resume_step = 1, False, 1
                self.set_rework(kind="", fill=[])       # 아래에서 멈춰도 지난 하우징의 칸으로 이어 가지 않게
            self.gone, self.ask = False, ""
        fresh = not busy
        if fresh:
            self.step(1)                                # 여기서 묻고 멈추면 [재개]가 지난 하우징의 단계에서 시작하지 않게
            self.follow_hmi_pack()                      # 셀 수가 정해진 뒤에 넣을 칸을 정한다
            _, fill = self.plan()
        else:
            fill = self.rework["fill"] or list(range(1, len(self.slots) + 1))
        # 래더 START 조건에 스토퍼(M202)가 있지만, 출력도 한 번 더 본다
        self.wait(STOPPER_UP, timeout=5)
        move = bool(fill) or self.after_error           # 셀 넣기 생략이면 로봇은 HOME에 가만히 (에러 뒤에는 HOME부터)
        if self.after_error or self.cur:
            self.prepare_robot()
            self.after_error = False
        if self.cur:
            start = self.recover(start)
        if start == 1:
            self.start_tray_pos(fill)
        for n in (n for n in fill if n >= start):
            self.step(n)
            self.plc.set_word(STATE, min(n, 4))         # 5는 완료라서 6셀의 5, 6번째도 4 (지금 슬롯은 D201)
            self.one_slot(n)
            self.inserted += 1
            self.plc.set_word(INSERT_CNT, self.inserted)
        if move:
            self.qr.safe_home()                         # 위로 빠진 뒤 HOME (하우징 위에서 빠져야 PLC가 보내도 안전)
        if not fill:
            self.wait_send()
        self.plc.set_word(CELL_COUNT, self.cells)       # DONE보다 먼저: 전압 판정(4S/6S)과 6P 분류가 이 값을 쓴다
        self.plc.set_word(STATE, 5)
        self.clear_cur()
        self.finished = True
        return RESULT_OK

    def read_hmi_pack(self):
        self.hmi_pack = 6 if self.plc.bit(PACK_6P) else 4 if self.plc.bit(PACK_4P) else None
        return self.hmi_pack

    def show_hmi_pack(self):
        """하우징 사이에: HMI에서 고르는 대로 화면·수동 동작의 하우징 종류도 바로 맞춘다. 하던 하우징이 있으면 그대로 두고,
        진짜 결정은 새 하우징 START 때 follow_hmi_pack()이 다시 읽어서 한다"""
        want = self.read_hmi_pack()
        rw = self.rework
        if want and want != self.cells and not (self.cur or self.resume_step > 1 or rw["fill"] or rw["out"] or rw["back"]):
            print(f"  HMI 1 팩 종류 {want}P")
            self.set_cells(want)

    def follow_hmi_pack(self):
        """새 하우징 START 때 HMI 1 선택(.150 M612 4P / M613 6P)을 한 번 읽어 이 팩의 셀 수로 쓴다.
        둘 다 0(선택 줄이 없는 래더)이면 관제 화면·--cells 값 그대로. 사이클 도중에는 다시 읽지 않는다"""
        if self.rework["back"] and not (self.answer and len(self.answer) > 1):   # 돌아온 하우징: 나갈 때의 셀 수 그대로
            return
        want = self.read_hmi_pack()
        if want and want != self.cells:
            print(f"  HMI 1 팩 종류 {want}P -> {want}셀 하우징으로 바꿈 (전: {self.cells}셀)")
            self.set_cells(want)

    def set_speed(self, pct):
        """속도 배율 % (화면). 지금 하는 이동은 그대로 끝나고 다음 이동부터. 셀이 닿는 구간도 같은 비율로 바뀐다.
        SPEED_OK를 넘으면 가로 이동 상한도 같은 비율로 올린다 (안 그러면 가로는 40%에 묶인다). 가속도와 충돌 감도는 그대로"""
        r1_qr.TURN_SPEED = min(100, round(self.turn_cap * max(1, pct / SPEED_OK)))
        self.speed_scale = self.qr.scale = pct / 100

    def move_j(self, pose, speed=50):
        # Station.run이 시작할 때 HOME으로 보내는 이동: 바로 가지 않고 먼저 위로 똑바로 올라간다
        if pose == self.home:
            self.pull_out()
            self.qr.safe_home(speed)
            return
        super().move_j(pose, speed)

    def retreat(self):
        # 에러·HMI 홈 버튼: r1_qr.py와 같은 높이 규칙으로 위로 빠진 뒤 HOME (그리퍼 닫은 채)
        if getattr(self, "halted", lambda: False)():       # r1_manual.Halt: 화면 비상정지면 HOME으로도 가지 않고 그 자리에
            print("  화면 비상정지: 그 자리에 둡니다")
            return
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
        self.finished = sent = False
        try:
            super().do_cycle()
            sent = True
        finally:
            # 생략은 DONE까지 보낸 뒤에만 지운다: 통신이 끊겨 다시 시작하면 셀이 찬 그 하우징에 넣으려 하기 때문
            if self.finished and (sent or self.rework["kind"] != "skip"):
                self.finish_rework()
            self.looked_at, self.was_here = time.monotonic(), False    # 하우징이 R1에 있는 동안에는 재투입이 돌지 않는다 (.110 /B60C)
        self.plc.set_word(STATE, 0)


STAGE_NAME = {"pick": "집으러 가는 중 (그리퍼 열림)", "held": "셀을 든 채", "back": "트레이에 되돌린 뒤",
              "placing": "놓는 중", "placed": "놓고 나오던 중"}


def cur_file():
    return STATE_FILE.with_name("r1_qr_plc_resume.json")     # 가짜 로봇이면 logs/fake/ (main이 STATE_FILE을 바꾼다)


def load_cur():
    try:
        f = cur_file()
        c = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
        return c if c and {"slot", "tray", "idx", "stage"} <= set(c) else None
    except Exception as e:  # noqa: BLE001
        print(f"  멈춘 자리 파일을 못 읽음, 처음부터: {e}")
        return None


def save_cur(c):
    f = cur_file()
    if c is None:
        f.unlink(missing_ok=True)
        return
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")


def rework_file():
    return STATE_FILE.with_name("r1_qr_plc_rework.json")


def load_rework():
    rw = {"leave": 0, "skip": False, "out": 0, "back": False, "kind": "", "fill": [], "trays": [], "used": ""}
    try:
        f = rework_file()
        if f.exists():
            saved = json.loads(f.read_text(encoding="utf-8"))
            rw.update({k: type(rw[k])(saved[k]) for k in rw if k in saved})
    except Exception as e:  # noqa: BLE001
        print(f"  재투입 상태 파일을 못 읽음, 새로 시작: {e}")
    return rw


def save_rework(rw):
    f = rework_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(rw), encoding="utf-8")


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


def load_order(a):
    """집는 순서 {"yellow": [칸 번호 16개], ...}. 없거나 이상하면 1~16. --trays-full, --yellow/blue-start를 준 트레이도 1~16"""
    order = {k: list(range(1, TRAY_CELLS + 1)) for k in ("yellow", "blue")}
    try:
        saved = json.loads(STATE_FILE.read_text(encoding="utf-8")).get("order") or {}
        for k, start in (("yellow", a.yellow_start), ("blue", a.blue_start)):
            if not a.trays_full and not start and sorted(saved.get(k, [])) == order[k]:
                order[k] = saved[k]
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return order


def load_cells(a, plc):
    """하우징 셀 수. 하던 하우징이 있으면(멈춘 자리, ERROR) 그때의 종류, 없으면 --cells (기본 4)"""
    c, saved = load_cur(), 4
    try:
        saved = int(json.loads(STATE_FILE.read_text(encoding="utf-8")).get("cells", 4))
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    n = saved if saved in HOUSINGS and (c or plc.bit(HS["ERROR"])) else a.cells or 4
    if a.cells and a.cells != n:
        print(f"  하던 {n}셀 하우징이 남아 있어 --cells {a.cells}는 쓰지 않음")
    print(f"하우징: {n}셀")
    return n


def load_unread(a):
    """QR을 못 읽어 되돌린 칸 {"yellow": [...], "blue": [...]}. 새 트레이나 시작 칸을 준 트레이는 빈 목록"""
    out = {"yellow": [], "blue": []}
    try:
        saved = json.loads(STATE_FILE.read_text(encoding="utf-8")).get("unread") or {}
        for k, start in (("yellow", a.yellow_start), ("blue", a.blue_start)):
            if not a.trays_full and not start:
                out[k] = [int(i) for i in saved.get(k, []) if 1 <= int(i) <= TRAY_CELLS]
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return out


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
    ap.add_argument("--cells", type=int, choices=sorted(HOUSINGS), default=None, help="하우징 셀 수 (기본 4)")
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
    ap.add_argument("--turn-speed", type=int, default=r1_qr.TURN_SPEED, metavar="%",
                    help=f"이동 높이 위 가로 이동(베이스가 크게 도는 이동)의 실제 속도 상한 %% (기본 {r1_qr.TURN_SPEED}, "
                         f"충돌 감도 {r1_qr.COLL_SENS_TRAVEL}로 둔하게 한 동안). 충돌 알람이 나면 낮춘다")
    ap.add_argument("--turn-acc", type=int, default=r1_qr.TURN_ACC, metavar="%",
                    help=f"그 가로 이동의 가속도 %% (기본 {r1_qr.TURN_ACC}). 가로 이동 중 J1 알람이 나면 이것부터 낮춘다 (전: 15)")
    ap.add_argument("--blend", action="store_true",
                    help="위로 -> 가로를 멈추지 않고 이어서 (r1_qr.BLEND. 내려가기는 따로, 평소 감도). 12/21 실물 미확인: 처음엔 지켜보며")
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
    r1_qr.TURN_SPEED, r1_qr.BLEND = max(1, min(100, a.turn_speed)), a.blend
    r1_qr.TURN_ACC = max(1, min(100, a.turn_acc))
    print(f"가로 이동 상한 {r1_qr.TURN_SPEED}%, 가속 {r1_qr.TURN_ACC}% (감도 {r1_qr.COLL_SENS_TRAVEL} 동안), 이어서 이동 {'켬' if a.blend else '끔'}")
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
        station = R1QRStation(plc, robot, cam, a.speed, load_trays(a), load_order(a), load_unread(a), load_cells(a, plc))
        if a.hub:   # 덧붙임: 재투입 하우징의 빈 칸 조회 (읽기만). 안 되면 전처럼 사람에게 묻는다
            try:
                from refeed_lookup import RefeedLookup
                station.refeeds = RefeedLookup(a.hub).start()
            except Exception as e:  # noqa: BLE001
                print(f"재투입 빈 칸 조회 준비 실패, 조회 없이 진행: {type(e).__name__}: {e}")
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
            station.set_rework(kind="", fill=[])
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
