# V1 Cell Polarity Dataset (YOLOv8n · 3 Class)

- **Class IDs (고정)**: `0: pos` (+), `1: neg` (-), `2: empty` (빈 구멍)
- **라벨 형식**: 사진과 같은 이름의 `.txt`, 한 줄에 `class cx cy w h` (0~1 정규화)
- **빈 라벨 파일 (0바이트)** = 빈 레일 사진. "아무것도 없음"을 학습하는 배경 이미지로 정상 처리됩니다.
- **학습 시 Flip 절대 금지**: `fliplr=0.0`, `flipud=0.0` (좌우·상하 뒤집으면 시계방향 극성 배치가 바뀌므로 코드에서 고정)
- train / val은 서로 다른 촬영 세션으로 나눕니다 (랜덤 8:2 분할 금지). 감사(audit)가 SHA-256으로 중복을 잡습니다.

## 현재 수량 (2026-12-11)

| 분할 | 사진 | pos | neg | empty | 빈 레일 |
|---|---|---|---|---|---|
| train | 163 | 297 | 240 | 87 | 7 |
| val | 49 | 76 | 81 | 39 | 0 |

라벨은 `scripts/auto_label_v1.py`로 자동 생성한 뒤 눈으로 검수했습니다.

## 폴더 구조

```
datasets/v1_cell_polarity/
  data.yaml      # 학습할 때 이 PC의 절대경로로 자동 갱신됨
  train/images/  train/labels/
  val/images/    val/labels/
```

`data.yaml`의 `path`는 학습·감사 때 자동으로 현재 PC 경로로 다시 써지므로, 다른 PC에서 git 변경으로 보여도 무시해도 됩니다.
