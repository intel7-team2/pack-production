"""Wire the parts together from one config dict. Used by __main__ and the tests."""
from __future__ import annotations

import logging

from . import __version__
from .collect import Collector, alarm_devices
from .line import Line
from .live import LiveApi
from .stations import StationHub
from .tracker import PalletTracker

log = logging.getLogger("bridge")


class Bridge:
    def __init__(self, cfg: dict, driver_factory=None, fake: bool = False):
        self.cfg = cfg
        self.fake = fake
        self.fake_line = None
        if fake:  # point every PLC at the fake line on this PC before the engines are built
            base = int(cfg.get("fake", {}).get("port_base", 15010))
            for i, p in enumerate(cfg["plc"]):
                p.update(backend="mc", host="127.0.0.1", port=base + i)
        self.line = Line(cfg, driver_factory, extra_devices=alarm_devices(cfg))
        if fake:
            from .sim.fake_line import FakeLine
            self.fake_line = FakeLine(cfg, self.line)
        tr = cfg.get("tracker", {})
        self.tracker = PalletTracker(self.line, tr) if tr.get("enabled", True) and tr.get("zone") else None
        col = cfg.get("collector", {})
        self.collector = Collector(self.line, col, self.tracker, fake=fake) if col.get("enabled", True) else None
        st = cfg.get("stations", {})
        self.stations = None
        if self.collector is not None and st.get("enabled", True) and st.get("station"):
            self.stations = StationHub(st, self.collector, self.tracker, fake=fake)
            self.collector.stations = self.stations
            if self.fake_line is not None:
                self.fake_line.hub = self.stations
        elif self.collector is not None and any(r.attach for r in self.collector.rules):
            raise ValueError("a [[collector.rule]] has attach but [stations] is off or has no [[stations.station]]")
        live = cfg.get("live", {})
        self.live = LiveApi(self, live) if live.get("enabled", True) else None

    def start(self) -> None:
        log.info("pack bridge %s, line %s%s", __version__, self.line.name, " (FAKE PLCs)" if self.fake else "")
        if self.fake_line:
            self.fake_line.start()
        self.line.start()
        if self.collector:
            self.collector.start()
        if self.stations:
            self.stations.start()
        if self.live:
            self.live.start()

    def stop(self) -> None:
        if self.live:
            self.live.stop()
        if self.stations:
            self.stations.stop()
        if self.collector:
            self.collector.stop()
        self.line.stop()
        if self.fake_line:
            self.fake_line.stop()
