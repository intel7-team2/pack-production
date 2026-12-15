# V2 비전 (뚜껑) — AI 에이전트용 안내

이 브랜치(`vision-v2`)는 실물 팩 조립 라인의 한 스테이션 프로그램이다. 라인 전체 저장소: [pack-production `main`](https://github.com/intel7-team2/pack-production/blob/main/AGENTS.md).
이 파일의 원본은 pack-production `docs/station-agents/vision-v2/AGENTS.md` (고칠 때 같이).

허브 설정에서 V2는 **attach** (12/15 `.130` 번지 확정): 판정 원본은 PLC(`.130` `M463` 완료, `D256` 1 PASS / 2 NG, `D257` NG 코드)이고,
이 보고는 그 이벤트에 PLC에 없는 값(세부 NG 사유, 신뢰도, 증거 사진 경로)만 붙인다. PLC 번지에 쓰는 값과 보고 값이 다르면 PLC 쪽이 맞는 것으로 본다.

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
           hub = HubClient(args.hub, "V2", "logs/v2_events.jsonl", info={"script": "vision_plc_bridge.py"}).start()
       except Exception as e:
           print(f"[HUB] 준비 실패, 허브 없이 진행: {e}", flush=True)
   ```
   종료할 때 `hub.stop()`도 `try`로.
3. `src/vision_plc_bridge.py`에서 PLC에 결과·DONE을 쓴 **다음 줄**에 (판정 `try` 밖):
   ```python
   if hub:
       try:
           hub.report("pack.inspected", {"result": "OK" if <PASS> else "NG", "ng_code": int(ng),
                                         "confidence": <판정 신뢰도 또는 생략>, "evidence": <NG 사진 경로 또는 생략>})
       except Exception as e:
           print(f"[HUB] {e}", flush=True)
   ```
4. 토큰은 환경 변수 `$env:PACK_HUB_TOKEN` (허브 담당에게 받음). 파일·커밋에 쓰지 않는다. 허브 주소도 커밋하지 않는다 (`--hub`로만).
5. 시험: 허브 없이 `--hub http://127.0.0.1:9` (아무것도 없는 주소)로 돌려 **판정·PLC 동작이 그대로인지** 확인한다.
   허브와 같이: pack-production에서 `py -3 -m bridge --config bridge/config/pack_line.toml --fake` → `--hub http://127.0.0.1:8771` → <http://127.0.0.1:8771/stations>에 `V2`이 online.

모르는 것(번지, 허브 설정의 station 이름, 필드 이름)은 추측하지 말고 사람에게 묻는다. 허브 쪽 설정은 pack-production
[`bridge/config/pack_line.toml`](https://github.com/intel7-team2/pack-production/blob/main/bridge/config/pack_line.toml) `[[stations.station]]`.

## 확인할 것

- NG 사진·로그 저장이 판정 `try` 안에 있으면 V1과 같은 문제다 (기록 실패 → NG). 저장은 따로 `try/except`.
- 12/15 `.130` 확정 번지: `M462` 트리거 · `M463` 완료 · `M464` BUSY · `M465` 하트비트(1Hz) · `M466` 준비 · `M122` PASS · `D256` 종합 판정 · `D257` NG 코드. 프로그램이 이 번지를 쓰는지 확인한다.
- 결과(`D256`·`D257`·`M122`)를 **먼저** 쓰고 `M463`(완료)을 마지막에 켠다. 완료를 먼저 켜면 PLC·허브가 이전 판정을 읽는다.
- `.130`의 5020 포트는 이 PC가 쓴다. 허브는 5021을 따로 쓴다 (포트를 바꾸면 `.130` 담당에게 알린다).
