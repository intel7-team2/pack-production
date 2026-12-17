# ROBOT — 로봇 제어 작업 현황 — 2026.12.03

R1~R3 로봇(뉴로메카 Indy7)을 파이썬으로 제어하는 코드를 모아 둔다. 로봇별 동작 단계, PLC 신호, 전체 코드 설계는 [docs/robot-control.md](../docs/robot-control.md)에 정리했다. 지금은 R1·R2·R3 세 대 모두 단독으로 움직이는 1단계 시험까지 실장비에서 확인했다(2026-12-04).

## 환경

- **로봇** — 뉴로메카 Indy7, Conty 3.3 (Indy Framework 3.x)
- **라이브러리** — `pip install neuromeka` 의 `IndyDCP3` (gRPC, 포트 20002). PLC 통신은 `pymcprotocol`(MC 프로토콜)로 할 예정이다.
- **로봇 IP** — R1 `192.168.3.7` (흡착), R2 `192.168.3.6` (그리퍼), R3 `192.168.3.5` (흡착). r1~r3.py는 `--robot`만 쓰면 이 IP로 연결한다.
- **흡착 (R1·R3)** — 컨트롤 박스 DO.2 하나로 ON = 흡착, OFF = 해제. R1·R3에서 확인(2026-12-04): DO.2 전환 정상, z +50 mm 왕복 정상 (R1 0.03 mm 안쪽 복귀).
  처음에 직선 이동을 시작하자마자 `Collision Detected: joint (5/6), Torque threshold`(op_state 8)로 멈췄다. 가속도를 100 → 30 %로 낮추고 Conty 툴 제원(질량 0.38 kg, 무게중심 Z)과 진공 호스 당김을 점검한 뒤 해결됐다.
- **그리퍼 (R2)** — 공압. 컨트롤 박스 DO0 = 열기, DO1 = 닫기. 두 신호는 항상 반대로 낸다. `set_do`에는 `True/False` 대신 `DigitalState.ON / OFF`를 넣는다(ON = 1, OFF = 0).

## 파일

