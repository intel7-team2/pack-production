"""
배터리 팩 4S 하우징 — v7 개선안 (2026-12-09 밤, 목업 · 확정 전)

v5(다른 컴퓨터에서 뽑은 판, 팀이 실제로 조립한 것)를 바탕으로 12-09 팀 조립 확인 · 실측에서 정한 것만 바꾼다.
pack_top.py 의 v5 함수와 치수는 그대로 두고 여기서 따로 만든다.

  배치   : 팀 배치(설계의 좌우 거울)를 정식으로. B · D가 + 위, P+ = D 위, P− = A 위.
           위 접점판은 안의 자리만 180° 돌리고 핀 · 나사 자리는 그대로(뚜껑 몸통 핀 구멍과 맞음).
  높이   : 본체 +1.5 → 스프링 눌림 4.6 → 3.1 (12-10 실측: 셀을 넣고 뚜껑을 얹으면 4.60 뜸 = v5 눌림. 비스듬히 찍은 첫 사진은 4.3.
           12-09에는 눌림을 4.8로 보고 +1.8이었음)
  자석   : 본체 너트 자리 → 자석 자리 Ø8.5 × 3.15 (자석 사이 0.2), 뚜껑은 그대로 3.05
  나사   : 모두 구매한 3 × 10 접시머리. 밑구멍 Ø2.8 → 2.4, 바닥 머리 자리 깊이 3.0,
           위 모서리 밑구멍 6.0 → 8.5, 가운데 나사는 위에서 접시머리로
  접점   : 자리 12.3 × 11.5 + 돌기 4곳, 탭 자리 3.3, 짝은 0.7씩 안쪽(탭 끝 맞닿음), 단독은 탭 쪽 0.7,
           납땜 홈 3.4 × 4.0 × 깊이 1.0, 스프링 · 버튼 자리 표시
  바닥 턱: 본체 밑에 두께 1.2 · 구멍 Ø10.4 (버튼이 턱보다 0.4 안쪽 → 셀을 거꾸로 넣어도 닿지 않음)
  표시   : 본체 윗면 + 5 mm · − 4 mm, 위 접점판 윗면 측정 구멍 옆 + · −
  공구   : 아래 · 위 접점판 검사판 (스프링 자리만 구멍)
"""
import math
import cadquery as cq
import pack_model as b
import pack_top as t
from pack_model import block, rbox, cyl, cone, funnel, union_all, seg, ball, magnet

h, SLOTS = b.h, b.SLOTS
BODY, EDGE_R = b.BODY, b.EDGE_R

# ───────── 실물 (12-04 · 12-09 실측) ─────────
CELL_L7 = 68.3                 # 셀 2개 실측 68.0 · 68.6의 가운데 (± 0.4 로 봄)
CELL_LS = (68.0, 68.6)
NUB_D7, NUB_H7 = 5.75, 1.0     # 셀 + 꼭지 (12-09 실측)
SPRING_FREE7 = 10.9            # 스프링 누르지 않은 높이(판 앞면 위). 낱개 실측 10.4 · 11.1, 뚜껑 뜬 틈 4.60(정면 사진)에서 거꾸로 구한 값
BTN_UP = b.BUTTON_H - b.CT_T   # 버튼이 판 앞면에서 솟은 높이 0.89

# ───────── v7 치수 ─────────
RAISE7 = 1.5                               # 12-10: +1.8 → +1.5 (v5 실제 눌림 4.3 ~ 4.6 → 2.8 ~ 3.1, 접점 한계 2.4)
SQ_DEPTH_BOT7 = t.SQ_DEPTH_BOT5            # 아래 접점 자리 깊이 0.6 그대로 (판 0.51 + 0.09)
SEAT7 = (12.3, 11.5)                       # 접점 자리 (탭 방향 × 폭). v5 12.4 × 12.4
TABW7 = 3.3                                # 탭 자리 폭. v5 4.0
SHIFT7 = 0.7                               # 자리를 탭 쪽으로 옮긴 양 (짝 · 단독 모두)
GROOVE7 = (3.4, 4.0, 1.0)                  # 납땜 홈: 짝 방향 × 폭 × 판 뒷면에서 깊이
RIB_R, RIB_IN = 0.5, 0.25                  # 자리 옆벽 돌기: 반지름 · 자리 안으로 나온 양
PILOT7 = 2.4                               # 나사 밑구멍. v5 2.8
BOT_HEAD7 = 3.0                            # 바닥 나사 머리 윗면 깊이 (밑면에서). v5 1.35
BOT_CB7 = 6.2                              # 바닥 나사 머리 구멍 지름 (머리 Ø5.7 + 0.5)
TOP_PILOT7 = 8.5                           # 위에서 조이는 나사의 뚜껑 몸통 밑구멍 깊이. v5 6.0
MAG_BODY_SEAT7 = 3.15                      # 본체 자석 자리 깊이 → 자석 면이 윗면보다 0.15 낮음
LEDGE7_T, LEDGE7_D, LEDGE7_CH = 1.2, b.LEDGE_D, 0.5   # 본체 바닥 턱 (뚜껑 위 턱과 같은 값)
MARK7 = {"plus": (2.5, 5.0), "minus": (2.8, 4.0), "w": 1.0, "d": 0.4}   # 본체 윗면 표시: 가운데에서 거리 · 길이
BMARK7 = (3.8, 4.8, 0.4)                   # 접점판 표시 자리 (±x, ±y) · 깊이
TOP_SCREWS7 = list(t.TOP_CSK5) + [(0.0, 0.0)]
# 12-10 자석 보강 목업 (확정 전, 출력 파일 없음). s2 = 모서리 2장 겹침 / c1 = 모서리 1장 + 가운데 1곳
MAG_BODY_SEAT_S2 = MAG_BODY_SEAT7 + b.MAG_H   # 6.15: 자석 2장. 바깥 자석 면은 그대로 윗면보다 0.15 아래
MAG_LID_SEAT_S2 = b.MAG_SEAT + b.MAG_H        # 6.05
MAG_PILOT_S2 = b.SCREW_DEPTH - b.MAG_H        # 5.0: 뚜껑 쪽 밑구멍 (바닥 높이는 지금과 같음 → 위에서 오는 나사 밑구멍과 0.95 그대로). 본체는 8.0 그대로
MAG_CENTER = [(0.0, 0.0)]                     # c1: 가운데 자리 (변 가운데는 산맥형 가이드, 모서리는 한 곳뿐이라 남는 자리가 여기뿐)
SIDE_MARK7_Z = 9.0                            # c1: 옆면 표시 가운데가 본체 윗면에서 9.0 아래
GAUGE_T7, GAUGE_HOLE7, GAUGE_POCKET7, GAUGE_PIN7 = 3.0, 11.5, (9.0, 1.6), 5.0

