"""R1~R3 공통 코드

- PLC      : MC 프로토콜(pymcprotocol)로 Q03UDV/UDE의 M/D/X/Y 번지를 읽고 쓴다
- FakePLC  : PLC 없이 시험할 때 쓰는 메모리 PLC
- Indy7    : 뉴로메카 Indy7 (Conty 3.3, IndyDCP3). 툴은 그리퍼(R2) 또는 흡착(R1, R3)
- FakeRobot: 로봇 없이 시험할 때 동작을 화면에 출력
- Station  : START를 기다렸다가 사이클 실행, 수동 버튼, 비상정지, 재개 처리

각 로봇 파일(r1.py ...)은 Station을 상속해 cycle()과 buttons()만 만든다.
"""
import sys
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

        self.ip, self.port = ip, port
        self.mc = pymcprotocol.Type3E(plctype="Q")
        self.mc.setaccessopt(commtype="binary")
        self.mc.connect(ip, port)

    def reconnect(self):
        """끊긴 연결을 버리고 새로 맺는다. PLC 쓰기·STOP/RUN 뒤에는 PLC가 옛 연결을 닫는다."""
        try:
            self.mc.close()
        except OSError:
            pass
        self.mc.connect(self.ip, self.port)

    def connected(self):
        return bool(getattr(self.mc, "_is_connected", True))

    def bit(self, dev):
        return self.mc.batchread_bitunits(headdevice=dev, readsize=1)[0] == 1

    def set_bit(self, dev, on):
        self.mc.batchwrite_bitunits(headdevice=dev, values=[1 if on else 0])

    def word(self, dev):
        return self.mc.batchread_wordunits(headdevice=dev, readsize=1)[0]

    def set_word(self, dev, value):
        self.mc.batchwrite_wordunits(headdevice=dev, values=[int(value)])

    def bits(self, dev, n):
        """dev부터 n개를 한 번에 읽는다 (화면 표시용)"""
        return self.mc.batchread_bitunits(headdevice=dev, readsize=n)

    def words(self, dev, n):
        return self.mc.batchread_wordunits(headdevice=dev, readsize=n)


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

    def _block(self, dev, n):
        base = 16 if dev[0] in "XYB" else 10            # X·Y·B 번지는 16진수
        return [int(self.mem.get(f"{dev[0]}{int(dev[1:], base) + i:{'X' if base == 16 else 'd'}}", 0)) for i in range(n)]

    bits = words = _block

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


class MirrorPLC:
    """로봇 PLC(main)는 그대로 쓰고, HMI와 주고받는 번지만 HMI PLC(.110)를 쓴다.
    HMI가 .110 하나에만 연결돼 있어서, 표시값은 .110에 올리고 버튼은 .110에서 읽는다.

    words : .110에도 같이 쓰는 D 번지 (표시값). 읽기는 main에서 한다.
    bits  : .110에서 읽는 HMI 버튼 (수동 권한, 수동 버튼). 핸드셰이크(M400~ 등)는 main만 쓴다.
    .110이 끊겨도 로봇은 멈추지 않는다. 버튼은 안 눌린 것으로 보고, 10초마다 다시 연결한다."""

    RETRY = 10.0

    def __init__(self, main, hmi_ip, hmi_port, words, bits=()):
        self.main = main
        self.ip, self.port = hmi_ip, hmi_port
        self.words = set(words)
        self.bits = set(bits)
        self.hmi = None
        self.down_at = None
        self._connect()
        self.sync()

    def _connect(self):
        try:
            self.hmi = PLC(self.ip, self.port)
            self.down_at = None
            print(f"HMI PLC {self.ip}:{self.port} 연결 - 워드 {len(self.words)}개 같이 씀, 버튼 {len(self.bits)}개 읽음")
        except Exception as e:
            self.hmi = None
            self.down_at = time.time()
            print(f"!! HMI PLC {self.ip}:{self.port} 연결 실패 ({e}). 로봇은 계속 돌고 {self.RETRY:.0f}초마다 재시도")

    def _alive(self):
        """연결돼 있으면 True. 끊겼으면 RETRY초마다 다시 연결하고 값을 맞춘다"""
        if self.hmi is None:
            if time.time() - self.down_at < self.RETRY:
                return False
            self._connect()
            if self.hmi is None:
                return False
            self.sync()                    # 끊긴 동안 바뀐 값까지 다시 맞춘다
        return self.hmi is not None

    def _lost(self, what, e):
        print(f"!! HMI PLC {what} 실패 ({e}). {self.RETRY:.0f}초 뒤 재연결")
        self.hmi = None
        self.down_at = time.time()

    def _hmi_write(self, dev, value):
        if not self._alive():
            return
        try:
            self.hmi.set_word(dev, value)
        except Exception as e:
            self._lost(f"쓰기 {dev}", e)

    def _hmi_bit(self, dev):
        if not self._alive():
            return False                   # 끊겼으면 버튼은 안 눌린 것으로 본다
        try:
            return self.hmi.bit(dev)
        except Exception as e:
            self._lost(f"읽기 {dev}", e)
            return False

    def sync(self):
        """main의 현재 값을 .110에 한 번에 맞춘다 (시작할 때, 재연결할 때)"""
        if self.hmi is None:
            return
        try:
            for dev in sorted(self.words):
                self.hmi.set_word(dev, self.main.word(dev))
        except Exception as e:
            print(f"!! HMI PLC 동기화 실패 ({e})")
            self.hmi = None
            self.down_at = time.time()

    def bit(self, dev):
        if dev in self.bits:
            return self._hmi_bit(dev)
        return self.main.bit(dev)

    def word(self, dev):
        return self.main.word(dev)

    def set_bit(self, dev, on):
        self.main.set_bit(dev, on)

    def set_word(self, dev, value):
        self.main.set_word(dev, value)
        if dev in self.words:
            self._hmi_write(dev, value)


