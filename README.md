# 🔋 Battery Voltage Measurement Station (Track B · ESP32 + W5500 + INA226)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![ESP32](https://img.shields.io/badge/ESP32-DevKitC%20V4-E7352C?style=for-the-badge&logo=espressif&logoColor=white)
![W5500](https://img.shields.io/badge/W5500-Wired%20Ethernet-0F766E?style=for-the-badge)
![INA226](https://img.shields.io/badge/INA226-0--36V%20I2C-4F46E5?style=for-the-badge)
![FastAPI](https://img.shields.io/badge/FastAPI-Web%20Station-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-Bearer%20Token%20DB-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![PLC](https://img.shields.io/badge/PLC-MELSEC--Q%20MC%203E%20Binary-E60012?style=for-the-badge)

> `전압측정 모듈.html` 설계서의 **Track B (PC 없는 단독 유선 이더넷 설비)** 사양을 구현한 **ESP32-DevKitC + W5500 + INA226 펌웨어** 및 **로컬 관제·DB 수신·MC 3E 시뮬레이터 웹 스테이션**입니다.

---

## 1. 핵심 사양 (단셀 측정 삭제 · 4S / 6S 통합)

| 항목 | 사양 |
|---|---|
| **대상 팩** | **4구 (4S)**: 정상 `14.40 ~ 16.80 V` / **6구 (6S)**: 정상 `21.60 ~ 25.20 V` |
| **미접촉 (0V)** | `< 1.00 V` 감지 시 `RECONTACT_RETRIES` (기본 1회) 재측정 후 `NG_OPEN(3)` 판정 |
| **측정 센서** | `INA226` (0~36V, 1.25mV 단위, I²C `0x40`, 분압 저항 없음, 16회 평균) |
| **유선 LAN** | `W5500 [RD121]` (VSPI) → 고정 IP `192.168.3.85` |
| **DB 전송** | `POST /api/v1/voltage` + `Authorization: Bearer <API_TOKEN>` |
| **PLC 연동** | 24V 릴레이(`X0=GOOD`, `X1=NG`) + `MELSEC-Q` MC 3E Binary(`D200~D203`, 포트 `1026`) |

### 판정 코드 및 PLC 레지스터 매핑

| 코드 | 라벨 | PLC `D201` | 24V 릴레이 | 의미 |
|---|---|---|---|---|
| `0` | `GOOD` | `1` | `X0=ON, X1=OFF` | 정상 범위 통과 |
| `1` | `NG_LOW` | `2` | `X0=OFF, X1=ON` | 하한 미만 저전압 |
| `2` | `NG_HIGH` | `2` | `X0=OFF, X1=ON` | 상한 초과 과전압 |
| `3` | `NG_OPEN` | `2` | `X0=OFF, X1=ON` | 1.00V 미만 미접촉 |
| `9` | `NG_SENSOR_ERR` | `2` | `X0=OFF, X1=ON` | INA226 I²C 통신 오류 |

- `D200`: 공정 모델 (`4` = 4구, `6` = 6구)
- `D201`: 최종 판정 (`1` = GOOD, `2` = NG)
- `D202`: 실측 전압 (`mV` 정수, 예: `16000` / `24150`)
- `D203`: DB 기록 성공 여부 (`1` = 성공, `0` = 실패)

---

## 2. Track B 하드웨어 핀 결선표 (`ESP32-DevKitC`, 3.3V 로직)

| 모듈 | 모듈 핀 | ESP32 GPIO | 비고 |
|---|---|---|---|
| **INA226** | `VCC / GND` | `3V3 / GND` | 3.3V 안전 동작 |
| **INA226** | `SDA / SCL` | `GPIO21 / GPIO22` | I²C (`0x40`) |
| **W5500 [RD121]** | `SCLK / MISO / MOSI` | `GPIO18 / 19 / 23` | VSPI |
| **W5500 [RD121]** | `SCS (CS) / RST` | `GPIO5 / GPIO4` | 3.3V 전원 |
| **24V 릴레이** | `CH1 (GOOD) / CH2 (NG)` | `GPIO25 / GPIO26` | PLC `X0 / X1` |
| **현장 I/O (옵션)** | `TRIG_IN / PACK_SEL` | `GPIO32 / GPIO33` | LOW 트리거 / LOW=4S, HIGH=6S |

---

## 3. 환경 구축 및 로컬 웹 스테이션 실행

탐색기에서 `setup.bat` → `run_station.bat` 을 순서대로 더블클릭하거나, 명령 프롬프트(cmd)에서 실행합니다.

```bat
cd /d e:\intel\battery\voltage
setup.bat
run_station.bat
```

브라우저에서 `http://127.0.0.1:8600` 이 열립니다.
- 기본 바인드는 `0.0.0.0:8600` 이므로 같은 LAN의 실물 `ESP32+W5500` 이 `POST http://<PC_IP>:8600/api/v1/voltage` 로 직접 데이터를 전송할 수 있습니다.
- `vision/` 스테이션(`:8500`, PLC `:1027`)과 포트가 분리되어 동시에 실행 가능합니다.

---

## 4. ESP32 펌웨어 업로드 가이드 (`firmware/esp32_w5500_ina226/`)

1. `configs/config.json` 또는 웹 스테이션 `[05 펌웨어 설정]`에서 IP/Token/PLC 주소를 수정한 뒤 `config.h`를 동기화합니다.
   ```powershell
   .\.venv\Scripts\python.exe scripts\generate_firmware_config.py
   ```
2. **Arduino IDE** 또는 **PlatformIO**로 업로드:
   - **Arduino IDE**: `firmware/esp32_w5500_ina226/esp32_w5500_ina226.ino` 열기 → 라이브러리 매니저에서 `INA226_WE`, `Ethernet` 설치 → 보드 `ESP32 Dev Module` 선택 후 업로드.
   - **PlatformIO**: `cd firmware\esp32_w5500_ina226 && pio run -t upload`

---

## 5. 아두이노 우노(R3) · 나노(V3) 긴급 USB 브릿지 모드 (`firmware/arduino_uno_nano_ina226/`)

ESP32가 없을 때 **Arduino Uno R3 또는 Nano V3 + INA226 (선 4가닥)** 만 연결해 PC USB를 통해 DB 저장 및 PLC(`MC 3E`) 연동을 수행하는 긴급 대체 모드입니다.

- **배선 (4가닥)**: `5V ↔ VCC`, `GND ↔ GND`, `A4 ↔ SDA`, `A5 ↔ SCL`
- **펌웨어 업로드**:
  - **Arduino IDE**: `firmware/arduino_uno_nano_ina226/arduino_uno_nano_ina226.ino` 열기 → 라이브러리 `INA226_WE` 설치 → 보드(`Arduino Uno` 또는 `Arduino Nano`) 선택 후 업로드
  - **PlatformIO**: `cd firmware\arduino_uno_nano_ina226 && pio run -e uno -t upload` (나노는 `-e nanoatmega328` 또는 `-e nanoatmega328new`)
- **사용**: `run_station.bat` 실행 → `[02 실시간 측정]` 탭 하단에서 COM 포트 선택 → **`아두이노 연결 확인`** / **`실물 아두이노(USB) 측정`** 클릭 (또는 CLI: `.\.venv\Scripts\python.exe src\voltage_plc_bridge.py --arduino-port COM5 --mock-plc-server`)

---

## 6. 테스트 및 CLI 도구

```powershell
# 전체 단위·프로토콜·API 테스트 실행
.\.venv\Scripts\pytest.exe tests -v

# 단독 Mock PLC TCP 서버 + 인터랙티브 Track B 시뮬레이터
.\.venv\Scripts\python.exe src\voltage_plc_bridge.py --mock-plc-server --sim
```
