"""R1 셀 픽 -> QR 인식 -> 플레이스 (Indy7, 공압 그리퍼, PLC 없이 단독)

노란 트레이와 파란 트레이에서 셀을 번갈아 집는다 (노랑 1 -> 파랑 1 -> 노랑 2 -> 파랑 2 ...).
셀마다
  1) 트레이 칸 위에서 똑바로 내려가 그리퍼로 잡고, 똑바로 들어 올린다
  2) QR 위치로 가서 QR_WAIT(0.3초) 동안 흔들림이 멎기를 기다린 뒤, 카메라로 셀 QR을 읽는다
     QR_TIMEOUT(1초) 안에 못 읽으면 6번 축만 천천히 +90도, 그래도 못 읽으면 -60도까지 돌리면서 읽고, 읽히면 바로 멈춘다
     끝까지 못 읽으면 셀을 원래 칸에 되돌려 놓고 다음 칸으로 간다
  3) 읽었으면 그 색의 플레이스 자리 위에서 천천히 내려가 놓는다
     (홀수 칸 -> Place1, 짝수 칸 -> Place2. 노랑 2자리 + 파랑 2자리 = 한 벌 4개)
기록은 logs/r1_qr.jsonl (색, 트레이 칸, QR ID, 시각, 판독 시간 scan_s, 읽힐 때까지 돌린 각도 spin_deg)

실행
  python r1_qr.py --fake-robot --fake-qr
        PC에서 순서와 좌표만 확인 (장비 없이)
  python r1_qr.py --robot --fake-qr --count 1 --speed 0.2
        로봇만 노랑 1번, 파랑 1번 한 번씩 (티칭 좌표 확인용, 카메라 없이)
  python r1_qr.py --robot --speed 0.3
        실제 운전 (QR 카메라는 QR_CAMERA 장치 경로로 찾는다. 크롬 QR 스캐너 탭은 닫고)

  --count N   : 색마다 N개만 (기본: 트레이 전체 4 x 4 = 16개)
  --start N   : N번 칸부터 (멈췄다 다시 시작할 때)
  --no-wait   : 한 벌을 놓은 뒤 Enter를 기다리지 않음. 플레이스 자리가 비워지는 구조(슈트 등)일 때만

플레이스 자리는 4곳(노랑 Place1·2, 파랑 Place1·2)이다.
한 벌(노랑 홀수 -> 파랑 홀수 -> 노랑 짝수 -> 파랑 짝수)을 다 놓으면 Enter를 기다린다.
다음 벌을 놓기 전에 4자리가 치워져 있어야 한다.

QR 판독은 zxing-cpp + OpenCV (qr/README.md: cv2 기본 리더는 이 라벨 크기에서 자주 놓침)
  py -m pip install zxing-cpp opencv-python

---------------------------------------------------------------- 좌표 (트레이는 12/17 새 배치 티칭)
좌표는 Conty 작업 좌표 (x, y, z mm, u, v, w deg), 툴 z 0 기준이다.
트레이 '시작 좌표'는 사진 기준 왼쪽 위 칸(1번)이다.
칸 순서 (12/14 현장 확인으로 바꿈): 같은 줄 다음 칸(1 -> 2) = 로봇 +Y, 다음 줄(1 -> 5) = 로봇 -X
칸 번호 (12/14 사진): 1번 = 사진 아래 줄 왼쪽, 1 -> 4 사진 오른쪽(+Y), 다음 줄은 사진 위(-X)
  13 14 15 16
   9 10 11 12
   5  6  7  8
   1  2  3  4
칸 간격은 1번, 4번(첫 줄 끝), 13번(첫 칸 줄 끝) 티칭 좌표로 계산한다 (x, y, z 모두. 트레이가 조금 틀어지거나 기울어도 맞음).
4번/13번이 없는 트레이는 같은 트레이 종류인 다른 색의 간격(x, y)을 빌려 쓰고, 그것도 없으면 PITCH_* 어림값.
"""
import argparse
import json
import contextlib
import time
from datetime import datetime
from pathlib import Path

import sys

# VS Code가 indy312가 아닌 파이썬으로 실행하면(neuromeka 없음) indy312 파이썬으로 다시 실행한다
INDY_PY = Path(r"E:\kjw\envs\indy312\Scripts\python.exe")
if __name__ == "__main__" or Path(sys.argv[0]).name == "r1_pick_place.py":
    try:
        import neuromeka  # noqa: F401
    except ImportError:
        if INDY_PY.exists() and Path(sys.executable).resolve() != INDY_PY.resolve():
            import subprocess
            print(f"neuromeka가 없는 파이썬({sys.executable}) -> {INDY_PY} 로 다시 실행")
            sys.exit(subprocess.call([str(INDY_PY), *sys.argv]))

# common.py: 이 파일 옆에 없으면 저장소 ROBOT 폴더의 것을 쓴다
_REPO_ROBOT = Path(r"D:\se4nchoi\pack-production\ROBOT")
if not (Path(__file__).resolve().parent / "common.py").exists() and _REPO_ROBOT.is_dir():
    sys.path.append(str(_REPO_ROBOT))

from common import Indy7, FakeRobot, StationError, up, fmt

# ======================================================== 로봇 IP
ROBOT_IP = "192.168.3.7"   # R1 Indy7. 실행할 때 --robot 으로 IP를 안 주면 이 값으로 연결

# ======================================================== 티칭 값
# 12/16: 이 파일의 좌표와 높이는 모두 Conty 툴 z 0 (로봇 손목 끝) 기준이다. 그리퍼 끝은 여기서 GRIPPER_LEN 아래.
#   12/15에 툴 z 210으로 잡은 값을 툴 방향(기울기 포함)으로 210 mm 옮긴 것이라 실제 자리는 같다.
#   새로 티칭할 때도 Conty 툴을 0으로 두고 잡는다.
GRIPPER_LEN = 210.0   # 손목 끝 -> 그리퍼 끝 mm (참고용, 위 계산에 쓴 값)
HOME = (349.6, -186.0, 510.0, 180.0, 0.0, 180.0)   # 대기 위치 (그리퍼 끝 300)

TRAYS = {
    # first = 1번 칸, c4 = 4번 칸, r13 = 13번 칸에서 셀을 잡는 위치
    #   12/17 셀 배치를 바꾸고 다시 티칭 (첫 줄이 테두리에서 한 칸 안쪽, 줄 간격 약 60 mm). Conty 툴 210 값을 툴 0으로 환산
    "yellow": dict(first=(110.62, 313.43, 323.63, 0.08, -179.96, 0.11),
                   c4=(110.70, 434.39, 323.35, 0.12, -179.97, 0.11),
                   r13=(-67.75, 311.59, 323.64, 0.20, 179.95, 0.15)),
    "blue":   dict(first=(102.59, 519.12, 318.76, 0.08, 179.93, 0.11),
                   c4=(102.53, 641.55, 318.37, 0.32, 179.93, 0.11),
                   r13=(-80.82, 520.88, 318.01, 0.34, 179.92, 0.14)),
}
# 칸마다 잡는 위치 미세 조정 mm: (트레이, 칸 번호): (dx, dy). +X = 5번 칸에서 1번 칸 쪽, +Y = 1번 칸에서 2번 칸 쪽
CELL_ADJUST = {}
# 트레이 전체의 잡는 위치 조정 mm (dx, dy), 방향은 위와 같음. 12/17: 닫을 때 팔이 -X(1번 -> 5번 칸 쪽)로 끌려가 4번 관절 힘이
#   노랑 +4.2, 파랑 +2.4 Nm 늘었다 (충돌 감지 약 4.6). 노랑 2번은 손가락 양쪽 틈이 같은 자리가 -2.0 mm였다
#   logs/r1_grip.jsonl에서 down -> closed의 tau_ext 4번째 값이 거의 안 변하면 맞는 값
#   노랑 -1.5에서도 +3.4(4번), +2.2(5번) Nm라 -2.0으로 더 옮김. 파랑 -1.0은 +1.2, -0.1로 충분
PICK_SHIFT = dict(yellow=(-2.0, 0.0), blue=(-1.0, 0.0))
# 트레이 칸에서 티칭 좌표보다 더 내려가서 잡는 깊이 mm (노랑/파랑 공통, 12/17: 0 -> 15, 새 티칭이 셀 위쪽이라 더 깊이 잡음)
#   바꾸면 아래 HOLD_UP으로 카메라·놓는 높이가 같이 따라간다. --pick-down은 잡는 높이만 바꾼다
PICK_DOWN = 15.0
# 12/17 티칭은 전보다 셀을 이만큼 위쪽에서 잡는다 mm (트레이 높이는 그대로). 셀이 그리퍼 아래로 그만큼 더 나오므로
#   카메라 앞 높이와 놓는 높이를 같이 올린다. 잡는 깊이를 바꿔 다시 티칭하면 이 값도 바꾼다
HOLD_UP = dict(yellow=20.0 - PICK_DOWN, blue=12.5 - PICK_DOWN)
PLACE_EXTRA = 3.0   # 새 잡는 깊이로 처음 놓을 때의 여유 mm. 셀이 튀면 1씩 내리고, 바닥에 눌리면 올린다
# 12/21: 툴 축 방향으로 70 mm 내림 (z 570 -> 500, 이동 높이 490과 거의 같게 해서 올라갔다 내려오지 않는다). QR 카메라도 70 mm 내려야 읽힌다
QR_POSE = (322.05, 468.09, 500.00, -0.01, -179.82, 97.45)     # 전: (322.02, 468.31, 570.00). 카메라 앞에서 QR을 보이는 위치 (그리퍼 끝 360. 12/15: 440 -> 360, 그리퍼로 잡으면 라벨이 약 80 mm 높게 보임)
# 셀을 놓는 위치: 색마다 2자리, 4자리가 2 x 2 (12/15 그리퍼로 셀을 잡은 채 티칭, 툴 0으로 환산)
#   홀수 칸(1, 3, 5 ...) 셀 -> Place1, 짝수 칸 셀 -> Place2
#   한 벌 = 노랑 Place1 -> 파랑 Place1 -> 노랑 Place2 -> 파랑 Place2
# 놓을 때 그리퍼 각도 W: 손가락이 옆 셀이 아니라 대각선으로 벌어지게 45도 돌린다 (노랑·파랑 반대 방향)
#   W 180에서 손가락이 X 방향(앞뒤)으로 벌어진다고 본 값. Y 방향(좌우)이면 두 값을 서로 바꾼다
PLACE_W = dict(yellow=-135.0, blue=135.0)
# 놓는 높이 z mm (자리별). 12/16: 4자리 공통 335는 높아서 셀이 튀었다 -> 티칭 높이 + 2 mm로 낮춤
#   티칭 높이: Place1 약 327.5, Place2 약 322.3. 셀이 바닥에 눌리면 올리고, 아직 튀면 1 mm씩 내린다
PLACE1_Z = 329.5
PLACE2_Z = 324.3
# 12/17: Y1·B1·B2를 +Y로 1 mm (Y1 -> B2, B1 -> Y2 쪽). 놓을 때 하우징에 걸리는 것을 현장에서 보고 옮김
PLACES = {
    # 노랑 Place1은 계산값 (파랑P1 + 파랑P2 - 노랑P2). 티칭 값 (558.93, -100.48, 122.79)은
    #   파랑 Place2와 16.4 mm 거리라 셀(지름 18.6)끼리 겹친다. 현장 확인 필요
    # 놓는 자리 X, Y: 12/20 현장에서 다시 맞춘 값 (사람이 준 값 그대로). 높이는 그대로
    "yellow": ((561.30, -104.59, PLACE1_Z + HOLD_UP["yellow"] + PLACE_EXTRA, 180.0, 0.0, PLACE_W["yellow"]),   # Place1
               (535.79, -79.40, PLACE2_Z + HOLD_UP["yellow"] + PLACE_EXTRA, 180.0, 0.0, PLACE_W["yellow"])),   # Place2
    "blue":   ((535.54, -105.50, PLACE1_Z + HOLD_UP["blue"] + PLACE_EXTRA, 180.0, 0.0, PLACE_W["blue"]),     # Place1
               (562.58, -79.00, PLACE2_Z + HOLD_UP["blue"] + PLACE_EXTRA, 180.0, 0.0, PLACE_W["blue"])),     # Place2
}

