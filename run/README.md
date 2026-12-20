# 스테이션 시작 스크립트 (12/17)

라인 PC마다 `git pull` 하고 **`.bat` 하나만 더블클릭**하면 된다. 스크립트가 하는 일:

1. `git pull --ff-only`. 이 PC에서 고친 파일(티칭 좌표, config)이 있으면 pull하지 않고 지금 코드로 진행 (충돌 표시가 파일에 남는 것을 막음)
2. 맞는 파이썬 고르기: 필요한 모듈이 다 있는 첫 번째 (`$env:PACK_PY` → `E:\kjw\envs\indy312` → `.venv` → `py -3.12` → `py -3`). 없으면 설치 명령을 보여 주고 물어본다
3. 로봇·PLC ping, 그 프로그램이 붙을 MC 포트만 연결 확인 (다른 장치가 쓰는 포트는 건드리지 않음)
4. 같은 프로그램이 이미 돌고 있으면 알려 줌 (PLC 포트를 잡고 있어서 새 것이 못 붙는다)
5. 허브: `PACK_HUB_URL` (기본 `http://192.168.3.92:8771`), `PACK_HUB_TOKEN` (없으면 한 번 묻고 사용자 환경 변수에 저장), PC 시계 차이
6. 모드·트레이를 묻고 실행. 끝나면 Enter로 다시 시작 (두 번째부터는 `--trays-empty`·`--trays-full`을 빼고)

점검은 알려 주기만 하고 막지 않는다 (라인 독립 원칙). 허브가 꺼져 있어도 스테이션은 그대로 돈다.

| PC | 저장소 · 브랜치 | 더블클릭 | 실행하는 것 |
|---|---|---|---|
| 라인 PC `.92` (허브) | pack-production `main` | `run\hub.bat` | `py -3 -m bridge` (실물 PLC 5대, 스테이션 보고 LAN에서 받기) |
| R1 PC (`.150`) | pack-production `main` | `run\r1.bat` | `ROBOT\r1_qr_plc.py --robot --hub …` |
| V1 PC (`.140`) | pack-production `vision-ai` | `run_line.bat` | 스테이션 서버를 바로 실행 (화면 :8500) |
| R2 PC (`.130`) | pack-production `main` | `run\r2.bat` | `ROBOT\r2.py --robot --mag N` |
| V2 PC (`.130`) | pack-production `vision-v2` | `run_line.bat` | `run_station.bat` (화면 :8510) |
| 전압 PC (`.120`) | pack-production `voltage-station` | `run_line.bat` | `run_station.bat` (화면 :8600). 측정 자체는 ESP32 → `.120` 직결 |
| R3 PC (`.110`) | pack-production `main` | `run\r3.bat` | `ROBOT\r3.py --robot --hub …` |
| R3 PC (그리퍼, 12/17~) | pack-production `main` | `run\r3_dashboard.bat` | `ROBOT\r3_dashboard.py` → 브라우저 http://127.0.0.1:8780 (1 R3만 · 2 R3+PLC · 3 시뮬레이션). 태블릿: "태블릿에서도 열기" 예 → `http://192.168.3.109:8780`, 조작은 창에 나온 PIN (STOP은 PIN 없이). 처음 한 번 방화벽 규칙 필요 (스크립트가 명령을 보여 줌) |

## 한 번에 시작: 맨 위 폴더의 `START_*.bat`

PC마다 자기 파일 하나만 더블클릭한다. 글자를 입력할 일이 없고, 꼭 물어볼 것(트레이를 채웠는지 등)은 예/아니오 창으로 뜬다. 끄기는 창 닫기 (로봇 프로그램은 로봇을 세우고 READY를 끈 뒤 꺼진다). 이 PC의 코드가 최신 `main`이 아니면 실제 로봇을 켜기 전에 묻는다.

