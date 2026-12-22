"""
Pallet stash at the end of the .110 conveyor: a servo rack with 3 shelves (view + shelf buttons for r3_dashboard).

The ladder owns it. The end sensor X102 + 2 s (T20) = the empty pallet is on the shelf that stands at belt
height; the rack then goes to the next shelf (1 -> 2 -> 3 -> 1). People take the pallets out by hand.
The rack has no sensor for that and the ladder does not check it, so `got` is only "a pallet went in at ..."
as seen since this program started, never proof that a shelf is full or empty.

Nothing in the ladder or the robot loop waits for this. The only writes are go(), on an operator's click, with the
ladder's own devices:
  line running (M101)  D720 = shelf - 1, SET M720: the ladder's own "go to the shelf in D720"; the next pallet goes there
  line stopped         M606 / M607 / M605, its buttons for shelf 1 / 2 / 3, held for 0.5 s. M606 and M607 are new
                       (docs/ladder-fixes-1221/rack); without them in the PLC shelf 1 and 2 only report "did not start"
Addresses: PLC(R1~R3)/R3/192.168.3.110/2026-12-11 (work notes), ladder 2026-12-21 steps 276-420.
"""
import threading
import time
from datetime import datetime

# servo position (mm) with shelf 1 / 2 / 3 at belt height: positioning data No.1-3, work notes 12-11
SHELF_MM = (379.2888, 317.3481, 258.7185)
STOPPED_BTN = ("M606", "M607", "M605")
AT_MM = 1.0                                   # this close = the shelf stands at belt height


def read(plc):
    """All rack signals in a few block reads. plc: anything with bits(dev, n) / words(dev, n)."""
    m = plc.bits("M700", 31)                  # M700..M730
    s = plc.bits("X80", 21)                   # X80..X94 servo module
    d = plc.words("D703", 22)                 # D703..D724
    p = plc.bits("M101", 4)                   # M101 run, M102..M104 pack at the stopper
    x = plc.bits("X100", 3)
    rework = plc.bits("M470", 2)
    raw = (d[0] & 0xFFFF) | ((d[1] & 0xFFFF) << 16)          # DWORD, 0.1 um
    mm = (raw - (1 << 32) if raw & 0x80000000 else raw) / 10000.0
    homed = bool(m[0])
    near = min(range(3), key=lambda i: abs(SHELF_MM[i] - mm))
    fwd, rev = plc.bits("Y123", 2)
    r = {"homed": homed, "entering": bool(m[3]), "belt_req": bool(m[30]),
            "moving": bool(m[20] or m[21] or s[0x0C]), "ready": bool(s[0]), "fault": bool(s[8]),
            "err": d[2] & 0xFFFF, "warn": d[3] & 0xFFFF, "mm": round(mm, 2),
            "at": near + 1 if homed and abs(SHELF_MM[near] - mm) <= AT_MM else None,
            "next": d[17] + 1 if 0 <= d[17] <= 2 else None,      # shelf the next pallet goes to
            "end": bool(x[2]), "belt": "rev" if rev else "fwd" if fwd else "stop", "run": bool(p[0]),
            "pack": bool(any(p[1:]) or x[0] or x[1] or d[21]), "rework": bool(any(rework))}
    r["block"] = blocked(r)
    return r


def blocked(r):
    """Why the rack must not be moved by hand now ("" = it may). A pallet may be on its way into the shelf whenever the
    belt runs or a pack is on it; the longest move (1 <-> 3, about 7 s) is over before a new pack gets from .120
    through the stopper to the end."""
    if not r["ready"] or r["fault"]:
        return "서보 에러 또는 준비 안 됨"
    if not r["homed"]:
        return "원점이 안 잡힘"
    if r["moving"]:
        return "층 이동 중"
    if r["end"] or r["entering"]:
        return "끝 센서에 팔레트가 있음"
    if r["belt"] != "stop" or r["belt_req"]:
        return "벨트가 도는 중"
    if r["rework"]:
        return "재투입 중"
    if r["run"] and r["pack"]:
        return "벨트에 팩이 있음"
    return ""


