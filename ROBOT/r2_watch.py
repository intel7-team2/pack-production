"""Read-only screen for R2: http://127.0.0.1:8782 (r2.py --watch, and r2_topplace.py --watch for the run without a PLC)

Copies what the program already reads and writes (see robot_watch.py). PLC addresses and taught points come from the
program's own constants, so the screen follows when they are changed there. Page: static/r2_watch.html
"""
import time

from robot_watch import SimRobot, TapPLC, WatchBase, tap  # noqa: F401 - SimRobot: r2.py, r2_topplace.py

# The lids sit on four printed holders on top of a box (two posts each). Spacing measured from a 12/19 photo with the
# 66 mm lid as the ruler, so about +-10 mm. The programs have one taught pick point, so the screen takes it as slot 1 (nearest to the robot, like R3) and places 2-4 from the pitch:
# 2 = further in x, 3 = further in y. If the taught point is another corner, change these signs.
LID_PITCH = (120.0, 145.0)
SLOT_NEAR = 40.0                                             # mm: a pick this close to a slot counts as that slot


def lid_box(pick):
    x, y, z = pick[:3]
    dx, dy = (p if v >= 0 else -p for p, v in zip(LID_PITCH, (x, y)))
    return [(x + a * dx, y + b * dy, z) for a, b in ((0, 0), (1, 0), (0, 1), (1, 1))]


IDLE, CHECK, JUDGE, PICK, ALIGN, PLACE, HOME = range(7)      # = D251 of the .130 ladder


class Watch(WatchBase):
    page = "r2_watch.html"

    def __init__(self, meta):
        super().__init__(meta)
        self.step, self.times, self.count = IDLE, {}, 0      # times: step -> [start, end]
        self.held = self.placed = False
        self.t0 = self.t1 = self.result = None
        self.slot, self.taken = 0, set()                     # lid box: slot it goes to, slots it has emptied
        self.seen = {}                                       # sensor bits the program looked at in this cycle

    def set_step(self, n):
        now = time.time()
        if self.step in self.times and self.times[self.step][1] is None:
            self.times[self.step][1] = now
        self.step = n
        if n:
            self.times[n] = [now, None]

    def on_plc(self, dev, v, wrote):
        super().on_plc(dev, v, wrote)
        if not wrote:
            self.seen[dev] = int(v)
        elif dev == self.meta["dev"].get("step") and self.t0 and not self.t1:
            self.set_step(int(v))

    def on_cycle(self, start=1):
        if start <= 1 or not self.count:
            self.count += 1
            self.times = {}
            self.placed = False
        self.seen, self.step, self.result = {}, IDLE, None
        self.t0, self.t1 = time.time(), None

    def on_cycle_end(self, result=None, *_a):
        self.set_step(IDLE)
        self.result = result if isinstance(result, int) else None
        self.t1 = time.time()

    # ---- r2.py
    def attach(self, station):
        self.station = station
        self.held = station.held                             # D253 = 1 at start: the lid was left in the gripper
        tap(station, "cycle", self.on_cycle, self.on_cycle_end, lambda e: self.on_cycle_end())
        for name in ("move_l", "move_j"):
            tap(station, name, lambda pose, speed=50: (self.at_pick(pose), self.on_move(station.target(pose), station.speed(speed))))
        tap(station, "set_held", self.on_held)
        self.tap_robot(station.robot)

    def at_pick(self, pose):
        if self.held or self.step != PICK:
            return
        for i, (x, y, _z) in enumerate(self.meta["picks"], 1):
            if abs(pose[0] - x) < SLOT_NEAR and abs(pose[1] - y) < SLOT_NEAR:
                self.slot = i
                if i in self.taken:                          # back at an emptied slot: the operator has filled the box
                    self.taken = set()
                return

    def on_held(self, held):
        if held and not self.held and self.slot:
            self.taken = self.taken | {self.slot}
        if self.held and not held and self.step == PLACE:
            self.placed = True
        self.held = bool(held)

    # ---- r2_topplace.py: no PLC and no step numbers, the step follows from where it goes
    def attach_top(self, job, m, count):
        self.station, self.meta["count"] = job, count
        tap(job, "cycle", self.on_cycle, lambda *a: self.on_cycle_end(1), lambda e: self.on_cycle_end())

        def on_joint(name, q):
            if name == "HOME":                               # after the last lid
                self.t1 = None
            self.set_step(HOME if name == "HOME" else PICK)
            self.log("move", f"{name} ({', '.join(f'{x:.0f}' for x in q)})°  v{job.sp(m.SPEED_MOVE)}")

        def on_move(pose, speed):
            if self.held and tuple(pose[:2]) == m.PLACE[:2]:
                want = PLACE if pose[2] <= m.PLACE[2] else ALIGN
                if self.step != want:
                    self.set_step(want)
            self.at_pick(pose)
            self.on_move(pose, job.sp(speed))

        def on_grip(close):
            if self.held and not close and self.step == PLACE:
                self.placed = True
            if close and self.slot:
                self.taken = self.taken | {self.slot}
            self.held = bool(close)
        tap(job, "move_joint", on_joint, lambda r, name, q: self.on_cycle_end(1) if name == "HOME" else None)
        tap(job, "move", on_move)
        tap(job, "grip", None, lambda r, close: on_grip(close))
        self.tap_robot(job.robot)

    # ---- for the page
    def snapshot(self, since):
        st = self.station
        return {**self.base(since, st.robot if st else None), "step": self.step, "count": self.count,
                "times": {str(k): list(v) for k, v in list(self.times.items())}, "held": self.held, "placed": self.placed,
                "t0": self.t0, "t1": self.t1, "result": self.result, "seen": dict(self.seen),
                "slot": self.slot, "taken": sorted(self.taken),
                "pack": getattr(st, "pack_id", None)}


def start(plc, port, m, conn):
    """m = the r2 module. Returns (watch, plc to use from now on)."""
    dev = {**{k.lower(): v for k, v in m.HS.items()}, "run": m.RUN, "emg": m.EMG, "step": m.STEP, "judge": m.V1_JUDGE,
           "mag": m.MAG_CNT, "pos": m.POS_OK, "stopper": m.STOPPER_UP, "lid": m.MAG_PRESENT, "grip": m.GRIP_SENSOR,
           "dir": m.LID_DIR, "align": m.ALIGN, "seat": m.SEAT}
    w = Watch({"script": "r2.py", "dev": dev, "picks": lid_box(m.MAG_PICK), "place": m.PLACE[:3], "spring": m.SPRING_CONTACT, "conn": conn})
    w.err_bit = m.HS["ERROR"]
    return w, w.go(port, plc)


def start_top(port, m, conn):
    """m = the r2_topplace module"""
    w = Watch({"script": "r2_topplace.py", "dev": {}, "picks": lid_box(m.PICK), "place": m.PLACE[:3], "spring": 0, "conn": conn})
    w.go(port)
    return w


class SimArm(SimRobot):
    """r2_topplace.py also sends joint moves straight to the controller object"""
    ACC = 30

    def __init__(self, q):
        import indy7_kin
        super().__init__(indy7_kin.fk(q, tcp=0))
        self.q, self.indy = list(q), self

    def movej(self, jtarget, vel_ratio, acc_ratio):
        self.move_q(jtarget, vel_ratio)

    def get_robot_data(self):
        return {"q": self.q, "p": self.p, "op_state": 5}

    def _wait(self):
        self.get_robot_data()
