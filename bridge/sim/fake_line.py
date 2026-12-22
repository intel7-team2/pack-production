"""A fake pack line: one MC 3E server per PLC on this PC, and pallets moving through them.

    python -m bridge --config bridge/config/pack_line.toml --fake

The bridge then talks to 127.0.0.1:<fake_port_base + i> instead of the real PLCs, over the same MC
protocol, so the driver, tracker, collector and overview page all run as they will in the lab.

What the fake does is a guess at the line, made from the team's notes (12/3 ~ 12/10). It drives tags by
name; a name the config does not have is skipped. It is for testing the bridge, not a model of the ladders.
"""
from __future__ import annotations

import logging
import random
import threading
import time

from ..devices import Device
from ..line import Line
from ..mc_proto import McServer

log = logging.getLogger("bridge.fake")


class MemModel:
    """What a PLC looks like to MC clients: a dict of devices."""

    def __init__(self):
        self.mem: dict[Device, int] = {}
        self.lock = threading.Lock()

    def read(self, device: Device, count: int, bit_units: bool) -> list[int]:
        with self.lock:
            if bit_units or not device.is_bit:
                return [self.mem.get(device.offset(i), 0) for i in range(count)]
            # word units on a bit device: 16 bits per word, low bit first
            out = []
            for w in range(count):
                v = 0
                for b in range(16):
                    if self.mem.get(device.offset(w * 16 + b), 0):
                        v |= 1 << b
                out.append(v)
            return out

    def write(self, device: Device, values: list[int], bit_units: bool) -> None:
        with self.lock:
            for i, v in enumerate(values):
                self.mem[device.offset(i)] = int(v)


