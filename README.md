# Battery Vision Station · V2 (측면 뚜껑)

배터리 팩 **측면 0° 뚜껑 검사(V2)** 전용 프로젝트입니다. V2 PC에서 단독으로 돌립니다.
AI 학습 없이 OpenCV로 **뚜껑 유무**와 **뚜껑 윗선 높이**만 보므로 **GPU · PyTorch · YOLO가 필요 없습니다.**

| 브랜치 | 프로젝트 | 검사 | PC |
|---|---|---|---|
| `vision-ai` | `pack-production-vision-ai` | V1 상단 셀 극성 (YOLOv8n) | V1 PC (GPU) |
| **`vision-v2`** (이 브랜치) | `pack-production-vision-v2` | V2 측면 뚜껑 (OpenCV, 모델 없음) | V2 PC |

> **현재 상태 (2026-12-11)**: 합성 샘플 4장과 가상 PLC로만 검증했습니다. 실제 측면 카메라 · 실물 팩 · 실제 PLC 연결은 아직 확인 전이고, 허용 들뜸(`lift_max_px`)은 실물 사진으로 정해야 합니다.

---

## 1. 판정 방식

**방향 표식은 쓰지 않습니다.** 팩 뚜껑에 홈과 돌기가 있어서 방향이 틀리면 뚜껑이 끝까지 내려앉지 못하고 어딘가 들립니다.
그래서 방향 오류도 "뚜껑 윗선이 정상보다 높다"로 잡습니다.

1. **뚜껑 유무** (`mid_roi`): 뚜껑 몸통 자리에서 배경(`backdrop_luma` 225)과 `diff_thresh` 45 이상 다른 픽셀이 `mid_min_fill_pct` 60% 미만이면 **201**
2. **뚜껑 윗선 높이** (`edge_roi`): 구간 안의 세로줄마다 위에서부터 내려오며 처음 뚜껑이 나오는 높이(윗선)를 찾습니다.
   - 정상으로 앉은 팩에서 잰 윗선 높이가 `ref_edge_y`입니다.
   - 어느 한 곳이라도 `ref_edge_y`보다 `lift_max_px`(기본 4px) 넘게 높으면 **202** (통째로 뜬 경우, 한쪽만 기울어 뜬 경우 모두)
   - 잡음 때문에 오판하지 않도록 세로줄 5개 이동 중앙값으로 다듬고, 3픽셀 연속으로 배경과 달라야 윗선으로 봅니다.
   - 윗선을 절반 이상의 세로줄에서 못 찾으면 뚜껑이 없는 것으로 보고 **201**

옆에서 보는 실루엣의 윗선은 앞뒤 통틀어 가장 높은 지점이라서, 카메라 반대편만 들려도 윗선이 올라갑니다.
**단색 배경판과 고정 조명**이 있어야 실루엣이 깨끗하게 나옵니다.

| 결과 | D105 | D106 |
|---|---|---|
| PASS | 1 | 0 |
| 뚜껑 없음 | 2 | 201 |
| 들뜸 / 방향 틀림 | 2 | 202 |
| 시스템 오류 (카메라, ROI가 화면 밖 등) | 2 | 999 |

203(방향 표식)은 더 이상 쓰지 않습니다.

판정 결과에는 들뜸 최대값(px), 그 위치(x), 좌우 기울기(px)가 같이 나옵니다.
`px_per_mm`(1mm가 몇 px인지)를 넣으면 들뜸을 mm로도 보여줍니다.

### 설정값 (`configs/v2_roi_calib.json`, 없으면 `config.json`의 `v2.default_calib`)

| 키 | 뜻 |
|---|---|
| `mid_roi` | 뚜껑 몸통 유무를 보는 박스 `[x1, y1, x2, y2]` |
| `edge_roi` | 뚜껑 윗선을 위아래로 가로지르는 박스. 좌우는 뚜껑 폭, 위쪽은 들뜰 수 있는 높이까지 넉넉히 |
| `ref_edge_y` | 정상으로 앉은 뚜껑의 윗선 y (02탭 [이 사진을 정상 기준으로]로 자동 측정). `edge_roi` 안쪽에 있어야 저장됨 |
| `lift_max_px` | 허용 들뜸 (px). 정상 사진들의 흔들림보다 크고, 방향 틀림 사진의 들뜸보다 충분히 작게 |
| `px_per_mm` | 1mm당 px (0 = 모름, mm 표시 안 함) |
| `backdrop_luma`, `diff_thresh`, `mid_min_fill_pct` | 배경 밝기, 배경과 다르다고 볼 차이, 몸통 채움 기준 |

예전 형식(`top_roi`/`dir_roi`) 파일은 저장이 거부되고, 화면과 브리지는 기본값으로 동작하니 02탭에서 다시 잡으세요.
카메라를 새로 열면 자동 화이트밸런스가 자리 잡을 때까지(약 6~7초) 기다렸다가 찍습니다.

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
| 01 홈 | Python · 패키지 · 설정 저장 여부 확인 |
| 02 뚜껑 영역 잡기 · 카메라 | [연결된 카메라 찾기] → 측면 카메라 **V2로 지정** → 정상 팩 사진에서 `mid_roi`, `edge_roi` 드래그 → [이 사진을 정상 기준으로] → [즉시 판정] → 저장 |
| 03 사진 판정 테스트 | 샘플 · 업로드 · 카메라 사진으로 D105/D106 확인 |
| 04 라인 시운전 · PLC | PLC IP/포트, Mock 트리거, 실물 브리지 시작/중지, NG 증거 로그 |

현장 확인 순서:
1. 정상으로 앉은 팩을 여러 번 다시 올려가며 찍어 `lift_px`가 얼마나 흔들리는지 봅니다 (예: 0~2px).
2. 방향이 틀린 경우(90°, 180°, 270°)를 각각 찍어 `lift_px`가 얼마나 나오는지 봅니다 (예: 12px 이상).
3. `lift_max_px`를 두 값 사이, 정상 쪽에 여유를 두고 정합니다. 두 값이 너무 가까우면 카메라를 가까이 두거나 해상도를 올리세요.
4. 뚜껑 없음 → 201 확인.

### 스크립트

```powershell
.\.venv\Scripts\python.exe scripts\list_cameras.py               # 카메라 번호 찾기 (--dshow: DirectShow로)
.\.venv\Scripts\python.exe scripts\calibrate_v2.py               # OpenCV 창에서 박스 2개 지정 + 정상 윗선 자동 측정 (웹 02탭과 같은 일)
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
configs/     config.json (PLC · 카메라 · V2 기본값), v2_roi_calib.json (저장된 판정 설정)
src/         judges.py (Vision2Judge), vision_plc_bridge.py, camera_utils.py, camera_live.py
station/     app.py (FastAPI), static/index.html
scripts/     calibrate_v2.py, list_cameras.py, generate_samples.py
samples/v2/  합성 샘플 4장 (정상 PASS / 방향 틀려 기울어짐 202 / 통째로 들뜸 202 / 뚜껑 없음 201)
tests/       pytest
```

git 제외: `logs/`, `.venv/`

## 6. 테스트

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```
