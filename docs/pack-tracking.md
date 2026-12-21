# 팩 추적 · 재작업 연결 (12/17 설계안)

팩 하나가 라인에 들어와서 박스에 담길 때까지, 그리고 재작업으로 다시 들어올 때 기록이 어떻게 한 팩으로 묶이는지 정리한다.
**상태:** R3 쪽 보고는 구현됨 (`feat/r3-gripper-pendant`). 브리지 규칙 · DB 스키마 · V2 뚜껑 QR 판독은 아직 안 함 (아래 "할 일").
관련: [process.md](process.md) 공정 · [bridge/README.md](../bridge/README.md) "팔레트 추적" · battery-db `docs/schema.md` "팩 라인 이벤트".

## 원칙

1. **첫 구간에서 ID를 정하고, 뒤 구간 기록은 그 ID에 붙인다.** 구간마다 ID를 새로 읽을 필요는 없다.
   R1 입구에서 브리지가 팩 번호(`R<run>-PK<n>`)를 만들고, 뒤 구간 이벤트는 "그 시각 그 구역에 있던 팩"에 붙는다 (선입선출, `entity = "zone:…"`).
2. **센서 순서만 믿는 구간은 밀릴 수 있다.** 센서 하나를 놓치면 그 뒤 팩들이 한 칸씩 밀린다. 브리지는 놓침·유령을 세서 보여 주고(`A-TRK-01`), 추측으로 고치지 않는다.
   라인이 비면 RESET. 그래서 **ID를 실물에서 읽을 수 있는 곳에서는 읽어서 확인**한다 (지금은 V2 뚜껑 QR 한 곳).
3. **라인을 떠나는 팩에는 실물 ID가 붙어 있어야 한다.** 박스에 담긴 뒤로는 센서 순서가 없다. 그래서 **양품은 뚜껑 QR이 제품 시리얼**이다.
4. 라인 독립 원칙 그대로: QR을 못 읽거나 허브가 꺼져도 라인은 돈다. 잃는 것은 연결 기록뿐이고, 못 이은 것은 "미연결"로 남긴다.

## ID

| ID | 어디서 생기나 | 무엇에 쓰나 |
|---|---|---|
| 팩 번호 `R<run>-PK<n>` | 브리지, R1 입구 센서 (`pack.identified`) | 라인 안에서 모든 이벤트를 묶는 키. 재투입되면 **새 번호** |
| 실물 셀 ID (`phys_cell_id`) | 셀 옆면 QR, R1 스캔 | 어느 셀이 어느 팩 몇 번 칸에 (`pack.cell_placed`) |
| **뚜껑 QR** (`lid_id`) | 뚜껑 옆면 라벨 (R2 매거진에 넣기 전에 붙임), **V2가 읽음** | 팩 번호 ↔ 제품 시리얼. 양품의 출하 ID |
| R3 박스 칸 (`box`, `slot`) | R3 `pack.sorted` | 박스 안 위치. RETRY-NG는 재투입 때 어느 팩을 꺼냈는지 찾는 데 씀 |
| 박스 회차 (선택) | DB, `r3.box_count`(비움)마다 +1 | "GOOD 박스 12번에 든 팩 4개" 같은 출하 단위 |

팔레트(지그) QR은 **안 붙이는 안**으로 간다 (12/17 논의). 센서 밀림이 자주 보이면 그때 팔레트 QR을 R1·V1에서 읽는 것을 다시 본다.

## 흐름과 이벤트

```
R1 입구   pack.identified            → PK n 생성
R1        pack.cell_placed ×4        → PK n 의 칸마다 실물 셀 ID       (R1 보고)
V1        pack.inspected (조립)      → PK n  + cells (칸별), fill (RETRY 팩의 빈 칸·필요한 셀)
R2        pack.lidded                → PK n
V2        pack.inspected (최종)      → PK n  + lid_id (뚜껑 QR)       ← 새로 넣을 것
전압      pack.voltage               → PK n
R3        pack.sorted                → PK n  + box, slot, job_code    (R3 보고 attach, 규칙 12/19 켬)
          r3.box_count               → 박스 비움 / 수량 수정 (칸 기록이 여기서 새로 시작)
          r3.refeed (201)            → 꺼낸 RETRY-NG 칸 (box retry_ng, slot)
R1 입구   pack.identified            → PK m (재투입된 하우징)  →  PK m.rework_of = PK n
```