# 셀 방향 · 접점 (팀 배치 = 설계의 좌우 거울)
UP7 = {"A": False, "B": True, "C": False, "D": True}                    # + 위
# 자리 가운데 (x, y) · 탭 방향. 짝은 탭 끝이 마주 보게 0.7씩 안쪽, 단독(A · D 위)은 탭(바깥) 쪽 0.7
BOT7 = {"A": (-h + SHIFT7, h, 0), "B": (h - SHIFT7, h, 180), "D": (-h + SHIFT7, -h, 0), "C": (h - SHIFT7, -h, 180)}
TOP7 = {"A": (-h - SHIFT7, h, 180), "D": (-h - SHIFT7, -h, 180), "B": (h, h - SHIFT7, -90), "C": (h, -h + SHIFT7, 90)}
BOT_TYPE7 = {s: ("spring" if UP7[s] else "button") for s in SLOTS}         # 아래: − 끝이 닿는 곳이 스프링
TOP_TYPE7 = {s: ("button" if UP7[s] else "spring") for s in SLOTS}
PROBE7 = {"P+": "D", "P-": "A"}

# v5 (설계 배치) 접점: 셀 가운데, 짝 탭 끝 사이 1.4
UP5 = t.UP_PLUS
BOT5 = {s: (x, y, t.BOT_TAB[s]) for s, (x, y) in SLOTS.items()}
TOP5 = {s: (x, y, t.TOP_TAB[s]) for s, (x, y) in SLOTS.items()}
BOT_TYPE5 = {s: ("spring" if UP5[s] else "button") for s in SLOTS}
TOP_TYPE5 = {s: ("button" if UP5[s] else "spring") for s in SLOTS}

# ───────── 높이 ─────────
Z_BOT_BACK = t.BOT_T - SQ_DEPTH_BOT7        # 아래 접점 판 뒷면 5.4 (v5 · v7 같음)
FACE_BOT = Z_BOT_BACK + b.CT_T              # 아래 접점 앞면 5.91
H5 = dict(Z_LID=t.Z_LID, Z_TP=t.Z_TP, Z_LID_TAB=t.Z_LID_TAB, FACE_TOP=t.FACE_TOP, TOTAL=t.TOTAL_H, BODY_H=t.BODY_H)
H7 = {k: v + RAISE7 for k, v in H5.items()}


def spring_len(H, cell_l=CELL_L7):
    """뚜껑을 닫았을 때 스프링 길이 (판 앞면 → 셀)."""
    return round(H["FACE_TOP"] - FACE_BOT - BTN_UP - cell_l, 3)


SPRING5, SPRING7 = spring_len(H5), spring_len(H7)          # 6.30 · 7.80
PRESS5, PRESS7 = round(SPRING_FREE7 - SPRING5, 2), round(SPRING_FREE7 - SPRING7, 2)      # 4.6 · 3.1


# ═════════════════════ 보조 형상 ═════════════════════
def cell7():
    """18650 (피복 Ø18.5), + 꼭지 Ø5.75 × 1.0 (실측). − 끝 z = 0."""
    body = cq.Workplane("XY").circle(b.CELL_D_NOM / 2).extrude(CELL_L7 - NUB_H7).edges().chamfer(0.5)
    return body.union(cyl(NUB_D7, NUB_H7, 0, 0, CELL_L7 - NUB_H7))


