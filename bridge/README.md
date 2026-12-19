# 팩 라인 브리지 (허브)

팩 라인의 입출력을 한곳에 모으는 파이썬 프로그램. PC 한 대에서

- 라인 PLC 5대(`.150`~`.110`)를 **모두 읽고**, (`.160` 입구 컨베이어는 12/15부터 안 써서 뺐다) 팔레트를 따라가며,
- 로봇(R1~R3)·비전(V1·V2)·전압 스테이션 프로그램이 보내는 **스테이션 보고**를 받아 그 팔레트에 붙이고,
- 모두 아웃박스 하나를 거쳐 battery-db로 보낸다. 라인 화면(웹)도 같이 띄운다.

표준 라이브러리만 쓴다 (Python 3.11 이상, 설치할 것 없음).

> **상태 (12/15):** 가짜 라인과 `ROBOT/r1.py --fake-plc --fake-robot --hub`로 시험했다. 실물 PLC 연결은 아직 안 해 봤다 (수집기용 MC 포트가 없음, 아래).
> **PLC에 쓰지 않는다.** 읽기 전용 (`read_only = true`). 래더·로봇·비전·HMI 번지는 그대로 둔다.
> **허브가 죽어도 라인은 돈다.** 로봇·비전은 PLC 핸드셰이크를 지금처럼 직접 하고, 허브에는 결과만 알린다 (아래 "왜 이 구조").

## 라인 독립 원칙 (12/15, 모든 작업의 전제)

라인은 **PLC·센서·스테이션 핸드셰이크만으로** 돈다. 허브·DB·기록·화면은 덧붙인 기능이다.
허브 PC가 꺼져도, 랜선이 빠져도, DB가 죽어도, 파이썬이 예외를 던져도 라인은 그대로 돌아야 한다.
잃는 것은 **기록의 빈칸**이지 **생산**이 아니다.

| 층 | 무엇 | 꺼지면 |
|---|---|---|
| 1. 바탕 (필수) | PLC 래더, 센서, 컨베이어, 스토퍼, HMI | 라인 정지 (원래 그렇다) |
| 2. 스테이션 제어 (필수) | 로봇 PC ↔ PLC 핸드셰이크 (`r1.py`·`r2.py`·`r3.py`), 비전·전압 판정 → PLC 결과 | 그 스테이션만 멈춤. PLC는 ERROR·하트비트 끊김으로 알고 **스토퍼를 잡고 알람** (팔레트를 판정 없이 통과시키지 않는다) |
| 3. 덧붙임 (선택) | 이 허브, `hub_client.py`, 이벤트 기록 파일, battery-db, Grafana, 라인 화면 | **아무것도 멈추지 않는다.** 기록만 빈다 |

지킬 것 (코드 리뷰·에이전트 작업 때 확인):

1. **허브는 PLC에 쓰지 않는다.** `read_only = false`는 드라이버가 거부한다 (`drivers/__init__.py`). 래더가 허브 값(작업 번호, 확인 비트, 하트비트)을 기다리게 만들지 않는다.
2. **3층은 2층을 기다리게 하지 않는다.** 스테이션 프로그램에서 허브·DB 호출은 `hub_client.report()`처럼 파일에 한 줄 쓰고 바로 돌아오는 것만. 네트워크 호출을 로봇·카메라 루프 안에서 직접 하지 않는다.
3. **3층의 실패는 삼킨다.** 기록 파일이 잠겨도(엑셀로 열어 둠), 디스크가 차도, 허브 주소가 틀려도 예외가 사이클 밖으로 나가지 않는다 (`HubClient`, `r1.py log_event`). `--hub`를 빼고 돌려도 똑같이 동작해야 한다.
4. **수집기 MC 포트는 따로.** 로봇·비전·전압이 쓰는 포트를 허브와 같이 쓰지 않는다 (Q 시리즈 TCP 포트 하나 = 클라이언트 하나). 허브가 포트를 잡고 있어서 로봇이 못 붙는 일이 없게.
5. **PLC 쪽 요구 (래더 담당):** 2층 PC가 꺼졌을 때를 래더가 안다. 로봇은 START 뒤 DONE이 안 오면 시간 초과 → ERROR 처리, 비전·전압은 하트비트 비트가 끊기면 알람 + 스토퍼 유지. 수동·시험 모드(`X1000` 등)로 PC 없이 한 사이클을 돌릴 수 있어야 한다.
6. **PLC에 기록 버퍼를 만들더라도** 링 버퍼로 덮어쓴다. PLC가 PC의 읽음 확인을 기다리지 않는다.