# 6셀 하우징 (12/21 티칭, X·Y·Z는 사람이 준 값). 놓는 순서 = 적힌 순서
# 12/21 현장 사진대로 노랑2·파랑2 자리를 맞바꿈 (색이 엇갈린다), 노랑1·노랑3은 +Y로 3 mm
#             Y -121      Y -95       Y -69
#   X 561     B 파랑1     C 노랑2     F 파랑3
#   X 534     A 노랑1     D 파랑2     E 노랑3
# W: 4셀과 같이 손가락이 대각선으로 벌어진다. 모서리 4자리는 4셀에서 같은 모서리에 쓰던 각도 그대로 (손가락이 하우징 바깥 쪽).
#   가운데 C, D는 한쪽 손가락이 대각선 옆 칸을 향하므로 아직 비어 있는 칸(C -> E, D -> F) 쪽으로 벌어지게 했다. 순서를 바꾸면 W도 다시 본다
PLACES6 = (
    ("yellow", (534.19, -118.29, 337.5, 180.0, 0.0, 135.0)),     # A
    ("blue", (560.57, -121.08, 337.5, 180.0, 0.0, -135.0)),      # B
    ("yellow", (560.72, -93.87, 337.5, 180.0, 0.0, 135.0)),      # C
    ("blue", (533.97, -94.77, 337.5, 180.0, 0.0, -135.0)),       # D
    ("yellow", (533.76, -66.30, 337.5, 180.0, 0.0, -135.0)),     # E
    ("blue", (560.83, -68.35, 337.5, 180.0, 0.0, 135.0)),        # F
)

ROWS, COLS = 4, 4         # 색마다 4줄 x 4칸 = 16개 (칸 번호: 1~4 첫 줄, 5~8 둘째 줄 ...)
PITCH_COL = 40.0          # 4번/13번 티칭이 하나도 없을 때만: 같은 줄 다음 칸 간격 mm (1 -> 2, 로봇 +Y)
PITCH_ROW = 40.0          # 4번/13번 티칭이 하나도 없을 때만: 다음 줄 간격 mm (1 -> 5, 로봇 -X)

LIFT = 90           # 트레이 칸에서 똑바로 들어 올리는 높이 mm (셀 길이 65 mm보다 크게)
PLACE_LIFT = 90     # 플레이스 위에서 내려가기 시작하는 높이 mm (옆자리에 놓인 셀 위로 지나가도록 셀 길이 65 mm보다 크게)
PUT_BACK_UP = 8     # 못 읽은 셀을 칸에 되돌릴 때 잡았던 높이보다 이만큼 위에서 놓는다 mm (12/17 파랑 3번: 끝까지 내리다 5.8 mm 위에서 충돌 감지)
SLOW_MARGIN = 10    # 놓는 위치 몇 mm 위부터 천천히
# 12/21 속도: 위아래 이동은 대부분 칸·하우징 위 빈 공간이라 빠르게, 셀이 닿는 마지막 구간만 천천히 (전: 90 mm 전부 2~12%)
PICK_APPROACH = 30  # 집기: 이동 속도로 칸의 잡는 높이 이만큼 위까지 내려간 뒤, 남은 거리만 SPEED_PICK_DOWN (티칭 높이보다 PICK_DOWN 15 mm 위)
SENS_AHEAD = 15     # 되돌리기 시작하는 높이 여유 mm (통신 시간 동안 내려가는 만큼)
SENS_AHEAD_V = 28    # 위 여유를 확인한 하강 속도 % (12/21, --speed 0.4). 더 빠르면 여유도 같은 비율로 늘린다
SENS_IN_MOTION = True   # 칸으로 내려가는 중 멈추지 않고 clear_z에서 충돌 감도를 되돌린다. 로봇이 안 받으면 멈춘 뒤 되돌리고 그 뒤로는 나눠서 내려간다
LIFT_SLOW = 70      # 셀을 칸에서 빼는 처음 이만큼만 SPEED_PICK (셀 길이 65 mm), 나머지는 SPEED_CARRY로 이동 높이까지
PLACE_CLEAR = 50    # 셀을 칸에 되돌린 뒤 이만큼만 천천히 올라오고, 그 위는 다음 이동이 (놓은 뒤에는 이동 높이까지 한 번에)
GRIP_OPEN_TIME = 0.5  # 그리퍼 열기를 기다리는 시간 s (놓기·되돌리기·집기 전). 닫기는 GRIP_TIME 그대로
GRIP_TIME = 1.0     # 그리퍼가 닫히거나 열리기를 기다리는 시간 s (12/17: 0.4 -> 1.0, 닫힐 때 충돌 감지가 떠서 밸브로 천천히 닫히게 함. 실제 시간을 보고 줄인다)
RETREAT_LIFT = 90   # HOME으로 가기 전에 위로 똑바로 빠지는 높이 mm (최소. 트레이·플레이스의 셀 위로 지나가게)
# HOME으로 갈 때: HOME 높이보다 낮으면 그 자리에서 HOME 높이까지 똑바로 올라간 뒤 HOME으로
#   (그보다 위(카메라 앞 등)면 바로 HOME). 시작할 때·한 벌 끝·Ctrl+C·에러 모두 같음
TRAVEL_Z = 490      # 트레이·카메라·플레이스 사이를 옮겨 갈 때 높이 mm (그리퍼 끝 280. 12/17: 셀을 위쪽에서 잡아 470 -> 490. 12/15: HOME -> 노랑 1번 대각선 이동 충돌)
                    # 이보다 낮으면 똑바로 올라감 -> 이 높이로 이동 -> 목표 위에서 똑바로 내려감
                    # 더 높이 올라가지는 않는다 (HOME 510·카메라 570에서는 이 높이까지 비스듬히 내려오며 이동)
                    # 셀을 든 채 셀 아랫면 = 이 높이 - 그리퍼 210 - 셀 길이 65 - HOLD_UP 5 = 210 (트레이 칸 위 셀 윗면 약 165)
