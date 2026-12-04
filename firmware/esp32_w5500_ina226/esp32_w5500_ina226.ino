// =============================================================================
// [Track B 펌웨어] ESP32-DevKitC + W5500 유선 이더넷 + INA226 (0~36V)
// - 단셀 측정 없음 · 4구(4S: 14.40~16.80V) & 6구(6S: 21.60~25.20V) 통합 계측
// - 유선 LAN 고정 IP -> 지정 IP DB Bearer Token POST + PLC(MC 3E D200~D203 / 24V 릴레이)
// - 트리거: ① 하드웨어 접점(GPIO32/33) ② LAN HTTP API(:80) ③ USB 시리얼(115200)
// =============================================================================

#include <Wire.h>
#include <SPI.h>
#include <Ethernet.h>
#include <INA226_WE.h>

#include "config.h"
#include "voltage_judge.h"
#include "mc3e_client.h"

INA226_WE ina226(INA226_I2C_ADDR);
EthernetServer httpServer(HTTP_CONTROL_PORT);

struct LastTelemetry {
  bool hasData;
  uint32_t seq;
  int cells;
  float voltageV;
  uint16_t voltageMv;
  uint8_t ngCode;
  uint16_t plcJudge;
  bool isGood;
  bool dbOk;
  bool plcMc3eOk;
  uint8_t retryCount;
  uint32_t elapsedMs;
  char serialNo[40];
  char judgeStr[8];
  char ngLabel[20];
  char source[16];
};

static LastTelemetry gLast{};
static bool gSensorReady = false;
static bool gEthernetReady = false;
static int gPrevTrigState = HIGH;
static unsigned long gLastTrigMs = 0;

static void setRelayOutputs(bool hasResult, bool isGood) {
#if PLC_USE_RELAY
  const int onLevel = PLC_RELAY_ACTIVE_HIGH ? HIGH : LOW;
  const int offLevel = PLC_RELAY_ACTIVE_HIGH ? LOW : HIGH;
  if (!hasResult) {
    digitalWrite(PIN_GOOD_RELAY, offLevel);
    digitalWrite(PIN_NG_RELAY, offLevel);
    return;
  }
  digitalWrite(PIN_GOOD_RELAY, isGood ? onLevel : offLevel);
  digitalWrite(PIN_NG_RELAY, isGood ? offLevel : onLevel);
#else
  (void)hasResult;
  (void)isGood;
#endif
}

static bool probeIna226() {
  Wire.beginTransmission(INA226_I2C_ADDR);
  return (Wire.endTransmission() == 0);
}

static bool initIna226() {
  if (!probeIna226()) {
    gSensorReady = false;
    return false;
  }
  if (!ina226.init()) {
    gSensorReady = false;
    return false;
  }
  ina226.setAverage(INA226_AVG_MODE);
  gSensorReady = true;
  return true;
}

static bool initW5500() {
#if PIN_W5500_RST >= 0
  pinMode(PIN_W5500_RST, OUTPUT);
  digitalWrite(PIN_W5500_RST, LOW);
  delay(20);
  digitalWrite(PIN_W5500_RST, HIGH);
  delay(60);
#endif
  SPI.begin(PIN_SPI_SCK, PIN_SPI_MISO, PIN_SPI_MOSI, PIN_W5500_CS);
  Ethernet.init(PIN_W5500_CS);

  byte macCopy[6];
  memcpy(macCopy, W5500_MAC, 6);
  Ethernet.begin(macCopy, LOCAL_IP, DNS_IP, GATEWAY_IP, SUBNET_MASK);
  delay(100);

  gEthernetReady = (Ethernet.hardwareStatus() != EthernetNoHardware);
  if (gEthernetReady) {
    httpServer.begin();
  }
  return gEthernetReady;
}

