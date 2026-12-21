"""R1 J1(베이스) 충돌 원인 시험: 빈 손으로, 실제 운전과 같은 길(HOME 위 610 <-> 노랑 1번 위 610)을 관절 이동으로 오가며
속도·가속도마다 J1 바깥 힘(tau_ext) 최대를 잰다. 로봇이 움직인다: 주변을 비우고, 비상정지 손 닿는 곳에서.

    python r1_j1_test.py                          감도 1, 속도 10,16,24 x 가속 10,30
    python r1_j1_test.py --sens 3 --vel 16,24,30,40   감도 3에서 어디까지 되는지
    python r1_j1_test.py --note 호스풂           호스를 풀어 두고 같은 시험 (결과 줄에 메모)

읽는 법 (logs/r1_j1_test.csv, 끝에 표):
  - 가속도만 바꿨을 때 J1 최대가 크게 변함  -> 관성(무게·무게 중심) 문제: Conty 툴 무게·무게 중심을 실측으로
  - 속도만 바꿨을 때 크게 변함               -> 마찰·끌림: 호스·케이블이 베이스 돌 때 끌리는지 (호스를 풀어 다시 재 보면 확실)
  - 충돌이 나면 그 조합에서 멈추고 HOME으로 돌아간다 (Conty에서 복구한 뒤 다시)
"""
import argparse
import csv
import threading
import time
from datetime import datetime

import r1_qr
from common import fmt, up

OUT = r1_qr.HERE / "logs" / "r1_j1_test.csv"


def ik(indy, pose, q):
    """r1_qr.R1QR.joint_move와 같은 방법: 지금 관절값에서 조각내어 역기구학"""
    p0 = list(indy.get_control_data()["p"])
    for k in range(1, r1_qr.IK_STEPS + 1):
        pt = [p0[j] + (pose[j] - p0[j]) * k / r1_qr.IK_STEPS for j in range(3)] + list(pose[3:])
        r = indy.inverse_kin(pt, q)
        if not r.get("jpos"):
            raise SystemExit(f"역기구학 실패 {fmt(pose)}: {r.get('response')}")
        q = list(r["jpos"])
    return q


def swing(robot, q, vel, acc):
    """관절 목표 q로 이동하며 J1 |tau_ext| 최대, |qdot| 최대, 걸린 시간. 충돌이면 collided=True"""
    indy = robot.indy
    peak = {"tau": 0.0, "qd": 0.0, "all": [0.0] * 6}
    stop = threading.Event()

    def sample():
        while not stop.is_set():
            try:
                c = indy.get_control_state()
                tau = [abs(float(x)) for x in c["tau_ext"]]
                peak["all"] = [max(a, b) for a, b in zip(peak["all"], tau)]
                peak["tau"] = max(peak["tau"], tau[0])
                peak["qd"] = max(peak["qd"], abs(float(c["qdot"][0])))
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.02)

    th = threading.Thread(target=sample, daemon=True)
    th.start()
    t0 = time.time()
    collided = False
    try:
        indy.movej(jtarget=list(q), vel_ratio=vel, acc_ratio=acc)
        robot._wait()
    except Exception as e:  # noqa: BLE001 - 충돌(op 8)은 StationError
        collided = True
        print(f"    멈춤: {e}")
    finally:
        stop.set()
        th.join(1)
    return peak, time.time() - t0, collided


