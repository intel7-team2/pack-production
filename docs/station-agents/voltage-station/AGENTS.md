# 전압 측정 스테이션 (Track B) — AI 에이전트용 안내

이 브랜치(`voltage-station`)는 실물 팩 조립 라인의 한 스테이션 프로그램이다. 라인 전체 저장소: [pack-production `main`](https://github.com/intel7-team2/pack-production/blob/main/AGENTS.md).
이 파일의 원본은 pack-production `docs/station-agents/voltage-station/AGENTS.md` (고칠 때 같이).

**12/15 변경:** ESP32가 `.120` PLC에 직접 쓴다 (MC `192.168.3.120:5013`). PC가 측정 경로에 없다.
허브는 `.120`을 읽어 `pack.voltage`를 만든다 (`D801`이 바뀔 때 `D802` mV, `D803` 판정). **이 브랜치 프로그램이 허브로 `pack.voltage`를 보내지 않는다**
(같은 이벤트를 두 곳에서 보내면 허브가 시작을 거부한다).

## 라인 독립 원칙 (가장 먼저, 모든 변경에 적용)

라인은 **PLC·센서·스테이션 핸드셰이크만으로** 돈다. 이 스테이션 프로그램의 PLC 핸드셰이크(트리거 → BUSY → 결과 → DONE, 하트비트)는
라인의 일부다. 허브 보고, 기록 파일, DB, 화면은 **덧붙인 기능**이라 꺼지거나 실패해도 아무것도 멈추거나 바꾸면 안 된다.
잃는 것은 기록의 빈칸이지 생산이 아니다. 자세히: [pack-production `bridge/README.md` "라인 독립 원칙"](https://github.com/intel7-team2/pack-production/blob/main/bridge/README.md).

- 기록·보고가 실패해도 **판정 결과와 PLC 핸드셰이크는 그대로** 나간다. 기록 실패가 OK를 NG로 바꾸면 안 된다.
- 트리거 루프 안에서 허브·DB로 네트워크 호출을 직접 하지 않는다. `hub.report()`(파일에 한 줄 쓰고 바로 돌아옴)만.
- 허브 관련 코드는 전부 `try/except`로 감싸고 출력만 한다. `--hub`를 빼고 돌려도 지금과 똑같이 동작해야 한다.
- PLC 번지·핸드셰이크 순서를 허브 때문에 바꾸지 않는다. 허브는 PLC를 읽기만 하고 쓰지 않는다.
- PC가 꺼지면 PLC가 하트비트 끊김으로 알고 스토퍼를 잡는다 (래더 담당 확인 사항). 판정 없이 통과시키지 않는다.

## ESP32 ↔ `.120` 약속 (12/15 `.120` 담당 점검)

| 번지 | 쓰는 쪽 | 내용 |
|---|---|---|
| `D800` | PLC | 측정 트리거 |
| `D801` | ESP32 | 완료 카운터 (측정 하나 끝날 때마다 +1). **허브는 이 값이 바뀌는 것을 이벤트로 본다** |
| `D802` | ESP32 | 팩 전압 **mV 정수** (battery-db 단위) |
| `D803` | ESP32 | 판정 1 GOOD, 2 NG |
| `D804` | ESP32 | 하트비트 (PLC가 끊김을 감시) |

- 순서: `D802`·`D803`을 먼저 쓰고 **마지막에** `D801`을 올린다 (허브와 PLC가 새 값을 읽도록).
- 번지나 순서를 바꾸면 `.120` 담당과 pack-production `bridge/config/pack_line.toml`(`vt.esp_*` 태그, `pack.voltage` 규칙)을 같이 고친다.
- `.120` 래더는 아직 가상 측정(`T2` 5초) + 판정 고정 1. ESP32 연결 때 이 약속으로 바뀌고, 그 뒤 허브의 `pack.voltage` 규칙을 켠다.

## PC 프로그램 (`voltage_plc_bridge.py` 등)

- 실운전 측정 경로에 PC를 넣지 않는다. PC 프로그램은 설정·진단·시험용 (mock PLC, 시리얼 모니터).
- PC가 PLC에 측정값을 쓰는 모드를 실운전에 쓰게 되면 사람에게 먼저 확인한다 (ESP32와 같은 번지에 두 곳이 쓰게 된다).
- 허브 보고(`hub_client.py`)는 **넣지 않는다**. ESP32가 PLC에 주지 않는 값(셀별 전압 등)을 꼭 남겨야 하면 사람과 정한 뒤 `pack.voltage`가 아닌 이벤트 이름으로 (허브에서는 `station.report`로 남는다).

모르는 것(번지, 순서, 펌웨어 동작)은 추측하지 말고 사람에게 묻는다. 허브 쪽 설정: [`bridge/config/pack_line.toml`](https://github.com/intel7-team2/pack-production/blob/main/bridge/config/pack_line.toml).

## 확인할 것

- PC 모드에서 `db_callback=db.insert_measurement`(로컬 DB 저장)가 PLC 전송보다 먼저 실패하면 PLC가 결과를 못 받는지 확인한다.
  로컬 저장도 덧붙인 기능이다: 실패해도 PLC 전송은 나가야 한다 (`try/except`로 감싸거나 PLC 전송 뒤로).
- ESP32 펌웨어: Wi-Fi·LAN이 끊겨도 다시 붙고, 하트비트(`D804`)는 측정과 상관없이 계속 올린다. 펌웨어가 멈추면 PLC가 하트비트로 알아야 한다.
