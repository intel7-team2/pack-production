"""Pack voltage evaluation (4S / 6S) aligned 1:1 with Track B firmware."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

NG_OK = 0
NG_LOW = 1
NG_HIGH = 2
NG_OPEN = 3
NG_SENSOR_ERR = 9

PLC_GOOD = 1
PLC_NG = 2

INA226_LSB_V = 0.00125  # 1.25 mV per bit on VBUS (0~36V)

NG_LABELS: dict[int, str] = {
    NG_OK: "GOOD",
    NG_LOW: "NG_LOW",
    NG_HIGH: "NG_HIGH",
    NG_OPEN: "NG_OPEN",
    NG_SENSOR_ERR: "NG_SENSOR_ERR",
}

DEFAULT_PACK_SPECS: dict[int, dict[str, float]] = {
    4: {"min_v": 14.40, "max_v": 16.80, "nominal_v": 16.00},
    6: {"min_v": 21.60, "max_v": 25.20, "nominal_v": 24.00},
}


@dataclass(frozen=True)
class VoltageResult:
    """Result of evaluating a single 4S or 6S pack voltage reading."""

    cells: int
    pack_type: str
    voltage_v: float
    voltage_mv: int
    is_good: bool
    judge: str
    ng_code: int
    ng_label: str
    plc_judge: int
    relay_x0: bool
    relay_x1: bool


def quantize_ina226(voltage_v: float) -> float:
    """Quantize a voltage to INA226 1.25 mV VBUS resolution, clamped to 0..36V."""
    clamped = max(0.0, min(36.0, float(voltage_v)))
    steps = round(clamped / INA226_LSB_V)
    return round(steps * INA226_LSB_V, 5)


def normalize_cells(pack: int | str) -> int:
    """Normalize 4/'4S' or 6/'6S' into integer cell count (4 or 6)."""
    if isinstance(pack, int):
        if pack in (4, 6):
            return pack
        raise ValueError(f"Unsupported cell count: {pack}. Expected 4 or 6.")
    text = str(pack).strip().upper()
    if text in ("4", "4S"):
        return 4
    if text in ("6", "6S"):
        return 6
    raise ValueError(f"Unsupported pack type: {pack!r}. Expected '4S' or '6S'.")


def judge_voltage(
    cells: int | str,
    voltage_v: float,
    cfg: dict[str, Any] | None = None,
    sensor_ok: bool = True,
) -> VoltageResult:
    """Evaluate 4S/6S pack voltage and produce unified DB/PLC/Relay judgment."""
    n_cells = normalize_cells(cells)
    pack_type = f"{n_cells}S"

    if not sensor_ok or math.isnan(voltage_v) or math.isinf(voltage_v) or voltage_v < 0.0:
        return VoltageResult(
            cells=n_cells,
            pack_type=pack_type,
            voltage_v=0.0,
            voltage_mv=0,
            is_good=False,
            judge="NG",
            ng_code=NG_SENSOR_ERR,
            ng_label=NG_LABELS[NG_SENSOR_ERR],
            plc_judge=PLC_NG,
            relay_x0=False,
            relay_x1=True,
        )

    if cfg is not None and "packs" in cfg and pack_type in cfg["packs"]:
        min_v = float(cfg["packs"][pack_type]["min_v"])
        max_v = float(cfg["packs"][pack_type]["max_v"])
    else:
        min_v = DEFAULT_PACK_SPECS[n_cells]["min_v"]
        max_v = DEFAULT_PACK_SPECS[n_cells]["max_v"]

    open_v = float(cfg.get("sensor", {}).get("open_contact_v", 1.0)) if cfg else 1.0
    v_round = round(float(voltage_v), 4)
    v_mv = max(0, min(65535, int(round(v_round * 1000.0))))

    if v_round < open_v:
        ng_code = NG_OPEN
    elif v_round < min_v:
        ng_code = NG_LOW
    elif v_round > max_v:
        ng_code = NG_HIGH
    else:
        ng_code = NG_OK

    is_good = ng_code == NG_OK
    return VoltageResult(
        cells=n_cells,
        pack_type=pack_type,
        voltage_v=round(v_round, 3),
        voltage_mv=v_mv,
        is_good=is_good,
        judge="GOOD" if is_good else "NG",
        ng_code=ng_code,
        ng_label=NG_LABELS[ng_code],
        plc_judge=PLC_GOOD if is_good else PLC_NG,
        relay_x0=is_good,
        relay_x1=not is_good,
    )
