"""R2 뚜껑 덮기 (Indy7)

Vision 1 PASS인 하우징에 매거진의 자석 뚜껑을 집어, 포켓 A+/D-가 슬롯 A·D 위에 오게
덮는다. 뚜껑은 다 앉기 약 4.5 mm 전부터 셀 접점 스프링(5201, 10.5 -> 6.0 mm) 4개에 얹히므로,
자석이 당겨 주기를 기대하지 않고 끝까지 천천히 눌러 앉힌 뒤 자석 안착(M243)을 확인하고 그리퍼를 연다.

실행
  python r2.py --fake-plc --fake-robot
        PC에서 순서만 확인 (장비 없이)
  python r2.py --fake-plc --robot 192.168.3.6 --speed 0.2
        PLC 없이 로봇만 1사이클 (티칭 좌표 확인용)
  python r2.py --robot 192.168.3.6 --plc 192.168.3.130 --port 5011
        실제 운전 (PLC START를 기다림)
  ... --watch
        보는 화면 http://127.0.0.1:8782 (r2_watch.py, 읽기만)
  python r2.py --robot --hub http://<허브 PC>:8771
        실제 운전 + logs/r2_events.jsonl(pack.lidded)을 팩 라인 허브(bridge/stations.py)로 보냄.
        허브가 LAN에 열려 있으면 $env:PACK_HUB_TOKEN 이 필요하다. 허브가 꺼져 있어도 사이클은 그대로 돈다.

아래 '티칭 값'은 모두 예시다. Conty에서 TCP를 설정하고 실제 좌표로 바꾼 뒤 쓴다.

---------------------------------------------------------------- PLC 연동
12/15 .130 래더에서 바뀐 것 (PLC130_HMI_GITHUB_CHECK_20261215.md): 정위치 M521, 앞 스토퍼 상승 M510, START는 D710 = 3일 때.
주의: 12/15 래더에는 M114, M240~M243을 켜는 곳이 없다 (센서 입력 X105, X106, X10B도 없음). 이대로 실제 .130에 붙이면
  뚜껑을 집기 전에 에러 2(매거진 M114 = 0)로 멈춘다. PLC 담당과 센서를 정한 뒤 실물 시험을 한다.

아래는 2026-12-03 .130 래더(Q03UDV, PLC(R1~R3)/R2) 기준 기록이다.
  M420 READY  M421 START  M422 BUSY  M423 DONE  M424 ERROR   D420 에러 코드
  START = D710(내부 스텝) 4 AND 정위치(M42C) AND 스토퍼 상승(M42D) AND DONE/ERROR 아님 AND 비상정지 아님
          Vision 1 NG이거나 매거진 잔량(D159) 0이면 래더가 START를 내지 않고 넘긴다.
  에러 코드 -> 래더 알람: 1 = M308 뚜껑 파지 불량, 2 = M307 매거진 잔량 없음, 3/9 = M518
  M101  운전 중 (M106/X100으로 SET)        M300  비상정지 (X104)
  M42C  정위치 확정 (X101 + 0.3 s)         M42D  스토퍼 상승 (X103 리드 스위치)
  M240  뚜껑 그리퍼 파지 (X10B)            M243  4코너 자석 안착 (X105)
  M114  뚜껑 매거진 유무 (X106)            D159  매거진 잔량 (PLC 전원 켤 때 20)
  M241, M242  래더가 'D710=4 AND M42C AND M240'일 때 켠다 (방향·정렬 별도 센서 없음)
  M245  그리퍼 개방 허가. 자동: D710=4, M42C, M42D, D251=5 / 수동: 수동 권한 AND D253=0
  M244  수동 권한 (자동 아님 AND 운전 아님 AND BUSY 아님 AND 비상정지 아님)
  래더가 덮어쓰지 않는 번지: D251, D252, D253, D159 (파이썬이 쓴다)

  D421 결과 (파이썬이 씀, 래더는 아직 읽지 않음): 1 뚜껑 덮음, 2 NG 처리
  - 에러 뒤에는 래더 START 조건에 'ERROR 아님'이 있어 HMI '재개 단계 확인'(M255)을 눌러야
    ERROR가 풀리고 START가 다시 나온다.

GX Works2 내장 이더넷 오픈 설정에 MC 프로토콜 포트(TCP, 바이너리, 5011)를 열어야 한다
(R2 README의 남은 확인 항목).

---------------------------------------------------------------- 복구 규칙
  - 뚜껑을 들고 멈추면(D253 = 1) 재개할 때 새로 집지 않고 바로 덮는다.
    래더 인터록상 뚜껑을 든 채로는 HMI '그리퍼 열기'가 막혀 있다.
  - 뚜껑을 놓은 뒤 멈추면, 재개할 때 다시 놓지 않고 자석 안착(M243)만 확인한다.
  - 눌렀는데 안착(M243)이 안 되면 뚜껑을 든 채로 에러(3)를 낸다. 놓지 않으므로 재개하면 다시 누른다.
  - 'NG 지정'(M254)은 래더가 단계 3에서 M516으로 처리한다. 덮는 도중 멈춘 사이클에서는
    파이썬이 뚜껑을 들고 있지 않을 때만 받아서 D421 = 2로 끝낸다.
"""
import argparse
import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from common import (PLC, FakePLC, Indy7, FakeRobot, Station, StationError, up)

