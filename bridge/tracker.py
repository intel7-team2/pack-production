"""Pallet tracker: gives each pallet a number and follows it zone by zone, first in first out.

No PLC holds a pack number yet (HMI D200/D250/D300 are not written by anyone, and there is no pallet QR),
so the bridge numbers pallets itself, like the 2A bridge numbered cells before the PLC had a cell number.

    [[tracker.zone]]   name = "r1"  enter = "r1.housing"  create = true    # a new pallet appears here
    [[tracker.zone]]   name = "v1"  enter = "v1.arrive"                     # takes the oldest pallet of r1
    ...
    [[tracker.zone]]   name = "out" enter = "main.exit"  release = true    # leaves the line

An `enter` edge moves the oldest pallet of the previous zone into this one. A rule can then say
entity = "zone:v1" to mean "the pallet at the vision 1 stop" (the oldest one in that zone).

Limits, on purpose:
- It trusts the sensors. A missed or doubled edge shifts the numbering until the line is empty; it is
  counted (`lost`, `phantom`) and shown, never guessed around. RESET (live API) clears all zones.
- `min_gap_ms` ignores a second edge too soon after the first (sensor chatter, a pallet rocking at a stop).
- Without `leave` (below) a pallet taken off by hand is not seen. Clear the line and RESET.
When the cell/pallet QR works, the QR value replaces the number at the zone that reads it.

Taken off by hand (12/19). A zone with `leave` knows more than "entered":

    leave         = "v1.step==4"        the station let the pallet go ("tag", "!tag" or "tag==4|8", on its rise;
                                        a level that is already on counts once the sensor lets go)
    moving        = "r2.conveyor"       belt the pallet travels on. The travel clock runs only while it runs, so an
                                        emergency stop or a full next station never looks like a lost pallet
    max_transit_s = 10                  still not at the next zone after this much belt time: `missing`
    lift          = true                the sensor stays on while a pallet stands here. Off for lift_s without
                                        `leave`: somebody took it off (`missing`), also while the line is stopped
    last          = true                after this zone only the empty carrier goes on: never `missing`

A missing pallet leaves the queue, so the next one keeps its own number. Put back where it was, or late, it is
`found` with its old number. `transits` keeps the last travel times per zone: set max_transit_s from those.
"""
from __future__ import annotations

import collections
import threading
import time
from dataclasses import dataclass, field

from .core import Link
from .line import Line


@dataclass
class Zone:
    name: str
    enter: str
    falling: bool = False
    create: bool = False
    release: bool = False
    min_gap_s: float = 1.0
    pallets: collections.deque = field(default_factory=collections.deque)
    prev: bool | None = None
    last_edge: float = 0.0
    entered: int = 0
    leave: tuple | None = None      # (tag, falling, values or None)
    moving: str | None = None
    max_transit_s: float = 0.0
    lift: bool = False
    last: bool = False
    running: str | None = None
    prev_leave: bool | None = None
    leave_rise: float = -1e9
    transits: collections.deque = field(default_factory=lambda: collections.deque(maxlen=20))


@dataclass
class Pallet:
    """Where one pallet stands inside its zone."""
    left: bool = False        # the station let it go
    transit: float = 0.0      # belt time since then
    seen_on: float = 0.0      # sensor on while the line ran: long enough = it stands at the stopper
    off: float = 0.0          # sensor off since
    restored: bool = False    # from before a bridge restart: the sensor decides what is still true


SETTLE_S = 3.0      # on this long: standing at the stopper, not passing by
LIFT_S = 2.0        # off this long without `leave`: taken off
FOUND_S = 900.0     # a missing pallet can come back this long
FOUND_NEW_S = 60.0  # at the first zone only this long: later it is a new housing


def parse_leave(text: str) -> tuple:
    tag, eq, value = str(text).partition("==")
    tag = tag.strip()
    return tag.lstrip("!"), tag.startswith("!"), {int(x) for x in value.split("|")} if eq else None


