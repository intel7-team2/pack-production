"""측정 스테이션 브래킷 출력 파일 내보내기 (2026-12-10 확정).
python export_station.py [슬라이싱용 복사 폴더]  →  이 폴더의 model/ (STL = 출력 자세, STEP = 설치 좌표)
3DWOX 파일 창에 한글 경로를 넣기 어려우면 영문 경로 폴더를 인자로 준다. STL 을 거기에도 복사한다.
"""
import shutil
import sys
from pathlib import Path

import cadquery as cq
import numpy as np
import station_bracket as sb

OUT = Path(__file__).resolve().parent
WORK = Path(sys.argv[1]) if len(sys.argv) > 1 else None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "model").mkdir(exist_ok=True)
    br = sb.bracket()
    # 출력 자세: 설치 모습 그대로 (바닥판 밑면이 베드), 베드 가운데로
    pr = br.translate((0, 0, -sb.Z_PB))
    bb = pr.val().BoundingBox()
    pr = pr.translate((-(bb.xmin + bb.xmax) / 2, -(bb.ymin + bb.ymax) / 2, 0))
    stl = OUT / "model" / "ST_bracket.stl"
    cq.exporters.export(pr, str(stl), tolerance=0.02, angularTolerance=0.1)
    cq.exporters.export(br, str(OUT / "model" / "ST_bracket_설치좌표.step"))
    if WORK is not None:
        shutil.copy2(stl, WORK / "ST_bracket.stl")
    bb = pr.val().BoundingBox()
    print("출력 크기", round(bb.xlen, 2), round(bb.ylen, 2), round(bb.zlen, 2), "부피 cm3", round(pr.val().Volume() / 1000, 2))
    print("유효한 솔리드", pr.val().isValid(), "솔리드 수", len(pr.solids().vals()))
    # 층 단면 넓이 (0.2 간격) — 공중에 뜬 층이 없는지, 바닥 넓이
    prev = None
    for z in np.arange(0.1, bb.zlen, 0.2):
        sec = pr.section(z)
        a = sum(f.Area() for f in sec.faces().vals())
        if prev is not None and a > prev * 1.6 and a - prev > 30:
            print(f"  층 넓이 급증 z={z:.1f}: {prev:.0f} → {a:.0f} mm² (아래에 받침 없는 면 확인)")
        prev = a
    print("바닥 넓이 mm²", round(sum(f.Area() for f in pr.section(0.1).faces().vals()), 1))


if __name__ == "__main__":
    main()
