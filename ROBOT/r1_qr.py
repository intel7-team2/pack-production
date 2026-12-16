"""R1 셀 픽 -> QR 인식 -> 플레이스 (Indy7, 공압 그리퍼, PLC 없이 단독)

노란 트레이와 파란 트레이에서 셀을 번갈아 집는다 (노랑 1 -> 파랑 1 -> 노랑 2 -> 파랑 2 ...).
셀마다
  1) 트레이 칸 위에서 똑바로 내려가 그리퍼로 잡고, 똑바로 들어 올린다
  2) QR 위치로 가서 QR_WAIT(3초) 동안 멈춰 있은 뒤, 카메라로 셀 QR을 읽는다
     읽힐 때까지 계속 기다린다 (시간 제한 없음, 멈추려면 Ctrl+C)
  3) 읽었으면 그 색의 플레이스 자리 위에서 천천히 내려가 놓는다
     (홀수 칸 -> Place1, 짝수 칸 -> Place2. 노랑 2자리 + 파랑 2자리 = 한 벌 4개)
기록은 logs/r1_qr.jsonl (색, 트레이 칸, QR ID, 시각, 판독 시간 scan_s)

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

---------------------------------------------------------------- 좌표 (12/14 티칭 값)
좌표는 Conty 작업 좌표 (x, y, z mm, u, v, w deg)를 그대로 옮겼다.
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
HOME = (349.6, -186.0, 300.0, 180.0, 0.0, 180.0)   # 대기 위치. z 520.8(r1.py와 같았음) -> 300 (12/15: 높은 HOME에서 노랑 1번으로 가다 충돌)

TRAYS = {
    # first = 1번 칸, c4 = 4번 칸, r13 = 13번 칸에서 셀을 잡는 위치 (12/15 그리퍼로 티칭, Conty 툴 z 210)
    "yellow": dict(first=(129.98, 314.10, 91.06, 0.21, -179.90, 0.21),
                   c4=(129.17, 437.74, 93.54, 0.21, -179.90, 0.21),
                   r13=(2.88, 313.71, 95.98, 0.50, -179.90, 0.21)),
    "blue":   dict(first=(119.70, 520.35, 96.57, 0.23, -179.90, 0.21),
                   c4=(121.75, 638.20, 95.52, 0.23, -179.90, 0.21),
                   r13=(-4.91, 517.83, 94.82, 0.23, -179.90, 0.21)),
}
QR_POSE = (322.07, 467.65, 360.0, -0.01, -179.82, 97.45)     # 카메라 앞에서 QR을 보이는 위치 (z 12/15: 440.06 -> 360, 그리퍼로 잡으면 라벨이 약 80 mm 높게 보임)
# 셀을 놓는 위치: 색마다 2자리, 4자리가 2 x 2 (12/15 그리퍼로 셀을 잡은 채 티칭, Conty 툴 z 210)
#   홀수 칸(1, 3, 5 ...) 셀 -> Place1, 짝수 칸 셀 -> Place2
#   한 벌 = 노랑 Place1 -> 파랑 Place1 -> 노랑 Place2 -> 파랑 Place2
# 놓을 때 그리퍼 각도 W: 손가락이 옆 셀이 아니라 대각선으로 벌어지게 45도 돌린다 (노랑·파랑 반대 방향)
#   W 180에서 손가락이 X 방향(앞뒤)으로 벌어진다고 본 값. Y 방향(좌우)이면 두 값을 서로 바꾼다
PLACE_W = dict(yellow=-135.0, blue=135.0)
# 놓는 높이 z mm, 4자리 공통 (12/15: 더 높게. 티칭 값은 Place1 약 117.5, Place2 약 112.3). 셀이 바닥에 눌리면 올리고, 덜 들어가면 내린다
PLACE_Z = 125.0
PLACES = {
    # 노랑 Place1은 계산값 (파랑P1 + 파랑P2 - 노랑P2). 티칭 값 (558.93, -100.48, 122.79)은
    #   파랑 Place2와 16.4 mm 거리라 셀(지름 18.6)끼리 겹친다. 현장 확인 필요
    "yellow": ((565.33, -110.53, PLACE_Z, 180.0, 0.0, PLACE_W["yellow"]),   # Place1
               (535.79, -83.40, PLACE_Z, 180.0, 0.0, PLACE_W["yellow"])),   # Place2
    "blue":   ((538.54, -109.45, PLACE_Z, 180.0, 0.0, PLACE_W["blue"]),     # Place1
               (562.58, -84.48, PLACE_Z, 180.0, 0.0, PLACE_W["blue"])),     # Place2
}

ROWS, COLS = 4, 4         # 색마다 4줄 x 4칸 = 16개 (칸 번호: 1~4 첫 줄, 5~8 둘째 줄 ...)
PITCH_COL = 40.0          # 4번/13번 티칭이 하나도 없을 때만: 같은 줄 다음 칸 간격 mm (1 -> 2, 로봇 +Y)
PITCH_ROW = 40.0          # 4번/13번 티칭이 하나도 없을 때만: 다음 줄 간격 mm (1 -> 5, 로봇 -X)

PICK_DOWN = 0.0     # (12/15 그리퍼: 실제로 잡는 높이로 티칭해서 0) 트레이 칸에서 티칭 좌표보다 더 내려가는 깊이 mm (노랑/파랑 공통, --pick-down 으로 바꿀 수 있음)
LIFT = 90           # 트레이 칸에서 똑바로 들어 올리는 높이 mm (셀 길이 65 mm보다 크게)
PLACE_LIFT = 90     # 플레이스 위에서 내려가기 시작하는 높이 mm (옆자리에 놓인 셀 위로 지나가도록 셀 길이 65 mm보다 크게)
SLOW_MARGIN = 10    # 놓는 위치 몇 mm 위부터 천천히
GRIP_TIME = 0.4     # 그리퍼가 닫히거나 열리기를 기다리는 시간 s
RETREAT_LIFT = 90   # HOME으로 가기 전에 위로 똑바로 빠지는 높이 mm (최소. 트레이·플레이스의 셀 위로 지나가게)
# HOME으로 갈 때: HOME 높이보다 낮으면 그 자리에서 HOME 높이까지 똑바로 올라간 뒤 HOME으로
#   (그보다 위(카메라 앞 등)면 바로 HOME). 시작할 때·한 벌 끝·Ctrl+C·에러 모두 같음
TRAVEL_Z = 260      # 트레이·카메라·플레이스 사이를 옮겨 갈 때 높이 mm (12/15: HOME -> 노랑 1번 대각선 이동 충돌)
                    # 이보다 낮으면 똑바로 올라감 -> 이 높이로 이동 -> 목표 위에서 똑바로 내려감
                    # 더 높이 올라가지는 않는다 (HOME 300·카메라 360에서는 이 높이까지 비스듬히 내려오며 이동)
                    # 셀을 든 채 셀 아랫면 = 이 높이 - 셀 길이 65 = 195 (트레이 칸 위 셀 윗면 약 165)
# HOME에서 떠날 때 (12/15: HOME -> 노랑 1번 직선 이동 중 계속 COLLISION. 400·500으로 올려도 같음)
#   1) 앞(+X)으로 HOME_EXIT_DX mm 똑바로 빼기  2) HOME_TRAVEL_Z까지 똑바로 올리기
#   3) 목표 위까지 관절 이동 (직선이 아니라 팔이 베이스를 돌아서 감)  4) 목표 위에서 똑바로 내려가기
HOME_EXIT_DX = 100   # 앞으로 빼는 거리 mm (0 = 안 뺌. 앞이 -X면 음수)
HOME_TRAVEL_Z = 400  # 빼고 나서 올리는 높이 mm
IK_STEPS = 30        # 관절 이동 목표를 구할 때 나누는 조각 수

SPEED_FAST = 50     # 빈 손 이동
SPEED_CARRY = 30    # 셀 들고 이동
SPEED_PICK = 15     # 집기 / 들어 올리기
SPEED_PLACE = 5     # 놓기 직전

# 툴: 12/15 흡착컵 -> 공압 그리퍼 (R2와 같은 배선: DO1 닫기, DO0 열기)
#   흡착으로 되돌리려면 TOOL = dict(tool="vacuum", vac_do=2, blow_do=None, blow_time=0.2, vac_di=None)
TOOL = dict(tool="gripper", do_close=1, do_open=0)


def make_robot(ip):
    """R1 Indy7 연결 (TOOL 설정으로). r1_qr_plc.py, r1_pick_place.py도 이걸 쓴다"""
    print(f"로봇 {ip} 연결 ({TOOL['tool']})")
    return Indy7(ip, **TOOL)

QR_WAIT = 3.0       # QR 위치 도착 후 읽기 시작하기 전에 멈춰 있는 시간 s
QR_TIMEOUT = None   # QR을 읽어 보는 시간 s. None = 읽힐 때까지 계속 (숫자를 넣으면 그 시간 뒤 셀을 원래 칸에 되돌림)
QR_NOTICE = 5.0     # 못 읽는 동안 몇 초마다 화면에 알릴지
QR_SETTLE = 0.3     # (r1_pick_place.py에서 씀) 카메라 앞 도착 후 기다리는 시간 s

# 카메라 (RealSense D435 RGB, qr/README.md: 약 23 cm에서 1080p 기준 6 px/mm, 1.5 cm 라벨 모듈 약 3.6 px)
# QR 카메라의 USB 장치 경로 일부. 이 PC에는 비전1 카메라(같은 D435)도 꽂혀 있고 번호는 바뀔 수 있어서 번호로 고르지 않는다.
#   USB 포트를 옮기면 바뀐다: python dshow_cameras.py 로 목록을 보고 고친다 (mi_03 = 컬러, mi_00 = 깊이라 못 씀)
QR_CAMERA = r"usb#vid_8086&pid_0b07&mi_03#6&d94720d&1&0003"   # 12/16 확인 (비전1은 6&1b78680)
CAM_W, CAM_H = 1920, 1080   # 640x480이면 모듈이 1 px대라 읽히지 않는다. USB 2.1에서 1080p는 약 6 fps
QR_ROI = (0.25, 0.20, 0.80, 0.95)   # 확대해서 다시 읽을 영역 (화면 비율 x0, y0, x1, y1). 셀이 걸리는 자리
QR_ZOOM = 2.5               # 그 영역을 몇 배로 키워서 읽을지 (크롬 스캐너 scan.html과 같은 값)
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
    return (x + c * col[0] + r * row[0],
            y + c * col[1] + r * row[1],
            z + c * col[2] + r * row[2] - PICK_DOWN, u, v, w)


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
class Camera:
    def __init__(self, index=None):
        """index = None이면 QR_CAMERA 장치를 찾아서 연다. 없으면 다른 카메라로 넘어가지 않고 멈춘다"""
        import cv2
        import zxingcpp
        if index is None:
            from dshow_cameras import find_camera, list_cameras
            index = find_camera(QR_CAMERA)
            if index is None:
                raise SystemExit("QR 카메라가 연결되어 있지 않습니다. USB를 확인하세요.\n"
                                 "다른 USB 포트로 옮겼다면 r1_qr.py의 QR_CAMERA를 고치세요. 지금 있는 카메라:\n  "
                                 + "\n  ".join(list_cameras()))
        self.cv2, self.zx = cv2, zxingcpp
        self.cap = cv2.VideoCapture(index, cv2.CAP_DSHOW) if hasattr(cv2, "CAP_DSHOW") else cv2.VideoCapture(index)
        if not self.cap.isOpened():
            raise SystemExit(f"카메라 {index}번을 열 수 없습니다 (--camera 번호 확인, 크롬 QR 스캐너 탭은 닫기)")
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAM_W)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAM_H)
        ok, frame = self.cap.read()
        if not ok:
            raise SystemExit(f"카메라 {index}번에서 영상이 안 나옵니다 (크롬 QR 스캐너 탭 등 다른 프로그램이 쓰는지 확인)")
        print(f"카메라 {index}번: {frame.shape[1]}x{frame.shape[0]}")

    def decode(self, gray):
        """화면 전체에서 한 번, 못 읽으면 QR_ROI 영역을 QR_ZOOM배 키워서 한 번 더"""
        cv2, zx = self.cv2, self.zx
        for r in zx.read_barcodes(gray, formats=zx.BarcodeFormat.QRCode):
            if r.text:
                return r.text.strip()
        h, w = gray.shape
        x0, y0, x1, y1 = QR_ROI
        roi = gray[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
        big = cv2.resize(roi, None, fx=QR_ZOOM, fy=QR_ZOOM, interpolation=cv2.INTER_CUBIC)
        for binarizer in (zx.Binarizer.LocalAverage, zx.Binarizer.GlobalHistogram):
            for r in zx.read_barcodes(big, formats=zx.BarcodeFormat.QRCode, binarizer=binarizer):
                if r.text:
                    return r.text.strip()
        return None

    def read(self, timeout=QR_TIMEOUT):
        """timeout 동안 프레임을 읽어 QR 문자열을 돌려준다. 못 읽으면 None
        timeout=None 이면 읽힐 때까지 계속 (QR_NOTICE초마다 아직 못 읽었다고 출력)"""
        start = time.time()
        notice = start + QR_NOTICE
        frame = None
        while timeout is None or time.time() < start + timeout:
            if time.time() >= notice:
                print(f"  QR 아직 못 읽음 ({time.time() - start:.0f}초) - 계속 기다림 (Ctrl+C = 중지)")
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
        return None

    def close(self):
        self.cap.release()


def save_frame(cv2, frame, name):
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    f = LOG_FILE.parent / f"{name}_{datetime.now():%m%d_%H%M%S}.jpg"
    cv2.imwrite(str(f), frame)
    print(f"  화면 저장: {f}")


class FakeCamera:
    """카메라 없이 시험: 정해진 ID를 돌려준다"""

    def __init__(self):
        self.n = 0

    def read(self, timeout=QR_TIMEOUT):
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
        self.scan_s = None      # 마지막 QR 판독에 걸린 시간 s (QR_WAIT 대기는 빼고. QR_TIMEOUT을 정할 때 쓴다)

    def sp(self, s):
        return max(1, min(100, round(s * self.scale)))

    def move_j(self, pose, speed):
        self.robot.move_j(pose, self.sp(speed))

    def move_l(self, pose, speed):
        self.robot.move_l(pose, self.sp(speed))

    def travel(self, pose, speed):
        """pose로 가되 TRAVEL_Z 아래에서는 비스듬히 움직이지 않는다: (낮으면) 똑바로 올라감 -> TRAVEL_Z로 이동 -> 똑바로 내려감
        (IndyDCP3 move_j도 실제로는 직선 이동이라, 바로 가면 트레이·셀·지그에 부딪힌다)"""
        cur = self.robot.pose()
        if cur is None:
            self.move_j(pose, speed)
            return
        at_home = abs(cur[0] - HOME[0]) < 30 and abs(cur[1] - HOME[1]) < 30
        if at_home:
            self.leave_home(pose, speed)
            return
        h = TRAVEL_Z
        if cur[2] < h - 1:
            self.move_l((cur[0], cur[1], h, *cur[3:]), speed)          # 지금 자리에서 똑바로 위로
        if pose[2] >= h:
            self.move_j(pose, speed)                                    # 목표가 이동 높이보다 위(카메라 등): 바로
            return
        self.move_j((pose[0], pose[1], h, *pose[3:]), speed)           # 이동 높이로 목표 위까지
        self.move_l(pose, speed)                                        # 목표 위에서 똑바로 아래로

    def leave_home(self, pose, speed):
        """HOME에서 출발: 앞으로 빼기 -> 똑바로 올리기 -> 목표 위까지 관절 이동 -> 똑바로 내려가기"""
        cur = self.robot.pose()
        x, y, z = cur[0] + HOME_EXIT_DX, cur[1], cur[2]
        if HOME_EXIT_DX:
            print(f"  HOME에서 앞으로 {HOME_EXIT_DX:g} mm 빼기")
            self.move_l((x, y, z, *cur[3:]), speed)
        h = max(HOME_TRAVEL_Z, pose[2])
        if z < h - 1:
            self.move_l((x, y, h, *cur[3:]), speed)
        self.joint_move((pose[0], pose[1], h, *pose[3:]), speed)
        if h - pose[2] > 1:
            self.move_l(pose, speed)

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
        print(f"    [로봇] 관절 이동 -> {fmt(pose)}  관절 {[round(a, 1) for a in q]}  속도 {self.sp(speed)}%")
        indy.movej(jtarget=list(q), vel_ratio=self.sp(speed), acc_ratio=self.robot.ACC)
        self.robot._wait()

    def grip(self, on):
        self.robot.grip(on)
        time.sleep(GRIP_TIME)
        self.holding_cell = on

    def pick(self, tray, idx):
        p = cell_pose(tray, idx)
        print(f"  {tray} {idx}번 칸 집기 {fmt(p)}")
        self.grip(False)
        self.travel(up(p, LIFT), SPEED_FAST)
        self.move_l(p, SPEED_PICK)
        self.grip(True)
        self.move_l(up(p, LIFT), SPEED_PICK)          # 칸에서 똑바로 빼기
        if self.robot.holding() is False:
            self.grip(False)
            raise StationError(1, f"{tray} {idx}번 셀 잡기 실패")
        return p

    def put_back(self, p):
        print("  QR 못 읽음 -> 원래 칸에 되돌려 놓기")
        self.travel(up(p, LIFT), SPEED_CARRY)
        self.move_l(p, SPEED_PLACE)
        self.grip(False)
        self.move_l(up(p, LIFT), SPEED_PICK)

    def scan(self):
        self.travel(QR_POSE, SPEED_CARRY)
        print(f"  카메라 앞 {QR_WAIT:.0f}초 대기")
        time.sleep(QR_WAIT)
        print("  QR 읽는 중 (읽힐 때까지)")
        self.scan_s = None
        t0 = time.monotonic()
        code = self.cam.read(QR_TIMEOUT)
        self.scan_s = round(time.monotonic() - t0, 2)
        print(f"  QR 판독 {'성공' if code else '실패'}: {self.scan_s:.2f}초")
        return code

    def place(self, q):
        self.travel(up(q, PLACE_LIFT), SPEED_CARRY)
        self.move_l(up(q, SLOW_MARGIN), SPEED_CARRY)
        self.move_l(q, SPEED_PLACE)
        self.grip(False)
        self.move_l(up(q, PLACE_LIFT), SPEED_PICK)

    def one_cell(self, tray, idx):
        p = self.pick(tray, idx)
        code = self.scan()
        if code is None:
            self.put_back(p)
            log(tray, idx, None, "qr_fail", scan_s=self.scan_s)
            return False
        slot = 1 if idx % 2 else 2
        q = place_pose(tray, idx)
        print(f"  QR: {code} -> {tray} Place{slot} {fmt(q)}")
        self.place(q)
        log(tray, idx, code, "placed", slot, scan_s=self.scan_s)
        return True

    def safe_home(self, speed=SPEED_FAST):
        """지금 위치에서 먼저 위로 똑바로 올라간 뒤 HOME으로 (바로 가면 트레이·플레이스·셀에 부딪힐 수 있다)"""
        p = self.robot.pose()
        if p is not None and p[2] < HOME[2] - 1:
            z = HOME[2]
            print(f"  위로 똑바로 올라감 (z {p[2]:.0f} -> {z:.0f})")
            self.move_l((p[0], p[1], z, *p[3:]), SPEED_PICK)
        print("  HOME으로 이동")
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


def log(tray, idx, code, result, place_slot=None, scan_s=None):
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    event = {"event": "r1.cell_qr", "tray": tray, "tray_pos": idx, "qr": code,
             "result": result, "place_slot": place_slot, "scan_s": scan_s,
             "time": datetime.now().isoformat(timespec="seconds")}
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")


def main():
    global PICK_DOWN
    ap =argparse.ArgumentParser(description="R1 셀 픽 -> QR -> 플레이스 (노랑/파랑 번갈아)")
    ap.add_argument("--robot", nargs="?", const=ROBOT_IP, default=ROBOT_IP,
                    help=f"Indy7 IP. 안 주면 코드의 ROBOT_IP ({ROBOT_IP})")
    ap.add_argument("--fake-robot", action="store_true", help="로봇 없이 동작을 화면에 출력")
    ap.add_argument("--camera", type=int, default=None, help="카메라 번호로 직접 고르기 (DirectShow 기준). 안 주면 QR_CAMERA 장치를 찾음")
    ap.add_argument("--fake-qr", action="store_true", help="카메라 없이 가짜 QR ID")
    ap.add_argument("--speed", type=float, default=0.3, help="속도 배율 (처음엔 0.2~0.3)")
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

    cam = FakeCamera() if a.fake_qr else Camera(a.camera)
    wait = not a.no_wait and not a.fake_robot
    try:
        R1QR(robot, cam, speed_scale=a.speed, wait_after_place=wait).run(count, a.start)
    finally:
        cam.close()


if __name__ == "__main__":
    main()