## 실행

```powershell
# 집에서: 가짜 PLC 6대 + 팔레트가 9초마다 하나씩 지나감. DB로는 안 보냄
py -3 -m bridge --config bridge/config/pack_line.toml --fake

# 라인에서: 실물 PLC
py -3 -m bridge --config bridge/config/pack_line.toml
```

저장소 루트(`pack-production/`)에서 실행한다. 라인 화면: <http://127.0.0.1:8770/>

DB로 보내려면 키를 환경 변수로 (파일·저장소에 쓰지 않는다). 키가 없으면 이벤트는 아웃박스(`bridge/logs/`)에만 쌓였다가 키를 넣고 다시 켜면 나간다.
**라인 연동 시험 이벤트는 운영 DB로 보내지 않는다** (battery-db 규칙, 팩 반영 `13`은 아직 `battery_test`만). 시험 때 보낼 주소는 DB 담당에게 받는다. 키 없이 돌리면 아웃박스에만 남으니 그게 기본이다.

```powershell
$env:BATTERY_API_URL = 'https://<API 도메인>'
$env:BATTERY_API_KEY = '<write:pack 키>'
```

## 구조

```
 PLC .150 ┐                  ┌ 팔레트 추적 (tracker.py)  센서 순서로 팔레트 번호를 따라감
 PLC .140 ┼─ MC 3E (읽기) ─▶ 엔진 5개 ┤
 PLC .130 ┤   PLC마다 하나    └ 수집 (collect.py) ─ 아웃박스(SQLite) ─▶ battery-db API
 PLC .120 ┤                  라인 화면 · API (live.py)  http://127.0.0.1:8770/      ▲
 PLC .110 ┘                                                                   │
 로봇 R1~R3 · 비전 V1·V2 · 전압 ─ hub_client.py ─ POST :8771 (stations.py) ────┘
```

| 파일 | 내용 |
|---|---|
| `config/pack_line.toml` | PLC 5대, 태그(번지), 팔레트 구역, 수집 규칙, 알람. **번지는 여기서만 고친다** |
| `line.py` | PLC마다 엔진 하나. **PLC 하나가 끊겨도 나머지는 계속 읽는다** |
| `core.py`, `tags.py`, `devices.py`, `mc_proto.py` | 2A 브리지(digital-twin-a `bridge/`, `90d8ff5`)에서 가져옴 |
| `drivers/mc.py` | MC 3E 바이너리 클라이언트 (pymcprotocol 없이) |
| `tracker.py` | 팔레트 번호 (팩 번호를 쓰는 PLC가 없어서) |
| `collect.py` | 신호 엣지 → 이벤트 → 아웃박스 → `POST /events` |
| `stations.py` | 스테이션 보고 받기 (`:8771`): 팔레트에 붙이기, direct / attach, 중복·시계 보정 |
| `hub_client.py` | 스테이션 쪽 한 파일 클라이언트 (스풀 파일, 재전송, 하트비트) |
| `outbox.py` | DB가 거절한 이벤트 보기·다시 보내기: `py -3 -m bridge.outbox list` / `retry`. 끝난 run의 거절분은 `logs/dead_run*.jsonl` |
| `check_tags.py` | 설정 번지를 최신 래더 스냅숏(`PLC(R1~R3)/`)과 비교: `py -3 -m bridge.check_tags`. 래더를 바꾸면 실행 |
| `sim/fake_line.py` | 가짜 라인: PLC마다 MC 서버 + 팔레트 흐름 + 가짜 스테이션 보고 |
| `static/overview.html` | 라인 화면 |
| `static/data.html` · `stats.py` | 데이터 화면 `/data`: 생산량, 양품률, 공정별 작업 시간, 전압, 팩 이력. 아웃박스를 읽기만 한다. 생산량·양품률·판정은 `pack.sorted`, 전압은 `pack.voltage` 규칙이 켜져 있어야 나온다 |

