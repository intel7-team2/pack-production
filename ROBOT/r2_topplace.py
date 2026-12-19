"""R2 뚜껑(top) 집기 -> 놓기 (Indy7, 공압 그리퍼, PLC 없이 단독)

Conty 프로그램 'prj_topplace'(12/15 사진)를 그대로 옮긴 것
  MoveJ 'pick_top'  WP1 (관절 이동)
  Pick  [G-OFF, G-ON]   접근 50 mm, 후퇴 50 mm
  Place [G-ON, G-OFF]   접근 100 mm, 후퇴 100 mm
다 끝나면 HOME으로 돌아간다 (사진에는 없음, 12/15 추가)

실행
  python r2_topplace.py --fake-robot       장비 없이 순서와 좌표만 확인
  python r2_topplace.py --speed 0.2        실제 로봇 1번 (처음엔 천천히)
  python r2_topplace.py --count 3          3번 반복 (한 번 끝날 때마다 Enter를 기다림)
  ... --watch                              보는 화면 http://127.0.0.1:8782 (r2_watch.py, 읽기만)

Ctrl+C = 그 자리에 정지 (그리퍼는 그대로 둔다)

사진에 없어서 정한 것: 속도, 그리퍼 대기 시간, G-ON = 닫기(DO1) / G-OFF = 열기(DO0, R2 배선)
"""
import argparse
import sys
import time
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

from common import Indy7, FakeRobot, StationError, up, fmt

ROBOT_IP = "192.168.3.6"     # R2

# ======================================================== Conty 값 (사진)
WP1 = (-23.77, -3.49, -117.02, -0.01, -59.79, -23.69)          # 'pick_top' 관절값 deg
WP1_Z = 343.5                # WP1의 작업 좌표 z (로봇 컨트롤러로 계산. 집는 점 바로 위 130 mm)
PICK = (223.86, -302.37, 213.37, 179.84, -0.37, 179.93)        # x, y, z mm, u, v, w deg
PICK_APPROACH, PICK_RETRACT = 50, 50
PLACE = (546.48, -225.78, 295.70, 179.72, -0.69, 179.93)
PLACE_APPROACH, PLACE_RETRACT = 100, 100

TOOL_Z = 0.0                 # 위 좌표를 잡을 때의 Conty 툴(TCP) z mm. 로봇 설정이 다르면 높이가 그만큼 틀어진다

# ======================================================== 사진에 없는 값
HOME = (0.0, 0.0, -90.0, 0.0, -90.0, 0.0)   # 대기 자세 관절값 deg (작업 좌표로 약 349.8, -186.0, 520.7)
SPEED_MOVE = 50              # WP1, 집는 곳 -> 놓는 곳 (%, --speed 배율이 곱해짐)
SPEED_NEAR = 15              # 내려가기 / 올라가기
GRIP_TIME = 0.5              # 그리퍼가 닫히거나 열리기를 기다리는 시간 s


class TopPlace:
    def __init__(self, robot, scale):
        self.robot, self.scale = robot, scale

    def sp(self, s):
        return max(1, min(100, round(s * self.scale)))

    def move(self, pose, speed):
        self.robot.move_l(pose, self.sp(speed))

    def grip(self, close):
        self.robot.grip(close)
        time.sleep(GRIP_TIME)

    def move_wp1(self):
        p = self.robot.pose()
        if p is not None and p[2] < WP1_Z - 1:       # 낮은 곳에서 시작하면 먼저 똑바로 올라간다
            print(f"  위로 똑바로 올라감 (z {p[2]:.0f} -> {WP1_Z:.0f})")
            self.move((p[0], p[1], WP1_Z, *p[3:]), SPEED_NEAR)
        self.move_joint("pick_top", WP1)

    def move_joint(self, name, q):
        print(f"  {name}: 관절 이동 {q}  속도 {self.sp(SPEED_MOVE)}%")
        indy = getattr(self.robot, "indy", None)
        if indy is not None:
            indy.movej(jtarget=list(q), vel_ratio=self.sp(SPEED_MOVE), acc_ratio=self.robot.ACC)
            self.robot._wait()

    def cycle(self):
        self.move_wp1()
        print("  Pick")
        self.grip(False)                             # G-OFF
        self.move(up(PICK, PICK_APPROACH), SPEED_MOVE)
        self.move(PICK, SPEED_NEAR)
        self.grip(True)                              # G-ON
        self.move(up(PICK, PICK_RETRACT), SPEED_NEAR)
        print("  Place")                             # G-ON: 잡은 채로 이동
        self.move(up(PLACE, PLACE_APPROACH), SPEED_MOVE)
        self.move(PLACE, SPEED_NEAR)
        self.grip(False)                             # G-OFF
        self.move(up(PLACE, PLACE_RETRACT), SPEED_NEAR)