def screw310():
    """구매한 3 × 10 접시머리 철판피스 (실측: 머리 Ø5.7, 바깥 약 2.9, 끝 뾰족 약 2.7). 머리 윗면 z = 0, 나사부 +z."""
    return union_all([cone(2.85, 1.45, 1.4, 0, 0, 0), cyl(2.9, 5.95, 0, 0, 1.4), cone(1.45, 0.3, 2.65, 0, 0, 7.35)])


def ring(od, idd, hgt, x, y, z0):
    return cyl(od, hgt, x, y, z0).cut(cyl(idd, hgt + 1, x, y, z0 - 0.5))


def uv(x, y, a, u, v):
    """자리 가운데 (x, y), 탭 방향 a 기준 (u = 탭 쪽, v = 옆) → 평면 좌표."""
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    return x + u * c - v * s, y + u * s + v * c


def seat_cut(x, y, a, z0, depth):
    along, across = SEAT7
    sx, sy = (along, across) if abs(math.cos(math.radians(a))) > 0.5 else (across, along)
    return block(sx, sy, depth, x, y, z0)


def seat_ribs(x, y, a, z0, depth):
    """자리 옆벽 돌기 4곳 (벽에서 0.25 나옴). 탭 쪽 벽은 탭 자리를 피해 옆으로 3.5."""
    lu, lv = SEAT7[0] / 2, SEAT7[1] / 2
    off = RIB_R - RIB_IN
    pts = [(0, lv + off), (0, -lv - off), (-lu - off, 0), (lu + off, 3.5)]
    return union_all(cyl(2 * RIB_R, depth, *uv(x, y, a, u, v), z0) for u, v in pts)


def tab_slot7(x, y, ang, z0, depth):
    a = math.radians(ang)
    L = b.TAB_END + 0.5
    cx, cy = x + L / 2 * math.cos(a), y + L / 2 * math.sin(a)
    sx, sy = (L, TABW7) if abs(math.cos(a)) > 0.5 else (TABW7, L)
    return block(sx, sy, depth, cx, cy, z0)


def board_marks(types, z0, depth):
    """K1: 스프링 자리 = 겹동그라미(Ø4 · Ø2), 버튼 자리 = 점 Ø3. 자리 안쪽(판 가운데 쪽)에 음각."""
    mx, my, _ = BMARK7
    out = []
    for s, (x, y) in SLOTS.items():
        px, py = math.copysign(mx, x), math.copysign(my, y)
        if types[s] == "spring":
            out += [ring(4.0, 3.0, depth, px, py, z0), ring(2.0, 1.0, depth, px, py, z0)]
        else:
            out.append(cyl(3.0, depth, px, py, z0))
    return union_all(out)


def mag_seats7(face_z, direction, depth, pilot=None, pts=None):
    """자석 자리 Ø8.5 + 나사 밑구멍 Ø2.4 (자리 바닥에서 pilot, 기본 8.0). pts = 자리 위치 (기본 모서리 4곳)."""
    pilot = b.SCREW_DEPTH if pilot is None else pilot
    out = []
    for x, y in (b.CORNERS if pts is None else pts):
        if direction < 0:
            out += [cyl(t.MAG_SEAT_D5, depth + 0.1, x, y, face_z - depth),
                    cyl(PILOT7, pilot + 0.1, x, y, face_z - depth - pilot)]
        else:
            out += [cyl(t.MAG_SEAT_D5, depth + 0.1, x, y, face_z - 0.1), cyl(PILOT7, pilot + 0.1, x, y, face_z + depth - 0.1)]
    return union_all(out)


def side_marks7(H):
    """c1(가운데 자석) 제안: 윗면 가운데 표시 자리에 자석이 들어가므로 + · − 를 본체 옆면(±Y)에 음각. 가이드 골(깊이 4.4) 아래."""
    w, d, zc = MARK7["w"], MARK7["d"], H - SIDE_MARK7_Z
    out = []
    for s, (x, y) in SLOTS.items():
        sy = math.copysign(1, y)
        yc = sy * (BODY / 2 - (d - 0.1) / 2)
        L = MARK7["plus"][1] if UP7[s] else MARK7["minus"][1]
        out.append(block(L, d + 0.1, w, x, yc, zc - w / 2))
        if UP7[s]:
            out.append(block(w, d + 0.1, L, x, yc, zc - L / 2))
    return union_all(out)


def bottom_csk7(x, y, thick):
    """바닥 나사 머리 자리: Ø6.2 구멍을 밑면에서 3.0까지, 그 위 90° 접시 → Ø3.4."""
    return union_all([cyl(BOT_CB7, BOT_HEAD7 + 0.1, x, y, -0.1),
                      cone(2.85, b.SCREW_CLEAR / 2, 2.85 - b.SCREW_CLEAR / 2, x, y, BOT_HEAD7),
                      cyl(b.SCREW_CLEAR, thick + 1, x, y, -0.5)])


