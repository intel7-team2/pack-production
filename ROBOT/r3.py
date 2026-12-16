"""R3 OK/NG 분류 (Indy7)

측정이 끝나 라인 끝 스토퍼에 선 팩을 흡착해, 판정(D312)에 따라 OK 트레이 또는 NG 트레이의
다음 빈 칸에 놓는다. 툴은 흡착이라 뚜껑 윗면을 빨아 든다.
  - 뚜껑 윗면의 측정 포켓 A+/D-(입구 Ø8)를 피한 평평한 곳에 흡착 패드를 댄다.
  - 본체는 뚜껑의 자석 4개로만 매달린다. 셀 스프링이 뚜껑을 밀어내므로 자석이 팩 무게(약 0.3 kg)와
    스프링 힘을 버티는지 실물로 확인해야 한다.
  - Vision 1 NG로 뚜껑 없이 온 팩은 위에서 흡착하면 셀만 빨려 나온다. 이런 팩은 R3가 집지 않도록
    LID_SENSOR(뚜껑 있음)를 두고, 없으면 에러로 멈춰 작업자가 치우게 한다.

실행
  python r3.py --fake-plc --fake-robot --trays-empty
        PC에서 순서만 확인 (장비 없이)
  python r3.py --fake-plc --robot 192.168.3.5 --speed 0.2 --trays-empty
        PLC 없이 로봇만 1사이클 (티칭 좌표 확인용)
  python r3.py --robot --plc 192.168.3.110 --port 5012
        실제 운전 (PLC START를 기다림). --plc 기본값이 .110이라 빼도 된다
  python r3.py --robot --hub http://<허브 PC>:8771
        실제 운전 + logs/r3_events.jsonl(pack.sorted)을 팩 라인 허브(bridge/stations.py)로 보냄.
        허브가 LAN에 열려 있으면 $env:PACK_HUB_TOKEN 이 필요하다. 허브가 꺼져 있어도 사이클은 그대로 돈다.

  --trays-empty : 작업자가 OK/NG 트레이를 비웠음을 확인했을 때만 붙인다.
                  붙이지 않으면 PLC 값 -> 저장 파일(r3_tray_state.json) 순서로 적재 수량을 복구한다.
                  둘 다 없으면 '모름'으로 두고 놓지 않는다 (팩 위에 팩을 놓는 사고 방지).

아래 '티칭 값'은 모두 예시다. Conty에서 TCP를 설정하고 실제 좌표로 바꾼 뒤 쓴다.

---------------------------------------------------------------- PLC 연동
12/15: R3 핸드셰이크는 .110(메인 · R3 · 배출) 앞 스토퍼 래더에 들어갔다 (실물 사이클은 시험 전).
판정 D312는 .120(전압)에서 받아 .110에 저장한다. 아래 '.120 래더에 필요한 것'은 12/04 설계 기록이다.
.110 START는 M124(팩 정지 확인) · D312>0 · M440 · /M443 · /M444 (PLC(R1~R3)/R3/README.md).
  M440 READY  M441 START  M442 BUSY  M443 DONE  M444 ERROR
  D440 에러 코드   1 파지 실패, 2 트레이 가득/적재 수량 모름, 3 타임아웃·판정 없음, 9 로봇 에러
  D441 결과       1 OK 트레이에 놓음, 2 NG 트레이에 놓음
  D442           이번에 놓은 트레이 칸 번호 (1~CAP) - DB가 DONE 뒤에 읽는다

  HMI 03 번지 (래더가 실제 입력과 연결해 줘야 함)
  M101 운전 중   M300 비상정지(있으면)   M266 수동 권한
  M267 R3 끝단 감지 (.120 X101)          M261 스토퍼 상승 (.120 Y28 또는 상승 센서)
  M265 R3 팩 파지 (센서가 생기면 GRIP_SENSOR에)
  D312 끝단 현재 하우징 판정 1 OK, 2 NG  D300 측정 스테이션 현재 하우징 번호
  D157 R3 분류 상태 0 대기, 1 OK 분류, 2 NG 분류   D310/D311 직전 하우징 번호/분류 결과
  D160/D161 OK/NG 적재 수량   D162/D163 OK/NG 여유 칸   M115 OK/NG 트레이 여유

.120 래더에 필요한 것
  1) START: 끝단 감지 AND 스토퍼 상승 AND 판정(D312) 1 또는 2 AND READY AND DONE/ERROR 아님
       LD M267 / AND M261 / AND> D312 K0 / AND M440 / ANI M443 / ANI M444 / OUT M441
  2) DONE(M443)이고 ERROR 아님 -> 끝단 스토퍼(Y28) 내리기, 다음 팩 받기. ERROR면 보류
  3) 내장 이더넷 오픈 설정에 MC 프로토콜 포트(TCP, 바이너리, 5012), 'RUN 중 쓰기 허가'

---------------------------------------------------------------- 복구 규칙
  - 팩을 들고 멈추면, 재개할 때 다시 집지 않고 정해 둔 트레이에 바로 놓는다.
  - 'NG 지정'(M278)을 누르면 지금(또는 들고 있는) 팩을 NG 트레이로 보낸다.
  - 'OK/NG 위치 이동'(M276/M277)은 들고 있는 팩을 그 트레이에 수동으로 놓는다.
  - 트레이를 비운 뒤 'OK/NG 제거 확인'(M281/M282)을 눌러야 적재 수량이 0으로 돌아간다.
"""
import argparse
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from common import (PLC, FakePLC, Indy7, FakeRobot, Station, StationError,
                    up, grid_pose)

