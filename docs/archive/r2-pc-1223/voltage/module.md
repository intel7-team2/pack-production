# 4S / 6S 배터리 팩 전압 측정 스테이션 (Track B) — 발표·포트폴리오 정리

> **한 줄 요약:** PC나 외부 DB 없이 **ESP32-32S + WIZ550io(W5500) + INA226**만으로 **MELSEC Q03UDV PLC와 직접 TCP(MC 3E Binary) 통신**하며, 4셀(4S)·6셀(6S) 배터리 팩 전압을 측정·판정하는 **라인 독립형 임베디드 모듈**입니다.

---

## 1. 프로젝트 배경 및 역할

| 항목 | 내용 |
|---|---|
| **담당 영역** | 배터리 팩 조립 라인 — 전압 측정 스테이션 (Track B) |
| **핵심 목표** | 실물 4S/6S 배터리 팩 전압 측정 → `GOOD / NG` 판정 → PLC(`Q03UDV`) 레지스터 직접 기록 |
| **설계 원칙** | **라인 독립(Line Independence):** PC·웹 대시보드·DB는 모니터링/시험용 보조 기능이며, 실제 생산 라인은 **`PLC ↔ ESP32` 직결 통신만으로** 동작 |
| **개발 환경** | C/C++ (Arduino ESP32), Python 3.12 (FastAPI, pytest, Mock PLC 시뮬레이터) |

---

## 2. 전체 아키텍처

```mermaid
flowchart LR
    Pack["배터리 팩 (4S / 6S)"] -->|"VIN / GND (초록 단자)"| INA["INA226 센서\n(SZH-MIN057, 0.01Ω, 0~36V)"]
    INA -->|"SW-I2C 20kHz\nGPIO21/22 (0x40)"| ESP["ESP32-32S (38P)\n고정 IP 192.168.3.85"]
    ESP -->|"SPI (VSPI)\nGPIO18/19/23/5"| W5500["WIZ550io (3.3V 전용)\n유선 LAN (RJ45)"]
    W5500 <-->|"MC Protocol 3E Binary TCP\n192.168.3.120:5013"| PLC["MELSEC Q03UDV PLC\n(D800~D804, D807)"]
    ESP -.->|"HTTP /status (80)\n선택·모니터링 전용"| PC["웹 스테이션 / 허브"]
```

### 하드웨어 배선 요약 (`3.3V` 로직 전용, `W01~W14` 기준)

| 모듈 | 모듈 핀 (실크스크린) | ESP32-32S (38P) GPIO | 비고 |
|---|---|---|---|
| **INA226 (`SZH-MIN057`)** | `VCC / GND` | `좌1: 3V3 / 우1: GND` | `3.3V` 전원, 초록 단자(`VIN`/`GND`)만 배터리 연결 · **파랑 단자(`VOUT`/`GND`) 미사용** |
| **INA226 (`SZH-MIN057`)** | `SDA / SCL` | `우6: GPIO21 / 우3: GPIO22` | 무멈춤 SW-I2C `20kHz` (`0x40`) |
| **WIZ550io (W5500)** | `J1-3:MOSI / J1-4:MISO / J1-5:SCLK / J1-6:SCSn` | `우2: GPIO23 / 우8: 19 / 우9: 18 / 우10: 5` | VSPI (`MAC 00:08:DC:85:D7:00`) |
| **WIZ550io (W5500)** | `J1-7:3V3D / J1-1:GND` | `좌1: 3V3 / 우7: GND` | **3.3V 전용 (5V 연결 금지)** · `J2-6(GND)` 미사용 |
| **WIZ550io (W5500)** | `J2-2:RDY / J2-3:RSTn` | `우12: GPIO16 / 우13: GPIO4` | 부팅 Ready 감지 및 하드웨어 리셋 |

- *참고:* 펌웨어의 상태 LED(`PIN_READY_LED = GPIO27`)는 선택(옵션) 연결입니다. 상세 배선도는 [실물_배선도_CAD.html](../실물_배선도_CAD.html) 참고.

---

## 3. PLC 통신 규격 및 핸드셰이크 (`MELSEC Q03UDV`)

