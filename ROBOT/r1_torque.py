"""R1 충돌 여유 기록 (덧붙임, 읽기만): 동작마다 로봇이 느낀 바깥 힘(tau_ext, 관절 6개)의 최대값을 남긴다.

왜: 속도를 올리면 부딪히지 않아도 바깥 힘이 커져 충돌 알람이 뜬다 (12/18~19 J5 알람, Conty에 J5 약 9.9).
어느 동작이 알람 기준에 얼마나 가까운지 보고, 그 동작만 느리게 두거나 속도를 정한다.

  logs/r1_torque.csv  한 줄 = 이동 한 번: 시각, 슬롯, 동작(목표 좌표·속도 %), 걸린 초, J1~J6 |tau_ext| 최대, 가장 큰 관절
                      충돌(op_state 8)이 나면 그때의 값도 한 줄 (move = COLLISION)
  하우징이 끝날 때마다 화면에 관절별 최대와 그 동작을 출력

로봇 연결에 따로 묻는 것: get_control_state()(0.05초마다, 따로 스레드)와 get_robot_data()(충돌 확인). 실패하면 기록만 멈추고
로봇 동작·PLC는 그대로다. r1_qr_plc.py / r1_console.py가 실제 로봇일 때 켠다 (--no-torque-log로 끔).
"""
import threading
import time
from datetime import datetime
from pathlib import Path

SAMPLE_S = 0.05
FILE = Path(__file__).resolve().parent / "logs" / "r1_torque.csv"
HEAD = "time,housing,slot,move,speed,secs,J1,J2,J3,J4,J5,J6,max_joint\n"


class TorqueLog:
    def __init__(self, indy, file=FILE):
        self.indy, self.file = indy, Path(file)
        self.lock = threading.Lock()
        self.label, self.speed, self.t0, self.seg_slot = "대기", 0, time.time(), 0
        self.peak = [0.0] * 6
        self.housing = self.slot = 0
        self.cycle_peak = [(0.0, "")] * 6       # 이번 하우징: 관절별 (최대, 그 동작)
        self.error, self._stop = "", False
        self.file.parent.mkdir(parents=True, exist_ok=True)
        if not self.file.exists():
            self.file.write_text(HEAD, encoding="utf-8")
        threading.Thread(target=self._loop, name="torque-log", daemon=True).start()

    # ---- sampling thread
    def _loop(self):
        n = 0
        while not self._stop:
            try:
                tau = [abs(float(x)) for x in self.indy.get_control_state()["tau_ext"]][:6]
                with self.lock:
                    self.peak = [max(a, b) for a, b in zip(self.peak, tau)]
                n += 1
                if n % 4 == 0 and int(self.indy.get_robot_data()["op_state"]) == 8:
                    with self.lock:
                        peak, label, slot, t0 = list(self.peak), self.label, self.seg_slot, self.t0
                    self._write(f"COLLISION ({label})", slot, 0, time.time() - t0, peak)
                    print(f"  충돌 감지: {label} 중, 바깥 힘 " + " ".join(f"J{i + 1} {p:.1f}" for i, p in enumerate(peak)))
                    while not self._stop and int(self.indy.get_robot_data()["op_state"]) == 8:
                        time.sleep(0.5)
                self.error = ""
            except Exception as e:  # noqa: BLE001 - 기록만 쉰다
                if not self.error:
                    self.error = f"{type(e).__name__}: {e}"
                    print(f"  충돌 여유 기록 쉼: {self.error}")
                time.sleep(1.0)
            time.sleep(SAMPLE_S)

    # ---- segments (main thread)
    def segment(self, label, speed):
        """지금까지의 구간을 한 줄로 쓰고 새 구간 시작"""
        now = time.time()
        with self.lock:
            peak, old, sp, t0, slot = self.peak, self.label, self.speed, self.t0, self.seg_slot
            self.peak, self.label, self.speed, self.t0, self.seg_slot = [0.0] * 6, label, speed, now, self.slot
        if old == "대기":
            return
        self.cycle_peak = [c if c[0] >= p else (p, old) for c, p in zip(self.cycle_peak, peak)]
        self._write(old, slot, sp, now - t0, peak)

    def _write(self, label, slot, speed, secs, peak):
        j = max(range(6), key=lambda i: peak[i])
        try:
            with self.file.open("a", encoding="utf-8") as f:
                f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S},{self.housing},{slot},{label},{speed},{secs:.1f},"
                        + ",".join(f"{p:.2f}" for p in peak) + f",J{j + 1}\n")
        except OSError as e:
            print(f"  충돌 여유 기록 실패: {e}")

    def on_move(self, pose, speed):
        self.segment("(" + " ".join(f"{v:.0f}" for v in pose[:3]) + ")", speed)

    def on_cycle(self, *_a):
        self.housing += 1
        self.cycle_peak = [(0.0, "")] * 6

    def on_cycle_end(self, *_a):
        self.segment("대기", 0)
        top = sorted(range(6), key=lambda i: -self.cycle_peak[i][0])[:3]
        print("  충돌 여유 (바깥 힘 최대, 큰 순): "
              + " · ".join(f"J{i + 1} {self.cycle_peak[i][0]:.1f} {self.cycle_peak[i][1]}" for i in top)
              + f"  (자세히 {self.file.name})")

    def close(self):
        self._stop = True


def attach(station):
    """r1_qr_plc.py가 부름: 실제 로봇(robot.indy)이 있을 때만. 돌려준 TorqueLog는 끌 때 close()"""
    indy = getattr(station.robot, "indy", None)
    if indy is None:
        return None
    t = TorqueLog(indy)
    qr = station.qr

    def wrap(obj, name, before=None, after=None):
        real = getattr(obj, name)

        def call(*a, **kw):
            if before:
                try:
                    before(*a, **kw)
                except Exception:  # noqa: BLE001
                    pass
            try:
                return real(*a, **kw)
            finally:
                if after:
                    try:
                        after(*a, **kw)
                    except Exception:  # noqa: BLE001
                        pass
        setattr(obj, name, call)

    wrap(qr, "move_l", lambda pose, speed, **kw: t.on_move(pose, qr.sp(speed)))
    wrap(qr, "move_j", lambda pose, speed: t.on_move(pose, getattr(qr, "turn_sp", qr.sp)(speed)))   # 실제로 낸 속도
    wrap(qr, "scan", lambda *a, **kw: t.segment("QR 읽기·회전", 0))    # 회전은 move_l을 거치지 않는다
    wrap(station, "one_slot", lambda n: setattr(t, "slot", n))
    wrap(station, "cycle", t.on_cycle, t.on_cycle_end)
    print(f"충돌 여유 기록: {FILE}")
    return t
