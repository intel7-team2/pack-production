"""PLC drivers. The engine only knows `PlcDriver`; each [[plc]] picks one with `backend`."""
from __future__ import annotations

from .base import DriverError, PlcDriver


def make_driver(cfg: dict) -> PlcDriver:
    backend = cfg.get("backend", "mc")
    if backend == "mem":
        from .mem import MemoryDriver
        return MemoryDriver()
    if backend == "mc":
        if not cfg.get("read_only", True):
            # 라인 독립 원칙 (bridge/README.md): the hub only watches. A PLC that waited for a value
            # from this PC would stop when the PC stops. Writes belong to the station programs.
            raise ValueError(f"[[plc]] {cfg.get('name', cfg.get('host'))}: read_only = false is not allowed; "
                             "the hub never writes to a real PLC (see bridge/README.md 라인 독립 원칙)")
        from .mc import McDriver
        return McDriver(cfg["host"], int(cfg["port"]), float(cfg.get("timeout_s", 2.0)), read_only=True)
    raise ValueError(f"unknown PLC backend {backend!r} (mc, mem)")


__all__ = ["DriverError", "PlcDriver", "make_driver"]
