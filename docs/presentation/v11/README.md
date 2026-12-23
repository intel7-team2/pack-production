# 발표 덱 v10

12/20 피드백으로 순서와 틀을 다시 짠 판. 25장 + 부록 5장, 약 14분 40초. v9는 그대로 둔다.

```
node build.js           # ../deck/cellpacktory-v10.html (공개 저장소에 있는 것만)
node build.js --local   # local/cellpacktory-v10.html (발표용, git에 안 올라감)
```

→ 또는 클릭: 다음 · ←: 앞 · G: 장 목록 · N: 대본 · F: 전체 화면 · `?all=1`: 모두 펼쳐 보기

| 파일 | 내용 |
|---|---|
| `slides.js` | 장표와 대본 |
| `parts.js` | 아이콘, 움직이는 3D 라인, 커밋 흐름 |
| `map.js` | 데이터 흐름 장의 움직이는 지도 (v9 것, 위치만 바꿈) |
| `commits.json` | 일정 장의 점: 커밋 시각과 파트 (이름 없음) |
| `line3d/` | 3D 라인: `poses.py`(티칭 좌표 → 관절각), `scene.html`, `render.js`(→ `media/line.json`). 로봇 둘레는 티칭 좌표, 상자 · 카메라 · 측정기 · 램프는 12/22 실물 사진에서 잰 자리. R2-R3 간격, 엘리베이터, HMI 1 · 4 자리는 어림. 고친 뒤 `node line3d/render.js` → `node build.js` |
| `media/mes.jpg` · `scada.jpg` | Team 장의 화면 (시뮬레이션) |
| `media/hmi_p01~04.jpg` | 웹 HMI v4.2 화면. `feat/web-panel`의 `panel --fake`로 찍은 시험 값 (비전 1 · R2 카메라 사진만 실물). 실물 캡처(1024×768)를 `local/media/`에 같은 이름으로 넣으면 바뀐다 |
| `media/twin2a.jpg` · `r2_cam.jpg` | 목차의 2A 트윈 · 비전 구성 장의 R2 카메라 사진 |
| `media/font.woff2` | Noto Sans KR (OFL), 한글 2,350자만 |
| `local/` | `team.json`, `media/`: 공개에 동의하지 않은 이름과 실물 사진. 커밋하지 않는다 |

사진, 라벨, 팩 값은 `local/` → `v10` → `../v9` → `../v8` 순서로 찾는다.

## 12/21에 넣을 것

`local/media/`에 넣고 다시 빌드하면 자리가 채워진다.

| 파일 | 장 |
|---|---|
| `line.mp4` | 부록 A0 백업 영상 왼쪽 (정면 고정, 가로) |
| `live3d.mp4` | 부록 A0 오른쪽 (같은 순간의 화면) |
| `p_r2.mp4` | 뚜껑 찾기 AI |
| `v2_live.jpg` | 공정 장 비전 2 단계의 작은 창 (가로 7:5, 없으면 그린 예시) |
| `data.jpg` · `hmi_p01.jpg` | 화면 (4:3 실물 화면으로) |
| `cover.jpg` · `end.jpg` | 표지 · 마지막 (없으면 3D 라인이 나온다) |

정리 장(`DID`)의 여섯 줄은 실물로 확인한 것만 남긴다. `pack.json`의 셀 극성은 `qr/cell_ids_detail.csv`와 반대라 12/20 사진과 R1 기록으로 확인한다.

숫자는 `slides.js`의 `todo(...)`를 찾아 바꾼다: 끝까지 간 팩, 잡은 불량, 셀 ID 기록, 공정별 시간, 뚜껑 성공. 팩 이력은 `pack.json`을 끝까지 간 팩으로 고친다 (`steps`, `result`, `boxmates`까지 바꾼 뒤 `sample`을 false로).