### 양품 · 최종 NG

- V2가 뚜껑 QR을 읽으면 `PK n ↔ lid_id`를 묶는다. 이벤트를 새로 만들지 않고, V2 보고가 이미 attach하는 `pack.inspected`(최종, `.130 M463`) payload에 `lid_id`를 넣는다 (한 이벤트는 한 곳에서만).
- R3 `pack.sorted`가 `PK n`에 `box`·`slot`을 붙인다. 양품은 `lid_id`로 찾을 수 있고, 그 팩의 셀은 `pack.cell_placed`로 따라간다.
- 뚜껑이 없는 NG(V1 NG, R2 NG 통과분)는 `lid_id`가 없다. 박스 칸 + 팩 번호로만 남는다. 불량 기록으로는 충분하다고 본다.

### 재작업 (RETRY-NG → 201 → 다시 R1)

1. **넣을 때:** `pack.sorted`가 `PK n`에 `box = retry_ng, slot = k`를 남긴다. R3는 칸 1 → 4 순서로 채운다.
2. **꺼낼 때:** 201은 맨 마지막에 넣은 칸부터 꺼낸다. `r3.refeed`에 `box = retry_ng, slot = k`(꺼낸 칸)가 남는다.
3. **DB가 찾는다:** 그 박스가 마지막으로 비워진(`r3.box_count`) 뒤 `retry_ng` 칸 `k`에 들어간 `pack.sorted` → `PK n`.
   셀은 `PK n`의 `pack.cell_placed`.
   **허브도 바로 찾는다 (12/21, `bridge/retry_box.py`):** V1이 M467(빈 칸만 NG) 팩에 `fill`(V1 칸 A~D와 들어가야 할 셀 `pos`/`neg`)을 보내고,
   허브는 `pack.sorted`(retry_ng, 칸 k) 때 그 팩과 `fill`을 칸 k에 기억한다. `r3.refeed`(칸 k)가 오면 그 이벤트에
   `refeed_of`(팩 ID `R<run>-PK<n>`, 박스는 런을 넘어 남으므로 넣을 때의 런으로. 런을 모르면 `#n`), `refeed_pallet`(`#n`), `fill`(+ `orientation` 1/2, `v1_to_r1`을 설정하면 `r1_slot`), `refeed_check`, `refeed_what`(한 줄 설명)을 붙이고
   `GET /retry-box`(`:8770`)에 보여 준다. `r3.box_count`(손으로 고침)는 수량보다 위 칸을 지우고 남은 칸은 `by_hand`(확인 필요)로 둔다.
   허브 기억은 재시작해도 남는다. 규칙이 제때 못 가져간 V1·R3 보고(따로 나간 station.report)의 칸 정보도 쓴다. 라인은 이 값을 기다리지 않는다: R1·작업자 참고용이고, 다시 V1이 검사한다.
   `refeed_check`: `ok` / `by_hand` / `no_v1_slots`(V1 칸 정보 없음) / `no_record`(그 칸에 들어간 기록 없음).
4. **다시 들어오면:** 201 다음 R1 입구의 `pack.identified` → `PK m`. `PK m.rework_of = PK n`, 재작업 횟수 = `PK n`의 횟수 + 1.
5. **재작업이 V2까지 통과하면** 그 뚜껑 QR을 `PK m`에 묶는다. 제품 시리얼 → `PK m` → `PK n`으로 첫 시도 이력까지 따라간다.

"201 다음 R1 입구 팩 = 재투입 팩"은 **201은 주문이 없을 때만 돈다**(작업자가 새 팔레트를 올리지 않음)는 전제에 기댄다.
그 사이에 다른 팔레트가 들어오면 틀린다. 그래서 `r3.refeed` 뒤 첫 `pack.identified`가 아래 조건을 넘으면 연결하지 않고 "미연결 재투입"으로 남긴다.
- `r3.refeed`와 R1 입구 사이 다른 `pack.identified`가 있음
- 허용 시간(예: 컨베이어 이동 시간 × 3) 초과

## 기록이 틀어지는 경우