def check_robot(robot):
    """좌표를 잡을 때와 툴 설정이 다르거나 로봇이 대기 상태가 아니면 움직이기 전에 멈춘다"""
    d = robot.indy.get_robot_data()
    st = int(d["op_state"])
    if st != robot.OP_IDLE:
        raise SystemExit(f"로봇이 대기 상태가 아님: {st} {robot.OP_NAMES.get(st, '')} - Conty에서 확인")
    tool = d["tool_frame"]
    if any(abs(a - b) > 1 for a, b in zip(tool, (0, 0, TOOL_Z, 0, 0, 0))):
        raise SystemExit(f"Conty 툴(TCP) 설정 {[round(v, 1) for v in tool]}이 좌표를 잡을 때(z {TOOL_Z:g})와 다름 - "
                         "그대로 움직이면 높이가 틀어져 부딪힙니다")
    print(f"  지금 위치 {fmt(d['p'])}")


def main():
    ap = argparse.ArgumentParser(description="R2 뚜껑 집기 -> 놓기 (Conty prj_topplace)")
    ap.add_argument("--robot", default=ROBOT_IP, help=f"Indy7 IP (기본 {ROBOT_IP} = R2)")
    ap.add_argument("--fake-robot", action="store_true", help="로봇 없이 동작을 화면에 출력")
    ap.add_argument("--speed", type=float, default=0.3, help="속도 배율 (처음엔 0.2)")
    ap.add_argument("--count", type=int, default=1, help="반복 횟수 (기본 1)")
    ap.add_argument("--watch", type=int, nargs="?", const=8782, help="보는 화면 포트 (기본 8782)")
    a = ap.parse_args()

    if a.fake_robot:
        robot = FakeRobot()
        if a.watch:
            from r2_watch import SimArm
            robot = SimArm(HOME)
    else:
        print(f"로봇 {a.robot} 연결")
        robot = Indy7(a.robot, tool="gripper", do_close=1, do_open=0)
        check_robot(robot)

    job = TopPlace(robot, a.speed)
    if a.watch:  # 덧붙임: 화면을 못 띄워도 로봇은 그대로 돈다
        try:
            import r2_watch
            r2_watch.start_top(a.watch, sys.modules[__name__], {"robot": not a.fake_robot, "speed": a.speed}).attach_top(
                job, sys.modules[__name__], a.count)
        except Exception as e:  # noqa: BLE001
            print(f"보는 화면 준비 실패, 화면 없이 진행: {type(e).__name__}: {e}")
    try:
        for n in range(1, a.count + 1):
            if n > 1 and not a.fake_robot:
                input("  다음 뚜껑 준비되면 Enter (Ctrl+C = 중지) ")
            print(f"[{n}/{a.count}]")
            job.cycle()
        job.move_joint("HOME", HOME)      # 놓는 곳 100 mm 위에서 출발
        print("끝")
    except KeyboardInterrupt:
        print("\nCtrl+C: 로봇 정지 (그리퍼는 그대로)")
        robot.stop()
        raise SystemExit(130)
    except StationError as e:
        print(f"에러 {e.code}: {e}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
