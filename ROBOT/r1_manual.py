"""R1 관제(r1_console.py)의 수동 조작과 화면 비상정지

Halt   : 화면 [비상정지]. 버튼을 받은 스레드가 바로 로봇 정지 명령을 보내고, 그 뒤로는 어떤 이동·그리퍼 명령도 나가지 못하게 막는다.
         하던 작업은 StationError(9)로 끝난다 (자동 운전이면 PLC ERROR). [해제]를 눌러야 다시 움직일 수 있다.
         ** 소프트웨어 정지다. 이 PC·네트워크·프로그램이 멈추면 듣지 않는다. 사람이 위험하면 실제 비상정지 버튼을 누른다. **
Manual : 자동 운전이 꺼져 있을 때만. 조깅, 그리퍼, HOME·위로·QR 위치, 그리고 자동 운전과 같은 함수(R1QR.pick·scan·place)로 단계별 동작.
         운전 스레드에서만 돈다 (화면 스레드는 요청만 남긴다). PLC에는 아무것도 쓰지 않고 허브에도 보내지 않는다
         (트레이 칸 번호만 자동 운전과 같이 넘어간다: 셀이 실제로 비므로).
"""
import threading
import time

import r1_qr
import r1_qr_plc
from common import StationError

DRY_READ = 0.3                # 더미 런에서 QR을 읽는 대신 서 있는 시간 s (실제 판독과 비슷하게)
JOG_STEPS = (1, 5, 10)        # mm 또는 deg
JOG_SPEED, JOG_ACC = 10, 15   # % (--speed 배율을 곱하지 않는다)
JOG_Z = (290.0, 700.0)        # 조깅으로 갈 수 있는 높이 mm (툴 z 0. 가장 낮은 집는 높이가 약 303)
JOG_REACH = 850.0             # 베이스에서 수평 거리 mm
LOW_Z = 400.0                 # 이보다 낮으면 셀·하우징 사이라 옆으로는 1씩만
AXES = "xyzuvw"
SLOT_NAME = "ABCDEF"


class Halted(StationError):
    pass


class Halt:
    def __init__(self, station):
        self.station, self.robot, self.on, self.lock = station, station.robot, False, threading.Lock()
        self.indy = getattr(station.robot, "indy", None)
        if self.indy is not None:
            self._motion = self.indy.get_motion_data
            for name in ("movel", "movej", "set_do"):
                self._wrap(self.indy, name, True)
            self._wrap(self.indy, "get_motion_data", False)      # 도착을 기다리는 곳은 모두 이것을 부른다 -> 기다리다가 바로 빠져나온다
        else:                                                    # 가짜 로봇
            for name in ("move_l", "move_j", "grip"):
                self._wrap(self.robot, name, False)
        station.halted = lambda: self.on                         # R1QRStation.retreat: 멈춘 뒤 HOME으로 가지 않는다

    def check(self):
        if self.on:
            raise Halted(9, "화면 비상정지 - 그 자리에 멈춤")

    def _wrap(self, obj, name, send):
        real = getattr(obj, name)

        def call(*a, **kw):
            if not send:
                self.check()
                return real(*a, **kw)
            with self.lock:          # 확인과 전송 사이에 비상정지가 끼면, stop()이 이 lock 뒤에 한 번 더 멈춘다
                self.check()
                return real(*a, **kw)
        setattr(obj, name, call)

    def stop(self):
        """어느 스레드에서나. 멈춘 것을 확인하고 걸린 시간 s를 돌려준다. 못 멈추면 예외"""
        t0 = time.monotonic()
        self.on = True
        self.robot.stop()
        with self.lock:                                          # 막 나가던 이동 명령이 있었으면 그 뒤에 다시
            self.robot.stop()
        if self.indy is not None:
            while self._motion()["is_in_motion"]:
                if time.monotonic() - t0 > 2.0:
                    raise RuntimeError("정지 명령을 보냈는데 2초가 지나도 움직이는 중")
                time.sleep(0.03)
        return time.monotonic() - t0


