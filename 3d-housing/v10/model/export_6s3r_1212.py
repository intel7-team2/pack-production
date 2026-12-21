"""6셀 시간 줄인 판: 밑구멍 Ø2.2 + 구멍 둘레만 보강 (2026-12-13).

12-12 개선판(벽 1.2 전체)은 29시간 3분. 늘어난 시간은 거의 벽 설정 때문(벽 0.8 · Ø2.2 = 25시간 17분).
→ 벽 설정은 0.8(PACK_v6_BODY) 그대로 두고, 나사 밑구멍 17곳 둘레에만 아주 얇은 고리 틈을 모델 안에 넣는다.
  슬라이서가 틈 양쪽에 벽을 그려서, 구멍 둘레만 벽 2줄 → 4줄(약 1.6)의 꽉 찬 고리가 된다.
  틈은 겉면에 닿지 않게 위 · 아래를 막아 둔다(입구 자리 · 자석 자리 · 구멍 끝에서 띄움).

실행 (3d-housing/v10/model 에서):
    python export_6s3r_1212.py [출력 폴더]    안 주면 model/out_print/6s3r
"""
import runpy
import sys
from pathlib import Path

import pack_model as b
import pack_v7 as v
import pack_6s3 as n
from pack_model import cyl, union_all

PILOT_NEW = 2.2
RING_R = PILOT_NEW / 2 + 0.8      # 구멍 벽 2줄(0.8) 바로 바깥
RING_W = 0.05                     # 틈 너비
END = 0.4                         # 틈을 구멍 양 끝 · 입구 자리에서 띄우는 길이

HERE = Path(__file__).resolve().parent
out = sys.argv[1] if len(sys.argv) > 1 else str(HERE / "out_print" / "6s3r")
v.PILOT7 = PILOT_NEW


def ring(x, y, z0, z1):
    return cyl(2 * (RING_R + RING_W), z1 - z0, x, y, z0).cut(cyl(2 * RING_R, z1 - z0 + 2, x, y, z0 - 1))


def checked(part, rings, name):
    r = union_all(rings)
    inside = part.intersect(r).val().Volume()
    total = r.val().Volume()
    assert abs(inside - total) < 1e-3, f"{name}: 고리 틈이 겉으로 나감 ({inside:.4f} / {total:.4f})"
    print(f"{name}: 고리 틈 {len(rings)}개, 모두 안쪽 (부피 {total:.3f})")
    return part.cut(r)


_body6, _lid6 = n.body6, n.lid6


def body6():
    Hb = n.H["BODY_H"]
    rs = [ring(px, py, n.MOUTH[1] + END, b.SCREW_DEPTH - END) for px, py in n.BOT_SCREWS]
    top = Hb - v.MAG_BODY_SEAT_S2                     # 자석 자리 바닥
    rs += [ring(px, py, top - b.SCREW_DEPTH + END, top - END) for px, py in n.MAGS]
    return checked(_body6(), rs, "본체")


def lid6():
    cap = b.LID_CAP
    rs = [ring(px, py, cap - v.TOP_PILOT7 + END, cap - n.MOUTH[1] - END) for px, py in n.TOP_SCREWS]
    bot = v.MAG_LID_SEAT_S2                           # 자석 자리 끝
    rs += [ring(px, py, bot + END, bot + v.MAG_PILOT_S2 - END) for px, py in n.MAGS]
    return checked(_lid6(), rs, "뚜껑")


n.body6, n.lid6 = body6, lid6
sys.argv = [str(HERE / "export_6s3.py"), out]
runpy.run_path(str(HERE / "export_6s3.py"), run_name="__main__")
print("밑구멍", v.PILOT7, "고리 반지름", RING_R, "너비", RING_W)
