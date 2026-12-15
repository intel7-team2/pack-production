"""4S pack voltage evaluation aligned 1:1 with ESP32 field firmware."""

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

DEFAULT_4S_SPEC: dict[str, float] = {
    "min_v": 14.40,
    "max_v": 16.80,
    "nominal_v": 16.00,
}


@dataclass(frozen=True)
class VoltageResult:
    """Result of evaluating a single 4S pack voltage reading."""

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
    """Normalize 4 / '4S' pack specification (4S only)."""
    if isinstance(pack, int):
        if pack == 4:
            return 4
        raise ValueError(f"Unsupported cell count: {pack}. Only 4S (4 cells) is supported.")
    text = str(pack).strip().upper()
    if text in ("4", "4S", "4S_ONLY"):
        return 4
    raise ValueError(f"Unsupported pack type: {pack!r}. Only '4S' is supported.")


def judge_voltage(
    voltage_v: float,
    cfg: dict[str, Any] | None = None,
    sensor_ok: bool = True,
) -> VoltageResult:
    """Evaluate 4S pack voltage and produce unified GOOD/NG judgment & PLC code."""
    if not sensor_ok or math.isnan(voltage_v) or math.isinf(voltage_v) or voltage_v < 0.0:
        return VoltageResult(
            cells=4,
            pack_type="4S",
            voltage_v=0.0,
            voltage_mv=0,
            is_good=False,
            judge="NG",
            ng_code=NG_SENSOR_ERR,
            ng_label=NG_LABELS[NG_SENSOR_ERR],
            plc_judge=PLC_NG,
        )

    if cfg is not None and "packs" in cfg and "4S" in cfg["packs"]:
        min_v = float(cfg["packs"]["4S"]["min_v"])
        max_v = float(cfg["packs"]["4S"]["max_v"])
    else:
        min_v = DEFAULT_4S_SPEC["min_v"]
        max_v = DEFAULT_4S_SPEC["max_v"]

    open_v = float(cfg.get("sensor", {}).get("open_contact_v", 1.0)) if cfg else 1.0
    v_round = round(float(voltage_v), 4)

    # Field timeout/open-contact (< 1.00V) strictly writes 0V / NG
    if v_round < open_v:
        return VoltageResult(
            cells=4,
            pack_type="4S",
            voltage_v=0.0,
            voltage_mv=0,
            is_good=False,
            judge="NG",
            ng_code=NG_OPEN,
            ng_label=NG_LABELS[NG_OPEN],
            plc_judge=PLC_NG,
        )

    v_mv = max(0, min(65535, int(round(v_round * 1000.0))))
    if v_round < min_v:
        ng_code = NG_LOW
    elif v_round > max_v:
        ng_code = NG_HIGH
    else:
        ng_code = NG_OK

    is_good = ng_code == NG_OK
    return VoltageResult(
        cells=4,
        pack_type="4S",
        voltage_v=round(v_round, 3),
        voltage_mv=v_mv,
        is_good=is_good,
        judge="GOOD" if is_good else "NG",
        ng_code=ng_code,
        ng_label=NG_LABELS[ng_code],
        plc_judge=PLC_GOOD if is_good else PLC_NG,
    )
