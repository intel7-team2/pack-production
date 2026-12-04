"""Indy7 단독 시험 (1단계) - 흡착 툴 버전 (R1, R3)

순서
  1) 연결하고 로봇 상태(op_state, 현재 위치) 출력
  2) 흡착 ON -> 흡착 해제 (DO.2 ON = 흡착, OFF = 해제)
     해제용 DO가 따로 있으면 --release-do 번호를 주면 흡착과 반대로 낸다.
     흡착 ON일 때 패드를 손바닥으로 막아 빨아들이는지 확인한다.
     진공 확인 스위치 DI가 있으면 --vac-di 번호로 상태도 읽어 본다.
  3) 현재 위치에서 z만 +50 mm 올렸다가 원래 위치로 내리기 (vel_ratio 10 %)

각 단계 전에 Enter를 눌러야 진행합니다. 'q' 입력 시 종료.
움직이는 중 Ctrl+C를 누르면 로봇을 정지시킵니다.
실행 전: 로봇 주변에 사람/물건 없음, 비상정지 버튼 손 닿는 곳, Conty에서 로봇이 대기 상태인지 확인.

사용법:  py -3.13 indy7_step1_vacuum.py 192.168.3.7      (R1, R3는 192.168.3.5)
         py -3.13 indy7_step1_vacuum.py 192.168.3.5 --vac-di 0      (진공 확인 DI가 있을 때)
"""
import argparse
import sys
import time

from neuromeka import IndyDCP3
from neuromeka.enums import DigitalState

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


def signals(reply):
    return list(reply.values())[0]


def show_io(indy, a):
    addrs = [a.vac_do] + ([a.release_do] if a.release_do is not None else [])
    do = [s for s in signals(indy.get_do()) if s["address"] in addrs]
    print(f"DO 상태 (DO.{a.vac_do} 흡착):", do)
    if a.vac_di is not None:
        di = [s for s in signals(indy.get_di()) if s["address"] == a.vac_di]
        print(f"진공 확인 DI.{a.vac_di}:", di)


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


def move_and_check(indy, title, target, joint=False):
    """이동 명령을 보내고, 로봇의 응답·상태를 출력해 움직이지 않는 원인을 찾는다"""
    before = indy.get_robot_data()
    if joint:
        reply = indy.movej(jtarget=target, vel_ratio=VEL, acc_ratio=ACC)
    else:
        reply = indy.movel(ttarget=target, vel_ratio=VEL, acc_ratio=ACC)
    print(f"[{title}] 이동 명령 응답:", reply)
    time.sleep(0.5)
    st = indy.get_robot_data().get("op_state")
    if st is not None and int(st) == 8:
        print(f"!! [{title}] 충돌 감지(op_state 8): 움직이자마자 로봇이 충돌로 판단해 멈췄습니다.")
        print("   Conty에서 툴 무게(페이로드)·무게중심을 흡착 툴에 맞게 설정하고, 충돌 감도를 확인하세요.")
        ask("충돌 상태를 해제(recover)합니다")
        print("   recover 응답:", indy.recover())
        time.sleep(1.0)
    print(f"[{title}] 0.5초 뒤 op_state =", st,
          "| motion:", {k: indy.get_motion_data().get(k)
                        for k in ("is_in_motion", "is_target_reached", "has_motion", "motion_id")})
    wait_motion(indy)
    after = show_state(indy, title + " 뒤")
    key = "q" if joint else "p"
    moved = max(abs(x - y) for x, y in zip(before[key], after[key]))
    if moved < 0.5:
        print("!! 로봇이 움직이지 않았습니다. 확인할 것:")
        print("   - 위 '이동 명령 응답'에 error / 거부 메시지가 있는지")
        print("   - op_state가 5(대기)인지. 아니면 Conty에서 에러 해제(Recover)·서보 ON")
        print("   - Conty에서 프로그램이 실행 중이거나 직접교시(Direct teaching) 모드가 아닌지")
        print("   - 비상정지 버튼, 안전 펜스/모드 스위치, 속도 오버라이드(speed_ratio) 0 아닌지")
        print("   - 목표 위치가 작업 공간 밖이거나 관절 한계에 걸리지 않는지")
    return moved >= 0.5


def suction(indy, a, on):
    ON, OFF = DigitalState.ON, DigitalState.OFF
    sig = [{"address": a.vac_do, "state": ON if on else OFF}]
    if a.release_do is not None:
        sig.append({"address": a.release_do, "state": OFF if on else ON})
    indy.set_do(sig)
    time.sleep(0.5)
    show_io(indy, a)


def main():
    ap = argparse.ArgumentParser(description="Indy7 단독 시험 - 흡착 툴")
    ap.add_argument("ip", help="로봇 IP")
    ap.add_argument("--vac-do", type=int, default=2, help="흡착 DO (ON = 흡착, OFF = 해제)")
    ap.add_argument("--release-do", type=int, help="해제용 DO가 따로 있을 때만")
    ap.add_argument("--vac-di", type=int, help="진공 확인 스위치 DI 번호 (있을 때만)")
    a = ap.parse_args()

    print(f"로봇 {a.ip} 에 연결합니다...")
    indy = IndyDCP3(robot_ip=a.ip, index=0)

    # 1) 상태 확인
    show_state(indy, "연결 직후")
    print("\n위 op_state 값을 적어 두세요. 로봇이 멈춰 있는 지금 값이 '대기(IDLE)' 값입니다.")
    show_io(indy, a)

    # 2) 흡착
    ask(f"흡착을 켭니다 (DO.{a.vac_do} ON). 켠 뒤 패드를 손바닥으로 막아 보세요")
    suction(indy, a, True)
    if a.vac_di is not None:
        ask("패드를 손바닥으로 막은 채로 Enter - 진공 확인 DI를 다시 읽습니다")
        show_io(indy, a)
    ask(f"흡착을 해제합니다 (DO.{a.vac_do} OFF)")
    suction(indy, a, False)

    # 3) z +50 mm 올렸다 내리기
    d = show_state(indy, "이동 전")
    start = list(d["p"])
    up = start.copy()
    up[2] += LIFT_MM

    try:
        ask(f"z를 {LIFT_MM} mm 올립니다 (속도 {VEL} %)")
        if move_and_check(indy, "z 올림", up):
            ask("원래 위치로 내립니다")
            move_and_check(indy, "z 내림", start)
        else:
            q = list(d["q"])
            q6 = q.copy()
            q6[5] += 10.0
            ask("직선 이동이 안 됐습니다. 관절 이동이 되는지 6번 관절(손목 끝)만 +10도 돌려 봅니다")
            if move_and_check(indy, "6축 +10도", q6, joint=True):
                print("관절 이동은 됩니다 -> 직선 이동 목표(작업 공간·자세) 문제일 가능성이 큽니다.")
                ask("6번 관절을 원래대로 돌립니다")
                move_and_check(indy, "6축 복귀", q, joint=True)
            else:
                print("관절 이동도 안 됩니다 -> 로봇 상태(에러, 서보, Conty 모드) 문제일 가능성이 큽니다.")
    except KeyboardInterrupt:
        indy.stop_motion()
        print("\nCtrl+C: 로봇을 정지했습니다.")
        return

    print("\n1단계 시험(흡착) 끝. 위 출력 전체를 복사해서 알려 주세요.")


if __name__ == "__main__":
    main()
