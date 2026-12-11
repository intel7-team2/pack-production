# Battery Vision Station · V2 (측면 뚜껑)

배터리 팩 **측면 0° 뚜껑 검사(V2)** 전용 프로젝트입니다. V2 PC에서 단독으로 돌립니다.
AI 학습 없이 OpenCV 3-ROI로 판정하므로 **GPU · PyTorch · YOLO가 필요 없습니다.**

| 브랜치 | 프로젝트 | 검사 | PC |
|---|---|---|---|
| `vision-ai` | `pack-production-vision-ai` | V1 상단 셀 극성 (YOLOv8n) | V1 PC (GPU) |
| **`vision-v2`** (이 브랜치) | `pack-production-vision-v2` | V2 측면 뚜껑 (OpenCV 3-ROI) | V2 PC |

> **현재 상태 (2026-12-11)**: 합성 샘플 4장과 가상 PLC로만 검증했습니다. 실제 측면 카메라 · 실물 팩 · 실제 PLC 연결은 아직 확인 전입니다.

---

## 1. 판정 방식 (OpenCV 3-ROI)

측면 사진을 흑백으로 바꾼 뒤 박스(ROI) 3개 안을 봅니다. 위에서부터 순서대로 검사해 처음 걸리는 NG를 냅니다.

| ROI | 보는 것 | 기준 (기본값) | NG 코드 |
|---|---|---|---|
| `mid_roi` | 뚜껑 몸통이 있는지 | 배경(`backdrop_luma` 225)과 `diff_thresh` 45 이상 다른 픽셀 ≥ `mid_min_fill_pct` 60% | 201 뚜껑 없음 |
| `top_roi` | 뚜껑이 들떴는지 | 뚜껑 위 빈 공간 침범 ≤ `top_max_intrusion_pct` 5% | 202 들뜸 |
| `dir_roi` | 정면 무광 검정 표식(15×6mm)이 보이는지 | 평균 밝기 ≤ `dir_max_luma` 65 | 203 0° 아님 (180° 반전) |

| 결과 | D105 | D106 |
|---|---|---|
| PASS | 1 | 0 |
| NG | 2 | 201 / 202 / 203 |
| 시스템 오류 (카메라 등) | 2 | 999 |

- ROI는 `configs/v2_roi_calib.json`에 저장되고, 없으면 `config.json`의 `v2.default_calib`을 씁니다.
- `top_roi` 아래쪽과 `dir_roi` 위쪽은 **10px 이상** 떨어져 있어야 저장됩니다.
- 카메라를 새로 열면 자동 화이트밸런스가 자리 잡을 때까지(약 6~7초) 기다렸다가 찍습니다.

---

## 2. 설치 (처음 1회)

```powershell
git clone -b vision-v2 https://github.com/intel7-team2/pack-production.git pack-production-vision-v2
cd pack-production-vision-v2
.\setup.ps1
```

Python 3.12 `.venv`에 OpenCV · `pymcprotocol` · FastAPI만 설치합니다.

---

## 3. 실행

`run_station.bat` 더블클릭 → http://127.0.0.1:8510 (V1 스테이션은 8500이라 한 PC에서 같이 띄워도 됩니다)

| 탭 | 하는 일 |
|---|---|
| 01 홈 | Python · 패키지 · ROI 저장 여부 확인 |
| 02 뚜껑 영역 잡기 · 카메라 | [연결된 카메라 찾기] → 측면 카메라 **V2로 지정** → 0° 정상 팩 사진에서 ROI 3개 드래그 → 저장 |
| 03 사진 판정 테스트 | 샘플 · 업로드 · 카메라 사진으로 D105/D106 확인 |
| 04 라인 시운전 · PLC | PLC IP/포트, Mock 트리거, 실물 브리지 시작/중지, NG 증거 로그 |

현장 확인 순서: `0° 정상 → PASS`, `180° 반전 → 203`, `들뜸 → 202`, `뚜껑 없음 → 201` 4가지를 실물로 찍어 봅니다.

### 스크립트

```powershell
.\.venv\Scripts\python.exe scripts\list_cameras.py               # 카메라 번호 찾기 (--dshow: DirectShow로)
.\.venv\Scripts\python.exe scripts\calibrate_v2.py               # OpenCV 창에서 ROI 지정 (웹 02탭과 같은 일)
.\.venv\Scripts\python.exe src\vision_plc_bridge.py --mock-cam --mock-plc   # 가상 PLC (2 입력 = 트리거)
.\.venv\Scripts\python.exe src\vision_plc_bridge.py                          # 실제 라인
```

---

## 4. PLC 주소 (임시값, 실라인 투입 전 확정 필요)

`configs/config.json` · MC Protocol 3E Binary · PLC `192.168.3.70`

| 항목 | V2 PC (이 프로젝트) | V1 PC |
|---|---|---|
| 포트 | **5000** | 1027 |
| 트리거 / BUSY / DONE | M105 / M106 / M107 | M100 / M101 / M102 |
| 하트비트 / 준비 | **M112 / M113** | M110 / M111 |
| 결과 / NG 코드 | D105 / D106 | D100 / D101 |

- 두 PC가 같은 PLC에 붙으므로 **포트와 하트비트·준비 비트가 서로 겹치면 안 됩니다.** PLC 쪽에 두 연결(포트)이 열려 있어야 합니다.
- 포트 5000과 M112/M113은 분리하면서 임시로 정한 값입니다. PLC 담당과 확정하세요.
- 핸드셰이크: `TRIG` ON → `BUSY` ON + 촬영·판정 → **결과 워드 먼저 기록** → `BUSY` OFF, `DONE` ON → PLC가 `TRIG` OFF → `DONE` OFF

---

## 5. 폴더

```text
configs/     config.json (PLC · 카메라 · V2 기본값), v2_roi_calib.json (저장된 ROI)
src/         judges.py (Vision2Judge), vision_plc_bridge.py, camera_utils.py, camera_live.py
station/     app.py (FastAPI), static/index.html
scripts/     calibrate_v2.py, list_cameras.py, generate_samples.py
samples/v2/  합성 샘플 4장 (PASS / 203 / 202 / 201)
tests/       pytest
```

git 제외: `logs/`, `.venv/`

## 6. 테스트

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```
