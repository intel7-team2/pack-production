// =============================================================================
// [Track B 현장 펌웨어] ESP32-32S (38P) + WIZ550io (3.3V) + SZH-MIN057 INA226
// - 4구/6구(4S: PACK_4S_MIN_V~MAX_V, 6S: PACK_6S_MIN_V~MAX_V) / 무멈춤 SW-I2C ~20-40kHz (0x4526 Bus 전용)
// - 대상 PLC: config.h 의 PLC_SERVER_IP : PLC_MC3E_PORT (Q03UDV 192.168.3.120:5013)
// - PLC D레지스터 맵 (config.h 의 PLC_HEAD_D_ADDR 기준 D800~D804, D807):
//     PLC_D_TRIG      (D800, PLC->ESP) : 트리거 (1=측정 시작, 0=리셋)
//     PLC_D_DONE      (D801, ESP->PLC) : 완료 카운터 (전압/판정 쓰기 후 마지막에 +1)
//     PLC_D_VOLT_MV   (D802, ESP->PLC) : 실측 전압 (mV 정수, 예: 15840 / 24000)
//     PLC_D_JUDGE     (D803, ESP->PLC) : 판정 (1=GOOD, 2=NG)
//     PLC_D_HEARTBEAT (D804, ESP->PLC) : 하트비트 (1초마다 +1)
//     (D805, D806은 PLC 사용 중 - 건드리지 않음)
//     PLC_D_CELLS     (D807, PLC->ESP) : 셀 수 (0/4=4S, 6=6S, 그 외=NG_CELLS)
// =============================================================================

#include <SPI.h>
#include <Ethernet.h>

#include "config.h"
#include "voltage_judge.h"
#include "mc3e_client.h"

#define PLC_RECONNECT_COOLDOWN_MS 1000UL
#define SERIAL_BAUD_RATE          9600
#define INA226_REG_CONFIG         0x00
#define INA226_REG_BUS_V          0x02
#define INA226_CONFIG_AVG16_BUS   0x4526  // AVG=16, VBUSCT=1.1ms, MODE=110 (Bus only, ~17.6ms update)

enum PlcCycleState : uint8_t {
  PLC_STATE_WAIT_TRIGGER = 0,
  PLC_STATE_WAIT_RESET   = 1
};

struct LastTelemetry {
  bool hasData;
  uint32_t seq;
  int cells;
  float voltageV;
  uint16_t voltageMv;
  uint8_t ngCode;
  uint16_t plcJudge;
  bool isGood;
  bool plcWriteOk;
  uint8_t retryCount;
  uint32_t elapsedMs;
  char judgeStr[8];
  char ngLabel[20];
  char source[16];
};

EthernetServer httpServer(HTTP_CONTROL_PORT);
EthernetClient gPlcClient;

static LastTelemetry gLast{};
static bool gSensorReady = false;
static bool gEthernetReady = false;
static int gLastI2cErr = 0;

static PlcCycleState gPlcState = PLC_STATE_WAIT_TRIGGER;
static bool gPlcConnected = false;
static bool gPlcSynced = false;
static uint16_t gDoneSeq = 0;
static uint16_t gHeartbeatSeq = 0;
static uint16_t gLastD807 = 0;
static uint8_t gConsecPollFails = 0;

static unsigned long gLastPollMs = 0;
static unsigned long gLastHbSentMs = 0;
static unsigned long gLastHbAttemptMs = 0;
static unsigned long gLastSyncAttemptMs = 0;

// -----------------------------------------------------------------------------
// Deadlock-free ~20-40kHz Open-Drain Software I2C (ESP32 Core 4.0.0 Wire 행업 방지)
// -----------------------------------------------------------------------------
static inline void i2cDelay() { delayMicroseconds(12); }
static inline void sdaHigh()  { pinMode(PIN_I2C_SDA, INPUT_PULLUP); }
static inline void sdaLow()   { digitalWrite(PIN_I2C_SDA, LOW); pinMode(PIN_I2C_SDA, OUTPUT); }
static inline void sclHigh()  { pinMode(PIN_I2C_SCL, INPUT_PULLUP); }
static inline void sclLow()   { digitalWrite(PIN_I2C_SCL, LOW); pinMode(PIN_I2C_SCL, OUTPUT); }