class Manual:
    def __init__(self, station, halt, watch):
        self.st, self.qr, self.halt, self.w = station, station.qr, halt, watch
        self.req, self.busy, self.msg = None, "", None           # 요청 하나만 기다린다
        self.held = None                                         # 수동으로 집은 셀 {"slot","tray","idx","p","code"}
        self.placed = set()                                      # 수동으로 하우징에 놓은 슬롯: 자동 운전 전에 빼야 한다
        self.ready = False
        self.dry = self.dry_stop = False                         # 더미 런 중 / 이 셀까지만 하고 끝내기

    def view(self):
        h = self.held
        return {"busy": self.busy, "wait": self.req is not None, "msg": self.msg, "placed": sorted(self.placed),
                "dry": self.dry, "dry_stop": self.dry_stop,
                "held": h and {k: h[k] for k in ("slot", "tray", "idx", "code")}}

    # ---- 화면 스레드: 형식만 보고 남긴다
    def ask(self, x):
        do = x.get("do")
        if do == "dry_stop":
            if not self.dry:
                return "더미 런 중이 아닙니다"
            self.dry_stop = True
            return ""
        if self.busy or self.req:
            return "앞 동작이 아직 끝나지 않았습니다"
        if do == "jog":
            if x.get("axis") not in tuple(AXES) or x.get("dir") not in (1, -1) or x.get("step") not in JOG_STEPS:
                return "조깅 값이 잘못됨"
        elif do in ("pick", "cell", "place"):
            if x.get("slot") not in range(1, len(self.st.slots) + 1):
                return "슬롯을 고르세요"
        elif do == "move":
            t, a, b = x.get("tray"), x.get("from"), x.get("to")
            if t not in self.st.order or type(a) is not int or type(b) is not int or a not in self.st.order[t] or b not in self.st.order[t]:
                return "칸 번호가 잘못됨"
            if not self.st.has_cell(t, a) or self.st.has_cell(t, b):
                return f"{a}번에 셀이 있고 {b}번이 비어 있어야 합니다"
        elif do == "dry":
            if type(x.get("loop")) is not bool:
                return "더미 런 값이 잘못됨"
        elif do not in ("open", "close", "home", "up", "qr", "scan", "back", "four"):
            return "모르는 동작"
        self.req = dict(x)
        return ""

    # ---- 운전 스레드
    def take(self):
        x, self.req = self.req, None
        if not x:
            return
        self.busy, self.msg = self.name(x), None
        print(f"수동: {self.busy}")
        try:
            self.halt.check()
            self.prepare()
            text = getattr(self, "do_" + x["do"])(x)
            self.msg = {"ok": True, "text": text or f"{self.busy} 끝"}
        except Exception as e:  # noqa: BLE001 - 수동 동작의 실패는 화면에 알리고 프로그램은 그대로
            self.msg = {"ok": False, "text": f"{self.busy} 중단: {e}"}
            self.ready = False
        finally:
            self.busy = ""
        print(f"수동: {self.msg['text']}")

    @staticmethod
    def name(x):
        s = SLOT_NAME[x["slot"] - 1] if x.get("slot") else ""
        if x["do"] == "jog":
            return f"조깅 {x['axis'].upper()} {'+' if x['dir'] > 0 else '-'}{x['step']}"
        if x["do"] == "move":
            return f"{'노랑' if x['tray'] == 'yellow' else '파랑'} {x['from']}번 셀을 {x['to']}번 칸으로 옮기기"
        return {"open": "그리퍼 열기", "close": "그리퍼 닫기", "home": "HOME으로", "up": "위로 올리기", "qr": "QR 위치로",
                "pick": f"슬롯 {s} 셀 집기", "scan": "QR 읽기", "place": f"슬롯 {s}에 놓기", "back": "셀 되돌리기",
                "cell": f"슬롯 {s} 한 셀 (집기→QR→놓기)", "four": "하우징 전체", "dry": "더미 런"}[x["do"]]

    def prepare(self):
        robot = self.st.robot
        if getattr(robot, "indy", None) is not None:
            op = int(robot.indy.get_robot_data()["op_state"])
            if op != robot.OP_IDLE:
                raise StationError(9, f"로봇이 대기 상태가 아님 ({robot.OP_NAMES.get(op, op)}) - [로봇 복구] 먼저")
        if not self.ready:
            self.st.prepare_robot()          # 툴 z 0, 충돌 감도 평소 값
            self.ready = True
        self.qr.check_tool()

    def no_cur(self):
        if self.st.cur:
            raise StationError(9, "멈춘 작업이 남아 있음 - [재개]로 먼저 끝내세요")

    def closed(self):
        return self.st.gripper_closed()

    def do_jog(self, x):
        robot = self.st.robot
        p = list(robot.pose())
        i, d = AXES.index(x["axis"]), x["dir"] * x["step"]
        if i != 2 and p[2] < LOW_Z and x["step"] > 1:
            raise StationError(9, f"높이 {p[2]:.0f} mm (셀·하우징 사이)에서는 옆으로 1씩만 - 먼저 [위로 올리기]")
        p[i] += d
        if i > 2:
            p[i] = (p[i] + 180) % 360 - 180
        if i == 2 and not JOG_Z[0] <= p[2] <= JOG_Z[1] and (p[2] < JOG_Z[0]) == (d < 0):
            raise StationError(9, f"높이 한계 {JOG_Z[0]:g}~{JOG_Z[1]:g} mm")
        if i < 2 and (p[0] ** 2 + p[1] ** 2) ** 0.5 > JOG_REACH:
            raise StationError(9, f"베이스에서 {JOG_REACH:g} mm 밖")
        acc = getattr(robot, "ACC", None)
        if acc is not None:
            robot.ACC = JOG_ACC
        try:
            robot.move_l(tuple(p), JOG_SPEED)
        finally:
            if acc is not None:
                robot.ACC = acc

    def do_open(self, x):
        self.qr.grip(False)
        self.held = None

    def do_close(self, x):
        self.qr.grip(True)

    def do_up(self, x):
        p = self.st.robot.pose()
        z = r1_qr.TRAVEL_Z
        if p[2] >= z - 1:
            return "이미 이동 높이보다 위"
        to = (p[0], p[1], z, *p[3:])
        if self.closed():
            self.qr.lift_out(to, p)          # 셀을 문 채 칸에서 빼는 것일 수 있다
        else:
            self.qr.move_l(to, r1_qr.SPEED_PICK)

    def do_home(self, x):
        self.do_up(x)
        self.qr.safe_home()

    def do_qr(self, x):
        self.do_up(x)
        self.qr.travel(r1_qr.up(r1_qr.QR_POSE, self.qr.hold_up), r1_qr.SPEED_CARRY)

    # ---- 자동 운전과 같은 단계
    def do_pick(self, x):
        self.no_cur()
        if self.held or self.closed():
            raise StationError(9, "그리퍼가 닫혀 있음 (셀을 들고 있을 수 있음) - 놓거나 되돌리거나 그리퍼를 연 뒤에")
        n = x["slot"]
        tray, _ = self.st.slots[n - 1]
        idx = self.st.take_cell(tray)
        self.w.slot = n
        self.held = {"slot": n, "tray": tray, "idx": idx, "code": None, "p": r1_qr.cell_pose(tray, idx)}
        try:
            self.qr.pick(tray, idx)
        except Exception:
            if not self.closed():            # 잡기 전에 멈춤: 셀은 칸에 그대로
                self.held = None
                self.st.next_cell[tray] = self.st.turn_of(tray, idx)
                self.st.save_trays()
                self.st.show_trays()
            raise

    def do_move(self, x):
        """트레이 안에서 셀 하나를 빈 칸으로. 집기는 자동 운전과 같고, 놓기는 QR 실패 때 칸에 되돌리는 동작과 같다"""
        self.no_cur()
        if self.held or self.closed():
            raise StationError(9, "그리퍼가 닫혀 있음 (셀을 들고 있을 수 있음) - 놓거나 되돌리거나 그리퍼를 연 뒤에")
        tray, a, b = x["tray"], x["from"], x["to"]
        if not self.st.has_cell(tray, a) or self.st.has_cell(tray, b):
            raise StationError(9, f"{a}번에 셀이 있고 {b}번이 비어 있어야 함")
        self.held = {"slot": None, "tray": tray, "idx": a, "code": None, "p": r1_qr.cell_pose(tray, a), "move": True}
        try:
            self.qr.pick(tray, a)
        except Exception:
            if not self.closed():            # 잡기 전에 멈춤: 셀은 칸에 그대로
                self.held = None
            raise
        try:
            self.qr.return_cell(r1_qr.cell_pose(tray, b))
        finally:
            if not self.closed():            # 놓고 올라오다 멈춰도 셀은 새 칸에 있다
                self.held = None
                self.st.move_cell(tray, a, b)
        self.do_up(x)

    def need(self):
        if not self.held:
            raise StationError(9, "수동으로 집은 셀이 없음 - [집기] 먼저")
        return self.held

    def do_scan(self, x):
        h = self.need()
        h["code"] = self.qr.scan()
        return f"QR {h['code']}" if h["code"] else "QR 못 읽음 (셀은 든 채) - [QR 읽기] 다시 또는 [되돌리기]"

    def do_place(self, x):
        self.no_cur()
        h, n = self.need(), x["slot"]
        if h.get("move"):
            raise StationError(9, "칸을 옮기던 셀임 - [셀 되돌리기]로 원래 칸에 놓으세요")
        tray, q = self.st.slots[n - 1]
        if tray != h["tray"]:
            raise StationError(9, f"슬롯 {SLOT_NAME[n - 1]}은 {tray} 자리인데 든 셀은 {h['tray']}")
        if n in self.placed or n < self.st.resume_step:
            raise StationError(9, f"슬롯 {SLOT_NAME[n - 1]}에 이미 셀이 있음")
        if not self.st.plc.bit(r1_qr_plc.STOPPER_UP):
            raise StationError(9, f"하우징 스토퍼가 올라와 있지 않음 ({r1_qr_plc.STOPPER_UP})")
        try:
            self.qr.place(q)
        finally:
            if not self.closed():            # 놓고 올라오다 멈춰도 셀은 하우징에 있다
                self.placed.add(n)
                self.held = None
                self.w.on_placed(None, n)

    def do_back(self, x):
        h = self.need()
        self.do_up(x)
        self.qr.return_cell(h["p"])
        self.held = None
        if h.get("move"):                    # 칸 옮기기: 아직 아무 번호도 바꾸지 않았다
            return f"{h['tray']} {h['idx']}번 칸에 되돌림"
        self.st.next_cell[h["tray"]] = min(self.st.turn_of(h["tray"], h["idx"]), self.st.next_cell[h["tray"]])
        self.st.save_trays()
        self.st.show_trays()
        return f"{h['tray']} {h['idx']}번 칸에 되돌림"

    def do_cell(self, x, home=True):
        n = x["slot"]
        if n in self.placed or n < self.st.resume_step:
            raise StationError(9, f"슬롯 {SLOT_NAME[n - 1]}에 이미 셀이 있음")
        if not self.st.plc.bit(r1_qr_plc.STOPPER_UP):
            raise StationError(9, f"하우징 스토퍼가 올라와 있지 않음 ({r1_qr_plc.STOPPER_UP}) - 집지 않음")
        self.do_pick(x)
        self.do_scan(x)
        if not self.held["code"]:
            self.do_back(x)
            raise StationError(1, "QR 못 읽음 - 셀을 되돌려 놓음")
        code = self.held["code"]
        self.do_place(x)
        if home:
            self.qr.safe_home()
        return f"슬롯 {SLOT_NAME[n - 1]} 끝, QR {code}"

    def do_four(self, x):
        t0 = time.monotonic()
        if self.placed or self.st.resume_step > 1:
            raise StationError(9, "하우징에 이미 셀이 있음 - 빼고 [하우징 비움]을 누르세요")
        for n in range(1, len(self.st.slots) + 1):
            self.do_cell({"slot": n}, home=False)
        self.qr.safe_home()
        return f"{len(self.st.slots)}셀 끝: {time.monotonic() - t0:.0f}초"

    # ---- 더미 런: 셀 없이 (그리퍼를 연 채) 하우징 하나를 넣는 길을 그대로
    def dry_check(self):
        """내려가도 되는지. 라인이 돌면 하우징이 그리퍼 밑으로 들어올 수 있다"""
        if self.st.plc.bit(self.st.run_dev):
            raise StationError(9, f"라인이 운전 중 ({self.st.run_dev}) - 라인을 정지한 뒤에 하세요")
        if self.st.plc.bit(r1_qr_plc.HOUSING_SEN) and not self.st.plc.bit(r1_qr_plc.STOPPER_UP):
            raise StationError(9, f"하우징이 있는데 스토퍼가 올라와 있지 않음 ({r1_qr_plc.STOPPER_UP})")

    def do_dry(self, x):
        """속도·움직임 확인용. 자동 운전과 같은 이동 함수를 쓰되 그리퍼는 닫지 않는다: 트레이에 셀이 있어도 그대로 남는다.
        트레이 칸 번호·QR 기록·하우징 기록은 바꾸지 않고, PLC는 읽기만 한다"""
        st, qr, w = self.st, self.qr, self.w
        if self.held or self.closed():
            raise StationError(9, "그리퍼가 닫혀 있음 (셀을 들고 있을 수 있음) - 셀을 빼고 그리퍼를 연 뒤에")
        if st.busy or self.placed:
            raise StationError(9, "넣던 하우징이 있음 - 끝내거나 비운 뒤에")
        self.dry_check()
        slots, w_slot = dict(w.slots), w.slot
        at = dict(st.next_cell)              # 다음에 집을 칸부터 차례로, 끝까지 가면 처음부터 (여기서만 세고 st는 그대로)
        n_cells, loops, secs = 0, 0, []
        self.dry, self.dry_stop, qr.dry = True, False, True
        try:
            while True:
                w.slots, t0, begun = {}, time.monotonic(), n_cells
                for n, (tray, q) in enumerate(st.slots, 1):
                    if self.dry_stop:
                        break
                    order = st.order[tray]
                    idx = order[(at[tray] - 1) % len(order)]
                    at[tray] += 1
                    self.busy = f"더미 런 {loops + 1}번째 {SLOT_NAME[n - 1]}칸"
                    w.slot = n
                    self.dry_check()
                    qr.check_tool()
                    qr.pick(tray, idx)
                    qr.travel(r1_qr.up(r1_qr.QR_POSE, qr.hold_up), r1_qr.SPEED_CARRY)
                    time.sleep(r1_qr.QR_WAIT + DRY_READ)
                    self.dry_check()
                    qr.place(q)
                    n_cells += 1
                qr.safe_home()
                if n_cells - begun == len(st.slots):
                    loops += 1
                    secs.append(time.monotonic() - t0)
                    print(f"  더미 런 {loops}번째: {secs[-1]:.0f}초 (속도 {round(qr.scale * 100)}%)")
                if self.dry_stop or not x["loop"]:
                    break
            return f"더미 런 끝: 하우징 {loops}개" + (f", 마지막 {secs[-1]:.0f}초" if secs else f" ({n_cells}칸까지)")
        finally:
            self.dry = self.dry_stop = qr.dry = False
            w.slots, w.slot = slots, w_slot
            w.set_phase("")