| 파일 | 켜지는 것 |
|---|---|
| `START_R1.bat` | R1 (QR 카메라는 `r1_qr_plc.py` 안에 있다) |
| `START_V1.bat` | 비전1 + 판정 시작 |
| `START_R1_CONSOLE.bat` | 이 PC(R1 + 비전1)를 관제로: 비전1 + 판정 시작, 그다음 R1 관제 프로그램(`r1_console.py`)을 켜고 http://127.0.0.1:8785 을 연다. 로봇은 화면의 [자동 운전 시작]을 누를 때 움직인다. 장비 없이: `START_R1_CONSOLE.bat -Mode dry` |
| `START_V2_R2.bat` | 비전2 + 판정 시작 → R2 |
| `START_VOLTAGE_R3.bat` | 전압 화면 → R3 대시보드 (수동으로 시작, 자동은 화면 버튼) |
| `START_HUB.bat` | 허브 |

- 비전·전압은 최소화된 자기 창에서 돈다. 프로그램을 합치지 않은 이유: 비전이 죽어도 로봇이 동작 중에 멈추지 않고, 로봇만 다시 시작할 수 있다.
- 비전·전압 프로그램이 PC에 없으면 "설치할까요?" 창이 뜬다 (처음 한 번, 인터넷 필요). 다른 폴더에 있으면 `setx PACK_V2_DIR <폴더>` (`V1`·`VT`도 같음).
- `r2.py`에 "티칭 값 (예시)" 제목이 남아 있는 동안 R2 로봇은 켜지 않는다 (비전2는 켜진다).
- 허브 토큰이 PC에 없으면 묻지 않고 허브 없이 돈다. 토큰은 처음 한 번 아래 `run\*.bat`이 물을 때 넣는다.
- 장비 없이: `START_R1.bat -Mode dry`.

## 하나씩

비전·전압 브랜치는 역사가 따로라 `run_line.bat`을 각 브랜치에 따로 넣었다 (같은 점검).

## 모드 (r1 · r2 · r3)

| 번호 | `-Mode` | 내용 |
|---|---|---|
| 1 | `run` | 실제 운전. PLC START를 기다림, 허브로 보고 |
| 2 | `robot` | PLC 없이 로봇만 1사이클 (가짜 PLC). 티칭 확인. R3는 허공 운전(`--z-offset 100`)을 물어본다 |
| 3 | `dry` | 장비 없이 순서만 (가짜 PLC·로봇). 기록은 `ROBOT\logs\fake\` |

```powershell
run\r3.bat -Mode robot -Speed 0.2        # 메뉴 없이
run\r1.bat -Mode run -Extra "--cycles 1"  # 파이썬 스크립트에 그대로 (--trays-* 와 R1의 시작 칸·--new-housing 은 다시 시작할 때 빠짐)
run\hub.bat -Purpose demo                # 12/22 실운전 run purpose
run\hub.bat -ScreenOnLan                 # 라인 화면(8770)을 다른 PC에서도
```

R1·R2·비전은 보는 화면이 같이 열린다 (읽기만, R1·R2는 `-NoWatch`로 끔. 비전은 최소화된 창을 닫으면 꺼짐): R1 http://127.0.0.1:8781 , R2 http://127.0.0.1:8782 , 비전1 http://127.0.0.1:8783 , 비전2 http://127.0.0.1:8784 . 전압은 허브 화면 http://127.0.0.1:8770/voltage . R2는 `run\r2.bat -Script r2_topplace.py`도 같은 화면이 뜬다. 장비 없이 화면만 보려면 `run\r1.bat -Mode dry -Extra "--watch"`, `run\r2.bat -Mode dry -Extra "--watch --cycles 0"` (numpy 필요).

공통 옵션: `-NoPull` (git 안 건드림), `-NoHub` (허브 없이), `-Speed 0.2`.

## 허브 PC

- `run\hub.bat`은 `PACK_HUB_TOKEN`이 있으면 `--stations-host 0.0.0.0`으로 띄운다. 이전에 `pack_line.toml`에 직접 고쳐 둔 `host = "0.0.0.0"`은 이제 필요 없다. **되돌려야** pull이 된다: `git checkout bridge/config/pack_line.toml`.
- `BATTERY_API_URL` · `BATTERY_API_KEY`가 없으면 이벤트는 `bridge\logs\outbox`에 쌓인다.
- 시작 전에 `bridge.check_tags` 결과 마지막 몇 줄을 보여 준다.

## 고칠 때

`run\common.ps1`이 공통 함수. Windows PowerShell 5.1에서도 돌아야 한다 (`&&`, `?:`, `??` 금지). 한글이 있으니 **UTF-8 BOM**으로 저장.
