"""R1~R3 공통 코드

- PLC      : MC 프로토콜(pymcprotocol)로 Q03UDV/UDE의 M/D/X/Y 번지를 읽고 쓴다
- FakePLC  : PLC 없이 시험할 때 쓰는 메모리 PLC
- Indy7    : 뉴로메카 Indy7 (Conty 3.3, IndyDCP3)
- FakeRobot: 로봇 없이 시험할 때 동작을 화면에 출력
- Station  : START를 기다렸다가 사이클 실행, 수동 버튼, 비상정지, 재개 처리

각 로봇 파일(r1.py ...)은 Station을 상속해 cycle()과 buttons()만 만든다.
"""
import time


# ---------------------------------------------------------------- 에러
class StationError(Exception):
    """작업 실패. code는 PLC 에러 코드 워드에 쓴다.
    1 = 파지 실패, 2 = 트레이/매거진 없음, 3 = 타임아웃, 9 = 로봇 에러"""

    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


class EmergencyStop(Exception):
    pass


# ---------------------------------------------------------------- PLC
class PLC:
    """Q03UDE 내장 이더넷, MC 프로토콜 3E 프레임(바이너리)"""

    def __init__(self, ip, port):
        import pymcprotocol

        self.mc = pymcprotocol.Type3E(plctype="Q")
        self.mc.setaccessopt(commtype="binary")
        self.mc.connect(ip, port)

    def bit(self, dev):
        return self.mc.batchread_bitunits(headdevice=dev, readsize=1)[0] == 1

    def set_bit(self, dev, on):
        self.mc.batchwrite_bitunits(headdevice=dev, values=[1 if on else 0])

    def word(self, dev):
        return self.mc.batchread_wordunits(headdevice=dev, readsize=1)[0]

    def set_word(self, dev, value):
        self.mc.batchwrite_wordunits(headdevice=dev, values=[int(value)])


class FakePLC:
    """PLC 없이 시험할 때 쓰는 메모리 PLC. 값이 바뀌면 화면에 출력한다.
    on_set(plc, dev, value)를 주면 쓰기마다 호출된다 (PLC 래더 흉내용)."""

    def __init__(self, init=None, on_set=None):
        self.mem = dict(init or {})
        self.on_set = on_set

    def bit(self, dev):
        return bool(self.mem.get(dev, 0))

    def word(self, dev):
        return int(self.mem.get(dev, 0))

    def set_bit(self, dev, on):
        self._set(dev, 1 if on else 0)

    def set_word(self, dev, value):
        self._set(dev, int(value))

    def _set(self, dev, value):
        if self.mem.get(dev) != value:
            print(f"    [PLC] {dev} = {value}")
        self.mem[dev] = value
        if self.on_set:
            self.on_set(self, dev, value)


# ---------------------------------------------------------------- 로봇
class Indy7:
    """뉴로메카 Indy7. pose = (x, y, z, u, v, w) mm / deg, 로봇 베이스 기준.
    speed = vel_ratio 1~100 %"""

    OP_IDLE, OP_MOVING = 5, 6          # 1단계 시험에서 확인한 값

    def __init__(self, ip, do_close=1, do_open=0):
        from neuromeka import IndyDCP3
        from neuromeka.enums import DigitalState

        self.indy = IndyDCP3(robot_ip=ip, index=0)
        self.ON, self.OFF = DigitalState.ON, DigitalState.OFF
        self.do_close, self.do_open = do_close, do_open

    def _wait(self, timeout=60):
        """이동 명령은 바로 돌아오므로 도착할 때까지 기다린다"""
        t0 = time.time()
        while time.time() - t0 < 1.0:              # 움직이기 시작할 때까지 (짧은 이동은 건너뜀)
            if self.indy.get_motion_data()["is_in_motion"]:
                break
            time.sleep(0.02)
        end = time.time() + timeout
        while time.time() < end:
            m = self.indy.get_motion_data()
            if m["is_target_reached"] and not m["is_in_motion"]:
                return
            if not self.ok():
                raise StationError(9, "로봇이 정지 또는 에러 상태")
            time.sleep(0.05)
        raise StationError(3, "로봇 이동 시간 초과")

    def move_l(self, pose, speed):
        self.indy.movel(ttarget=list(pose), vel_ratio=speed, acc_ratio=100)
        self._wait()

    def move_j(self, pose, speed):
        # IndyDCP3에는 작업 좌표 목표의 관절 보간 이동이 없어 빠른 직선 이동으로 대신한다
        self.move_l(pose, speed)

    def grip(self, close):
        on, off = self.ON, self.OFF
        self.indy.set_do([
            {"address": self.do_close, "state": on if close else off},
            {"address": self.do_open, "state": off if close else on},
        ])

    def stop(self):
        self.indy.stop_motion()

    def ok(self):
        return int(self.indy.get_robot_data()["op_state"]) in (self.OP_IDLE, self.OP_MOVING)