## 스테이션 보고 (`stations.py`, `hub_client.py`)

PLC에는 핸드셰이크 비트와 결과 워드만 있다. 스테이션 프로그램은 더 안다: R1은 셀마다 QR(`phys_cell_id`)과 버린 셀,
V1·V2는 NG 사유(`ng_code`)·신뢰도·증거 사진, 전압 스테이션은 실제 mV. 이것을 허브로 보낸다.

```
 r1.py ──┐ logs/r1_events.jsonl                     ┌ direct  그 이벤트의 원본 (R1 cell_placed, V2, 전압)
 비전 V1 ┼─ hub_client.py ─ POST :8771 ─▶ 허브 ──────┼ attach  PLC 엣지 이벤트에 값만 붙임 (V1 ng_code ...)
 비전 V2 ┤   (스풀 파일 → 끊겨도 이어서)              └ 그 외   station.report (event_log에만)
 전압    ┘                                            ↓ 그 시각 zone의 팔레트 → 아웃박스 → battery-db
```

| 스테이션 | 역할 (`[[stations.station]]`) | 왜 |
|---|---|---|
| R1 | direct `pack.cell_placed`, `pack.cell_scan_failed`, `pack.cell_rejected`, `phys_cell.registered` | `phys_cell_id`·`scan_attempts`는 PLC에 없다. PLC `cell_placed` 규칙은 꺼 둔다 |
| V1 | `pack.inspected`(조립) 규칙에 attach | 판정 원본은 `.140 M461`·`M121`. 보고는 `ng_code` 101~103, `confidence`, `evidence` |
| V2 | `pack.inspected`(뚜껑) 규칙에 attach (12/15) | 판정 원본은 `.130 M463`·`D256`·`D257` (12/15 확정). 보고는 세부 NG 사유·증거 사진 |
| VT | 없음 (보내면 `station.report`) | 12/15: ESP32가 `.120`에 직접 씀 (`D801` 완료 카운터, `D802` mV, `D803` 판정). PC가 중간에 없어서 `pack.voltage`는 PLC 규칙 |
| R2 | 없음 (`r2.py --hub`가 `pack.lidded`를 보내면 `station.report`) | 12/16: `r2_events.jsonl`은 이벤트 모양. 원본은 `.130` `pack.lidded` 규칙(`M423`↑ · `D421`, 켜짐)이라 R2를 direct로 두지 않는다 |
| R3 | 없음 (`r3.py --hub`가 `pack.sorted`를 보내면 `station.report`) | 12/16: `r3_events.jsonl`은 이벤트 모양. 분류 원본은 `.110` `pack.sorted` 규칙(`M443`↑ · `D441`)으로 둔다 (12/19 켬). 한 이벤트는 한 곳에서만이라 R3를 direct로 두지 않는다 |

- **한 이벤트는 한 곳에서만.** 켜진 규칙과 같은 (이벤트, station_code)를 `direct`에 두면 브리지가 시작하지 않는다. DB에 두 번 들어가는 것을 막는다.
- **팔레트:** 보고가 일어난 시각에 그 스테이션 `zone`에 있던 팔레트 (트래커가 구역별 이력을 둔다). 스테이션 자체 팩 번호는 `station_pack_ref`로 남는다. 팔레트가 없으면 추측하지 않고 `pack_missing`.
- **시계:** 클라이언트가 보낸 시각(`sent_at`)과 받은 시각의 차이만큼 `occurred_at`을 옮긴다. 스테이션 PC 시계가 틀려도 맞는 팔레트에 붙는다.
- **attach:** PLC DONE 상승 뒤 `attach_wait_ms`(3초)까지 보고를 기다린다 (스테이션이 온라인일 때만). 가장 가까운 보고(`attach_window_ms` 5초 안)의 키를 붙이고, PLC 값과 다르면 `station_<키>`로 둘 다 남긴다. 아무 규칙도 안 가져간 보고는 `hold_s`(30초) 뒤 `station.report`(`unmatched = true`)로 따로 보낸다.
- **중복·내구성:** 보고는 `report_id`로 한 번만 들어가고, 보고와 이벤트는 같은 SQLite 트랜잭션에 저장된다. 클라이언트는 마음대로 다시 보내도 된다.
- **보안:** 기본은 `127.0.0.1`. 다른 PC에서 보내려면 `[stations] host = "0.0.0.0"`과 `$env:PACK_HUB_TOKEN` (없으면 시작하지 않는다). 브라우저 요청(Origin 헤더)은 받지 않는다.