# HOME에서 떠날 때: 목표 칸 위(TRAVEL_Z)까지 관절 이동 한 번 (직선이 아니라 팔이 베이스를 돌아서 감) -> 똑바로 내려가기
#   12/15에는 HOME -> 노랑 1번 직선 이동이 계속 COLLISION이라, 앞으로 100 mm 빼고 610까지 올린 뒤 관절 이동을 했다.
#   12/21: 관절 이동 + 감도 3이라 두 동작을 뺐다. 컨트롤러 계산으로 가는 길 높이는 490~525 (칸 32개 중 26개는 바로, 6개는 노랑 1번 위 경유)
HOME_EXIT_DX = 0     # 앞으로 빼는 거리 mm (0 = 안 뺌, 전: 100)
HOME_TRAVEL_Z = TRAVEL_Z  # 떠날 때 높이 mm (전: 610)
# 베이스(J1)를 크게 돌리는 이동 (트레이 <-> QR <-> 놓는 자리 <-> HOME 사이 가로 이동, 관절 이동)은 실제 속도를 이 값 이하로.
#   12/21: --speed 0.4에서 셀을 든 채 24%로 돌다 J1 바깥 힘 약 47.5에서 충돌 알람 (6번 모두 J1). 16%에서 약 43, 12%에서 약 36
#   12/21 오후: 이동 높이 위의 가로 이동(travel 전체, HOME 오가기)은 충돌 감도를 COLL_SENS_TRAVEL로 둔하게 하고 TURN_SPEED까지.
#   감도를 못 바꾸면 TURN_SPEED_SENS1(16%)로. 내려가서 셀이 닿는 구간(집기·놓기 마지막)은 COLL_SENS 그대로
TURN_SPEED = 40      # % (배율을 곱한 뒤의 값). r1_qr_plc.py --turn-speed로 바꿈. 다른 이동(올리기·내리기·짧은 이동)은 --speed 그대로
TURN_SPEED_SENS1 = 16  # 감도를 둔하게 못 했을 때 (평소 감도 1에서 24%는 J1 알람, 16%는 약 43)
TURN_ACC = 46        # 그 이동의 가속도 %. r1_qr_plc.py --turn-acc로 바꿈
#   12/21 실측: 15%로는 큰 이동 하나가 8~12초, 그중 대부분이 가속·감속 (24%·가속 30이 30%·가속 15보다 빨랐다). 셀당 60초의 절반
TURN_ACC_SENS1 = 15  # 감도를 둔하게 못 했을 때의 가속도 %
AIR_ACC = 58         # 셀·칸·하우징에 닿지 않는 위아래 이동의 가속도 % (닿는 구간은 common.py ACC 30 그대로)
BLEND = False        # True면 travel의 위로 -> 가로 -> 아래로를 멈추지 않고 이어서 (r1_qr_plc.py --blend). 12/21 실물 미확인
BLEND_MM = 20        # 이어 갈 때 다음 구간으로 넘어가는 남은 거리 mm (모서리를 이만큼까지 깎는다. 이동 높이에서 셀 아래 여유 약 45 mm)
PICK_ACC = 15        # 셀을 칸에서 빼는 동안(LIFT_SLOW)의 가속도 % (12/21: 30으로 했더니 파랑 4번을 빼다 J4 5.8에서 알람. 15에서는 J4 최대 2.4)
#   12/17: HOME -> 트레이, Y1 -> 파랑 1번 공중에서 충돌 감지로 멈춤. Y1 -> 파랑이 1번·6번 관절이 가장 빨리 도는 이동이다
IK_STEPS = 30        # 관절 이동 목표를 구할 때 나누는 조각 수

# 12/16: 구간 이동이 너무 느려서 올림 (전: 50 / 30 / 15 / 5). 실제 속도 = 이 값 x --speed
# 12/21: 단순 이동만 약 15% 올림 (전: FAST 80, TO_PICK 40, CARRY 60). 칸에서 빼기·집기 직전·놓기 직전·QR 회전은 그대로
SPEED_FAST = 92     # 빈 손 이동
# 셀 잡으러 갈 때만 (12/17: 절반으로 낮춤. 전에는 SPEED_FAST 80 / SPEED_PICK 30을 같이 썼다)
SPEED_TO_PICK = 69  # HOME·플레이스 -> 트레이 칸 위
SPEED_PICK_DOWN = 25  # 칸 위에서 셀로 내려가기 (마지막 PICK_APPROACH만. 12/21: 15 -> 25)
SPEED_CARRY = 69    # 셀 들고 이동
SPEED_PICK = 30     # 집기 / 들어 올리기 / 플레이스·트레이 칸으로 내려가기
SPEED_PLACE = 8     # 놓기 직전 SLOW_MARGIN 구간

# 툴: 12/15 흡착컵 -> 공압 그리퍼 (R2와 같은 배선: DO1 닫기, DO0 열기)
#   흡착으로 되돌리려면 TOOL = dict(tool="vacuum", vac_do=2, blow_do=None, blow_time=0.2, vac_di=None)
TOOL = dict(tool="gripper", do_close=1, do_open=0)
TOOL_Z = 0.0         # 위 좌표의 기준인 Conty 툴(TCP) z mm. 로봇 설정이 다르면 높이가 그만큼 틀어져서 움직이기 전에 맞춘다 (check_robot)
#   툴 무게는 코드가 건드리지 않는 로봇 설정이다: 12/17에 0.38 -> 1.2 kg (무게중심 0, 0, 100). 가벼우면 그리퍼가 닫힐 때 충돌 알람이 뜬다

# 충돌 감도 (Conty 단계, 1 = 가장 민감). 12/18: 노랑은 그리퍼가 닫힐 때 4번 관절 힘이 3~4.5 Nm 쌓이고
#   알람 기준은 4.6이라, 들어 올리기 시작할 때 자주 걸렸다 (노랑 12번). 셀을 물고 칸에서 빠지는 동안만 둔감하게.
COLL_SENS = 1        # 평소 (Conty 설정). 시작할 때 이 값이 아니면 맞춘다 (들다가 프로그램이 죽어 둔감한 채로 남은 경우)
COLL_SENS_TRAVEL = 3  # 이동 높이 위 가로 이동 동안 (travel, HOME 오가기). 끝나면 COLL_SENS. 0이면 안 바꿈
COLL_SENS_LIFT = 3   # 셀을 물고 트레이 칸에서 LIFT mm 빠지는 동안만. 빠지면 바로 COLL_SENS로


def make_robot(ip):
    """R1 Indy7 연결 (TOOL 설정으로). r1_qr_plc.py, r1_pick_place.py도 이걸 쓴다"""
    print(f"로봇 {ip} 연결 ({TOOL['tool']})")
    robot = Indy7(ip, **TOOL)
    check_robot(robot)
    return robot


def check_robot(robot):
    """움직이기 전에: 로봇이 대기 상태인지 보고, Conty 툴이 TOOL_Z가 아니면 맞춘다.
    12/17: 로봇 설정이 0 <-> 210으로 자꾸 바뀌어서, 멈추는 대신 프로그램이 맞춘다. 다시 읽어서 안 바뀌었으면 멈춘다"""
    d = robot.indy.get_robot_data()
    st = int(d["op_state"])
    if st != robot.OP_IDLE:
        raise SystemExit(f"로봇이 대기 상태가 아님: {st} {robot.OP_NAMES.get(st, '')} - Conty에서 확인")
    want = (0.0, 0.0, TOOL_Z, 0.0, 0.0, 0.0)

    def wrong(tool):
        return any(abs(a - b) > 1 for a, b in zip(tool, want))

    if wrong(d["tool_frame"]):
        print(f"  Conty 툴 z {d['tool_frame'][2]:g} -> {TOOL_Z:g}으로 맞춤 (로봇 설정이 바뀜)")
        robot.indy.set_tool_frame(list(want))
        end = time.time() + 3
        while True:
            time.sleep(0.3)
            d = robot.indy.get_robot_data()       # 지금 위치(p)도 새 툴 기준으로 다시 읽는다
            if not wrong(d["tool_frame"]):
                time.sleep(0.5)                   # 위치 값까지 새 툴로 바뀐 뒤에 움직이게
                d = robot.indy.get_robot_data()
                break
            if time.time() > end:
                raise SystemExit(f"Conty 툴을 {TOOL_Z:g}으로 맞추지 못함 (지금 {[round(v, 1) for v in d['tool_frame']]}) - "
                                 "그대로 움직이면 부딪힙니다. Conty에서 툴을 맞춘 뒤 다시 실행하세요")
    print(f"  툴 z {TOOL_Z:g} 확인, 지금 위치 {fmt(d['p'])}")
    lv = coll_sens(robot)
    if lv != COLL_SENS:
        print(f"  충돌 감도 {lv} -> {COLL_SENS}으로 맞춤 (평소 값)")
        set_coll_sens(robot, COLL_SENS)
    print(f"  충돌 감도 {COLL_SENS} 확인 (트레이에서 셀을 들 때만 {COLL_SENS_LIFT})")


def coll_sens(robot):
    """로봇의 충돌 감도 단계. 가짜 로봇이면 None"""
    indy = getattr(robot, "indy", None)
    return None if indy is None else int(indy.get_coll_sens_level()["level"])