def polarity_marks7(H):
    """본체 윗면 가운데: + 위 셀(B · D) 쪽 십자 5 mm, − 위 셀(A · C) 쪽 막대 4 mm (6 mm는 가운데 자리가 모자람)."""
    w, d = MARK7["w"], MARK7["d"]
    out = []
    for s, (x, y) in SLOTS.items():
        sx, sy = math.copysign(1, x), math.copysign(1, y)
        if UP7[s]:
            c, L = MARK7["plus"]
            out += [block(L, w, d + 0.1, c * sx, c * sy, H - d), block(w, L, d + 0.1, c * sx, c * sy, H - d)]
        else:
            c, L = MARK7["minus"]
            out.append(block(L, w, d + 0.1, c * sx, c * sy, H - d))
    return union_all(out)


def probe_signs7(tt):
    """위 접점판 윗면: 측정 구멍 옆 + (D) · − (A), 5 mm."""
    out = []
    for k, s in PROBE7.items():
        x, y = SLOTS[s]
        cx = x + 10.0
        out.append(block(5.0, 1.0, 0.5, cx, y, tt - 0.4))
        if k == "P+":
            out.append(block(1.0, 5.0, 0.5, cx, y, tt - 0.4))
    return union_all(out)


# ═════════════════════ v7 출력 부품 ═════════════════════
def bottom7():
    """④ 아래 접점판 (팩 바닥)."""
    tb, dq = t.BOT_T, SQ_DEPTH_BOT7
    p = rbox(BODY, BODY, tb, EDGE_R).faces("<Z").edges().chamfer(b.FOOT_CHAMFER)
    c = [seat_cut(x, y, a, tb - dq, dq + 0.1) for x, y, a in BOT7.values()]
    xp = h - SHIFT7
    gl, gw, gd = GROOVE7
    for sy in (-1, 1):
        c.append(block(2 * xp, TABW7, dq + 0.1, 0, sy * h, tb - dq))                 # 탭이 눕는 자리
        c.append(block(gl, gw, gd + dq + 0.1, 0, sy * h, tb - dq - gd))              # 납땜 홈
    c += [bottom_csk7(x, y, tb) for x, y in t.C2_BOT_SCREWS]
    c.append(board_marks(BOT_TYPE7, tb - BMARK7[2], BMARK7[2] + 0.1))
    p = p.cut(union_all(c))
    p = p.union(union_all(seat_ribs(x, y, a, tb - dq - 0.01, dq + 0.01) for x, y, a in BOT7.values()))
    return p.union(union_all(t.pin5(x, y, tb - 0.01) for x, y in t.C2_BOT_PINS))


def body7(mag=None):
    """③ 본체: +1.5, 바닥 턱, 모서리 자석 자리, 밑구멍 Ø2.4, 표시.
    mag (12-10 자석 보강 목업, 확정 전): None = 지금 v7 (모서리 1장) / "s2" = 모서리 2장 겹침 / "c1" = 모서리 1장 + 가운데 1곳."""
    H = H7["BODY_H"]
    bd = rbox(BODY, BODY, H, EDGE_R).faces("<Z").edges().chamfer(b.FOOT_CHAMFER)
    fr, fz = t.FUN5
    for x, y in SLOTS.values():
        bd = bd.cut(cyl(b.HOLE_D, H - LEDGE7_T + 1, x, y, LEDGE7_T))
        bd = bd.cut(funnel(b.HOLE_D, fr, fz, x, y, H, -1))
        bd = bd.cut(cyl(LEDGE7_D, LEDGE7_T + 1, x, y, -0.5))
        bd = bd.cut(funnel(LEDGE7_D, LEDGE7_CH, LEDGE7_CH, x, y, 0, +1))
    if mag == "s2":
        bd = bd.cut(mag_seats7(H, -1, MAG_BODY_SEAT_S2))        # 밑구멍은 새 자리 바닥에서 8.0 그대로 → 3 × 12도 들어감
    else:
        bd = bd.cut(mag_seats7(H, -1, MAG_BODY_SEAT7))
    if mag == "c1":
        bd = bd.cut(mag_seats7(H, -1, MAG_BODY_SEAT7, pts=MAG_CENTER))
    bd = bd.cut(union_all(t.ridge_groove(a, H, -1) for a in t.LID_RIDGES))
    bd = bd.cut(union_all(cyl(PILOT7, b.SCREW_DEPTH + 0.1, x, y, -0.1) for x, y in t.C2_BOT_SCREWS))
    bd = bd.cut(union_all(t.pin_socket5(x, y, 0, +1) for x, y in t.C2_BOT_PINS))
    bd = bd.cut(side_marks7(H) if mag == "c1" else polarity_marks7(H))
    return bd.union(union_all(t.ridge(a, H) for a in t.BODY_RIDGES))


