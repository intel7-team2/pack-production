# pack-production

인텔 과정 B 프로젝트의 **실물 팩 조립 라인** 저장소. PLC, 로봇(R1~R3), 비전으로
셀을 팩(4셀 또는 6셀)으로 조립하고 검사·분류한다.

지금은 `docs/`만 있다. 코드 폴더는 방향이 정해지면 추가한다.

## 관련 저장소

| 저장소 | 역할 |
|---|---|
| `digital-twin-a` | 2A 전공정 디지털 트윈 (셀 입고·검사·A/B/C 등급·셀 박스 포장) |
| `digital-twin-b` | 2B 후공정 디지털 트윈 |
| `pack-production` | 이 저장소. 실물 PLC·로봇·비전 팩 조립 라인 |
| `battery-db` | 전체 공통 DB (셀·팩·주문 이력) |

전공정에서 나온 **셀 박스**가 이 라인 R1의 셀 공급원이다.

## 문서

```
docs/
  README.md      이 문서
  process.md     공정 흐름, 스테이션별 동작, 판정 규칙, 미정 항목
  pack-line-report.html  팀 공유용 그림 위주 개요 (process.md와 같은 내용)
  robot-control.md       로봇 R1~R3 제어 작업 목록, PLC 신호, Indy7 파이썬 코드
  pack-tracking.md       팩 ID · 뚜껑 QR · 재작업 연결 설계 (12/17)
  hmi-plan.md            HMI 1~4 작업자 조작·표시 정리, 12/18~12/21 계획
  ng-sorting.md          NG 분류 기준과 비전 · PLC · 로봇 담당별 할 일 (12/20 확정)
  open-fixes.md          남은 일 모음: 첫 팩 전 · 촬영 전 · 발표 뒤 (12/19)
  ladder-fixes-1221/     GX Works2로 읽어 들일 래더 CSV와 넣는 방법 (12/19, 실물 전)
  hmi-changes-1221.md    HMI 화면·파트별로 바꿀 것 (12/21)
  hmi-audit-1219.md      HMI 점검: 에러가 어디까지 가는지, 버튼이 먹는지, 넣을 래더 (12/19)
  checklist-1221.md      실운전·촬영 체크리스트 (12/21)
```

- [CellPacktory 발표 자료](presentation/README.md) — 발표 초안, 스토리보드, 시연 촬영 계획
- [프로젝트 계획서 · 결과보고서](report/) — 한글(.hwp) 파일, 결과보고서는 12/23 최종본

## 규칙

- 문서는 `docs/`에만. 루트에 파일 늘리지 않기.
- PLC 디바이스 대역은 11/18 1차 협의 기준 로봇 프로젝트 **0~1999**
  (2A 2000~2999, 2B 3000~3999). 디바이스 종류(M·D·T·C)별 적용 범위는 아직 확인 중.
