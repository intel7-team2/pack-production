"""The line: one Engine per PLC, tags named "<plc>.<tag>".

Each PLC has its own connection, scan thread, snapshot and link state. One PLC going offline (unplugged,
being reprogrammed in GX Works2) leaves the others running; the collector and the overview show which.
This is the difference from the 2A bridge, whose `multi` driver treats several PLCs as one.

The same device (e.g. M300, the HMI e-stop bit) exists on every PLC, so a tag always names its PLC.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Callable

from .core import Engine, Link, Snapshot
from .devices import Device
from .drivers import PlcDriver, make_driver
from .tags import Tag, TagTable

log = logging.getLogger("bridge.line")


@dataclass
class Plc:
    name: str
    cfg: dict
    engine: Engine

    @property
    def label(self) -> str:
        return self.cfg.get("label", self.name)

    @property
    def address(self) -> str:
        c = self.cfg
        return f"{c['host']}:{c['port']}" if c.get("backend", "mc") == "mc" else c.get("backend", "mem")


class Line:
    def __init__(self, cfg: dict, driver_factory: Callable[[dict], PlcDriver] | None = None,
                 extra_devices: dict[str, set[Device]] | None = None):
        self.name = cfg.get("line", "PACK")
        plcs = cfg.get("plc", [])
        if not plcs:
            raise ValueError("config has no [[plc]]")
        rows: dict[str, list[dict]] = {p["name"]: [] for p in plcs}
        for t in cfg.get("tag", []):
            t = dict(t)
            owner = t.pop("plc", None)
            if owner not in rows:
                raise ValueError(f"tag {t.get('name')!r}: plc {owner!r} is not a [[plc]] name")
            rows[owner].append(t)
        make = driver_factory or make_driver
        defaults = cfg.get("defaults", {})
        self.plcs: dict[str, Plc] = {}
        for p in plcs:
            pc = {**defaults, **p}
            name = pc["name"]
            if "." in name:
                raise ValueError(f"plc name {name!r} must not contain '.'")
            tags = TagTable.from_config(rows[name])
            extra = (extra_devices or {}).get(name, set())
            engine = Engine(lambda pc=pc: make(pc), tags, int(pc.get("scan_ms", 100)),
                            max_gap=int(pc.get("max_gap", 16)), extra_devices=extra, name=name)
            self.plcs[name] = Plc(name, pc, engine)

    # ---- names ----------------------------------------------------------------
    def resolve(self, qualified: str) -> tuple[Plc, Tag]:
        plc_name, _, tag_name = qualified.partition(".")
        if plc_name not in self.plcs or not tag_name:
            raise KeyError(f"{qualified!r}: expected <plc>.<tag> with plc in {sorted(self.plcs)}")
        plc = self.plcs[plc_name]
        if tag_name not in plc.engine.tags:
            raise KeyError(f"{qualified!r}: no tag {tag_name!r} on plc {plc_name}")
        return plc, plc.engine.tags[tag_name]

    def has(self, qualified: str) -> bool:
        try:
            self.resolve(qualified)
            return True
        except KeyError:
            return False

    def value(self, qualified: str, snaps: dict[str, Snapshot] | None = None):
        """Current value, or None when that PLC is not ONLINE (never a stale value for events)."""
        plc, tag = self.resolve(qualified)
        snap = (snaps or {}).get(plc.name) or plc.engine.snapshot
        if snap.link is not Link.ONLINE:
            return None
        return snap.value(tag)

    def snapshots(self) -> dict[str, Snapshot]:
        return {n: p.engine.snapshot for n, p in self.plcs.items()}

    # ---- life -----------------------------------------------------------------
    def start(self) -> None:
        for p in self.plcs.values():
            p.engine.start()
        log.info("line %s: %d PLCs (%s)", self.name, len(self.plcs),
                 ", ".join(f"{p.name}={p.address}" for p in self.plcs.values()))

    def stop(self) -> None:
        for p in self.plcs.values():
            p.engine.stop()

    def status(self) -> list[dict]:
        out = []
        for p in self.plcs.values():
            s = p.engine.snapshot
            out.append({"name": p.name, "label": p.label, "address": p.address, "station": p.cfg.get("station"),
                        "link": s.link.value, "quality": s.quality.value, "scan_ms": round(s.scan_ms, 1),
                        "age_s": round(s.age_s(), 1) if s.quality.value != "MISSING" else None,
                        "error": s.error, "stats": dict(p.engine.stats), "blocks": len(p.engine.blocks)})
        return out