def lid7(mag=None):
    """② 뚜껑 몸통: 밑구멍 Ø2.4, 위에서 조이는 나사 3개 자리(깊이 8.5), 가운데 아래쪽 머리 구멍 없앰. mag 는 body7 과 같음."""
    cap = b.LID_CAP
    l = rbox(BODY, BODY, cap, EDGE_R).faces(">Z").edges().chamfer(b.FOOT_CHAMFER)
    fr, fz = t.LID_FUN5
    for x, y in SLOTS.values():
        l = l.cut(cyl(b.LID_HOLE_D, cap - b.LEDGE_T + 1, x, y, -1))
        l = l.cut(funnel(b.LID_HOLE_D, fr, fz, x, y, 0, +1))
        l = l.cut(cyl(b.LEDGE_D, b.LEDGE_T + 2, x, y, cap - b.LEDGE_T - 1))
        l = l.cut(funnel(b.LEDGE_D, t.LEDGE_CH5, t.LEDGE_CH5, x, y, cap, -1))
    if mag == "s2":
        l = l.cut(mag_seats7(0, +1, MAG_LID_SEAT_S2, MAG_PILOT_S2))
    else:
        l = l.cut(mag_seats7(0, +1, b.MAG_SEAT))
    if mag == "c1":
        l = l.cut(mag_seats7(0, +1, b.MAG_SEAT, pts=MAG_CENTER))
    l = l.cut(union_all(t.pin_socket5(x, y, cap, -1) for x, y in t.C2_LID_PINS))
    l = l.cut(union_all(cyl(PILOT7, TOP_PILOT7 + 0.1, x, y, cap - TOP_PILOT7) for x, y in TOP_SCREWS7))
    l = l.cut(union_all(t.ridge_groove(a, 0, +1) for a in t.BODY_RIDGES))
    return l.union(union_all(t.ridge(a, 0, down=True) for a in t.LID_RIDGES))


def top7():
    """① 위 접점판: v5의 자리를 180° 돌린 배치(짝 B–C, 단독 A · D + 측정 구멍), 핀은 v5 자리 그대로."""
    tt, dq = b.TOP_T, b.SQ_DEPTH_TOP
    p = rbox(BODY, BODY, tt, EDGE_R).faces(">Z").edges().chamfer(b.FOOT_CHAMFER)
    c = [seat_cut(x, y, a, -0.1, dq + 0.1) for x, y, a in TOP7.values()]
    yp = h - SHIFT7
    gl, gw, gd = GROOVE7
    c.append(block(TABW7, 2 * yp, dq + 0.1, h, 0, -0.1))                             # B–C 탭 자리
    c.append(block(gw, gl, dq + gd + 0.1, h, 0, -0.1))                               # 납땜 홈
    for s in PROBE7.values():
        x, y, a = TOP7[s]
        c.append(tab_slot7(x, y, a, -0.1, dq + 0.1))
        cx, cy = SLOTS[s]
        c.append(cyl(t.TOP_PROBE_D, tt + 1, cx, cy, -0.5))                           # 측정 구멍 = 셀 가운데 (간격 26)
        c.append(funnel(t.TOP_PROBE_D, t.PROBE_FUN5, t.PROBE_FUN5, cx, cy, tt, -1))
    for x, y in TOP_SCREWS7:
        c.append(t.csk5(x, y, tt, t.TOP_CSK_SINK5).mirror("XY").translate((0, 0, tt)))
    c.append(board_marks(TOP_TYPE7, -0.1, BMARK7[2] + 0.1))
    c.append(probe_signs7(tt))
    p = p.cut(union_all(c))
    p = p.union(union_all(seat_ribs(x, y, a, -0.01, dq + 0.01) for x, y, a in TOP7.values()))
    return p.union(union_all(t.pin5(x, y, -0.01).mirror("XY") for x, y in t.C2_LID_PINS))


def gauge7(springs, buttons, pins, n_id):
    """검사판 (판 위에 핀으로 맞춰 얹음): 스프링 자리만 구멍, 버튼 자리는 밑면 홈.
    스프링이 버튼 자리에 있으면 판이 뜨고, 버튼이 스프링 자리에 있으면 구멍으로 보인다. n_id = 구분 구멍 개수(아래 1 · 위 2)."""
    g = rbox(BODY, BODY, GAUGE_T7, EDGE_R)
    c = [cyl(GAUGE_HOLE7, GAUGE_T7 + 1, x, y, -0.5) for x, y in springs]
    c += [cyl(GAUGE_POCKET7[0], GAUGE_POCKET7[1] + 0.1, x, y, -0.1) for x, y in buttons]
    c += [cyl(GAUGE_PIN7, GAUGE_T7 + 1, x, y, -0.5) for x, y in pins]
    c += [cyl(3.0, GAUGE_T7 + 1, -4.0 * (n_id - 1) / 2 + 4.0 * i, -BODY / 2 + 5.0, -0.5) for i in range(n_id)]
    return g.cut(union_all(c))


