#pragma once
// =============================================================================
// Auto-generated from configs/config.json by scripts/generate_firmware_config.py
// Track B: ESP32-32S (38P) + WIZ550io (3.3V W5500) + INA226 (SZH-MIN057 R010)
// 4S/6S 겸용 · MELSEC Q03UDV MC 3E Binary TCP
// =============================================================================

#include <Arduino.h>
#include <IPAddress.h>

// --- Device Identity ---
#define DEVICE_ID                 "VOLT-TRB-01"
#define HTTP_CONTROL_PORT         80

// --- Hardware Pinout (ESP32-32S 38P · 3.3V Logic) ---
#define PIN_I2C_SDA               21
#define PIN_I2C_SCL               22

#define PIN_SPI_SCK               18
#define PIN_SPI_MISO              19
#define PIN_SPI_MOSI              23
#define PIN_W5500_CS              5
#define PIN_W5500_RST             4
#define PIN_W5500_RDY             16
#define PIN_READY_LED             27

// --- INA226 Sensor Settings (SW-I2C ~20-40kHz, REG_CONFIG=0x4526 16-avg Bus-only) ---
#define INA226_I2C_ADDR           0x40
#define STABILIZE_MS              30
#define OPEN_CONTACT_V            1.00f
#define CONTACT_WAIT_TIMEOUT_MS   2000UL

// --- 4S / 6S Pack Voltage Thresholds ---
#define PACK_4S_MIN_V             14.40f
#define PACK_4S_MAX_V             16.80f
#define PACK_6S_MIN_V             21.60f
#define PACK_6S_MAX_V             25.20f

// --- Wired Ethernet (WIZ550io Static IP) ---
static const byte W5500_MAC[6] = { 0x00, 0x08, 0xDC, 0x85, 0xD7, 0x00 };
static const IPAddress LOCAL_IP(192, 168, 3, 85);
static const IPAddress GATEWAY_IP(192, 168, 3, 1);
static const IPAddress SUBNET_MASK(255, 255, 255, 0);
static const IPAddress DNS_IP(192, 168, 3, 1);

// --- MELSEC Q03UDV PLC (MC Protocol 3E Binary TCP) ---
#define PLC_MC3E_PORT             5013
#define PLC_HEAD_D_ADDR           800
#define PLC_D_TRIG                800
#define PLC_D_DONE                801
#define PLC_D_VOLT_MV             802
#define PLC_D_JUDGE               803
#define PLC_D_HEARTBEAT           804
#define PLC_D_CELLS               807
#define PLC_POLL_INTERVAL_MS      50UL
#define PLC_HEARTBEAT_INTERVAL_MS 1000UL
#define PLC_IO_TIMEOUT_MS         450U
static const IPAddress PLC_SERVER_IP(192, 168, 3, 120);