# ---------------------------------------------------------------- 로봇
class Indy7:
    """뉴로메카 Indy7. pose = (x, y, z, u, v, w) mm / deg, 로봇 베이스 기준.
    speed = vel_ratio 1~100 %

    tool = "gripper": 공압 그리퍼. do_close / do_open 두 신호를 반대로 낸다 (R2: DO1 닫기, DO0 열기)
    tool = "vacuum" : 흡착. vac_do = 진공 ON, blow_do = 해제/파기 (없으면 None),
                      blow_time = 숫자면 놓을 때 그 시간만 해제 신호를 켰다 끈다 (파기 펄스)
                                  None이면 해제 신호를 계속 켜 둔다 (흡착과 항상 반대, Conty CLOSE/OPEN 방식)
                      vac_di = 진공 확인 스위치가 물린 로봇 DI (없으면 None)"""

    OP_IDLE, OP_MOVING = 5, 6          # 1단계 시험에서 확인한 값
    OP_NAMES = {0: "시스템 꺼짐", 1: "시스템 켜짐", 2: "위반(VIOLATE)", 3: "복구 중(HARD)",
                4: "복구 중(SOFT)", 5: "대기", 6: "이동 중", 7: "직접교시", 8: "충돌 감지(COLLISION)",
                9: "정지 후 꺼짐"}
    ACC = 30                           # 가속도 비율 %. 100이면 흡착 툴에서 충돌 감지가 걸렸다 (op_state 8)

    def __init__(self, ip, tool="gripper", do_close=1, do_open=0,
                 vac_do=0, blow_do=None, blow_time=0.2, vac_di=None):
        from neuromeka import IndyDCP3
        from neuromeka.enums import DigitalState

        self.indy = IndyDCP3(robot_ip=ip, index=0)
        self.ON, self.OFF = DigitalState.ON, DigitalState.OFF
        self.tool = tool
        self.do_close, self.do_open = do_close, do_open
        self.vac_do, self.blow_do, self.blow_time, self.vac_di = vac_do, blow_do, blow_time, vac_di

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
                st = int(self.indy.get_robot_data()["op_state"])
                raise StationError(9, f"로봇 상태 {st} {self.OP_NAMES.get(st, '')} - Conty에서 확인 후 복구")
            time.sleep(0.05)
        raise StationError(3, "로봇 이동 시간 초과")

    def move_l(self, pose, speed):
        self.indy.movel(ttarget=list(pose), vel_ratio=speed, acc_ratio=self.ACC)
        self._wait()

    def move_j(self, pose, speed):
        # IndyDCP3에는 작업 좌표 목표의 관절 보간 이동이 없어 빠른 직선 이동으로 대신한다
        self.move_l(pose, speed)

    def grip(self, close):
        """True = 잡기 (그리퍼 닫기 / 진공 ON), False = 놓기 (그리퍼 열기 / 진공 OFF + 파기)"""
        on, off = self.ON, self.OFF
        if self.tool == "vacuum":
            steady = self.blow_do is not None and self.blow_time is None
            sig = [{"address": self.vac_do, "state": on if close else off}]
            if self.blow_do is not None:
                sig.append({"address": self.blow_do, "state": off if close or not steady else on})
            self.indy.set_do(sig)
            if not close and self.blow_do is not None and not steady:   # 진공을 끊고 잠깐 불어 떼어 낸다
                self.indy.set_do([{"address": self.blow_do, "state": on}])
                time.sleep(self.blow_time)
                self.indy.set_do([{"address": self.blow_do, "state": off}])
            return
        self.indy.set_do([
            {"address": self.do_close, "state": on if close else off},
            {"address": self.do_open, "state": off if close else on},
        ])

    def holding(self):
        """흡착 진공 확인 스위치가 로봇 DI에 있으면 True/False, 없으면 None (확인 불가)"""
        if self.tool != "vacuum" or self.vac_di is None:
            return None
        sig = list(self.indy.get_di().values())[0]
        return any(x["address"] == self.vac_di and int(x["state"]) == 1 for x in sig)

    def stop(self):
        self.indy.stop_motion()

    def pose(self):
        """지금 툴 위치 (x, y, z, u, v, w)"""
        return tuple(self.indy.get_robot_data()["p"])

    def ok(self):
        return int(self.indy.get_robot_data()["op_state"]) in (self.OP_IDLE, self.OP_MOVING)


