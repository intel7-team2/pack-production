# V1 Cell Polarity Dataset (YOLOv8n · 3 Class)

- **Class IDs (고정)**: `0: pos` (+), `1: neg` (-), `2: empty` (빈 구멍)
- **권장 수량**: `train` **150장 Raw** + 별도 세션 `val` **40장 Raw** (총 190장, 랜덤 8:2 분할 금지)
- **Roboflow Export 규칙**: YOLOv8 포맷, **Augmentation = 0 (Raw)**, Grayscale/Auto-Orient 외 변형 금지
- **학습 시 Flip 절대 금지**: `fliplr=0.0`, `flipud=0.0` (2×2 시계방향 극성 배치를 보존하기 위해 코드에서 강제 고정)

## 폴더 구조

```
datasets/v1_cell_polarity/
  data.yaml
  train/
    images/   # 150장 (정상 60, 역극성 45, 누락 30, 조명/반사 15)
    labels/   # 동명 .txt (class cx cy w h)
  val/
    images/   # 별도 세션 40장 (정상 16, 역극성 12, 누락 8, 조명/반사 4)
    labels/   # 동명 .txt
```
