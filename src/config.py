"""Configuration loader/saver and C++ firmware config.h code generator."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = ROOT_DIR / "configs" / "config.json"
DEFAULT_FIRMWARE_CONFIG_H = ROOT_DIR / "firmware" / "esp32_w5500_ina226" / "config.h"


def load_config(path: Path | str = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    """Load station JSON configuration."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save_config(cfg: dict[str, Any], path: Path | str = DEFAULT_CONFIG_PATH) -> Path:
    """Persist configuration atomically with UTF-8 encoding."""
    dst = Path(path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, dst)
    return dst


def _c_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def _parse_ipv4(ip_str: str) -> tuple[int, int, int, int]:
    parts = [int(p.strip()) for p in ip_str.split(".")]
    if len(parts) != 4 or any(p < 0 or p > 255 for p in parts):
        raise ValueError(f"Invalid IPv4 address: {ip_str!r}")
    return parts[0], parts[1], parts[2], parts[3]


def _parse_mac(mac_str: str) -> list[str]:
    parts = [p.strip().upper() for p in re.split(r"[:-]", mac_str) if p.strip()]
    if len(parts) != 6 or any(not re.fullmatch(r"[0-9A-F]{2}", p) for p in parts):
        raise ValueError(f"Invalid MAC address: {mac_str!r}")
    return [f"0x{p}" for p in parts]


def parse_head_d_addr(head_device: str) -> int:
    """Parse MELSEC D register name like 'D200' into integer 200."""
    m = re.fullmatch(r"\s*[Dd](\d+)\s*", str(head_device))
    if not m:
        raise ValueError(f"Invalid D register head_device: {head_device!r}")
    return int(m.group(1))


