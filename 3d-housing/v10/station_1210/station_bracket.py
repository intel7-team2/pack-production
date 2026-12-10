"""
측정 스테이션 브래킷 — 우리 팩(v7) 기준 (2026-12-10 확정, 출력 파일은 이 폴더의 gcode · model)

좌표 (스테이션 기준, mm)
  x : 끝판 앞면 = 0, 앞(실린더 반대쪽) +
  y : 끝판 길이 방향, 끝판 가운데 = 0
  z : 팔레트 알루미늄 윗면 = 0, 위 +
치수 근거
  실린더 SMC CXSM15-50 (스트로크 50). 끝판 카탈로그 58 × 18(앞뒤) × 두께 10 (사진 어림 56.5)
  앞면 M4 탭 깊이 6, 2곳 간격 카탈로그 45 (버니어 44.2 ~ 44.3, 팀 그림 42) → 구멍 Ø5.0으로 다 받음
  끝까지 내려갔을 때 끝판 아랫면 ↔ 팔레트 윗면 109.1 · 110.0 (12-10 사진 두 장, 눈금 픽셀 읽기) → 109.5
  접점 연결부(바나나 잭): 전체 약 38.4, 몸통 약 15 (Ø 약 11 → 8), 육각 턱 약 4, 나사 봉 M4 (나사 약 15.5 + 끝 약 2.6)
  팀 그림: 핀 끝에 스프링 → 스프링이 접점에 닿고 나사 끝은 접점 위에서 멈추게
우리 팩 v7: 66 × 66 × 86.81, 위 측정 구멍 Ø9.6(입구 Ø12) 셀 A · D 위 간격 26, 접점 뒷면은 윗면에서 3.4 아래
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "model"))      # 팩 모델 (pack_model · pack_top · pack_v7)
import cadquery as cq                      # noqa: E402
import pack_model as b                     # noqa: E402
import pack_top as t                       # noqa: E402
import pack_v7 as v                        # noqa: E402
from pack_model import block, cyl, cone, funnel, rbox, union_all   # noqa: E402

# ───────── 실측 · 카탈로그 · 팩 ─────────
Z_EP_DOWN = 109.5          # 끝판 아랫면 (실린더 끝까지 내려감)
STROKE = 50.0
EP_W, EP_D, EP_H = 58.0, 18.0, 10.0
BOLT_PITCH = 45.0
ROD_D, ROD_PITCH = 8.0, 25.0
BODY_D, BODY_GAP = 28.0, 6.7   # 실린더 본체 앞뒤 폭(어림, 끝판 가운데 기준) · 다 올라갔을 때 끝판 윗면과의 틈(어림)
PACK_H = v.H7["TOTAL"]     # 86.81
BACK = t.BACK_DEPTH        # 3.4
Z_CONTACT = PACK_H - BACK  # 83.41 접점 뒷면
PITCH = 2 * b.h            # 26

# 접점 연결부 (바나나 잭)
CAP_H, CAP_D0, CAP_D1 = 15.0, 8.0, 11.0     # 아래 Ø8 → 위 Ø11
COLLAR_H, COLLAR_AF = 4.0, 4.9
STUD_L, STUD_D = 18.1, 4.0                  # 턱 아래 전체 (나사 15.5 + 끝 2.6)
THREAD_L = 15.5
NUT_AF, NUT_H = 7.0, 3.2                    # M4 너트
PLUG_D, PLUG_L = 11.0, 28.0                 # 위에 꽂는 바나나 플러그 + 선 (어림)
TIP_GAP = 2.0              # 나사 끝 ↔ 접점 뒷면 (기본값). 그 아래는 스프링이 눌려 닿음
ADJ = 3.0                  # 단자 높이 조절 범위 = 위 너트 ↔ 단자 턱 사이 틈 0 ~ 3 (기본 1.5). 단자를 돌리면 판 밑에 갇힌 아래 너트를 따라 오르내림 (한 바퀴 0.7)

# ───────── 브래킷 (목업 값) ─────────
WALL_W = 56.0              # 끝판(58 / 사진 56.5)보다 넘지 않게
WALL_T = 5.0
PLATE_T = 6.0
PROBE_X = 16.0             # 접점 줄: 끝판 앞면에서 (올라갈 때 플러그가 실린더 본체 옆을 5 mm 넘게 띄우고 지나가게)
PLATE_X1 = 23.0            # 바닥판 앞 끝
SLOT_Y = 2.0               # 접점 긴 구멍: 좌우 ±2
BOLT_HOLE = 5.0            # M4, 간격 44.2 ~ 45 모두 받음
PROBE_HOLE = 4.5
NUT_POCKET = (7.5, 3.4)    # 아래 너트 자리 맞변 · 깊이 (밑면에서). M4 너트 7.0 + 출력 오차 여유
RIB_T = 3.0
RIB_H, RIB_L = 10.0, 12.0  # 바깥 리브: 벽 쪽 높이(볼트 머리 아래까지) · 판 쪽 길이
MID_RIB_H, MID_RIB_L = 15.0, 11.0
TIE = (4.0, 2.0)           # 케이블 타이 구멍 (가운데 칸막이)
MARK_D = 0.6

Z_TIP = Z_CONTACT + TIP_GAP                    # 85.41
Z_COLLAR = Z_TIP + STUD_L                      # 육각 턱 밑면 103.51
Z_PT = Z_COLLAR - NUT_H - ADJ / 2              # 바닥판 윗면 98.81 (위 너트는 판 위, 너트 ↔ 턱 1.5)
Z_PB = Z_PT - PLATE_T                          # 바닥판 밑면 92.81
Z_WALL_TOP = Z_EP_DOWN + EP_H                  # 벽 윗면 = 끝판 윗면 (넘으면 올라갈 때 실린더 본체에 닿을 수 있음)
Z_BOLT = Z_EP_DOWN + EP_H / 2                  # 볼트 높이 = 끝판 두께 가운데
WALL_H = Z_WALL_TOP - Z_PB
PACK_CX = PROBE_X + b.h    # 팩 가운데: 측정 구멍 줄이 실린더 쪽
GAP_PLATE_PACK = Z_PB - PACK_H


def slot_xy(w, half, depth, x, y, z):
    """위아래로 뚫는, y 방향으로 긴 둥근 끝 구멍."""
    return cq.Workplane("XY").slot2D(2 * half + w, w, angle=90).extrude(depth).translate((x, y, z))


def tri_rib(y0, thick, h, l):
    """벽(x = WALL_T)과 판 윗면(z = Z_PT) 사이 삼각 리브. y0 ~ y0 + thick."""
    pts = [(WALL_T - 0.01, Z_PT - 0.01), (WALL_T - 0.01, Z_PT + h), (WALL_T + l, Z_PT - 0.01)]
    r = cq.Workplane("XZ").polyline(pts).close().extrude(-thick)
    bb = r.val().BoundingBox()
    return r.translate((0, y0 - bb.ymin, 0))


def hexp(af, h, x, y, z0):
    return cq.Workplane("XY").polygon(6, af / 0.8660254).extrude(h).translate((x, y, z0))


def bracket():
    wall = block(WALL_T, WALL_W, WALL_H, WALL_T / 2, 0, Z_PB)
    plate = block(PLATE_X1, WALL_W, PLATE_T, PLATE_X1 / 2, 0, Z_PB)
    br = wall.union(plate)
    for sy in (-1, 1):
        y0 = WALL_W / 2 - RIB_T if sy > 0 else -WALL_W / 2
        br = br.union(tri_rib(y0, RIB_T, RIB_H, RIB_L))
    br = br.union(tri_rib(-RIB_T / 2, RIB_T, MID_RIB_H, MID_RIB_L))
    cuts = []
    for sy in (-1, 1):
        cuts.append(cyl(BOLT_HOLE, WALL_T + 2, 0, 0, 0).rotate((0, 0, 0), (0, 1, 0), 90)
                    .translate((-1, sy * BOLT_PITCH / 2, Z_BOLT)))
        cuts.append(slot_xy(PROBE_HOLE, SLOT_Y, PLATE_T + 2, PROBE_X, sy * b.h, Z_PB - 1))
        for dy in (-SLOT_Y, SLOT_Y):
            cuts.append(hexp(NUT_POCKET[0], NUT_POCKET[1] + 0.1, PROBE_X, sy * b.h + dy, Z_PB - 0.1))
        cuts.append(block(NUT_POCKET[0], 2 * SLOT_Y, NUT_POCKET[1] + 0.1, PROBE_X, sy * b.h, Z_PB - 0.1))
    tw, th = TIE
    cuts.append(block(tw, RIB_T + 2, th, WALL_T + 3.0, 0, Z_PT + 4.5))
    # 표시: 판 윗면 + (y < 0, 셀 D) · − (y > 0, 셀 A)
    mx, my = PROBE_X + 3.0, b.h + 8.5
    cuts.append(block(4.0, 0.9, MARK_D + 0.1, mx, -my, Z_PT - MARK_D))
    cuts.append(block(0.9, 4.0, MARK_D + 0.1, mx, -my, Z_PT - MARK_D))
    cuts.append(block(4.0, 0.9, MARK_D + 0.1, mx, my, Z_PT - MARK_D))
    # 가운데 눈금 (접점 좌우 맞춤): 판 앞 끝 윗면에 1 mm 간격 5줄
    for i in range(-2, 3):
        L = 2.5 if i == 0 else 1.5
        for sy in (-1, 1):
            cuts.append(block(L, 0.6, 0.7, PLATE_X1 - L / 2, sy * b.h + i, Z_PT - 0.6))
    return br.cut(union_all(cuts))


# ───────── 참고 형상 (움직이는 쪽은 실린더 끝까지 내려간 위치로) ─────────
def end_plate():
    ep = block(EP_D, EP_W, EP_H, -EP_D / 2, 0, Z_EP_DOWN)
    return ep.cut(union_all(cyl(3.3, 7, 0, 0, 0).rotate((0, 0, 0), (0, 1, 0), -90).translate((0.5, sy * BOLT_PITCH / 2, Z_BOLT))
                            for sy in (-1, 1)))


def rods():
    return union_all(cyl(ROD_D, STROKE + BODY_GAP + 20, -EP_D / 2, sy * ROD_PITCH / 2, Z_WALL_TOP) for sy in (-1, 1))


def cyl_body(lift=0.0):
    """고정. lift = 움직이는 쪽이 올라간 양 (점검용으로 반대로 내려 씀)."""
    z0 = Z_WALL_TOP + STROKE + BODY_GAP - lift
    return block(BODY_D, 54, 90, -EP_D / 2, 0, z0)


def bolts():
    out = []
    for sy in (-1, 1):
        hd = cyl(7.0, 4.0, 0, 0, 0)
        sh = cyl(4.0, 10.0, 0, 0, -10.0)
        w = cyl(9.0, 0.8, 0, 0, -0.8)
        out.append(union_all([hd, sh, w]).rotate((0, 0, 0), (0, 1, 0), 90)
                   .translate((WALL_T + 0.8, sy * BOLT_PITCH / 2, Z_BOLT)))
    return union_all(out)


def probe(sy):
    """접점 연결부 하나: 몸통 · 육각 턱 · 나사 봉 · 위아래 너트 · 스프링 · 위에 꽂는 플러그."""
    x, y = PROBE_X, sy * b.h
    collar = hexp(COLLAR_AF + 2.0, COLLAR_H, x, y, Z_COLLAR)
    cap = cone(CAP_D0 / 2, CAP_D1 / 2, CAP_H, x, y, Z_COLLAR + COLLAR_H)
    stud = cyl(STUD_D, STUD_L, x, y, Z_TIP)
    hole = cyl(STUD_D, NUT_H + 2, x, y, 0)
    nut_up = hexp(NUT_AF, NUT_H, x, y, Z_PT).cut(hole.translate((0, 0, Z_PT - 1)))
    nut_dn = hexp(NUT_AF, NUT_H, x, y, Z_PB + 0.1).cut(hole.translate((0, 0, Z_PB - 1)))
    spring = cyl(5.0, Z_TIP + 6 - Z_CONTACT, x, y, Z_CONTACT).cut(cyl(STUD_D + 0.2, 20, x, y, Z_CONTACT - 1))
    plug = cyl(PLUG_D, PLUG_L, x, y, Z_COLLAR + COLLAR_H + CAP_H - 6)
    return {"cap": cap.union(collar), "metal": stud, "nut": nut_up.union(nut_dn), "spring": spring, "plug": plug}


def pack():
    pk = rbox(b.BODY, b.BODY, PACK_H, b.EDGE_R).translate((PACK_CX, 0, 0))
    c = []
    for sy in (-1, 1):
        x, y = PROBE_X, sy * b.h
        c.append(cyl(t.TOP_PROBE_D, BACK + 1, x, y, Z_CONTACT))
        c.append(funnel(t.TOP_PROBE_D, t.PROBE_FUN5, t.PROBE_FUN5, x, y, PACK_H, -1))
    return pk.cut(union_all(c))


def contacts():
    return union_all(block(12.0, 11.2, b.CT_T, PROBE_X - 0.7, sy * b.h, Z_CONTACT - b.CT_T) for sy in (-1, 1))


def pallet():
    al = block(100, 100, 8, PACK_CX, 0, -8)
    fr = block(78, 78, 5, PACK_CX, 0, 0).cut(block(70, 70, 7, PACK_CX, 0, -1))
    return al, fr


def _dist(a, c):
    return round(a.val().distance(c.val()), 2) if hasattr(a, "val") else round(a.distance(c), 2)


def check():
    """간격 점검 (내려간 상태 + 다 올라간 상태)."""
    br, bo, ep = bracket(), bolts(), end_plate()
    pa, pb = probe(-1), probe(1)
    res = {
        "바닥판 밑 ↔ 팩 윗면": round(GAP_PLATE_PACK, 2),
        "나사 끝 ↔ 접점 뒷면 (조절 범위)": f"{TIP_GAP - ADJ / 2:.1f} ~ {TIP_GAP + ADJ / 2:.1f}",
        "아래 너트 밑 ↔ 팩 윗면": round(Z_PB + 0.1 - PACK_H, 2),
        "끝판 아랫면 ↔ 팩 윗면": round(Z_EP_DOWN - PACK_H, 2),
        "벽 높이": round(WALL_H, 2),
        "브래킷 부피 cm3": round(br.val().Volume() / 1000, 2),
    }
    for nm, pp in (("+", pa), ("−", pb)):
        for other, s in (("볼트", bo), ("브래킷", br)):
            hit = pp["cap"].intersect(s)
            res[f"캡{nm} ∩ {other}"] = round(hit.val().Volume(), 3) if hit.vals() else 0
        res[f"캡{nm} ↔ 볼트"] = _dist(pp["cap"], bo)
        m = union_all([pp["metal"], pp["nut"], pp["spring"]])
        res[f"접점{nm} 금속 ↔ 끝판"] = _dist(m, ep)
        res[f"접점{nm} 금속 ↔ 볼트"] = _dist(m, bo)
    res["+ ↔ − 금속"] = _dist(union_all([pa["metal"], pa["nut"], pa["spring"]]), union_all([pb["metal"], pb["nut"], pb["spring"]]))
    # 다 올라간 상태: 움직이는 쪽 +50 → 고정된 본체를 -50 내려서 비교
    body = cyl_body(lift=STROKE)
    res["올라감: 플러그 ↔ 실린더 본체"] = _dist(union_all([pa["plug"], pb["plug"]]), body)
    res["올라감: 캡 ↔ 실린더 본체"] = _dist(union_all([pa["cap"], pb["cap"]]), body)
    res["올라감: 브래킷 ↔ 실린더 본체"] = _dist(br, body)
    res["올라감: 스프링 끝 ↔ 팩 윗면"] = round(Z_CONTACT + STROKE - PACK_H, 2)
    return res


if __name__ == "__main__":
    for k, val in check().items():
        print(f"{k:28s} {val}")
