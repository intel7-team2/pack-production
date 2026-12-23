"""
=============================================================================
Neuromeka Indy7 (1세대 Classic) 3대 멀티 로봇 & 컨베이어 실시간 통신 브릿지 서버 (IndyDCP3)
=============================================================================
개선 사항:
1. [컨트롤 박스 DO 출력 개선]:
   - 뉴로메카 IndyDCP3의 디지털 상태 protobuf enum:
     OFF_STATE = 0, ON_STATE = 1, UNUSED_STATE = 2
   - 제어기에 설정되지 않은 핀(DO 3~DO 15)에서 반환되는 'UNUSED_STATE' (값 2)를
     명확하게 OFF(0)으로 필터링하여, 실제 ON된 핀만 정밀하게 1로 출력.
   - I/O 제어 시 실시간 양방향 토글 및 동기화.

2. [3대 멀티 로봇 & 컨베이어 생산 라인 지원]:
   - 3대의 뉴로메카 Indy7 로봇(OP10 로딩, OP20 조립, OP30 언로딩)을 개별 IP로 동시 연결.
   - 단일 로봇 모드 및 3대 동시 연동 모드 완벽 호환.
   - WebSocket (ws://0.0.0.0:8765) 초고속 스트리밍 (25Hz) 지원.

3. [실제 로봇 미연결 시 가상 시뮬레이션 모드 자동 폴백]:
   - 실 로봇이 연결되지 않은 경우 가상 에뮬레이션 상태로 원활한 사전 테스트 지원.
=============================================================================
"""

import sys
import os
import json
import time
import asyncio
import inspect
import functools
import logging
import argparse
import threading
import webbrowser
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

logging.basicConfig(level=logging.INFO, format='[%(asctime)s][%(levelname)s] %(message)s')


def _patch_protobuf_message_to_dict():
    """protobuf >= 5.x 환경에서 neuromeka SDK의 including_default_value_fields 인자 호환 처리."""
    try:
        import google.protobuf
        from google.protobuf import json_format
        orig = json_format.MessageToDict
        if getattr(orig, "_indy_patched", False):
            return
        params = inspect.signature(orig).parameters
        if "including_default_value_fields" not in params and "always_print_fields_with_no_presence" in params:
            @functools.wraps(orig)
            def compat_message_to_dict(*args, **kwargs):
                if "including_default_value_fields" in kwargs:
                    val = kwargs.pop("including_default_value_fields")
                    kwargs.setdefault("always_print_fields_with_no_presence", val)
                return orig(*args, **kwargs)

            compat_message_to_dict._indy_patched = True
            json_format.MessageToDict = compat_message_to_dict
            logging.info(f"protobuf {google.protobuf.__version__} 감지 — neuromeka SDK MessageToDict 호환 패치 적용 완료")
    except Exception as e:
        logging.warning(f"protobuf 호환 패치 검사 중 예외 무시: {e}")


_patch_protobuf_message_to_dict()

try:
    from neuromeka import IndyDCP3
    from neuromeka.enums import StopCategory
    HAS_NEUROMEKA = True
except ImportError:
    HAS_NEUROMEKA = False
    class StopCategory:
        CAT0 = 0
        CAT1 = 1
        CAT2 = 2
    logging.warning("neuromeka 모듈이 설치되어 있지 않습니다. 가상 로봇 에뮬레이션 모드로 작동합니다. (pip install neuromeka)")

try:
    import websockets
    HAS_WEBSOCKETS = True
except ImportError:
    HAS_WEBSOCKETS = False
    logging.warning("websockets 모듈이 설치되어 있지 않습니다. (pip install websockets)")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_WS_HOST = "0.0.0.0"
DEFAULT_WS_PORT = 8765
DEFAULT_HTTP_HOST = "0.0.0.0"
DEFAULT_HTTP_PORT = 8080
STUDIO_HTML_FILE = "Neuromeka_Indy7_1stGen_Studio.html"
DEFAULT_ROBOT_IPS = ["192.168.0.100", "192.168.0.101", "192.168.0.102"]