static void i2cResetBus() {
  sdaHigh();
  for (int i = 0; i < 9; ++i) {
    sclLow(); i2cDelay();
    sclHigh(); i2cDelay();
  }
  sdaLow(); i2cDelay();
  sclHigh(); i2cDelay();
  sdaHigh(); i2cDelay();
}

static int i2cStart() {
  sdaHigh();
  sclHigh();
  i2cDelay();
  if (!digitalRead(PIN_I2C_SDA) || !digitalRead(PIN_I2C_SCL)) {
    return 5;
  }
  sdaLow(); i2cDelay();
  sclLow(); i2cDelay();
  return 0;
}

static void i2cStop() {
  sdaLow(); i2cDelay();
  sclHigh(); i2cDelay();
  sdaHigh(); i2cDelay();
}

static bool i2cWriteByte(uint8_t b) {
  for (int i = 7; i >= 0; --i) {
    if ((b >> i) & 1) sdaHigh(); else sdaLow();
    i2cDelay();
    sclHigh(); i2cDelay();
    sclLow(); i2cDelay();
  }
  sdaHigh(); i2cDelay();
  sclHigh(); i2cDelay();
  bool ack = (digitalRead(PIN_I2C_SDA) == LOW);
  sclLow(); i2cDelay();
  return ack;
}

static uint8_t i2cReadByte(bool sendAck) {
  uint8_t b = 0;
  sdaHigh();
  for (int i = 7; i >= 0; --i) {
    i2cDelay();
    sclHigh(); i2cDelay();
    if (digitalRead(PIN_I2C_SDA) == HIGH) {
      b |= (1 << i);
    }
    sclLow();
  }
  if (sendAck) sdaLow(); else sdaHigh();
  i2cDelay();
  sclHigh(); i2cDelay();
  sclLow(); i2cDelay();
  sdaHigh();
  return b;
}

static int writeInaReg(uint8_t reg, uint16_t val) {
  int err = i2cStart();
  if (err != 0) return err;
  if (!i2cWriteByte((INA226_I2C_ADDR << 1) | 0)) { i2cStop(); return 2; }
  if (!i2cWriteByte(reg))                         { i2cStop(); return 3; }
  if (!i2cWriteByte(static_cast<uint8_t>(val >> 8)))   { i2cStop(); return 3; }
  if (!i2cWriteByte(static_cast<uint8_t>(val & 0xFF))) { i2cStop(); return 3; }
  i2cStop();
  return 0;
}

static int readInaReg(uint8_t reg, uint16_t& val) {
  int err = i2cStart();
  if (err != 0) return err;
  if (!i2cWriteByte((INA226_I2C_ADDR << 1) | 0)) { i2cStop(); return 2; }
  if (!i2cWriteByte(reg))                         { i2cStop(); return 3; }
  i2cStop();

  err = i2cStart();
  if (err != 0) return err;
  if (!i2cWriteByte((INA226_I2C_ADDR << 1) | 1)) { i2cStop(); return 2; }
  uint16_t hi = i2cReadByte(true);
  uint16_t lo = i2cReadByte(false);
  i2cStop();
  val = static_cast<uint16_t>((hi << 8) | lo);
  return 0;
}

static bool initIna226() {
  i2cResetBus();
  gLastI2cErr = writeInaReg(INA226_REG_CONFIG, INA226_CONFIG_AVG16_BUS);
  gSensorReady = (gLastI2cErr == 0);
  if (gSensorReady) {
    delay(40);
  }
  return gSensorReady;
}

static bool readInaBusVoltageV(float& outV) {
  uint16_t raw = 0;
  gLastI2cErr = readInaReg(INA226_REG_BUS_V, raw);
  if (gLastI2cErr != 0) {
    gSensorReady = false;
    outV = 0.0f;
    return false;
  }
  // INA226 BUS_V(0x02): Bit 15 reserved (always 0), max rated input 36V (0xFFFF noise guard)
  const float v = raw * 0.00125f;  // INA226 Bus Voltage LSB = 1.25 mV
  if ((raw & 0x8000U) != 0 || v > 36.5f) {
    gLastI2cErr = 4;
    gSensorReady = false;
    outV = 0.0f;
    return false;
  }
  gSensorReady = true;
  outV = v;
  return true;
}