class FakeRobot:
    """로봇 없이 시험할 때: 움직이는 대신 화면에 출력"""

    last = None                        # 마지막으로 보낸 목표 위치 (가짜 '지금 위치')

    def move_l(self, pose, speed):
        print(f"    [로봇] 직선 이동 -> {fmt(pose)}  속도 {speed}%")
        self.last = tuple(pose)

    def move_j(self, pose, speed):
        print(f"    [로봇] 빠른 이동 -> {fmt(pose)}  속도 {speed}%")
        self.last = tuple(pose)

    def pose(self):
        return self.last

    def grip(self, close):
        print(f"    [로봇] {'잡기' if close else '놓기'}")

    def holding(self):
        return None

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
def stop_on_close():
    """콘솔 창을 닫아도 Ctrl+C와 같은 정리(로봇 정지, READY·BUSY OFF)를 하게 한다. 윈도우가 기다려 주는 시간은 약 5초."""
    if sys.platform != "win32":
        return
    import _thread
    import atexit
    import ctypes
    import threading
    done = threading.Event()
    atexit.register(done.set)

    def closing(event):
        if event not in (2, 5, 6):                   # 창 닫기, 로그오프, 종료. Ctrl+C는 원래대로
            return False
        _thread.interrupt_main()
        done.wait(4.5)
        return True

    try:
        stop_on_close.keep = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)(closing)   # 지워지면 안 된다
        ctypes.windll.kernel32.SetConsoleCtrlHandler(stop_on_close.keep, 1)
    except Exception as e:  # noqa: BLE001 - 없어도 로봇은 돌아야 한다
        print(f"창 닫기 처리 없음: {e}")


BTN_MOVED_S = 0.2     # 버튼 동작이 이보다 오래 걸리면 로봇이 움직인 것으로 보고, 그동안 눌린 버튼은 버린다
BTN_CLEAR_S = 0.5        # HMI 버튼을 처리한 뒤 이 시간이 지나도 켜져 있으면 로봇이 끈다


