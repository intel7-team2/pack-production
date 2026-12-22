# 최종 발표 v12

배경 → 키워드(판단 · 연결 · 기록) → 사례 → 역량 → 라인에서 증명 → 현장에 가져갈 것. 어두운 바탕에 12/22 실물 영상을 크게 쓴다.

```
node build.js            # local/cellpacktory-v12.html (local/media/의 영상과 같은 폴더 구조로 옮긴다)
node build.js --single   # local/cellpacktory-v12-single.html (한 파일, 전체 시연 영상 제외)
```

- `slides.js` 내용 · 대본, `deck.css` 모양, `local/` 영상 · 이름 (커밋하지 않는다). 영상이 없으면 자리 표시만 나온다.
- 키: → 다음, ← 이전, G 목록, N 대본, F 전체 화면. `?all=1`이면 모든 장을 세로로.
- 전압 모듈 실물 기판 사진이나 3D 그림은 `local/media/pcb.png`로 넣으면 구성 그림 대신 나온다.
- 영상에서 사람 얼굴과 장비 주소 스티커가 보이는 부분은 잘랐다. 전체 시연 영상(`demo.mp4`)은 원본 그대로다.