def go(plc, shelf):
    """Operator's click: stand shelf 1..3 at belt height. Raises RuntimeError with the reason when it must not move."""
    if shelf not in (1, 2, 3):
        raise ValueError("층은 1, 2, 3")
    r = read(plc)                             # fresh, not the page's last value
    if r["block"] or plc.bit("M300"):
        raise RuntimeError(f"랙을 움직일 수 없음: {r['block'] or '비상정지'}")
    if r["run"]:
        plc.set_bit("M722", False)            # else the first pack sends it once more
        plc.set_word("D720", shelf - 1)
        if r["at"] != shelf:
            plc.set_bit("M720", True)         # the ladder resets it when the move is done
    elif r["at"] != shelf:
        btn = STOPPED_BTN[shelf - 1]
        try:
            plc.set_bit(btn, True)
            time.sleep(0.5)
        finally:
            plc.set_bit(btn, False)
    if r["at"] != shelf:
        time.sleep(0.5)
        n = read(plc)
        if not n["moving"] and n["at"] != shelf:
            hint = "" if r["run"] or shelf == 3 else f" (.110 래더에 {STOPPED_BTN[shelf - 1]}이 들어갔는지도)"
            raise RuntimeError(f"PLC가 층 이동을 시작하지 않음 - 랙과 서보 상태 확인{hint}")


class Tracker:
    """Which shelf got a pallet, from D720 stepping while the line runs (M101 rising sets D720 = 0: not a pallet)."""

    def __init__(self):
        self.got, self.prev = [None, None, None], None

    def update(self, r, running):
        """Returns the shelf (1..3) that just got a pallet, or None."""
        p, self.prev = self.prev, (r["next"], running)
        if not p or not p[1] or not running or not p[0] or r["next"] != p[0] % 3 + 1:
            return None
        self.got[p[0] - 1] = datetime.now().strftime("%H:%M")
        return p[0]

    def rebase(self):
        """D720 was set by hand: the next step is counted from the new value."""
        self.prev = None

    def clear(self):
        self.got = [None, None, None]


class FakeRack(threading.Thread):
    """--fake-plc: plays the ladder's rack part. A finished sort job (BUSY M442 off, result D441) sends the empty
    pallet to the end; M720 / M605..M607 move the rack as the ladder does."""
    SPEED = 1000 / 60.0                       # mm/s, as the positioning data
    TICK = 0.05

    def __init__(self, fake):
        super().__init__(daemon=True)
        self.m, self.target = fake.mem, None
        self.m.update({"M700": 1, "D720": 0, "X80": 1, "M720": 1})
        self._pos(SHELF_MM[2])

    def _pos(self, mm):
        raw = round(mm * 10000)
        self.mm, self.m["D703"], self.m["D704"] = mm, raw & 0xFFFF, raw >> 16

    def _servo(self):
        run = self.m.get("M101")
        if not run:
            self.m["M720"] = 0
        if self.target is None:
            hit = None if run else next((i for i, b in enumerate(STOPPED_BTN) if self.m.get(b)), None)
            self.target = self.m["D720"] if self.m.get("M720") else hit
        if self.target is None:
            return
        d, step = SHELF_MM[self.target] - self.mm, self.SPEED * self.TICK
        self._pos(self.mm + max(-step, min(step, d)))
        self.m["X8C"] = int(abs(d) > step)
        if not self.m["X8C"]:
            self.target, self.m["M720"] = None, 0

    def run(self):
        last, t0 = 0, None
        while True:
            time.sleep(self.TICK)
            self._servo()
            busy = self.m.get("M442", 0)
            if last and not busy and self.m.get("D441") in (101, 102, 103, 111, 112, 113):
                t0 = time.time()
                self.m["Y123"] = self.m["M730"] = 1
            last = busy
            if t0 and time.time() - t0 > 3:
                self.m["X102"] = self.m["M703"] = 1
            if t0 and time.time() - t0 > 5:
                t0 = None
                self.m["D720"] = (self.m["D720"] + 1) % 3
                self.m["X102"] = self.m["M703"] = self.m["Y123"] = self.m["M730"] = 0
                self.m["M720"] = 1
