"""PLC drivers. The engine only knows `PlcDriver`; each [[plc]] picks one with `backend`."""
from __future__ import annotations

from .base import DriverError, PlcDriver


def make_driver(cfg: dict) -> PlcDriver:
    backend = cfg.get("backend", "mc")
    if backend == "mem":
        from .mem import MemoryDriver
        return MemoryDriver()
    if backend == "mc":
        from .mc import McDriver
        return McDriver(cfg["host"], int(cfg["port"]), float(cfg.get("timeout_s", 2.0)),
                        read_only=bool(cfg.get("read_only", True)))
    raise ValueError(f"unknown PLC backend {backend!r} (mc, mem)")


__all__ = ["DriverError", "PlcDriver", "make_driver"]
