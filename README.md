# 🔋 Battery Vision Station · V1 (상단 셀 극성)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-2.5.1%20CUDA%2012.1-EE4C2C?style=for-the-badge&logo=pytorch&logoColor=white)
![YOLOv8n](https://img.shields.io/badge/YOLOv8n-Ultralytics-0B2545?style=for-the-badge&logo=yolo&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Web%20Station-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![PLC](https://img.shields.io/badge/PLC-MELSEC--Q%20MC%203E%20Binary-E60012?style=for-the-badge)

배터리 팩 **상단 4셀·6셀 극성 검사(V1)** 전용 프로젝트입니다. V1 PC에서 돌립니다.
사진 촬영 · 라벨링 · `YOLOv8n` 학습 · 판정 테스트 · `MELSEC-Q` PLC 연동을 웹 화면 하나에서 합니다.

| 브랜치 | 프로젝트 | 검사 | PC |
|---|---|---|---|
| **`vision-ai`** (이 브랜치) | `pack-production-vision-ai` | V1 상단 셀 극성 (YOLOv8n) | V1 PC (GPU) |
| `vision-v2` | `pack-production-vision-v2` | V2 측면 뚜껑 (OpenCV 3-ROI, AI 없음) | V2 PC |

---

## 1. 판정 방식

- **카메라**: 상단 90° (RealSense D435 RGB, 02탭·05탭 [카메라 선택]에서 고름, `1280×720`, Windows 기본 카메라 방식 `msmf`)
- **모델**: YOLOv8n 검출, 3 클래스 `0: pos` · `1: neg` · `2: empty`
- **4셀**: 검출 4개를 시계방향 A(좌상) → B(우상) → C(우하) → D(좌하)로 정렬해 기준 `[neg, pos, neg, pos]` (= 화면에서 `[A−, B+, C−, D+]`, 12/16 현장에서 정상 팩으로 확인)과 비교. A~D는 화면 위치라 팩이 90° 돌아가 들어오면 정상 팩도 NG 102가 된다
  - 기준은 `configs/config.json`의 `v1.expected_cw`
- **6셀**은 화면 위 A B C (− + −), 아래 F E D (+ − +)입니다. 좌상단부터 시계방향으로 `v1.expected_cw_6`과 비교합니다.
- **자동 구분**은 V1 고정 카메라에서 흰 케이스 폭과 2행 × 2열 또는 3열의 셀 위치를 함께 확인합니다. 케이스 폭이 영상 높이의 50~67%면 4셀, 73~88%면 6셀입니다. 한 열이 통째로 빠져도 6셀 케이스에서 4개만 검출되면 NG입니다. 카메라 높이·화각·조명·케이스 변경 시 두 규격의 실물로 다시 확인하세요.

| 결과 | `.140` M121 | NG 코드 (허브 보고) |
|---|---|---|
| PASS | 1 | 0 |
| 셀 빠짐(빈 칸), 셀 수·배열 불일치 또는 케이스 구분 실패 | 0 | 101 |
| 극성 반대 | 0 | 102 |
| 신뢰도 < `conf_thresh` (0.85) | 0 | 103 |
| 시스템 오류 | 0 | 999 |

어느 자리가 왜 NG인지는 05탭 기록의 `사유`에 나옵니다 (예: `셀 빠짐: D(왼쪽 아래) / 극성 반대: A(왼쪽 위)`). 둘 다면 코드는 101입니다.

**카메라 선택**: 같은 D435가 2대라 번호만으로는 구분되지 않아, 고른 카메라를 USB 장치 경로(`cameras.v1.device_path`)로 기억합니다.
재부팅으로 번호가 바뀌어도 같은 카메라가 열리고, 그 카메라가 없으면 다른 카메라로 넘어가지 않고 오류를 냅니다.
경로는 USB 포트에 묶여 있으니 **포트를 옮기면 다시 선택**하세요.

카메라를 새로 열면 자동 화이트밸런스가 자리 잡을 때까지(약 6~7초) 기다렸다가 찍습니다.
색이 덜 잡힌 파란 사진으로 오판정하던 문제를 막기 위한 것입니다. 웹 화면에서는 3분 동안 안 쓰면 카메라를 놓습니다.

---

## 2. 데이터셋 (git에 포함)

`datasets/v1_cell_polarity/` — 라벨까지 끝난 사진이 저장소에 들어 있습니다.

| 분할 | 사진 | pos | neg | empty | 빈 레일 (배경) |
|---|---|---|---|---|---|
| train | 163 | 297 | 240 | 87 | 7 |
| val | 49 | 76 | 81 | 39 | 0 |

- 라벨은 `scripts/auto_label_v1.py`로 자동 생성한 뒤 눈으로 검수했습니다.
- 빈 레일 사진은 빈 라벨 파일(`.txt` 0바이트)로 "아무것도 없음"을 학습합니다. 감사(audit)에서 정상으로 셉니다.
- 학습 결과 (2026-12-11): Precision 0.995 · Recall 1.0 · mAP50 1.0 · pos↔neg 혼동 0 → 합격 기준 통과

---

## 3. 설치 (처음 1회)

```powershell
git clone -b vision-ai https://github.com/intel7-team2/pack-production.git pack-production-vision-ai
cd pack-production-vision-ai
.\setup.ps1
```

- GTX 1050 (2GB, Pascal `sm_61`) 호환을 위해 `torch 2.5.1+cu121`로 고정 설치합니다.
- `.venv`, PyTorch, `ultralytics`, OpenCV, `pymcprotocol`, FastAPI, 사전학습 가중치 `models/pretrained/yolov8n.pt`가 준비됩니다.
- GPU 없는 PC에서 테스트만 할 때: `.\setup.ps1 -CpuOnly`

**학습된 모델(`models/v1_cell_polarity_best.pt`)은 git에 없습니다.** 다른 PC에서는
기존 PC의 `models` 폴더를 복사하거나, 아래 03탭에서 다시 학습하면 됩니다 (데이터셋은 저장소에 있음).

---

## 4. 실행

`run_line.bat` 더블클릭 → http://127.0.0.1:8500

| 탭 | 하는 일 |
|---|---|
| 01 홈 | GPU · 패키지 · 모델 · 데이터셋 수량 확인 |
| 02 사진 올리기 · 박스 그리기 | 카메라 선택(화면 보고 고르기), 실시간 화면으로 촬영, 업로드, 브라우저 라벨러 (`pos`/`neg`/`empty`), AI 자동 예측, 데이터셋 감사 |
| 03 AI 모델 학습시키기 | 버튼 한 번으로 학습 (`fliplr=0, flipud=0` 고정), Loss/mAP 그래프, 합격 기준 판정 |
| 04 사진 판정 테스트 | 샘플 · 업로드 · 카메라 사진으로 판정(M121)·NG 코드 확인 |
| 05 라인 시운전 · PLC | PLC IP · 포트 · 번지 설정, 보낸 값과 PLC에서 다시 읽은 값 비교, 판정 전송 기록(`logs/plc_history.jsonl`), 가상 PLC 연습, NG 증거 로그 |

코드를 바꾼 뒤에는 스테이션을 껐다가 다시 켜야 반영됩니다.

### 스크립트 (화면 대신 쓸 때)

```powershell
.\.venv\Scripts\python.exe scripts\list_cameras.py              # 카메라 번호 찾기 (--dshow: DirectShow로)
.\.venv\Scripts\python.exe scripts\capture_dataset.py --split train
.\.venv\Scripts\python.exe scripts\auto_label_v1.py --preview out  # 라벨 없는 사진 자동 라벨 (--overwrite, --dry-run)
.\.venv\Scripts\python.exe scripts\check_dataset.py             # 데이터셋 감사
.\.venv\Scripts\python.exe scripts\train_v1.py                  # 학습
.\.venv\Scripts\python.exe scripts\eval_v1.py                   # 평가
.\.venv\Scripts\python.exe src\vision_plc_bridge.py --mock-cam --mock-plc   # 가상 PLC (1 입력 = 트리거)
.\.venv\Scripts\python.exe src\vision_plc_bridge.py                          # 실제 라인
```

---

## 5. PLC 주소 (`.140`, 12/15 번지표)

`configs/config.json` · MC Protocol 3E Binary · PLC `192.168.3.140` · 원본: pack-production `main`의 `PLC(R1~R3)/R2/192.168.3.140/2026-12-15/PLC140_IO_HMI_1215.md`

| 항목 | 번지 | 방향 |
|---|---|---|
| 촬영 트리거 | M460 | PLC → 비전 |
| 판정 (1 PASS, 0 NG) | M121 | 비전 → PLC, 완료 전에 |
| 재작업 NG (셀 빠짐만 있을 때 1 → R3 RETRY-NG) | M467 | 비전 → PLC |
| 판정 완료 | M461 | 비전 → PLC |
| 하트비트 (1초 토글, 5초 변화 없으면 `.140` 알람 M519) | M465 | 비전 → PLC |
| 포트 | 아직 1027 | `.140` 오픈 설정에서 비전1용 번호 확인 필요 |

- 핸드셰이크: `M460` ON → 촬영·판정 → **`M121` 먼저** → `M461` ON → PLC가 `M460` OFF → `M461`·`M121` OFF
- `.140`은 `M461`·`M121`을 엣지가 아니라 값으로 읽는다. 그래서 PLC에 붙을 때마다 `M461`·`M121`을 먼저 0으로 쓴다 (끊김·재시작 뒤 남은 완료로 다음 팩이 지난 판정을 받지 않게)
- BUSY·준비 비트와 결과 워드는 `.140`에 없다. 설정에 없으면 쓰지 않는다
- 1초 주기 하트비트, PLC 끊기면 1→2→4→5초 간격으로 재접속

### 허브 보고 (선택)

이 PC의 사용자 환경 변수 두 개로 켠다. 없으면 허브 없이 똑같이 동작한다. 주소와 토큰은 커밋하지 않는다.

| 환경 변수 | 값 |
|---|---|
| `PACK_HUB_URL` | `http://<허브 PC>:8771`. 05 탭에서 실제 라인으로 시작할 때 `--hub`로 넘긴다 (가상 PLC·샘플 사진 연습은 보고하지 않음) |
| `PACK_HUB_TOKEN` | 허브 담당에게 받은 토큰 |

바꾼 뒤에는 스테이션 창을 닫고 `run_line.bat`을 다시 실행한다. 확인: `<허브 주소>/stations`에서 `V1`이 online.

---

## 6. 폴더

```text
configs/     config.json
datasets/    v1_cell_polarity/ (data.yaml, train/, val/)  ← git 포함
models/      pretrained/yolov8n.pt, v1_cell_polarity_best.pt, archive/  ← git 제외
src/         judges.py, dataset_tools.py, camera_utils.py, camera_live.py, vision_plc_bridge.py
scripts/     train_v1.py, eval_v1.py, auto_label_v1.py, check_dataset.py, capture_dataset.py, list_cameras.py, generate_samples.py
station/     app.py (FastAPI), static/index.html
samples/v1/  합성 샘플 3장 (UI 확인용 그림이라 실사 모델에서는 NG 103이 정상)
tests/       pytest
```

git 제외: `models/*.pt`, `models/v1_training_report.json`, `runs/`, `logs/`, `.venv/`

## 7. 테스트

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```