# ═════════════════════ 배치 ═════════════════════
GROUPS7 = {
    "top": ("① 위 접점판", b.PLATE_COLOR, True, "출력"),
    "lid": ("② 뚜껑 몸통", (0.62, 0.72, 0.84), True, "출력"),
    "body": ("③ 본체", (0.87, 0.83, 0.75), True, "출력"),
    "bottom": ("④ 아래 접점판 (팩 바닥)", b.PLATE_COLOR, True, "출력"),
    "cells": ("18650 셀 (빨강 = + 위, 파랑 = − 위)", (0.82, 0.27, 0.23), False, "구매"),
    "ct_top": ("위 접점 (짝 1 · 단독 2)", (0.80, 0.80, 0.76), False, "구매"),
    "ct_bot": ("아래 접점 (짝 2)", (0.80, 0.80, 0.76), False, "구매"),
    "w_bot": ("아래 짝 잇는 선 Ø0.8", b.GREEN, False, "직접 납땜"),
    "w_top": ("위 짝 잇는 선 Ø0.8", b.GREEN, False, "직접 납땜"),
    "magnets": ("접시 자석 Ø7.7 × 3", (0.80, 0.36, 0.36), False, "구매"),
    "screws": ("나사 3 × 10 접시머리", (0.30, 0.32, 0.35), False, "구매"),
    "steel": ("M5 육각너트 (v5 본체)", (0.56, 0.58, 0.62), False, "구매"),
    "gauge": ("검사판 (출력 공구, 제안)", (0.95, 0.75, 0.20), True, "출력"),
}
EX = {"top": 88, "ct_top": 78, "w_top": 78, "lid": 64, "mag_lid": 56, "screw_lid": 46, "cell": 38, "mag_body": 26,
      "screw_body": 32, "body": 18, "ct_bot": 8, "w_bot": 8, "bottom": 0, "screw_bot": -16, "screw_top": 102}
N_COL, S_COL = t.N_COL, t.S_COL
RED_CELL, BLUE_CELL = (0.82, 0.27, 0.23), (0.18, 0.40, 0.79)
# 조립 단계 (뷰어의 '조립 순서' 슬라이더)
STEP = {"bottom": 1, "ct_bot": 2, "w_bot": 2, "body": 3, "screw_bot": 3, "mag_body": 4, "screw_body": 4, "steel": 4,
        "cell": 5, "lid": 6, "mag_lid": 6, "screw_lid": 6, "top": 7, "ct_top": 7, "w_top": 7, "screw_top": 8}


def tab_hole7(x, y, a):
    r = math.radians(a)
    return (x + b.TAB_HOLE * math.cos(r), y + b.TAB_HOLE * math.sin(r))


def staple7(h1, h2, z, down):
    """짝 탭 끝 구멍 두 개를 잇는 ㄷ자 선 Ø0.8 + 납 (탭 뒷면 쪽, 홈 깊이 1.0 안). 다리는 구멍 안쪽 끝(가운데 쪽 0.36)에 걸림.
    down=True: 판 뒷면이 아래(아래 접점판), False: 위(위 접점판)."""
    (x1, y1), (x2, y2) = h1, h2
    L = math.hypot(x2 - x1, y2 - y1)
    ux, uy = (x2 - x1) / L, (y2 - y1) / L
    k = 0.36
    p1, p2 = (x1 + ux * k, y1 + uy * k), (x2 - ux * k, y2 - uy * k)
    s = -1 if down else 1
    zb, zl = z + s * 0.4, z - s * 0.4
    return union_all([seg((*p1, zb), (*p2, zb), 0.8), seg((*p1, zb), (*p1, zl), 0.8), seg((*p2, zb), (*p2, zl), 0.8),
                      ball((*p1, zb), 0.4), ball((*p2, zb), 0.4), ball((*p1, z + s * 0.4), 0.55), ball((*p2, z + s * 0.4), 0.55)])


