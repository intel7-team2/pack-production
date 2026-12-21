"""Tests for Track B firmware files and Q03UDV config.h code generation sync."""

from pathlib import Path

from src.config import (
    DEFAULT_CONFIG_PATH,
    DEFAULT_FIRMWARE_CONFIG_H,
    load_config,
    render_firmware_config_h,
)


def test_firmware_files_exist_and_synced():
    fw_dir = Path(DEFAULT_FIRMWARE_CONFIG_H).parent
    for fname in (
        "esp32_w5500_ina226.ino",
        "config.h",
        "config.example.h",
        "voltage_judge.h",
        "mc3e_client.h",
        "mc3e_client.cpp",
        "platformio.ini",
    ):
        assert (fw_dir / fname).exists(), f"Missing firmware file: {fname}"

    cfg = load_config(DEFAULT_CONFIG_PATH)
    rendered = render_firmware_config_h(cfg)
    on_disk = Path(DEFAULT_FIRMWARE_CONFIG_H).read_text(encoding="utf-8")
    assert on_disk == rendered


def test_rendered_config_h_contains_q03udv_and_pins():
    cfg = load_config(DEFAULT_CONFIG_PATH)
    text = render_firmware_config_h(cfg)
    for token in (
        "#define PIN_I2C_SDA               21",
        "#define PIN_I2C_SCL               22",
        "#define PIN_SPI_SCK               18",
        "#define PIN_SPI_MISO              19",
        "#define PIN_SPI_MOSI              23",
        "#define PIN_W5500_CS              5",
        "#define PIN_W5500_RST             4",
        "#define PIN_W5500_RDY             16",
        "#define PACK_4S_MIN_V             14.40f",
        "#define PACK_4S_MAX_V             16.80f",
        "#define PACK_6S_MIN_V             21.60f",
        "#define PACK_6S_MAX_V             25.20f",
        "static const IPAddress LOCAL_IP(192, 168, 3, 85);",
        "static const IPAddress PLC_SERVER_IP(192, 168, 3, 120);",
        "#define PLC_MC3E_PORT             5013",
        "#define PLC_HEAD_D_ADDR           800",
        "#define PLC_D_TRIG                800",
        "#define PLC_D_DONE                801",
        "#define PLC_D_VOLT_MV             802",
        "#define PLC_D_JUDGE               803",
        "#define PLC_D_HEARTBEAT           804",
        "#define PLC_D_CELLS               807",
    ):
        assert token in text
