"""v7 시험 조각 T7 (2026-12-10) — 30분 안에 뽑아 v7에서 새로 바뀐 값을 손으로 확인.

모든 자리는 팩 모델(pack_v7)에서 그대로 잘라 오거나 같은 함수로 만든다 (좌표 = 팩 좌표).
  P 판 조각 + 자석 기둥 (한 덩어리)
     판   : v7 아래 접점판 A 자리 둘레 윗부분 2.2 mm — 접점 자리 12.3 × 11.5 · 깊이 0.6 · 돌기 4곳 ·
            탭 자리 폭 3.3 (짝 가운데까지) · 납땜 홈 3.4 × 4.0 × 1.0 + 맞춤 핀 2개 (v5 핀 Ø4.0)
     기둥 : 본체 윗면 자석 자리 Ø8.5 × 3.15 + 밑구멍 Ø2.4 (끝까지 뚫음, 나사가 물리는 길이 5.0),
            기둥 Ø13 = 자리 + 벽 2.25 (팩 모서리와 같은 벽)
  Q 바닥 턱 조각 (따로 뽑을 수 있게 분리): 본체 바닥 턱 1.2 · 구멍 Ø10.4. P 핀에 끼우면 실제 팩과 같은 높이 관계
  R 자석 받침 (12-10): 지금 조립한 v5 팩의 본체 너트 자리(맞변 8.4 · 깊이 5.0)에서 자석 밑에 까는 원판 Ø7.6 · 구멍 Ø3.6
     두께 1.8 × 4 → 자석 면이 본체 윗면보다 0.2 낮음 (뚜껑 자석과 약 0.25) : v5 눌림 그대로 잠기는지
     두께 3.6 × 4 → 자석이 윗면 위로 1.6 → 뚜껑이 약 1.55 뜬 채 붙음 = v7(+1.5)과 같은 눌림 : 전압이 끊기지 않는지

실행 (3d-housing/v10/model 에서):  python test_v7.py [출력 폴더]
"""
import sys
from pathlib import Path

import cadquery as cq

import pack_model as b
import pack_top as t
import pack_v7 as v
from pack_model import block, cyl, funnel, union_all
from export_v7 import check_stl, bounds

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "out_print" / "test_v7"

X0, X1, Y0, Y1 = -20.0, 2.5, 4.4, 21.6       # 판 범위 (팩 좌표). 접점 자리 x −18.45 ~ −6.15 · y 7.25 ~ 18.75
P_T = 2.2                                    # 판 윗부분 두께: 자리 0.6 + 홈 1.0 + 바닥 0.6
Z_CUT = t.BOT_T - P_T
PINS = [(-3.5, 7.2), (-3.5, 18.8)]           # 맞춤 핀 (짝 쪽 두 곳)
WINDOW = (-3.0, 3.5, 10.0, 16.0)             # Q 창: 탭 끝 구멍(x −1.5) · 납땜 홈이 보이게
COL_D = 13.0                                 # 자석 기둥 Ø13
COL_C = (X0 - COL_D / 2 + 0.4, 13.0)         # 판 왼쪽에 0.4 겹쳐 붙임
PILOT_ENG = 5.0                              # 기둥 밑구멍 길이 (끝까지 뚫음)
Q_X0 = X0 + 0.7                              # Q 왼쪽 끝: 자리 벽 위, 기둥과 0.3 띄움
GAP = 6.0
R_D, R_HOLE = 7.6, 3.6                       # 받침: 자석(Ø7.7)보다 조금 작게 · 3 × 10 나사가 그냥 지나감
R_T = (1.8, 3.6)                             # 받침 두께 (층 0.2의 배수)
R_N, R_PITCH, R_GAP = 4, 10.6, 3.5           # 두께마다 4개 · 가운데 간격 (사이 3.0 → 라프트가 한 덩어리) · P와 띄움


def piece_p():
    box = block(X1 - X0, Y1 - Y0, P_T, (X0 + X1) / 2, (Y0 + Y1) / 2, Z_CUT)
    p = v.bottom7().intersect(box).translate((0, 0, -Z_CUT))
    p = p.union(block(3.6, 2.2, 0.55, -3.8, Y0 + 1.1, P_T - 0.55))   # 판 표시 ●는 테두리에 걸려 메움
    p = p.union(union_all(t.pin5(x, y, P_T - 0.01) for x, y in PINS))
    # 자석 기둥
    H = v.MAG_BODY_SEAT7 + PILOT_ENG
    cx, cy = COL_C
    col = cyl(COL_D, H, cx, cy, 0)
    col = col.cut(cyl(t.MAG_SEAT_D5, v.MAG_BODY_SEAT7 + 0.1, cx, cy, H - v.MAG_BODY_SEAT7))
    col = col.cut(cyl(v.PILOT7, H + 1, cx, cy, -0.5))
    return p.union(col)


def piece_q():
    T = v.LEDGE7_T
    x, y = b.SLOTS["A"]
    q = block(X1 - Q_X0, Y1 - Y0, T, (Q_X0 + X1) / 2, (Y0 + Y1) / 2, 0)
    q = q.cut(cyl(v.LEDGE7_D, T + 1, x, y, -0.5)).cut(funnel(v.LEDGE7_D, v.LEDGE7_CH, v.LEDGE7_CH, x, y, 0, +1))
    q = q.cut(union_all(cyl(t.PIN_HOLE, T + 1, px, py, -0.5).union(funnel(t.PIN_HOLE, t.PIN_CHAMFER, t.PIN_CHAMFER, px, py, 0, +1))
                        for px, py in PINS))
    wx0, wx1, wy0, wy1 = WINDOW
    return q.cut(block(wx1 - wx0, wy1 - wy0, T + 1, (wx0 + wx1) / 2, (wy0 + wy1) / 2, -0.5))


def piece_r(th):
    return cyl(R_D, th).cut(cyl(R_HOLE, th + 1, 0, 0, -0.5))


def pucks(cx, y_top):
    """받침 8개: 윗줄 = 얇은 것 4개, 아랫줄 = 두꺼운 것 4개. y_top = 윗줄의 위쪽 끝."""
    out = []
    for row, th in enumerate(R_T):
        y = y_top - R_D / 2 - row * R_PITCH
        for i in range(R_N):
            out.append(piece_r(th).translate((cx + (i - (R_N - 1) / 2) * R_PITCH, y, 0)))
    return union_all(out)


def centered(wp):
    x0, y0, z0, x1, y1, z1 = bounds(wp.val())
    return wp.translate((-(x0 + x1) / 2, -(y0 + y1) / 2, -z0))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    P, Q = piece_p(), piece_q()
    px0, py0, _, px1, py1, _ = bounds(P.val())
    qx0, qy0, _, qx1, qy1, _ = bounds(Q.val())
    PQ = P.union(Q.translate((px1 + GAP - qx0, 0, 0)))               # Q를 P 오른쪽에 (같은 y)
    R = pucks((px0 + px1) / 2, py0 - R_GAP)                          # P 아래쪽(−y)에 받침 8개
    PR = P.union(R)
    for name, wp in (("T7_P_plate_magnet", centered(P)), ("T7_Q_ledge", centered(Q)), ("T7_PQ_all", centered(PQ)),
                     ("T7_R_risers", centered(R)), ("T7_PR_all", centered(PR))):
        path = OUT / f"{name}.stl"
        wp.val().exportStl(str(path), tolerance=0.01, angularTolerance=0.1)
        r = check_stl(path)
        print(name, r, "valid", wp.val().isValid())
