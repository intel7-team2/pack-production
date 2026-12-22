# panel — 웹 HMI 패널 (12/21)

GP-Pro EX 화면 대신 쓰는 웹 화면. PLC 5대(`.150` `.140` `.130` `.120` `.110`)를 MC 프로토콜로 읽고,
정해 둔 버튼 비트만 PLC에 쓴다. 화면은 HMI 시안 12(새 형식)를 그대로 쓰고 `web/live.js`가 실제 값을 붙인다.

**라인 독립:** 래더는 이 패널이 쓴 값을 기다리지 않는다. 패널 · 서버가 꺼져도 라인은 그대로 돈다 (버튼 · 화면만 없어짐).

## 구성

```
서버 PC (192.168.3.179, panel.exe)      ── MC 5030 ──>  PLC 5대 (읽기 + 버튼 비트)
   │  http 8790 화면 · 8791 영상             <── 8590 ──  스테이션 중계 3대 (tools/station_share, 읽기 전용)
   └─> 패널 4대 (CIMON CM-NT15-A, Win7)       Edge 키오스크로 http://192.168.3.179:8790/#p=01~04 만 엶
```

| 파일 | 하는 일 |
|---|---|
| `server.py` | PLC 읽기(허브 `bridge`의 엔진) · 버튼 쓰기 · http 서버 · 화면 허용 목록 |
| `stations.py` | 스테이션 중계에서 카메라 · 로봇 위치 받기. 카메라 하나에 연결 하나(`Feed`)로 받아 여러 화면에 나눔 |
| `panel.toml` | 읽을 태그 · 버튼(`[[cmd]]`) · 알람. PLC 주소는 `bridge/config/pack_line.toml` |
| `web/live.js` | 화면에 실제 값 붙이기, 버튼 누르기, 종료 · 수동 조작 창 |
| `web/make_static.py` | 시안 12 HTML + `live.js` → `static/index.html` (시안 원본은 저장소 밖, 결과만 올림) |
| `fake.py` | 가짜 PLC · 가짜 로봇 (`--fake`) |
| `test_panel.py` | 단위 시험 (`py -3 -m unittest panel.test_panel`) |

## 켜기

```
py -3 -m panel --fake            # 시험: 가짜 PLC, http://127.0.0.1:8790
py -3 -m panel --no-browser      # 실물: 서버 PC에서
py -3 -m panel --view --page 02  # 화면만 (PLC에 안 붙음, 라인 망의 서버를 찾아 엶)
```

현장에서는 32비트 exe(`panel_build/README.md`)로 돌린다.

## 지켜야 할 것

- **PLC 열기 설정 5030은 한 줄에 한 클라이언트.** 서버를 두 대 켜면 나중 것이 그 PLC를 못 읽는다. 패널에서 옛 `panel.exe`(서버)를 켜지 않는다.
- 버튼은 `panel.toml`의 `[[cmd]]`에 있는 비트만 쓴다. 워드는 쓰지 않는다.
  - `kind = "ladder"`: 펄스 0.5초 (`r1Start` 등은 0.3초) 뒤 끔.
  - `kind = "robot"`: 켜 두고 로봇 프로그램이 끄면 '받음'. 정해진 시간 안에 안 끄면 서버가 끄고 "로봇이 안 받음". 비트가 켜진 채 남지 않는다.
  - `need`: 조건 태그(수동 권한 등). 안 맞으면 버튼이 잠기고 `why`의 글을 보여 준다. 로봇 프로그램도 권한을 다시 본다.
- 버튼은 서버 PC 화면에서 **허용한 패널 주소만** 누를 수 있다 (`screens.json`). 나머지는 보기 전용.
- 서버는 라인 망(192.168.3.x)에서만 받는다. 비밀번호 · 암호화는 없다 → 라인 망을 사무실 · 인터넷과 나눠 둔다.
- 운전자 화면에 번지를 보이지 않는다. 번지 보기는 왼쪽 위 로고를 2초 누를 때만.

## 긴급 정지 · 판정 사진 (V4.2)

