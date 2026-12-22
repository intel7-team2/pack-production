"""
R3 dashboard - control the R3 gripper robot and watch its signals from a browser
=================================================================================

One process owns the robot + PLC connections and runs the r3_gripper loop in the background.
The page (static/r3_dashboard.html, a teach-pendant layout after neuromeka-digitaltwin: 3D Indy7
with the same MDH model, hold-to-jog, teach) polls /api/state 8x a second.

  python r3_dashboard.py --fake-robot --fake-plc        PC only: simulated arm + simulated ladder
  python r3_dashboard.py --robot --fake-plc             real arm, no PLC (manual moves / test jobs)
  python r3_dashboard.py --robot                        real arm + PLC .110 (watch signals, AUTO)
  then open http://127.0.0.1:8780

Safety rules
  - Starts in MANUAL: the PLC START is ignored and nothing moves until you click.
  - Every move from the page goes through the same planner as the jobs: low level travel,
    detour around the voltage tester, keep-out checked BEFORE moving. Jog is keep-out checked.
  - Pendant deadman: jog / go-to / retract move only while the button is held (heartbeat every
    100 ms; HOLD_TIMEOUT without one = released -> stop). Test jobs ask for confirmation.
  - "현재 위치 저장" writes the arm's joints for that point to r3_points.json (r3_gripper loads it).
  - STOP stops the arm at once and blocks every move until RESET.
  - On the real PLC the page only READS signals, except the pallet rack's shelf buttons (r3_rack.go: D720 / M720 /
    M722 / M605..M607, refused while the belt runs or a pack is on it). Other PLC writes only with --fake-plc.
  - A page move and a PLC job can never run at the same time (one motion lock).
  - Binds to 127.0.0.1. --lan opens it to the local network (tablet): anyone there can watch,
    STOP works without a PIN, every other command needs the PIN printed at start (--pin to fix it).
"""
import argparse
import hmac
import io
import json
import math
import os
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import indy7_kin as kin
import r3_gripper as R
import r3_rack
from common import EmergencyStop, FakePLC, PLC, StationError, stop_on_close

STATIC = R.HERE / "static"
HOLD_TIMEOUT = 0.45          # s without a heartbeat from the held button = released (deadman)
JOG_VEL_MAX = 30             # vel_ratio % of a hold-jog at speed 100 %

WATCH_BITS = [("M101", "RUN (line running)"), ("M300", "EMG stop"), ("M266", "manual permission"),
              ("M440", "READY  robot->PLC"), ("M441", "START  PLC->robot"), ("M442", "BUSY   robot->PLC"),
              ("M443", "DONE   robot->PLC"), ("M444", "ERROR  robot->PLC")]
WATCH_WORDS = [("D312", "job code PLC->robot"), ("D440", "error code"), ("D441", "result (job done)"),
               ("D442", "slot used")]
ROBOT_WRITES = {"M440", "M442", "M443", "M444", "D440", "D441", "D442"}


# ==============================================================================
# EVENT LOG (signal timeline)
# ==============================================================================
class Log:
    def __init__(self):
        self.ev, self.lock, self.seq = deque(maxlen=400), threading.Lock(), 0
        self.sink = None        # --hub: every line also goes to the hub spool (hub_client: one file line, never blocks)

    def add(self, kind, text):
        with self.lock:
            self.seq += 1
            self.ev.append({"n": self.seq, "t": datetime.now().strftime("%H:%M:%S.%f")[:-3], "k": kind, "x": text})
        if self.sink:
            try:
                self.sink(kind, text)
            except Exception:  # noqa: BLE001 - a hub problem never reaches the robot
                pass

    def since(self, n):
        with self.lock:
            return [e for e in self.ev if e["n"] > n]


LOG = Log()
BOOT = time.time()           # tells a page that this process is a new one (its log starts over)


class Tee(io.TextIOBase):
    """print() output of r3_gripper goes to the console AND the timeline."""

    def __init__(self, real):
        self.real, self.buf = real, ""

    def write(self, s):
        self.real.write(s)
        self.buf += s
        while "\n" in self.buf:
            line, self.buf = self.buf.split("\n", 1)
            if line.strip() and "[PLC]" not in line:
                LOG.add("info", line.strip())
        return len(s)

    def flush(self):
        self.real.flush()


# ==============================================================================
# RECORDING WRAPPERS
# ==============================================================================
class RecPLC:
    """Serialises PLC access (pymcprotocol is not thread safe) and logs every change of a value,
    with its direction: PLC->robot (read changed) or robot->PLC (written)."""

    def __init__(self, plc, writable):
        self.plc, self.lock, self.last, self.writable = plc, threading.Lock(), {}, writable

    def _io(self, fn, *args):
        """One PLC call. If the link is broken (PLC write, STOP/RUN, cable), drop it and connect again
        so the next call works; the error still goes up and the R3 program restarts as before."""
        real = hasattr(self.plc, "reconnect")
        with self.lock:
            if real and not self.plc.connected():
                self.plc.reconnect()                    # still down -> OSError, the caller sees a PLC error
                LOG.add("err", "PLC 다시 연결함")
            try:
                return fn(*args)
            except OSError as e:
                if real:
                    LOG.add("err", f"PLC 연결 끊김 ({type(e).__name__}) - 다시 연결")
                    try:
                        self.plc.reconnect()
                        LOG.add("err", "PLC 다시 연결함")
                    except OSError as e2:
                        LOG.add("err", f"PLC 다시 연결 실패 ({type(e2).__name__}) - 다음 호출에서 또 시도")
                raise

    def _seen(self, dev, v, wrote):
        if self.last.get(dev) != v:
            self.last[dev] = v
            LOG.add("plc_w" if wrote else "plc_r", f"{dev} = {int(v)}" + ("  (robot -> PLC)" if wrote else "  (PLC -> robot)"))

    def bit(self, dev):
        v = self._io(self.plc.bit, dev)
        self._seen(dev, bool(v), False)
        return v

    def word(self, dev):
        v = self._io(self.plc.word, dev)
        self._seen(dev, int(v), False)
        return v

    def bits(self, dev, n):                           # block reads for the page only: not logged
        return self._io(self.plc.bits, dev, n)

    def words(self, dev, n):
        return self._io(self.plc.words, dev, n)

    def set_bit(self, dev, on):
        self._io(self.plc.set_bit, dev, on)
        self._seen(dev, bool(on), True)

    def set_word(self, dev, value):
        self._io(self.plc.set_word, dev, value)
        self._seen(dev, int(value), True)

    def poke(self, dev, value):
        """Page write - fake PLC only (plays the ladder)."""
        if not self.writable:
            raise PermissionError("real PLC: the dashboard does not write PLC devices")
        with self.lock:
            if dev.startswith("M"):
                self.plc.set_bit(dev, bool(value))
            else:
                self.plc.set_word(dev, int(value))
        LOG.add("plc_r", f"{dev} = {int(value)}  (set from page, plays the ladder)")


