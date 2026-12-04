"""Unit tests for 4S/6S pack voltage evaluation and INA226 quantization."""

import math
import pytest

from src.judge import (
    NG_HIGH,
    NG_LOW,
    NG_OK,
    NG_OPEN,
    NG_SENSOR_ERR,
    PLC_GOOD,
    PLC_NG,
    judge_voltage,
    quantize_ina226,
)


def test_4s_boundaries():
    assert judge_voltage(4, 14.40).ng_code == NG_OK
    assert judge_voltage("4S", 16.80).ng_code == NG_OK
    res_good = judge_voltage(4, 16.00)
    assert res_good.is_good is True
    assert res_good.plc_judge == PLC_GOOD
    assert res_good.relay_x0 is True
    assert res_good.relay_x1 is False
    assert res_good.voltage_mv == 16000

    res_low = judge_voltage(4, 14.39)
    assert res_low.ng_code == NG_LOW
    assert res_low.plc_judge == PLC_NG
    assert res_low.relay_x0 is False
    assert res_low.relay_x1 is True

    res_high = judge_voltage(4, 16.81)
    assert res_high.ng_code == NG_HIGH
    assert res_high.plc_judge == PLC_NG


def test_6s_boundaries():
    assert judge_voltage(6, 21.60).ng_code == NG_OK
    assert judge_voltage("6S", 25.20).ng_code == NG_OK
    assert judge_voltage(6, 21.59).ng_code == NG_LOW
    assert judge_voltage(6, 25.21).ng_code == NG_HIGH


def test_open_contact_and_sensor_error():
    res_open = judge_voltage(4, 0.99)
    assert res_open.ng_code == NG_OPEN
    assert res_open.ng_label == "NG_OPEN"

    res_zero = judge_voltage(6, 0.0)
    assert res_zero.ng_code == NG_OPEN

    res_err = judge_voltage(4, 16.0, sensor_ok=False)
    assert res_err.ng_code == NG_SENSOR_ERR
    assert res_err.voltage_mv == 0

    res_nan = judge_voltage(4, math.nan)
    assert res_nan.ng_code == NG_SENSOR_ERR


def test_ina226_quantization_and_invalid_pack():
    q = quantize_ina226(16.0005)
    assert abs(q - 16.0) <= 0.00125
    assert quantize_ina226(40.0) == 36.0
    assert quantize_ina226(-1.0) == 0.0

    with pytest.raises(ValueError):
        judge_voltage(3, 12.0)
