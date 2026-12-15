# CellPacktory 발표 자료

2C 실물 팩 조립 라인의 15분 발표입니다. 팩 하나를 기준으로 2A 셀 이력, 2C 조립·검사, 2B 후공정 디지털 트윈, DB 조회를 연결합니다.

| 자료 | 용도 |
| --- | --- |
| [발표 v4 (HTML)](deck/cellpacktory-2c-v4.html) | **최신.** 18장. 브라우저로 열면 발표 화면입니다. 아래 "보는 법" 참고. |
| [발표 v4 (PPTX)](deck/cellpacktory-2c-v4.pptx) | HTML 캡처 위에 빈 이미지 프레임을 얹은 파일. 목차 항목을 누르면 해당 장으로 갑니다. 발표자 노트에 시간과 멘트. |
| [스토리보드](storyboard.md) | 장 순서, 시간 배분, Why 출처 |
| [시연 촬영 계획](media/README.md) | 1분 55초 영상의 컷 순서와 촬영 우선순위 |
| [CellPacktory CI](../brand/cellpacktory-ci.svg) | 로고, 색상, 사용 기준 |
| [v3](deck/cellpacktory-2c-v3.html), [v2](deck/cellpacktory-2c-v2.html), [첫 초안](deck/cellpacktory-2c-draft.pptx) | 이전 버전. 첫 초안 PPTX는 안에 든 그림 12개가 0바이트라 그림이 비어 있습니다. |

## 보는 법 (HTML)

- 클릭, `→`, `Space`: 다음 장 · 우클릭, `←`: 이전 장 · `Home` / `End`: 처음 / 끝
- `G` 또는 왼쪽 아래 `☰` 버튼: 장 목록. 눌러서 바로 이동합니다. `작성 중` 장은 목록에 표시됩니다.
- 2번 목차 장에서 항목을 누르면 그 섹션 첫 장으로 갑니다.
- 주소 끝 `#7`은 7번 장으로 열기, `?all=1`은 모든 장을 세로로 이어서 보기(검토·인쇄용)입니다.

## 아직 채울 것

- **이미지 자리** (점선 프레임): 무엇을 넣을지 프레임 안에 적혀 있습니다. PPTX에서는 프레임을 지우고 같은 자리에 그림을 넣습니다.
- **Team (4번 장)**: 담당자 이름.
- **모니터링 (12번 장)**: HMI 사진, 브리지 라인 화면, Grafana 대시보드, 팩 ID 조회 캡처. 팩 Grafana 대시보드는 아직 없습니다.
- **시연 (13번 장)**: 실물 시연인지 영상인지 확인이 필요합니다. 실물이면 이 장에서 라인으로 넘어가고, 영상은 예비로 둡니다.
- **결과와 다음 섹션 (14–16번 장, `작성 중`)**: 검증 기준, 검증 결과, 회고(어려웠던 점 · 배운 점). 현장 시험과 팀원 내용을 모아 채웁니다. 16번 장 발표자 노트에 후보 두 가지를 적어 두었습니다.

## 고치는 법

문구와 배치의 원본은 [tools/build_html.js](tools/build_html.js)(장 내용), [tools/deck.css](tools/deck.css)(모양), [tools/deck_nav.js](tools/deck_nav.js)(넘기기·장 목록)입니다. 고친 뒤 `docs/presentation`에서:

```
node tools/build_html.js deck/cellpacktory-2c-v5.html
bash tools/make_pptx.sh deck/cellpacktory-2c-v5.html deck/cellpacktory-2c-v5.pptx
```

`make_pptx.sh`는 Edge(또는 `BROWSER`로 지정한 Chrome), node, `pptxgenjs`가 필요합니다. 고칠 때마다 파일명의 버전을 올리고 이전 파일은 덮어쓰지 않습니다.