# ======================================================== PLC 번지
HS = dict(READY="M440", START="M441", BUSY="M442", DONE="M443", ERROR="M444",
          CODE="D440", RESULT="D441")
PLACED_POS = "D442"
OK, NG = 1, 2

RUN = "M101"
EMG = "M300"             # .120에 비상정지 번지가 생기면 그 번지로 (없으면 None)
PERM = "M266"
END_SEN = "M267"         # 끝단 감지
STOPPER_UP = "M261"      # 스토퍼 상승
GRIP_SENSOR = None       # 흡착 확인 PLC 번지. 진공 스위치가 PLC에 물리면 "M265"
LID_SENSOR = None        # 끝단 팩에 뚜껑이 있는지 (PLC 번지). 정해지면 넣는다 (예: Vision 2 결과)

# 흡착 툴. DO/DI 번호는 실제 배선에 맞게 바꾼다
VAC_DO = 2               # DO.2 하나로 흡착: ON = 잡기, OFF = 놓기
BLOW_DO = None           # 파기(놓을 때 불어 주기) DO가 따로 생기면 그 번호
BLOW_TIME = 0.2          # 파기 DO가 있을 때 불어 주는 시간 s (None이면 해제 신호를 계속 켜 둠)
VAC_DI = None            # 진공 확인 스위치를 물린 로봇 DI. 없으면 None
JUDGE = "D312"           # 끝단 현재 하우징 판정
PACK_ID = "D300"         # 측정 스테이션 현재 하우징 번호
STATE = "D157"
PREV_ID, PREV_DEST = "D310", "D311"
TRAY_SPACE = "M115"

TRAYS = {   # 판정 -> 트레이 번지
    OK: dict(name="OK", cnt="D160", free="D162"),
    NG: dict(name="NG", cnt="D161", free="D163"),
}

HERE = Path(__file__).resolve().parent
STATE_FILE = HERE / "r3_tray_state.json"
LOG_FILE = HERE / "logs" / "r3_events.jsonl"    # battery-db POST /events 모양 (r1.py와 같음). --hub면 이 파일을 허브로
STATION_CODE = "PACK-R3"

# ======================================================== 티칭 값 (예시)
TOOL_DOWN = (180.0, 0.0, 180.0)


def P(x, y, z):
    return (x, y, z) + TOOL_DOWN


HOME = P(349.6, -186.0, 520.8)

PICK = P(420.0, 0.0, 81.4)          # 라인 끝 팩의 뚜껑 윗면을 흡착하는 위치 (포켓을 피해서)
TRAY_P0 = {                          # 트레이 1번 칸에 팩을 내려놓았을 때 흡착 패드 위치
    OK: P(150.0, -250.0, 81.4),
    NG: P(150.0, 250.0, 81.4),
}
CAP = 9                              # 트레이 한 개 칸 수 (3 x 3)
COLS = 3
PITCH_ROW = (70.0, 0.0)              # 팩 54 mm + 여유
PITCH_COL = (0.0, 70.0)
LIFT = 120                           # 팩 높이 81.4 mm보다 높이
GRIP_TIME = 0.4

