"""R1 셀 투입 (Indy7)

하우징 1개마다 + 트레이와 - 트레이에서 셀을 번갈아 흡착해
슬롯 A(+) -> B(-) -> C(+) -> D(-) 순서로 넣는다 (직렬 4S).
툴은 흡착이다. 셀 윗면(A·C는 + 단자, B·D는 - 단자)을 빨아 들고, 슬롯에서 진공을 끊어 놓는다.

실행
  python r1.py --fake-plc --fake-robot --trays-full
        PC에서 순서만 확인 (장비 없이)
  python r1.py --fake-plc --robot 192.168.3.7 --speed 0.2 --trays-full
        PLC 없이 로봇만 1사이클 (티칭 좌표 확인용)
  python r1.py --robot 192.168.3.7 --plc 192.168.3.150 --port 5010
        실제 운전 (PLC START를 기다림)
  python r1.py --robot --plc 192.168.3.150 --hmi-plc 192.168.3.110
        실제 운전 + HMI 표시값(D152, D200~D213)은 .110에도 쓰고, HMI 버튼(M203, M220~M228)은 .110에서 읽음

  --trays-full : 작업자가 +/- 트레이를 12칸 가득 채웠음을 확인했을 때만 붙인다.
                 붙이지 않으면 PLC 값 -> 저장 파일(r1_tray_state.json) 순서로 재고를 복구한다.

아래 '티칭 값'은 모두 예시다. Conty에서 TCP를 설정하고 실제 좌표로 바꾼 뒤 쓴다.

---------------------------------------------------------------- PLC 연동
R1 PLC(.150, Q03UDV) 래더(PLC(R1~R3)/R1, 2026-12-03)에서 쓰는 번지
  M0    운전 중 (X103 시작 버튼으로 SET, X104로 리셋)
  X101  하우징 감지 센서
  Y20   스토퍼 출력 (M0 AND M1)
  M1    스토퍼 동작 중 (X101 감지로 SET, 투입 완료로 RST)
  T1    감지 후 1.8 s 지연 -> 컨베이어 정지

로봇 <-> PLC 핸드셰이크 (R2 .130과 같은 체계, PLC팀과 확정 필요)
  M400 READY  M401 START  M402 BUSY  M403 DONE  M404 ERROR
  D400 에러 코드   1 파지 실패, 2 트레이 없음/재고 모름, 3 타임아웃, 9 로봇 에러
  D401 결과       1 셀 4개 투입 완료, 2 NG 처리(투입 미완료, 작업자가 NG 지정)
  D410~D413      슬롯 A~D에 넣은 셀의 실제 트레이 칸 번호(1~12) - DB가 DONE 뒤에 읽는다

  DONE = "로봇이 하우징에서 빠졌다"(재이송해도 된다). 제품 판정은 D401로 따로 본다.
  ERROR면 재이송하지 않고 보류한다.

.150 래더에 추가해야 하는 것 (지금은 X1000 입력으로만 재이송한다)
  1) START: 하우징이 멈췄고 로봇이 준비되면 켠다
       LD M0 / AND M1 / AND T1 / AND M400 / ANI M403 / ANI M404 / OUT M401
  2) 로봇 DONE으로 재이송. ERROR(M404)면 재이송하지 않는다.
       LD M403 / ANI M404 / AND M0 / RST M1 / RST T1
     X1000 시험 입력은 자동운전 중에 완료 조건을 우회하지 않도록 수동/시험 모드에서만 쓴다.
  3) 같은 하우징에 두 번 투입하지 않게 감지를 상승 에지로
       LD M0 / AND X101 / SET M1  ->  LD M0 / ANDP X101 / SET M1
  4) GX Works2 내장 이더넷 오픈 설정에 MC 프로토콜 포트(TCP, 바이너리, 5010) 추가,
     'RUN 중 쓰기 허가' 켜기

HMI는 .110 PLC 하나에 연결된다. --hmi-plc 192.168.3.110을 주면
  - HMI_WORDS(D152, D200~D213)를 .150에 쓸 때마다 .110의 같은 번지에도 쓴다.
  - HMI_BITS(수동 권한 M203, 수동 버튼 M220~M228)는 .110에서 읽는다.
.110에도 MC 프로토콜 포트(--hmi-port, 기본 5010)가 필요하다.
.110 연결이 끊겨도 로봇은 멈추지 않는다. 버튼은 안 눌린 것으로 보고, 10초마다 다시 연결해 값을 맞춘다.

---------------------------------------------------------------- 복구 규칙
  - 에러로 멈추면 지금 위치에서 위로 LIFT(90 mm)만큼 똑바로 빠진 뒤 홈으로 간다.
    흡착은 끊지 않으므로 셀을 들고 있었다면 그대로 들고 온다 (재개 때 다시 넣는다).
    충돌 감지(op_state 8)처럼 로봇이 움직일 수 없는 상태면 그 자리에 둔다.
  - 셀을 집은 뒤(그리퍼에 셀이 있다고 보는 상태) 멈추면, 재개할 때 새로 집지 않고 바로 넣는다.
    셀이 떨어졌거나 작업자가 뺐다면, 재개 전에 HMI '그리퍼 열기'(M222, 흡착 해제)를 누른다.
    그러면 '셀 없음'으로 바뀌어 재개할 때 다음 칸에서 새로 집는다.
  - 그리퍼를 연 뒤(셀을 놓은 뒤) 멈춘 슬롯은 완료로 기록되어, 재개할 때 건너뛴다.
  - 'NG 지정'(M226)은 멈춘 사이클에만 적용된다. 남은 슬롯을 이상(3)으로 표시하고
    D401 = 2로 DONE을 낸다. 그리퍼에 셀이 있으면 먼저 빼라고 알리고 받지 않는다.
  - 진공 확인(GRIP_SENSOR 또는 VAC_DI)이 없으면 셀을 못 빨아들인 것을 알아낼 수 없다.
    최종 셀 유무와 극성은 Vision 1이 확인한다.
"""
import argparse
import json
import time
from datetime import datetime
from pathlib import Path

