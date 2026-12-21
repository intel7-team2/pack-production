"""4S / 6S pack voltage evaluation aligned 1:1 with ESP32 field firmware."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

NG_OK = 0
NG_LOW = 1
NG_HIGH = 2
NG_OPEN = 3
NG_CELLS = 4
NG_SENSOR_ERR = 9

PLC_GOOD = 1
PLC_NG = 2

INA226_LSB_V = 0.00125  # 1.25 mV per bit on VBUS (0~36V)

NG_LABELS: dict[int, str] = {
    NG_OK: "GOOD",
    NG_LOW: "NG_LOW",
    NG_HIGH: "NG_HIGH",
    NG_OPEN: "NG_OPEN",
    NG_CELLS: "NG_CELLS",
    NG_SENSOR_ERR: "NG_SENSOR_ERR",
}

DEFAULT_4S_SPEC: dict[str, float] = {
    "min_v": 14.40,
    "max_v": 16.80,
    "nominal_v": 16.00,
}

DEFAULT_6S_SPEC: dict[str, float] = {
    "min_v": 21.60,
    "max_v": 25.20,
    "nominal_v": 24.00,
}

DEFAULT_PACK_SPECS: dict[int, dict[str, float]] = {
    4: DEFAULT_4S_SPEC,
    6: DEFAULT_6S_SPEC,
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


def quantize_ina226(voltage_v: float) -> float:
    """Quantize a voltage to INA226 1.25 mV VBUS resolution, clamped to 0..36V."""
    clamped = max(0.0, min(36.0, float(voltage_v)))
    steps = round(clamped / INA226_LSB_V)
    return round(steps * INA226_LSB_V, 5)


def normalize_cells(pack: int | str = 4) -> int:
    """Normalize 0/4/'4S' -> 4, 6/'6S' -> 6. Reject other values."""
    if isinstance(pack, bool):
        raise ValueError(f"Unsupported cell count: {pack!r}. Expected 0, 4, or 6.")
    if isinstance(pack, int):
        if pack in (0, 4):
            return 4
        if pack == 6:
            return 6
        raise ValueError(f"Unsupported cell count: {pack}. Expected 0, 4, or 6.")
    text = str(pack).strip().upper()
    if text in ("0", "4", "4S", "4S_ONLY"):
        return 4
    if text in ("6", "6S"):
        return 6
    raise ValueError(f"Unsupported pack type: {pack!r}. Expected '0', '4S', or '6S'.")


def _pack_spec(cfg: dict[str, Any] | None, n_cells: int) -> tuple[float, float]:
    pack_key = f"{n_cells}S"
    if cfg is not None and "packs" in cfg and pack_key in cfg["packs"]:
        return float(cfg["packs"][pack_key]["min_v"]), float(cfg["packs"][pack_key]["max_v"])
    return DEFAULT_PACK_SPECS[n_cells]["min_v"], DEFAULT_PACK_SPECS[n_cells]["max_v"]


def judge_voltage(
    voltage_v: float,
    cfg: dict[str, Any] | None = None,
    sensor_ok: bool = True,
    cells: int | str = 4,
) -> VoltageResult:
    """Evaluate 4S/6S pack voltage and produce unified GOOD/NG judgment & PLC code."""
    raw_cells_int: int | None = None
    try:
        n_cells = normalize_cells(cells)
        cells_valid = True
    except ValueError:
        cells_valid = False
        try:
            raw_cells_int = int(cells) if not isinstance(cells, bool) else -1
        except (TypeError, ValueError):
            raw_cells_int = -1
        n_cells = raw_cells_int

    pack_type = f"{n_cells}S" if n_cells > 0 else "INVALID"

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
        )

    open_v = float(cfg.get("sensor", {}).get("open_contact_v", 1.0)) if cfg else 1.0
    v_round = round(float(voltage_v), 4)

    if not cells_valid:
        if v_round < open_v:
            v_out, v_mv = 0.0, 0
        else:
            v_out = round(v_round, 3)
            v_mv = max(0, min(65535, int(round(v_round * 1000.0))))
        return VoltageResult(
            cells=n_cells,
            pack_type=pack_type,
            voltage_v=v_out,
            voltage_mv=v_mv,
            is_good=False,
            judge="NG",
            ng_code=NG_CELLS,
            ng_label=NG_LABELS[NG_CELLS],
            plc_judge=PLC_NG,
        )

    # Field timeout/open-contact (< 1.00V) strictly writes 0V / NG
    if v_round < open_v:
        return VoltageResult(
            cells=n_cells,
            pack_type=pack_type,
            voltage_v=0.0,
            voltage_mv=0,
            is_good=False,
            judge="NG",
            ng_code=NG_OPEN,
            ng_label=NG_LABELS[NG_OPEN],
            plc_judge=PLC_NG,
        )

    min_v, max_v = _pack_spec(cfg, n_cells)
    v_mv = max(0, min(65535, int(round(v_round * 1000.0))))
    if v_round < min_v:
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
    )