스테이션 쪽 (`hub_client.py` 한 파일, 표준 라이브러리만. 비전·전압 PC에는 이 파일만 복사):

```python
from hub_client import HubClient
hub = HubClient("http://<허브 PC>:8771", "V1", "logs/v1_events.jsonl").start()
# 판정을 PLC에 쓴 바로 뒤에
hub.report("pack.inspected", {"result": "NG", "ng_code": 102, "confidence": 0.91, "evidence": str(jpg_path)})
```

- `report()`는 스풀 파일에 한 줄 쓰고 바로 돌아온다. 네트워크 때문에 멈추거나 예외를 내지 않는다.
- 이미 battery-db 이벤트 모양으로 기록하는 프로그램은 그 파일을 스풀로 주면 된다: `python r1.py ... --hub http://<허브 PC>:8771`.
- 처음 켤 때 스풀에 있던 줄(지난 시험)은 보내지 않는다 (`from_start=True`면 보냄). 어디까지 보냈는지는 `<스풀>.hub-offset`.
- 5초마다 하트비트. 라인 화면 API `GET /stations`(`:8770`, `:8771` 둘 다)에 온라인·보낸 수·시계 차이·대기 수.

### 왜 이 구조 (12/15)

| 방식 | 장점 | 단점 |
|---|---|---|
| **허브 (이것)**: 스테이션이 PLC 핸드셰이크를 직접, 허브는 모으기만 | 허브가 죽어도 라인이 돈다. 스테이션을 따로 시험할 수 있다. 공장 SCADA·MES 수집과 같은 구조 | PLC에 닿는 프로그램이 여럿 (각자 MC 포트) |
| 게이트웨이: 모든 PLC 입출력을 허브가 대신 | 번지가 한곳 | 로봇 핸드셰이크가 허브 하나에 매인다 (멈추면 라인 정지, 지연 추가) |
| 한 프로세스: 로봇·비전·수집을 모두 안에 | 배포가 단순 | 로봇·카메라·GPU가 한 PC에 있어야 하고, 하나가 죽으면 다 멈춤 |

나중에 MQTT 같은 브로커를 쓰게 되면 `hub_client.py`의 보고 모양 그대로 토픽으로 옮길 수 있다.

## 라인 그림

라인 화면 맨 위. PLC 값 그대로 0.5초마다 다시 그린다.

- 컨베이어(출력이 켜지면 움직임), 센서(초록 = 켜짐), 스토퍼, 로봇·비전·전압 측정기의 BUSY/DONE과 마지막 결과, HMI 자리, 팔레트 번호.
- 구간을 누르면 그 PLC 카드로 내려간다. PLC가 끊긴 구간은 흐리게 + 구간 이름 옆에 `OFFLINE`.
- 배치는 `pack_line.toml`의 `[diagram]`. 12/10 스케치 기준 개략도라 실제 컨베이어 개수·위치와 다를 수 있다. 태그 이름만 쓰므로 번지가 바뀌어도 그림은 안 고쳐도 된다. 없는 이름을 쓰면 브리지가 시작하지 않는다.
- 결과 글자(`result_map`)는 로봇 코드·HMI 메모 기준 (R1 `1` 완료, 비전1 `1` PASS / `0` NG, R2 `1` 덮음, R3 `1` OK, `2` NG). 비전2 `D256`은 쓰는 곳이 확인되지 않아 숫자 그대로.

## 팔레트 추적

팩 번호(`D200`·`D250`·`D300`)를 쓰는 PLC도, 팔레트 QR도 아직 없다. 그래서 브리지가 번호를 매긴다.