static bool initW5500() {
#if PIN_W5500_RST >= 0
  pinMode(PIN_W5500_RST, OUTPUT);
  digitalWrite(PIN_W5500_RST, LOW);
  delay(50);
  digitalWrite(PIN_W5500_RST, HIGH);
#endif
#if defined(PIN_W5500_RDY) && (PIN_W5500_RDY >= 0)
  pinMode(PIN_W5500_RDY, INPUT);
  unsigned long rdyStart = millis();
  while (digitalRead(PIN_W5500_RDY) == LOW && (millis() - rdyStart) < 1500) {
    delay(10);
  }
  delay(150);
#else
  delay(250);
#endif
  SPI.begin(PIN_SPI_SCK, PIN_SPI_MISO, PIN_SPI_MOSI, PIN_W5500_CS);
  Ethernet.init(PIN_W5500_CS);

  byte macCopy[6];
  memcpy(macCopy, W5500_MAC, 6);
  Ethernet.begin(macCopy, LOCAL_IP, DNS_IP, GATEWAY_IP, SUBNET_MASK);
  Ethernet.setRetransmissionTimeout(60);
  Ethernet.setRetransmissionCount(2);
  gPlcClient.setConnectionTimeout(PLC_IO_TIMEOUT_MS);
  delay(100);

  gEthernetReady = (Ethernet.hardwareStatus() != EthernetNoHardware);
  if (gEthernetReady) {
    httpServer.begin();
  }
  return gEthernetReady;
}

static void dropPlcSession() {
  if (gPlcClient.connected()) {
    gPlcClient.stop();
  }
  gPlcConnected = false;
  gPlcSynced = false;
  gConsecPollFails = 0;
}

static bool isLanUp() {
  return gEthernetReady && (Ethernet.linkStatus() == LinkON);
}

static void servicePlcHeartbeat(bool force = false) {
  if (!isLanUp()) {
    dropPlcSession();
    return;
  }
  if (!gPlcSynced) return;

  const unsigned long now = millis();
  if (!force && (now - gLastHbSentMs) < PLC_HEARTBEAT_INTERVAL_MS) return;
  if (!force && (now - gLastHbAttemptMs) < 250UL) return;

  gLastHbAttemptMs = now;
  uint16_t nextHb = static_cast<uint16_t>(gHeartbeatSeq + 1);
  Mc3eWriteResult res = mc3eWriteDWordsPersistent(
      gPlcClient, PLC_SERVER_IP, PLC_MC3E_PORT, PLC_D_HEARTBEAT, &nextHb, 1, PLC_IO_TIMEOUT_MS);
  if (res.ok) {
    gHeartbeatSeq = nextHb;
    gLastHbSentMs = now;
    gPlcConnected = true;
  } else {
    gPlcConnected = false;
  }
}

static bool syncPlcInitialRegisters() {
  if (!isLanUp()) {
    dropPlcSession();
    return false;
  }

  const unsigned long now = millis();
  if ((now - gLastSyncAttemptMs) < PLC_RECONNECT_COOLDOWN_MS) {
    return false;
  }
  gLastSyncAttemptMs = now;

  // 부팅/재연결 시 현재 D800~D807(8워드)을 읽어 완료(D801)·하트비트(D804)·셀수(D807) 연속성 유지
  constexpr uint16_t kSyncWords = (PLC_D_CELLS - PLC_D_TRIG) + 1;
  uint16_t regs[kSyncWords] = { 0 };
  Mc3eReadResult res = mc3eReadDWordsPersistent(
      gPlcClient, PLC_SERVER_IP, PLC_MC3E_PORT, PLC_D_TRIG, regs, kSyncWords, PLC_IO_TIMEOUT_MS);
  if (!res.ok) {
    gPlcConnected = false;
    return false;
  }

  gDoneSeq = regs[1];
  gHeartbeatSeq = regs[4];
  gLastD807 = regs[PLC_D_CELLS - PLC_D_TRIG];
  gPlcConnected = true;
  gPlcSynced = true;
  if (regs[0] == 0) {
    gPlcState = PLC_STATE_WAIT_TRIGGER;
  }
  servicePlcHeartbeat(true);
  Serial.printf("[PLC] Synced D%d=%u D%d=%u D%d=%u D%d=%u\n",
                PLC_D_TRIG, regs[0], PLC_D_DONE, gDoneSeq, PLC_D_HEARTBEAT, gHeartbeatSeq,
                PLC_D_CELLS, gLastD807);
  return true;
}