from common import (PLC, FakePLC, MirrorPLC, Indy7, FakeRobot, Station, StationError,
                    up, grid_pose)

# ======================================================== PLC 번지
HS = dict(READY="M400", START="M401", BUSY="M402", DONE="M403", ERROR="M404",
          CODE="D400", RESULT="D401")
RESULT_OK, RESULT_NG = 1, 2
TRAY_POS = {"A": "D410", "B": "D411", "C": "D412", "D": "D413"}   # 슬롯별 실제로 집은 칸

RUN = "M0"               # .150 운전 중 (HMI 표준 M101 대신 .150 래더 번지)
EMG = None               # .150에는 비상정지 번지가 아직 없음 (X104는 전체 리셋)
HOUSING_SEN = "X101"     # .150 하우징 감지 센서 (HMI M200 대신 실제 입력)
STOPPER_UP = "Y20"       # .150 스토퍼 출력 (상승 확인 센서가 없어 출력으로 대신)
GRIP_SENSOR = None       # 흡착 확인 PLC 번지. 진공 스위치가 PLC에 물리면 그 번지 (예: "M201")

# 흡착 툴. DO/DI 번호는 실제 배선에 맞게 바꾼다
VAC_DO = 2               # DO.2 하나로 흡착: ON = 잡기, OFF = 놓기
BLOW_DO = None           # 파기(놓을 때 불어 주기) DO가 따로 생기면 그 번호
BLOW_TIME = 0.2          # 파기 DO가 있을 때 불어 주는 시간 s (None이면 해제 신호를 계속 켜 둠)
VAC_DI = None            # 진공 확인 스위치를 물린 로봇 DI. 없으면 None

PERM = "M203"            # R1 수동 권한 (HMI)
STEP = "D201"            # R1 공정 순서 단계 1~6 (HMI)
STATE = "D152"           # R1 공정 상태 0 대기, 1~4 셀A~D 투입, 5 완료 (HMI)
INSERT_CNT = "D206"      # 투입 완료 수량 (HMI)
CUR_CELL = "D207"        # 현재 셀 번호 1~12 = 지금 집는 트레이 칸 (HMI R1-01)
PACK_ID = "D200"         # R1 현재 하우징 번호 (HMI). DB 기록의 팩 ID로 쓴다