# ======================================================== PLC 번지 (.130 래더)
HS = dict(READY="M420", START="M421", BUSY="M422", DONE="M423", ERROR="M424",
          CODE="D420", RESULT="D421")
RESULT_OK, RESULT_NG = 1, 2

RUN = "M101"
EMG = "M300"
PERM = "M244"
STEP = "D251"            # R2 공정 순서 단계 1~6
POS_OK = "M521"          # 정위치 확정 (X100, .130 12/15 확정 번지. 전에는 M42C)
STOPPER_UP = "M510"      # 앞 스토퍼 Y121 상승 지령 (.130 12/15 확정 번지. 전에는 M42D, 상승 확인 센서는 없음)
GRIP_SENSOR = "M240"     # 뚜껑 그리퍼 파지 (X10B)
MAG_PRESENT = "M114"     # 매거진에 뚜껑 있음 (X106)
SEAT = "M243"            # 4코너 자석 안착 (X105)
LID_DIR = "M241"         # 뚜껑 방향 일치
ALIGN = "M242"           # 하우징 위 정렬
OPEN_OK = "M245"         # 그리퍼 개방 허가 (래더 인터록)
V1_JUDGE = "D216"        # Vision 1 종합 판정 1 PASS, 2 NG
MAG_CNT = "D159"         # 매거진 잔량
MAG_STATE = "D252"       # 자석 체결 0 대기, 1 진행, 2 완료
HOLD = "D253"            # 보유 물체 0 없음, 1 뚜껑
PACK_ID = "D250"         # R2 현재 하우징 번호

HERE = Path(__file__).resolve().parent
LOG_FILE = HERE / "logs" / "r2_events.jsonl"    # battery-db POST /events 모양 (r1.py·r3.py와 같음). --hub면 이 파일을 허브로
STATION_CODE = "PACK-R2"

# ======================================================== 티칭 값 (예시)
TOOL_DOWN = (180.0, 0.0, 180.0)


def P(x, y, z):
    return (x, y, z) + TOOL_DOWN


HOME = P(349.6, -186.0, 520.8)

MAG_MAX = 20                 # .130 래더가 전원 켤 때 D159에 넣는 값과 같게
MAG_FIXED_PICK = True        # True: 매거진이 뚜껑을 한 자리로 밀어 올려 줌(늘 같은 위치)
MAG_PICK = P(150.0, 250.0, 120.0)   # 고정 집기 위치 / False면 '가득 찼을 때 맨 위' 위치
LID_H = 25.0                 # 뚜껑 높이 (위로 쌓는 매거진일 때 한 장씩 내려가는 양)

PLACE = P(410.0, 0.0, 150.0) # 뚜껑이 끝까지 앉았을 때(스프링이 눌리고 자석이 붙은 상태) 그리퍼 위치
SPRING_CONTACT = 4.5         # 다 앉기 이만큼(mm) 위에서 뚜껑이 셀 스프링에 닿기 시작 (10.5 - 6.0)
PRESS_MARGIN = 6.0           # 스프링에 닿기 이만큼 위부터 아주 천천히 누른다
LIFT = 70                    # 뚜껑 25 mm + 셀 윗부분이 걸리지 않게 충분히
GRIP_TIME = 0.4
RETRY = 2

SPEED_FAST = 50
SPEED_CARRY = 30
SPEED_PICK = 15
SPEED_PLACE = 8              # 뚜껑이 셀 윗부분을 18.7 mm 덮으므로 수직으로 천천히
SPEED_PRESS = 3              # 스프링 4개를 누르는 마지막 구간


