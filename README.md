# Battery Vision V2 Station (측면 뚜껑 검사)

배터리 팩 **측면 0° 뚜껑 검사(V2)** 전용 프로젝트입니다. V2 PC에서 단독으로 돌립니다.

- 상단 셀 극성 검사(V1)는 V1 PC의 `pack-production-vision-ai` 프로젝트에서 돌립니다.
- V2는 AI 학습 없이 OpenCV 3-ROI로 판정하므로 **GPU · PyTorch · YOLO가 필요 없습니다.**

## 판정 방식 (OpenCV 3-ROI)

| ROI | 보는 것 | NG 코드 |
|---|---|---|
| `mid_roi` | 뚜껑이 있는지 (배경과 다른 픽셀 비율 ≥ `mid_min_fill_pct`) | 201 LID_MISSING |
| `top_roi` | 뚜껑이 들떴는지 (침범 비율 ≤ `top_max_intrusion_pct`) | 202 LID_LIFTED |
| `dir_roi` | 정면 검정 표식이 보이는지 (평균 밝기 ≤ `dir_max_luma`) | 203 WRONG_DIR_NOT_0DEG |

PLC 결과: `D105` = 1 PASS / 2 NG, `D106` = NG 코드 (0 = OK, 999 = 시스템 오류).

## 처음 설치

```powershell
.\setup.ps1
```

## 실행

```powershell
.\run_station.bat
```

브라우저에서 http://127.0.0.1:8510 이 열립니다. (V1 스테이션은 8500)

1. **02 뚜껑 영역 잡기 · 카메라**: [연결된 카메라 찾기] → 측면 카메라를 V2로 지정 → 측면 사진에서 ROI 3개 드래그 → 저장
2. **03 사진 판정 테스트**: 샘플 / 업로드 / 카메라 사진으로 PASS·NG 확인
3. **04 라인 시운전 · PLC**: Mock 트리거로 확인한 뒤 실제 PLC 연결

카메라를 새로 열면 자동 화이트밸런스가 자리 잡을 때까지(약 6~7초) 기다렸다가 찍습니다.

## PLC 주소 (임시값, 실라인 투입 전 확정 필요)

`configs/config.json`

| 항목 | V2 PC (이 프로젝트) | V1 PC |
|---|---|---|
| 포트 | 5000 | 1027 |
| 트리거 / BUSY / DONE | M105 / M106 / M107 | M100 / M101 / M102 |
| 하트비트 / 준비 | **M112 / M113** | M110 / M111 |
| 결과 / NG 코드 | D105 / D106 | D100 / D101 |

두 PC가 같은 PLC에 붙으므로 **포트와 하트비트·준비 비트가 서로 겹치면 안 됩니다.**
PLC 쪽에 두 연결(포트)이 열려 있어야 합니다.

## 폴더

```
configs/        config.json (PLC·카메라·V2 기본값), v2_roi_calib.json (저장된 ROI)
src/            judges.py (Vision2Judge), vision_plc_bridge.py, camera_utils.py, camera_live.py
station/        app.py (FastAPI), static/index.html
scripts/        calibrate_v2.py (OpenCV 창 캘리브레이터), list_cameras.py, generate_samples.py
samples/v2/     합성 샘플 4장 (PASS / 202 / 203 / 201)
tests/          pytest
```

## 테스트

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```