TRAY = {   # 트레이별 번지 (잔량, 다음 칸 1~12 / 13 = 다 씀, 12칸 비트맵)
    "+": dict(rem="D208", next="D210", bits="D212"),
    "-": dict(rem="D209", next="D211", bits="D213"),
}
TRAY_SIZE = 12

# .110(HMI PLC)에 같이 쓰는 워드: 상태 D152, 하우징 번호 D200, 단계 D201, 셀 A~D 상태 D202~D205,
# 투입 수량 D206, 현재 셀 D207, 트레이 D208~D213
HMI_WORDS = ["D152"] + [f"D{n}" for n in range(200, 214)]
# .110(HMI PLC)에서 읽는 버튼: 수동 권한 + buttons()의 수동 버튼 (R1.buttons()와 맞춘다)
HMI_BITS = [PERM, "M220", "M221", "M222", "M223", "M226", "M227", "M228"]

HERE = Path(__file__).resolve().parent
STATE_FILE = HERE / "r1_tray_state.json"       # 트레이 재고 백업 (PLC 값이 지워졌을 때 복구용)
LOG_FILE = HERE / "logs" / "r1_cells.jsonl"     # 셀 투입 기록 (DB 연동 전 임시)

# ======================================================== 티칭 값 (예시)
TOOL_DOWN = (180.0, 0.0, 180.0)            # 툴이 아래를 향하는 자세 (1단계 시험 값)


def P(x, y, z):
    return (x, y, z) + TOOL_DOWN


HOME = P(349.6, -186.0, 520.8)             # 대기 위치 (관절 0,0,-90,0,-90,0)

TRAY_P0 = {                                 # 트레이 1번 칸에서 셀을 잡는 위치
    "+": P(300.0, -300.0, 150.0),
    "-": P(300.0, -150.0, 150.0),
}
TRAY_COLS = 4                               # 12칸 = 3줄 x 4칸
PITCH_ROW = (21.0, 0.0)                     # 다음 줄로 갈 때 (dx, dy) mm
PITCH_COL = (0.0, 21.0)                     # 다음 칸으로 갈 때 (dx, dy) mm

SLOT = {                                    # 하우징 슬롯에 셀을 끝까지 넣었을 때 위치
    "A": P(450.0, -10.5, 180.0),
    "B": P(450.0, 10.5, 180.0),
    "C": P(471.0, 10.5, 180.0),
    "D": P(471.0, -10.5, 180.0),
}

LIFT = 90           # 집고 들어 올리는 높이 mm (셀 길이 65 mm보다 크게)
INSERT_DEPTH = 45   # 셀이 하우징 구멍에 들어가는 깊이 mm (실물로 재기)
SLOW_MARGIN = 5     # 구멍 입구 몇 mm 위부터 천천히 넣을지
GRIP_TIME = 0.4     # 흡착이 잡히거나 풀리기를 기다리는 시간 s
RETRY = 2           # 집기 시도 횟수 (진공 확인이 있을 때만 의미 있음)

SPEED_FAST = 50     # 빈 손 이동
SPEED_CARRY = 30    # 셀 들고 이동
SPEED_PICK = 15     # 트레이에서 집기
SPEED_INSERT = 5    # 하우징에 넣기 (틈 0.2 mm)

ORDER = [   # (단계, 슬롯, 트레이, 슬롯 상태 번지)  상태: 0 빈 칸, 1 넣는 중, 2 완료, 3 이상
    (2, "A", "+", "D202"),
    (3, "B", "-", "D203"),
    (4, "C", "+", "D204"),
    (5, "D", "-", "D205"),
]
SLOT_EMPTY, SLOT_BUSY, SLOT_DONE, SLOT_FAULT = 0, 1, 2, 3


