# 팩 라인 브리지 (허브)

팩 라인의 입출력을 한곳에 모으는 파이썬 프로그램. PC 한 대에서

- 라인 PLC 6대(`.160`~`.110`)를 **모두 읽고**, 팔레트를 따라가며,
- 로봇(R1~R3)·비전(V1·V2)·전압 스테이션 프로그램이 보내는 **스테이션 보고**를 받아 그 팔레트에 붙이고,
- 모두 아웃박스 하나를 거쳐 battery-db로 보낸다. 라인 화면(웹)도 같이 띄운다.

표준 라이브러리만 쓴다 (Python 3.11 이상, 설치할 것 없음).

> **상태 (12/15):** 가짜 라인과 `ROBOT/r1.py --fake-plc --fake-robot --hub`로 시험했다. 실물 PLC 연결은 아직 안 해 봤다 (수집기용 MC 포트가 없음, 아래).
> **PLC에 쓰지 않는다.** 읽기 전용 (`read_only = true`). 래더·로봇·비전·HMI 번지는 그대로 둔다.
> **허브가 죽어도 라인은 돈다.** 로봇·비전은 PLC 핸드셰이크를 지금처럼 직접 하고, 허브에는 결과만 알린다 (아래 "왜 이 구조").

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
 PLC .160 ┐
 PLC .150 ┤                  ┌ 팔레트 추적 (tracker.py)  센서 순서로 팔레트 번호를 따라감
 PLC .140 ┼─ MC 3E (읽기) ─▶ 엔진 6개 ┤
 PLC .130 ┤   PLC마다 하나    └ 수집 (collect.py) ─ 아웃박스(SQLite) ─▶ battery-db API
 PLC .120 ┤                  라인 화면 · API (live.py)  http://127.0.0.1:8770/      ▲
 PLC .110 ┘                                                                   │
 로봇 R1~R3 · 비전 V1·V2 · 전압 ─ hub_client.py ─ POST :8771 (stations.py) ────┘
