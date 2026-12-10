# qr — 셀 QR 라벨

실물 셀(18650)에 붙일 **셀 단일 QR** 라벨을 A4 한 장으로 만든다. 셀 팩(pack) QR은 아직 없음.
배경: [docs/process.md](../docs/process.md) "셀 ID 확인: R1 스캔 스테이션" (12/9).

- QR 내용은 **ID 문자열만** (예: `R0016-000601`).
- 셀 하나에 **2장** (옆면 앞·뒤, 같은 ID). 시트에 같은 ID가 두 장씩 나란히 나온다.
- 라벨 **위쪽을 셀 + 극 쪽**으로 붙인다. 1 cm 라벨 글자 `ID +▲`의 ▲가 + 쪽.
- 크기 두 가지: **1 × 1 cm**, **0.5 × 0.5 cm** (QR과 흰 여백을 합친 정사각형). 점선대로 자른다.

| 파일 | 내용 |
|---|---|
| `get_cells.ps1` | battery-db API에서 run 16의 실제 등록 셀 ID 12개를 뽑아 `cell_ids.txt`(+ `cell_ids_detail.csv`)로 저장 |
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
- 고르는 기준: run 16, **A등급, 가득 찬 박스** 중 목록 가운데쯤에서 3박스 × 4셀, 셀 상태 `passed`·`boxed`·`in_pack` (불량·폐기 제외).
  바꾸려면 `-Run 16 -Count 12 -Grade A`.

## 2. PDF 만들기

```powershell
py -m pip install segno reportlab
py make_cell_qr.py
```

→ `cell_qr_A4_<첫 ID>-<끝 ID>.pdf`. 같은 이름 PDF가 뷰어에 열려 있으면 덮어쓰기가 막히니 닫고 실행.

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
- 사진 파일을 페이지에 끌어다 놓으면 그 사진에서도 판독한다.
- 처음 열 때 인터넷이 필요하다 (디코더를 jsDelivr CDN에서 받음).