def set_coll_sens(robot, level):
    """충돌 감도를 바꾸고 다시 읽어 확인한다. 안 바뀌면 StationError(9)"""
    indy = getattr(robot, "indy", None)
    if indy is None:
        return
    indy.set_coll_sens_level(level)
    now = coll_sens(robot)
    if now != level:
        raise StationError(9, f"충돌 감도를 {level}로 바꾸지 못함 (지금 {now}) - Conty에서 확인")

QR_WAIT = 0.3       # QR 위치 도착 후 읽기 시작하기 전에 멈춰 있는 시간 s (12/16: 3 -> 0.3, 병목)
QR_TIMEOUT = 1.0    # 멈춘 채 QR을 읽어 보는 시간 s (12/16: 1초에 약 8번 읽음). 못 읽으면 아래 회전으로. None = 돌리지 않고 읽힐 때까지 계속
QR_SPIN_DEG = 90    # 못 읽으면 6번 축만 제자리에서 이만큼까지 돌리며 읽는다 (deg, 0 = 안 돌림)
#   6번 축 약 -23 -> +67도 (12/16 컨트롤러 역기구학으로 확인). - 방향으로 돈 채로는 파랑 플레이스까지 관절이 이어지지 않아, 읽은 뒤 처음 각도로 돌아온다
QR_SPIN_BACK = 60    # 그래도 못 읽으면 반대로 (처음 자세에서 - 방향으로) 이만큼까지 돌리며 읽는다 (deg, 0 = 안 함)
                     #   12/17 파랑 3번: QR이 처음에 왼쪽으로 조금 돌아가 있어 + 방향으로는 더 멀어졌다
QR_SPIN_SPEED = 30  # 회전 속도 %, --speed 배율을 곱하지 않는다 (너무 빠르면 QR이 흐려진다)
QR_SPIN_LIMIT = 60  # 회전이 이 시간 안에 안 끝나면 멈추고 못 읽은 것으로 s
QR_DROP = 2         # 읽기 시작할 때 버리는 화면 수 (앞 셀의 옛 화면. 1장에 약 0.12초)
QR_NOTICE = 5.0     # 못 읽는 동안 몇 초마다 화면에 알릴지
QR_SETTLE = 0.3     # (r1_pick_place.py에서 씀) 카메라 앞 도착 후 기다리는 시간 s

# 카메라 (RealSense D435 RGB, qr/README.md: 약 23 cm에서 1080p 기준 6 px/mm, 1.5 cm 라벨 모듈 약 3.6 px)
# QR 카메라의 USB 장치 경로 일부. 이 PC에는 비전1 카메라(같은 D435)도 꽂혀 있고 번호는 바뀔 수 있어서 번호로 고르지 않는다.
#   USB 포트를 옮기면 바뀐다: python msmf_devices.py 로 목록을 보고 고친다 (mi_03 = 컬러(RGB), mi_00 = 깊이라 못 씀)
QR_CAMERA = r"usb#vid_8086&pid_0b07&mi_03#6&5149c33&0&0003"   # 12/20 포트 옮김 (12/19 6&14713725, 12/16~12/19 오전 6&d94720d. 비전1은 지금 6&d94720d)
#   12/20: 6&14713725는 비전1 카메라와 같은 USB 허브라 1080p를 요청해도 1280x720 (초당 4.5장)만 나왔고,
#   그 뒤 파랑 QR 실패가 늘었다. 지금 포트는 1920x1080 초당 약 27장 (비전1 프로그램을 켠 채로도 같음, 12/20)
# 여는 방식. 12/19: DirectShow("dshow")로 1280x720을 받으면 검은 화면(밝기 0, 초당 1장)이 나오거나 열리지 않았다.
#   같은 카메라를 Media Foundation("msmf", V1과 같은 방식)으로 열면 정상 (1280x720, 초당 약 5장). 원인은 확인 전
#   (V1 카메라와 같은 USB 허브라 대역 부족으로 추정). --camera-backend dshow 로 예전 방식
QR_BACKEND = "msmf"
CAM_W, CAM_H = 1920, 1080   # 640x480이면 모듈이 1 px대라 읽히지 않는다. USB 2.1에서 1080p는 약 6 fps
QR_ROI = (0.25, 0.20, 0.80, 0.95)   # 확대해서 다시 읽을 영역 (화면 비율 x0, y0, x1, y1). 셀이 걸리는 자리
QR_ZOOM = 2.5               # 그 영역을 몇 배로 키워서 읽을지 (크롬 스캐너 scan.html과 같은 값)
# 흐린 라벨 보정: (확대 배수, 흐림 반경 px, 세기, 먼저 잡음 줄이기). 앞에서부터 읽힐 때까지 시도
#   12/16: 12/15 실패 사진 17장(QR이 정면인데 못 읽음)에서 보정 없이 0장, 이 셋으로 9장
QR_SHARPEN = ((1.5, 2, 5, True), (1.5, 2, 5, False), (3, 2, 5, True))
QR_SAVE_FAIL = True         # 못 읽는 동안 QR_NOTICE초마다 화면을 logs/qr_fail_*.jpg로 저장 (원인 확인용)

HERE = Path(__file__).resolve().parent
LOG_FILE = HERE / "logs" / "r1_qr.jsonl"


# ======================================================== 트레이 칸 좌표
def _own_steps(tray):
    """그 트레이의 4번/13번 티칭으로 (다음 칸 dx, dy, dz), (다음 줄 dx, dy, dz). 없으면 None"""
    t = TRAYS[tray]
    if not (t.get("c4") and t.get("r13")):
        return None
    f, c4, r13 = t["first"][:3], t["c4"][:3], t["r13"][:3]
    col = tuple((b - a) / (COLS - 1) for a, b in zip(f, c4))     # 1번 -> 4번 = 3칸
    row = tuple((b - a) / (ROWS - 1) for a, b in zip(f, r13))    # 1번 -> 13번 = 3줄
    return col, row


def tray_steps(tray):
    """(다음 칸 dx, dy, dz), (다음 줄 dx, dy, dz), 출처 설명"""
    own = _own_steps(tray)
    if own:
        return own[0], own[1], "티칭 4번·13번"
    for other in TRAYS:
        o = _own_steps(other)
        if o:    # 같은 트레이 종류: x, y 간격만 빌리고 높이는 1번 칸 그대로
            return (o[0][0], o[0][1], 0.0), (o[1][0], o[1][1], 0.0), f"{other} 간격 빌림"
    return (0.0, PITCH_COL, 0.0), (-PITCH_ROW, 0.0, 0.0), "PITCH 어림값"


def cell_pose(tray, idx):
    col, row, _ = tray_steps(tray)
    r, c = divmod(idx - 1, COLS)
    x, y, z, u, v, w = TRAYS[tray]["first"]
    x, y, *rest = (x + c * col[0] + r * row[0],
            y + c * col[1] + r * row[1],
            z + c * col[2] + r * row[2] - PICK_DOWN, u, v, w)
    dx, dy = CELL_ADJUST.get((tray, idx), (0.0, 0.0))
    sx, sy = PICK_SHIFT[tray]
    return (x + dx + sx, y + dy + sy, *rest)


def print_tray_info():
    for tray in TRAYS:
        col, row, src = tray_steps(tray)
        print(f"{tray} 칸 간격 ({src}): 다음 칸 ({col[0]:+.1f}, {col[1]:+.1f}, {col[2]:+.1f}), "
              f"다음 줄 ({row[0]:+.1f}, {row[1]:+.1f}, {row[2]:+.1f}) mm")


def place_pose(tray, idx):
    """트레이 idx번 칸 셀을 놓을 자리: 홀수 칸 -> Place1, 짝수 칸 -> Place2"""
    return PLACES[tray][(idx - 1) % 2]


def flip_w(pose):
    """툴만 180도 돌린 자세 (셀 반대쪽 라벨을 카메라에 보인다)"""
    x, y, z, u, v, w = pose
    w = w + 180 if w < 0 else w - 180
    return (x, y, z, u, v, w)


# ======================================================== QR 판독
def find_qr_camera(backend):
    """QR_CAMERA 장치 경로로 카메라 번호를 찾는다 (backend마다 번호 순서가 다르다). 없으면 None과 지금 목록"""
    if backend == "msmf":
        from msmf_devices import list_msmf_devices
        devs = list_msmf_devices()
        for d in devs:
            if QR_CAMERA.lower() in d["device_path"].lower():
                return d["index"], []
        return None, [f'{d["index"]} {d["name"]} {d["device_path"]}' for d in devs]
    from dshow_cameras import find_camera, list_cameras
    return find_camera(QR_CAMERA), list_cameras()