# ======================================================== R1 동작
class R1(Station):
    name = "R1"
    perm = PERM
    step_dev = STEP
    run_dev = RUN
    emg_dev = EMG
    retreat_on_error = True   # 에러로 멈추면 위로 똑바로 빠진 뒤 홈으로 (셀은 흡착한 채로)
    retreat_lift = LIFT

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.held = None          # 그리퍼에 있다고 보는 셀: {"tray": "+", "idx": 3} 또는 None
        self.ng_request = False   # 작업자가 멈춘 사이클에 NG 지정
        self.pack_id = 0

    # ---------------------------------------------------- 트레이 재고
    def tray_values(self, tray):
        t = TRAY[tray]
        return {k: self.plc.word(t[k]) for k in ("rem", "next", "bits")}

    def save_trays(self):
        data = {tray: self.tray_values(tray) for tray in TRAY}
        data["saved_at"] = datetime.now().isoformat(timespec="seconds")
        STATE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def write_tray(self, tray, rem, nxt, bits):
        t = TRAY[tray]
        self.plc.set_word(t["rem"], rem)
        self.plc.set_word(t["next"], nxt)
        self.plc.set_word(t["bits"], bits)

    def refill(self, tray):
        """작업자가 트레이를 새로 채웠다고 확인했을 때만 부른다 (HMI M220/M221, --trays-full)"""
        self.write_tray(tray, TRAY_SIZE, 1, (1 << TRAY_SIZE) - 1)
        self.save_trays()
        print(f"  {tray} 트레이 교체 확인: {TRAY_SIZE}칸")

    def load_trays(self, trays_full=False):
        """재시작할 때 재고를 복구한다. 가득 찬 것으로 가정하지 않는다.
        1) --trays-full이면 12칸으로 시작
        2) PLC에 값이 있으면 (다 쓴 트레이 next=13 포함) 그대로 쓴다
        3) PLC 값이 모두 0이면 (PLC 전원 재투입 등) 저장 파일에서 복구
        4) 둘 다 없으면 재고 0으로 두고, 작업자 교체 확인을 기다린다"""
        saved = {}
        if STATE_FILE.exists():
            saved = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        for tray in TRAY:
            if trays_full:
                self.refill(tray)
                continue
            v = self.tray_values(tray)
            if any(v.values()):
                print(f"  {tray} 트레이: PLC 값 유지 (잔량 {v['rem']}, 다음 칸 {v['next']})")
            elif tray in saved:
                s = saved[tray]
                self.write_tray(tray, s["rem"], s["next"], s["bits"])
                print(f"  {tray} 트레이: 저장 파일에서 복구 (잔량 {s['rem']}, 다음 칸 {s['next']})")
            else:
                self.write_tray(tray, 0, TRAY_SIZE + 1, 0)
                print(f"  {tray} 트레이: 재고를 모름 -> 트레이를 채우고 HMI 교체 확인을 누르세요")
        self.save_trays()

    # ---------------------------------------------------- 사이클
    def cycle(self, start):
        if start <= 1:
            self.step(1)
            self.plc.set_word(STATE, 0)
            self.wait(HOUSING_SEN, timeout=5)
            self.wait(STOPPER_UP, timeout=5)
            for *_, sts in ORDER:
                self.plc.set_word(sts, SLOT_EMPTY)
            for dev in TRAY_POS.values():
                self.plc.set_word(dev, 0)
            self.plc.set_word(INSERT_CNT, 0)
            self.ng_request = False
            self.pack_id = self.plc.word(PACK_ID)

        if self.ng_request:
            return self.finish_ng()

        for n, slot, tray, sts in ORDER:
            if n < start or self.plc.word(sts) == SLOT_DONE:
                continue                           # 이미 넣은 슬롯은 건너뜀 (재개)
            self.step(n)
            self.plc.set_word(STATE, n - 1)        # 1~4 = 셀 A~D 투입 중
            self.plc.set_word(sts, SLOT_BUSY)
            try:
                if self.held is None:
                    self.held = self.pick_cell(tray)
                elif self.held["tray"] != tray:
                    raise StationError(1, f"그리퍼에 {self.held['tray']} 셀이 있음 (필요: {tray}). 그리퍼 열기 후 재개")
                else:
                    print(f"  그리퍼에 {tray} 트레이 {self.held['idx']}번 셀이 있다고 보고 바로 넣기")
                self.insert_cell(slot, sts)
            except StationError:
                if self.plc.word(sts) != SLOT_DONE:
                    self.plc.set_word(sts, SLOT_FAULT)
                raise

        self.step(6)
        self.move_j(self.home, SPEED_FAST)         # 하우징 위에서 빠짐
        self.plc.set_word(STATE, 5)
        return RESULT_OK

    def finish_ng(self):
        """작업자 NG 지정: 남은 슬롯을 이상으로 표시하고 하우징에서 빠진다"""
        for *_, sts in ORDER:
            if self.plc.word(sts) != SLOT_DONE:
                self.plc.set_word(sts, SLOT_FAULT)
        self.step(6)
        self.move_j(self.home, SPEED_FAST)
        self.plc.set_word(STATE, 5)
        self.ng_request = False
        print("  NG 처리: 투입 미완료로 송출 (D401 = 2)")
        return RESULT_NG

    def pick_cell(self, tray):
        t = TRAY[tray]
        rem = self.plc.word(t["rem"])
        idx = self.plc.word(t["next"])
        if rem <= 0 or not 1 <= idx <= TRAY_SIZE:
            raise StationError(2, f"{tray} 트레이 비었음 또는 재고 모름 (잔량 {rem}, 다음 칸 {idx})")
        p = grid_pose(TRAY_P0[tray], idx, TRAY_COLS, PITCH_ROW, PITCH_COL)
        self.plc.set_word(CUR_CELL, idx)
        print(f"  {tray} 트레이 {idx}번 칸에서 집기")

        for attempt in range(1, RETRY + 1):
            self.robot.grip(False)
            time.sleep(GRIP_TIME)
            self.move_j(up(p, LIFT), SPEED_FAST)
            self.move_l(p, SPEED_PICK)
            self.robot.grip(True)
            time.sleep(GRIP_TIME)
            self.move_l(up(p, LIFT), SPEED_PICK)
            if self.holding(GRIP_SENSOR):
                break
            print(f"  흡착 실패 ({attempt}/{RETRY})")
        else:
            self.robot.grip(False)
            raise StationError(1, "셀 흡착 실패")

        # 칸에서 셀이 빠졌으므로 재고를 바로 줄인다 (실제로 집은 idx는 따로 들고 간다)
        bits = self.plc.word(t["bits"])
        self.write_tray(tray, rem - 1, idx + 1, bits & ~(1 << (idx - 1)))
        self.save_trays()
        return {"tray": tray, "idx": idx}

    def insert_cell(self, slot, sts):
        s = SLOT[slot]
        entry = up(s, INSERT_DEPTH + SLOW_MARGIN)  # 구멍 입구 바로 위
        self.move_j(up(s, LIFT), SPEED_CARRY)
        self.move_l(entry, SPEED_CARRY)
        self.move_l(s, SPEED_INSERT)               # 천천히 끝까지
        self.robot.grip(False)
        time.sleep(GRIP_TIME)
        placed, self.held = self.held, None        # 놓은 순간 슬롯 완료로 기록
        self.record_placed(slot, sts, placed)
        self.move_l(up(s, LIFT), SPEED_PICK)

    def record_placed(self, slot, sts, placed):
        self.plc.set_word(sts, SLOT_DONE)
        self.plc.set_word(TRAY_POS[slot], placed["idx"])
        done = sum(1 for *_, d in ORDER if self.plc.word(d) == SLOT_DONE)
        self.plc.set_word(INSERT_CNT, done)
        event = {
            "event": "pack.cell_placed",
            "pack_id": self.pack_id,
            "slot": slot,
            "tray": placed["tray"],
            "tray_pos": placed["idx"],
            "time": datetime.now().isoformat(timespec="seconds"),
        }
        LOG_FILE.parent.mkdir(exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
        print(f"  기록: 슬롯 {slot} <- {placed['tray']} 트레이 {placed['idx']}번")

    # ---------------------------------------------------- 수동 버튼 (HMI R1-04 화면)
    def open_gripper(self):
        self.robot.grip(False)
        if self.held:
            print(f"  그리퍼 열기: {self.held['tray']} 트레이 {self.held['idx']}번 셀 없음으로 처리")
        self.held = None

    def set_ng(self):
        if self.resume_step <= 1:
            print("  NG 지정 무시: 멈춘 사이클이 없음")
            return
        if self.held:
            print("  NG 지정 불가: 그리퍼에 셀이 있음. 그리퍼 열기로 먼저 빼세요")
            return
        self.ng_request = True
        print("  NG 지정: 다음 START에 남은 슬롯을 건너뛰고 D401 = 2로 송출")

    def buttons(self):
        return {
            "M222": self.open_gripper,                        # 그리퍼 열기
            "M223": lambda: self.robot.grip(True),            # 그리퍼 닫기
            "M227": lambda: self.move_j(self.home, 20),       # 복구 위치 이동
            "M226": self.set_ng,                              # 현재 하우징 NG 지정
            "M228": self.resume,                              # 재개 단계 확인
            "M220": lambda: self.refill("+"),                 # + 트레이 교체 확인
            "M221": lambda: self.refill("-"),                 # - 트레이 교체 확인
        }


# ======================================================== 시험용 가짜 PLC
def make_fake_plc():
    """하우징 도착, 운전 중, START 켜진 상태로 시작.
    DONE/ERROR가 켜지면 START를 끄는 래더 동작을 흉내 낸다."""
    init = {RUN: 1, HS["START"]: 1, HOUSING_SEN: 1, STOPPER_UP: 1}

    def ladder(plc, dev, value):
        if dev in (HS["DONE"], HS["ERROR"]) and value == 1:
            plc.mem[HS["START"]] = 0

    return FakePLC(init, on_set=ladder)


def main():
    ap = argparse.ArgumentParser(description="R1 셀 투입 (Indy7)")
    ap.add_argument("--robot", nargs="?", const="192.168.3.7",
                    help="Indy7 IP. --robot 만 쓰면 R1 로봇 192.168.3.7")
    ap.add_argument("--plc", default="192.168.3.150", help="R1 PLC IP")
    ap.add_argument("--port", type=int, default=5010, help="MC 프로토콜 포트 (GX Works2 오픈 설정)")
    ap.add_argument("--hmi-plc", help="HMI PLC IP (예: 192.168.3.110). 주면 HMI 표시값을 여기에도 쓰고 HMI 버튼은 여기서 읽음")
    ap.add_argument("--hmi-port", type=int, default=5010, help="HMI PLC의 MC 프로토콜 포트")
    ap.add_argument("--speed", type=float, default=0.3, help="속도 배율 (처음엔 0.2~0.3)")
    ap.add_argument("--z-offset", type=float, default=0.0,
                    help="허공 운전: 대기 위치를 뺀 좌표를 이만큼(mm) 띄움 (하우징 없이 시험, 예: 100)")
    ap.add_argument("--trays-full", action="store_true",
                    help="작업자가 +/- 트레이를 12칸 가득 채웠음을 확인했을 때만")
    ap.add_argument("--fake-plc", action="store_true", help="PLC 없이 1사이클만 실행")
    ap.add_argument("--fake-robot", action="store_true", help="로봇 없이 동작을 화면에 출력")
    a = ap.parse_args()

    if a.fake_robot:
        robot = FakeRobot()
    elif a.robot:
        robot = Indy7(a.robot, tool="vacuum", vac_do=VAC_DO, blow_do=BLOW_DO,
                      blow_time=BLOW_TIME, vac_di=VAC_DI)
    else:
        ap.error("--robot <IP> 또는 --fake-robot 이 필요합니다")

    if GRIP_SENSOR is None and VAC_DI is None:
        print("주의: 흡착 확인 신호 없음 - 셀을 못 빨아들여도 알아낼 수 없습니다. Vision 1 결과로 확인하세요.")

    plc = make_fake_plc() if a.fake_plc else PLC(a.plc, a.port)
    if a.hmi_plc:
        plc = MirrorPLC(plc, a.hmi_plc, a.hmi_port, HMI_WORDS, HMI_BITS)
    r1 = R1(plc, robot, HS, HOME, speed_scale=a.speed, z_offset=a.z_offset)
    r1.load_trays(trays_full=a.trays_full)
    r1.run(max_cycles=1 if a.fake_plc else None)


if __name__ == "__main__":
    main()
