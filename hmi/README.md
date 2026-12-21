# HMI 폴더 구조 안내

팩 생산 라인 HMI 3대(HMI 01·02·03)의 화면 프로젝트와 I/O 자료를 모아 둔 폴더입니다.

> **12/17:** HMI 4(R3 옆, `.110`)를 새로 만들고 HMI 1~3을 로봇 코드에 맞추는 계획은 [docs/hmi-plan.md](../docs/hmi-plan.md).

WinGP 위에 R1~R3 보기 화면을 띄우는 패널용 오버레이는 [hmi_wingp_overlay/README.md](hmi_wingp_overlay/README.md)에 설치 방법이 있습니다.

모든 파일은 **두 가지 버전**으로 나뉘며, 파일명 끝의 접미사로 구분합니다.

| 접미사 | 버전 | 설명 |
|---|---|---|
| `_NORMAL` | 표준형 | 작업지시·레시피, 이력, Vision 검사 등 전체 기능 포함 |
| `_SIMPLE` | 기본형 | 현장 운전에 필요한 기본 화면·I/O만 남긴 간소화 버전 |

> 같은 이름에서 `_NORMAL` ↔ `_SIMPLE`만 바꾸면 짝이 되는 파일입니다.

---

## 1. 폴더 트리

```
hmi/
├─ README.md                                   ← 이 문서
│
├─ HMI_01_R1_NORMAL.prx                        HMI 01 · R1 셀 투입        (표준형)
├─ HMI_01_R1_SIMPLE.prx                        HMI 01 · R1 셀 투입        (기본형)
├─ HMI_02_R2_NORMAL.prx                        HMI 02 · R2 뚜껑 덮기      (표준형)
├─ HMI_02_R2_SIMPLE.prx                        HMI 02 · R2 뚜껑 덮기      (기본형)
├─ HMI_03_R3_NORMAL.prx                        HMI 03 · 측정 · R3 분류    (표준형)
├─ HMI_03_R3_SIMPLE.prx                        HMI 03 · 측정 · R3 분류    (기본형)
│
├─ HMI_IO_MAP_NORMAL.html                      화면 영역별 기능 · I/O 할당 맵 (표준형)
├─ HMI_IO_MAP_SIMPLE.html                      화면 영역별 기능 · I/O 할당 맵 (기본형)
├─ HMI_IO_LIST_NORMAL.xlsx                     I/O 할당 목록 엑셀           (표준형)
├─ HMI_IO_LIST_SIMPLE.xlsx                     I/O 할당 목록 엑셀           (기본형)
├─ HMI_IO_GXWorks2_DeviceComment_NORMAL.csv    GX Works2 디바이스 코멘트    (표준형)
├─ HMI_IO_GXWorks2_DeviceComment_SIMPLE.csv    GX Works2 디바이스 코멘트    (기본형)
│
├─ hmi_bg/                 화면 배경 이미지 (표준형 + 기존 SPJ 화면 bmp)
├─ hmi_bg_simple/          화면 배경 이미지 (기본형)
│  ├─ _html/               배경 이미지를 만든 원본 HTML (1024×768)
│  └─ preview/             배경 미리보기 PNG
└─ hmi_v5/                 v5 화면 시안 캡처
   ├─ hmi_standard_v5/     표준형 (screens/ + 4화면 모아보기)
   └─ hmi_simple_v5/       기본형 (screens/ + 4화면 모아보기)
```

---

## 2. 파일 종류별 설명

### `.prx` — GT Designer 화면 프로젝트
- HMI 1대당 1개 프로젝트, 버전별(NORMAL / SIMPLE)로 1개씩 → 총 6개.
- 파일명 규칙: `HMI_<HMI번호>_<로봇>_<버전>.prx` (예: `HMI_02_R2_SIMPLE.prx`)
- 각 프로젝트는 베이스 화면 8장으로 구성: 공통 4장(C01~C04) + 해당 공정 4장(Rn-01~04)

### `.html` — I/O 할당 맵 (`HMI_IO_MAP_*.html`)
- 브라우저로 열면 HMI별 화면을 보면서 영역별 기능과 할당된 디바이스(X/Y/M/D)를 확인할 수 있는 뷰어.
- 검색창에서 디바이스 번호·기능명으로 검색 가능.
- 각 HMI 항목에 연결된 `.prx` 파일명이 표시됩니다.

