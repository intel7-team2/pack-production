# qr — 셀 QR 라벨

실물 셀(18650)에 붙일 **셀 단일 QR** 라벨을 A4 한 장으로 만든다. 셀 팩(pack) QR은 아직 없음.
배경: [docs/process.md](../docs/process.md) "셀 ID 확인: R1 스캔 스테이션" (12/9).

- QR 내용은 **ID 문자열만** (예: `R0016-000601`).
- 셀 하나에 **2장** (옆면 앞·뒤, 같은 ID). 시트에 같은 ID가 두 장씩 나란히 나온다.
- 라벨 **위쪽을 셀 + 극 쪽**으로 붙인다. 1 cm 라벨 글자 `ID +▲`의 ▲가 + 쪽.
- 크기 두 가지: **1 × 1 cm**, **0.5 × 0.5 cm** (QR과 흰 여백을 합친 정사각형). 점선대로 자른다.

| 파일 | 내용 |
|---|---|
| `get_cells.ps1` | battery-db API에서 run 16의 실제 등록 셀 ID를 + 트레이 16개·− 트레이 16개로 뽑아 `cell_ids.txt`(+ `cell_ids_detail.csv`, `side`·`tray_pos` 열)로 저장 |
| `make_cell_qr.py` | `cell_ids.txt`가 있으면 그 ID로, 없으면 `P001`~`P024`로 A4 PDF 생성 |
| `cell_qr_A4_P001-P024.pdf` | 예시 시트 (DB ID 아님, `P001`~`P024`) |

## 1. DB에서 셀 ID 뽑기 (API 읽기 키 필요)

키가 없으면 먼저 발급: `ssh tunnel@<서버 IP> new` (관리자가 GitHub 아이디를 등록해 줘야 함, battery-db `api/README.md`).
도메인·서버 IP는 관리자에게 받는다 (저장소에 적지 않음).

```powershell
cd qr
powershell -ExecutionPolicy Bypass -File .\get_cells.ps1 -Domain <API 도메인>
```

- 키는 화면에 안 보이게 입력받고 파일에 남기지 않는다.
- 고르는 기준 (12/14): 2A 키트(박스 4셀)를 통째로, **+ 트레이 4박스(16셀), − 트레이 4박스(16셀)**. run 16, **A등급, 가득 찬 박스**, 4셀 모두 `passed`·`boxed`·`in_pack`인 박스만 (불량·폐기 셀이 있는 박스는 건너뜀).
  + 트레이는 `R0016-PA-24`부터 (지난번 12셀 PA-24~26 + 다음 박스), − 트레이는 그다음 박스부터 이어서.
  바꾸려면 `-PlusFrom R0016-PA-24 -MinusFrom <박스 ID> -PerTray 16 -Run 16 -Grade A`. `-PerTray`는 DB `tray.loaded`의 `capacity`와 같게.
- `make_cell_qr.py`는 `cell_ids_detail.csv`에 `side` 열이 있으면 PDF를 **PLUS tray / MINUS tray** 구역으로 나눠 찍는다.

## 2. PDF 만들기

```powershell
py -m pip install segno reportlab
py make_cell_qr.py
```

→ `cell_qr_A4_<첫 ID>-<끝 ID>.pdf`.

크기를 바꾸려면 `py make_cell_qr.py --sizes 15` (1.5 cm만, 파일 이름 끝 `_15mm`). 쉼표로 여러 개도 됨 (`--sizes 15,10`).
12/14: R1 앞 RealSense D435 RGB(고정초점, 약 23 cm, 6 px/mm)에서 1 cm 라벨은 모듈 약 2.4 px + 흐림으로 전혀 안 읽혀 **1.5 cm(모듈 0.6 mm)** 시트를 만들었다. 평면 렌더링은 6 px/mm·흐림 σ1.4에서도 24장 모두 읽힘. 셀 곡면에 붙인 실물 판독은 아직. 같은 이름 PDF가 뷰어에 열려 있으면 덮어쓰기가 막히니 닫고 실행.

## 인쇄

- **실제 크기(100%)**로. "페이지에 맞춤"이면 라벨이 작아진다.
- QR 한 칸이 1 cm는 0.40 mm, 0.5 cm는 **0.20 mm**. 0.5 cm는 레이저 프린터 권장, 웹캠은 아주 가까이 대야 읽힌다. 1 cm가 훨씬 안정적.

## 확인한 것 (12/10)

- PDF를 300·600 dpi로 렌더링해 모든 라벨이 ID 그대로 읽힘 (`zxing-cpp`). 실제 인쇄물·웹캠 판독은 아직.
- OpenCV 기본 QR 리더(`cv2.QRCodeDetector`)는 이 크기에서 자주 놓쳤다. R1 스캔 스테이션은 `zxing-cpp` 권장.

## 판독 시험 (`scan_test.py`)

