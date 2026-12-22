# 최종 발표 v12 (초안)

다음 판 방향: [v13-plan.md](../v13-plan.md)

배경 → 키워드(판단 · 연결 · 기록) → 사례 → 역량 → 라인에서 증명 → 현장에 가져갈 것. 어두운 바탕에 12/22 실물 영상을 크게 쓴다.

```
node build.js            # local/cellpacktory-v12.html (local/media/의 영상과 같은 폴더 구조로 옮긴다)
node build.js --public   # cellpacktory-v12.html (저장소에 있는 것: 이름 없음, 영상 없으면 파일 이름만 표시)
node build.js --single   # local/cellpacktory-v12-single.html (한 파일, 전체 시연 영상 제외)
```

- `slides.js` 내용 · 대본, `deck.css` 모양, `local/` 영상 · 이름 (커밋하지 않는다). 영상이 없으면 자리 표시만 나온다.
- 키: → 다음, ← 이전, G 목록, N 대본, F 전체 화면. `?all=1`이면 모든 장을 세로로.
- 전압 모듈 실물 기판 사진이나 3D 그림은 `local/media/pcb.png`로 넣으면 구성 그림 대신 나온다.
- 영상에서 사람 얼굴과 장비 주소 스티커가 보이는 부분은 잘랐다. 전체 시연 영상(`demo.mp4`)은 원본 그대로다.

## 다른 PC에서 영상 채우기

1. 팀 Drive에서 12/22 원본을 한 폴더에 받는다 (`trace_4p_ok.MOV`, `trace_4p_plusminus_NG.MOV`, `trace_4p_retry.MOV`, `trace_6p_OK.MOV`, `lid_AI_01~03.MOV`, `lid_coord_01.MOV`, `hub_data_4p_good_NG.mp4`, `demo_v1_phone.mp4`). `전압측정.mp4`(12/21)는 Drive에 없어 팀장에게 받는다.
2. `bash media.sh <그 폴더>` → `local/media/`에 클립이 생긴다 (ffmpeg 필요, 약 3분). `cellpacktory-v12.html`을 열면 바로 나온다.
3. 판정 사진은 스크립트로 만들지 않는다. `demo_v1_phone.mp4`에서 캡처한다: `qrread` · `r2cam` · `v1_ok` · `v1_flip12` · `v1_miss` · `v1_6p` · `v2c_ok` · `v2c_ng` (`.png`). `volt_box.jpg` · `volt_rig.jpg`는 v11에 쓴 사진.
4. 이름: `v11/team.json` 형식으로 `local/team.json`을 두고 `node build.js`.