static bool postMeasurementToDb(
    const VoltageJudgment& j,
    const char* serialNo,
    uint8_t retryCount,
    uint32_t elapsedMs,
    uint16_t d200,
    uint16_t d201,
    uint16_t d202) {
#if !DB_POST_ENABLED
  (void)j; (void)serialNo; (void)retryCount; (void)elapsedMs;
  (void)d200; (void)d201; (void)d202;
  return true;
#else
  if (!gEthernetReady) return false;

  char body[384];
  snprintf(
      body,
      sizeof(body),
      "{\"device_id\":\"%s\",\"serial_no\":\"%s\",\"pack_type\":\"%dS\",\"cells\":%d,"
      "\"voltage_mv\":%u,\"voltage_v\":%.3f,\"judge\":\"%s\",\"ng_code\":%u,"
      "\"ng_label\":\"%s\",\"retry_count\":%u,\"elapsed_ms\":%lu,"
      "\"plc_d200\":%u,\"plc_d201\":%u,\"plc_d202\":%u,\"source\":\"ESP32_LAN\"}",
      DEVICE_ID,
      serialNo,
      j.cells,
      j.cells,
      j.voltageMv,
      j.voltageV,
      j.judgeStr,
      j.ngCode,
      j.ngLabel,
      retryCount,
      static_cast<unsigned long>(elapsedMs),
      d200,
      d201,
      d202);

  const int attempts = 1 + DB_RETRY_COUNT;
  for (int attempt = 0; attempt < attempts; ++attempt) {
    EthernetClient dbClient;
    dbClient.setTimeout(DB_TIMEOUT_MS);
    if (!dbClient.connect(DB_SERVER_IP, DB_SERVER_PORT)) {
      delay(30);
      continue;
    }

    dbClient.print("POST ");
    dbClient.print(DB_API_PATH);
    dbClient.println(" HTTP/1.1");
    dbClient.print("Host: ");
    dbClient.print(DB_SERVER_HOST);
    dbClient.print(":");
    dbClient.println(DB_SERVER_PORT);
    dbClient.print("Authorization: Bearer ");
    dbClient.println(DB_API_TOKEN);
    dbClient.println("Content-Type: application/json");
    dbClient.print("Content-Length: ");
    dbClient.println(strlen(body));
    dbClient.println("Connection: close");
    dbClient.println();
    dbClient.print(body);
    dbClient.flush();

    String statusLine = "";
    unsigned long startMs = millis();
    while ((millis() - startMs) < DB_TIMEOUT_MS) {
      if (dbClient.available()) {
        statusLine = dbClient.readStringUntil('\n');
        break;
      }
      if (!dbClient.connected()) break;
      delay(2);
    }
    dbClient.stop();

    if (statusLine.indexOf("200") >= 0 || statusLine.indexOf("201") >= 0) {
      return true;
    }
    delay(30);
  }
  return false;
#endif
}