class PalletTracker:
    def __init__(self, line: Line, cfg: dict, start_no: int = 0):
        self.line = line
        self.zones: list[Zone] = []
        for z in cfg.get("zone", []):
            when = z["enter"]
            zone = Zone(z["name"], when.lstrip("!"), when.startswith("!"), bool(z.get("create")),
                        bool(z.get("release")), float(z.get("min_gap_ms", 1000)) / 1000)
            line.resolve(zone.enter)  # fail early on a typo
            if z.get("leave"):
                zone.leave = parse_leave(z["leave"])
                line.resolve(zone.leave[0])
                zone.moving = z.get("moving")
                zone.max_transit_s = float(z.get("max_transit_s", 0))
                zone.lift, zone.last = bool(z.get("lift")), bool(z.get("last"))
                if zone.moving:
                    line.resolve(zone.moving)
                run = zone.enter.split(".", 1)[0] + ".running"
                zone.running = run if line.has(run) else None
            elif any(k in z for k in ("moving", "max_transit_s", "lift", "last")):
                raise ValueError(f"[[tracker.zone]] {zone.name}: moving, max_transit_s, lift and last need leave")
            self.zones.append(zone)
        if self.zones and not self.zones[0].create:
            raise ValueError("[[tracker.zone]]: the first zone must have create = true")
        self.by_name = {z.name: z for z in self.zones}
        if len(self.by_name) != len(self.zones):
            raise ValueError("[[tracker.zone]]: zone names must be unique")
        self.max_in_zone = int(cfg.get("max_in_zone", 3))
        self.next_no = start_no
        self.lock = threading.Lock()
        self.events: collections.deque = collections.deque()   # (kind, zone, no, at) for the collector
        self.done: collections.deque = collections.deque(maxlen=20)
        self.stats = {"created": 0, "released": 0, "lost": 0, "phantom": 0, "overflow": 0, "resets": 0,
                      "missing": 0, "found": 0}
        self.info: dict[int, Pallet] = {}
        self.missing: collections.deque = collections.deque(maxlen=20)   # {no, zone, next, reason, at, transit_s}
        self.clock = time.monotonic     # tests replace it
        self._last = None
        self.changed = False            # the collector saves state() when this is set
        # (wall time, pallet at the station) per zone, after every change: station reports that arrive late
        # (a station PC replaying its spool) are put on the pallet that was there when they happened
        self.history: dict[str, collections.deque] = {z.name: collections.deque(maxlen=2000) for z in self.zones}

    def at(self, zone: str) -> int | None:
        """The pallet number at the station of this zone (the oldest one there), or None."""
        with self.lock:
            z = self.by_name.get(zone)
            return self._here(z) if z else None

    def _here(self, z: Zone) -> int | None:
        """The pallet standing at the station: the first one not let go yet, else the one let go last
        (a robot or tester may report just after). Without `leave` nobody knows: the oldest."""
        if not z.pallets:
            return None
        if z.leave is None:
            return z.pallets[0]
        for no in z.pallets:
            if not self.info[no].left:
                return no
        return z.pallets[-1]

    def at_time(self, zone: str, ts: float) -> int | None:
        """The pallet at the station of this zone at wall time ts (None: empty, unknown zone, or too old)."""
        with self.lock:
            for at, no in reversed(self.history.get(zone, ())):
                if at <= ts:
                    return no
            return None

    def _mark(self, z: Zone, at: float) -> None:
        self.history[z.name].append((at, self._here(z)))
        self.changed = True

    def observe(self, snaps) -> None:
        now = self.clock()
        wall = time.time()
        gap = 0.0 if self._last is None else now - self._last
        dt = min(gap, 1.0)                  # a stalled PC is not belt time
        self._last = now
        for i, z in enumerate(self.zones):
            plc, tag = self.line.resolve(z.enter)
            s = snaps[plc.name]
            if s.link is not Link.ONLINE:
                z.prev = z.prev_leave = None  # do not invent an edge across a link loss
                if z.leave is not None:
                    for no in z.pallets:
                        self.info[no].restored = True   # it may have left meanwhile: the sensor decides
                continue
            on = bool(s.value(tag)) != z.falling
            if z.leave is not None:
                self._station(z, snaps, on, dt, s.at or wall, gap > 0.8)
            edge = z.prev is False and on
            if z.prev is None and on and i and self._upstream_left(i) and self._unleft(z) is None:
                edge = True     # it came in while this PLC was not readable
            if edge and now - z.last_edge >= z.min_gap_s:
                z.last_edge = now
                self._enter(i, z, s.at or wall)
            z.prev = on

    # ---- inside a zone (only with `leave`) -------------------------------------
    def _unleft(self, z: Zone) -> int | None:
        return next((n for n in z.pallets if not self.info[n].left), None) if z.leave is not None else None

    def _upstream_left(self, i: int) -> list[int]:
        up = self.zones[i - 1]
        return [n for n in up.pallets if self.info[n].left] if up.leave is not None else []

    def _station(self, z: Zone, snaps, on: bool, dt: float, at: float, now_gap: bool = False) -> None:
        tag, falling, value = z.leave
        v = self.line.value(tag, snaps)
        if v is None:
            z.prev_leave = None
        else:
            lv = (v in value) if value is not None else bool(v) != falling
            no = self._unleft(z)
            if no is not None:
                p = self.info[no]
                if now_gap:
                    p.seen_on = 0.0         # the hub was not looking: it may have been let go meanwhile
                    p.restored = True
                running = z.running is None or bool(self.line.value(z.running, snaps))
                if on:
                    p.seen_on, p.off = p.seen_on + (dt if running else 0.0), 0.0
                    if p.seen_on >= SETTLE_S:
                        p.restored = False
                else:
                    p.off += dt
                if (lv and z.prev_leave is False) or (lv and z.lift and not on) or (p.restored and p.off >= LIFT_S):
                    with self.lock:
                        p.left = True
                        self._mark(z, at)
                elif z.lift and p.seen_on >= SETTLE_S and p.off >= LIFT_S:
                    self._missing(z, no, "station", at)
            if lv and z.prev_leave is False:
                z.leave_rise = self._last
            z.prev_leave = lv
        moving = True if z.moving is None else bool(self.line.value(z.moving, snaps))
        if not moving:
            return
        for no in [n for n in z.pallets if self.info[n].left]:
            p = self.info[no]
            p.transit += dt
            if z.max_transit_s and p.transit > z.max_transit_s:
                self._gone(z, no, at)

    def _gone(self, z: Zone, no: int, at: float) -> None:
        """Left z and never reached the next sensor."""
        if not z.last:
            return self._missing(z, no, "transit", at)
        with self.lock:                 # the pack is in its box; the empty carrier is nobody's record
            z.pallets.remove(no)
            self._release(z, no, at)
            self._mark(z, at)

    def _missing(self, z: Zone, no: int, reason: str, at: float) -> None:
        with self.lock:
            z.pallets.remove(no)
            p = self.info.pop(no)
            nxt = self.zones[self.zones.index(z) + 1].name if reason == "transit" else z.name
            m = {"no": no, "zone": z.name, "next": nxt, "reason": reason, "at": at,
                 "transit_s": round(p.transit, 1) if p.left else None}
            self.missing.append(m)
            self.stats["missing"] += 1
            self._mark(z, at)
            self.events.append(("missing", z.name, no, at))

    def _back(self, z: Zone, at: float) -> int | None:
        """A pallet that was missing and turned up at the zone it was expected at (or was taken from)."""
        for m in reversed(self.missing):
            if m["next"] == z.name and at - m["at"] <= (FOUND_NEW_S if z.create else FOUND_S):
                self.missing.remove(m)
                self.stats["found"] += 1
                return m["no"]
        return None

    def _pick(self, i: int, at: float) -> int | None:
        """Which upstream pallet just arrived at zone i."""
        prev, ready = self.zones[i - 1], self._upstream_left(i)
        if prev.leave is None:
            return prev.pallets[0] if prev.pallets else None
        times = sorted(prev.transits)
        while len(ready) > 1 and len(times) >= 2:
            # Belt times repeat. If the first one is overdue and the one behind it has had just enough, the first
            # is gone (a stop, taken off, and the belt stood until the next pallet) and this is the one behind it.
            usual = times[len(times) // 2]
            first, second = self.info[ready[0]].transit, self.info[ready[1]].transit
            if first < usual + max(1.0, usual * 0.25) or second < usual * 0.75:
                break
            self._gone(prev, ready.pop(0), at)
        if ready:
            return ready[0]
        here = self._unleft(prev)
        if here is not None and prev.prev_leave and not prev.lift and self.info[here].off >= LIFT_S:
            return here     # .120 M136 stays on when its pallet never arrived: the next one leaves without a rise
        # nothing was let go: a pallet put back beats one that still stands at its sensor
        if any(m["next"] == self.zones[i].name and at - m["at"] <= FOUND_S for m in self.missing):
            return None
        return self._unleft(prev)

    def _enter(self, i: int, z: Zone, at: float) -> None:
        here = self._unleft(z)
        pick = None if z.create else self._pick(i, at)
        if here is not None and (z.create or not self._upstream_left(i)):
            if z.create and self.info[here].off >= LIFT_S and not z.lift:
                pass                            # a sensor that only sees them pass: this is the next one
            else:
                return                          # the pallet standing here moved under its sensor
        with self.lock:
            found = self._back(z, at) if pick is None else None
            if found is not None:
                no = found
                self.events.append(("found", z.name, no, at))
            elif z.create:
                self.next_no += 1
                no = self.next_no
                self.stats["created"] += 1
                self.events.append(("created", z.name, no, at))
            elif pick is not None:
                prev, no = self.zones[i - 1], pick
                prev.pallets.remove(no)
                old = self.info.get(no)
                if old is not None and old.left and not old.restored and prev.moving:
                    prev.transits.append(round(old.transit, 1))
                self._mark(prev, at)
            else:  # an edge with nothing upstream: a pallet put on by hand, or a doubled edge
                self.stats["phantom"] += 1
                self.events.append(("phantom", z.name, None, at))
                return
            z.entered += 1
            if z.release:
                self._release(z, no, at)
                return
            if here is not None:                # it left without a signal: the next one already stands here
                self.info[here].left = True
            z.pallets.append(no)
            # an NG pack is let go the moment it arrives: the two edges can land in one scan
            self.info[no] = Pallet(left=bool(z.prev_leave) and self._last - z.leave_rise <= 1.0)
            if len(z.pallets) > self.max_in_zone:  # the next zone never saw it: a missed edge
                gone = z.pallets.popleft()
                self.info.pop(gone, None)
                self.stats["lost"] += 1
                self.events.append(("lost", z.name, gone, at))
            self._mark(z, at)
            self.events.append(("entered", z.name, no, at))

    def _release(self, z: Zone, no: int, at: float) -> None:
        self.info.pop(no, None)
        self.stats["released"] += 1
        self.done.append({"no": no, "at": at})
        self.events.append(("released", z.name, no, at))
        self.changed = True

    def reset(self) -> None:
        with self.lock:
            now = time.time()
            for z in self.zones:
                z.pallets.clear()
                self._mark(z, now)
            self.info.clear()
            self.missing.clear()
            self.stats["resets"] += 1

    # ---- over a bridge restart --------------------------------------------------
    def state(self) -> dict:
        with self.lock:
            self.changed = False
            return {"zones": {z.name: [[n, self.info[n].left, self.info[n].transit] for n in z.pallets]
                              for z in self.zones if z.pallets},
                    "missing": list(self.missing), "transits": {z.name: list(z.transits) for z in self.zones if z.transits}}

    def restore(self, state: dict, pallets: bool = True) -> None:
        """Pallets that were on the line when the bridge stopped. What moved meanwhile sorts itself out: one whose
        sensor is off counts as let go, then it arrives at the next zone or is reported missing."""
        with self.lock:
            for z in self.zones:
                if z.leave is None:
                    continue
                z.transits.extend(state.get("transits", {}).get(z.name, []))
                if not pallets:             # too long ago: only the travel times are still true
                    continue
                for no, left, transit in state.get("zones", {}).get(z.name, []):
                    z.pallets.append(no)
                    self.info[no] = Pallet(left=bool(left), transit=float(transit), restored=True)
                self._mark(z, time.time())
            if pallets:
                self.missing.extend(state.get("missing", []))
            self.changed = True             # saved again at once: what was dropped must not come back

    def status(self) -> dict:
        with self.lock:
            return {"next_no": self.next_no + 1, **self.stats,
                    "zones": [{"name": z.name, "enter": ("!" if z.falling else "") + z.enter,
                               "pallets": list(z.pallets), "entered": z.entered,
                               "create": z.create, "release": z.release,
                               "moving": [n for n in z.pallets if z.leave is not None and self.info[n].left],
                               "transit_s": sorted(z.transits)[len(z.transits) // 2] if z.transits else None,
                               "max_transit_s": z.max_transit_s or None} for z in self.zones],
                    "missing_now": list(self.missing),
                    "done": list(self.done)}