class SimRobot(R.FakeR3Robot):
    """Simulated Indy7: joints from indy7_kin (same model as the controller), moves take real time.
    movel is a straight TCP line (IK every tick); jog_to is non-blocking like the real arm."""

    MM_PER_S_AT_100 = 1000.0
    DEG_PER_S_AT_100 = 150.0
    TICK = 0.03

    def __init__(self, start, stop_check):
        super().__init__(start)
        self.stop_check, self.lock = stop_check, threading.Lock()
        self.q = list(R.TAUGHT_J["HOME"])
        self.p = R.normalize(kin.fk(self.q))
        self.goal, self.fault = None, ""
        threading.Thread(target=self._servo, daemon=True).start()

    @property
    def moving(self):
        return self.goal is not None

    def _servo(self):
        while True:
            time.sleep(self.TICK)
            with self.lock:
                g = self.goal
            if not g:
                continue
            kind, tgt, vel = g
            try:
                if kind == "task":
                    mm, deg = kin.pose_gap(self.p, tgt)
                    d = max(mm, deg * 3.0)                  # 1 deg of tool turn ~ 3 mm of travel
                    step = self.MM_PER_S_AT_100 * max(vel, 1) / 100.0 * self.TICK
                    k = 1.0 if d <= step else step / d
                    np_ = list(tgt) if k >= 1.0 else R.normalize(kin.interp(self.p, tgt, k))
                    nq = kin.ik(np_, self.q)
                    if max(abs(a - b) for a, b in zip(nq, self.q)) > 15:
                        raise kin.Unreachable("wrist flip on the way")
                    with self.lock:
                        self.p, self.q = np_, nq
                else:
                    step = self.DEG_PER_S_AT_100 * max(vel, 1) / 100.0 * self.TICK
                    d = max(abs(b - a) for a, b in zip(self.q, tgt))
                    k = 1.0 if d <= step else step / d
                    nq = [a + (b - a) * k for a, b in zip(self.q, tgt)]
                    with self.lock:
                        self.q, self.p = nq, R.normalize(kin.fk(nq))
                if k >= 1.0:
                    with self.lock:
                        if self.goal is g:
                            self.goal = None
            except kin.Unreachable as e:
                self.fault = f"sim: {e}"
                with self.lock:
                    self.goal = None

    def jog_to(self, kind, target, vel):
        if self.stop_check():
            raise EmergencyStop()
        with self.lock:
            self.goal = (kind, list(target), vel)

    def in_motion(self):
        return self.goal is not None

    def joints(self):
        return list(self.q)

    def pose(self):
        return list(self.p)

    def movel(self, pose, vel, acc, timeout=60.0, blend=0.0):   # sim: corners are not rounded, it stops at each point
        self.fault = ""
        self.jog_to("task", pose, vel)
        t0 = time.time()
        while self.goal is not None:
            if self.stop_check():
                self.stop()
                raise EmergencyStop()
            if time.time() - t0 > timeout:
                self.stop()
                raise StationError(R.ERR_TIMEOUT, "sim move timeout")
            time.sleep(0.02)
        if self.fault:
            raise StationError(R.ERR_KEEPOUT, self.fault)

    def gripper(self, close):
        self.closed = close
        LOG.add("io", f"DO{R.DO_GRIPPER_OPEN if close else R.DO_GRIPPER_CLOSE} off -> DO{R.DO_GRIPPER_CLOSE if close else R.DO_GRIPPER_OPEN} on  (gripper {'CLOSE' if close else 'OPEN'})")
        time.sleep(R.GRIPPER_DWELL_SEC)

    def stop(self):
        with self.lock:
            self.goal = None

    def recover(self):
        with self.lock:
            self.fault, self.goal = None, None
        return "IDLE"

    def status(self):
        o, c = (False, True) if self.closed else ((True, False) if self.closed is False else (False, False))
        return {"op_state": "COLLISION (sim)" if self.fault else "MOVING" if self.moving else "IDLE", "ok": not self.fault,
                "p": self.pose(), "q": self.joints(),
                "do0": o, "do1": c}


class RealRobotView:
    """Status for the page from the real R3Robot (read-only calls)."""

    def __init__(self, robot):
        self.r = robot

    def status(self):
        d = self.r.indy.get_robot_data()
        st = self.r.do_states()
        names = {5: "IDLE", 6: "MOVING", 2: "VIOLATE", 8: "COLLISION", 9: "STOP_AND_OFF", 7: "TEACHING"}
        op = int(d.get("op_state", -1))
        return {"op_state": f"{names.get(op, op)} ({op})", "ok": op in (5, 6), "p": list(d["p"]),
                "q": list(d.get("q", [])), "do0": st.get(R.DO_GRIPPER_OPEN, False), "do1": st.get(R.DO_GRIPPER_CLOSE, False)}


class RecRobot:
    """Logs every motion target and gripper command going to the arm."""

    def __init__(self, robot):
        self.r = robot

    def __getattr__(self, k):
        return getattr(self.r, k)

    def movel(self, pose, vel, acc, timeout=60.0, blend=0.0):
        LOG.add("move", f"movel -> ({pose[0]:.0f}, {pose[1]:.0f}, {pose[2]:.0f})  v{vel} a{acc}"
                        + (f"  blend {blend:.0f}" if blend else ""))
        return self.r.movel(pose, vel, acc, timeout, blend=blend)

    def move_j(self, pose, speed):
        return self.movel(pose, speed, speed)

    def gripper(self, close):
        if not isinstance(self.r, SimRobot):
            LOG.add("io", f"gripper {'CLOSE (DO0 off -> DO1 on)' if close else 'OPEN (DO1 off -> DO0 on)'}")
        return self.r.gripper(close)