class Camera:
    def __init__(self, index=None, backend=QR_BACKEND):
        """index = None이면 QR_CAMERA 장치를 찾아서 연다. 없으면 다른 카메라로 넘어가지 않고 멈춘다"""
        import cv2
        import zxingcpp
        if index is None:
            index, others = find_qr_camera(backend)
            if index is None:
                raise SystemExit("QR 카메라가 연결되어 있지 않습니다. USB를 확인하세요.\n"
                                 "다른 USB 포트로 옮겼다면 r1_qr.py의 QR_CAMERA를 고치세요. 지금 있는 카메라:\n  "
                                 + "\n  ".join(others))
        self.cv2, self.zx = cv2, zxingcpp
        api = cv2.CAP_MSMF if backend == "msmf" else cv2.CAP_DSHOW
        self.cap = cv2.VideoCapture(index, api)
        if not self.cap.isOpened():
            raise SystemExit(f"카메라 {index}번({backend})을 열 수 없습니다 (다른 프로그램이 쓰는지, 크롬 QR 스캐너 탭은 닫기)")
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAM_W)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAM_H)
        ok, frame = self.cap.read()
        if not ok:
            raise SystemExit(f"카메라 {index}번에서 영상이 안 나옵니다 (크롬 QR 스캐너 탭 등 다른 프로그램이 쓰는지 확인)")
        print(f"카메라 {index}번({backend}): {frame.shape[1]}x{frame.shape[0]}")
        if float(frame.mean()) < 1:
            print("  주의: 첫 화면이 완전히 검다. QR을 못 읽으면 USB를 다시 꽂거나 --camera-backend를 바꿔 본다")

    def decode(self, gray):
        """화면 전체에서 한 번, 못 읽으면 QR_ROI 영역을 선명하게 보정해서(QR_SHARPEN), 그래도 안 되면 QR_ZOOM배로 키워서"""
        cv2, zx = self.cv2, self.zx
        for r in zx.read_barcodes(gray, formats=zx.BarcodeFormat.QRCode):
            if r.text:
                return r.text.strip()
        h, w = gray.shape
        x0, y0, x1, y1 = QR_ROI
        roi = gray[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
        for zoom, radius, amount, smooth in QR_SHARPEN:
            a = cv2.resize(roi, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_LINEAR)
            if smooth:
                a = cv2.GaussianBlur(a, (0, 0), 0.6 * zoom)
            a = cv2.addWeighted(a, 1 + amount, cv2.GaussianBlur(a, (0, 0), radius * zoom), -amount, 0)
            for r in zx.read_barcodes(a, formats=zx.BarcodeFormat.QRCode):
                if r.text:
                    return r.text.strip()
        big = cv2.resize(roi, None, fx=QR_ZOOM, fy=QR_ZOOM, interpolation=cv2.INTER_CUBIC)
        for binarizer in (zx.Binarizer.LocalAverage, zx.Binarizer.GlobalHistogram):
            for r in zx.read_barcodes(big, formats=zx.BarcodeFormat.QRCode, binarizer=binarizer):
                if r.text:
                    return r.text.strip()
        return None

    def read(self, timeout=QR_TIMEOUT, keep_on=None):
        """timeout 동안 프레임을 읽어 QR 문자열을 돌려준다. 못 읽으면 None
        timeout=None 이면 읽힐 때까지 계속 (QR_NOTICE초마다 아직 못 읽었다고 출력)
        keep_on = 프레임마다 부르는 함수. False를 돌려주면 (로봇 회전이 끝나면) 그만 읽는다"""
        # 쉬었다 읽으면 첫 장은 쉬기 전의 옛 화면이다 (DirectShow는 grab()만으로 버려지지 않음). 읽어서 버린다.
        #   12/16: 안 버려서 파랑 1번이 0.03초 만에 앞 셀(노랑 1번)의 QR로 기록됐다
        for _ in range(QR_DROP):
            self.cap.read()
        start = time.time()
        notice = start + QR_NOTICE
        frame = None
        while (timeout is None or time.time() < start + timeout) and (keep_on is None or keep_on()):
            if time.time() >= notice:
                print(f"  QR 아직 못 읽음 ({time.time() - start:.0f}초) - 계속 읽는 중 (Ctrl+C = 중지)")
                notice += QR_NOTICE
                if QR_SAVE_FAIL and frame is not None:
                    save_frame(self.cv2, frame, "qr_fail")
            self.cap.grab()                    # 버퍼에 남은 옛 프레임 버리기
            ok, frame = self.cap.read()
            if not ok:
                continue
            code = self.decode(self.cv2.cvtColor(frame, self.cv2.COLOR_BGR2GRAY))
            if code:
                return code
        if timeout is not None and QR_SAVE_FAIL and frame is not None:
            save_frame(self.cv2, frame, "qr_fail")     # 시간 안에 못 읽은 마지막 화면 (원인 확인용)
        return None

    def close(self):
        self.cap.release()


def save_frame(cv2, frame, name):
    """화면 저장은 덧붙인 기능: 실패해도 출력만 하고 로봇 동작은 그대로"""
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        f = LOG_FILE.parent / f"{name}_{datetime.now():%m%d_%H%M%S}.jpg"
        print(f"  화면 저장: {f}" if cv2.imwrite(str(f), frame) else f"  화면 저장 실패: {f}")
    except Exception as e:
        print(f"  화면 저장 실패: {e}")


class FakeCamera:
    """카메라 없이 시험: 정해진 ID를 돌려준다"""

    def __init__(self):
        self.n = 0

    def read(self, timeout=QR_TIMEOUT, keep_on=None):
        self.n += 1
        return f"FAKE-{self.n:04d}"

    def close(self):
        pass


# ======================================================== 동작
class R1QR:
    def __init__(self, robot, camera, speed_scale=1.0, wait_after_place=True):
        self.robot, self.cam = robot, camera
        self.scale = speed_scale
        self.wait_after_place = wait_after_place
        self.holding_cell = False
        self.dry = False        # 더미 런 (r1_manual.do_dry): 그리퍼를 닫지 않고 닫히는 시간만 기다린다. 이동은 똑같다
        self.sens_in_motion = SENS_IN_MOTION
        self.clear_z = None     # 집으러 내려갈 때 이 높이(칸의 셀들보다 위)까지는 충돌 감도 COLL_SENS_TRAVEL (pick이 정한다)
        self.scan_s = None      # 마지막 QR 판독에 걸린 시간 s (QR_WAIT 대기는 빼고. QR_TIMEOUT을 정할 때 쓴다)
        self.hold_up = 0.0      # 지금 잡은 셀의 HOLD_UP mm
        self.spin_deg = 0.0     # 마지막 판독에서 6번 축을 돌린 각도 deg

    def sp(self, s):
        return max(1, min(100, round(s * self.scale)))

    def turn_sp(self, speed):
        """가로 이동 속도: 감도를 둔하게 한 동안은 (셀을 들었든 아니든) --speed(x 100%)를 TURN_SPEED까지, 아니면 TURN_SPEED_SENS1까지"""
        if getattr(self, "_travel_n", 0) and self._travel_ok:
            return min(self.sp(100), TURN_SPEED)
        return min(self.sp(speed), TURN_SPEED_SENS1)

    def turn_acc(self):
        return TURN_ACC if getattr(self, "_travel_n", 0) and self._travel_ok else TURN_ACC_SENS1

    @contextlib.contextmanager
    def travel_sens(self):
        """이동 높이 위의 가로 이동 동안만 충돌 감도 COLL_SENS_TRAVEL (겹쳐 불러도 한 번만 바꾸고 한 번만 되돌린다).
        바꾸지 못하면 평소 감도로 TURN_SPEED_SENS1까지만. 되돌리지 못하면 멈춘다 (둔감한 채로 셀을 내려놓지 않게)"""
        self._travel_n = getattr(self, "_travel_n", 0) + 1
        first = self._travel_n == 1
        if first:
            self._travel_ok = False
            if COLL_SENS_TRAVEL and getattr(self.robot, "indy", None) is not None:
                try:
                    set_coll_sens(self.robot, COLL_SENS_TRAVEL)
                    self._travel_ok = True
                except Exception as e:  # noqa: BLE001
                    print(f"  충돌 감도를 바꾸지 못함, 가로 이동은 {TURN_SPEED_SENS1}%까지: {e}")
            elif getattr(self.robot, "indy", None) is None:
                self._travel_ok = True                # 가짜 로봇: 속도만 흉내
        failed = False
        try:
            yield
        except BaseException:
            failed = True
            raise
        finally:
            self._travel_n -= 1
            if first and COLL_SENS_TRAVEL and getattr(self.robot, "indy", None) is not None and self._travel_ok:
                try:
                    set_coll_sens(self.robot, COLL_SENS)  # 실패하면 StationError(9): 멈춘다
                except Exception as e:  # noqa: BLE001
                    if not failed:
                        raise
                    print(f"  충돌 감도를 {COLL_SENS}로 되돌리지 못함 (다시 시작할 때 맞춘다): {e}")  # 원래 에러를 가리지 않게
            if first:
                self._travel_ok = False

    def descend(self, pose, speed):
        """이동 높이에서 목표 위로 똑바로 내려가기: 그 전에 충돌 감도를 평소(COLL_SENS)로 되돌린다 (내려가는 구간은 가장 민감하게).
        집으러 갈 때만(clear_z) 셀들 위 빈 공간은 감도 COLL_SENS_TRAVEL인 채로 clear_z까지 내려가고, 거기서 멈추지 않고 되돌린다"""
        if getattr(self, "_travel_n", 0) and self._travel_ok:
            cur = self.robot.pose()
            if (self.clear_z is not None and cur is not None and cur[2] - 1 > self.clear_z > pose[2] + 1
                    and COLL_SENS_TRAVEL and getattr(self.robot, "indy", None) is not None):
                if self.sens_in_motion:
                    self.move_l(pose, speed, sens_z=self.clear_z)    # 한 번에. 감도는 가는 중에 되돌린다 (못 되돌리면 안에서 멈춘다)
                    self._travel_ok = False
                    return
                self.move_l((pose[0], pose[1], self.clear_z, *pose[3:]), speed)
            if COLL_SENS_TRAVEL and getattr(self.robot, "indy", None) is not None:
                set_coll_sens(self.robot, COLL_SENS)  # 실패하면 StationError(9): 둔감한 채로 내려가지 않는다
            self._travel_ok = False
        self.move_l(pose, speed)                      # 가속도는 ACC 그대로 (12/21: 칸으로 내려가다 J5 알람 1번)

    def move_j(self, pose, speed):
        """가로로 크게 움직이는 이동 (travel의 이동 높이 구간, HOME): 베이스가 크게 돌아서 turn_sp·TURN_ACC로 묶는다"""
        acc = getattr(self.robot, "ACC", None)        # 가짜 로봇에는 없음
        if acc is not None:
            self.robot.ACC = self.turn_acc()
        try:
            self.robot.move_j(pose, self.turn_sp(speed))
        finally:
            if acc is not None:
                self.robot.ACC = acc

    def move_l(self, pose, speed, air=False, acc_to=None, sens_z=None):
        """air=True: 아무것에도 닿지 않는 위아래 이동 (가속도 AIR_ACC). acc_to: 이 이동만의 가속도 %.
        sens_z: 내려가다 이 높이에 오면 멈추지 않고 충돌 감도를 COLL_SENS로 되돌린다"""
        acc = getattr(self.robot, "ACC", None)        # 가짜 로봇에는 없음
        if acc is not None:
            self.robot.ACC = acc_to or (max(acc, AIR_ACC) if air else acc)
        try:
            if sens_z is not None:
                self._down_with_sens(pose, self.sp(speed), sens_z)
            else:
                self.robot.move_l(pose, self.sp(speed))
        finally:
            if acc is not None:
                self.robot.ACC = acc

    def _down_with_sens(self, pose, v, sens_z):
        """pose까지 한 번에 내려가며, sens_z보다 SENS_AHEAD mm 위에서 충돌 감도를 COLL_SENS로. sens_z를 지나도록 못 되돌리면 멈춘다"""
        indy = self.robot.indy
        ahead = SENS_AHEAD * max(1, v / SENS_AHEAD_V)
        indy.movel(ttarget=list(pose), vel_ratio=v, acc_ratio=self.robot.ACC)
        t0, done = time.monotonic(), False
        while time.monotonic() - t0 < 30:
            if indy.get_control_data()["p"][2] <= sens_z + ahead:
                try:
                    set_coll_sens(self.robot, COLL_SENS)
                    done = True
                except Exception as e:  # noqa: BLE001 - 움직이는 중에는 안 받는 경우
                    print(f"  가는 중에 충돌 감도를 못 바꿈 -> 멈춘 뒤 되돌림, 다음부터 나눠서 내려감: {e}")
                    self.sens_in_motion = False
                break
            if not self.robot.ok():
                break                                 # 아래 _wait가 상태를 붙여 StationError로 올린다
            m = indy.get_motion_data()
            if time.monotonic() - t0 > 1.0 and not m["is_in_motion"]:
                break
            time.sleep(0.01)
        if not done and self.robot.ok():
            self.robot.stop()
            end = time.monotonic() + 3
            while indy.get_motion_data()["is_in_motion"] and time.monotonic() < end:
                time.sleep(0.02)
            set_coll_sens(self.robot, COLL_SENS)      # 멈춘 채로도 안 되면 StationError(9)
            indy.movel(ttarget=list(pose), vel_ratio=v, acc_ratio=self.robot.ACC)
        self.robot._wait()

    def travel(self, pose, speed):
        """pose로 가되 TRAVEL_Z 아래에서는 비스듬히 움직이지 않는다: (낮으면) 똑바로 올라감 -> TRAVEL_Z로 이동 -> 똑바로 내려감
        (IndyDCP3 move_j도 실제로는 직선 이동이라, 바로 가면 트레이·셀·지그에 부딪힌다). 전체를 travel_sens() 안에서"""
        with self.travel_sens():
            self._travel(pose, speed)

    def _travel(self, pose, speed):
        cur = self.robot.pose()
        if cur is None:
            self.move_j(pose, speed)
            return
        at_home = abs(cur[0] - HOME[0]) < 30 and abs(cur[1] - HOME[1]) < 30
        if at_home:
            self.leave_home(pose, speed)
            return
        h = TRAVEL_Z
        if BLEND and getattr(self.robot, "indy", None) is not None and pose[2] < h:
            moves = []
            if cur[2] < h - 1:
                moves.append(((cur[0], cur[1], h, *cur[3:]), self.sp(SPEED_FAST), max(self.robot.ACC, AIR_ACC)))
            moves.append(((pose[0], pose[1], h, *pose[3:]), self.turn_sp(speed), self.turn_acc()))
            if len(moves) > 1:
                self.blend(moves)                                       # 위로 -> 가로를 멈추지 않고 (감도 COLL_SENS_TRAVEL)
            else:
                self.move_j(moves[0][0], speed)
            self.descend(pose, speed)                                   # 내려가기는 따로, 평소 감도로
            return
        if cur[2] < h - 1:
            self.move_l((cur[0], cur[1], h, *cur[3:]), SPEED_FAST, air=True)   # 지금 자리에서 똑바로 위로 (놓고 PLACE_CLEAR만큼 빠진 뒤)
        if pose[2] >= h:
            self.move_j(pose, speed)                                    # 목표가 이동 높이보다 위(카메라 등): 바로
            return
        self.move_j((pose[0], pose[1], h, *pose[3:]), speed)           # 이동 높이로 목표 위까지
        self.descend(pose, speed)                                       # 목표 위에서 똑바로 아래로 (평소 감도)

    def blend(self, moves):
        """위로 -> 가로처럼 빈 공간의 이동 [(pose, 속도 %, 가속 %)]을 멈추지 않고 이어서: 앞 구간 목표까지 BLEND_MM 남으면 다음 구간으로 덮어쓴다 (OVERRIDE)"""
        from neuromeka.enums import BlendingType
        indy = self.robot.indy
        for k, (pose, v, a) in enumerate(moves):
            print(f"    [로봇] 이어서 이동 -> {fmt(pose)}  속도 {v}%")
            indy.movel(ttarget=list(pose), vel_ratio=v, acc_ratio=a,
                       blending_type=BlendingType.OVERRIDE if k else BlendingType.NONE)
            if k == len(moves) - 1:
                break
            t0 = time.time()
            while time.time() - t0 < 60:
                if not self.robot.ok():
                    st = int(indy.get_robot_data()["op_state"])
                    raise StationError(9, f"로봇 상태 {st} {self.robot.OP_NAMES.get(st, '')} - Conty에서 확인 후 복구")
                p = indy.get_control_data()["p"]
                if sum((p[j] - pose[j]) ** 2 for j in range(3)) ** 0.5 < BLEND_MM:
                    break
                if time.time() - t0 > 0.5 and not indy.get_motion_data()["is_in_motion"]:
                    break
                time.sleep(0.01)
        self.robot._wait()

    def leave_home(self, pose, speed):
        """HOME에서 출발: 목표 위 이동 높이까지 관절 이동 한 번 -> 똑바로 내려가기 (HOME_EXIT_DX·HOME_TRAVEL_Z를 키우면 전처럼 빼고 올린 뒤)"""
        cur = self.robot.pose()
        x, y, z = cur[0] + HOME_EXIT_DX, cur[1], cur[2]
        if HOME_EXIT_DX:
            print(f"  HOME에서 앞으로 {HOME_EXIT_DX:g} mm 빼기")
            self.move_l((x, y, z, *cur[3:]), speed)
        h = max(HOME_TRAVEL_Z, pose[2])
        if z < h - 1:
            self.move_l((x, y, h, *cur[3:]), speed)
        try:
            self.joint_move((pose[0], pose[1], h, *pose[3:]), speed)   # 역기구학을 다 푼 뒤에만 움직인다
        except StationError as e:
            if "역기구학" not in str(e):
                raise
            # 12/19: 켠 뒤 첫 셀이 노랑 13번, 파랑 4·8·12·16번이면 여기서 바로 못 감 (계산 결과와 실제 에러 같음).
            # 노랑 1번 위(이 높이)를 거쳐 평소 이동(TRAVEL_Z)으로 간다. 이 5칸 모두 이 길은 계산상 풀린다
            via = cell_pose("yellow", 1)
            print(f"  바로 못 감 -> 노랑 1번 위를 거쳐 감")
            self.joint_move((via[0], via[1], h, *via[3:]), speed)
            self.travel(pose, speed)
            return
        if h - pose[2] > 1:
            self.descend(pose, speed)

    def joint_move(self, pose, speed):
        """작업 좌표 목표로 관절 보간 이동 (로봇 컨트롤러 역기구학 -> movej).
        직선 이동은 베이스 근처를 가로지를 때 관절이 빨리 돌아 충돌 감지가 걸린다"""
        indy = getattr(self.robot, "indy", None)
        if indy is None:                      # 가짜 로봇
            print("    (관절 이동)")
            self.move_j(pose, speed)
            return
        # 컨트롤러 역기구학은 시작 관절값 가까이에서만 풀려서(멀면 'Calculate IK Failed'),
        # 지금 위치 -> 목표를 IK_STEPS 조각으로 나눠 앞 조각의 답을 다음 조각의 시작값으로 쓴다
        d = indy.get_control_data()
        q, p0 = list(d["q"]), list(d["p"])
        for k in range(1, IK_STEPS + 1):
            pt = [p0[j] + (pose[j] - p0[j]) * k / IK_STEPS for j in range(3)] + list(pose[3:])
            r = indy.inverse_kin(pt, q)
            if not r.get("jpos"):
                raise StationError(9, f"역기구학 실패 {fmt(pose)} ({k}/{IK_STEPS} 조각): {r.get('response')}")
            q = list(r["jpos"])
        print(f"    [로봇] 관절 이동 -> {fmt(pose)}  관절 {[round(a, 1) for a in q]}  속도 {self.turn_sp(speed)}%")
        indy.movej(jtarget=list(q), vel_ratio=self.turn_sp(speed), acc_ratio=self.turn_acc())
        self.robot._wait()

    def grip(self, on):
        if on and self.dry:
            time.sleep(GRIP_TIME)
            return
        self.robot.grip(on)
        time.sleep(GRIP_TIME if on else GRIP_OPEN_TIME)
        self.holding_cell = on

    def check_tool(self):
        """움직이는 중간에도 Conty 툴이 TOOL_Z 그대로인지 본다. 12/17: 프로그램이 켜져 있는 동안 0 -> 210으로 바뀐 적이 있다"""
        indy = getattr(self.robot, "indy", None)
        if indy is None:                      # 가짜 로봇
            return
        tool = indy.get_robot_data()["tool_frame"]
        if any(abs(a - b) > 1 for a, b in zip(tool, (0, 0, TOOL_Z, 0, 0, 0))):
            raise StationError(9, f"Conty 툴이 {[round(v, 1) for v in tool]}로 바뀜 (z {TOOL_Z:g}이어야 함) - "
                                  "움직이지 않습니다. Conty에서 툴을 맞춘 뒤 다시 실행하세요")

    def pick(self, tray, idx):
        self.check_tool()
        p = cell_pose(tray, idx)
        self.hold_up = HOLD_UP[tray]
        print(f"  {tray} {idx}번 칸 집기 {fmt(p)}")
        self.grip(False)
        at = "to_pick"
        try:
            # 12/21: 파랑 4번으로 내려가다 공중에서 J5 알람 -> 잡는 높이 + LIFT(옆 셀에 안 닿는 높이)까지는 감도 3 (사용자 결정)
            self.clear_z = p[2] + LIFT
            try:
                self.travel(up(p, PICK_APPROACH), SPEED_TO_PICK)
            finally:
                self.clear_z = None
            # 12/21: 전에는 up(p, LIFT)까지만, 남은 90 mm를 SPEED_PICK_DOWN
            self.move_l(p, SPEED_PICK_DOWN)
            at = "down"
            self.grip_log(tray, idx, at)
            self.grip(True)
            at = "closed"
            self.grip_log(tray, idx, at)
            # 칸에서 똑바로 빼면서 이동 높이(TRAVEL_Z)까지 한 번에 (이 동안만 충돌 감도 둔감).
            #   12/20: LIFT만큼 올린 뒤 멈췄다가 travel()이 다시 TRAVEL_Z까지 올려 중간에 한 번 섰다
            self.lift_out(up(p, max(LIFT, TRAVEL_Z - p[2])), p)
            at = "lifted"
            self.grip_log(tray, idx, at)
        except StationError as e:
            self.grip_log(tray, idx, f"error after {at}", str(e))
            raise
        if not self.dry and self.robot.holding() is False:
            self.grip(False)
            raise StationError(1, f"{tray} {idx}번 셀 잡기 실패")
        return p

    def lift_out(self, target, start=None):
        """셀을 문 채 트레이 칸에서 빠지기: 이 이동 동안만 충돌 감도 COLL_SENS_LIFT, 끝나면(에러여도) COLL_SENS.
        둔감하게 못 바꾸면 그대로(평소 감도로) 올린다. 되돌리지 못하면 멈춘다 (둔감한 채로 계속 돌지 않게)"""
        lowered = False
        try:
            set_coll_sens(self.robot, COLL_SENS_LIFT)
            lowered = True
        except Exception as e:  # noqa: BLE001
            print(f"  충돌 감도를 낮추지 못함, 평소 감도로 올림: {e}")
        moved = False
        try:
            if start is not None and target[2] - start[2] > LIFT_SLOW + 1:
                self.move_l(up(start, LIFT_SLOW), SPEED_PICK, acc_to=PICK_ACC)   # 셀이 칸에서 다 빠질 때까지만 천천히
                self.move_l(target, SPEED_FAST, air=True)       # 그 위는 빈 공간: 빠르게 이동 높이까지
            else:
                self.move_l(target, SPEED_PICK, acc_to=PICK_ACC)
            moved = True
        finally:
            if lowered:
                try:
                    set_coll_sens(self.robot, COLL_SENS)
                except Exception as e:  # noqa: BLE001
                    msg = f"충돌 감도를 {COLL_SENS}로 되돌리지 못함 - Conty에서 확인 (다시 켜면 check_robot이 맞춤): {e}"
                    if moved:                         # 올리기는 됐는데 못 되돌림: 멈춘다
                        raise StationError(9, msg) from e
                    print(f"  {msg}")                  # 올리다 에러: 원래 에러를 그대로 올린다

    def grip_log(self, tray, idx, at, error=None):
        """잡기 앞뒤의 위치와 관절 힘을 logs/r1_grip.jsonl에 남긴다 (닫을 때 충돌 감지 원인 찾기용). 실패해도 동작은 그대로"""
        indy = getattr(self.robot, "indy", None)
        if indy is None or self.dry:          # 가짜 로봇, 더미 런 (셀을 잡지 않으니 남길 힘이 없다)
            return
        try:
            c = indy.get_control_state()
            rec = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "tray": tray, "tray_pos": idx, "at": at,
                   "p": [round(v, 2) for v in c["p"]],
                   "tau_diff": [round(a - b, 2) for a, b in zip(c["tau_act"], c["tau"])],
                   "tau_ext": [round(v, 2) for v in c["tau_ext"]]}
            if error:
                rec["error"] = error
                rec["violation"] = indy.get_violation_data().get("violation_str")
            path = LOG_FILE.parent / "r1_grip.jsonl"
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except Exception as e:  # noqa: BLE001
            print(f"  잡기 힘 기록 실패 (동작은 계속): {e}")

    def put_back(self, p):
        print("  QR 못 읽음 -> 원래 칸에 되돌려 놓기")
        self.return_cell(p)

    def return_cell(self, p):
        """든 셀을 칸 p에 되돌려 놓기 (QR 실패, r1_qr_plc.py의 에러 뒤 재개)"""
        self.travel(up(p, PUT_BACK_UP + SLOW_MARGIN), SPEED_CARRY)    # 12/21: 전에는 up(p, LIFT)에서 SPEED_PICK으로 내려감
        self.move_l(up(p, PUT_BACK_UP), SPEED_PLACE)    # 끝까지 누르지 않고 칸 안에서 놓아 떨어뜨린다
        self.grip(False)
        self.move_l(up(p, PUT_BACK_UP + PLACE_CLEAR), SPEED_PICK)

    def scan(self):
        self.travel(up(QR_POSE, self.hold_up), SPEED_CARRY)
        print(f"  카메라 앞 {QR_WAIT:g}초 대기")
        time.sleep(QR_WAIT)
        print("  QR 읽는 중" + (" (읽힐 때까지)" if QR_TIMEOUT is None else f" (멈춘 채 {QR_TIMEOUT:g}초까지)"))
        self.scan_s, self.spin_deg = None, 0.0
        t0 = time.monotonic()
        code = self.cam.read(QR_TIMEOUT)
        if code is None and QR_SPIN_DEG > 0:
            code = self.spin_scan()
        self.scan_s = round(time.monotonic() - t0, 2)
        print(f"  QR 판독 {'성공' if code else '실패'}: {self.scan_s:.2f}초, 돌린 각도 {self.spin_deg:.0f}도")
        return code

    def spin_scan(self):
        """제자리에서 6번 축만 + 방향으로 QR_SPIN_DEG까지, 못 읽으면 - 방향으로 QR_SPIN_BACK까지 천천히 돌리며 읽는다. 읽히면 바로 멈춘다.
        6번 축은 그리퍼 중심을 지나므로 셀 위치는 그대로이고 방향만 바뀐다. 돌아간 각도는 다음 이동이 원래대로 돌린다"""
        indy = getattr(self.robot, "indy", None)
        if indy is None:                      # 가짜 로봇
            self.spin_deg = float(QR_SPIN_DEG)
            return self.cam.read(1.0)
        q0 = list(indy.get_control_data()["q"])
        code = None
        for deg in (QR_SPIN_DEG, -QR_SPIN_BACK):
            if code is None and deg:
                print(f"  못 읽음 -> 6번 축을 처음 자세에서 {deg:+g}도까지 천천히 돌리며 읽기")
                code = self.spin_to(indy, q0[:5] + [q0[5] + deg])
        self.spin_deg = indy.get_control_data()["q"][5] - q0[5]
        if self.spin_deg < -1:                # - 쪽으로 30도 넘게 돈 채로는 파랑 놓는 자리로 바로 못 간다 (6번 축이 반대로 감김) -> 처음 자세로
            self.spin_to(indy, q0, read=False)
        return code

    def spin_to(self, indy, target, read=True):
        """관절 목표 target까지 돌리면서 읽는다. read=False면 돌리기만"""
        t0, seen = time.monotonic(), False

        def spinning():
            nonlocal seen
            if not self.robot.ok():
                raise StationError(9, "QR 회전 중 로봇 이상 - Conty에서 확인 후 복구")
            if indy.get_motion_data()["is_in_motion"]:
                seen = True
                return True
            return not seen and time.monotonic() - t0 < 1.0      # 움직이기 시작할 때까지는 기다린다

        try:
            indy.movej(jtarget=target, vel_ratio=QR_SPIN_SPEED, acc_ratio=self.robot.ACC)
            code = None
            if read:
                code = self.cam.read(QR_SPIN_LIMIT, keep_on=spinning)
            else:
                end = time.monotonic() + QR_SPIN_LIMIT
                while spinning() and time.monotonic() < end:
                    time.sleep(0.05)
        finally:                              # 읽혔거나, 시간이 지났거나, 예외가 나도 회전은 여기서 끝낸다
            if indy.get_motion_data()["is_in_motion"]:
                self.robot.stop()
        end = time.monotonic() + 3.0
        while indy.get_motion_data()["is_in_motion"]:
            if time.monotonic() > end:
                raise StationError(3, "QR 회전이 멈추지 않음")
            time.sleep(0.05)
        time.sleep(0.3)                       # 완전히 멈춘 뒤 다음 이동
        if read and code is None:
            code = self.cam.read(0.5)         # 다 돌린 자리에서 한 번 더
        return code

    def place(self, q):
        self.travel(up(q, SLOW_MARGIN), SPEED_CARRY)    # 12/21: 전에는 up(q, PLACE_LIFT)까지, 남은 80 mm를 SPEED_PICK
        self.move_l(q, SPEED_PLACE)
        self.grip(False)
        self.move_l((*q[:2], max(TRAVEL_Z, q[2] + PLACE_LIFT), *q[3:]), SPEED_CARRY)     # 이동 높이까지 한 번에 (12/21: 50 mm에서 한 번 섰다)

    def one_cell(self, tray, idx):
        p = self.pick(tray, idx)
        code = self.scan()
        if code is None:
            self.put_back(p)
            log(tray, idx, None, "qr_fail", scan_s=self.scan_s, spin_deg=self.spin_deg)
            return False
        slot = 1 if idx % 2 else 2
        q = place_pose(tray, idx)
        print(f"  QR: {code} -> {tray} Place{slot} {fmt(q)}")
        self.place(q)
        log(tray, idx, code, "placed", slot, scan_s=self.scan_s, spin_deg=self.spin_deg)
        return True

    def safe_home(self, speed=SPEED_FAST):
        """지금 위치에서 먼저 위로 똑바로 올라간 뒤 HOME으로 (바로 가면 트레이·플레이스·셀에 부딪힐 수 있다)"""
        self.check_tool()
        p = self.robot.pose()
        if p is not None and p[2] < TRAVEL_Z - 1:     # 이동 높이면 바로 HOME (12/21: 전에는 HOME 높이까지 20 mm를 따로 올랐다)
            z = HOME[2]
            print(f"  위로 똑바로 올라감 (z {p[2]:.0f} -> {z:.0f})")
            self.move_l((p[0], p[1], z, *p[3:]), SPEED_PICK)
        print("  HOME으로 이동")
        with self.travel_sens():
            self.move_j(HOME, speed)

    def retreat(self):
        """멈춘 자리에서 위로 똑바로 빠진 뒤 HOME으로. 그리퍼는 그대로 둔다 (셀을 떨어뜨리지 않게)"""
        if self.holding_cell:
            print("  셀을 잡은 채로 멈춤 - 그리퍼 닫은 채 복귀 (HOME에서 셀을 직접 빼낼 것)")
        try:
            if hasattr(self.robot, "ok") and not self.robot.ok():
                print("  로봇이 움직일 수 없는 상태 - 그 자리에 둡니다 (Conty에서 복구)")
                return
            self.safe_home()
        except KeyboardInterrupt:
            print("\n  복귀 중 Ctrl+C: 그 자리에 정지")
            self.robot.stop()
        except Exception as e:
            print("  복귀 실패 - Conty에서 확인:", e)

    def run(self, count, start):
        order = [(tray, idx) for idx in range(start, start + count) for tray in ("yellow", "blue")]
        print(f"순서: {' -> '.join(f'{t[0].upper()}{i}' for t, i in order)}")
        self.safe_home()
        done = failed = 0
        in_set = 0          # 지금 플레이스 4자리에 놓여 있는 셀 수
        try:
            for n, (tray, idx) in enumerate(order, 1):
                print(f"[{n}/{len(order)}] {tray} {idx}번")
                if self.one_cell(tray, idx):
                    done += 1
                    in_set += 1
                else:
                    failed += 1
                # 파랑 짝수 칸까지 끝나면 한 벌(4자리)이 찬 것 -> 치울 때까지 기다림
                set_end = tray == "blue" and idx % 2 == 0
                if set_end or n == len(order):
                    if in_set:
                        print(f"  한 벌 끝: 플레이스에 셀 {in_set}개")
                    if self.wait_after_place and in_set and n < len(order):
                        input("  놓은 셀을 치운 뒤 Enter (Ctrl+C = 중지) ")
                    in_set = 0
        except KeyboardInterrupt:
            print("\nCtrl+C: 로봇 정지 -> 위로 빠진 뒤 HOME (한 번 더 Ctrl+C = 그 자리에 정지)")
            self.robot.stop()
            time.sleep(0.5)                 # 감속해서 멈출 때까지
            self.retreat()
            raise SystemExit(130)
        except StationError as e:
            print(f"에러 {e.code}: {e}")
            self.retreat()
            raise SystemExit(1)
        self.safe_home()
        print(f"끝: 놓음 {done}개, QR 실패로 되돌림 {failed}개 (기록 {LOG_FILE})")