def pack_items(ver):
    """한 판(v5 · v7)의 팩 부품 목록. pos는 팩 가운데 기준. 반환: dict 목록 (name, key, shape, pos, rx, rz, group, color, ex, kind, st)."""
    out = []

    def add(name, key, shape, group, pos=(0, 0, 0), rx=0, rz=0, color=None, ex=0, kind="ref", stk=None):
        out.append(dict(name=name, key=key, shape=shape, pos=tuple(pos), rx=rx, rz=rz, group=group,
                        color=color or GROUPS7[group][1], ex=ex, kind=kind, st=STEP[stk or group]))

    sc, mc, cel = screw310(), t.magnet_csk(), cell7()
    if ver == "v7":
        H, up, bot, top, btype, ttype, spl = H7, UP7, BOT7, TOP7, BOT_TYPE7, TOP_TYPE7, SPRING7
        add("bottom_v7", "bottom_v7", bottom7(), "bottom", ex=EX["bottom"], kind="print")
        add("body_v7", "body_v7", body7(), "body", (0, 0, t.BOT_T), ex=EX["body"], kind="print")
        add("lid_v7", "lid_v7", lid7(), "lid", (0, 0, H["Z_LID"]), ex=EX["lid"], kind="print")
        add("top_v7", "top_v7", top7(), "top", (0, 0, H["Z_TP"]), ex=EX["top"], kind="print")
        for i, (x, y) in enumerate(t.C2_BOT_SCREWS):
            add(f"sb_v7_{i}", "screw310", sc, "screws", (x, y, BOT_HEAD7), ex=EX["screw_bot"], stk="screw_bot")
        for i, (x, y) in enumerate(TOP_SCREWS7):
            add(f"st_v7_{i}", "screw310", sc, "screws", (x, y, H["TOTAL"] - t.TOP_CSK_SINK5 - 0.45), rx=180, ex=EX["screw_top"], stk="screw_top")
        for i, (x, y) in enumerate(b.CORNERS):
            zb = H["Z_LID"] - (MAG_BODY_SEAT7 - b.MAG_H)
            add(f"mb_v7_{i}", "magnet_csk", mc, "magnets", (x, y, zb), rx=180, ex=EX["mag_body"], color=N_COL, stk="mag_body")
            add(f"smb_v7_{i}", "screw310", sc, "screws", (x, y, zb - 0.4), rx=180, ex=EX["screw_body"], stk="screw_body")
    else:
        H, up, bot, top, btype, ttype, spl = H5, UP5, BOT5, TOP5, BOT_TYPE5, TOP_TYPE5, SPRING5
        add("bottom_v5", "bottom_v5", t._bottom5("v5"), "bottom", ex=EX["bottom"], kind="print")
        add("body_v5", "body_v5", t._body5("v5"), "body", (0, 0, t.BOT_T), ex=EX["body"], kind="print")
        add("lid_v5", "lid_v5", t._lid5("v5"), "lid", (0, 0, H["Z_LID"]), ex=EX["lid"], kind="print")
        add("top_v5", "top_v5", t._top5("v5"), "top", (0, 0, H["Z_TP"]), ex=EX["top"], kind="print")
        for i, (x, y) in enumerate(t.C2_BOT_SCREWS):                                  # 머리가 접시 자리에 앉음 → 윗면 1.35
            add(f"sb_v5_{i}", "screw310", sc, "screws", (x, y, t.BOT_SINK + 0.35), ex=EX["screw_bot"], stk="screw_bot")
        for i, (x, y) in enumerate(t.TOP_CSK5):
            add(f"st_v5_{i}", "screw310", sc, "screws", (x, y, H["TOTAL"] - t.TOP_CSK_SINK5 - 0.45), rx=180, ex=EX["screw_top"], stk="screw_top")
        zc = H["Z_LID"] + b.LID_CAP - (b.LID_SCREW_L - b.LID_SCREW_ENGAGE) - 1.15           # 가운데: 둥근머리 자리에 접시머리
        add("sc_v5", "screw310", sc, "screws", (0, 0, zc), ex=EX["lid"] - 6, stk="screw_top")
        nut = t.hexnut(t.NUT5_AF, t.NUT5_H, t.NUT5_HOLE)
        for i, (x, y) in enumerate(b.CORNERS):
            add(f"nut_v5_{i}", "nut5", nut, "steel", (x, y, H["Z_LID"] - t.NUT5_H), rz=t.nut_angle(x, y), ex=EX["mag_body"], stk="steel")
    for i, (x, y) in enumerate(b.CORNERS):                                            # 뚜껑 자석 (자리 3.05, 면이 밑면보다 0.05 안)
        zl = H["Z_LID"] + b.MAG_SEAT - b.MAG_H
        add(f"ml_{ver}_{i}", "magnet_csk", mc, "magnets", (x, y, zl), ex=EX["mag_lid"], color=S_COL, stk="mag_lid")
        add(f"sml_{ver}_{i}", "screw310", sc, "screws", (x, y, zl + 0.4), ex=EX["screw_lid"], stk="screw_lid")

    spring, button = t.contact_real(True, spring_len=spl), t.contact_real(False)
    skey = f"ct_spring_{ver}"
    for s, (x, y) in SLOTS.items():
        if up[s]:   # + 위: − 끝이 아래 스프링 위
            add(f"cell_{s}_{ver}", "cell7", cel, "cells", (x, y, FACE_BOT + spl), color=RED_CELL, ex=EX["cell"], stk="cell")
        else:       # − 위: + 꼭지가 아래 버튼 위 (뒤집어 놓음)
            add(f"cell_{s}_{ver}", "cell7", cel, "cells", (x, y, FACE_BOT + BTN_UP + CELL_L7), rx=180, color=BLUE_CELL, ex=EX["cell"], stk="cell")
        bx, by, ba = bot[s]
        sp = btype[s] == "spring"
        add(f"ct_bot_{s}_{ver}", skey if sp else "ct_button", spring if sp else button, "ct_bot", (bx, by, Z_BOT_BACK), rz=ba, ex=EX["ct_bot"])
        tx, ty, ta = top[s]
        sp = ttype[s] == "spring"
        add(f"ct_top_{s}_{ver}", skey if sp else "ct_button", spring if sp else button, "ct_top", (tx, ty, H["Z_LID_TAB"]), rx=180, rz=ta, ex=EX["ct_top"])
    if ver == "v7":
        add("w_ab_v7", "w_ab_v7", staple7(tab_hole7(*bot["A"]), tab_hole7(*bot["B"]), Z_BOT_BACK, True), "w_bot", ex=EX["w_bot"])
        add("w_dc_v7", "w_dc_v7", staple7(tab_hole7(*bot["D"]), tab_hole7(*bot["C"]), Z_BOT_BACK, True), "w_bot", ex=EX["w_bot"])
        add("w_bc_v7", "w_bc_v7", staple7(tab_hole7(*top["B"]), tab_hole7(*top["C"]), H["Z_LID_TAB"], False), "w_top", ex=EX["w_top"])
    else:
        add("w_ab_v5", "w_ab_v5", t.staple_down(t.tab_hole("A", t.BOT_TAB), t.tab_hole("B", t.BOT_TAB), Z_BOT_BACK), "w_bot", ex=EX["w_bot"])
        add("w_dc_v5", "w_dc_v5", t.staple_down(t.tab_hole("D", t.BOT_TAB), t.tab_hole("C", t.BOT_TAB), Z_BOT_BACK), "w_bot", ex=EX["w_bot"])
        add("w_ad_v5", "w_ad_v5", b.staple(t.tab_hole("A", t.TOP_TAB), t.tab_hole("D", t.TOP_TAB), H["Z_LID_TAB"]), "w_top", ex=EX["w_top"])
    return out