def main():
    ap = argparse.ArgumentParser(description="R1 J1 충돌 원인 시험 (빈 손, 실제 운전 길)")
    ap.add_argument("--robot", default=r1_qr.ROBOT_IP)
    ap.add_argument("--sens", type=int, default=r1_qr.COLL_SENS, help="시험 동안 충돌 감도 (끝나면 평소 값으로)")
    ap.add_argument("--vel", default="10,16,24", help="관절 이동 속도 %% 목록")
    ap.add_argument("--acc", default="10,30", help="가속도 %% 목록")
    ap.add_argument("--rep", type=int, default=1, help="조합마다 왕복 횟수")
    ap.add_argument("--note", default="", help="결과 줄에 남길 메모 (예: 호스풂)")
    a = ap.parse_args()
    vels = [int(x) for x in a.vel.split(",")]
    accs = [int(x) for x in a.acc.split(",")]

    robot = r1_qr.make_robot(a.robot)            # 대기 상태·툴 z 0·감도 확인
    qr = r1_qr.R1QR(robot, r1_qr.FakeCamera(), 0.4)
    indy = robot.indy
    print("HOME으로 (위로 빠진 뒤)")
    qr.safe_home()
    home = robot.pose()
    hx = (home[0] + r1_qr.HOME_EXIT_DX, home[1], r1_qr.HOME_TRAVEL_Z, *home[3:])
    print(f"HOME 앞 위 {fmt(hx)}")
    robot.move_l((hx[0], hx[1], home[2], *home[3:]), 16)
    robot.move_l(hx, 16)
    q_home = list(indy.get_control_data()["q"])
    y1 = r1_qr.cell_pose("yellow", 1)
    tgt = (y1[0], y1[1], r1_qr.HOME_TRAVEL_Z, *y1[3:])
    q_tray = ik(indy, tgt, q_home)
    print(f"오갈 길: J1 {q_home[0]:.1f}° <-> {q_tray[0]:.1f}° (노랑 1번 위 {r1_qr.HOME_TRAVEL_Z:g})")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    new = not OUT.exists()
    rows = []
    r1_qr.set_coll_sens(robot, a.sens)
    try:
        with OUT.open("a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["time", "note", "sens", "vel", "acc", "dir", "secs", "J1_tau_max", "J1_qdot_max",
                            "J2", "J3", "J4", "J5", "J6", "collision"])
            for acc in accs:
                for vel in vels:
                    for _ in range(a.rep):
                        for name, q in (("트레이로", q_tray), ("HOME으로", q_home)):
                            peak, secs, hit = swing(robot, q, vel, acc)
                            row = [datetime.now().strftime("%H:%M:%S"), a.note, a.sens, vel, acc, name, f"{secs:.1f}",
                                   f"{peak['tau']:.1f}", f"{peak['qd']:.2f}", *[f"{x:.1f}" for x in peak["all"][1:]], int(hit)]
                            w.writerow(row)
                            f.flush()
                            rows.append(row)
                            print(f"  감도 {a.sens} 속도 {vel:>3}% 가속 {acc:>3}% {name}: {secs:4.1f}초  J1 최대 {peak['tau']:5.1f}"
                                  f"  (J1 속도 {peak['qd']:.2f})" + ("  ** 충돌 **" if hit else ""))
                            if hit:
                                raise SystemExit("충돌: Conty에서 복구한 뒤 다시 (위 줄까지 기록됨)")
    finally:
        try:
            r1_qr.set_coll_sens(robot, r1_qr.COLL_SENS)
        except Exception as e:  # noqa: BLE001
            print(f"충돌 감도를 {r1_qr.COLL_SENS}로 되돌리지 못함 - Conty에서 확인: {e}")
        if robot.ok():
            try:
                robot.move_l(hx, 16)
                qr.safe_home()
            except Exception as e:  # noqa: BLE001
                print(f"HOME 복귀 실패 - Conty에서: {e}")

    print("\n표 (J1 바깥 힘 최대, 왕복 중 큰 값)        가속 " + "  ".join(f"{x:>6}" for x in accs))
    for vel in vels:
        vals = []
        for acc in accs:
            v = [float(r[7]) for r in rows if r[3] == vel and r[4] == acc]
            vals.append(f"{max(v):6.1f}" if v else "     -")
        print(f"  속도 {vel:>3}%" + " " * 30 + "  ".join(vals))
    print(f"자세히: {OUT}")


if __name__ == "__main__":
    main()