def log(tray, idx, code, result, place_slot=None, scan_s=None, spin_deg=None):
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    event = {"event": "r1.cell_qr", "tray": tray, "tray_pos": idx, "qr": code,
             "result": result, "place_slot": place_slot, "scan_s": scan_s,
             "spin_deg": None if spin_deg is None else round(spin_deg, 1),
             "time": datetime.now().isoformat(timespec="seconds")}
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")


def main():
    global PICK_DOWN
    ap =argparse.ArgumentParser(description="R1 셀 픽 -> QR -> 플레이스 (노랑/파랑 번갈아)")
    ap.add_argument("--robot", nargs="?", const=ROBOT_IP, default=ROBOT_IP,
                    help=f"Indy7 IP. 안 주면 코드의 ROBOT_IP ({ROBOT_IP})")
    ap.add_argument("--fake-robot", action="store_true", help="로봇 없이 동작을 화면에 출력")
    ap.add_argument("--camera", type=int, default=None, help="카메라 번호로 직접 고르기 (--camera-backend 기준). 안 주면 QR_CAMERA 장치를 찾음")
    ap.add_argument("--camera-backend", choices=["msmf", "dshow"], default=QR_BACKEND,
                    help=f"카메라 여는 방식 (기본 {QR_BACKEND}. 12/18까지는 dshow)")
    ap.add_argument("--fake-qr", action="store_true", help="카메라 없이 가짜 QR ID")
    ap.add_argument("--speed", type=float, default=0.4, help="속도 배율 (12/20: 0.3 -> 0.4)")
    ap.add_argument("--count", type=int, default=ROWS * COLS, help="색마다 몇 개 (기본 16)")
    ap.add_argument("--start", type=int, default=1, help="몇 번 칸부터 (기본 1)")
    ap.add_argument("--no-wait", action="store_true", help="놓은 뒤 Enter를 기다리지 않음")
    ap.add_argument("--pick-down", type=float, default=PICK_DOWN,
                    help=f"트레이 칸에서 티칭 좌표보다 더 내려가는 깊이 mm (기본 {PICK_DOWN})")
    a = ap.parse_args()

    PICK_DOWN = a.pick_down
    print(f"트레이 픽 높이: 티칭 좌표 - {PICK_DOWN} mm")

    if not 1 <= a.start <= ROWS * COLS:
        ap.error(f"--start는 1~{ROWS * COLS}")
    count = min(a.count, ROWS * COLS - a.start + 1)

    if a.fake_robot:
        robot = FakeRobot()
    else:
        robot = make_robot(a.robot)

    print_tray_info()

    cam = FakeCamera() if a.fake_qr else Camera(a.camera, a.camera_backend)
    wait = not a.no_wait and not a.fake_robot
    try:
        R1QR(robot, cam, speed_scale=a.speed, wait_after_place=wait).run(count, a.start)
    finally:
        cam.close()


if __name__ == "__main__":
    main()
