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
    """Parse MELSEC D register name like 'D800' into integer 800."""
    m = re.fullmatch(r"\s*[Dd](\d+)\s*", str(head_device))
    if not m:
        raise ValueError(f"Invalid D register head_device: {head_device!r}")
    return int(m.group(1))


def render_firmware_config_h(cfg: dict[str, Any]) -> str:
    """Render firmware/esp32_w5500_ina226/config.h deterministically from config.json."""
    dev = cfg["device"]
    pins = cfg["pins"]
    sensor = cfg["sensor"]
    pack_4s = cfg["packs"]["4S"]
    pack_6s = cfg["packs"]["6S"]
    plc = cfg["plc"]

    mac_bytes = ", ".join(_parse_mac(dev["mac"]))
    local_ip = ", ".join(str(x) for x in _parse_ipv4(dev["static_ip"]))
    gw_ip = ", ".join(str(x) for x in _parse_ipv4(dev["gateway"]))
    sub_ip = ", ".join(str(x) for x in _parse_ipv4(dev["subnet"]))
    dns_ip = ", ".join(str(x) for x in _parse_ipv4(dev.get("dns", dev["gateway"])))
    plc_ip = ", ".join(str(x) for x in _parse_ipv4(plc["ip"]))

    head_d = parse_head_d_addr(plc.get("head_device", "D800"))
    poll_ms = int(plc.get("poll_ms", 50))
    hb_ms = int(round(float(plc.get("heartbeat_sec", 1.0)) * 1000))
    io_timeout_ms = int(round(float(plc.get("timeout_sec", 0.45)) * 1000))
    contact_timeout_ms = int(round(float(sensor.get("contact_timeout_sec", 2.0)) * 1000))

    lines = [
        "#pragma once",
        "// =============================================================================",
        "// Auto-generated from configs/config.json by scripts/generate_firmware_config.py",
        "// Track B: ESP32-32S (38P) + WIZ550io (3.3V W5500) + INA226 (SZH-MIN057 R010)",
        "// 4S/6S 겸용 · MELSEC Q03UDV MC 3E Binary TCP",
        "// =============================================================================",
        "",
        "#include <Arduino.h>",
        "#include <IPAddress.h>",
        "",
        "// --- Device Identity ---",
        f'#define DEVICE_ID                 "{_c_escape(str(dev["device_id"]))}"',
        f'#define HTTP_CONTROL_PORT         {int(dev.get("http_port", 80))}',
        "",
        "// --- Hardware Pinout (ESP32-32S 38P · 3.3V Logic) ---",
        f'#define PIN_I2C_SDA               {int(pins["i2c_sda"])}',
        f'#define PIN_I2C_SCL               {int(pins["i2c_scl"])}',
        "",
        f'#define PIN_SPI_SCK               {int(pins["spi_sck"])}',
        f'#define PIN_SPI_MISO              {int(pins["spi_miso"])}',
        f'#define PIN_SPI_MOSI              {int(pins["spi_mosi"])}',
        f'#define PIN_W5500_CS              {int(pins["w5500_cs"])}',
        f'#define PIN_W5500_RST             {int(pins.get("w5500_rst", -1))}',
        f'#define PIN_W5500_RDY             {int(pins.get("w5500_rdy", -1))}',
        f'#define PIN_READY_LED             {int(pins.get("ready_led", 27))}',
        "",
        "// --- INA226 Sensor Settings (SW-I2C ~20-40kHz, REG_CONFIG=0x4526 16-avg Bus-only) ---",
        f'#define INA226_I2C_ADDR           {sensor.get("i2c_addr", "0x40")}',
        f'#define STABILIZE_MS              {int(sensor.get("stabilize_ms", 30))}',
        f'#define OPEN_CONTACT_V            {float(sensor.get("open_contact_v", 1.0)):.2f}f',
        f"#define CONTACT_WAIT_TIMEOUT_MS   {contact_timeout_ms}UL",
        "",
        "// --- 4S / 6S Pack Voltage Thresholds ---",
        f'#define PACK_4S_MIN_V             {float(pack_4s["min_v"]):.2f}f',
        f'#define PACK_4S_MAX_V             {float(pack_4s["max_v"]):.2f}f',
        f'#define PACK_6S_MIN_V             {float(pack_6s["min_v"]):.2f}f',
        f'#define PACK_6S_MAX_V             {float(pack_6s["max_v"]):.2f}f',
        "",
        "// --- Wired Ethernet (WIZ550io Static IP) ---",
        f"static const byte W5500_MAC[6] = {{ {mac_bytes} }};",
        f"static const IPAddress LOCAL_IP({local_ip});",
        f"static const IPAddress GATEWAY_IP({gw_ip});",
        f"static const IPAddress SUBNET_MASK({sub_ip});",
        f"static const IPAddress DNS_IP({dns_ip});",
        "",
        f'// --- MELSEC {plc.get("model", "Q03UDV")} PLC (MC Protocol 3E Binary TCP) ---',
        f'#define PLC_MC3E_PORT             {int(plc.get("port", 5013))}',
        f"#define PLC_HEAD_D_ADDR           {head_d}",
        f"#define PLC_D_TRIG                {head_d}",
        f"#define PLC_D_DONE                {head_d + 1}",
        f"#define PLC_D_VOLT_MV             {head_d + 2}",
        f"#define PLC_D_JUDGE               {head_d + 3}",
        f"#define PLC_D_HEARTBEAT           {head_d + 4}",
        f"#define PLC_D_CELLS               {head_d + 7}",
        f"#define PLC_POLL_INTERVAL_MS      {poll_ms}UL",
        f"#define PLC_HEARTBEAT_INTERVAL_MS {hb_ms}UL",
        f"#define PLC_IO_TIMEOUT_MS         {io_timeout_ms}U",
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
