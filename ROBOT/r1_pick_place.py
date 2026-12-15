"""R1 셀 픽 -> 카메라 앞 -> 플레이스 (QR 판독 없이, Indy7, 흡착 툴, PLC 없이 단독)

r1_qr.py에서 QR 판독만 뺀 것. 집은 셀을 카메라 앞(QR_POSE)까지는 가져갔다가, 읽지 않고 플레이스 자리에 놓는다.
(카메라가 없어도 되고, 180도 돌려 다시 보는 동작도 없다)
순서와 자리는 r1_qr.py와 같다
  노랑 1 -> 파랑 1 -> 노랑 2 -> 파랑 2 ...
  홀수 칸 셀 -> 그 색 Place1, 짝수 칸 셀 -> 그 색 Place2 (4자리 = 한 벌)
  한 벌을 다 놓으면 Enter를 기다린다 (그동안 4자리를 치운다)

좌표와 속도는 모두 r1_qr.py에서 가져온다 (TRAYS, QR_POSE, PLACES, HOME, PICK_DOWN, LIFT ...).
좌표를 고칠 때는 r1_qr.py만 고치면 된다. 이 파일은 r1_qr.py, common.py와 같은 폴더에 둔다.
기록은 logs/r1_qr.jsonl 에 같이 남긴다 (result = "placed_no_qr", qr = null)

실행
  python r1_pick_place.py --fake-robot
        PC에서 순서와 좌표만 확인 (장비 없이)
  python r1_pick_place.py --robot --count 1 --speed 0.2
        노랑 1번, 파랑 1번만 (티칭 좌표 확인용)
  python r1_pick_place.py --robot --speed 0.3
        트레이 전체

  --count N   : 색마다 N개만 (기본 16)
  --start N   : N번 칸부터 (멈췄다 다시 시작할 때)
  --no-wait   : 한 벌을 놓은 뒤 Enter를 기다리지 않음
  --pick-down : 트레이 칸에서 티칭 좌표보다 더 내려가는 깊이 mm (기본 r1_qr.PICK_DOWN)
"""
import argparse
import time

import r1_qr
from r1_qr import (R1QR, ROBOT_IP, QR_POSE, QR_SETTLE, SPEED_CARRY, ROWS, COLS, print_tray_info,
                   VAC_DO, BLOW_DO, BLOW_TIME, VAC_DI, place_pose, log)
from common import Indy7, FakeRobot, fmt


class R1PickPlace(R1QR):
    """R1QR과 같은데 카메라 앞에 들르기만 하고 QR은 읽지 않는다"""

    def __init__(self, robot, speed_scale=1.0, wait_after_place=True):
        super().__init__(robot, camera=None, speed_scale=speed_scale,
                         wait_after_place=wait_after_place)

    def one_cell(self, tray, idx):
        self.pick(tray, idx)
        self.travel(QR_POSE, SPEED_CARRY)       # 카메라 앞까지만 (판독 없음)
        time.sleep(QR_SETTLE)
        slot = 1 if idx % 2 else 2
        q = place_pose(tray, idx)
        print(f"  -> {tray} Place{slot} {fmt(q)}")
        self.place(q)
        log(tray, idx, None, "placed_no_qr", slot)
        return True


def main():
    ap = argparse.ArgumentParser(description="R1 셀 픽 -> 카메라 앞 -> 플레이스 (QR 판독 없이, 노랑/파랑 번갈아)")
    ap.add_argument("--robot", nargs="?", const=ROBOT_IP, default=ROBOT_IP,
                    help=f"Indy7 IP. 안 주면 r1_qr.py의 ROBOT_IP ({ROBOT_IP})")
    ap.add_argument("--fake-robot", action="store_true", help="로봇 없이 동작을 화면에 출력")
    ap.add_argument("--speed", type=float, default=0.3, help="속도 배율 (처음엔 0.2~0.3)")
    ap.add_argument("--count", type=int, default=ROWS * COLS, help="색마다 몇 개 (기본 16)")
    ap.add_argument("--start", type=int, default=1, help="몇 번 칸부터 (기본 1)")
    ap.add_argument("--no-wait", action="store_true", help="한 벌을 놓은 뒤 Enter를 기다리지 않음")
    ap.add_argument("--pick-down", type=float, default=r1_qr.PICK_DOWN,
                    help=f"트레이 칸에서 티칭 좌표보다 더 내려가는 깊이 mm (기본 {r1_qr.PICK_DOWN})")
    a = ap.parse_args()

    r1_qr.PICK_DOWN = a.pick_down          # cell_pose()가 r1_qr 쪽 값을 읽는다
    print(f"트레이 픽 높이: 티칭 좌표 - {a.pick_down} mm  (카메라 앞은 들르고 QR 판독은 안 함)")

    if not 1 <= a.start <= ROWS * COLS:
        ap.error(f"--start는 1~{ROWS * COLS}")
    count = min(a.count, ROWS * COLS - a.start + 1)

    if a.fake_robot:
        robot = FakeRobot()
    else:
        print(f"로봇 {a.robot} 연결")
        robot = Indy7(a.robot, tool="vacuum", vac_do=VAC_DO, blow_do=BLOW_DO,
                      blow_time=BLOW_TIME, vac_di=VAC_DI)

    print_tray_info()

    wait = not a.no_wait and not a.fake_robot
    R1PickPlace(robot, speed_scale=a.speed, wait_after_place=wait).run(count, a.start)


if __name__ == "__main__":
    main()
