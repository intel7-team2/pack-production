# V1 비전 (윗면 셀 극성) — AI 에이전트용 안내

이 브랜치(`vision-ai`)는 실물 팩 조립 라인의 한 스테이션 프로그램이다. 라인 전체 저장소: [pack-production `main`](https://github.com/intel7-team2/pack-production/blob/main/AGENTS.md).
이 파일의 원본은 pack-production `docs/station-agents/vision-ai/AGENTS.md` (고칠 때 같이).

허브 설정에서 V1은 **attach**: 판정 원본은 PLC(`.140`)의 V1 결과이고, 이 보고는 그 이벤트에 값(`ng_code`, `confidence`, `evidence`, 칸별 `cells`, RETRY-NG 팩의 `fill`)만 붙인다.
`fill`(빈 칸과 들어가야 할 셀)은 허브가 RETRY-NG 박스 칸과 묶어 두었다가 201 재투입 때 꺼낸다 (pack-production `bridge/retry_box.py`).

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
           hub = HubClient(args.hub, "V1", "logs/v1_events.jsonl", info={"script": "vision_plc_bridge.py"}).start()
       except Exception as e:
           print(f"[HUB] 준비 실패, 허브 없이 진행: {e}", flush=True)
   ```
   종료할 때 `hub.stop()`도 `try`로.
3. `src/vision_plc_bridge.py`에서 `write_result_then_done(plc, devs, r, ng)` **다음 줄**에 (판정 `try` 밖, PLC에 결과를 쓴 뒤):
   ```python
   if hub:
       try:
           hub.report("pack.inspected", {"result": "OK" if r == RES_PASS else "NG", "ng_code": int(ng),
                                         "confidence": <판정 신뢰도 또는 생략>, "evidence": <log_ng가 쓴 jpg 경로 또는 생략>})
       except Exception as e:
           print(f"[HUB] {e}", flush=True)
   ```
   `occurred_at`은 비워 두면 지금 시각 (DONE 직후라 맞다).
4. 토큰은 환경 변수 `$env:PACK_HUB_TOKEN` (허브 담당에게 받음). 파일·커밋에 쓰지 않는다. 허브 주소도 커밋하지 않는다 (`--hub`로만).
5. 시험: 허브 없이 `--hub http://127.0.0.1:9` (아무것도 없는 주소)로 돌려 **판정·PLC 동작이 그대로인지** 확인한다.
   허브와 같이: pack-production에서 `py -3 -m bridge --config bridge/config/pack_line.toml --fake` → `--hub http://127.0.0.1:8771` → <http://127.0.0.1:8771/stations>에 `V1`이 online.

모르는 것(번지, 허브 설정의 station 이름, 필드 이름)은 추측하지 말고 사람에게 묻는다. 허브 쪽 설정은 pack-production
[`bridge/config/pack_line.toml`](https://github.com/intel7-team2/pack-production/blob/main/bridge/config/pack_line.toml) `[[stations.station]]`.

## 지금 코드에서 원칙에 어긋나는 곳 (12/15 확인, 고칠 것)

- `log_ng(...)`(NG 사진·JSON 저장)가 판정 `try` 안에 있다. 디스크가 차거나 폴더가 잠기면 예외 → `r, ng = RES_NG, NG_SYSTEM_ERR`로
  **기록 실패가 판정을 NG로 바꾼다.** `log_ng`를 자기 `try/except`로 감싸서 실패해도 `r, ng`가 그대로 가게 한다.