static LastTelemetry measureAndDispatch(int cells, const char* serialNo, const char* sourceTag) {
  const unsigned long t0 = millis();
  const int targetCells = (cells == 6) ? 6 : 4;
  char safeSerial[40];
  if (serialNo && serialNo[0] != '\0') {
    strncpy(safeSerial, serialNo, sizeof(safeSerial) - 1);
    safeSerial[sizeof(safeSerial) - 1] = '\0';
  } else {
    snprintf(safeSerial, sizeof(safeSerial), "PACK-%dS-%04lu", targetCells, static_cast<unsigned long>(gLast.seq + 1));
  }

  bool sensorOk = gSensorReady || initIna226();
  if (sensorOk && !probeIna226()) {
    sensorOk = initIna226();
  }

  float vPack = 0.0f;
  uint8_t retries = 0;

  if (sensorOk) {
    delay(STABILIZE_MS);
    vPack = ina226.getBusVoltage_V();
    while (vPack < OPEN_CONTACT_V && retries < RECONTACT_RETRIES) {
      ++retries;
      delay(RECONTACT_DELAY_MS);
      vPack = ina226.getBusVoltage_V();
    }
  }

  VoltageJudgment j = evaluatePackVoltage(targetCells, vPack, sensorOk);
  setRelayOutputs(true, j.isGood);

  const uint32_t elapsed = millis() - t0;
  const uint16_t d200 = static_cast<uint16_t>(j.cells);
  const uint16_t d201 = j.plcJudge;
  const uint16_t d202 = j.voltageMv;

  bool dbOk = postMeasurementToDb(j, safeSerial, retries, elapsed, d200, d201, d202);
  const uint16_t d203 = dbOk ? 1 : 0;

  bool plcOk = true;
#if PLC_USE_MC3E
  if (gEthernetReady) {
    EthernetClient plcClient;
    uint16_t regs[4] = { d200, d201, d202, d203 };
    Mc3eWriteResult mcRes = mc3eBatchWriteDWords(
        plcClient, PLC_SERVER_IP, PLC_MC3E_PORT, PLC_HEAD_D_ADDR, regs, 4, PLC_TIMEOUT_MS);
    plcOk = mcRes.ok;
  } else {
    plcOk = false;
  }
#endif

  gLast.hasData = true;
  gLast.seq += 1;
  gLast.cells = j.cells;
  gLast.voltageV = j.voltageV;
  gLast.voltageMv = j.voltageMv;
  gLast.ngCode = j.ngCode;
  gLast.plcJudge = j.plcJudge;
  gLast.isGood = j.isGood;
  gLast.dbOk = dbOk;
  gLast.plcMc3eOk = plcOk;
  gLast.retryCount = retries;
  gLast.elapsedMs = elapsed;
  strncpy(gLast.serialNo, safeSerial, sizeof(gLast.serialNo) - 1);
  strncpy(gLast.judgeStr, j.judgeStr, sizeof(gLast.judgeStr) - 1);
  strncpy(gLast.ngLabel, j.ngLabel, sizeof(gLast.ngLabel) - 1);
  strncpy(gLast.source, sourceTag, sizeof(gLast.source) - 1);

  // Machine-readable serial line for PC commissioning monitor
  Serial.printf(
      "PACK,%d,%u,%u,%s,DB=%d,PLC=%d\n",
      gLast.cells,
      gLast.ngCode,
      gLast.voltageMv,
      gLast.ngLabel,
      dbOk ? 1 : 0,
      plcOk ? 1 : 0);

  return gLast;
}

static String extractQueryParam(const String& reqLine, const char* key) {
  int qIdx = reqLine.indexOf('?');
  if (qIdx < 0) return "";
  int spIdx = reqLine.indexOf(' ', qIdx);
  String qs = (spIdx > qIdx) ? reqLine.substring(qIdx + 1, spIdx) : reqLine.substring(qIdx + 1);
  String token = String(key) + "=";
  int kIdx = qs.indexOf(token);
  if (kIdx < 0) return "";
  int start = kIdx + token.length();
  int amp = qs.indexOf('&', start);
  return (amp > start) ? qs.substring(start, amp) : qs.substring(start);
}

static void sendHttpJson(EthernetClient& client, int statusCode, const String& jsonBody) {
  client.print("HTTP/1.1 ");
  client.print(statusCode);
  client.println(statusCode == 200 ? " OK" : " Bad Request");
  client.println("Content-Type: application/json; charset=utf-8");
  client.println("Access-Control-Allow-Origin: *");
  client.print("Content-Length: ");
  client.println(jsonBody.length());
  client.println("Connection: close");
  client.println();
  client.print(jsonBody);
}

static String buildStatusJson() {
  char buf[512];
  const char* linkStr = (Ethernet.linkStatus() == LinkON) ? "UP" : "DOWN";
  IPAddress ip = Ethernet.localIP();
  snprintf(
      buf,
      sizeof(buf),
      "{\"device_id\":\"%s\",\"track\":\"B\",\"sensor_ready\":%s,\"eth_ready\":%s,"
      "\"link\":\"%s\",\"ip\":\"%d.%d.%d.%d\",\"has_data\":%s,\"seq\":%lu,"
      "\"cells\":%d,\"voltage_mv\":%u,\"voltage_v\":%.3f,\"judge\":\"%s\","
      "\"ng_code\":%u,\"ng_label\":\"%s\",\"db_ok\":%s,\"plc_ok\":%s}",
      DEVICE_ID,
      gSensorReady ? "true" : "false",
      gEthernetReady ? "true" : "false",
      linkStr,
      ip[0], ip[1], ip[2], ip[3],
      gLast.hasData ? "true" : "false",
      static_cast<unsigned long>(gLast.seq),
      gLast.cells,
      gLast.voltageMv,
      gLast.voltageV,
      gLast.hasData ? gLast.judgeStr : "IDLE",
      gLast.ngCode,
      gLast.hasData ? gLast.ngLabel : "IDLE",
      gLast.dbOk ? "true" : "false",
      gLast.plcMc3eOk ? "true" : "false");
  return String(buf);
}

