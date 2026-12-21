"""6셀 시안 3 + 나사 밑구멍 Ø2.4 → Ø2.2 출력용 STL (2026-12-12).

12-12 사용자: 전동 드릴로 3 × 10 철판피스를 박으니 살짝 헐렁 → 밑구멍을 줄이고, 본체 · 뚜껑 벽 0.8 → 1.2(슬라이서 설정)도 함께.
모양은 export_6s3.py 와 같고 v.PILOT7 만 2.2 로 바꾼다. 바뀌는 곳: 본체 바닥 밑구멍 4 · 뚜껑 위 밑구멍 5 · 자석 나사 밑구멍 8.
입구 자리 Ø3.4 × 0.6 · 깊이는 그대로.

실행 (3d-housing/v10/model 에서):
    python export_6s3h_1212.py [출력 폴더]    안 주면 model/out_print/6s3h
"""
import runpy
import sys
from pathlib import Path

import pack_v7 as v

PILOT_NEW = 2.2
HERE = Path(__file__).resolve().parent
out = sys.argv[1] if len(sys.argv) > 1 else str(HERE / "out_print" / "6s3h")
v.PILOT7 = PILOT_NEW
sys.argv = [str(HERE / "export_6s3.py"), out]
runpy.run_path(str(HERE / "export_6s3.py"), run_name="__main__")
print("밑구멍", v.PILOT7)