| 경우 | 영향 | 처리 |
|---|---|---|
| 센서 놓침·유령 | 그 뒤 팩 번호가 밀림 | 브리지 `A-TRK-01` 알람 · RESET. V2 뚜껑 QR로 양품은 확인 가능 |
| 박스를 손으로 비우거나 수량을 고침 | 칸 → 팩 지도가 틀어짐 | `r3.box_count`(펜던트·HMI 모두, 수동 중에도 보냄)에서 그 박스 지도를 새로 시작 |
| 박스에서 손으로 하나만 꺼냄 | DB는 모름 | 박스를 비웠다고 기록(`비웠음`)하고 남은 팩은 다시 넣지 않는다. 운영 규칙으로 막는다 |
| RETRY-NG 하우징을 손으로 R1에 올림 | `r3.refeed` 없음 → 연결 안 됨 | 미연결 재투입. 필요하면 화면에서 수동 연결 (나중) |
| 뚜껑 QR 미판독 | 양품인데 시리얼 없음 | V2 보고에 `lid_read = false`. 팩은 그대로 흐름 (라인 독립). 출하 전 수동 스캔으로 보완 |
| 재투입 하우징의 셀을 R1이 다시 스캔 | 같은 셀이 두 팩(`PK n`, `PK m`)에 → R1 `duplicate` 판정 | **아래 "정할 것" 1번**. 재작업 팩(`rework_of` 있음)은 직전 팩의 셀이면 중복이 아니게 해야 함 |

## 할 일 (누가)

| 할 일 | 어디 | 상태 |
|---|---|---|
| R3: 박스 칸 · 꺼낸 칸 · 박스 비움 보고 (`pack.sorted`, `r3.refeed`, `r3.box_count`), 운전 중만 허브로 | `ROBOT/r3_dashboard.py` | **됨** (12/17) |
| `.110 pack.sorted` 규칙 켜기 (R3 보고가 attach) | `bridge/config/pack_line.toml` | **됨** (12/19), 실물 확인 전 |
| V2: 뚜껑 QR 판독 → 최종 `pack.inspected` 보고에 `lid_id`, `lid_read` | `vision-v2` 브랜치 (V2 담당) | 안 함 |
| 뚜껑 라벨: 크기·위치·내용 (셀 라벨처럼 ID 문자열만, 1.5 cm 이상) · 매거진에 넣기 전 부착 | 현장 | 안 함 |
| DB: 팩 ↔ `lid_id` 별칭, `rework_of`, 재작업 횟수, R3 박스 칸 지도 (박스 회차) | battery-db | 안 함 |
| V1: RETRY 팩의 빈 칸·필요한 셀 보고 (`cells`, `fill`) | `vision-ai` `src/vision_plc_bridge.py` `hub_payload` | **됨** (12/21), 실물 확인 전 |
| 허브: RETRY-NG 칸 → 팩 → 빈 칸 기억, `r3.refeed`에 붙이기, `GET /retry-box` | `bridge/retry_box.py` | **됨** (12/21). V1 칸 → R1 칸 번호(`v1_to_r1`) 현장 확인 필요 |
| 재투입 연결 (refeed → 다음 `pack.identified`) | DB 수집 쪽 (권장) 또는 브리지 트래커 | 안 함. 아래 "정할 것" 3번 |
| R1: 재작업 팩의 셀 재스캔을 `duplicate`로 막지 않기 | `ROBOT/cell_scan.py` 판정 + DB | 정할 것 1번 뒤 |

## 정할 것

1. **재투입 하우징의 셀:** 셀이 그대로 들어 있는가, R1이 빼고 새로 넣는가, 빈 칸만 채우는가 (process.md "빈 자리 재작업 경로"와 같은 질문). 셀 이력을 `PK m`이 이어받는지가 여기서 정해진다.
2. **RETRY-NG에 뚜껑이 덮인 팩이 오는가** (전압 NG → 재작업이면 뚜껑 있음). 뚜껑이 있으면 첫 시도 때 이미 `lid_id`가 생긴다. 그 뚜껑을 재사용하면 `lid_id`가 두 팩에 → DB는 "마지막 통과 팩"에 묶는다.
3. **재투입 연결을 어디서:** DB 수집(이벤트 로그에서 계산, 나중에 다시 계산 가능) 권장. 브리지는 지금처럼 번호만 매긴다.
4. 박스 회차(출하 단위)를 DB에 둘지.