# ======================================================== R2 동작
class R2(Station):
    name = "R2"
    perm = PERM
    always = ("M258",)
    step_dev = STEP
    run_dev = RUN
    emg_dev = EMG

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.held = False         # 뚜껑을 들고 있다고 보는지
        self.placed = False       # 이번 사이클에 뚜껑을 이미 놓았는지
        self.mag_full = MAG_MAX   # 매거진을 채우고 HMI '보충 완료'(M258)를 누르면 D159에 넣는 수 (--mag로 바꿈)
        self.ng_request = False
        self.pack_id = 0

    def set_held(self, held):
        self.held = held
        self.plc.set_word(HOLD, 1 if held else 0)

    # ---------------------------------------------------- 사이클
    def cycle(self, start):
        if start <= 1:
            self.step(1)
            self.wait(POS_OK, timeout=5)
            self.wait(STOPPER_UP, timeout=5)
            self.plc.set_word(MAG_STATE, 0)
            self.placed = False
            self.ng_request = False
            self.pack_id = self.plc.word(PACK_ID)

        if self.ng_request:
            return self.finish_ng()

        if start <= 2:
            self.step(2)
            if self.plc.word(V1_JUDGE) != 1:          # 래더가 걸러 주지만 한 번 더 확인
                print("  Vision 1 NG: 뚜껑을 덮지 않음")
                return self.finish_ng()

        if not self.held and not self.placed:       # 재개 때도 뚜껑이 없으면 먼저 집는다
            self.step(3)
            self.pick_lid()

        if start <= 4 and not self.placed:
            self.step(4)
            self.move_j(up(PLACE, LIFT), SPEED_CARRY)  # 하우징 바로 위
            self.wait(ALIGN, timeout=3)
            if not self.plc.bit(LID_DIR):
                raise StationError(1, "뚜껑 방향 불일치")

        self.step(5)
        if not self.placed:
            self.plc.set_word(MAG_STATE, 1)
            touch = SPRING_CONTACT + PRESS_MARGIN
            self.move_l(up(PLACE, touch + 20), SPEED_CARRY)
            self.move_l(up(PLACE, touch), SPEED_PLACE)   # 셀 캡에 수직으로 들어가기
            self.move_l(PLACE, SPEED_PRESS)              # 스프링을 누르며 끝까지 앉히기
            self.wait(SEAT, timeout=3)                   # 들고 있는 채로 안착 확인 (안 되면 놓지 않음)
            self.wait(OPEN_OK, timeout=3)                # 래더 인터록 (D251 = 5일 때 켜짐)
            self.robot.grip(False)
            time.sleep(GRIP_TIME)
            self.set_held(False)
            self.placed = True
            self.move_l(up(PLACE, LIFT), SPEED_PICK)
        self.wait(SEAT, timeout=3)                     # 4코너 자석 안착
        self.plc.set_word(MAG_STATE, 2)
        self.log(RESULT_OK, seated=True)

        self.step(6)
        self.move_j(self.home, SPEED_FAST)
        return RESULT_OK

    def finish_ng(self):
        self.step(6)
        self.move_j(self.home, SPEED_FAST)
        self.ng_request = False
        self.log(RESULT_NG, seated=False)
        return RESULT_NG

    def pick_lid(self):
        n = self.plc.word(MAG_CNT)
        if n <= 0 or not self.plc.bit(MAG_PRESENT):
            raise StationError(2, f"뚜껑 매거진 비었음 (잔량 {n})")
        p = MAG_PICK if MAG_FIXED_PICK else up(MAG_PICK, -(MAG_MAX - n) * LID_H)

        for attempt in range(1, RETRY + 1):
            self.robot.grip(False)
            time.sleep(GRIP_TIME)
            self.move_j(up(p, LIFT), SPEED_FAST)
            self.move_l(p, SPEED_PICK)
            self.robot.grip(True)
            time.sleep(GRIP_TIME)
            if self.plc.bit(GRIP_SENSOR):
                break
            print(f"  뚜껑 파지 실패 ({attempt}/{RETRY})")
            self.robot.grip(False)
            self.move_l(up(p, LIFT), SPEED_PICK)
        else:
            raise StationError(1, "뚜껑 파지 실패")

        self.set_held(True)
        self.plc.set_word(MAG_CNT, n - 1)
        self.move_l(up(p, LIFT), SPEED_PICK)

    def log(self, result, seated):
        """battery-db POST /events 한 건 모양으로 남긴다 (r1.py·r3.py와 같은 모양).
        result는 D421과 같은 값 (1 뚜껑 덮음, 2 NG 처리), seated는 자석 안착(M243) 확인 여부.

        기록은 부가 기능이다: 파일이 잠겨 있거나 디스크가 차도 로봇 사이클은 멈추지 않는다.
        이 함수는 예외를 밖으로 내보내지 않는다 (bridge/README.md "라인 독립 원칙")."""
        event = {
            "event_id": str(uuid.uuid4()),
            "source": "PACK",
            "station_code": STATION_CODE,
            "event_type": "pack.lidded",
            "entity_id": str(self.pack_id),
            "payload": {"result": result, "seated": seated, "plc_pack_no": self.pack_id},
            "occurred_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        }
        try:
            LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            with LOG_FILE.open("a", encoding="utf-8") as f:
                f.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")
        except Exception as e:  # noqa: BLE001 - 기록 실패로 사이클을 멈추지 않는다
            print(f"  [기록 실패, 계속 진행] pack.lidded: {type(e).__name__}: {e}")

    # ---------------------------------------------------- 수동 버튼 (HMI R2-04 화면)
    def open_gripper(self):
        if not self.plc.bit(OPEN_OK):
            print("  그리퍼 열기 막힘: 래더 인터록(M245) - 뚜껑을 든 상태에서는 열 수 없음")
            return
        self.robot.grip(False)
        self.set_held(False)

    def manual_pick(self):
        if self.held:
            print("  이미 뚜껑을 들고 있음")
            return
        self.pick_lid()

    def set_ng(self):
        if self.resume_step <= 1:
            return                                    # 단계 3 이전 NG는 래더(M516)가 처리
        if self.held:
            print("  NG 지정 불가: 뚜껑을 들고 있음. 재개해서 덮거나 작업자가 빼세요")
            return
        self.ng_request = True
        print("  NG 지정: 다음 START에 뚜껑 없이 끝내고 D421 = 2")

    def buttons(self):
        return {
            "M250": self.open_gripper,                        # 그리퍼 열기
            "M251": lambda: self.robot.grip(True),            # 그리퍼 닫기
            "M252": self.manual_pick,                         # 뚜껑 픽업
            "M253": lambda: self.move_j(self.home, 20),       # 복구 위치 이동
            "M254": self.set_ng,                              # 현재 하우징 NG 지정
            "M255": self.resume,                              # 재개 단계 확인 (ERROR 해제)
            "M258": self.refilled,                            # 매거진 보충 완료
        }

    def refilled(self):
        self.plc.set_word(MAG_CNT, self.mag_full)
        print(f"  매거진 보충: 잔량 {self.mag_full}")


# ======================================================== 시험용 가짜 PLC
def make_fake_plc():
    """.130 래더의 일부를 흉내 낸다: 정위치·스토퍼·V1 PASS·매거진 20,
    M241/M242 = M240, M245 = (D251 = 5), DONE/ERROR면 START 끔"""
    init = {RUN: 1, HS["START"]: 1, POS_OK: 1, STOPPER_UP: 1, V1_JUDGE: 1,
            MAG_CNT: MAG_MAX, MAG_PRESENT: 1, SEAT: 1}

    def ladder(plc, dev, value):
        if dev in (HS["DONE"], HS["ERROR"]) and value == 1:
            plc.mem[HS["START"]] = 0
        if dev == HS["DONE"] and value == 0 and not plc.mem.get(HS["ERROR"]):    # 다음 하우징
            plc.mem[HS["START"]] = 1
        if dev == STEP:
            plc.mem[OPEN_OK] = 1 if value == 5 else 0
        plc.mem[LID_DIR] = plc.mem[ALIGN] = plc.mem.get(GRIP_SENSOR, 0)

    class GripLinkedRobot:
        """가짜 PLC에서는 실제 파지 센서가 없으므로, 그리퍼를 닫으면 M240을 켜 준다.
        실제 로봇이든 가짜 로봇이든 감싸서 쓴다."""
        def __init__(self, plc, robot=None):
            self.plc, self.robot = plc, robot or FakeRobot()

        def __getattr__(self, name):
            return getattr(self.robot, name)

        def grip(self, close):
            self.robot.grip(close)
            self.plc.mem[GRIP_SENSOR] = 1 if close else 0

    plc = FakePLC(init, on_set=ladder)
    return plc, GripLinkedRobot


def main():
    ap = argparse.ArgumentParser(description="R2 뚜껑 덮기 (Indy7)")
    ap.add_argument("--robot", nargs="?", const="192.168.3.6",
                    help="Indy7 IP. --robot 만 쓰면 R2 로봇 192.168.3.6")
    ap.add_argument("--plc", default="192.168.3.130", help="R2 PLC IP")
    ap.add_argument("--port", type=int, default=5011, help="MC 프로토콜 포트")
    ap.add_argument("--speed", type=float, default=0.3, help="속도 배율 (처음엔 0.2~0.3)")
    ap.add_argument("--z-offset", type=float, default=0.0,
                    help="허공 운전: 대기 위치를 뺀 좌표를 이만큼(mm) 띄움 (하우징 없이 시험, 예: 100)")
    ap.add_argument("--mag", type=int, help="매거진에 실제로 채운 뚜껑 수 (D159에 씀)")
    ap.add_argument("--fake-plc", action="store_true", help="PLC 없이 1사이클만 실행")
    ap.add_argument("--cycles", type=int, help="이만큼만 돌고 끝 (--fake-plc면 기본 1, 0 = 계속)")
    ap.add_argument("--watch", type=int, nargs="?", const=8782, help="보는 화면 포트 (기본 8782)")
    ap.add_argument("--fake-robot", action="store_true", help="로봇 없이 동작을 화면에 출력")
    ap.add_argument("--hub", help="팩 라인 허브 주소 (예: http://192.168.3.x:8771). 주면 logs/r2_events.jsonl을 허브로 보냄")
    a = ap.parse_args()

    global LOG_FILE
    if a.fake_plc or a.fake_robot:   # 시험 기록이 실제 허브 스풀에 섞이면 DB에 가짜 뚜껑 기록이 들어간다
        LOG_FILE = LOG_FILE.parent / "fake" / LOG_FILE.name
        print(f"가짜 장비 시험: 기록은 {LOG_FILE} (실제 허브 스풀과 따로)")

    if a.fake_robot:
        import r2_topplace as t          # 위 좌표는 아직 예시라, 시뮬레이션은 12/15에 잡은 R2 실제 자리로 움직인다
        globals().update(MAG_PICK=P(*t.PICK[:3]), PLACE=P(*t.PLACE[:3]))
        robot = FakeRobot()
        if a.watch:
            from r2_watch import SimRobot
            robot = SimRobot(HOME)
    elif a.robot:
        robot = Indy7(a.robot, tool="gripper", do_close=1, do_open=0)   # R2는 공압 그리퍼
    else:
        ap.error("--robot <IP> 또는 --fake-robot 이 필요합니다")

    if a.fake_plc:
        plc, linked = make_fake_plc()
        robot = linked(plc, robot)          # 가짜 PLC의 파지 센서가 그리퍼를 따라가게
    else:
        plc = PLC(a.plc, a.port)

    watch = None
    if a.watch:  # 덧붙임: 화면을 못 띄워도 로봇은 그대로 돈다
        try:
            import r2_watch
            watch, plc = r2_watch.start(plc, a.watch, sys.modules[__name__], {"robot": not a.fake_robot, "speed": a.speed})
        except Exception as e:  # noqa: BLE001
            print(f"보는 화면 준비 실패, 화면 없이 진행: {type(e).__name__}: {e}")

    if a.mag is not None:
        plc.set_word(MAG_CNT, a.mag)
    r2 = R2(plc, robot, HS, HOME, speed_scale=a.speed, z_offset=a.z_offset)
    if a.mag:
        r2.mag_full = a.mag
    r2.held = plc.word(HOLD) == 1                 # 다시 켰을 때 PLC에 남은 보유 상태를 따른다
    if r2.held:
        print("주의: D253 = 1 (뚜껑을 들고 있음)으로 시작합니다. 재개하면 바로 덮습니다.")
    if watch:
        try:
            watch.attach(r2)
        except Exception as e:  # noqa: BLE001
            print(f"보는 화면 연결 실패, 화면 없이 진행: {type(e).__name__}: {e}")
    cycles = a.cycles if a.cycles is not None else 1 if a.fake_plc else 0
    hub = None
    if a.hub:  # 부가 기능: 허브가 꺼져 있거나 여기서 실패해도 로봇은 그대로 돈다
        try:
            sys.path.insert(0, str(HERE.parent))
            from bridge.hub_client import HubClient
            hub = HubClient(a.hub, "R2", LOG_FILE, info={"script": "r2.py"}).start()
            print(f"허브로 보냄: {a.hub} (station R2, {LOG_FILE.name})")
        except Exception as e:  # noqa: BLE001
            hub = None
            print(f"허브 연결 준비 실패, 허브 없이 진행: {type(e).__name__}: {e}")
    try:
        r2.run(max_cycles=cycles or None)
    finally:
        if hub:
            try:
                hub.stop()
            except Exception:  # noqa: BLE001
                pass


if __name__ == "__main__":
    main()
