# 전압 측정 스테이션 (Track B) — AI 에이전트용 안내

이 브랜치(`voltage-station`)는 실물 팩 조립 라인의 한 스테이션 프로그램이다. 라인 전체 저장소: [pack-production `main`](https://github.com/intel7-team2/pack-production/blob/main/AGENTS.md).
이 파일의 원본은 pack-production `docs/station-agents/voltage-station/AGENTS.md` (고칠 때 같이).

허브 설정에서 VT는 **direct** `pack.voltage`: `.120`에 측정값 번지가 없어서 이 보고가 원본이다.

## 라인 독립 원칙 (가장 먼저, 모든 변경에 적용)

라인은 **PLC·센서·스테이션 핸드셰이크만으로** 돈다. 이 스테이션 프로그램의 PLC 핸드셰이크(트리거 → BUSY → 결과 → DONE, 하트비트)는
라인의 일부다. 허브 보고, 기록 파일, DB, 화면은 **덧붙인 기능**이라 꺼지거나 실패해도 아무것도 멈추거나 바꾸면 안 된다.
잃는 것은 기록의 빈칸이지 생산이 아니다. 자세히: [pack-production `bridge/README.md` "라인 독립 원칙"](https://github.com/intel7-team2/pack-production/blob/main/bridge/README.md).

- 기록·보고가 실패해도 **판정 결과와 PLC 핸드셰이크는 그대로** 나간다. 기록 실패가 OK를 NG로 바꾸면 안 된다.
- 트리거 루프 안에서 허브·DB로 네트워크 호출을 직접 하지 않는다. `hub.report()`(파일에 한 줄 쓰고 바로 돌아옴)만.
- 허브 관련 코드는 전부 `try/except`로 감싸고 출력만 한다. `--hub`를 빼고 돌려도 지금과 똑같이 동작해야 한다.
- PLC 번지·핸드셰이크 순서를 허브 때문에 바꾸지 않는다. 허브는 PLC를 읽기만 하고 쓰지 않는다.
- PC가 꺼지면 PLC가 하트비트 끊김으로 알고 스토퍼를 잡는다 (래더 담당 확인 사항). 판정 없이 통과시키지 않는다.

## 허브에 결과 보내기 (12/15 제안, pack-production PR #3)

팩 라인 허브가 PLC 6대를 읽고, 스테이션 보고를 받아 팔레트에 붙여 battery-db로 보낸다. 이 스테이션은 PLC가 모르는 값만 보고한다.

1. pack-production `main`의 [`bridge/hub_client.py`](https://github.com/intel7-team2/pack-production/blob/main/bridge/hub_client.py)를 이 저장소 `src/hub_client.py`로 **그대로** 복사한다 (표준 라이브러리만, 설치 없음). 고치지 않는다. 바뀌면 다시 복사.
2. 실행 옵션 `--hub URL` (기본 없음)을 추가한다. 있을 때만:
   ```python
   hub = None
   if args.hub:
       try:
           from src.hub_client import HubClient
           hub = HubClient(args.hub, "VT", "logs/vt_events.jsonl", info={"script": "voltage_plc_bridge.py"}).start()
       except Exception as e:
           print(f"[HUB] 준비 실패, 허브 없이 진행: {e}", flush=True)
   ```
   종료할 때 `hub.stop()`도 `try`로.
3. 측정·판정 후 PLC로 결과(`D200`~)를 보낸 **다음**에 (`inspect_and_dispatch` / `run_cycle` 결과 `m`을 받은 곳):
   ```python
   if hub:
       try:
           hub.report("pack.voltage", {"pack_voltage_mv": round(m["voltage_v"] * 1000), "result": m["judge"],
                                       "cells": <4 또는 6>, **({"ng_reason": m["ng_label"]} if m["judge"] != "OK" else {})})
       except Exception as e:
           print(f"[HUB] {e}", flush=True)
   ```
   단위는 battery-db 규칙대로 **mV 정수**. `judge` 값이 `OK`/`NG`가 아니면 맞춰서 보낸다.
4. 토큰은 환경 변수 `$env:PACK_HUB_TOKEN` (허브 담당에게 받음). 파일·커밋에 쓰지 않는다. 허브 주소도 커밋하지 않는다 (`--hub`로만).
5. 시험: 허브 없이 `--hub http://127.0.0.1:9` (아무것도 없는 주소)로 돌려 **판정·PLC 동작이 그대로인지** 확인한다.
   허브와 같이: pack-production에서 `py -3 -m bridge --config bridge/config/pack_line.toml --fake` → `--hub http://127.0.0.1:8771` → <http://127.0.0.1:8771/stations>에 `VT`이 online.

모르는 것(번지, 허브 설정의 station 이름, 필드 이름)은 추측하지 말고 사람에게 묻는다. 허브 쪽 설정은 pack-production
[`bridge/config/pack_line.toml`](https://github.com/intel7-team2/pack-production/blob/main/bridge/config/pack_line.toml) `[[stations.station]]`.

## 확인할 것

- `db_callback=db.insert_measurement`(로컬 DB 저장)가 PLC 전송보다 먼저 실패하면 PLC가 결과를 못 받는지 확인한다.
  로컬 저장도 덧붙인 기능이다: 실패해도 PLC 전송은 나가야 한다 (`try/except`로 감싸거나 PLC 전송 뒤로).