static VoltageJudgment measurePackWithTimeout(int rawCells, uint8_t& outRetries) {
  const unsigned long t0 = millis();
  outRetries = 0;

  bool sensorOk = gSensorReady || initIna226();
  float vPack = 0.0f;

  if (sensorOk) {
    sensorOk = readInaBusVoltageV(vPack);
    if (!sensorOk) {
      sensorOk = initIna226() && readInaBusVoltageV(vPack);
    }
  }

  // 비정상 셀 수(0/4/6 외)는 2초 대기 없이 즉시 현재 전압(또는 0V)과 NG_CELLS(4)로 판정
  if (!isSupportedPackCells(rawCells)) {
    return evaluatePackVoltage(rawCells, vPack, sensorOk);
  }

  // 최대 CONTACT_WAIT_TIMEOUT_MS(2.0초) 접촉 대기 (대기 중에도 D804 하트비트 유지)
  while (sensorOk && vPack < OPEN_CONTACT_V && (millis() - t0) < CONTACT_WAIT_TIMEOUT_MS) {
    ++outRetries;
    servicePlcHeartbeat(false);
    delay(30);
    sensorOk = readInaBusVoltageV(vPack);
  }

  if (sensorOk && vPack >= OPEN_CONTACT_V) {
    delay(STABILIZE_MS);
    float sumV = 0.0f;
    int validSamples = 0;
    for (int i = 0; i < 3; ++i) {
      float sV = 0.0f;
      if (readInaBusVoltageV(sV)) {
        sumV += sV;
        ++validSamples;
      }
      if (i < 2) {
        servicePlcHeartbeat(false);
        delay(20);
      }
    }
    if (validSamples > 0) {
      vPack = sumV / static_cast<float>(validSamples);
    } else {
      sensorOk = false;
    }
  } else {
    vPack = 0.0f;
  }

  return evaluatePackVoltage(rawCells, vPack, sensorOk);
}

static LastTelemetry measureAndDispatch(const char* sourceTag, bool writeToPlc, int rawCells) {
  const unsigned long t0 = millis();
  uint8_t retries = 0;

  VoltageJudgment j = measurePackWithTimeout(rawCells, retries);

  bool plcWriteOk = false;
  if (writeToPlc && isLanUp()) {
    if (!gPlcSynced) {
      syncPlcInitialRegisters();
    }
    // 순서 엄수: 1) D802(전압 mV), D803(판정) 먼저 쓰기 -> 2) D801(완료 카운터) 마지막에 +1
    uint16_t resultWords[2] = { j.voltageMv, j.plcJudge };
    Mc3eWriteResult resVals = mc3eWriteDWordsPersistent(
        gPlcClient, PLC_SERVER_IP, PLC_MC3E_PORT, PLC_D_VOLT_MV, resultWords, 2, PLC_IO_TIMEOUT_MS);
    if (resVals.ok) {
      uint16_t nextDone = static_cast<uint16_t>(gDoneSeq + 1);
      Mc3eWriteResult resDone = mc3eWriteDWordsPersistent(
          gPlcClient, PLC_SERVER_IP, PLC_MC3E_PORT, PLC_D_DONE, &nextDone, 1, PLC_IO_TIMEOUT_MS);
      if (resDone.ok) {
        gDoneSeq = nextDone;
        plcWriteOk = true;
        gPlcConnected = true;
      } else {
        // 응답 유실로 PLC가 이미 D801을 반영했을 수 있으므로 세션을 내려 실제 D801 재동기화 강제
        dropPlcSession();
      }
    } else {
      dropPlcSession();
    }
    servicePlcHeartbeat(false);
  }

  const uint32_t elapsed = millis() - t0;
  gLast.hasData = true;
  gLast.seq += 1;
  gLast.cells = j.cells;
  gLast.voltageV = j.voltageV;
  gLast.voltageMv = j.voltageMv;
  gLast.ngCode = j.ngCode;
  gLast.plcJudge = j.plcJudge;
  gLast.isGood = j.isGood;
  gLast.plcWriteOk = plcWriteOk;
  gLast.retryCount = retries;
  gLast.elapsedMs = elapsed;
  strncpy(gLast.judgeStr, j.judgeStr, sizeof(gLast.judgeStr) - 1);
  strncpy(gLast.ngLabel, j.ngLabel, sizeof(gLast.ngLabel) - 1);
  strncpy(gLast.source, sourceTag, sizeof(gLast.source) - 1);

  Serial.printf(
      "PACK,cells=%d,%s,mV=%u,JUDGE=%u,NG=%u,DONE=%u,HB=%u,PLC=%d,MS=%lu\n",
      gLast.cells,
      gLast.ngLabel,
      gLast.voltageMv,
      gLast.plcJudge,
      gLast.ngCode,
      gDoneSeq,
      gHeartbeatSeq,
      plcWriteOk ? 1 : 0,
      static_cast<unsigned long>(elapsed));

  return gLast;
}