| 파일 | 내용 |
|---|---|
| [common.py](common.py) | 공통 코드. PLC(MC 프로토콜)·Indy7·가짜 PLC/로봇, START→BUSY→DONE/ERROR 사이클, 결과 워드, 수동 버튼, 재개 처리. |
| [cell_scan.py](cell_scan.py) | R1 셀 QR 스캔 스테이션 (12/14). 카메라(D435 RGB·웹캠)를 스레드에서 계속 zxing-cpp로 디코딩하고 판정(ok / no_read / unknown_cell / duplicate / wrong_orientation). `check`: 라벨 붙인 32셀의 앞·뒤 라벨·방향 확인, `live`: 거리·조명 맞추기, `register`: battery-db 라벨 등록 이벤트. `r1.py --scan`이 쓴다. |
| [r1.py](r1.py) | R1 셀 투입(흡착 DO.2). .150 래더 번지(M0, X101, Y20)에 맞춤. 트레이 재고 복구, 흡착 중 멈춘 셀 재개, NG 지정(D401 = 2), 슬롯별 실제 트레이 칸(D410~D413)과 `logs/r1_events.jsonl` 기록(battery-db 이벤트 모양). `--hub <주소>`면 그 기록을 팩 라인 허브([bridge](../bridge/README.md))로 보낸다. 맨 위 설명에 .150 래더 추가 사항이 있다. |
| [r1_qr.py](r1_qr.py) | R1 단독 시험 (PLC 없이). 노랑·파랑 트레이(4×4)에서 번갈아 집어 카메라 앞에서 셀 QR을 읽고(RealSense RGB 1080p, zxing-cpp, 확대 판독), 색마다 Place 2자리(한 벌 4개)에 놓는다. 칸 간격은 트레이 1·4·13번 티칭으로 계산. Ctrl+C면 위로 빠진 뒤 HOME. 기록 `logs/r1_qr.jsonl`. |
| [r1_pick_place.py](r1_pick_place.py) | `r1_qr.py`에서 QR 판독만 뺀 것 (카메라 앞에는 들름). 좌표는 `r1_qr.py`에서 가져온다. |
| [r1_qr_plc.py](r1_qr_plc.py) | `r1_qr.py`의 .150 PLC 연동판 (**실물 시험 전**). 한 벌 끝의 Enter 대신 .150 START(M401)를 기다려 셀 4개(슬롯 A~D)를 넣고 DONE(M403)·결과 D401·슬롯별 트레이 칸 D410~D413을 쓴다. 운전 중 번지는 12/14 .150 래더의 M101. 좌표·카메라는 `r1_qr.py`에서 가져온다. 트레이 남은 칸은 `logs/r1_qr_plc_tray.json`에 저장. 셀마다 `logs/r1_events.jsonl`에 `pack.cell_placed`(QR = `phys_cell_id`)·`pack.cell_scan_failed`, `--hub URL`이면 팩 라인 허브로 보냄 (12/15, 기록 실패해도 사이클 계속). `--fake-*`로 돌리면 기록은 `logs/fake/`에 따로 (허브 스풀과 섞이지 않게). 트레이 칸 파일은 `--fake-robot`일 때만 따로 (실물 로봇이 집으면 칸은 실제로 빈다). `r1.py`는 기록은 같고, 트레이 재고 백업 `r1_tray_state.json`은 `--fake-plc`일 때 따로. |
| [r2.py](r2.py) | R2 뚜껑 덮기. .130 래더(M420~M424·D420, 인터록 M245, 파지 센서 M240, 자석 안착 M243, 매거진 D159)에 맞춤. 뚜껑을 든 채 멈추면 재개 때 바로 덮고, 놓은 뒤 멈추면 안착만 확인한다. 결과 D421. |
| [r3_gripper.py](r3_gripper.py) | 12/17 R3 새 버전 (그리퍼 DO0 열기 / DO1 닫기, 동시 ON 금지). D312 작업 코드: 101 GOOD · 102 FINAL-NG · 103 RETRY-NG 박스로, 201 = 팔레트 스택 → 컨베이어, RETRY-NG 하우징 → 그 팔레트. D_1~D_3 접근 금지선(전압 측정기)을 넘는 경로는 움직이기 전에 거부. 좌표는 아직 None (티칭 전). `--check`로 전 작업 경로 검사, `--fake-robot --fake-plc --demo-coords --code 101`로 PC 시험. 실물 확인 전까지 r3.py는 그대로 둔다. |
| [r3_dashboard.py](r3_dashboard.py) | R3 웹 펜던트 (http://127.0.0.1:8780, 화면은 [static/r3_dashboard.html](static/r3_dashboard.html)). neuromeka-digitaltwin 방식: 3D Indy7(같은 MDH 모델)과 셀, **누르고 있는 동안만** 움직이는 조그(직교·관절)와 위치 이동(접근/파지), **현재 위치 저장**(티칭 → `r3_points.json`), 그리퍼, 속도, STOP·RESET, 시험 작업, AUTO(PLC START 대기), PLC 신호 흐름·타임라인. **이 대시보드가 곧 R3 프로그램** (r3_gripper 운전 루프가 안에서 돎, 죽으면 3초 뒤 재시작) - `r3_gripper.py`·`r3.py`를 따로 켜지 않는다. "프로그램" 탭: 운전/대기/다시 시작, 마지막 작업, 이 PC에 따로 도는 R3 프로그램 감지·종료(있으면 자동 운전 거부). MANUAL로 시작. 실제 PLC에는 쓰지 않음. `--lan`이면 태블릿에서 (조작은 PIN). `--fake-robot --fake-plc`로 PC 시험 (티칭은 `logs/fake/`에만 저장). |
| [indy7_kin.py](indy7_kin.py) | Indy7 FK/IK (디지털 트윈에서 가져옴, 컨트롤러 FK와 0.1 mm 일치 확인). 시뮬레이션 팔, 관절 조그 금지 구역 검사, 다시 티칭한 점의 높이 한계 계산 |
| `r3_points.json` | 펜던트에서 다시 티칭한 점의 관절값 (없으면 `r3_gripper.py`의 TAUGHT_J 그대로). R3 PC에서 생김 - 커밋할지 정할 것 |
| [r3.py](r3.py) | R3 OK/NG 분류. 핸드셰이크(M440~M444·D440~D442)는 12/15부터 **.110** 래더에 있다 (`--plc` 기본값 .110, 포트 5012, 실물 사이클 시험 전). 판정 D312로 OK/NG 트레이 다음 칸에 놓고, 적재 수량을 복구한다(모르면 놓지 않음). 분류마다 `logs/r3_events.jsonl`에 `pack.sorted`(battery-db 이벤트 모양), `--hub URL`이면 팩 라인 허브로 보냄 (12/16, 실패해도 사이클 계속). `--fake-*` 기록과 `--fake-plc` 트레이 백업은 `logs/fake/`에 따로. |
| [indy7_step1.py](indy7_step1.py) | 1단계 단독 시험 (그리퍼, R2). 상태 출력 → 그리퍼 닫기·열기 → 현재 위치에서 z +50 mm 왕복(속도 10 %). 단계마다 Enter로 진행하고, 이동 중 Ctrl+C면 정지한다. |
| [indy7_step1_vacuum.py](indy7_step1_vacuum.py) | 1단계 단독 시험 (흡착, R1·R3). 상태 출력 → 흡착 ON·해제(DO.2) → z +50 mm 왕복. `--vac-di`로 진공 확인 DI도 읽는다. |

실행:

```
pip install neuromeka
python indy7_step1.py <로봇 IP>
```

실행 전 로봇 위 50 mm 안에 물건이 없는지, 비상정지 버튼이 손 닿는 곳에 있는지, Conty에서 대기 상태인지 확인한다.

## 1단계 시험 결과 (2026-12-04, 세 대 모두 완료)

| 로봇 | IP | 스크립트 | 툴 | z +50 mm 왕복 |
|---|---|---|---|---|
| R1 | 192.168.3.7 | `indy7_step1_vacuum.py` | 흡착 DO.2 정상 | 520.98 → 570.99 → 520.96 mm |
| R2 | 192.168.3.6 | `indy7_step1.py` | 그리퍼 닫기 DO1·열기 DO0 정상 | 520.78 → 570.79 → 520.70 mm |
| R3 | 192.168.3.5 | `indy7_step1_vacuum.py` | 흡착 DO.2 정상 | 정상 |

- 세 대 모두 연결 정상, `op_state` 대기 5·이동 중 6.
- 이동 완료는 `get_motion_data()`의 `is_target_reached`·`is_in_motion`으로 확인한다.

- 툴이 아래를 향할 때 자세는 약 (u, v, w) = (180, 0, 180)이다.
- 관절 (0, 0, −90, 0, −90, 0) 자세의 작업 좌표는 약 (349.6, −186.0, 520.8) mm다. `HOME` 후보로 쓸 수 있다.
- 첫 이동 전에는 `is_target_reached`가 False로 나온다. 이동 명령 뒤에는 정상으로 바뀐다.

## 다음 작업

1. **PLC 통신 시험** — GX Works2에서 MC 프로토콜 포트를 열고, 파이썬으로 D·M 번지를 읽고 써서 모니터 값과 맞춘다.
2. **핸드셰이크 번지 확정** — READY / START / BUSY / DONE / ERROR 번지를 정한다(제안: R1 M400~, R2 M420~, R3 M440~). R1 PLC(.150)는 지금 셀 4개 투입 완료를 `X1000`으로 받아 재이송하므로, 로봇 DONE을 이 조건에 연결한다([PLC(R1~R3)/R1](../PLC%28R1~R3%29/R1/README.md)).
3. **티칭** — Conty에서 TCP를 설정하고 R1 트레이·슬롯, R2 매거진·놓는 위치, R3 집는 위치·OK/NG 트레이 좌표를 잡는다.
4. **스테이션 코드** — `common.py`, `r1.py`, `r2.py`, `r3.py`를 이 폴더에 추가한다. 설계와 예시 코드는 [docs/robot-control.md](../docs/robot-control.md)의 "파이썬으로 로봇 움직이기"에 있다.