```powershell
py -m pip install segno zxing-cpp opencv-python numpy
py scan_test.py sim             # 인쇄 전: 18650 곡면(지름 18.3 mm)에 붙였을 때 해상도·각도별 판독률
py scan_test.py cam             # 실물: 웹캠 실시간. 초록 = cell_ids.txt에 있는 ID, 빨강 = 모르는 ID
py scan_test.py img 사진폴더     # 실물: 폰·웹캠 사진에서 판독
```

- 화면·출력의 `mod`/`모듈`은 QR 한 칸이 카메라에서 몇 px인지. **3 px 이상**이면 안정적, 2 px 아래면 거의 안 읽힌다.
- `+ up` / `+ down`: 라벨 위쪽(= + 극)이 화면 위인지 아래인지. 방향 판단 후보 시험용.

시뮬레이션 결과 (12/10, 1080p·수평 화각 70° 웹캠 가정, 실물 확인 전):

| 라벨 | 정면(yaw 0°) 90% 이상 | 20° 돌아감 | 35° 돌아감 |
|---|---|---|---|
| 1 cm | 8 px/mm (약 17 cm 거리)부터 | 20 px/mm에서도 75% | 0% |
| 0.5 cm | 15 px/mm (약 9 cm)부터 | 20 px/mm (약 7 cm)에서 100% | 20 px/mm에서 20% |

- 1 cm 라벨은 셀 둘레의 63°를 감싸서 휨이 크다. 정면에 오면 멀리서도 잘 읽히지만 조금만 돌아가도 급히 떨어진다.
- 0.5 cm는 휨이 작아 각도에는 덜 민감하지만, 카메라를 약 2배 가까이 대야 한다.
- R1이 셀을 돌리며 읽으므로 라벨이 정면을 지나가는 순간이 생긴다. 그 순간을 잡으면 둘 다 가능하고, 거리 여유는 1 cm가 훨씬 크다.

## 라벨 붙인 뒤 확인 (`ROBOT/cell_scan.py check`, 12/14)

```powershell
cd ROBOT
py cell_scan.py check            # --cam 1, 또는 --realsense (D435)
```

셀을 하나씩 카메라 앞에서 천천히 돌린다. 두 라벨(앞·뒤)이 각각 읽히고 방향(라벨 위쪽 = + 극)이 `cell_ids_detail.csv`의 트레이(+ / −)와 맞으면 그 셀은 완료.
q로 끝내면 트레이별로 OK / 빠진 셀 / 방향 틀린 셀을 보여 준다. R1 운전 때 같은 판정 코드를 쓴다 (`r1.py --scan`).

## 웹캠 스캐너 페이지 (`scan.html`)

USB 웹캠으로 셀 QR을 비추면 읽힌 ID를 바로 크게 보여 준다. 판독은 R1과 같은 zxing-cpp (브라우저용 `zxing-wasm`).

```powershell
cd qr
py -m http.server 8765 --bind 127.0.0.1
```

브라우저(Chrome·Edge)에서 `http://localhost:8765/scan.html` → **시작** → 카메라 허용 → 위 목록에서 USB 웹캠 선택.
(파일을 더블클릭해 `file://`로 열면 `cell_ids.txt`를 못 읽고, 브라우저에 따라 카메라도 막힌다.)

- **지금 읽힌 ID**: 초록 = `cell_ids.txt`에 있는 ID, 빨강 = 목록에 없는 ID. 새 ID가 잡히면 소리 (목록에 없으면 낮은 소리).
- **모듈 px**: 3 이상 초록, 2~3 주황, 2 미만 빨강. 거리·라벨 크기(1 cm / 0.5 cm)를 바꿔 가며 이 값과 판독률을 보면 된다.
- **방향**: `+ 위` / `+ 아래` = 라벨 위쪽(+ 극)이 화면 위인지 아래인지.
- **추적**: 한 번 잡힌 QR은 그 주변을 확대해서 계속 다시 읽는다 (점선 테두리 = 잠깐 놓침, 1.5초 뒤 사라짐).
  아무것도 없을 때는 화면 가운데와 3×3 칸을 돌아가며 2.5배 확대해서 작은 QR을 찾는다. 아래 `전체 · 추적 · 확대`가 각 단계에서 잡힌 횟수.
- 웹캠이 지원하면 **자동초점·초점·줌·노출** 슬라이더가 영상 아래에 나온다. 저가 웹캠은 고정초점이라 너무 가까우면 흐려진다.
- 디코더는 `vendor/`에 같이 있어 인터넷 없이 된다 (zxing-wasm 3.1.8, MIT). `file://`로 열면 디코더가 안 뜨니 꼭 http.server로.
- 가상 웹캠 시험 (12/10, 1080p): 1 cm 라벨 모듈 3.2 px → 정지·이동 모두 100%, 약 35회/초.
  0.5 cm 라벨 모듈 2.4 px → 정지 100% (추적 확대 덕), 움직이면 거의 놓침. 모듈 2 px 이하는 확대해도 안 읽힌다 → 더 가까이·줌.