```

| 파일 | 내용 |
|---|---|
| `config/pack_line.toml` | PLC 6대, 태그(번지), 팔레트 구역, 수집 규칙, 알람. **번지는 여기서만 고친다** |
| `line.py` | PLC마다 엔진 하나. **PLC 하나가 끊겨도 나머지는 계속 읽는다** |
| `core.py`, `tags.py`, `devices.py`, `mc_proto.py` | 2A 브리지(digital-twin-a `bridge/`, `90d8ff5`)에서 가져옴 |
| `drivers/mc.py` | MC 3E 바이너리 클라이언트 (pymcprotocol 없이) |
| `tracker.py` | 팔레트 번호 (팩 번호를 쓰는 PLC가 없어서) |
| `collect.py` | 신호 엣지 → 이벤트 → 아웃박스 → `POST /events` |
| `stations.py` | 스테이션 보고 받기 (`:8771`): 팔레트에 붙이기, direct / attach, 중복·시계 보정 |
| `hub_client.py` | 스테이션 쪽 한 파일 클라이언트 (스풀 파일, 재전송, 하트비트) |
| `sim/fake_line.py` | 가짜 라인: PLC마다 MC 서버 + 팔레트 흐름 + 가짜 스테이션 보고 |
| `static/overview.html` | 라인 화면 |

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
| V2 | direct `pack.inspected`, `kind = lid_vision` | `.130` V2 번지 미확인 (V2 PC는 임시 PLC `.70`에 씀). 확정되면 규칙을 켜고 attach로 |
| VT | direct `pack.voltage` | `.120` 측정 번지 없음 |
| R2·R3 | 없음 (보내면 `station.report`) | `r2_lids.jsonl`·`r3_sorted.jsonl`은 이벤트 모양이 아니다 |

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

## 수집 규칙 (12/10, 12/15 스테이션 보고 반영)

| 이벤트 | 신호 | 상태 |
|---|---|---|
| `pack.identified` | `.150 X101` ↑ (트래커) | 켜짐 |
| `pack.inspected` 조립 | `.140 M461` ↑, 판정 `M121` | 켜짐 (12/9 확정 번지). V1 보고 attach |
| `pack.lidded` | `.130 M423` ↑, 결과 `D421` | 켜짐 (12/9 핸드셰이크) |
| `tray.loaded` +/− | `.110 M220`/`M221` ↑ | 켜짐 (트레이 QR이 없어 ID는 브리지가 만듦) |
| `alarm.*` | `.140`·`.130`·`.120` `M300`, 비전 타임아웃 | 켜짐 |
| `pack.cell_placed` | **R1 보고** (`r1.py --hub`). PLC 규칙 `.150 M403` ↑, `D410`~`D413`은 꺼 둠 | 켜짐: 보고에 `phys_cell_id`가 있다 |
| `pack.cell_scan_failed` · `pack.cell_rejected` | **R1 보고** | 켜짐 (PLC에는 없음) |
| `pack.inspected` 뚜껑 | **V2 보고**. PLC 규칙 `.130 M463`, `D256`은 꺼 둠 | 켜짐: V2 PC에 클라이언트를 넣으면 |
| `pack.voltage` | **전압 보고**. PLC 규칙 `.120 M134` ↑, `D158`은 꺼 둠 | 켜짐: 전압 스테이션에 클라이언트를 넣으면 |
| `pack.sorted` | `.110 M443` ↑, `D441` | **꺼짐**: R3 핸드셰이크 `.110`에 넣기 전 |

번지가 확정되면 `pack_line.toml`에서 태그를 고치고 규칙의 `enabled = false`를 지운다. 그 이벤트를 스테이션이 `direct`로 보내고 있으면 `direct`에서 빼고 `attach`로 바꾼다 (안 그러면 시작 거부).
가짜 라인에서는 전부 켜지고, 가짜 스테이션(R1·V1·V2·VT)도 보고한다. 스테이션과 겹치는 규칙만 꺼진다.

## 알려진 한계

- 비트가 스캔 주기(100 ms)보다 짧게 켜졌다 꺼지면 못 본다. HMI 순간 버튼(`.110 M220`/`M221` 트레이 교체 확인)이 얼마나 켜져 있는지 현장에서 확인할 것. 짧으면 래더에서 래치하거나 `main`의 `scan_ms`를 줄인다.
- 규칙 이벤트의 값(결과, 칸 번호)은 DONE 상승을 본 **다음 스캔**에서 읽는다. 로봇이 결과를 쓰고 바로 DONE을 켜도 한 스캔 안에서 순서가 어긋나지 않게.
- 수집기 MC 클라이언트(`mc_proto.py`)는 아직 실물 Q CPU에 붙여 보지 않았다. 첫 연결 때 PLC 하나에서 비트·워드·`X` 16진 번지 값을 GX Works2 모니터와 비교한다.

## 실물 연결 전에 필요한 것 (PLC 담당)

1. **PLC마다 수집기용 MC 포트 하나.** GX Works2 → 내장 이더넷 → 오픈 설정: TCP, MC 프로토콜, 바이너리. 로봇(5010~5012)·비전·전압 포트와 **따로**. 정해지면 `[[plc]]`마다 `port`를 적는다 (지금은 임시 5020).
2. 라인 PC가 `192.168.3.x`에 있을 것.
3. 쓰기 허가는 필요 없다 (읽기만).

## 시험

```powershell
py -3 -m unittest discover -s bridge/tests -t . -v
```

PLC·네트워크·DB 없이 돈다: MC 드라이버(실제 TCP로 가짜 PLC), PLC 하나 끊김, 같은 번지 다른 PLC, 팔레트 추적(놓침·유령·채터링·링크 끊김), 규칙(펼치기·맵·배율), 알람, API 전송(재전송·거절), 설정 파일, 가짜 라인 전체 흐름.

## 다음

- MES 작업 내려받기 (`D110` 작업 번호, `D100` 목표): 작업 선택 방식과 번지가 정해지면 쓰기를 켠다. battery-db `docs/erp-mes-line-map.md`.
- 비전 V1·V2, 전압 스테이션 프로그램에 `hub_client.py` 넣기 (각 브랜치 담당. 위 3줄).
- R2·R3 기록을 이벤트 모양으로 (`pack.lidded`·`pack.sorted`에 attach할 값: 자석 안착, 놓은 칸).
- PLC 버퍼 (수집 PC가 꺼졌을 때): battery-db `docs/pack-collection.md` 5절.