SPEED_FAST = 50
SPEED_CARRY = 25                     # 뚜껑이 자석으로만 붙어 있으니 들고는 천천히
SPEED_PICK = 15


# ======================================================== R3 동작
class R3(Station):
    name = "R3"
    perm = PERM
    step_dev = None                  # HMI에 R3 단계 워드가 없음. 들고 있는 팩으로 재개를 판단
    run_dev = RUN
    emg_dev = EMG

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.held = None             # 들고 있는 팩: {"dest": 1|2, "pack_id": n}
        self.force_ng = False

    # ---------------------------------------------------- 트레이 적재 수량
    def tray_values(self):
        return {str(d): {"cnt": self.plc.word(t["cnt"]), "free": self.plc.word(t["free"])}
                for d, t in TRAYS.items()}

    def save_trays(self):
        data = self.tray_values()
        data["saved_at"] = datetime.now().isoformat(timespec="seconds")
        STATE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        self.plc.set_bit(TRAY_SPACE, all(self.plc.word(t["free"]) > 0 for t in TRAYS.values()))

    def write_tray(self, dest, cnt):
        t = TRAYS[dest]
        self.plc.set_word(t["cnt"], cnt)
        self.plc.set_word(t["free"], max(0, CAP - cnt))

    def clear_tray(self, dest):
        """작업자가 트레이를 비웠다고 확인했을 때만 (HMI M281/M282, --trays-empty)"""
        self.write_tray(dest, 0)
        self.save_trays()
        print(f"  {TRAYS[dest]['name']} 트레이 비움 확인: 여유 {CAP}칸")

    def load_trays(self, trays_empty=False):
        """적재 수량 복구. '비어 있다'고 가정하지 않는다.
        PLC 값(수량 또는 여유가 0이 아님) -> 저장 파일 -> 모름(여유 0)"""
        saved = {}
        if STATE_FILE.exists():
            saved = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        for dest, t in TRAYS.items():
            if trays_empty:
                self.write_tray(dest, 0)
                print(f"  {t['name']} 트레이: 비움 확인으로 시작")
                continue
            cnt, free = self.plc.word(t["cnt"]), self.plc.word(t["free"])
            if cnt or free:
                print(f"  {t['name']} 트레이: PLC 값 유지 (적재 {cnt}, 여유 {free})")
            elif str(dest) in saved:
                self.write_tray(dest, saved[str(dest)]["cnt"])
                print(f"  {t['name']} 트레이: 저장 파일에서 복구 (적재 {saved[str(dest)]['cnt']})")
            else:
                self.plc.set_word(t["cnt"], 0)
                self.plc.set_word(t["free"], 0)
                print(f"  {t['name']} 트레이: 적재 수량 모름 -> 트레이를 비우고 HMI 제거 확인을 누르세요")
        self.save_trays()

    # ---------------------------------------------------- 사이클
    def cycle(self, start):
        if self.held is None:
            self.wait(END_SEN, timeout=5)
            self.wait(STOPPER_UP, timeout=5)
            dest = NG if self.force_ng else self.plc.word(JUDGE)
            if dest not in TRAYS:
                raise StationError(3, f"끝단 판정 없음 (D312 = {dest})")
            if LID_SENSOR and not self.plc.bit(LID_SENSOR):
                raise StationError(1, "뚜껑 없는 팩 - 위에서 흡착하면 셀이 빠짐. 작업자가 치우세요")
            self.check_space(dest)
            self.plc.set_word(STATE, dest)
            self.pick_pack()
            self.held = {"dest": dest, "pack_id": self.plc.word(PACK_ID)}
        else:
            print(f"  들고 있는 팩을 {TRAYS[self.held['dest']]['name']} 트레이에 바로 놓기")

        if self.force_ng:
            self.held["dest"] = NG
        dest = self.held["dest"]
        self.place_pack(dest)
        self.move_j(self.home, SPEED_FAST)
        self.plc.set_word(STATE, 0)
        self.force_ng = False
        return dest

    def check_space(self, dest):
        t = TRAYS[dest]
        if self.plc.word(t["free"]) <= 0:
            raise StationError(2, f"{t['name']} 트레이 가득 참 또는 적재 수량 모름")

    def pick_pack(self):
        self.robot.grip(False)
        time.sleep(GRIP_TIME)
        self.move_j(up(PICK, LIFT), SPEED_FAST)
        self.move_l(PICK, SPEED_PICK)
        self.robot.grip(True)
        time.sleep(GRIP_TIME)
        if not self.holding(GRIP_SENSOR):
            self.robot.grip(False)
            self.move_l(up(PICK, LIFT), SPEED_PICK)
            raise StationError(1, "팩 흡착 실패")
        self.move_l(up(PICK, LIFT), SPEED_PICK)

    def place_pack(self, dest):
        self.check_space(dest)
        t = TRAYS[dest]
        idx = self.plc.word(t["cnt"]) + 1
        p = grid_pose(TRAY_P0[dest], idx, COLS, PITCH_ROW, PITCH_COL)
        print(f"  {t['name']} 트레이 {idx}번 칸에 놓기")
        self.move_j(up(p, LIFT), SPEED_CARRY)
        self.move_l(p, SPEED_PICK)
        self.robot.grip(False)
        time.sleep(GRIP_TIME)
        held, self.held = self.held, None          # 놓은 순간 기록 (들어 올리다 멈춰도 두 번 놓지 않음)
        self.write_tray(dest, idx)
        self.save_trays()
        self.plc.set_word(PLACED_POS, idx)
        self.plc.set_word(PREV_ID, held["pack_id"])
        self.plc.set_word(PREV_DEST, dest)
        self.log(held["pack_id"], dest, idx)
        self.move_l(up(p, LIFT), SPEED_PICK)

    def log(self, pack_id, dest, idx):
        """battery-db POST /events 한 건 모양으로 남긴다 (r1.py log_event와 같은 모양).

        기록은 부가 기능이다: 파일이 잠겨 있거나 디스크가 차도 로봇 사이클은 멈추지 않는다.
        이 함수는 예외를 밖으로 내보내지 않는다 (bridge/README.md "라인 독립 원칙")."""
        event = {
            "event_id": str(uuid.uuid4()),
            "source": "PACK",
            "station_code": STATION_CODE,
            "event_type": "pack.sorted",
            "entity_id": str(pack_id),
            "payload": {"result": TRAYS[dest]["name"], "tray_pos": idx, "plc_pack_no": pack_id},
            "occurred_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        }
        try:
            LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            with LOG_FILE.open("a", encoding="utf-8") as f:
                f.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")
        except Exception as e:  # noqa: BLE001 - 기록 실패로 사이클을 멈추지 않는다
            print(f"  [기록 실패, 계속 진행] pack.sorted: {type(e).__name__}: {e}")
        print(f"  기록: 팩 {pack_id} -> {TRAYS[dest]['name']} 트레이 {idx}번")

    # ---------------------------------------------------- 수동 버튼 (HMI R3-04 화면)
    def manual_place(self, dest):
        if self.held is None:
            print("  들고 있는 팩이 없음")
            return
        self.held["dest"] = dest
        self.place_pack(dest)
        self.move_j(self.home, SPEED_FAST)

    def set_ng(self):
        self.force_ng = True
        print("  NG 지정: 지금 팩을 NG 트레이로 보냄")

    def open_gripper(self):
        self.robot.grip(False)
        if self.held:
            print("  그리퍼 열기: 들고 있던 팩은 없는 것으로 처리 (작업자가 직접 치운다)")
        self.held = None

    def buttons(self):
        return {
            "M274": self.open_gripper,                        # 그리퍼 열기
            "M275": lambda: self.robot.grip(True),            # 그리퍼 닫기
            "M276": lambda: self.manual_place(OK),            # OK 위치 이동
            "M277": lambda: self.manual_place(NG),            # NG 위치 이동
            "M278": self.set_ng,                              # 현재 하우징 NG 지정
            "M279": self.resume,                              # 재개 단계 확인 (ERROR 해제)
            "M280": self.pause,                               # R3 공정 정지
            "M281": lambda: self.clear_tray(OK),              # OK 제거 확인
            "M282": lambda: self.clear_tray(NG),              # NG 제거 확인
        }


# ======================================================== 시험용 가짜 PLC
def make_fake_plc(judge=OK):
    init = {RUN: 1, HS["START"]: 1, END_SEN: 1, STOPPER_UP: 1, JUDGE: judge, PACK_ID: 1001}

    def ladder(plc, dev, value):
        if dev in (HS["DONE"], HS["ERROR"]) and value == 1:
            plc.mem[HS["START"]] = 0

    return FakePLC(init, on_set=ladder)


def main():
    ap = argparse.ArgumentParser(description="R3 OK/NG 분류 (Indy7)")
    ap.add_argument("--robot", nargs="?", const="192.168.3.5",
                    help="Indy7 IP. --robot 만 쓰면 R3 로봇 192.168.3.5")
    ap.add_argument("--plc", default="192.168.3.110",
                    help="R3 핸드셰이크 PLC IP (12/15부터 .110 메인 · R3 · 배출)")
    ap.add_argument("--port", type=int, default=5012, help="MC 프로토콜 포트")
    ap.add_argument("--speed", type=float, default=0.3, help="속도 배율 (처음엔 0.2~0.3)")
    ap.add_argument("--z-offset", type=float, default=0.0,
                    help="허공 운전: 대기 위치를 뺀 좌표를 이만큼(mm) 띄움 (하우징 없이 시험, 예: 100)")
    ap.add_argument("--trays-empty", action="store_true",
                    help="작업자가 OK/NG 트레이를 비웠음을 확인했을 때만")
    ap.add_argument("--fake-plc", action="store_true", help="PLC 없이 1사이클만 실행")
    ap.add_argument("--fake-judge", choices=["OK", "NG"], default="OK", help="가짜 PLC 판정")
    ap.add_argument("--fake-robot", action="store_true", help="로봇 없이 동작을 화면에 출력")
    ap.add_argument("--hub", help="팩 라인 허브 주소 (예: http://192.168.3.x:8771). 주면 logs/r3_events.jsonl을 허브로 보냄")
    a = ap.parse_args()

    global LOG_FILE, STATE_FILE
    if a.fake_plc or a.fake_robot:   # 시험 기록이 실제 허브 스풀에 섞이면 DB에 가짜 분류가 들어간다
        LOG_FILE = LOG_FILE.parent / "fake" / LOG_FILE.name
        print(f"가짜 장비 시험: 기록은 {LOG_FILE} (실제 허브 스풀과 따로)")
    if a.fake_plc:   # 가짜 PLC의 트레이 수량이 실제 백업(전원 재투입 때 PLC에 되쓰는 값)을 덮지 않게
        STATE_FILE = HERE / "logs" / "fake" / STATE_FILE.name
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)

    if a.fake_robot:
        robot = FakeRobot()
    elif a.robot:
        robot = Indy7(a.robot, tool="vacuum", vac_do=VAC_DO, blow_do=BLOW_DO,
                      blow_time=BLOW_TIME, vac_di=VAC_DI)
    else:
        ap.error("--robot <IP> 또는 --fake-robot 이 필요합니다")

    plc = make_fake_plc(OK if a.fake_judge == "OK" else NG) if a.fake_plc else PLC(a.plc, a.port)
    r3 = R3(plc, robot, HS, HOME, speed_scale=a.speed, z_offset=a.z_offset)
    r3.load_trays(trays_empty=a.trays_empty)
    hub = None
    if a.hub:  # 부가 기능: 허브가 꺼져 있거나 여기서 실패해도 로봇은 그대로 돈다
        try:
            import sys
            sys.path.insert(0, str(HERE.parent))
            from bridge.hub_client import HubClient
            hub = HubClient(a.hub, "R3", LOG_FILE, info={"script": "r3.py"}).start()
            print(f"허브로 보냄: {a.hub} (station R3, {LOG_FILE.name})")
        except Exception as e:  # noqa: BLE001
            hub = None
            print(f"허브 연결 준비 실패, 허브 없이 진행: {type(e).__name__}: {e}")
    try:
        r3.run(max_cycles=1 if a.fake_plc else None)
    finally:
        if hub:
            try:
                hub.stop()
            except Exception:  # noqa: BLE001
                pass


if __name__ == "__main__":
    main()
