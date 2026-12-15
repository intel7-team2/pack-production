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
- Pallets taken off by hand are not seen. Clear the line and RESET.
When the cell/pallet QR works, the QR value replaces the number at the zone that reads it.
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


class PalletTracker:
    def __init__(self, line: Line, cfg: dict, start_no: int = 0):
        self.line = line
        self.zones: list[Zone] = []
        for z in cfg.get("zone", []):
            when = z["enter"]
            zone = Zone(z["name"], when.lstrip("!"), when.startswith("!"), bool(z.get("create")),
                        bool(z.get("release")), float(z.get("min_gap_ms", 1000)) / 1000)
            line.resolve(zone.enter)  # fail early on a typo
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
        self.stats = {"created": 0, "released": 0, "lost": 0, "phantom": 0, "overflow": 0, "resets": 0}
        # (wall time, pallet at the station) per zone, after every change: station reports that arrive late
        # (a station PC replaying its spool) are put on the pallet that was there when they happened
        self.history: dict[str, collections.deque] = {z.name: collections.deque(maxlen=2000) for z in self.zones}

    def at(self, zone: str) -> int | None:
        """The pallet number at the station of this zone (the oldest one there), or None."""
        with self.lock:
            z = self.by_name.get(zone)
            return z.pallets[0] if z and z.pallets else None

    def at_time(self, zone: str, ts: float) -> int | None:
        """The pallet at the station of this zone at wall time ts (None: empty, unknown zone, or too old)."""
        with self.lock:
            for at, no in reversed(self.history.get(zone, ())):
                if at <= ts:
                    return no
            return None

    def _mark(self, z: Zone, at: float) -> None:
        self.history[z.name].append((at, z.pallets[0] if z.pallets else None))

    def observe(self, snaps) -> None:
        now = time.monotonic()
        wall = time.time()
        for i, z in enumerate(self.zones):
            plc, tag = self.line.resolve(z.enter)
            s = snaps[plc.name]
            if s.link is not Link.ONLINE:
                z.prev = None  # do not invent an edge across a link loss
                continue
            on = bool(s.value(tag)) != z.falling
            if z.prev is False and on and now - z.last_edge >= z.min_gap_s:
                z.last_edge = now
                self._enter(i, z, s.at or wall)
            z.prev = on

    def _enter(self, i: int, z: Zone, at: float) -> None:
        with self.lock:
            if z.create:
                self.next_no += 1
                no = self.next_no
                self.stats["created"] += 1
                self.events.append(("created", z.name, no, at))
            else:
                prev = self.zones[i - 1]
                if prev.pallets:
                    no = prev.pallets.popleft()
                    self._mark(prev, at)
                else:  # an edge with nothing upstream: a pallet put on by hand, or a doubled edge
                    self.stats["phantom"] += 1
                    self.events.append(("phantom", z.name, None, at))
                    return
            z.entered += 1
            if z.release:
                self.stats["released"] += 1
                self.done.append({"no": no, "at": at})
                self.events.append(("released", z.name, no, at))
                return
            z.pallets.append(no)
            if len(z.pallets) > self.max_in_zone:  # the next zone never saw it: a missed edge
                gone = z.pallets.popleft()
                self.stats["lost"] += 1
                self.events.append(("lost", z.name, gone, at))
            self._mark(z, at)
            self.events.append(("entered", z.name, no, at))

    def reset(self) -> None:
        with self.lock:
            now = time.time()
            for z in self.zones:
                z.pallets.clear()
                self._mark(z, now)
            self.stats["resets"] += 1

    def status(self) -> dict:
        with self.lock:
            return {"next_no": self.next_no + 1, **self.stats,
                    "zones": [{"name": z.name, "enter": ("!" if z.falling else "") + z.enter,
                               "pallets": list(z.pallets), "entered": z.entered,
                               "create": z.create, "release": z.release} for z in self.zones],
                    "done": list(self.done)}
