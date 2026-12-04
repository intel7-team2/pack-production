# 🔋 Battery Vision AI Station (v8.0 · 안 1 확정 · v9 목업 반영)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-2.5.1%20CUDA%2012.1-EE4C2C?style=for-the-badge&logo=pytorch&logoColor=white)
![YOLOv8n](https://img.shields.io/badge/YOLOv8n-Ultralytics-0B2545?style=for-the-badge&logo=yolo&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-3--ROI%20Deterministic-5C3EE8?style=for-the-badge&logo=opencv&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Web%20Station-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![NVIDIA](https://img.shields.io/badge/GPU-GTX%201050%20sm__61-76B900?style=for-the-badge&logo=nvidia&logoColor=white)
![PLC](https://img.shields.io/badge/PLC-MELSEC--Q%20MC%203E%20Binary-E60012?style=for-the-badge)

> **실물 배터리 팩과 촬영 사진이 준비되는 즉시** 데이터셋 검증, `YOLOv8n` 파인튜닝, `OpenCV 3-ROI` 캘리브레이션, 단일 사진 판정 테스트, `MELSEC-Q` PLC 연동까지 원클릭으로 수행할 수 있는 **배터리 셀 조립 비전 AI 스테이션**입니다.

---

## 1. 확정 아키텍처 (안 1 · 총 웹캠 2대 · AI 모델 1개)

| 구분 | CAM 1 · Vision 1 (C01→C02 상단 90°) | CAM 2 · Vision 2 (C02→C03 측면 0° 수평) |
|---|---|---|
| **판정 엔진** | **YOLOv8n** (Object Detection, 3 Class: `pos`, `neg`, `empty`) | **Non-AI 결정론적 OpenCV 3-ROI** (학습 0장) |
| **배포 산출물** | `models/v1_cell_polarity_best.pt` (~6MB) | 가중치 없음 (0MB) · `configs/v2_roi_calib.json` |
| **검사 항목** | 4셀 유무 + 시계방향 `[A+, B−, C+, D−]` 극성 | ① 뚜껑 유무(`mid_roi`) ② 들뜸(`top_roi`) ③ 0° 방향(`dir_roi`) |
| **v9 목업 연동** | `A/C(z=85.02mm)` vs `B/D(78.44mm)` **6.58mm 단차** → 수동 초점 `z≈81.7mm` | 팩 `89.81mm` + 지그 `5mm` = **`z=94.81mm`** 광축 수평 정렬 |
| **추론 지연** | GPU `~5ms` / CPU `35~70ms` | CPU **`< 3ms`** |
| **NG 코드** | `101`(개수≠4) · `102`(역극성/누락) · `103`(저신뢰) · `999` | `201`(뚜껑없음) · `202`(들뜸) · `203`(0°외) · `999` |

### v9 하우징 필수 반영 사항
1. **4코너 자석 `(±26.5, ±26.5)` 체커보드(`N-S / S-N`) 조립**: 90°/270° 회전 시 4코너 척력으로 `A·B` 셀 직접 단락(7.4~8.4V)을 물리 차단.
2. **② 뚜껑 몸통 정면 1면 무광 검정 표식 (`15×6mm`, `z=71~77mm`)**: `0°`만 PASS, `180°` 반전은 `NG 203`으로 차단.

---

## 2. 기술 스택 (Tech Stack)

| 영역 | 기술 | 용도 |
|---|---|---|
| **Vision 1 AI** | `Ultralytics YOLOv8n`, `PyTorch 2.5.1+cu121` | 상단 90° 4셀 유무·극성 검출 (`fliplr=0.0, flipud=0.0` 고정) |
| **Vision 2 CV** | `OpenCV`, `NumPy`, `Pillow` | 측면 0° `3-ROI` 결정론적 유무·들뜸·방향 검사 |
| **PLC 통신** | `pymcprotocol` (MELSEC-Q `MC 3E Binary`) | 4단계 핸드셰이크, 1Hz 메인루프 Heartbeat, 지수 백오프 재연결 |
| **웹 스테이션** | `FastAPI`, `Uvicorn`, Vanilla HTML5/Canvas | 데이터셋 감사, 학습 모니터링, 브라우저 3-ROI 캘리브레이터, Mock PLC |
| **테스트** | `pytest` | 판정 로직(시계방향/행우선 함정/3-ROI), 데이터 누수 탐지, API 검증 |

---

## 3. 최초 1회 환경 설치 (`.\setup.ps1`)

본 PC의 **GTX 1050 (2GB VRAM, Pascal `sm_61`)** 호환을 위해 `torch 2.5.1+cu121`이 고정 설치됩니다. *(최신 `cu128`은 `sm_61` 미지원)*

```powershell
cd vision
.\setup.ps1
```

- CPU 전용 테스트 환경만 필요할 때: `.\setup.ps1 -CpuOnly`
- `setup.ps1` 완료 시 `.venv`, CUDA PyTorch(`sm_61` 커널 검증 포함), `ultralytics`, `opencv-python`, `pymcprotocol`, `fastapi` 및 사전학습 가중치 `models/pretrained/yolov8n.pt`가 준비됩니다.

---

## 4. 로컬 웹 스테이션 실행 (`run_station.bat`)

탐색기에서 **`run_station.bat` 더블클릭** (또는 PowerShell에서 `.\run_station.ps1`)으로 실행합니다.

```bat
run_station.bat
```

브라우저에서 `http://127.0.0.1:8500` 이 열리며 6개 탭을 제공합니다.

1. **개요 · 환경 진단**: GPU/CUDA/VRAM, 패키지, `yolov8n.pt`, 학습 모델 및 데이터셋 수량 확인
2. **V1 사진 올리기 & 내장 마우스 라벨러**: 다중 이미지 업로드, **Roboflow 없는 브라우저 내장 마우스 라벨러**(`pos`/`neg`/`empty`, 이전 박스 복사 `[C]`, 1차 모델 AI 자동 예측), Roboflow `.zip` 임포트, Train↔Val SHA-256 중복 누수 탐지
3. **V1 YOLOv8n 학습**: `fliplr=0.0, flipud=0.0` 영구 잠금 학습, 2GB VRAM 자동 배치(`batch=4`), 실시간 Loss/mAP50/Recall 그래프 및 합격 기준(`Recall ≥ 0.99`, `mAP50 ≥ 0.98`, `pos↔neg = 0`) 판정
4. **V1 / V2 사진 판정 테스트**: 샘플 또는 실물 사진 업로드 후 `D100/D101`, `D105/D106` 결과 확인
5. **V2 3-ROI 캘리브레이터**: 0° 측면 사진 위에서 마우스 드래그로 `mid_roi`, `top_roi`, `dir_roi` 지정 (`top↔dir ≥ 10px` 자동 검증) 후 `configs/v2_roi_calib.json` 저장
6. **설정 · PLC 브리지 · NG 로그**: `config.json` 편집, USB DirectShow 카메라 스캔, Mock/실물 PLC 브리지 제어 및 NG 증거 로그(2,000장 로테이션) 열람

---

## 5. 실물 도착 후 10분 착수 워크플로우

1. **USB 카메라 확인**: `python scripts/list_cameras.py` 실행 후 DirectShow 인덱스/장치 경로를 `configs/config.json`에 반영
2. **V1 사진 수집 (총 190장 Raw)**:
   - `python scripts/capture_dataset.py --cam v1 --split train --category normal` (150장)
   - 별도 세션에서 `--split val` (40장, 랜덤 8:2 분할 금지)
   - Roboflow에서 라벨링(`0: pos, 1: neg, 2: empty`) 후 **Augmentation = 0**으로 Export
3. **데이터셋 검증 & 학습**:
   - `python scripts/check_dataset.py --import-zip path/to/roboflow.zip`
   - `python scripts/train_v1.py` → `models/v1_cell_polarity_best.pt` 생성
   - `python scripts/eval_v1.py` → `mAP50 >= 0.98`, `Recall >= 0.99`, `pos↔neg == 0` 확인
4. **V2 캘리브레이션 (학습 0장)**:
   - 웹 스테이션 [05 캘리브레이터] 또는 `python scripts/calibrate_v2.py` 실행
   - `0° PASS`, `180° NG 203`, `1.5mm 들뜸 NG 202`, `뚜껑 없음 NG 201` 4종 현장 검증
5. **PLC 연동 테스트 & 실라인 가동**:
   - Mock 테스트: `python src/vision_plc_bridge.py --mock-cam --mock-plc`
   - 실라인 가동: `python src/vision_plc_bridge.py`

---

## 6. PLC 통신 규격 (MC Protocol 3E Binary · 임시 배정)

> **[PROVISIONAL ADDRESSING NOTICE]**
> `configs/config.json`의 PLC IP(`192.168.3.70`), 비전 전용 TCP 포트(`1027`), 디바이스(`M100~M111`, `D100~D106`)는 **임시 배정값**입니다.
> 기존 전압 측정 모듈(포트 `1026`, `D200~D203`) 및 실제 PLC 래더와 충돌하지 않도록 실라인 투입 전 확정 주소로 교체하세요.

- **4단계 핸드셰이크**: 정지 + 300ms 안정화 → `TRIG` ON → `BUSY` ON + `grab()×5` + 추론 → **`RESULT/NG_CODE` 워드 선기록** → `BUSY` OFF & `DONE` ON → PLC 래치 후 `TRIG` OFF → `DONE` OFF
- **Fail-Safe**: `RESULT` 선기록으로 레이스 컨디션 차단, 2.0초 타임아웃 강제 NG, 메인 루프 1Hz `M110` Heartbeat (3.0초 정지 시 알람), V1 NG 시 C02/V2/C03 Bypass

---

## 7. 폴더 구조

```text
vision/
  configs/        config.json, v2_roi_calib.json
  datasets/       v1_cell_polarity/ (data.yaml, train/, val/)
  models/         pretrained/yolov8n.pt, v1_cell_polarity_best.pt, archive/
  src/            judges.py, dataset_tools.py, camera_utils.py, vision_plc_bridge.py
  scripts/        train_v1.py, eval_v1.py, calibrate_v2.py, check_dataset.py, capture_dataset.py, list_cameras.py, generate_samples.py
  station/        app.py (FastAPI), static/index.html (Web UI)
  samples/        v1/, v2/ 테스트용 합성 샘플
  tests/          pytest 단위·API 검증 스위트
```