- R1 하우징 센서(`.150 X101`)가 켜지면 새 팔레트 `#n` → `pack.identified`.
- 다음 구역 센서가 켜지면 앞 구역의 가장 오래된 팔레트가 넘어온다 (선입선출).
- 이벤트는 그 구역에 있는 팔레트에 붙는다 (`entity = "zone:v1"`). DB에서는 `R<run>-PK<n>`.
- 센서를 놓치면 번호가 밀린다. 숨기지 않고 센다: **놓침**(다음 센서가 못 본 팔레트), **유령**(앞이 비었는데 센서가 켜짐).
- 손으로 팔레트를 빼거나 넣었으면: 라인을 비우고 화면의 **구역 비우기**.
- QR 판독이 되면 그 구역에서 QR 값으로 바꾼다.
- 12/17 설계안: 팔레트 QR 없이, V2가 읽는 **뚜껑 QR**을 팩 번호의 별칭(제품 시리얼)으로. 재작업은 R3 `r3.refeed`의 칸으로 이전 팩과 잇는다. [docs/pack-tracking.md](../docs/pack-tracking.md)

## 수집 규칙 (12/10, 12/15 스테이션 보고 · PLC 점검 반영)

| 이벤트 | 신호 | 상태 |
|---|---|---|
| `pack.identified` | `.150 X101` ↑ (트래커) | 켜짐 |
| `pack.inspected` 조립 | `.140 M461` ↑, 판정 `M121` | 켜짐 (12/9 확정 번지). V1 보고 attach |
| `pack.lidded` | `.130 M423` ↑, 결과 `D421` | 켜짐 (12/9 핸드셰이크) |
| `tray.loaded` +/− | `.110 M220`/`M221` ↑ | 켜짐 (트레이 QR이 없어 ID는 브리지가 만듦). HMI R1이 `.110`에 직접 쓰는 비트라 **R1 HMI 연결 전까지 안 켜짐** |
| `alarm.*` | `.140`·`.130`·`.120` `M300`, 비전 타임아웃, `.130` R2 알람 `M307`·`M308`·`M517`·`M518`, **로봇 ERROR** (R1 `M404`, R3 `M444`, 에러 코드 뜻을 알람 글에 붙임. R2는 래더가 코드별로 래치한 `M307`·`M308`·`M518`), **시험 우회 스위치** (`.140 M506`, `.130 M505`·`M507`·`M508`, 경고 MEDIUM), **팔레트 추적 끊김** `A-TRK-01` (브리지가 놓침·유령을 보면 올리고 RESET 때 내림) | 켜짐. 우회가 켜진 동안 지나간 팩은 판정·뚜껑이 없으니 DB에서 알람 시간과 맞춰 본다 |
| `pack.cell_placed` | **R1 보고** (`r1.py --hub`). PLC 규칙 `.150 M403` ↑, `D410`~`D413`은 꺼 둠 | 켜짐: 보고에 `phys_cell_id`가 있다 |
| `pack.cell_scan_failed` · `pack.cell_rejected` | **R1 보고** | 켜짐 (PLC에는 없음) |
| `pack.inspected` 뚜껑 | `.130 M463` ↑, 판정 `D256` (1 PASS / 2 NG), NG 코드 `D257`. V2 보고 attach | 켜짐 (12/15 확정 번지) |
| `pack.voltage` | `.120 D801` **값이 바뀔 때** (`when = "~vt.esp_count"`), `D802` mV, `D803` 판정 | **켜짐** (12/19, 허브로 실물 확인 전) |
| `pack.sorted` | `.110 M443` ↑, `D441` → `job_code` 그대로, `result` OK/NG, `destination` good/ng/rework. 201(재투입)은 건너뜀 | **켜짐** (12/19, 허브로 실물 확인 전) |
| `station.cycle` | `[[collector.cycle]]` 스테이션마다 시작 ↑ (로봇 BUSY, 비전 트리거, 전압 실린더) → 완료 ↑ | 켜짐 (12/15). `cycle_ms` 작업 시간, `interval_ms` 완료 간격, `pallet_no`. MES 계획 대비 실적용 (battery-db `14_mes_plan.sql`). 14가 없으면 DB는 `event_log`에만 둔다. `PACK-VT`는 꺼 둠 (완료 `M134`가 아직 5초 타이머) |