def render_firmware_config_h(cfg: dict[str, Any]) -> str:
    """Render firmware/esp32_w5500_ina226/config.h deterministically from config.json."""
    dev = cfg["device"]
    pins = cfg["pins"]
    sensor = cfg["sensor"]
    packs = cfg["packs"]
    db = cfg["db"]
    plc = cfg["plc"]

    mac_bytes = ", ".join(_parse_mac(dev["mac"]))
    local_ip = ", ".join(str(x) for x in _parse_ipv4(dev["static_ip"]))
    gw_ip = ", ".join(str(x) for x in _parse_ipv4(dev["gateway"]))
    sub_ip = ", ".join(str(x) for x in _parse_ipv4(dev["subnet"]))
    dns_ip = ", ".join(str(x) for x in _parse_ipv4(dev.get("dns", dev["gateway"])))
    db_ip = ", ".join(str(x) for x in _parse_ipv4(db["host"]))
    plc_ip = ", ".join(str(x) for x in _parse_ipv4(plc["ip"]))

    plc_mode = str(plc.get("mode", "BOTH")).upper()
    use_relay = 1 if plc_mode in ("RELAY", "BOTH") else 0
    use_mc3e = 1 if plc_mode in ("MC3E", "BOTH") else 0
    relay_high = 1 if plc.get("relay_active_high", True) else 0
    head_d = parse_head_d_addr(plc.get("head_device", "D200"))

    avg_n = int(sensor.get("averages", 16))
    avg_enum = f"AVERAGE_{avg_n}"

    lines = [
        "#pragma once",
        "// =============================================================================",
        "// Auto-generated from configs/config.json by scripts/generate_firmware_config.py",
        "// Track B: ESP32-DevKitC + W5500 SPI Ethernet + INA226 (0~36V I2C)",
        "// =============================================================================",
        "",
        "#include <Arduino.h>",
        "#include <IPAddress.h>",
        "",
        "// --- Device Identity ---",
        f'#define DEVICE_ID               "{_c_escape(str(dev["device_id"]))}"',
        f'#define HTTP_CONTROL_PORT       {int(dev.get("http_port", 80))}',
        "",
        "// --- Track B Hardware Pinout (ESP32-DevKitC 3.3V) ---",
        f'#define PIN_I2C_SDA             {int(pins["i2c_sda"])}',
        f'#define PIN_I2C_SCL             {int(pins["i2c_scl"])}',
        "",
        f'#define PIN_SPI_SCK             {int(pins["spi_sck"])}',
        f'#define PIN_SPI_MISO            {int(pins["spi_miso"])}',
        f'#define PIN_SPI_MOSI            {int(pins["spi_mosi"])}',
        f'#define PIN_W5500_CS            {int(pins["w5500_cs"])}',
        f'#define PIN_W5500_RST           {int(pins.get("w5500_rst", -1))}',
        "",
        f'#define PIN_GOOD_RELAY          {int(pins["relay_good"])}',
        f'#define PIN_NG_RELAY            {int(pins["relay_ng"])}',
        f'#define PIN_TRIG_IN             {int(pins.get("trig_in", 32))}',
        f'#define PIN_PACK_SEL            {int(pins.get("pack_sel", 33))}',
        f'#define PIN_READY_LED           {int(pins.get("ready_led", 27))}',
        "",
        "// --- INA226 Sensor Settings ---",
        f'#define INA226_I2C_ADDR         {sensor.get("i2c_addr", "0x40")}',
        f"#define INA226_AVG_MODE         {avg_enum}",
        f'#define STABILIZE_MS            {int(sensor.get("stabilize_ms", 30))}',
        f'#define OPEN_CONTACT_V          {float(sensor.get("open_contact_v", 1.0)):.2f}f',
        f'#define RECONTACT_RETRIES       {int(sensor.get("recontact_retries", 1))}',
        f'#define RECONTACT_DELAY_MS      {int(sensor.get("recontact_delay_ms", 120))}',
        "",
        "// --- Pack Voltage Thresholds (4S & 6S) ---",
        f'#define PACK_4S_MIN_V           {float(packs["4S"]["min_v"]):.2f}f',
        f'#define PACK_4S_MAX_V           {float(packs["4S"]["max_v"]):.2f}f',
        f'#define PACK_6S_MIN_V           {float(packs["6S"]["min_v"]):.2f}f',
        f'#define PACK_6S_MAX_V           {float(packs["6S"]["max_v"]):.2f}f',
        "",
        "// --- Wired Ethernet (W5500 Static IP) ---",
        f"static const byte W5500_MAC[6] = {{ {mac_bytes} }};",
        f"static const IPAddress LOCAL_IP({local_ip});",
        f"static const IPAddress GATEWAY_IP({gw_ip});",
        f"static const IPAddress SUBNET_MASK({sub_ip});",
        f"static const IPAddress DNS_IP({dns_ip});",
        "",
        "// --- Target DB Server (HTTP Bearer Token POST) ---",
        f'#define DB_POST_ENABLED         {1 if db.get("enabled", True) else 0}',
        f'#define DB_SERVER_HOST          "{_c_escape(str(db["host"]))}"',
        f'#define DB_SERVER_PORT          {int(db["port"])}',
        f'#define DB_API_PATH             "{_c_escape(str(db.get("path", "/api/v1/voltage")))}"',
        f'#define DB_API_TOKEN            "{_c_escape(str(db["api_token"]))}"',
        f'#define DB_TIMEOUT_MS           {int(float(db.get("timeout_sec", 2.0)) * 1000)}',
        f'#define DB_RETRY_COUNT          {int(db.get("retry_count", 1))}',
        f"static const IPAddress DB_SERVER_IP({db_ip});",
        "",
        "// --- MELSEC-Q PLC Integration (24V Relay & MC Protocol 3E Binary) ---",
        f"#define PLC_USE_RELAY           {use_relay}",
        f"#define PLC_USE_MC3E            {use_mc3e}",
        f"#define PLC_RELAY_ACTIVE_HIGH   {relay_high}",
        f'#define PLC_MC3E_PORT           {int(plc.get("port", 1026))}',
        f"#define PLC_HEAD_D_ADDR         {head_d}",
        f'#define PLC_TIMEOUT_MS          {int(float(plc.get("timeout_sec", 2.0)) * 1000)}',
        f"static const IPAddress PLC_SERVER_IP({plc_ip});",
        "",
    ]
    return "\n".join(lines)


def write_firmware_config_h(
    cfg: dict[str, Any],
    out_path: Path | str = DEFAULT_FIRMWARE_CONFIG_H,
) -> Path:
    """Write rendered config.h to disk."""
    dst = Path(out_path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(render_firmware_config_h(cfg), encoding="utf-8")
    return dst
