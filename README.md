# 🔋 4S / 6S Battery Voltage Inspection Station (ESP32-32S · WIZ550io · INA226 · MELSEC Q03UDV)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![ESP32](https://img.shields.io/badge/ESP32--32S-38P-E7352C?style=for-the-badge&logo=espressif&logoColor=white)
![W5500](https://img.shields.io/badge/WIZ550io-3.3V%20W5500-0F766E?style=for-the-badge)
![INA226](https://img.shields.io/badge/INA226-SZH--MIN057%200.01%CE%A9-4F46E5?style=for-the-badge)
![PLC](https://img.shields.io/badge/PLC-MELSEC%20Q03UDV%20MC%203E-E60012?style=for-the-badge)

> **PC 없이 이더넷 1선만으로 동작하는 4구(4S) · 6구(6S) 배터리 팩 전압 측정기 펌웨어**(`firmware/esp32_w5500_ina226/`)와 **로컬 시뮬레이터·라이브 상태 모니터링 웹 스테이션**(`station/`) 프로젝트입니다.

---

## 1. 현장 확정 사양 (`Q03UDV 192.168.3.120:5013`, `D800~D804` · `D807`)

| 항목 | 사양 |
|---|---|
| **대상 팩** | **4구 (4S)**: `14.40 ~ 16.80 V` / **6구 (6S)**: `21.60 ~ 25.20 V` (`mV` 정수 전송, `D807`로 선택) |
| **타임아웃·판정** | `D800=1` 후 미접촉 최대 **2.0초 대기**, 시간 초과 또는 센서 오류 시 **`0 V / NG`** 기록 (`D807`이 `0/4/6` 외면 `NG_CELLS=4`) |
| **측정 센서** | `INA226 [SZH-MIN057]` (빨간 R010 `0.01Ω`, `0~36V`, I²C `0x40`, 무멈춤 SW-I2C `20kHz`, 16회 평균) |
| **유선 LAN** | `WIZnet WIZ550io` (노란 보드 · **3.3V 전용** · MAC `00:08:DC:85:D7:00`) → 고정 IP `192.168.3.85/24`, GW `192.168.3.1` |
| **대상 PLC** | `MELSEC Q03UDV` (`192.168.3.120:5013`, `MC Protocol 3E Binary TCP` · PC/외부 DB 없이 단독 직결) |

### PLC D레지스터 맵 및 동작 순서

| 번지 | 방향 | 의미 | 비고 |
|---|---|---|---|
| `D800` | PLC → ESP32 | 측정 트리거 | `1` = 측정 시작, `0` = 리셋 (`D800~D807` 8워드 일괄 읽기, 50ms 폴링) |
| `D801` | ESP32 → PLC | 완료 카운터 | `D802`, `D803` 쓰기 완료 후 **마지막에 `+1`** |
| `D802` | ESP32 → PLC | 실측 전압 (`mV`) | `15.840 V` → `15840`, `24.000 V` → `24000` (미접촉 타임아웃 시 `0`) |
| `D803` | ESP32 → PLC | 최종 판정 | `1` = `GOOD`, `2` = `NG` |
| `D804` | ESP32 → PLC | 하트비트 | **1초마다 `+1`** (2초 대기 루프 안에서도 계속 갱신) |
| `D805`~`D806` | PLC 사용 | (미사용/보존) | ESP32가 절대 쓰지 않음 |
| `D807` | PLC → ESP32 | 셀 수 | `0` 또는 `4` = `4S`, `6` = `6S`, 그 외 = `NG_CELLS(4)` |

1. PLC가 `D807`에 셀 수(`4` 또는 `6`, 미적용 시 `0` = `4S`)를 쓴 뒤 `D800 = 1` 설정
2. ESP32가 `D800~D807` 8워드를 한 번에 읽고 `4S`/`6S` 판정 (최대 2.0초 접촉 대기, 그 외 셀 수는 즉시 `NG_CELLS(4)` · `D803=2`)
3. ESP32가 `D802`(전압 `mV`), `D803`(판정 `1`/`2`) 먼저 기록
4. ESP32가 `D801` 완료 카운터 `+1` 기록
5. PLC가 결과 읽은 뒤 `D800 = 0` 리셋 → ESP32 대기 복귀

### 판정 NG 코드 (`ng_code`)

| 코드 | 라벨 | PLC `D803` | 의미 |
|---|---|---|---|
| `0` | `GOOD` | `1` | 선택된 셀 수(`4S`/`6S`) 합격 범위 통과 |
| `1` | `NG_LOW` | `2` | 하한 미만 저전압 (`4S < 14.40V`, `6S < 21.60V`) |
| `2` | `NG_HIGH` | `2` | 상한 초과 과전압 (`4S > 16.80V`, `6S > 25.20V`) |
| `3` | `NG_OPEN` | `2` | `1.00V` 미만 미접촉(2.0초 타임아웃 → `0V`) |
| `4` | `NG_CELLS` | `2` | `D807` 셀 수가 `0`, `4`, `6`이 아님 |
| `9` | `NG_SENSOR_ERR` | `2` | INA226 I²C 통신 오류 (`0V`) |

---

## 2. 실물 하드웨어 배선표 (`ESP32-32S 38P`, 3.3V 전용)

> ⚠️ **안전 주의:**
> 1. **노란 `WIZ550io`는 3.3V 전용**입니다(5V 연결 시 즉시 파손).
> 2. **빨간 `INA226 [SZH-MIN057]`**의 **초록 단자(`VIN`=`PACK+`, `GND`=`PACK-`)**에만 배터리를 연결하고, **파랑 단자(`VOUT`, `GND`)는 비워두세요.**

| 모듈 | 모듈 핀 (실크스크린) | ESP32-32S (38P) GPIO | 비고 |
|---|---|---|---|
| **INA226 (빨간 SZH-MIN057)** | `VCC / GND` | `3V3 / GND` | 3.3V 전원 |
| **INA226 (빨간 SZH-MIN057)** | `SDA / SCL` | `GPIO21 / GPIO22` | 무멈춤 SW-I2C 20kHz (`0x40`) |
| **WIZ550io (노란 보드)** | `J1: 3:MOSI / 4:MISO / 5:SCLK / 6:SCSn` | `GPIO23 / 19 / 18 / 5` | VSPI |
| **WIZ550io (노란 보드)** | `J1: 7,8:3V3D / 1,2:GND` | `3V3 / GND` | **3.3V 전용** |
| **WIZ550io (노란 보드)** | `J2: 2:RDY / 3:RSTn / 6:GND` | `GPIO16 / GPIO4 / GND` | 부팅 Ready 감지 및 하드웨어 리셋 |

- 상세 배선도는 [실물_배선도_CAD.html](실물_배선도_CAD.html) 참고.

---

## 3. 펌웨어 설정 수정 및 업로드 (`firmware/esp32_w5500_ina226/`)

합격 전압 범위(`4S: 14.40~16.80V`, `6S: 21.60~25.20V`)나 IP·번지를 바꿀 때는 `configs/config.json` 또는 웹 스테이션 `[05 펌웨어 설정]`에서 저장 후 `config.h`를 동기화합니다.

```powershell
# configs/config.json -> firmware/esp32_w5500_ina226/config.h 동기화
.\.venv\Scripts\python.exe scripts\generate_firmware_config.py
```

* **Arduino IDE 업로드:** `firmware/esp32_w5500_ina226/esp32_w5500_ina226.ino` 열기 → 라이브러리 `Ethernet` 설치 (`esp32` 보드 패키지 `ESP32 Dev Module`) → 업로드 (`COM` 포트 시리얼 모니터는 `9600 baud`).
* **시리얼 수동 명령 (`9600 baud`):** `4` (`4S` 측정) · `6` (`6S` 측정) · `READ` (실시간 전압) · `STATUS` (상태 JSON).

---

## 4. 웹 스테이션 · 시뮬레이터 · 테스트 실행

```bat
setup.bat
run_station.bat
```

브라우저에서 `http://127.0.0.1:8600` 열기:
* `[01 개요 · 실물 감시]`: 실물 ESP32(`192.168.3.85/status`) 실시간 전압·`Q03UDV` 연결 상태·`D804` 하트비트·`D801` 완료 카운터·`cells`/`D807` 조회 및 1초 자동감시
* `[02 시뮬레이터]`: 가상 전압 주입(`GOOD`, `NG_LOW`, `NG_HIGH`, `2초 타임아웃 0V/NG`, `D807` 셀 수 검증) 시뮬레이션
* `[04 PLC 연동]`: 로컬 `Mock PLC TCP Server` (`:5013`, `D800~D807` 8워드) 패킷 검사
* `[05 펌웨어 설정]`: IP · `Q03UDV` · `4S` 상하한 편집 및 `config.h` 동기화 (`6S` 상하한은 `configs/config.json`에서 조정)

```powershell
# 전체 테스트 실행
.\.venv\Scripts\pytest.exe tests -v

# CLI Mock PLC 서버 + 4S/6S 시뮬레이터 (명령: 4 | 6 | low | high | zero | badcell | q)
.\.venv\Scripts\python.exe src\voltage_plc_bridge.py --mock-plc-server --sim
```