- **프로토콜:** `MC Protocol 3E Binary TCP` (`192.168.3.120:5013`)
- **사용 커맨드:** D레지스터 일괄 읽기(`0x0401`), 일괄 쓰기(`0x1401`), 디바이스 코드 `0xA8`

### D레지스터 맵 (`D800~D804`, `D807`)

| 번지 | 방향 | 의미 | 비고 |
|---|---|---|---|
| `D800` | PLC → ESP32 | 측정 트리거 | `1`=측정 시작, `0`=리셋 (`50ms` 주기 폴링) |
| `D801` | ESP32 → PLC | 완료 카운터 | **`D802`·`D803` 쓰기 완료 후 마지막에 `+1`** |
| `D802` | ESP32 → PLC | 실측 전압 (`mV`) | 정수 전송 (`15.840 V` → `15840`, `24.000 V` → `24000`) |
| `D803` | ESP32 → PLC | 최종 판정 | `1`=`GOOD`, `2`=`NG` |
| `D804` | ESP32 → PLC | 하트비트 | **1초마다 `+1`** (PLC가 끊김 감지용으로 감시) |
| `D805~D806` | PLC 사용 | 보존 영역 | ESP32가 절대 쓰지 않고 무시 |
| `D807` | PLC → ESP32 | 셀 수 | `0` 또는 `4`=`4S`, `6`=`6S`, 그 외=`NG_CELLS(4)` |

### 시퀀스 흐름

```mermaid
sequenceDiagram
    participant PLC as Q03UDV PLC (.120:5013)
    participant ESP as ESP32 (.85)
    participant INA as INA226 (0x40)

    loop 1초마다 (측정 대기 중에도 유지)
        ESP->>PLC: D804 하트비트 +1
    end
    PLC->>PLC: D807 = 셀 수 (4 또는 6)
    PLC->>PLC: D800 = 1 (측정 트리거)
    ESP->>PLC: D800~D807 8워드 일괄 읽기
    ESP->>INA: 전압 측정 (미접촉 시 최대 2.0초 대기, 3회 평균)
    ESP->>PLC: D802(mV), D803(1=GOOD / 2=NG) 먼저 쓰기
    ESP->>PLC: D801 완료 카운터 +1
    PLC->>PLC: 결과 수신 후 D800 = 0 리셋
```

### 판정 기준 및 `ng_code`

| 코드 | 라벨 | PLC `D803` | 조건 |
|---|---|---|---|
| `0` | `GOOD` | `1` | `4S`: `14.40~16.80 V` / `6S`: `21.60~25.20 V` |
| `1` | `NG_LOW` | `2` | 하한 미만 (`4S < 14.40V`, `6S < 21.60V`) |
| `2` | `NG_HIGH` | `2` | 상한 초과 (`4S > 16.80V`, `6S > 25.20V`) |
| `3` | `NG_OPEN` | `2` | `1.00V` 미만 미접촉 (`2.0초` 타임아웃 → `0V`) |
| `4` | `NG_CELLS` | `2` | `D807` 값이 `0`, `4`, `6`이 아님 |
| `9` | `NG_SENSOR_ERR` | `2` | INA226 I²C 통신 오류 또는 비정상 값 (`0V`) |

---

## 4. 핵심 설계 및 트러블슈팅 포인트

1. **ESP32 Core `4.0.0` I²C 행업(멈춤) 회피**
   - 기본 `Wire.h` 하드웨어 I²C가 노이즈나 순간 단선 시 무한 대기하는 문제를 피하기 위해, **20kHz 오픈드레인 SW-I2C**를 직접 구현해 오류 복구 및 하트비트 지속을 보장했습니다.
2. **원자적 읽기 & 쓰기 순서 보장으로 데이터 경쟁 차단**
   - 트리거(`D800`)와 셀 수(`D807`)의 시점 불일치를 막기 위해 **`D800~D807` 8워드를 한 번의 MC 3E Read로 조회**합니다.
   - 결과 기록은 **`D802`(mV)·`D803`(판정)을 먼저 기록한 뒤 마지막에 `D801`을 `+1`** 해, PLC와 상위 허브가 새 값만 정확히 읽도록 했습니다.