# ==============================================================================
# CONTROLLER (what the page can do)
# ==============================================================================
class Dash:
    def __init__(self, station, plc, robot_view, fake_plc, mode_label, conn=None):
        self.s, self.plc, self.view, self.fake_plc, self.mode_label = station, plc, robot_view, fake_plc, mode_label
        self.conn = conn or {}
        self.busy_text, self.last_error, self.last_plan, self.quit = "", "", [], False
        self.hold, self.hold_motion = None, False   # pendant deadman: button record / motion started by a hold
        self.s.paused = True                         # MANUAL at start
        self.signals = {}
        self.rack, self.rack_track = {}, r3_rack.Tracker()   # pallet stash at the conveyor end
        self.rack_lock = threading.Lock()
        plan_fn = station.plan

        def recorded_plan(*args, **kw):              # show every planned job (AUTO too) on the map
            plan, home = plan_fn(*args, **kw)
            self.last_plan = [m.pose[:3] for _, _, segs in plan for _, mv in segs for m in mv] + [m.pose[:3] for m in home]
            return plan, home
        station.plan = recorded_plan

        # R3 program (the r3_gripper loop running inside this process) - status for the page
        self.prog = {"alive": False, "since": None, "cycles": 0, "job": None, "last": None, "error": "",
                     "restarts": 0, "restart_req": False}
        self.others = []                             # other R3 programs on this PC (would fight over the arm)
        cycle_fn = station.do_cycle

        self.hub = None                              # --hub: bridge.hub_client.HubClient
        self.last_op = None                          # robot op_state seen last (changes go to the log)

        def counted_cycle():
            saved = self.s.state.saved_job()
            code = saved["code"] if saved else None  # a resume finishes the saved job, not D312
            if code is None:
                try:
                    code = int(self.plc.word(R.JOB_REG))
                except Exception:  # noqa: BLE001
                    pass
            self.prog["job"] = {"code": code, "t": datetime.now().strftime("%H:%M:%S")}
            t0, msg = time.time(), ""
            try:
                return cycle_fn()
            except Exception as e:  # noqa: BLE001
                msg = f"{type(e).__name__}: {e}"
                raise
            finally:
                err = res = 0
                try:
                    err = int(self.plc.bit(R.HS["ERROR"])) and int(self.plc.word("D440"))
                    res = int(self.plc.word("D441"))
                except Exception:  # noqa: BLE001
                    pass
                self.prog["cycles"] += 1
                self.prog["last"] = {"code": code, "name": R.JOB_NAMES.get(code, "?"), "t": datetime.now().strftime("%H:%M:%S"),
                                     "ok": not err and not msg, "text": f"에러 {err}" if err else (msg or f"완료 (결과 {res})")}
                self.prog["job"] = None
                self.report_job(code, t0, error_code=err, error=msg or (f"D440 = {err}" if err else ""), plc_result=res,
                                resumed=bool(saved))
        station.do_cycle = counted_cycle
        clear_fn = station.clear_box

        def reported_clear(code):                    # HMI "box emptied" buttons (M281 / M282)
            clear_fn(code)
            self.report_box(R.BOXES[code]["key"], 0, "hmi")
        station.clear_box = reported_clear
        pallet_fn = station.pallet_placed

        def reported_pallet():                       # HMI "pallet placed" (M284)
            pallet_fn()
            self.report_box("pallets", 1, "hmi")
        station.pallet_placed = reported_pallet
        if not fake_plc:
            station.on_button = lambda dev, result, reason="": self.report(
                "operator.result", {"device": dev, "result": result, "reason": reason, "by": "hmi"})

    # ---- hub reports (only when --hub; one spool line each, never blocks or raises)
    def on_line(self):
        """Line operation = AUTO (PLC START accepted) or a PLC cycle still running. Pendant work
        (jog, teach, test jobs) is MANUAL and stays on this PC. A fake PLC is never the line."""
        return not self.fake_plc and (not self.s.paused or self.prog["job"] is not None)

    def log_to_hub(self, kind, text):
        if self.on_line():
            self.report("r3.log", {"kind": kind, "text": text})

    def report(self, event_type, payload):
        if self.hub:
            try:
                self.hub.report(event_type, payload)
            except Exception:  # noqa: BLE001
                pass

    def report_job(self, code, t0, error_code=0, error="", plc_result=None, resumed=False, test=False):
        """One record per job. 101/102/103 = pack.sorted (the .110 M443 rule's event; this report attaches
        box / slot / time to it). 201 = r3.refeed. A failed job = r3.job_failed. Pendant test jobs and a
        fake PLC send nothing (not the line)."""
        if test or self.fake_plc:
            return
        st = self.s.state.d
        p = {"job_code": code, "job": R.JOB_NAMES.get(code, "?"), "cycle_ms": int((time.time() - t0) * 1000),
             "resumed": resumed, "speed": self.s.speed_scale, "mode": self.mode_label}
        if code in R.BOXES:
            box = R.BOXES[code]
            p.update(box=box["key"], slot=(st.get("boxes") or {}).get(box["key"]), result=box["name"].replace(" box", ""))
        elif code == R.RETRY:
            left = (st.get("boxes") or {}).get("retry_ng")
            # the housing taken is the top one: slot = what is left + 1. The DB finds the pack that the last
            # pack.sorted(box retry_ng, this slot) put there -> its cells; the next R1 pallet is the re-fed one.
            p.update(box="retry_ng", slot=None if left is None else left + 1, retry_ng_left=left,
                     pallets_left=st.get("pallets"))
        if plc_result is not None:
            p["plc_result"] = plc_result
        if error or error_code:
            p.update(error_code=error_code, error=error, held_job=st.get("job"))
            self.report("r3.job_failed", p)
        elif test:
            pass                                                # pendant test job: teaching, not the line
        else:
            self.report("pack.sorted" if code in R.BOXES else "r3.refeed" if code == R.RETRY else "r3.job", p)

    # ---- background workers
    def start(self):
        self.loop_thread = threading.Thread(target=self._loop, daemon=True)
        self.loop_thread.start()
        threading.Thread(target=self._poll, daemon=True).start()
        threading.Thread(target=self._watch_others, daemon=True).start()

    def _loop(self):
        """Keeps the R3 program alive: if the loop dies (PLC link lost, ...) it is restarted after 3 s."""
        while not self.quit:
            self.prog.update(alive=True, since=time.time(), error="", restart_req=False)
            try:
                self.s.loop(should_quit=lambda: self.quit or self.prog["restart_req"])
                if self.quit:
                    break
                LOG.add("cmd", "R3 프로그램 다시 시작")
            except Exception as e:  # noqa: BLE001
                self.prog["error"] = f"{type(e).__name__}: {e}"
                LOG.add("err", f"R3 프로그램 멈춤: {self.prog['error']} - 3초 뒤 다시 시작")
                self.prog["alive"] = False
                time.sleep(3)
            self.prog["restarts"] += 1
        self.prog["alive"] = False

    def restart_program(self):
        if self.s.motion.locked():
            raise RuntimeError("움직이는 중 - 멈춘 뒤 다시 시작하세요")
        self.prog["restart_req"] = True
        LOG.add("cmd", "page: R3 프로그램 다시 시작 요청")

    def _watch_others(self):
        """Other r3.py / r3_gripper.py / r3_dashboard.py processes on this PC (Windows), every 5 s."""
        if sys.platform != "win32":
            return
        ps = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), r"System32\WindowsPowerShell\v1.0\powershell.exe")
        cmd = ("Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | "
               "Where-Object { $_.CommandLine -match 'r3(_gripper|_dashboard)?\\.py' } | "
               "ForEach-Object { '{0}|{1}|{2}' -f $_.ProcessId, $_.CreationDate.ToString('MM-dd HH:mm'), $_.CommandLine }")
        while not self.quit:
            found = []
            try:
                out = subprocess.run([ps, "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=20,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
                me = {os.getpid(), os.getppid()}
                for line in out.splitlines():
                    pid, started, cl = (line.split("|", 2) + ["", ""])[:3]
                    if pid.strip().isdigit() and int(pid) not in me:
                        name = next((n for n in ("r3_dashboard.py", "r3_gripper.py", "r3.py") if n in cl), "?")
                        found.append({"pid": int(pid), "started": started, "name": name, "cmd": cl.strip()[-120:]})
            except Exception as e:  # noqa: BLE001
                found = [{"pid": 0, "started": "", "name": "확인 실패", "cmd": str(e)}]
            self.others = found
            time.sleep(5)

    def kill_other(self, pid):
        if pid not in [o["pid"] for o in self.others if o["pid"]]:
            raise ValueError("목록에 없는 프로그램")
        os.kill(pid, signal.SIGTERM)
        LOG.add("cmd", f"page: 다른 R3 프로그램 종료 (PID {pid})")
        self.others = [o for o in self.others if o["pid"] != pid]

    def _poll(self):
        n = 0
        while not self.quit:
            n += 1
            if n % 5 == 0:                               # robot state once a second: faults go to the log (and hub)
                try:
                    op = self.view.status().get("op_state", "")
                except Exception as e:  # noqa: BLE001
                    op = f"no data: {type(e).__name__}"
                name = op.split(" ")[0]
                if self.last_op is not None and name != self.last_op.split(" ")[0] and name not in ("IDLE", "MOVING") \
                        or (self.last_op and self.last_op.split(" ")[0] not in ("IDLE", "MOVING") and name in ("IDLE", "MOVING")):
                    LOG.add("err" if name not in ("IDLE", "MOVING") else "cmd", f"로봇 상태: {self.last_op} -> {op}")
                self.last_op = op
            sig = {}
            try:
                for dev, _ in WATCH_BITS:
                    sig[dev] = int(self.plc.bit(dev))
                for dev, _ in WATCH_WORDS:
                    sig[dev] = int(self.plc.word(dev))
                self.signals = sig
            except Exception as e:  # noqa: BLE001
                self.signals = {"error": f"{type(e).__name__}: {e}"}
            if n % 2 == 0:
                self._poll_rack()
            time.sleep(0.2)

    def _poll_rack(self):
        """Servo pallet rack, for the page only: a failure here shows on the page and nowhere else."""
        if "error" in self.signals:
            self.rack = {"error": "PLC 끊김"}
            return
        if not self.rack_lock.acquire(blocking=False):    # a shelf button is being carried out
            return
        try:
            r = r3_rack.read(self.plc)
            shelf = self.rack_track.update(r, r["run"])
            if shelf:
                LOG.add("info", f"빈 팔레트 -> 서보 랙 {shelf}층 (다음 {r['next']}층)")
            self.rack = r
        except Exception as e:  # noqa: BLE001
            self.rack = {"error": f"{type(e).__name__}: {e}"}
        finally:
            self.rack_lock.release()

    def rack_go(self, shelf):
        """Page button: rack to shelf 1..3 (r3_rack.go checks the belt first)."""
        if not self.rack_lock.acquire(timeout=2):
            raise RuntimeError("랙 명령이 이미 진행 중")
        try:
            LOG.add("cmd", f"page: 서보 랙 {shelf}층으로")
            r3_rack.go(self.plc, shelf)
        except OSError as e:
            raise RuntimeError(f"PLC 통신 실패: {e} - 랙 위치 확인") from e
        finally:
            self.rack_track.rebase()
            self.rack_lock.release()

    def rack_emptied(self):
        self.rack_track.clear()
        LOG.add("cmd", "page: 서보 랙 팔레트 뺐음 (화면 기록만 지움)")

    def _run(self, label, fn, held=False):
        """Run a manual action in a thread, holding the motion lock. held = stops when the button is let go."""
        if self.s.soft_stop.is_set():
            raise RuntimeError("STOP 상태 - 리셋을 먼저 누르세요")
        if not self.s.paused:
            raise RuntimeError("자동 모드 - 수동으로 바꾼 뒤 조작하세요")
        if not self.s.motion.acquire(blocking=False):
            raise RuntimeError("로봇이 다른 동작 중")
        if not self.s.paused:                         # an HMI resume got in between the check and the lock
            self.s.motion.release()
            raise RuntimeError("자동 모드 - 수동으로 바꾼 뒤 조작하세요")
        self.s.hmi_paused = False                     # someone is at the arm: only the page's AUTO starts it again

        def work():
            self.busy_text, self.last_error, self.hold_motion = label, "", held
            LOG.add("cmd", f"page: {label}")
            try:
                fn()
            except EmergencyStop:
                if held and not self.s.soft_stop.is_set():
                    LOG.add("cmd", f"{label}: 손을 떼서 멈춤")
                else:
                    self.last_error = "STOP"
                    LOG.add("stop", f"{label}: stopped")
            except Exception as e:  # noqa: BLE001
                self.last_error = f"{label}: {e}"
                LOG.add("err", self.last_error)
                try:
                    self.s.robot.stop()
                except Exception:  # noqa: BLE001
                    pass
            finally:
                self.busy_text, self.hold_motion = "", False
                self.s.motion.release()
        threading.Thread(target=work, daemon=True).start()

    # ---- pendant deadman
    def deadman_tripped(self):
        h = self.hold
        return self.hold_motion and (h is None or time.time() - h["ts"] > HOLD_TIMEOUT)

    def press(self, body):
        """Button held on the page: first call starts, repeats (every ~100 ms) keep it going."""
        key = json.dumps(body, sort_keys=True)
        h = self.hold
        if h and h["key"] == key:
            h["ts"] = time.time()
            return "held"
        if h and time.time() - h["ts"] < HOLD_TIMEOUT:
            raise RuntimeError("다른 버튼이 눌려 있음")
        self.hold = {"key": key, "ts": time.time()}
        try:
            act = body.get("act")
            if act == "jog":
                self._hold_jog(body["mode"], int(body["axis"]), 1 if float(body["dir"]) > 0 else -1)
            elif act == "goto":
                self.goto(body["point"], body.get("height", "approach"), held=True)
            elif act == "retract":
                self.retract(held=True)
            else:
                raise ValueError(f"unknown hold action {act}")
        except Exception:
            self.hold = None
            raise
        return "started"

    def release(self):
        h, self.hold = self.hold, None
        if h and self.hold_motion:
            self.s.robot.stop()

    def _hold_jog(self, mode, axis, d):
        if mode not in ("task", "joint") or not 0 <= axis <= 5:
            raise ValueError("jog mode task/joint, axis 0..5")
        name = ("XYZUVW"[axis] if mode == "task" else f"J{axis + 1}") + ("+" if d > 0 else "-")
        rob = self.s.robot

        def go():
            vel = max(1, round(JOG_VEL_MAX * self.s.speed_scale))
            lead = (8 + 40 * self.s.speed_scale) if (mode == "task" and axis < 3) else (1.5 + 6 * self.s.speed_scale)
            last, sent = None, 0.0
            while not self.deadman_tripped():
                if self.s.soft_stop.is_set():
                    raise EmergencyStop()
                if mode == "task":
                    cur = rob.pose()
                    tgt = list(cur)
                    tgt[axis] += d * lead
                    p_cur, p_tgt = cur, tgt
                    q_now = rob.joints()
                    try:
                        kin.ik(tgt, q_now)
                    except kin.Unreachable:
                        raise RuntimeError(f"{name}: 더 갈 수 없음 (닿지 않거나 특이점)")
                else:
                    cur = rob.joints()
                    tgt = list(cur)
                    tgt[axis] += d * lead
                    lo, hi = kin.JOINT_LIMITS[axis]
                    if not lo + 2 <= tgt[axis] <= hi - 2:
                        raise RuntimeError(f"{name}: 관절 한계")
                    p_cur, p_tgt = kin.fk(cur), kin.fk(tgt)
                if self.s.fence.violates(p_tgt) and not self.s.fence.violates(p_cur):
                    raise RuntimeError(f"{name}: 측정기 금지 구역 경계 - 더 못 감")
                # a just-sent move is not 'in motion' yet for ~0.1-0.3 s: wait before re-sending,
                # else the real controller answers 'Another motion is running' (12/19)
                settled = time.time() - sent > 0.3
                done = last is None or (settled and not rob.in_motion()) or \
                    (math.dist(cur[:3], last[:3]) < lead * 0.5 if mode == "task" and axis < 3
                     else max(abs(a - b) for a, b in zip(cur, last)) < lead * 0.5)
                if done and rob.jog_to(mode, tgt, vel) is not False:   # False = refused, still moving: retry
                    last, sent = tgt, time.time()
                time.sleep(0.06)
            rob.stop()
        self._run(f"조그 {name}", go, held=True)

    def step(self, mode, axis, d):
        """One small tap step: 1 mm / 0.5 deg."""
        if mode not in ("task", "joint") or not 0 <= axis <= 5:
            raise ValueError("step mode task/joint, axis 0..5")
        rob = self.s.robot
        size = (1.0 if axis < 3 else 0.5) if mode == "task" else 0.5
        name = ("XYZUVW"[axis] if mode == "task" else f"J{axis + 1}") + f"{d * size:+g}"

        def go():
            cur = rob.pose() if mode == "task" else rob.joints()
            tgt = list(cur)
            tgt[axis] += d * size
            p_tgt = tgt if mode == "task" else kin.fk(tgt)
            if self.s.fence.violates(p_tgt) and not self.s.fence.violates(rob.pose()):
                raise RuntimeError("측정기 금지 구역 경계")
            rob.jog_to(mode, tgt, max(1, round(10 * self.s.speed_scale)))
            t0 = time.time()
            time.sleep(0.1)
            while rob.in_motion() and time.time() - t0 < 5:
                if self.s.soft_stop.is_set():
                    rob.stop()
                    raise EmergencyStop()
                time.sleep(0.03)
        self._run(f"한 칸 {name}", go)

    def teach(self, name):
        """Save the arm's current joints as point `name` (r3_points.json)."""
        if name not in R.TAUGHT_J:
            raise ValueError(f"unknown point {name}")
        if self.s.motion.locked():
            raise RuntimeError("움직이는 중에는 저장하지 않음")
        self.s.hmi_paused = False                     # teaching = someone is at the arm (see _run)
        rob = self.s.robot
        q = rob.joints()
        fk_pose = None
        if hasattr(rob, "indy"):
            fk_pose = [float(v) for v in rob.indy.forward_kin(q)["tpos"]]
        p = R.normalize(fk_pose or kin.fk(q))
        if name.startswith("D_"):
            pts = {k: (p if k == name else R.TAUGHT_NOW[k]) for k in ("D_1", "D_2", "D_3")}
            R.KeepOut(pts["D_1"], pts["D_2"], pts["D_3"], R.KEEPOUT_MARGIN, R.KEEPOUT_ABOVE_Z)  # raises if odd
        elif self.s.fence.violates(p):
            raise RuntimeError(f"{name}: 측정기 금지 구역 안이라 저장하지 않음")
        old = R.TAUGHT_NOW.get(name)
        R.save_point(name, q, fk_pose)
        if name.startswith("D_"):
            self.s.fence = R.KeepOut(R.D_1, R.D_2, R.D_3, R.KEEPOUT_MARGIN, R.KEEPOUT_ABOVE_Z)
        moved = f", {math.dist(old[:3], p[:3]):.1f} mm 이동" if old else ""
        LOG.add("cmd", f"티칭 저장: {name} = ({p[0]:.1f}, {p[1]:.1f}, {p[2]:.1f}){moved}  관절 {[round(v, 2) for v in q]}")
        return p

    def _exec(self, moves):
        cur = self.s.robot.pose()
        self.s.check_moves(cur, moves)                           # refuse before moving
        self.last_plan = [m.pose[:3] for m in moves]
        for m in moves:
            self.s.robot.movel(m.pose, m.vel, m.acc, blend=m.blend)

    # ---- commands
    def goto(self, name, height, held=False):
        target = R.TAUGHT_NOW.get(name)
        if target is None:
            raise ValueError(f"{name}: 티칭 안 됨")
        if name.startswith("D_"):
            raise ValueError("D_ 점은 금지 구역 경계라 그리로 보내지 않음 (조그로 가서 저장)")
        tgt = self.s.off(target)

        def go():
            cur = self.s.robot.pose()
            if name == "HOME":
                moves = self.s.travel_to(cur, tgt, False, "HOME")
            else:
                appr = R.backoff(tgt, R.APPROACH_CLEARANCE)
                if height == "grip":
                    moves = self.s.travel_to(cur, appr, False, f"GOTO[{name}]", land=R.backoff(tgt, R.CREEP_DISTANCE))
                    moves += self.s.touch(tgt, False, f"GOTO[{name}]")
                else:
                    moves = self.s.travel_to(cur, appr, False, f"GOTO[{name}]")
            self._exec(moves)
        self._run(f"{name} 로 이동 ({'파지 높이, 마지막 저속' if height == 'grip' else '접근 +%d mm' % R.APPROACH_CLEARANCE})", go, held)

    def retract(self, held=False):
        def go():
            p = self.s.robot.pose()
            self._exec([R.Move("RETRACT", R.backoff(p, R.APPROACH_CLEARANCE), self.s.sp(R.NEAR_VEL), self.s.sp(R.NEAR_ACC))])
        self._run(f"툴 방향 {R.APPROACH_CLEARANCE:.0f} mm 후퇴", go, held)

    def gripper(self, close, force=False):
        job = self.s.state.d["job"]
        if not close and job and job["holding"]:
            if not force:
                raise RuntimeError(f"{job['code']} 작업이 부품을 잡은 채 멈춰 있음 - 열면 그 작업은 취소됨 (확인 후 다시 열기)")
            self.s.state.d["job"] = None
            self.s.state.save()
            LOG.add("cmd", f"page: {job['code']} 작업 취소 - 잡고 있던 부품은 작업자가 치움")
        self._run(f"그리퍼 {'닫기' if close else '열기'}", lambda: self.s.robot.gripper(close))

    def test_job(self, code):
        if code not in R.JOB_NAMES:
            raise ValueError("job code 101/102/103/111/112/113/201")
        if self.fake_plc:                             # play the ladder: D312 + START, switch to AUTO
            self.plc.poke(R.JOB_REG, code)
            self.plc.poke("M101", 1)
            self.plc.poke(R.HS["START"], 1)
            self.set_auto(True)
            return

        def go():                                     # real PLC: run the job without the handshake
            plan, home = self.s.plan(code, self.s.robot.pose(), *self._resume_args())
            self.last_plan = [m.pose[:3] for _, _, segs in plan for _, mv in segs for m in mv] + [m.pose[:3] for m in home]
            resumed = bool(self.s.state.saved_job())
            if not resumed and self.s.state.d["job"]:
                self.s.state.d["job"] = None            # execute() saves the job once the part is gripped
                self.s.state.save()
            t0 = time.time()
            try:
                self.s.execute(code, plan, home)
            except BaseException as e:
                self.report_job(code, t0, error="STOP" if isinstance(e, EmergencyStop) else f"{type(e).__name__}: {e}",
                                resumed=resumed, test=True)
                raise
            self.report_job(code, t0, resumed=resumed, test=True)
        self._run(f"시험 작업 {code} {R.JOB_NAMES[code]} (PLC 핸드셰이크 없이)", go)

    def _resume_args(self):
        job = self.s.state.saved_job()
        return (job["op"], job["holding"]) if job else (0, False)

    def preview(self, code):
        plan, home = self.s.plan(code, self.s.robot.pose(), *self._resume_args())
        self.last_plan = [m.pose[:3] for _, _, segs in plan for _, mv in segs for m in mv] + [m.pose[:3] for m in home]
        return [f"{m.phase}  ({m.pose[0]:.0f}, {m.pose[1]:.0f}, {m.pose[2]:.0f})  v{m.vel}"
                for _, _, segs in plan for _, mv in segs for m in mv] + [f"{m.phase}" for m in home]

    def set_speed(self, v):
        """Speed scale, 5..100 %. A job already running keeps its planned speeds, except level moves not sent yet."""
        v = round(max(0.05, min(1.0, float(v))), 2)
        old, self.s.speed_scale = self.s.speed_scale, v
        LOG.add("cmd", f"speed x{old} -> x{v}")
        return v

    def set_travel(self, v):
        """Level moves of a job only (to the pick, pick -> place, home), x the speed scale.
        Also a running job, for the moves not sent yet."""
        v = round(max(R.TRAVEL_BOOST_MIN, min(R.TRAVEL_BOOST_MAX, float(v))), 2)
        old, self.s.travel_boost = self.s.travel_boost, v
        LOG.add("cmd", f"travel x{old} -> x{v} (empty v{self.s.travel_sp(False, True)[0]}, carrying v{self.s.travel_sp(True, True)[0]})")
        return v

    def set_auto(self, auto):
        if auto and self.s.soft_stop.is_set():
            raise RuntimeError("STOP 상태 - 리셋을 먼저 누르세요")
        if auto and [o for o in self.others if o["name"] in ("r3.py", "r3_gripper.py")]:
            raise RuntimeError("이 PC에서 다른 R3 프로그램이 돌고 있음 - 프로그램 탭에서 먼저 종료하세요")
        if auto and not self.prog["alive"]:
            raise RuntimeError("R3 프로그램이 멈춰 있음 (다시 시작 중)")
        was = self.on_line()
        self.s.hmi_paused = False
        if auto:
            try:
                held = self.plc.bit(R.HS["ERROR"])
            except Exception as e:  # noqa: BLE001
                raise RuntimeError(f"PLC를 읽을 수 없음: {e}") from e
            if held:                                  # M444 blocks START: the loop clears it once READY is on
                self.s.clear_req = True
                LOG.add("cmd", "page: 에러 확인함 - READY 켠 뒤 M444 해제")
            self.s.paused = False
        LOG.add("cmd", f"page: {'AUTO - waiting for PLC START' if auto else 'MANUAL - PLC START ignored'}")
        if not auto:
            self.s.paused = True
            self.s.clear_req = False
        if not self.fake_plc and was != (not self.s.paused):
            self.report("r3.run_state", {"auto": not self.s.paused})

    def stop(self):
        self.s.soft_stop.set()
        self.s.hmi_paused = False
        self.s.paused = True
        self.s.robot.stop()
        LOG.add("stop", "page: STOP")

    def reset(self):
        """STOP release + robot fault clear (COLLISION / VIOLATE, like Conty's recover). Stays MANUAL."""
        self.s.soft_stop.clear()
        self.last_error = ""
        try:
            before = self.view.status().get("op_state", "")
        except Exception:  # noqa: BLE001
            before = ""
        if before and not before.startswith(("IDLE", "MOVING")):
            LOG.add("cmd", f"page: RESET - 로봇 에러 해제 중 ({before})")
            try:
                self.s.robot.recover()
                LOG.add("cmd", "로봇 에러 해제됨 -> IDLE. 자리에서 움직이지 않음: 조그나 '툴 방향 후퇴'로 빼낸 뒤 진행")
            except Exception as e:  # noqa: BLE001
                self.last_error = f"로봇 에러 해제 실패: {e}"
                LOG.add("err", self.last_error)
                return
        LOG.add("cmd", "page: RESET (stop released, still MANUAL)")

    def set_counts(self, key, value):
        if key == "pallets":
            self.s.state.d["pallets"] = int(value)
        else:
            self.s.state.d["boxes"][key] = int(value)
        self.s.state.save()
        LOG.add("cmd", f"page: {key} = {value} (operator)")
        self.report_box(key, int(value), "pendant")

    def report_box(self, key, value, by):
        """Box emptied / count set by hand: always to the hub (also in MANUAL) - the DB's slot -> pack map
        for that box starts over here."""
        if not self.fake_plc:
            self.report("r3.box_count", {"box": key, "count": value, "by": by})

    def cancel_job(self):
        self.s.state.d["job"] = None
        self.s.state.save()
        LOG.add("cmd", "page: saved job cancelled (operator takes care of any held part)")

    # ---- state for the page
    def snapshot(self, since):
        try:
            rs = self.view.status()
        except Exception as e:  # noqa: BLE001
            rs = {"op_state": f"no data: {type(e).__name__}", "ok": False, "p": None, "q": None, "do0": None, "do1": None}
        p = rs.get("p")
        return {
            "mode": "AUTO" if not self.s.paused else "MANUAL", "stop": self.s.soft_stop.is_set(),
            "busy": self.busy_text or ("PLC 작업 실행 중" if self.s.motion.locked() else ""),
            "error": self.last_error, "label": self.mode_label, "fake_plc": self.fake_plc,
            "speed": self.s.speed_scale, "travel": self.s.travel_boost,
            "travel_v": [self.s.travel_sp(False, True)[0], self.s.travel_sp(True, True)[0]],
            "robot": rs, "in_keepout": bool(p) and self.s.fence.violates(p),
            "signals": self.signals, "rack": self.rack | {"got": self.rack_track.got}, "state": self.s.state.d, "events": LOG.since(since),
            "now": time.time(), "boot": BOOT,
            "plan": self.last_plan, "held": self.hold_motion,
            "prog": {k: v for k, v in self.prog.items() if k != "restart_req"} | {
                "uptime": int(time.time() - self.prog["since"]) if self.prog["since"] else 0,
                "ready": bool(self.signals.get("M440")), "cycle_busy": self.prog["job"] is not None},
            "others": self.others,
            "hub": self.hub_status(),
        }

    def hub_status(self):
        if not self.hub:
            return None
        h = self.hub
        st = dict(getattr(h, "stats", {}))
        try:
            pending = h.pending_bytes()
        except Exception:  # noqa: BLE001
            pending = None
        return {"url": h.url, "sent": st.get("sent", 0), "errors": st.get("errors", 0) + st.get("spool_errors", 0),
                "last_error": h.last_error or "", "pending_bytes": pending}

    def layout(self):
        pts = {k: v[:3] for k, v in R.TAUGHT_NOW.items() if v is not None}
        saved = {}
        if R.POINTS_FILE.exists():
            try:
                saved = {k: v.get("t", "") for k, v in json.loads(R.POINTS_FILE.read_text(encoding="utf-8")).items()}
            except Exception:  # noqa: BLE001
                pass
        return {"points": pts, "poses": {k: v for k, v in R.TAUGHT_NOW.items() if v is not None},
                "joints": {k: v for k, v in R.TAUGHT_J.items() if v is not None}, "saved": saved,
                "derived": {"CONVEYOR_PALLET_HOUSING_DROP": "팔레트 내려놓기 X/Y + 컨베이어 집기 높이",
                            **{b["slots"][3]: f"{b['slots'][1]} + {b['slots'][2]} - {b['slots'][0]} (네 번째 모서리, 저장하면 그 값 사용)"
                               for b in R.BOXES.values() if len(b["slots"]) == 4 and R.TAUGHT_J.get(b["slots"][3]) is None}},
                "tcp": kin.TCP_MM, "zone": self.s.fence.poly, "margin": R.KEEPOUT_MARGIN,
                "clearance": R.DETOUR_CLEARANCE, "base_r": R.BASE_MIN_R, "rack_mm": r3_rack.SHELF_MM, "conn": self.conn,
                "travel_z": R.TRAVEL_Z, "bits": WATCH_BITS, "words": WATCH_WORDS,
                "robot_writes": sorted(ROBOT_WRITES), "jobs": {str(k): v for k, v in R.JOB_NAMES.items()},
                "boxes": {b["key"]: b["name"] for b in R.BOXES.values()},
                "box_slots": {b["key"]: len(b["slots"]) for b in R.BOXES.values()}}


# ==============================================================================
# HTTP
# ==============================================================================
def make_handler(dash: Dash, pin: str = ""):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/" or self.path.startswith("/index"):
                return self._send(200, (STATIC / "r3_dashboard.html").read_bytes(), "text/html; charset=utf-8")
            if self.path.split("?")[0] == "/watch":                  # read-only screen (monitor, video)
                return self._send(200, (STATIC / "r3_watch.html").read_bytes(), "text/html; charset=utf-8")
            if self.path.startswith("/static/"):
                name = self.path[len("/static/"):].split("?")[0]
                f = STATIC / name
                if "/" in name or "\\" in name or ".." in name or not f.is_file():
                    return self._send(404, {"error": "not found"})
                ctype = {"js": "text/javascript", "css": "text/css", "html": "text/html"}.get(f.suffix[1:], "application/octet-stream")
                return self._send(200, f.read_bytes(), ctype + "; charset=utf-8")
            if self.path == "/api/layout":
                return self._send(200, dash.layout())
            if self.path.startswith("/api/state"):
                since = int(self.path.split("since=")[1]) if "since=" in self.path else 0
                return self._send(200, dash.snapshot(since))
            self._send(404, {"error": "not found"})

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
            cmd = self.path.rsplit("/", 1)[-1]
            # LAN (tablet): watching is free, STOP is always allowed, everything else needs the PIN
            local = self.client_address[0] in ("127.0.0.1", "::1")
            free = cmd in ("stop", "release")                     # never blocked: stopping is always allowed
            if pin and not local and not free and not hmac.compare_digest(self.headers.get("X-Pin", ""), pin):
                return self._send(401, {"ok": False, "error": "PIN이 필요합니다", "need_pin": True})
            if not local and cmd not in ("hold", "release"):
                LOG.add("cmd", f"[{self.client_address[0]}] {cmd} {json.dumps(body, ensure_ascii=False)}")
            try:
                out = None
                if cmd == "hold":
                    out = dash.press(body)
                elif cmd == "release":
                    dash.release()
                elif cmd == "step":
                    dash.step(body["mode"], int(body["axis"]), 1 if float(body["dir"]) > 0 else -1)
                elif cmd == "teach":
                    out = dash.teach(body["point"])
                elif cmd == "gripper":
                    dash.gripper(bool(body["close"]), bool(body.get("force")))
                elif cmd == "job":
                    dash.test_job(int(body["code"]))
                elif cmd == "preview":
                    out = dash.preview(int(body["code"]))
                elif cmd == "speed":
                    out = dash.set_speed(body["value"])
                elif cmd == "travel":
                    out = dash.set_travel(body["value"])
                elif cmd == "auto":
                    dash.set_auto(bool(body["on"]))
                elif cmd == "restart_program":
                    dash.restart_program()
                elif cmd == "kill_other":
                    dash.kill_other(int(body["pid"]))
                elif cmd == "stop":
                    dash.stop()
                elif cmd == "reset":
                    dash.reset()
                elif cmd == "counts":
                    dash.set_counts(body["key"], body["value"])
                elif cmd == "rack_go":
                    dash.rack_go(int(body["shelf"]))
                elif cmd == "rack_emptied":
                    dash.rack_emptied()
                elif cmd == "cancel_job":
                    dash.cancel_job()
                elif cmd == "poke":
                    dash.plc.poke(body["dev"], int(body["value"]))
                else:
                    return self._send(404, {"error": f"unknown command {cmd}"})
                self._send(200, {"ok": True, "out": out})
            except (StationError, RuntimeError, ValueError, PermissionError, KeyError) as e:
                self._send(400, {"ok": False, "error": str(e)})
    return H


# ==============================================================================
# MAIN
# ==============================================================================
def main():
    ap = argparse.ArgumentParser(description="R3 dashboard")
    ap.add_argument("--robot", nargs="?", const=R.ROBOT_IP)
    ap.add_argument("--plc", default=R.PLC_IP)
    ap.add_argument("--port", type=int, default=R.PLC_PORT)
    ap.add_argument("--fake-robot", action="store_true")
    ap.add_argument("--fake-plc", action="store_true")
    ap.add_argument("--speed", type=float, default=0.3)
    ap.add_argument("--z-offset", type=float, default=0.0)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--http-port", type=int, default=8780)
    ap.add_argument("--lan", action="store_true", help="open to the local network (tablet); control needs a PIN")
    ap.add_argument("--pin", default="", help="PIN for --lan (default: random 4 digits)")
    ap.add_argument("--hub", help="pack line hub (e.g. http://192.168.3.92:8771): every log line + job results "
                                  "go there via logs/r3_station.jsonl. Hub off = the robot does not care")
    a = ap.parse_args()
    if not a.fake_robot and not a.robot:
        ap.error("--robot [IP] or --fake-robot")

    sys.stdout = Tee(sys.stdout)
    fake = a.fake_robot or a.fake_plc
    state = R.State(R.HERE / "logs" / "fake" / R.STATE_FILE.name if fake else R.STATE_FILE)

    raw_plc = R.make_fake_plc(0) if a.fake_plc else PLC(a.plc, a.port)
    if a.fake_plc:
        raw_plc.mem[R.HS["START"]] = 0
        raw_plc.mem["M101"] = 1
        r3_rack.FakeRack(raw_plc).start()
    plc = RecPLC(raw_plc, writable=a.fake_plc)

    holder = {}
    stop_check = lambda: (holder["s"].soft_stop.is_set() or ("d" in holder and holder["d"].deadman_tripped())  # noqa: E731
                          or bool(R.EMG and plc.bit(R.EMG)))
    if a.fake_robot:
        R.POINTS_FILE = R.HERE / "logs" / "fake" / "r3_points.json"   # sim teaching never touches the real file
        R.POINTS_FILE.parent.mkdir(parents=True, exist_ok=True)
        base = SimRobot(R.HOME, stop_check)
        view = base
    else:
        from neuromeka import IndyDCP3
        R.refresh_from_robot(IndyDCP3(robot_ip=a.robot, index=0))
        base = R.R3Robot(a.robot, stop_check=stop_check)
        view = RealRobotView(base)
    station = R.R3Gripper(plc, RecRobot(base), state, speed_scale=a.speed, z_offset=a.z_offset)
    holder["s"] = station

    label = f"{'sim arm' if a.fake_robot else 'R3 ' + a.robot} · {'fake PLC' if a.fake_plc else 'PLC ' + a.plc} · speed x{a.speed}"
    conn = {"robot": "시뮬레이션" if a.fake_robot else f"R3 {a.robot}", "robot_real": not a.fake_robot,
            "plc": "가짜 PLC" if a.fake_plc else f"PLC {a.plc}:{a.port}", "plc_real": not a.fake_plc,
            "speed": a.speed, "z_offset": a.z_offset}
    dash = Dash(station, plc, view, a.fake_plc, label, conn)
    holder["d"] = dash
    if a.hub:   # add-on (line independence): any failure here = no hub, the robot runs the same
        try:
            sys.path.insert(0, str(R.HERE.parent))
            from bridge.hub_client import HubClient
            spool = R.HERE / "logs" / ("fake" if fake else "") / "r3_station.jsonl"
            dash.hub = HubClient(a.hub, "R3", spool, info={"script": "r3_dashboard.py", "mode": label}).start()
            LOG.sink = dash.log_to_hub
            conn["hub"] = a.hub
            print(f"허브로 보냄: {a.hub} (station R3, {spool})")
        except Exception as e:  # noqa: BLE001
            dash.hub = None
            print(f"허브 준비 실패, 허브 없이 진행: {type(e).__name__}: {e}")
    dash.start()
    LOG.add("cmd", f"dashboard up: {label}. MANUAL - nothing moves until you click.")
    pin = ""
    if a.lan:
        a.host = "0.0.0.0"
        pin = a.pin or f"{secrets.randbelow(10000):04d}"
    srv = ThreadingHTTPServer((a.host, a.http_port), make_handler(dash, pin))
    print(f"R3 dashboard: http://127.0.0.1:{a.http_port}  (Ctrl+C to quit)")
    if a.lan:
        ips = sorted({i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
                      if not i[4][0].startswith(("127.", "169.254."))})
        for ip in ips:
            print(f"  태블릿 (같은 네트워크): http://{ip}:{a.http_port}")
        print(f"  조작 PIN: {pin}   (보기는 PIN 없이, STOP은 언제나 PIN 없이)")
        LOG.add("cmd", f"LAN 열림: {', '.join(f'http://{ip}:{a.http_port}' for ip in ips)} - 조작 PIN 필요")
    stop_on_close()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        dash.quit = True
        station.robot.stop()
        dash.loop_thread.join(2)                     # READY, BUSY OFF
        srv.server_close()


if __name__ == "__main__":
    main()