- `panel.toml` `[estop]`: 한 번에 세울 곳. `send` = 0.5초 켰다 끔(벨트 `M107`), `clear` = 0만 씀(`.120` · `.110` 운전 비트 `M101`, 1은 서버가 거부), `hold` = 풀 때까지 켜 둠(R3 로봇 `.110 M300`). `POST /api/estop`, `POST /api/estop/off`. 쓰는 비트는 `[[cmd]]`와 같은 허용 목록을 지난다. 무엇이 서고 무엇이 안 서는지는 [docs/web-panel-1221.md](../docs/web-panel-1221.md).
- `POST /api/restart`: 긴급 정지 풀기 + 전체 시작 + R3 재개를 한 번에. 할 일이 남아 있으면 거부하고 까닭을 준다 (`server.py todo()`).
- `[zone.r1|r2|r3]`: 정지 ↔ 재개 버튼 하나. `POST /api/zone/<r1|r2|r3>/<stop|cancel|go>`. 정지는 하던 팩이 끝나는 때를 기다렸다가 보낸다.
- `shots.py`: 비전 판정이 나는 순간(`.140 D153` · `.130 D155`가 2 · 3. 완료 비트는 너무 짧아 놓친다) 중계에서 사진 한 장을 받아 `/api/shot/<V1|V2|QR|R2>.jpg`로 준다. `/api/state`의 `shots`에 번호 · 상태가 있고, 화면은 번호가 바뀔 때만 받는다. 영상(mjpg)은 쓰지 않는다.
- 머리줄 로고: `web/brand_logo_reverse.svg` (원본 `docs/brand/cellpacktory-logo-reverse.svg`).
- 시험: `py -3.12 -m unittest panel.test_panel panel.test_shots` (옛 중계로 볼 때는 `RELAY=<옛 station_share.py>`).

## V4: 화면이 스스로 하는 일과 재는 도구

- 화면은 값이 바뀔 때와 1초에 한 번만 다시 그린다. 서버가 `/api/state`에 표시(`sig`)를 붙이고, 같은 표시로 물으면 `{"same":1}`만 답한다.
- 로봇 위치는 `/api/robots` 한 번으로 (1초에 한 번).
- 패널 자기 보고 `POST /api/client`: 화면(1분마다 쪽 · 켠 시간 · JS 힙 · 노드 수)과 패널 지킴이(`deploy/` → `watch.js`, 윈도우가 잰 램 · 남은 커밋 · 브라우저 사용량)가 보낸다. `logs/screens-날짜.jsonl`. 누름 기록(짧게 뗌 · 거절)은 `logs/ui-날짜.jsonl`.
- 지킴이: 15초마다 `/api/seen`을 물어 두 번 이어 30초 넘게 조용하면 브라우저를 끄고 다시 연다. [종료]로 닫은 화면(`bye`)은 다시 열지 않는다. PLC에는 아무것도 안 보낸다.
- 서버 PC 화면에는 20초 넘게 안 묻는 패널이 '화면이 멈춤'으로 뜬다.
- 30분마다 스스로 새로 고침, 화면 파일이 바뀌면 30초 안에 새로 고침은 그대로.

| 도구 (`panel/tools`) | 하는 일 |
|---|---|
| `memsoak.py` | Edge를 띄워 화면마다 JS 힙(강제 정리 뒤) · 노드 수 · 레이아웃 횟수 · 프로세스 메모리를 시간대로 CSV에. v3 ↔ V4 나란히 재기 |
| `cssbench.py` | CSS를 덧씌웠을 때 CPU (움직임 · 그림자 값 비교). 기본은 그래픽 가속 끔 |
| `design_audit.js` | 1024 × 768 화면에서 글자 대비 · 글자 크기 · 누르는 곳 크기(mm) 점검. `{mark: true}`면 테두리 표시 |
| `shots.py` | 패널 크기 그대로 화면 사진. `--css`로 시안 덧씌우기 |

패널용 bat · 지킴이 · `메모리_확인.bat` 만들기: `py -3 panel/deploy/make_deploy.py 서버주소:포트 나갈폴더`.
`메모리_확인.bat`은 패널에서 읽기만 한다 (쓰기 보호 EWF 상태 · 램 · 페이지 파일 · 브라우저 크기 → 글 파일). 왜 재는지는 [작업 기록](../docs/web-panel-1221.md)의 '패널 메모리 부족 조사'.

번지 대조와 화면별 해석: [docs/hmi-panel-map-1221.md](../docs/hmi-panel-map-1221.md). 12/21 작업 기록: [docs/web-panel-1221.md](../docs/web-panel-1221.md).
