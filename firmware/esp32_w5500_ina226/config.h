#pragma once
// =============================================================================
// Auto-generated from configs/config.json by scripts/generate_firmware_config.py
// Track B: ESP32-DevKitC + W5500 SPI Ethernet + INA226 (0~36V I2C)
// =============================================================================

#include <Arduino.h>
#include <IPAddress.h>

// --- Device Identity ---
#define DEVICE_ID               "VOLT-TRB-01"
#define HTTP_CONTROL_PORT       80

// --- Track B Hardware Pinout (ESP32-DevKitC 3.3V) ---
#define PIN_I2C_SDA             21
#define PIN_I2C_SCL             22

#define PIN_SPI_SCK             18
#define PIN_SPI_MISO            19
#define PIN_SPI_MOSI            23
#define PIN_W5500_CS            5
#define PIN_W5500_RST           4

#define PIN_GOOD_RELAY          25
#define PIN_NG_RELAY            26
#define PIN_TRIG_IN             32
#define PIN_PACK_SEL            33
#define PIN_READY_LED           27

// --- INA226 Sensor Settings ---
#define INA226_I2C_ADDR         0x40
#define INA226_AVG_MODE         AVERAGE_16
#define STABILIZE_MS            30
#define OPEN_CONTACT_V          1.00f
#define RECONTACT_RETRIES       1
#define RECONTACT_DELAY_MS      120

// --- Pack Voltage Thresholds (4S & 6S) ---
#define PACK_4S_MIN_V           14.40f
#define PACK_4S_MAX_V           16.80f
#define PACK_6S_MIN_V           21.60f
#define PACK_6S_MAX_V           25.20f

// --- Wired Ethernet (W5500 Static IP) ---
static const byte W5500_MAC[6] = { 0xDE, 0xAD, 0xBE, 0xEF, 0x00, 0x85 };
static const IPAddress LOCAL_IP(192, 168, 3, 85);
static const IPAddress GATEWAY_IP(192, 168, 3, 1);
static const IPAddress SUBNET_MASK(255, 255, 255, 0);
static const IPAddress DNS_IP(192, 168, 3, 1);

// --- Target DB Server (HTTP Bearer Token POST) ---
#define DB_POST_ENABLED         1
#define DB_SERVER_HOST          "192.168.3.100"
#define DB_SERVER_PORT          8600
#define DB_API_PATH             "/api/v1/voltage"
#define DB_API_TOKEN            "CHANGE_ME_BEARER_TOKEN"
#define DB_TIMEOUT_MS           2000
#define DB_RETRY_COUNT          1
static const IPAddress DB_SERVER_IP(192, 168, 3, 100);

// --- MELSEC-Q PLC Integration (24V Relay & MC Protocol 3E Binary) ---
#define PLC_USE_RELAY           1
#define PLC_USE_MC3E            1
#define PLC_RELAY_ACTIVE_HIGH   1
#define PLC_MC3E_PORT           1026
#define PLC_HEAD_D_ADDR         200
#define PLC_TIMEOUT_MS          2000
static const IPAddress PLC_SERVER_IP(192, 168, 3, 70);
