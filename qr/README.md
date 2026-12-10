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
- 고르는 기준: run 16, **A등급, 가득 찬 박스** 중 목록 가운데쯤에서 3박스 × 4셀, 셀 상태 `passed`만.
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
