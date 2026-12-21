"""Unit tests for 4S/6S pack voltage evaluation and INA226 quantization."""

import math
import pytest

from src.judge import (
    NG_CELLS,
    NG_HIGH,
    NG_LOW,
    NG_OK,
    NG_OPEN,
    NG_SENSOR_ERR,
    PLC_GOOD,
    PLC_NG,
    judge_voltage,
    normalize_cells,
    quantize_ina226,
)


def test_4s_boundaries():
    for cells in (0, 4, "4S"):
        assert judge_voltage(14.40, cells=cells).ng_code == NG_OK
        assert judge_voltage(16.80, cells=cells).ng_code == NG_OK
    res_good = judge_voltage(16.00, cells=4)
    assert res_good.is_good is True
    assert res_good.cells == 4
    assert res_good.plc_judge == PLC_GOOD
    assert res_good.voltage_mv == 16000

    res_default = judge_voltage(16.00, cells=0)
    assert res_default.cells == 4
    assert res_default.pack_type == "4S"
    assert res_default.ng_code == NG_OK

    res_low = judge_voltage(14.39, cells=4)
    assert res_low.ng_code == NG_LOW
    assert res_low.plc_judge == PLC_NG

    res_high = judge_voltage(16.81, cells=4)
    assert res_high.ng_code == NG_HIGH
    assert res_high.plc_judge == PLC_NG


def test_6s_boundaries():
    assert judge_voltage(21.60, cells=6).ng_code == NG_OK
    assert judge_voltage(25.20, cells="6S").ng_code == NG_OK
    res_good = judge_voltage(24.00, cells=6)
    assert res_good.is_good is True
    assert res_good.cells == 6
    assert res_good.pack_type == "6S"
    assert res_good.plc_judge == PLC_GOOD
    assert res_good.voltage_mv == 24000

    res_low = judge_voltage(21.59, cells=6)
    assert res_low.ng_code == NG_LOW
    assert res_low.plc_judge == PLC_NG

    res_high = judge_voltage(25.21, cells=6)
    assert res_high.ng_code == NG_HIGH
    assert res_high.plc_judge == PLC_NG


def test_invalid_cells_returns_ng_cells():
    res_bad = judge_voltage(16.00, cells=5)
    assert res_bad.is_good is False
    assert res_bad.ng_code == NG_CELLS
    assert res_bad.ng_label == "NG_CELLS"
    assert res_bad.plc_judge == PLC_NG
    assert res_bad.voltage_mv == 16000

    res_bad_zero = judge_voltage(0.0, cells=5)
    assert res_bad_zero.ng_code == NG_CELLS
    assert res_bad_zero.voltage_mv == 0
    assert res_bad_zero.plc_judge == PLC_NG


def test_open_contact_and_sensor_error():
    res_open = judge_voltage(0.99)
    assert res_open.ng_code == NG_OPEN
    assert res_open.ng_label == "NG_OPEN"
    assert res_open.voltage_mv == 0
    assert res_open.plc_judge == PLC_NG

    res_zero = judge_voltage(0.0, cells=6)
    assert res_zero.ng_code == NG_OPEN
    assert res_zero.voltage_mv == 0

    res_err = judge_voltage(16.0, sensor_ok=False)
    assert res_err.ng_code == NG_SENSOR_ERR
    assert res_err.voltage_mv == 0
    assert res_err.plc_judge == PLC_NG

    res_nan = judge_voltage(math.nan)
    assert res_nan.ng_code == NG_SENSOR_ERR


def test_ina226_quantization_and_normalize_cells():
    q = quantize_ina226(16.0005)
    assert abs(q - 16.0) <= 0.00125
    assert quantize_ina226(40.0) == 36.0
    assert quantize_ina226(-1.0) == 0.0

    assert normalize_cells(0) == 4
    assert normalize_cells(4) == 4
    assert normalize_cells("4S") == 4
    assert normalize_cells(6) == 6
    assert normalize_cells("6S") == 6
    with pytest.raises(ValueError):
        normalize_cells(5)