3. **`2.0초` 접촉 대기 중에도 하트비트(`D804`) 무중단 유지**
   - 지그 접촉 대기 루프 안에서도 `servicePlcHeartbeat(false)`를 계속 호출해 PLC의 하트비트 타임아웃 정지를 방지합니다.
4. **전압 기반 추측 대신 `D807` 기반 셀 수 판정 + 하위 호환**
   - 방전된 6셀 팩이 4셀 정상품으로 잘못 통과하는 사고를 막기 위해 PLC가 전달한 `D807`로만 4S/6S를 구분합니다. `D807=0`은 기존 4S 래더 호환용으로 `4S` 처리합니다.
5. **설정 단일화(Single Source of Truth)**
   - `configs/config.json`에서 펌웨어 헤더(`config.h`)를 자동 생성해 C++ 펌웨어와 Python 시뮬레이터/테스트의 기준을 항상 일치시킵니다.
6. **보조 웹 스테이션 보안 분리**
   - 라인 LAN에서 조회(`/api/overview`)는 허용하되, 설정 변경·모의 제어·PLC 쓰기는 로컬 PC(`127.0.0.1`)에서만 허용(`403`)하고 실물 PLC 테스트 쓰기는 명시 플래그(`allow_real_plc=true`) 없이는 차단(`409`)합니다.

---

## 5. 핵심 코드 발췌

### ① 무멈춤 I²C 전압 읽기 (`firmware/esp32_w5500_ina226/esp32_w5500_ina226.ino`)

```cpp
#define INA226_REG_CONFIG    0x00
#define INA226_REG_BUS_V     0x02
#define INA226_CONFIG_AVG16  0x4527  // 16회 하드웨어 평균

static bool initIna226() {
  i2cResetBus();
  gLastI2cErr = writeInaReg(INA226_REG_CONFIG, INA226_CONFIG_AVG16);
  gSensorReady = (gLastI2cErr == 0);
  if (gSensorReady) delay(40);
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
  gSensorReady = true;
  outV = raw * 0.00125f;  // INA226 Bus Voltage LSB = 1.25 mV
  return true;
}
```

### ② 4S / 6S 통합 판정 로직 (`firmware/esp32_w5500_ina226/voltage_judge.h`)

```cpp
inline bool isSupportedPackCells(int rawCells) {
  return (rawCells == 0 || rawCells == 4 || rawCells == 6);
}

inline VoltageJudgment evaluatePackVoltage(int rawCells, float vPack, bool sensorOk = true) {
  VoltageJudgment res{};
  const bool cellsValid = isSupportedPackCells(rawCells);
  res.cells = (rawCells == 0) ? 4 : rawCells;

  if (!sensorOk || isnan(vPack) || isinf(vPack) || vPack < 0.0f) {
    // 0V / NG_SENSOR_ERR(9), D803=2
    return res;
  }
  if (!cellsValid) {
    // NG_CELLS(4), D803=2 (D807이 0/4/6 외 값일 때)
    return res;
  }
  if (vPack < OPEN_CONTACT_V) {
    // 0V / NG_OPEN(3), D803=2 (1.00V 미만 2.0초 타임아웃)
    return res;
  }

  res.voltageMv = static_cast<uint16_t>(lroundf(vPack * 1000.0f));
  const float minV = (res.cells == 6) ? PACK_6S_MIN_V : PACK_4S_MIN_V;
  const float maxV = (res.cells == 6) ? PACK_6S_MAX_V : PACK_4S_MAX_V;

  if (vPack < minV)      { res.isGood = false; res.ngCode = NG_CODE_LOW;  res.plcJudge = 2; }
  else if (vPack > maxV) { res.isGood = false; res.ngCode = NG_CODE_HIGH; res.plcJudge = 2; }
  else                   { res.isGood = true;  res.ngCode = NG_CODE_GOOD; res.plcJudge = 1; }
  return res;
}
```

### ③ PLC 8워드 일괄 읽기 & 순서 보장 쓰기 (`firmware/esp32_w5500_ina226/esp32_w5500_ina226.ino`)