class FakeLine:
    def __init__(self, cfg: dict, line: Line):
        fake = cfg.get("fake", {})
        self.host = "127.0.0.1"
        self.base = int(fake.get("port_base", 15010))
        self.spawn_s = float(fake.get("spawn_s", 9))
        self.speed = float(fake.get("speed", 1.0))
        self.ng_rate = float(fake.get("ng_rate", 0.1))
        self.remove_rate = float(fake.get("remove_rate", 0))   # packs somebody takes off between two stations
        self.max_pallets = int(fake.get("max_pallets", 0))  # 0 = forever
        self.line = line
        self.models: dict[str, MemModel] = {}
        self.servers: list[McServer] = []
        for i, name in enumerate(line.plcs):
            m = MemModel()
            self.models[name] = m
            self.servers.append(McServer(self.host, self.base + i, m))
        self._stop = threading.Event()
        self.rng = random.Random(fake.get("seed", 7))
        self.tray_next = {"+": 1, "-": 1}
        self.esp_count = 0
        self.spawned = 0
        self.hub = None  # StationHub: the fake station PCs report to it the way hub_client.py would

    def report(self, station: str, event_type: str, payload: dict, entity_id: str | None = None) -> None:
        """What a station program would post. In process: same clock, no HTTP (the client has its own test)."""
        if self.hub is None or station not in self.hub.stations:
            return
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        self.hub.heartbeat({"station": station, "info": {"fake": True}})
        self.hub.ingest({"station": station, "sent_at": now, "reports": [{
            "report_id": f"fake-{station}-{self.rng.getrandbits(64):016x}", "event_type": event_type,
            "entity_id": entity_id, "payload": payload, "occurred_at": now}]})

    def port_of(self, name: str) -> int:
        return self.base + list(self.line.plcs).index(name)

    # ---- the "ladders" --------------------------------------------------------
    def set(self, qualified: str, value) -> None:
        if not self.line.has(qualified):
            return
        plc, tag = self.line.resolve(qualified)
        for i, v in enumerate(tag.encode(value)):
            self.models[plc.name].write(tag.device.offset(i), [v], tag.device.is_bit)

    def pulse(self, qualified: str, s: float = 0.4) -> None:
        self.set(qualified, 1)
        self.sleep(s)
        self.set(qualified, 0)

    def press(self, plc: str, device: str, s: float = 0.4) -> None:
        """An HMI button that has no tag name."""
        if plc not in self.line.plcs:
            return
        m, d = self.models[plc], Device.parse(device)
        m.write(d, [1], True)
        self.sleep(s)
        m.write(d, [0], True)

    def sleep(self, s: float) -> None:
        self._stop.wait(s / self.speed)

    def _cells(self) -> list[int]:
        """Tray positions for slots A~D: A, C from the + tray, B, D from the - tray (16 per tray, 12/14)."""
        out = []
        for sign in "+-+-":
            pos = self.tray_next[sign]
            self.tray_next[sign] = pos % 16 + 1
            out.append(pos)
        return out

    def pallet(self, n: int) -> None:
        ng = self.rng.random() < self.ng_rate
        stage = self.rng.choice(["v1", "v2", "vt"]) if ng else None
        gone = self.rng.choice(["v1", "r2", "vt", "r3"]) if self.rng.random() < self.remove_rate else None   # never gets there
        # R1: cell insert
        self.set("r1.housing", 1)
        self.sleep(0.6)
        self.set("r1.robot_busy", 1)
        self.sleep(2.0)
        for i, (slot, pos) in enumerate(zip("abcd", self._cells())):
            self.set(f"r1.tray_{slot}", pos)
            self.report("R1", "pack.cell_placed", {"slot": i + 1, "orientation": 1 if slot in "ac" else 2,
                                                   "tray_pos": pos, "phys_cell_id": f"R0016-{1000 + pos + 16 * (i % 2):06d}",
                                                   "scan_attempts": 1}, entity_id=str(n))
        self.set("r1.result", 1)
        self.pulse("r1.robot_done")
        self.set("r1.robot_busy", 0)
        self.pulse("r1.release_v1", 0.3)
        self.set("r1.housing", 0)
        if gone == "v1":
            return
        self.sleep(1.5)
        # vision 1 at the end of the .140 conveyor
        self.set("v1.arrive", 1)
        self.sleep(0.5)
        self.set("v1.trigger", 1)
        self.sleep(0.8)
        self.set("v1.pass", 0 if stage == "v1" else 1)
        self.report("V1", "pack.inspected", {"result": "NG" if stage == "v1" else "OK",
                                             "ng_code": 102 if stage == "v1" else 0,
                                             "confidence": round(self.rng.uniform(0.8, 0.99), 3)})
        self.set("v1.judge_state", 3 if stage == "v1" else 2)
        self.pulse("v1.done")
        self.set("v1.trigger", 0)
        self.sleep(0.1)
        self.set("v1.step", 4)
        self.sleep(0.3)
        self.set("v1.arrive", 0)
        self.set("v1.step", 0)
        self.set("v1.judge_state", 0)
        if gone == "r2":
            return
        self.sleep(1.5)
        # R2: lid, then vision 2 (both on .130)
        self.set("r2.front", 1)
        self.sleep(0.5)
        self.set("r2.robot_busy", 1)
        self.sleep(2.0)
        self.set("r2.result", 2 if stage == "v1" else 1)
        self.pulse("r2.robot_done")
        self.set("r2.robot_busy", 0)
        self.set("r2.step", 4)
        self.sleep(0.3)
        self.set("r2.front", 0)
        self.sleep(1.0)
        self.set("r2.rear", 1)
        self.sleep(0.8)
        self.set("r2.v2_result", 2 if stage == "v2" else 1)
        self.set("r2.v2_ng_code", 202 if stage == "v2" else 0)
        self.report("V2", "pack.inspected", {"result": "NG" if stage == "v2" else "OK",
                                             **({"ng_code": 202} if stage == "v2" else {})})
        self.set("r2.v2_state", 3 if stage == "v2" else 2)
        self.pulse("r2.v2_done")
        self.set("r2.step", 8)
        self.sleep(0.3)
        self.set("r2.rear", 0)
        self.set("r2.step", 0)
        self.set("r2.v2_state", 0)
        if gone == "vt":
            return
        self.sleep(1.5)
        # voltage at the .120 end stopper
        self.set("vt.rear", 1)
        self.sleep(0.4)
        self.set("vt.rear", 0)
        self.sleep(0.6)
        self.set("vt.end_stop", 1)
        self.set("vt.cylinder", 1)
        self.sleep(0.6)
        self.set("vt.esp_trigger", 1)
        self.sleep(0.9)
        volts = self.rng.randint(1380, 1420) if stage == "vt" else self.rng.randint(1480, 1520)  # 0.01 V
        self.set("vt.voltage", volts * 10)   # mV, like the real D158
        self.set("vt.judge", 2 if stage == "vt" else 1)
        # ESP32 writes mV and judge, then bumps its completion counter (12/15: no PC in between)
        self.set("vt.esp_mv", volts * 10)
        self.set("vt.esp_judge", 2 if stage == "vt" else 1)
        self.esp_count = (self.esp_count + 1) % 32768
        self.set("vt.esp_count", self.esp_count)
        self.set("vt.esp_trigger", 0)
        self.pulse("vt.measured")
        self.sleep(0.3)
        self.set("vt.cylinder", 0)
        self.pulse("vt.handed", 0.3)
        self.set("vt.end_stop", 0)
        if gone == "r3":
            return
        self.sleep(1.5)
        # R3 at the .110 front stopper, then the pallet leaves to the rack
        self.set("main.front", 1)
        self.sleep(0.5)
        self.set("main.robot_busy", 1)
        self.sleep(2.0)
        self.set("main.r3_result", 102 if ng else 101)
        self.pulse("main.robot_done")
        self.set("main.robot_busy", 0)
        self.pulse("main.stopper_down", 0.3)
        self.set("main.front", 0)
        self.sleep(1.2)
        self.pulse("main.exit", 0.5)

    def _run(self) -> None:
        for name in self.line.plcs:
            self.set(f"{name}.running", 1)
            self.set(f"{name}.conveyor", 1)
        self._load_trays()
        while not self._stop.is_set():
            if self.max_pallets and self.spawned >= self.max_pallets:
                self.sleep(1)
                continue
            self.spawned += 1
            n = self.spawned
            threading.Thread(target=self._safe, args=(n,), name=f"fake-pallet-{n}", daemon=True).start()
            if n % 6 == 0:  # 6 packs use 12 + cells and 12 - cells: both trays changed
                threading.Thread(target=self._trays, daemon=True).start()
            if n % 7 == 0:
                threading.Thread(target=self._alarm, daemon=True).start()
            self.sleep(self.spawn_s)

    def _safe(self, n: int) -> None:
        try:
            self.pallet(n)
        except Exception:
            log.exception("fake pallet %d", n)

    def _load_trays(self) -> None:
        for o, (sign, tag) in enumerate((("+", "r1.tray_plus_ok"), ("-", "r1.tray_minus_ok")), 1):
            self.pulse(tag)
            self.report("R1", "tray.loaded", {"orientation": o, "capacity": 16, "bind": "scan"}, f"TRAY{sign}:{self.spawned}")

    def _trays(self) -> None:
        self.sleep(3)
        self._load_trays()

    def _alarm(self) -> None:
        self.set("v1.alarm_timeout", 1)
        self.set("v1.alarm", 1)
        self.sleep(2)
        self.press("v1", "M140")      # the operator acknowledges, then resets
        self.sleep(2)
        self.press("v1", "M141")
        self.set("v1.alarm_timeout", 0)
        self.set("v1.alarm", 0)

    def start(self) -> None:
        for s in self.servers:
            s.start()
        threading.Thread(target=self._run, name="fake-line", daemon=True).start()
        log.info("fake line: %d PLCs on %s:%d..%d, a pallet every %.0f s",
                 len(self.servers), self.host, self.base, self.base + len(self.servers) - 1, self.spawn_s / self.speed)

    def stop(self) -> None:
        self._stop.set()
        for s in self.servers:
            s.stop()