class FakeRobot:
    """로봇 없이 시험할 때: 움직이는 대신 화면에 출력"""

    def move_l(self, pose, speed):
        print(f"    [로봇] 직선 이동 -> {fmt(pose)}  속도 {speed}%")

    def move_j(self, pose, speed):
        print(f"    [로봇] 빠른 이동 -> {fmt(pose)}  속도 {speed}%")

    def grip(self, close):
        print(f"    [로봇] 그리퍼 {'닫기' if close else '열기'}")

    def stop(self):
        print("    [로봇] 정지")

    def ok(self):
        return True


# ---------------------------------------------------------------- 좌표 도우미
def fmt(pose):
    return "(" + ", ".join(f"{v:.1f}" for v in pose) + ")"


def up(pose, dz):
    """pose에서 z만 dz mm 올린 위치"""
    x, y, z, u, v, w = pose
    return (x, y, z + dz, u, v, w)


def grid_pose(p0, idx, cols, pitch_row, pitch_col):
    """트레이 1번 칸 p0 기준 idx번째(1부터) 칸 위치.
    pitch_row = 다음 줄로 갈 때 (dx, dy), pitch_col = 다음 칸으로 갈 때 (dx, dy)"""
    r, c = divmod(idx - 1, cols)
    x, y, z, u, v, w = p0
    return (x + r * pitch_row[0] + c * pitch_col[0],
            y + r * pitch_row[1] + c * pitch_col[1], z, u, v, w)