# 5중 하드웨어 안전 인터록 기준
SAFE_JOINT_LIMITS = [(-170.0, 170.0)] * 5 + [(-210.0, 210.0)]
WRIST_SINGULARITY_DEG = 5.0
ELBOW_SINGULARITY_DEG = 8.0
MIN_VEL_RATIO = 5
MAX_VEL_RATIO = 50
DEFAULT_VEL_RATIO = 15
MIN_STEP_DELTA_DEG = 5.0
MAX_STEP_DELTA_DEG = 45.0
DEFAULT_STEP_DELTA_DEG = 30.0
SAFE_HOME_POSE = [0.0, 0.0, -90.0, 0.0, -90.0, 0.0]

OP_STATE_NAMES = {
    0: "SYSTEM_OFF",
    1: "SYSTEM_ON",
    2: "VIOLATE",
    3: "RECOVER_HARD",
    4: "RECOVER_SOFT",
    5: "IDLE",
    6: "MOVING",
    7: "TEACHING",
    8: "COLLISION",
    9: "STOP_AND_OFF",
    10: "COMPLIANCE",
    11: "BRAKE_CONTROL",
    12: "SYSTEM_RESET",
    13: "SYSTEM_SWITCH",
    14: "VIOLATE_HARD",
    15: "MANUAL_RECOVER",
    16: "TELE_OP",
}
FAULT_OP_STATES = {2, 3, 4, 8, 9, 14}


class StudioHTTPRequestHandler(SimpleHTTPRequestHandler):
    """스튜디오 HTML 및 정적 리소스를 제공하는 경량 HTTP 핸들러"""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def do_GET(self):
        clean_path = self.path.split('?', 1)[0]
        if clean_path in ("/", "/index.html"):
            self.path = "/" + STUDIO_HTML_FILE
        super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        super().end_headers()

    def log_request(self, code='-', size='-'):
        try:
            status_code = int(code)
        except (TypeError, ValueError):
            status_code = 0
        if status_code >= 400:
            self.log_message('"%s" %s %s', self.requestline, str(code), str(size))

    def log_message(self, format, *args):
        logging.warning("[HTTP] " + (format % args))


