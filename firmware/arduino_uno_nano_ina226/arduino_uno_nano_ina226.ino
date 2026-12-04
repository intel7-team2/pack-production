// =============================================================================
// [Track A 긴급 대체 펌웨어] Arduino Uno R3 / Nano V3 (ATmega328P) + INA226
// - 배선(4가닥): 5V -> VCC, GND -> GND, A4 -> SDA, A5 -> SCL (I2C 0x40)
// - RAM 2KB 절약형: String 동적 할당 없음, F() 매크로 사용
// - 시리얼 명령 (115200 baud):
//     '4' : 4구(4S: 14.40~16.80V) 측정 -> PACK,4,<code>,<mv>
//     '6' : 6구(6S: 21.60~25.20V) 측정 -> PACK,6,<code>,<mv>
//     'P' : 보드/센서 연결 확인        -> PONG,ARDUINO_INA226,OK|NO_SENSOR
// =============================================================================

#include <Wire.h>
#include <INA226_WE.h>

#define INA226_I2C_ADDR     0x40
#define SERIAL_BAUD         115200
#define STABILIZE_MS        30
#define OPEN_CONTACT_V      1.00f
#define RECONTACT_RETRIES   1
#define RECONTACT_DELAY_MS  120

#define PACK_4S_MIN_V       14.40f
#define PACK_4S_MAX_V       16.80f
#define PACK_6S_MIN_V       21.60f
#define PACK_6S_MAX_V       25.20f

INA226_WE ina226(INA226_I2C_ADDR);
static bool gSensorReady = false;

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
  ina226.setAverage(AVERAGE_16);
  gSensorReady = true;
  return true;
}

static void handleMeasure(int cells) {
  bool ok = gSensorReady || initIna226();
  if (ok && !probeIna226()) {
    ok = initIna226();
  }

  if (!ok) {
    Serial.print(F("PACK,"));
    Serial.print(cells);
    Serial.println(F(",9,0"));
    return;
  }

  delay(STABILIZE_MS);
  float vPack = ina226.getBusVoltage_V();

  uint8_t retries = 0;
  while (vPack < OPEN_CONTACT_V && retries < RECONTACT_RETRIES) {
    ++retries;
    delay(RECONTACT_DELAY_MS);
    vPack = ina226.getBusVoltage_V();
  }

  float minV = (cells == 6) ? PACK_6S_MIN_V : PACK_4S_MIN_V;
  float maxV = (cells == 6) ? PACK_6S_MAX_V : PACK_4S_MAX_V;

  uint8_t code = 0;
  if (vPack < OPEN_CONTACT_V) {
    code = 3;
  } else if (vPack < minV) {
    code = 1;
  } else if (vPack > maxV) {
    code = 2;
  }

  long mv = lround(vPack * 1000.0);
  if (mv < 0) mv = 0;

  Serial.print(F("PACK,"));
  Serial.print(cells);
  Serial.print(',');
  Serial.print(code);
  Serial.print(',');
  Serial.println(mv);
}

void setup() {
  Serial.begin(SERIAL_BAUD);
  Wire.begin();
  initIna226();
}

void loop() {
  if (!Serial.available()) return;
  char cmd = static_cast<char>(Serial.read());
  if (cmd == '\r' || cmd == '\n' || cmd == ' ' || cmd == '\t') {
    return;
  }

  if (cmd == '4') {
    handleMeasure(4);
  } else if (cmd == '6') {
    handleMeasure(6);
  } else if (cmd == 'P' || cmd == 'p') {
    bool ok = probeIna226() && (gSensorReady || initIna226());
    Serial.println(ok ? F("PONG,ARDUINO_INA226,OK") : F("PONG,ARDUINO_INA226,NO_SENSOR"));
  }
}