# ---------------------------------------------------------------- 스테이션
class Station:
    name = "station"
    perm = None          # 수동 권한 번지 (R1 M203, R2 M244, R3 M266)
    step_dev = None      # 단계 번호 번지 (R1 D201, R2 D251)
    run_dev = "M101"     # 운전 중 번지. 이 비트가 1일 때만 새 사이클 시작
    emg_dev = "M300"     # 비상정지 번지. 없으면 None

    def __init__(self, plc, robot, hs, home, speed_scale=1.0):
        self.plc, self.robot, self.hs, self.home = plc, robot, hs, home
        self.speed_scale = speed_scale   # 모든 속도에 곱함 (처음엔 0.2~0.3)
        self.resume_step = 1             # 다음 사이클을 몇 단계부터 시작할지
        self.paused = False              # HMI '공정 정지' 뒤에는 '재개'까지 START를 받지 않음
        self.prev = {}                   # 버튼 이전 상태

    # ---- 각 로봇 파일에서 만드는 부분
    def cycle(self, start):
        """한 사이클. 결과 코드를 돌려준다: 1 = 정상(PASS 후보), 2 = NG 처리.
        None을 돌려주면 1로 본다. 실패는 StationError로 알린다."""
        raise NotImplementedError

    def buttons(self):
        return {}

    # ---- 로봇 동작 (속도 배율 적용)
    def speed(self, s):
        return max(1, min(100, round(s * self.speed_scale)))

    def move_j(self, pose, speed=50):
        self.robot.move_j(pose, self.speed(speed))

    def move_l(self, pose, speed=50):
        self.robot.move_l(pose, self.speed(speed))

    # ---- PLC 도우미
    def wait(self, dev, on=True, timeout=10.0):
        """dev가 on이 될 때까지 기다림. timeout=None이면 끝없이. 비상정지면 중단"""
        end = None if timeout is None else time.time() + timeout
        while end is None or time.time() < end:
            if self.emg_dev and self.plc.bit(self.emg_dev):
                raise EmergencyStop()
            if self.plc.bit(dev) == on:
                return
            time.sleep(0.05)
        raise StationError(3, f"{dev} 대기 시간 초과")

    def step(self, n):
        if self.step_dev:
            self.plc.set_word(self.step_dev, n)
        print(f"  {self.name} 단계 {n}")

    def remember_step(self):
        """멈춘 단계를 기억해 두고 다음 사이클을 거기서 시작"""
        if self.step_dev:
            self.resume_step = max(1, self.plc.word(self.step_dev))
        print(f"  {self.name} 다음 사이클은 단계 {self.resume_step}부터")

    def resume(self):
        """HMI '재개 단계 확인': ERROR를 풀어 PLC가 START를 다시 낼 수 있게 하고,
        멈춘 단계부터 다시 시작한다 (래더 START 조건에 'ERROR 아님'이 있기 때문)"""
        self.remember_step()
        self.paused = False
        self.plc.set_word(self.hs["CODE"], 0)
        self.plc.set_bit(self.hs["ERROR"], False)
        print(f"  {self.name} 재개: ERROR 해제")

    def pause(self):
        """HMI '공정 정지': 지금 하던 사이클은 끝내고 다음 START는 받지 않는다"""
        self.paused = True
        print(f"  {self.name} 공정 정지: 재개를 누를 때까지 대기")

    def pressed(self, dev):
        now = self.plc.bit(dev)
        was = self.prev.get(dev, False)
        self.prev[dev] = now
        return now and not was

    def manual(self):
        if self.perm and self.plc.bit(self.perm):
            for dev, action in self.buttons().items():
                if self.pressed(dev):
                    print(f"  수동 버튼 {dev}")
                    try:
                        action()
                    except StationError as e:
                        print("  수동 동작 실패:", e)

    # ---- 메인 루프
    def run(self, max_cycles=None):
        hs = self.hs
        print(f"{self.name} 시작. 대기 위치로 이동")
        self.move_j(self.home, 30)
        done = 0
        try:
            while max_cycles is None or done < max_cycles:
                try:
                    self.plc.set_bit(hs["READY"], self.robot.ok())
                    if self.emg_dev and self.plc.bit(self.emg_dev):
                        raise EmergencyStop()
                    self.manual()
                    running = self.run_dev is None or self.plc.bit(self.run_dev)
                    if running and not self.paused and self.plc.bit(hs["START"]):
                        self.do_cycle()
                        done += 1
                    else:
                        time.sleep(0.05)
                except EmergencyStop:
                    print(f"  비상정지({self.emg_dev})")
                    self.robot.stop()
                    self.plc.set_bit(hs["BUSY"], False)
                    self.remember_step()
                    while self.emg_dev and self.plc.bit(self.emg_dev):
                        time.sleep(0.2)
        except KeyboardInterrupt:
            print("\nCtrl+C: 로봇 정지")
            self.robot.stop()
        finally:
            self.plc.set_bit(hs["READY"], False)
            self.plc.set_bit(hs["BUSY"], False)

    def do_cycle(self):
        hs = self.hs
        print(f"{self.name} 사이클 시작 (단계 {self.resume_step}부터)")
        self.plc.set_bit(hs["ERROR"], False)
        self.plc.set_word(hs["CODE"], 0)
        if hs.get("RESULT"):
            self.plc.set_word(hs["RESULT"], 0)
        self.plc.set_bit(hs["BUSY"], True)
        try:
            result = self.cycle(self.resume_step) or 1
            self.resume_step = 1
            if hs.get("RESULT"):
                self.plc.set_word(hs["RESULT"], result)   # DONE보다 먼저 써 둔다
            self.plc.set_bit(hs["DONE"], True)
            print(f"{self.name} 사이클 완료 -> DONE (결과 {result})")
        except StationError as e:
            print(f"{self.name} 에러 {e.code}: {e}")
            self.remember_step()
            self.plc.set_word(hs["CODE"], e.code)
            self.plc.set_bit(hs["ERROR"], True)
        finally:
            self.plc.set_bit(hs["BUSY"], False)
        # PLC 래더는 DONE 또는 ERROR를 보면 START를 끈다
        self.wait(hs["START"], on=False, timeout=None)
        self.plc.set_bit(hs["DONE"], False)