static void handleHttpClients() {
  if (!gEthernetReady) return;
  EthernetClient client = httpServer.available();
  if (!client) return;

  String reqLine = "";
  unsigned long startMs = millis();
  while (client.connected() && (millis() - startMs) < 500) {
    if (client.available()) {
      reqLine = client.readStringUntil('\n');
      reqLine.trim();
      break;
    }
    delay(1);
  }
  while (client.available()) {
    client.read();
  }

  if (reqLine.startsWith("GET /health") || reqLine.startsWith("GET /status")) {
    sendHttpJson(client, 200, buildStatusJson());
  } else if (reqLine.startsWith("POST /measure")) {
    String cStr = extractQueryParam(reqLine, "cells");
    String sStr = extractQueryParam(reqLine, "serial");
    int cells = (cStr == "6") ? 6 : 4;
    measureAndDispatch(cells, sStr.c_str(), "LAN_HTTP");
    sendHttpJson(client, 200, buildStatusJson());
  } else if (reqLine.startsWith("POST /relay/clear")) {
    setRelayOutputs(false, false);
    sendHttpJson(client, 200, "{\"ok\":true,\"relays\":\"CLEARED\"}");
  } else {
    sendHttpJson(client, 200, buildStatusJson());
  }
  delay(2);
  client.stop();
}

static void handleSerialCli() {
  if (!Serial.available()) return;
  String cmd = Serial.readStringUntil('\n');
  cmd.trim();
  cmd.toUpperCase();
  if (cmd.length() == 0) return;

  if (cmd == "4" || cmd == "4S") {
    measureAndDispatch(4, "", "SERIAL");
  } else if (cmd == "6" || cmd == "6S") {
    measureAndDispatch(6, "", "SERIAL");
  } else if (cmd == "STATUS" || cmd == "NET") {
    Serial.println(buildStatusJson());
  } else if (cmd == "CLEAR") {
    setRelayOutputs(false, false);
    Serial.println(F("{\"ok\":true,\"relays\":\"CLEARED\"}"));
  } else {
    Serial.println(F("CMD: 4 | 6 | STATUS | NET | CLEAR"));
  }
}

static void handleHardwareTrigger() {
  int curTrig = digitalRead(PIN_TRIG_IN);
  unsigned long now = millis();
  if (gPrevTrigState == HIGH && curTrig == LOW && (now - gLastTrigMs) > 200) {
    gLastTrigMs = now;
    int cells = (digitalRead(PIN_PACK_SEL) == HIGH) ? 6 : 4;
    measureAndDispatch(cells, "", "HW_TRIG");
  }
  gPrevTrigState = curTrig;
}

void setup() {
  Serial.begin(115200);
  delay(100);

  pinMode(PIN_GOOD_RELAY, OUTPUT);
  pinMode(PIN_NG_RELAY, OUTPUT);
  setRelayOutputs(false, false);

  pinMode(PIN_TRIG_IN, INPUT_PULLUP);
  pinMode(PIN_PACK_SEL, INPUT_PULLUP);
  pinMode(PIN_READY_LED, OUTPUT);

  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
  initIna226();
  initW5500();

  digitalWrite(PIN_READY_LED, (gSensorReady && gEthernetReady) ? HIGH : LOW);
  Serial.println(buildStatusJson());
}

void loop() {
  handleHardwareTrigger();
  handleHttpClients();
  handleSerialCli();
  delay(5);
}