static void servicePlcCycle() {
  if (!isLanUp()) {
    dropPlcSession();
    return;
  }

  if (!gPlcSynced) {
    syncPlcInitialRegisters();
    return;
  }

  const unsigned long now = millis();
  if ((now - gLastPollMs) < PLC_POLL_INTERVAL_MS) return;
  gLastPollMs = now;

  // D800~D807 8워드를 한 번에 읽어 트리거(regs[0])와 셀 수(regs[7])가 어긋나지 않게 함 (D805/D806 무시)
  constexpr uint16_t kPollWords = (PLC_D_CELLS - PLC_D_TRIG) + 1;
  uint16_t regs[kPollWords] = { 0 };
  Mc3eReadResult readRes = mc3eReadDWordsPersistent(
      gPlcClient, PLC_SERVER_IP, PLC_MC3E_PORT, PLC_D_TRIG, regs, kPollWords, PLC_IO_TIMEOUT_MS);
  if (!readRes.ok) {
    gPlcConnected = false;
    if (++gConsecPollFails >= 3) {
      // 스위치 허브 환경에서 PLC만 재부팅돼도 링크는 UP이므로, 연속 실패 시 세션을 내려 재동기화 유도
      dropPlcSession();
    }
    return;
  }
  gConsecPollFails = 0;
  gPlcConnected = true;

  const uint16_t trigVal = regs[0];
  const uint16_t cellsVal = regs[PLC_D_CELLS - PLC_D_TRIG];
  gLastD807 = cellsVal;

  if (gPlcState == PLC_STATE_WAIT_RESET) {
    if (trigVal == 0) {
      gPlcState = PLC_STATE_WAIT_TRIGGER;
    }
    return;
  }

  if (trigVal == 1) {
    LastTelemetry res = measureAndDispatch("PLC_D800", true, static_cast<int>(cellsVal));
    if (res.plcWriteOk) {
      gPlcState = PLC_STATE_WAIT_RESET;
    }
  }
}

static String buildStatusJson() {
  float liveV = 0.0f;
  if (gSensorReady || initIna226()) {
    readInaBusVoltageV(liveV);
  }
  long liveMvLong = lroundf(max(0.0f, liveV) * 1000.0f);
  if (liveMvLong < 0) liveMvLong = 0;
  if (liveMvLong > 65535L) liveMvLong = 65535L;
  const uint16_t liveMv = static_cast<uint16_t>(liveMvLong);
  const char* linkStr = isLanUp() ? "UP" : "DOWN";
  IPAddress ip = Ethernet.localIP();
  const int reportedCells = gLast.hasData ? gLast.cells : ((gLastD807 == 0) ? 4 : static_cast<int>(gLastD807));

  char buf[640];
  snprintf(
      buf,
      sizeof(buf),
      "{\"device_id\":\"%s\",\"pack_mode\":\"4S_6S\",\"cells\":%d,\"d807_cells\":%u,"
      "\"sensor_ready\":%s,\"i2c_err\":%d,\"eth_ready\":%s,\"link\":\"%s\",\"ip\":\"%d.%d.%d.%d\","
      "\"plc_ip\":\"%d.%d.%d.%d\",\"plc_port\":%d,\"plc_connected\":%s,\"plc_state\":\"%s\","
      "\"d801_done\":%u,\"d804_hb\":%u,\"live_voltage_v\":%.3f,\"live_voltage_mv\":%u,"
      "\"has_data\":%s,\"voltage_mv\":%u,\"judge\":\"%s\",\"ng_code\":%u,\"ng_label\":\"%s\",\"plc_ok\":%s}",
      DEVICE_ID,
      reportedCells,
      gLastD807,
      gSensorReady ? "true" : "false",
      gLastI2cErr,
      gEthernetReady ? "true" : "false",
      linkStr,
      ip[0], ip[1], ip[2], ip[3],
      PLC_SERVER_IP[0], PLC_SERVER_IP[1], PLC_SERVER_IP[2], PLC_SERVER_IP[3],
      PLC_MC3E_PORT,
      gPlcConnected ? "true" : "false",
      (gPlcState == PLC_STATE_WAIT_RESET) ? "WAIT_RESET" : "WAIT_TRIG",
      gDoneSeq,
      gHeartbeatSeq,
      liveV,
      liveMv,
      gLast.hasData ? "true" : "false",
      gLast.voltageMv,
      gLast.hasData ? gLast.judgeStr : "IDLE",
      gLast.ngCode,
      gLast.hasData ? gLast.ngLabel : "IDLE",
      gLast.plcWriteOk ? "true" : "false");
  return String(buf);
}