def start_http_server(host, preferred_port):
    """HTTP 서버를 구동하고 실제 바인딩된 포트와 서버 객체를 반환"""
    last_err = None
    for port in range(preferred_port, preferred_port + 11):
        try:
            server = ThreadingHTTPServer((host, port), StudioHTTPRequestHandler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            return server, port
        except OSError as e:
            last_err = e
            logging.warning(f"HTTP 포트 {port} 사용 중 — 다음 포트 시도 중...")
    raise OSError(f"HTTP 서버를 시작할 수 없습니다 ({preferred_port}~{preferred_port + 10}): {last_err}")


class Indy7SingleRobot:
    """단일 Indy7 로봇 하드웨어 인터페이스 관리자"""
    def __init__(self, robot_id=0, name="Indy7 #1", default_ip="192.168.0.100"):
        self.robot_id = robot_id
        self.name = name
        self.robot_ip = default_ip
        self.robot = None
        self.is_connected = False
        self.is_virtual = not HAS_NEUROMEKA
        self.last_error = ""
        self._lock = threading.Lock()

        # 관절 기본값: 홈위치 [0, 0, -90, 0, -90, 0] (3번, 5번 관절 -90도)
        self.joint_pos = list(SAFE_HOME_POSE)
        self.task_pos = [350.0, 521.5, 186.5, 180.0, 0.0, 0.0]
        self.di_states = [0] * 16
        self.do_states = [0] * 16

        # 5중 하드웨어 안전 인터록 상태 (초기값은 항상 모니터링 전용/제어 잠금)
        self.control_armed = False
        self.vel_ratio = DEFAULT_VEL_RATIO
        self.acc_ratio = DEFAULT_VEL_RATIO
        self.max_step_deg = DEFAULT_STEP_DELTA_DEG
        self.op_state = 5
        self.op_state_name = "IDLE"
        self.is_fault = False
        self.safety_notice = ""

    def connect(self, ip):
        with self._lock:
            self.robot_ip = str(ip).strip()
            self.control_armed = False  # 연결 직후 항상 안전한 모니터링 전용으로 시작
            self.safety_notice = ""
            if HAS_NEUROMEKA:
                try:
                    logging.info(f"[{self.name}] 로봇 연결 시도 중... IP: {self.robot_ip}")
                    self.robot = IndyDCP3(self.robot_ip)
                    data = self.robot.get_robot_data()
                    if data:
                        self.is_connected = True
                        self.is_virtual = False
                        self.last_error = ""
                        logging.info(f"★ [{self.name}] 뉴로메카 Indy7 연결 성공! ({self.robot_ip})")
                        self._update_robot_data(data)
                    else:
                        self.robot = None
                        self.is_connected = False
                        self.is_virtual = True
                        self.last_error = "IndyDCP3 응답 없음"
                        logging.warning(f"[{self.name}] 응답 데이터가 비어 있습니다. 가상 모드로 대기합니다.")
                except Exception as e:
                    logging.error(f"[{self.name}] 로봇 연결 실패 ({e}). 가상 에뮬레이터 모드로 대기합니다.")
                    self.robot = None
                    self.is_connected = False
                    self.is_virtual = True
                    self.last_error = str(e)
            else:
                logging.info(f"[{self.name}] 가상 로봇 모드로 작동합니다. (IP: {self.robot_ip})")
                self.robot = None
                self.is_connected = True
                self.is_virtual = True
                self.last_error = ""

    def disconnect(self):
        with self._lock:
            self.is_connected = False
            self.control_armed = False
            self.robot = None
            self.last_error = ""
            self.safety_notice = ""
            logging.info(f"[{self.name}] 연결 해제됨.")

    def _update_robot_data(self, data):
        if not data:
            return
        if 'q' in data and data['q'] and len(data['q']) >= 6:
            self.joint_pos = [round(float(v), 2) for v in data['q'][:6]]
        if 'p' in data and data['p'] and len(data['p']) >= 6:
            self.task_pos = [round(float(v), 2) for v in data['p'][:6]]
        raw_op = data.get('op_state')
        if raw_op is not None:
            try:
                op_num = int(raw_op)
                self.op_state = op_num
                self.op_state_name = OP_STATE_NAMES.get(op_num, f"STATE_{op_num}")
                self.is_fault = op_num in FAULT_OP_STATES
            except (TypeError, ValueError):
                op_str = str(raw_op).replace("OP_", "")
                self.op_state_name = op_str
                self.is_fault = any(k in op_str for k in ("VIOLATE", "COLLISION", "RECOVER", "STOP_AND_OFF"))

    def set_safety_config(self, armed=None, vel_ratio=None, max_step_deg=None):
        with self._lock:
            if isinstance(armed, bool):
                self.control_armed = armed
                self.safety_notice = (
                    "실제 로봇 제어 허용됨 (저속·안전 인터록 활성)"
                    if armed else "모니터링 전용(제어 잠금)으로 전환되었습니다."
                )
            if vel_ratio is not None:
                try:
                    v = int(round(float(vel_ratio)))
                    self.vel_ratio = max(MIN_VEL_RATIO, min(MAX_VEL_RATIO, v))
                    self.acc_ratio = self.vel_ratio
                except (TypeError, ValueError):
                    pass
            if max_step_deg is not None:
                try:
                    s = float(max_step_deg)
                    self.max_step_deg = max(MIN_STEP_DELTA_DEG, min(MAX_STEP_DELTA_DEG, round(s, 1)))
                except (TypeError, ValueError):
                    pass
            logging.info(
                f"[{self.name}] 안전 설정 갱신: armed={self.control_armed}, vel={self.vel_ratio}%, max_step={self.max_step_deg}°"
            )

    def _validate_joint_target(self, target, allow_large_jump=False):
        if self.is_fault:
            return False, f"제어기 에러 상태({self.op_state_name}) — 먼저 [에러 해제(Recover)]를 실행하세요."

        for idx, val in enumerate(target[:6]):
            lo, hi = SAFE_JOINT_LIMITS[idx]
            if val < lo or val > hi:
                return False, f"J{idx + 1} 안전 소프트 리밋 초과 ({val:.1f}° / 허용 {lo:.0f}°~{hi:.0f}°)"

        j3 = float(target[2])
        j5 = float(target[4])
        if abs(j5) < WRIST_SINGULARITY_DEG or abs(abs(j5) - 180.0) < WRIST_SINGULARITY_DEG:
            return False, f"손목 특이점 영역 차단 (J5={j5:.1f}°, |J5|<{WRIST_SINGULARITY_DEG}° 금지)"
        if abs(j3) < ELBOW_SINGULARITY_DEG:
            return False, f"팔꿈치 특이점 영역 차단 (J3={j3:.1f}°, |J3|<{ELBOW_SINGULARITY_DEG}° 금지)"

        if not allow_large_jump and self.joint_pos and len(self.joint_pos) >= 6:
            deltas = [abs(float(target[i]) - float(self.joint_pos[i])) for i in range(6)]
            max_delta = max(deltas)
            if max_delta > self.max_step_deg:
                axis = deltas.index(max_delta) + 1
                return False, (
                    f"단일 명령 각도 변화량 초과 (J{axis} {max_delta:.1f}° > 상한 {self.max_step_deg:.1f}°). "
                    "조그 또는 분할 이동을 사용하세요."
                )

        return True, ""

    def poll_hardware(self):
        """실제 로봇 상태 고속 폴링"""
        with self._lock:
            if not (self.is_connected and self.robot and HAS_NEUROMEKA):
                return

            try:
                # 1. 관절 각도('q') 및 TCP 작업 좌표('p') 가져오기 (공식 get_robot_data())
                data = self.robot.get_robot_data()
                if data:
                    self._update_robot_data(data)

                # 2. Digital Input (get_di())
                # protobuf enum: OFF_STATE=0, ON_STATE=1, UNUSED_STATE=2
                di_res = self.robot.get_di()
                if di_res and 'signals' in di_res:
                    for sig in di_res['signals']:
                        addr = sig.get('address', 0)
                        st = sig.get('state', 0)
                        if 0 <= addr < 16:
                            if isinstance(st, str):
                                is_on = (st == 'ON_STATE')
                            else:
                                is_on = (st == 1)
                            self.di_states[addr] = 1 if is_on else 0

                # 3. Digital Output (get_do())
                # 미설정 핀(DO 3~DO 15)에서 오는 UNUSED_STATE(2)를 명확히 OFF(0)으로 처리!
                do_res = self.robot.get_do()
                if do_res and 'signals' in do_res:
                    for sig in do_res['signals']:
                        addr = sig.get('address', 0)
                        st = sig.get('state', 0)
                        if 0 <= addr < 16:
                            if isinstance(st, str):
                                is_on = (st == 'ON_STATE')
                            else:
                                is_on = (st == 1)
                            self.do_states[addr] = 1 if is_on else 0

                self.last_error = ""
            except Exception as e:
                self.last_error = str(e)
                logging.warning(f"[{self.name}] 통신 폴링 에러: {e}")

    def move_joints(self, angles):
        if not isinstance(angles, (list, tuple)) or len(angles) < 6:
            return
        try:
            clean = [round(float(v), 2) for v in angles[:6]]
        except (TypeError, ValueError):
            return

        with self._lock:
            if self.is_connected and self.robot and HAS_NEUROMEKA:
                if not self.control_armed:
                    self.safety_notice = "모니터링 전용(제어 잠금) 상태입니다. 실제 로봇을 움직이려면 [실제 로봇 제어 허용]을 켜세요."
                    logging.warning(f"[{self.name}] 실로봇 이동 차단: {self.safety_notice}")
                    return

                ok, reason = self._validate_joint_target(clean, allow_large_jump=False)
                if not ok:
                    self.safety_notice = reason
                    logging.warning(f"[{self.name}] 안전 인터록 차단: {reason}")
                    return

                try:
                    self.robot.movej(clean, vel_ratio=self.vel_ratio, acc_ratio=self.acc_ratio)
                    self.safety_notice = ""
                    logging.info(f"[{self.name}] 안전 movej 전송 (vel={self.vel_ratio}%): {clean}")
                except Exception as e:
                    self.last_error = str(e)
                    self.safety_notice = f"movej 명령 오류: {e}"
                    logging.error(f"[{self.name}] 관절 이동 명령 에러: {e}")
            else:
                # 가상/시뮬레이션 모드: 하드웨어 한계 내 클램프
                self.joint_pos = [
                    round(max(SAFE_JOINT_LIMITS[i][0], min(SAFE_JOINT_LIMITS[i][1], clean[i])), 2)
                    for i in range(6)
                ]

    def emergency_stop(self):
        with self._lock:
            self.control_armed = False
            self.safety_notice = "비상정지(E-STOP) 실행됨 — 제어 잠금 상태로 전환되었습니다."
            if self.is_connected and self.robot and HAS_NEUROMEKA:
                try:
                    self.robot.stop_motion(StopCategory.CAT1)
                    logging.warning(f"[{self.name}] 🛑 비상정지(CAT1) 전송 완료 및 제어 잠금")
                except Exception as e:
                    self.last_error = str(e)
                    logging.error(f"[{self.name}] 비상정지 전송 실패: {e}")
            else:
                logging.warning(f"[{self.name}] 🛑 가상 비상정지 실행 및 제어 잠금")

    def recover_controller(self):
        with self._lock:
            if self.is_connected and self.robot and HAS_NEUROMEKA:
                try:
                    res = self.robot.recover()
                    data = self.robot.get_robot_data()
                    if data:
                        self._update_robot_data(data)
                    self.safety_notice = "제어기 에러 해제(Recover) 명령을 전송했습니다."
                    logging.info(f"[{self.name}] 제어기 Recover 실행: {res}")
                except Exception as e:
                    self.last_error = str(e)
                    self.safety_notice = f"제어기 Recover 오류: {e}"
                    logging.error(f"[{self.name}] Recover 실패: {e}")
            else:
                self.is_fault = False
                self.op_state = 5
                self.op_state_name = "IDLE"
                self.safety_notice = "가상 제어기 에러 상태 초기화 완료"

    def move_safe_home(self):
        with self._lock:
            if self.is_connected and self.robot and HAS_NEUROMEKA:
                if not self.control_armed:
                    self.safety_notice = "모니터링 전용(제어 잠금) 상태입니다. [실제 로봇 제어 허용] 후 저속 홈 복귀를 실행하세요."
                    logging.warning(f"[{self.name}] 저속 홈 복귀 차단(제어 잠금)")
                    return
                try:
                    if self.is_fault:
                        self.robot.recover()
                    self.robot.movej(list(SAFE_HOME_POSE), vel_ratio=10, acc_ratio=10)
                    self.safety_notice = "초저속(10%) 안전 홈 복귀 명령 전송 완료"
                    logging.info(f"[{self.name}] 🏠 초저속(10%) 안전 홈 복귀 전송: {SAFE_HOME_POSE}")
                except Exception as e:
                    self.last_error = str(e)
                    self.safety_notice = f"저속 홈 복귀 오류: {e}"
                    logging.error(f"[{self.name}] 저속 홈 복귀 실패: {e}")
            else:
                self.joint_pos = list(SAFE_HOME_POSE)
                self.safety_notice = "가상 안전 홈 복귀 완료"

    def set_digital_output(self, channel, val):
        try:
            ch = int(channel)
        except (TypeError, ValueError):
            return
        if not (0 <= ch < 16):
            return

        state_val = 1 if val else 0
        with self._lock:
            self.do_states[ch] = state_val
            if self.is_connected and self.robot and HAS_NEUROMEKA:
                try:
                    # IndyDCP3 공식: [(address, state)]
                    res = self.robot.set_do([(ch, state_val)])
                    if isinstance(res, dict):
                        resp_obj = res.get("response", res)
                        code = resp_obj.get("code", 0) if isinstance(resp_obj, dict) else 0
                        if code != 0:
                            logging.warning(f"[{self.name}] DO.{ch}={state_val} 제어기 응답 경고: {res}")
                    logging.info(f"[{self.name}] 컨트롤 박스 DO.{ch} = {state_val} 설정 전송")
                except Exception as e:
                    self.last_error = str(e)
                    logging.error(f"[{self.name}] DO 제어 명령 에러: {e}")

    def to_dict(self):
        with self._lock:
            return {
                "id": self.robot_id,
                "name": self.name,
                "ip": self.robot_ip,
                "is_connected": self.is_connected,
                "is_virtual": self.is_virtual,
                "error": self.last_error,
                "op_state": self.op_state,
                "op_state_name": self.op_state_name,
                "is_fault": self.is_fault,
                "control_armed": self.control_armed,
                "vel_ratio": self.vel_ratio,
                "max_step_deg": self.max_step_deg,
                "safety_notice": self.safety_notice,
                "joint_pos": list(self.joint_pos),
                "task_pos": list(self.task_pos),
                "di": list(self.di_states),
                "do": list(self.do_states),
            }


class MultiRobotManager:
    """3대 멀티 로봇 관리자"""
    def __init__(self):
        self.robots = [
            Indy7SingleRobot(0, "Indy7 #1 (OP10 로딩)", DEFAULT_ROBOT_IPS[0]),
            Indy7SingleRobot(1, "Indy7 #2 (OP20 조립)", DEFAULT_ROBOT_IPS[1]),
            Indy7SingleRobot(2, "Indy7 #3 (OP30 언로딩)", DEFAULT_ROBOT_IPS[2]),
        ]

    def poll_all(self):
        for r in self.robots:
            r.poll_hardware()

    def handle_command(self, cmd):
        cmd_type = cmd.get("type")
        try:
            r_id = int(cmd.get("robot_id", 0))
        except (TypeError, ValueError):
            r_id = 0
        if not (0 <= r_id < len(self.robots)):
            r_id = 0

        target_robot = self.robots[r_id]

        if cmd_type == "init_connection" or cmd_type == "connect_robot":
            ip = cmd.get("robot_ip", cmd.get("ip", DEFAULT_ROBOT_IPS[r_id]))
            target_robot.connect(ip)

        elif cmd_type == "disconnect_robot":
            target_robot.disconnect()

        elif cmd_type == "disconnect_all_robots":
            for r in self.robots:
                r.disconnect()
            logging.info("[멀티제어] 3대 로봇 전체 연결 해제 완료")

        elif cmd_type == "connect_all_robots":
            ips = cmd.get("ips", DEFAULT_ROBOT_IPS)
            for idx, ip in enumerate(ips):
                if idx < len(self.robots):
                    self.robots[idx].connect(ip)

        elif cmd_type == "joint_move":
            angles = cmd.get("angles")
            target_robot.move_joints(angles)

        elif cmd_type == "set_do":
            ch = cmd.get("channel", 0)
            val = cmd.get("val", 0)
            target_robot.set_digital_output(ch, val)

        elif cmd_type == "emergency_stop":
            for r in self.robots:
                r.emergency_stop()

        elif cmd_type == "recover_robot":
            target_robot.recover_controller()

        elif cmd_type == "safe_home":
            target_robot.move_safe_home()

        elif cmd_type == "set_safety_config":
            armed = cmd.get("armed")
            vel_ratio = cmd.get("vel_ratio")
            max_step_deg = cmd.get("max_step_deg")
            if cmd.get("apply_all", False):
                for r in self.robots:
                    r.set_safety_config(armed=armed, vel_ratio=vel_ratio, max_step_deg=max_step_deg)
            else:
                target_robot.set_safety_config(armed=armed, vel_ratio=vel_ratio, max_step_deg=max_step_deg)


async def poll_loop(manager):
    """백그라운드 스레드에서 로봇 상태를 25Hz로 폴링"""
    try:
        while True:
            await asyncio.to_thread(manager.poll_all)
            await asyncio.sleep(0.04)
    except asyncio.CancelledError:
        pass


async def ws_handler(websocket, manager):
    logging.info(f"시뮬레이터 웹 브라우저 연결됨: {websocket.remote_address}")

    async def send_loop():
        while True:
            robots_data = [r.to_dict() for r in manager.robots]
            r0 = robots_data[0]
            payload = {
                "type": "robot_state",
                "mode": "multi",
                "is_connected": r0["is_connected"],
                "is_virtual": r0["is_virtual"],
                "joint_pos": r0["joint_pos"],
                "task_pos": r0["task_pos"],
                "di": r0["di"],
                "do": r0["do"],
                "robots": robots_data,
            }
            await websocket.send(json.dumps(payload))
            await asyncio.sleep(0.04)  # 25Hz 실시간 전송

    async def receive_loop():
        async for raw in websocket:
            try:
                data = json.loads(raw)
                await asyncio.to_thread(manager.handle_command, data)
            except Exception as e:
                logging.error(f"명령 수신 파싱 오류: {e}")

    send_task = asyncio.create_task(send_loop())
    recv_task = asyncio.create_task(receive_loop())
    try:
        done, pending = await asyncio.wait(
            [send_task, recv_task],
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in done:
            exc = task.exception()
            if exc and not isinstance(exc, websockets.exceptions.ConnectionClosed):
                logging.debug(f"WebSocket 태스크 종료 예외: {exc}")
    except websockets.exceptions.ConnectionClosed:
        pass
    finally:
        for task in (send_task, recv_task):
            if not task.done():
                task.cancel()
        await asyncio.gather(send_task, recv_task, return_exceptions=True)
        logging.info("시뮬레이터 웹 브라우저 연결 종료")


def parse_args():
    parser = argparse.ArgumentParser(description="Neuromeka Indy7 WebSocket Bridge & Studio HTTP Server")
    parser.add_argument("--ws-host", default=DEFAULT_WS_HOST, help="WebSocket bind host")
    parser.add_argument("--ws-port", type=int, default=DEFAULT_WS_PORT, help="WebSocket port (default: 8765)")
    parser.add_argument("--http-port", type=int, default=DEFAULT_HTTP_PORT, help="HTTP port (default: 8080)")
    parser.add_argument("--no-http", action="store_true", help="Disable built-in HTTP server")
    parser.add_argument("--open", action="store_true", help="Open Studio HTML in default browser after startup")
    return parser.parse_args()


async def main():
    args = parse_args()
    if not HAS_WEBSOCKETS:
        logging.error("websockets 모듈이 필요합니다: pip install websockets")
        sys.exit(1)

    manager = MultiRobotManager()
    http_server = None
    actual_http_port = None

    if not args.no_http:
        try:
            http_server, actual_http_port = start_http_server(DEFAULT_HTTP_HOST, args.http_port)
        except OSError as e:
            logging.error(f"HTTP 서버 시작 실패: {e}")
            sys.exit(1)

    logging.info("===================================================================")
    logging.info("뉴로메카 Indy7 브릿지 & 3D 스튜디오 통합 서버 구동")
    logging.info(f"WebSocket 브릿지 : ws://localhost:{args.ws_port}")
    if actual_http_port is not None:
        logging.info(f"웹 스튜디오 주소 : http://localhost:{actual_http_port}/")
    logging.info("특징: DO 미설정 핀 정밀 OFF 처리 + 3대 로봇 동시 연동 + 원클릭 HTTP 호스팅")
    logging.info("===================================================================")

    poll_task = None
    try:
        async with websockets.serve(lambda ws: ws_handler(ws, manager), args.ws_host, args.ws_port):
            poll_task = asyncio.create_task(poll_loop(manager))
            if args.open and actual_http_port is not None:
                webbrowser.open(f"http://localhost:{actual_http_port}/")
            await asyncio.Future()
    except OSError as e:
        logging.error(f"WebSocket 포트 {args.ws_port} 바인딩 실패 (이미 실행 중일 수 있음): {e}")
        sys.exit(1)
    except asyncio.CancelledError:
        pass
    finally:
        if poll_task is not None and not poll_task.done():
            poll_task.cancel()
            await asyncio.gather(poll_task, return_exceptions=True)
        if http_server is not None:
            http_server.shutdown()
            http_server.server_close()
            logging.info("HTTP 서버가 정상 종료되었습니다.")


if __name__ == "__main__":
    if HAS_WEBSOCKETS:
        try:
            asyncio.run(main())
        except KeyboardInterrupt:
            logging.info("사용자에 의해 브릿지 서버가 종료되었습니다.")
    else:
        print("websockets 라이브러리를 먼저 설치해주세요: pip install websockets neuromeka")
        sys.exit(1)