```cpp
static void servicePlcCycle() {
  if (!isLanUp()) { dropPlcSession(); return; }
  if (!gPlcSynced) { syncPlcInitialRegisters(); return; }

  const unsigned long now = millis();
  if ((now - gLastPollMs) < PLC_POLL_INTERVAL_MS) return;
  gLastPollMs = now;

  // D800~D807 8워드를 한 번에 읽기 (D805/D806 무시)
  constexpr uint16_t kPollWords = (PLC_D_CELLS - PLC_D_TRIG) + 1;
  uint16_t regs[kPollWords] = { 0 };
  if (!mc3eReadDWordsPersistent(gPlcClient, PLC_SERVER_IP, PLC_MC3E_PORT,
                                PLC_D_TRIG, regs, kPollWords, PLC_IO_TIMEOUT_MS).ok) {
    gPlcConnected = false;
    return;
  }
  gPlcConnected = true;

  const uint16_t trigVal  = regs[0];                        // D800
  const uint16_t cellsVal = regs[PLC_D_CELLS - PLC_D_TRIG]; // D807
  gLastD807 = cellsVal;

  if (gPlcState == PLC_STATE_WAIT_RESET) {
    if (trigVal == 0) gPlcState = PLC_STATE_WAIT_TRIGGER;
    return;
  }
  if (trigVal == 1) {
    LastTelemetry res = measureAndDispatch("PLC_D800", true, static_cast<int>(cellsVal));
    if (res.plcWriteOk) gPlcState = PLC_STATE_WAIT_RESET;
  }
}
```

```cpp
// measureAndDispatch() 핵심 전송 순서
// 1) D802(전압 mV), D803(판정) 먼저 쓰기 -> 2) D801(완료 카운터) 마지막에 +1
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
  }
}
```

### ④ 메인 루프 (`firmware/esp32_w5500_ina226/esp32_w5500_ina226.ino`)

```cpp
void loop() {
  servicePlcHeartbeat(false);  // 1초마다 D804 +1
  servicePlcCycle();           // 50ms마다 D800~D807 폴링 및 측정/전송
  handleHttpClients();         // 모니터링용 HTTP /status 응답 (포트 80)
  handleSerialCli();           // USB 시리얼 진단 (4 | 6 | READ | STATUS)
  digitalWrite(PIN_READY_LED, (gSensorReady && isLanUp()) ? HIGH : LOW);
  delay(2);
}
```

---

## 6. 검증 결과

| 항목 | 결과 |
|---|---|
| **펌웨어 빌드 (`esp32:esp32:esp32`)** | 플래시 `318,293 bytes (24%)`, RAM `23,768 bytes (7%)` |
| **자동화 테스트 (`pytest`)** | **`16 passed`** (`4S/6S` 경계값, `NG_CELLS`, `config.h` 생성, MC 3E 프레임/루프백, 시뮬레이터, 로컬 쓰기 제한) |
| **실물 네트워크 연동** | `192.168.3.85` ↔ `Q03UDV 192.168.3.120:5013` 물리 링크 `UP`, TCP 연결(`plc_connected: true`), 기존 `D801` 동기화 및 `D804` 1초 증가 확인 |
| **PC ↔ ESP32 응답** | `ping` `0~1ms`, `HTTP /status` `200 OK` |

---

## 7. 저장소 구성 (주요 파일)

- `firmware/esp32_w5500_ina226/esp32_w5500_ina226.ino`: 메인 펌웨어 (SW-I2C, W5500, PLC 폴링/하트비트, HTTP `/status`, 시리얼 CLI)
- `firmware/esp32_w5500_ina226/voltage_judge.h`: `4S / 6S` 통합 판정 로직 (`NG_CODE_CELLS=4` 포함)
- `firmware/esp32_w5500_ina226/mc3e_client.h/.cpp`: MELSEC Q03UDV MC 3E Binary TCP 클라이언트
- `firmware/esp32_w5500_ina226/config.h`: `configs/config.json`에서 자동 생성된 핀/IP/판정 기준 헤더
- `src/judge.py`, `src/esp32_client.py`, `src/config.py`: Python 판정·시뮬레이터·헤더 생성기
- `station/app.py`: 실시간 감시·시뮬레이션·Mock PLC 웹 스테이션 (FastAPI)
- `tests/`: 단위·통합 테스트 (`16 passed`)