static void handleHttpClients() {
  if (!gEthernetReady) return;
  EthernetClient client = httpServer.available();
  if (!client) return;

  unsigned long startMs = millis();
  while (client.connected() && !client.available() && (millis() - startMs) < 50) {
    delay(1);
  }
  unsigned long drainStart = millis();
  size_t drained = 0;
  while (client.available() && drained < 2048 && (millis() - drainStart) < 50) {
    client.read();
    ++drained;
  }

  String json = buildStatusJson();
  client.println("HTTP/1.1 200 OK");
  client.println("Content-Type: application/json; charset=utf-8");
  client.println("Access-Control-Allow-Origin: *");
  client.print("Content-Length: ");
  client.println(json.length());
  client.println("Connection: close");
  client.println();
  client.print(json);
  delay(2);
  client.stop();
}

static void handleSerialCli() {
  if (!Serial.available()) return;
  String cmd = Serial.readStringUntil('\n');
  cmd.trim();
  cmd.toUpperCase();
  if (cmd.length() == 0) return;

  if (cmd == "4" || cmd == "4S" || cmd == "MEASURE") {
    measureAndDispatch("SERIAL", isLanUp() && gPlcSynced, 4);
  } else if (cmd == "6" || cmd == "6S") {
    measureAndDispatch("SERIAL", isLanUp() && gPlcSynced, 6);
  } else if (cmd == "READ") {
    float v = 0.0f;
    bool ok = (gSensorReady || initIna226()) && readInaBusVoltageV(v);
    Serial.printf("LIVE,INA=%d,ERR=%d,V=%.3f\n", ok ? 1 : 0, gLastI2cErr, v);
  } else if (cmd == "STATUS" || cmd == "NET") {
    Serial.println(buildStatusJson());
  } else {
    Serial.println(F("CMD: 4 | 6 | MEASURE | READ | STATUS"));
  }
}

void setup() {
  Serial.begin(SERIAL_BAUD_RATE);
  Serial.setTimeout(20);
  delay(200);
  Serial.println();
  Serial.printf("=== ESP32 Track B (4S/6S / Q03UDV %d.%d.%d.%d:%d / D%d~D%d, D%d=cells) ===\n",
                PLC_SERVER_IP[0], PLC_SERVER_IP[1], PLC_SERVER_IP[2], PLC_SERVER_IP[3],
                PLC_MC3E_PORT, PLC_D_TRIG, PLC_D_HEARTBEAT, PLC_D_CELLS);

  pinMode(PIN_READY_LED, OUTPUT);

  initIna226();
  initW5500();

  digitalWrite(PIN_READY_LED, (gSensorReady && gEthernetReady) ? HIGH : LOW);
  Serial.println(buildStatusJson());
}

void loop() {
  servicePlcHeartbeat(false);
  servicePlcCycle();
  handleHttpClients();
  handleSerialCli();
  digitalWrite(PIN_READY_LED, (gSensorReady && isLanUp()) ? HIGH : LOW);
  delay(2);
}