### `.xlsx` — I/O 할당 목록 (`HMI_IO_LIST_*.xlsx`)
| 시트 | 내용 |
|---|---|
| 정보 | 문서 개요·작성 기준 |
| I-O 전체목록 | 3대 HMI의 전체 디바이스 할당 |
| HMI01 / HMI02 / HMI03 | HMI별 화면·영역 단위 할당 |
| 스위치·인터록 | 스위치 및 인터록 조건 |
| 알람 | 알람 번호·내용 |

### `.csv` — GX Works2 디바이스 코멘트 (`HMI_IO_GXWorks2_DeviceComment_*.csv`)
- `Device,Comment` 2열 형식. GX Works2 디바이스 코멘트에 그대로 가져오기(Import)용.
- 인코딩은 ANSI(CP949)입니다. 메모장/엑셀에서 한글이 깨지면 CP949로 열어 주세요.

---

## 3. 화면 구성 (베이스 화면 번호)

| 베이스 | 코드 | 표준형 (NORMAL) | 기본형 (SIMPLE) |
|---|---|---|---|
| 1 | C01 | 전체 라인 현황 | 전체 라인 현황 |
| 2 | C02 | 작업지시 · 레시피 | 기본 작업 설정 |
| 3 | C03 | 알람 · 복구 안내 | 현재 알람 |
| 4 | C04 | 생산 · 검사 이력 | 현재 생산 수량 |
| 5~8 | Rn-01~04 | 공정별 화면 (아래 표) | 공정별 화면 (간소화) |

**공정별 화면 (표준형 기준)**

| 코드 | HMI 01 · R1 셀 투입 | HMI 02 · R2 뚜껑 덮기 | HMI 03 · 측정 · R3 분류 |
|---|---|---|---|
| -01 | 자동운전 | 자동운전 | 측정 · R3 자동운전 |
| -02 | 셀 트레이 상태 | 뚜껑 방향 · 안착 | 팩 전압 측정 |
| -03 | Vision 1 검사 | Vision 2 검사 | OK · NG 배출 · 적재 |
| -04 | R1 수동 · 복구 | R2 수동 · 복구 | 측정 · R3 수동 · 복구 |

기본형 화면 제목은 `HMI_IO_MAP_SIMPLE.html`에서 확인할 수 있습니다.

---

## 4. 이미지 파일 이름 규칙

| 위치 | 예시 | 의미 |
|---|---|---|
| `hmi_bg/`, `hmi_bg_simple/` | `HMI02_R2-03.png` | HMI 02의 R2-03 화면 배경 |
| `hmi_bg/`, `hmi_bg_simple/` | `HMI01_C01.png` | HMI 01의 공통 C01 화면 배경 |
| `hmi_bg/` | `001_SPJ_*.bmp` | 기존 SPJ 화면(알람, IO, 설정) 배경 |
| `hmi_v5/*/screens/` | `R3-02.png` | v5 시안 개별 화면 |
| `hmi_v5/*/` | `r1_4screens.png` | 해당 공정 4화면 모아보기 |

이미지 폴더는 폴더명(`hmi_bg` / `hmi_bg_simple`, `hmi_standard_v5` / `hmi_simple_v5`)으로 버전을 구분합니다.

---

## 5. 파일명 변경 이력 (2026-12-02)

| 이전 | 변경 후 |
|---|---|
| `HMI_01_R1.prx` | `HMI_01_R1_NORMAL.prx` |
| `HMI_01_R1_S.prx` | `HMI_01_R1_SIMPLE.prx` |
| `HMI_02_R2.prx` | `HMI_02_R2_NORMAL.prx` |
| `HMI_02_R2_S.prx` | `HMI_02_R2_SIMPLE.prx` |
| `HMI_03_R3.prx` | `HMI_03_R3_NORMAL.prx` |
| `HMI_03_R3_S.prx` | `HMI_03_R3_SIMPLE.prx` |
| `HMI_IO_MAP.html` | `HMI_IO_MAP_NORMAL.html` |
| `HMI_IO_LIST.xlsx` | `HMI_IO_LIST_NORMAL.xlsx` |
| `HMI_IO_GXWorks2_DeviceComment.csv` | `HMI_IO_GXWorks2_DeviceComment_NORMAL.csv` |

`_SIMPLE`이 이미 붙어 있던 html / xlsx / csv 파일은 이름을 그대로 두었습니다.
HTML 맵 안의 `.prx` 파일명 표시도 새 이름으로 수정했습니다.