규칙 `when`: `"tag"` 0→1, `"!tag"` 1→0, `"~tag"` 워드 값이 바뀔 때 (완료 카운터. 허브 시작·재연결 직후의 값은 이벤트가 아니다).

번지가 확정되면 `pack_line.toml`에서 태그를 고치고 규칙의 `enabled = false`를 지운다. 그 이벤트를 스테이션이 `direct`로 보내고 있으면 `direct`에서 빼고 `attach`로 바꾼다 (안 그러면 시작 거부).
가짜 라인에서는 전부 켜지고, 가짜 스테이션(R1·V1·V2)도 보고한다. 스테이션과 겹치는 규칙만 꺼진다.

## 알려진 한계

- 비트가 스캔 주기(100 ms)보다 짧게 켜졌다 꺼지면 못 본다. HMI 순간 버튼(`.110 M220`/`M221` 트레이 교체 확인)이 얼마나 켜져 있는지 현장에서 확인할 것. 짧으면 래더에서 래치하거나 `main`의 `scan_ms`를 줄인다.
- 규칙 이벤트의 값(결과, 칸 번호)은 DONE 상승을 본 **다음 스캔**에서 읽는다. 로봇이 결과를 쓰고 바로 DONE을 켜도 한 스캔 안에서 순서가 어긋나지 않게.
- 수집기 MC 클라이언트(`mc_proto.py`)는 아직 실물 Q CPU에 붙여 보지 않았다. 첫 연결 때 PLC 하나에서 비트·워드·`X` 16진 번지 값을 GX Works2 모니터와 비교한다.

## 실물 연결 전에 필요한 것 (PLC 담당)

1. **PLC마다 수집기용 MC 포트 하나.** GX Works2 → 내장 이더넷 → 오픈 설정: TCP, MC 프로토콜, 바이너리. 로봇(5010~5012)·비전·전압(5013) 포트와 **따로**.
   12/15: `.110` 5020 열림. `.120`·`.140`·`.150` 5020으로 열 예정. `.130`은 5020을 비전2가 써서 허브는 **5021** (`[[plc]] r2`의 `port`, 담당이 열고 확정). 번호가 다르면 그 `[[plc]]`에 `port`만 적는다.
2. 라인 PC가 `192.168.3.x`에 있을 것.
3. 쓰기 허가는 필요 없다 (읽기만). 허브는 PLC에 쓰지 않는다 (위 "라인 독립 원칙").

## 시험

```powershell
py -3 -m unittest discover -s bridge/tests -t . -v
```

PLC·네트워크·DB 없이 돈다: MC 드라이버(실제 TCP로 가짜 PLC), PLC 하나 끊김, 같은 번지 다른 PLC, 팔레트 추적(놓침·유령·채터링·링크 끊김), 규칙(펼치기·맵·배율), 알람, API 전송(재전송·거절), 설정 파일, 가짜 라인 전체 흐름.

## 다음

- MES 계획 대비 실적: 첫 실물 운전(12/16~17)의 `station.cycle`로 표준 시간을 잡는다. 시작 신호가 래더에 없는 곳(R1 `M402`, R3 `M442` 실물 미시험)은 `interval_ms`만 남는다. battery-db `docs/mes-plan.md`.

- MES 작업 내려받기 (`D110` 작업 번호, `D100` 목표): **허브가 PLC에 쓰는 방식은 하지 않는다** (라인 독립 원칙). HMI에서 넣고 허브는 읽기만 하는 쪽이 기본. 꼭 내려보내야 하면 팀 결정 후, 래더가 그 값 없이도 도는(지난 값 유지) 조건으로. battery-db `docs/erp-mes-line-map.md`.
- 비전 V1·V2, 전압 스테이션 프로그램에 `hub_client.py` 넣기 (각 브랜치 담당). 브랜치별 에이전트 안내: `docs/station-agents/`.
- R2·R3 기록은 이벤트 모양이 됐다 (12/16). 남은 것: `pack.lidded`·`pack.sorted` 규칙에 attach할지 (자석 안착, 놓은 칸).
- PLC 버퍼 (수집 PC가 꺼졌을 때): battery-db `docs/pack-collection.md` 5절. 덮어쓰는 링 버퍼로만 (PLC가 PC를 기다리지 않게).