class Station:
    name = "station"
    perm = None          # 수동 권한 번지 (R1 M203, R2 M244, R3 M266)
    step_dev = None      # 단계 번호 번지 (R1 D201, R2 D251)
    run_dev = "M101"     # 운전 중 번지. 이 비트가 1일 때만 새 사이클 시작
    emg_dev = "M300"     # 비상정지 번지. 없으면 None
    always = ()          # 로봇을 움직이지 않는 버튼 (교체·비움 확인, 정지): 수동 권한 없이도 받는다
    during = ()          # 사이클 중에 눌러도 끝난 뒤 받는 버튼 (공정 정지). 나머지는 drop_stale()이 버린다
    retreat_on_error = False   # True면 에러로 멈출 때 위로 똑바로 빠진 뒤 홈으로 간다
    retreat_lift = 90          # 그때 위로 올리는 높이 mm
    retreat_speed = 10         # 그때 속도 % (배율 적용 전)

    def __init__(self, plc, robot, hs, home, speed_scale=1.0, z_offset=0.0):
        self.plc, self.robot, self.hs, self.home = plc, robot, hs, home
        self.speed_scale = speed_scale   # 모든 속도에 곱함 (처음엔 0.2~0.3)
        self.z_offset = z_offset         # 허공 운전: 대기 위치를 뺀 모든 좌표를 이만큼(mm) 띄운다
        self.resume_step = 1             # 다음 사이클을 몇 단계부터 시작할지
        self.paused = False              # HMI '공정 정지' 뒤에는 '재개'까지 START를 받지 않음
        self.prev = {}                   # 버튼 이전 상태
        self.handled = {}                # 처리한 버튼: 번지 -> 처리한 시각 (BTN_CLEAR_S 뒤에 로봇이 끔)

    # ---- 각 로봇 파일에서 만드는 부분
    def cycle(self, start):
        """한 사이클. 결과 코드를 돌려준다: 1 = 정상(PASS 후보), 2 = NG 처리.
        None을 돌려주면 1로 본다. 실패는 StationError로 알린다."""
        raise NotImplementedError

    def buttons(self):
        return {}

    def on_button(self, dev, result, reason=""):
        """HMI 버튼을 처리한 뒤 기록용. result: done / blocked / failed. 예외를 내지 않게 만든다"""

    def on_error(self, e):
        """ERROR를 켜기 전에 HMI 알람 비트 같은 것을 쓰는 곳"""

    # ---- 로봇 동작 (속도 배율 적용)
    def speed(self, s):
        return max(1, min(100, round(s * self.speed_scale)))

    def target(self, pose):
        return pose if pose == self.home or not self.z_offset else up(pose, self.z_offset)

    def move_j(self, pose, speed=50):
        self.robot.move_j(self.target(pose), self.speed(speed))

    def move_l(self, pose, speed=50):
        self.robot.move_l(self.target(pose), self.speed(speed))

    def holding(self, plc_dev=None):
        """집었는지 확인: PLC 센서 번지 -> 로봇 DI(흡착 진공 스위치) 순. 둘 다 없으면 True(확인 불가)"""
        if plc_dev:
            return self.plc.bit(plc_dev)
        h = self.robot.holding()
        return True if h is None else h

    def retreat(self):
        """에러로 멈췄을 때: 지금 위치에서 위로 똑바로 빠진 뒤 홈으로 간다.
        충돌·위반 상태라 로봇이 움직일 수 없으면 그대로 둔다. 잡고 있던 것은 놓지 않는다."""
        try:
            if not self.robot.ok():
                print(f"  {self.name} 로봇이 움직일 수 없는 상태 - 그 자리에 둡니다 (Conty에서 복구 후 HMI 복구 위치 이동)")
                return
            p = self.robot.pose()
            sp = self.speed(self.retreat_speed)
            if p is not None:
                print(f"  {self.name} 에러 후 위로 {self.retreat_lift} mm 빠짐")
                self.robot.move_l(up(p, self.retreat_lift), sp)
            print(f"  {self.name} 홈으로 복귀")
            self.robot.move_j(self.home, sp)
        except Exception as e:                      # 복귀 실패는 원래 에러를 가리지 않게 알리기만 한다
            print(f"  {self.name} 복귀 실패: {e}")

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

    def permitted(self, dev):
        return dev in self.always or self.plc.bit(self.perm)

    def drop_stale(self):
        """DONE·ERROR를 켜기 직전과 비상정지가 풀린 직후: 그동안 켜진 버튼은 하지 않고 '막힘'으로 남긴다.
        그대로 두면 에러 전에 누른 재개·이동이 에러 뒤에 저절로 움직이고, 비움 확인이 방금 놓은 것까지 0으로 만든다."""
        if not self.perm:
            return
        for dev in self.buttons():
            if dev in self.during or not self.pressed(dev):
                continue
            self.handled[dev] = time.time()
            print(f"  HMI 버튼 {dev} 막힘: 로봇 동작·비상정지 중에 눌림")
            self.on_button(dev, "blocked", "로봇 동작·비상정지 중에 눌림, 다시 누르세요")

    def manual(self):
        """HMI 버튼. 사이클 사이에 누른 것만 처리하고, BTN_CLEAR_S 뒤에 로봇이 끈다.
        사이클·비상정지 중에 누른 것은 drop_stale()이 버리고 다시 누르라고 알린다.
        바로 끄지 않는 것은 허브(0.1초마다 읽음)가 누른 것을 기록할 시간을 주기 위해서다."""
        if not self.perm:
            return
        for dev, action in self.buttons().items():
            first = dev not in self.prev
            pressed = self.pressed(dev)
            if not pressed:
                at = self.handled.get(dev)
                if at is not None and (not self.prev[dev] or time.time() - at > BTN_CLEAR_S):
                    if self.prev[dev]:
                        self.plc.set_bit(dev, False)
                    del self.handled[dev]
                continue
            self.handled[dev] = time.time()
            if dev not in self.always and (first or not self.permitted(dev)):
                # 켜기 전부터 눌려 있던 동작 버튼은 하지 않는다 (누른 사람이 지금 있는지 모름)
                why = "프로그램 켜기 전에 눌림" if first else f"수동 권한 {self.perm} 꺼짐"
                print(f"  HMI 버튼 {dev} 막힘: {why}")
                self.on_button(dev, "blocked", why)
                continue
            print(f"  HMI 버튼 {dev}")
            t0 = time.time()
            try:
                action()
                self.on_button(dev, "done")
            except StationError as e:
                print("  수동 동작 실패:", e)
                self.on_button(dev, "failed", str(e))
            if time.time() - t0 > BTN_MOVED_S:       # 홈 이동 중에 누른 재개·그리퍼가 도착하자마자 실행되지 않게
                self.drop_stale()
                return

    # ---- 메인 루프
    def run(self, max_cycles=None, keep_going=None):
        """keep_going: 사이클 사이마다 부르는 함수. False면 (하던 사이클은 끝낸 뒤) 루프를 끝낸다 (r1_console.py 정지 버튼).
        Ctrl+C·창 닫기로 끝나면 self.interrupted = True"""
        hs = self.hs
        self.interrupted = False
        stop_on_close()
        print(f"{self.name} 시작. 대기 위치로 이동")
        if self.z_offset:
            print(f"  허공 운전: 집기·놓기 좌표를 {self.z_offset:g} mm 띄워서 움직입니다")
        self.move_j(self.home, 30)
        done = 0
        try:
            while (max_cycles is None or done < max_cycles) and (keep_going is None or keep_going()):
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
                    self.drop_stale()
        except KeyboardInterrupt:
            print("\nCtrl+C: 로봇 정지")
            self.interrupted = True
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
            self.drop_stale()
            if hs.get("RESULT"):
                self.plc.set_word(hs["RESULT"], result)   # DONE보다 먼저 써 둔다
            self.plc.set_bit(hs["DONE"], True)
            print(f"{self.name} 사이클 완료 -> DONE (결과 {result})")
        except StationError as e:
            print(f"{self.name} 에러 {e.code}: {e}")
            self.remember_step()
            if self.retreat_on_error:
                self.retreat()
            self.drop_stale()                        # ERROR가 켜진 뒤에 누른 것은 정상으로 받는다
            self.on_error(e)
            self.plc.set_word(hs["CODE"], e.code)
            self.plc.set_bit(hs["ERROR"], True)
        finally:
            self.plc.set_bit(hs["BUSY"], False)
        # PLC 래더는 DONE 또는 ERROR를 보면 START를 끈다
        self.wait(hs["START"], on=False, timeout=None)
        self.plc.set_bit(hs["DONE"], False)
