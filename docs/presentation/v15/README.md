# v15 (2026-12-23)

- 대본: `local/script.md` (`## 번호` 하나 = 장 하나). 고치고 `node build.js`를 돌리면 덱의 대본(N)도 바뀐다
- `node build.js` → `local/cellpacktory-v15.html` (`local/media/`를 옆에 두고 연다), `--single` → 영상까지 한 파일
- 시연 장의 HMI: `local/hmi.txt`의 주소를 보기 전용으로 띄운다. 연결이 안 되면 캡처(`hmi4.jpg`)가 보인다
- 넣으면 바뀌는 사진 (`local/media/`): `ph_weld.jpg` 용접, `ph_haenong.jpg` · `ph_sungwoo.jpg` · `ph_factory.jpg` 도입 사례, `logo_kbiz.svg` 중소기업중앙회, `logo_motir.png` 산업통상부
- `battery.jpg`: 8장 첫 화면 이미지 (직접 렌더링)
- `ph_cammount.jpg`(카메라 고정대)를 넣으면 부록 "직접 만든 부품"에 한 칸이 더 생긴다
- 이름, 주소, 영상, 사진은 `local/`에만 있고 커밋하지 않는다