def gauge_items(x0=-45.0, x1=45.0):
    """검사판 장면: 아래 접점판(왼쪽) · 뒤집은 위 접점판(오른쪽)에 접점을 넣고 검사판을 얹은 모습. 스프링은 누르지 않은 길이."""
    out = []

    def add(name, key, shape, group, pos, rx=0, rz=0, color=None, ex=0, kind="ref"):
        out.append(dict(name=name, key=key, shape=shape, pos=tuple(pos), rx=rx, rz=rz, group=group,
                        color=color or GROUPS7[group][1], ex=ex, kind=kind, st=0))

    free, button = t.contact_real(True, spring_len=b.SPRING_FREE), t.contact_real(False)
    tb, tt = t.BOT_T, b.TOP_T
    add("g_bottom", "bottom_v7", bottom7(), "bottom", (x0, 0, 0), kind="print")
    for s, (x, y, a) in BOT7.items():
        sp = BOT_TYPE7[s] == "spring"
        add(f"g_ctb_{s}", "ct_free" if sp else "ct_button", free if sp else button, "ct_bot", (x0 + x, y, Z_BOT_BACK), rz=a)
    for nm, p, q in (("ab", "A", "B"), ("dc", "D", "C")):
        add(f"g_w_{nm}", f"w_{nm}_v7", staple7(tab_hole7(*BOT7[p]), tab_hole7(*BOT7[q]), Z_BOT_BACK, True), "w_bot", (x0, 0, 0))
    sp_b = [(x0 + x, y) for s, (x, y) in SLOTS.items() if BOT_TYPE7[s] == "spring"]
    bt_b = [(x0 + x, y) for s, (x, y) in SLOTS.items() if BOT_TYPE7[s] == "button"]
    add("g_gauge_bot", "gauge_bot", gauge7([(x - x0, y) for x, y in sp_b], [(x - x0, y) for x, y in bt_b], t.C2_BOT_PINS, 1),
        "gauge", (x0, 0, tb), ex=40, kind="print")
    # 위 접점판: 뒤집어(x축 180°) 자리 면이 위로. 평면 위치는 (x, −y), 탭 각도는 −a
    add("g_top", "top_v7", top7(), "top", (x1, 0, tt), rx=180, kind="print")
    zf = tt - b.SQ_DEPTH_TOP
    for s, (x, y, a) in TOP7.items():
        sp = TOP_TYPE7[s] == "spring"
        add(f"g_ctt_{s}", "ct_free" if sp else "ct_button", free if sp else button, "ct_top", (x1 + x, -y, zf), rz=-a)
    hb, hc = tab_hole7(*TOP7["B"]), tab_hole7(*TOP7["C"])
    add("g_w_bc", "g_w_bc", staple7((hb[0], -hb[1]), (hc[0], -hc[1]), zf, True), "w_top", (x1, 0, 0))
    sp_t = [(x, -y) for s, (x, y) in SLOTS.items() if TOP_TYPE7[s] == "spring"]
    bt_t = [(x, -y) for s, (x, y) in SLOTS.items() if TOP_TYPE7[s] == "button"]
    add("g_gauge_top", "gauge_top", gauge7(sp_t, bt_t, [(x, -y) for x, y in t.C2_LID_PINS], 2), "gauge", (x1, 0, tt), ex=40, kind="print")
    return out


NETS7 = {
    "P+ (D 위)": ["ct_top_D_v7"], "P− (A 위)": ["ct_top_A_v7"], "B–C (위 짝)": ["ct_top_B_v7", "ct_top_C_v7", "w_bc_v7"],
    "A–B (아래 짝)": ["ct_bot_A_v7", "ct_bot_B_v7", "w_ab_v7"], "D–C (아래 짝)": ["ct_bot_D_v7", "ct_bot_C_v7", "w_dc_v7"],
}
FLOAT7 = {"나사": ["sb_v7_", "st_v7_", "smb_v7_", "sml_v7_"], "자석": ["mb_v7_", "ml_v7_"]}
