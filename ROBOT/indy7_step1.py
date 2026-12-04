"""Indy7 단독 시험 (1단계)

순서
  1) 연결하고 로봇 상태(op_state, 현재 위치) 출력
  2) 그리퍼 닫기 -> 열기 (DO1 = 닫기, DO0 = 열기)
  3) 현재 위치에서 z만 +50 mm 올렸다가 원래 위치로 내리기 (vel_ratio 10 %)

각 단계 전에 Enter를 눌러야 진행합니다. 'q' 입력 시 종료.
움직이는 중 Ctrl+C를 누르면 로봇을 정지시킵니다.
실행 전: 로봇 주변에 사람/물건 없음, 비상정지 버튼 손 닿는 곳, Conty에서 로봇이 대기 상태인지 확인.

사용법:  py -3.13 indy7_step1.py 192.168.3.6      (R2 그리퍼 로봇)
"""
import sys
import time

from neuromeka import IndyDCP3
from neuromeka.enums import DigitalState

GRIP_DO_CLOSE = 1     # DO1 = 닫기
GRIP_DO_OPEN = 0      # DO0 = 열기
LIFT_MM = 50.0        # 올릴 높이
VEL = 10              # 속도 비율 %
ACC = 30              # 가속도 비율 %. 100이면 충돌 감지(op_state 8)가 걸릴 수 있다
OP_NAMES = {5: "대기", 6: "이동 중", 7: "직접교시", 8: "충돌 감지(COLLISION)", 2: "위반(VIOLATE)"}


def ask(msg):
    ans = input(f"\n>>> {msg}  [Enter = 진행, q = 종료] ").strip().lower()
    if ans == "q":
        print("종료합니다.")
        sys.exit(0)


def show_state(indy, title):
    d = indy.get_robot_data()
    st = d.get("op_state")
    print(f"[{title}] op_state = {st!r} {OP_NAMES.get(int(st), '') if st is not None else ''}")
    print(f"[{title}] p (x, y, z, u, v, w) = {[round(v, 2) for v in d.get('p', [])]}")
    print(f"[{title}] q (관절, deg)         = {[round(v, 2) for v in d.get('q', [])]}")
    return d


def wait_motion(indy, timeout=30):
    time.sleep(0.2)                       # 명령이 들어갈 시간
    end = time.time() + timeout
    while time.time() < end:
        m = indy.get_motion_data()
        if m.get("is_target_reached") and not m.get("is_in_motion"):
            return True
        time.sleep(0.05)
    print("!! 이동 완료를 확인하지 못했습니다 (시간 초과). get_motion_data():")
    print(indy.get_motion_data())
    return False


def grip(indy, close):
    on, off = DigitalState.ON, DigitalState.OFF
    indy.set_do([
        {"address": GRIP_DO_CLOSE, "state": on if close else off},
        {"address": GRIP_DO_OPEN, "state": off if close else on},
    ])
    time.sleep(0.5)
    sig = list(indy.get_do().values())[0]
    print("DO0, DO1 상태:", [s for s in sig if s["address"] < 2])


def main():
    if len(sys.argv) < 2:
        print("사용법: python indy7_step1.py <로봇 IP>")
        sys.exit(1)
    ip = sys.argv[1]

    print(f"로봇 {ip} 에 연결합니다...")
    indy = IndyDCP3(robot_ip=ip, index=0)

    # 1) 상태 확인
    show_state(indy, "연결 직후")
    print("\n위 op_state 값을 적어 두세요. 로봇이 멈춰 있는 지금 값이 '대기(IDLE)' 값입니다.")
    print("get_motion_data() =", indy.get_motion_data())

    # 2) 그리퍼
    ask("그리퍼를 닫습니다")
    grip(indy, True)
    ask("그리퍼를 엽니다")
    grip(indy, False)

    # 3) z +50 mm 올렸다 내리기
    d = show_state(indy, "이동 전")
    start = list(d["p"])
    up = start.copy()
    up[2] += LIFT_MM

    try:
        ask(f"z를 {LIFT_MM} mm 올립니다 (속도 {VEL} %)")
        indy.movel(ttarget=up, vel_ratio=VEL, acc_ratio=ACC)
        print("이동 중... op_state =", indy.get_robot_data().get("op_state"), "(이 값이 MOVING)")
        wait_motion(indy)
        show_state(indy, "올린 뒤")

        ask("원래 위치로 내립니다")
        indy.movel(ttarget=start, vel_ratio=VEL, acc_ratio=ACC)
        wait_motion(indy)
        show_state(indy, "내린 뒤")
    except KeyboardInterrupt:
        indy.stop_motion()
        print("\nCtrl+C: 로봇을 정지했습니다.")
        return

    print("\n1단계 시험 끝. 위 출력 전체를 복사해서 알려 주세요.")


if __name__ == "__main__":
    main()
