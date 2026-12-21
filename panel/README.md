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

번지 대조와 화면별 해석: [docs/hmi-panel-map-1221.md](../docs/hmi-panel-map-1221.md). 12/21 작업 기록: [docs/web-panel-1221.md](../docs/web-panel-1221.md).
