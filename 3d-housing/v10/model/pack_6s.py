"""
배터리 팩 6S(셀 6개 직렬) 하우징 — 가상 설계 (2026-12-11, 목업 · 확정 전, 출력 파일 없음)

지금 출력 중인 4S v7 · 자석 2장 겹침(s2) 판의 높이 · 부품 구성 · 접점 · 자석 · 나사 방식을 그대로 두고,
셀을 2 × 3으로 늘린다. 셀 간격 26 그대로 → 팩 92 × 66 (4S는 66 × 66). pack_v7.py 는 고치지 않는다.

조건 (근거)
  C1 팔레트 = 기존 알루미늄 판 98 × 98 × 5, 구멍 8개, 가공하지 않음 (12-03 사진)
  C2 팩은 4셀 또는 6셀, 셀은 직렬, 팔레트 QR로 구분 (docs/process.md)
  C3 그리퍼 벌림 100 → 잡는 면 사이 폭은 66 (12-03 기록)
  C4 4S v7 s2 와 같은 높이 · 접점 · 자석 · 나사 (같은 부품을 사서 같은 방법으로 조립)  ← 제 가정
  C5 프린터 3DWOX 1 (베드 210 × 200)

배치 (위에서 본 모습, X = 팩 긴 쪽)
      6(− 위)  5(+ 위)  4(− 위)          y = +13
      1(+ 위)  2(− 위)  3(+ 위)          y = −13
      x=−26    x=0      x=+26
  직렬 순서 1 → 2 → 3 → 4 → 5 → 6.  P+ = 1 위, P− = 6 위 (4S 의 D · A 와 같은 쪽 · 같은 간격 26)
  아래 짝 1–2 · 3–4 · 5–6, 위 짝 2–3 · 4–5, 위 단독 1 · 6 (측정 구멍)
"""
import math

import cadquery as cq

import pack_model as b
import pack_top as t
import pack_v7 as v
from pack_model import block, rbox, cyl, cone, funnel, union_all

P, h = b.PITCH, b.h                         # 26, 13
BX, BY = b.BODY + P, b.BODY                 # 92 × 66
EDGE_R = b.EDGE_R

CELLS = {1: (-P, -h), 2: (0.0, -h), 3: (P, -h), 4: (P, h), 5: (0.0, h), 6: (-P, h)}
UP = {1: True, 2: False, 3: True, 4: False, 5: True, 6: False}          # + 위
CHAIN = [1, 2, 3, 4, 5, 6]
BOT_PAIRS = [(1, 2), (3, 4), (5, 6)]
TOP_PAIRS = [(2, 3), (4, 5)]
PROBE = {"P+": 1, "P-": 6}
QUADS = [(-h, 0.0), (h, 0.0)]                # 셀 4개 사이 가운데 두 곳


def _ang(a):
    return (a + 180.0) % 360.0 - 180.0


def pair_seats(p, q):
    """짝 두 자리: 탭 끝이 마주 보게 0.7씩 안쪽 (v7 과 같음). 반환 {셀: (x, y, 탭 각도)}."""
    (x1, y1), (x2, y2) = CELLS[p], CELLS[q]
    ux, uy = (x2 - x1) / P, (y2 - y1) / P
    a = math.degrees(math.atan2(uy, ux))
    s = v.SHIFT7
    return {p: (x1 + s * ux, y1 + s * uy, _ang(a)), q: (x2 - s * ux, y2 - s * uy, _ang(a + 180))}


BOT, TOP = {}, {}
for _p, _q in BOT_PAIRS:
    BOT.update(pair_seats(_p, _q))
for _p, _q in TOP_PAIRS:
    TOP.update(pair_seats(_p, _q))
# 측정 패드 (12-11 사용자: "전극 찍는 위치는 동일하게") — 4셀 측정 구멍과 같은 자리 · 간격 26 · 같은 깊이.
# 셀 1 · 6 위 접점과 같은 접점(5223)을 하나씩 더 두고, 두 탭 끝을 짧은 선으로 납땜한다. 탭은 둘 다 바깥(긴 변 쪽).
PAD_XY = {"P+": (-h, -h), "P-": (-h, h)}
OUT_ANG = {"P+": -90.0, "P-": 90.0}
PAD_RAISE = 0.9      # 패드 밑은 셀이 없어 버튼(0.89)이 뚜껑 윗면에 닿음 → 위 접점판 자리를 0.9 더 깊게 파서 패드를 올려 앉힘
                     # (뚜껑에 자리를 파면 셀 구멍 가장자리가 뚫림). 그래서 패드 뒷면은 4셀 접점보다 0.9 얕다 (윗면에서 2.5, 4셀 3.4)
PAD = {}
for _k, _s in PROBE.items():
    _d = math.copysign(v.SHIFT7, CELLS[_s][1])
    TOP[_s] = (CELLS[_s][0], CELLS[_s][1] + _d, OUT_ANG[_k])
    PAD[_k] = (PAD_XY[_k][0], PAD_XY[_k][1] + _d, OUT_ANG[_k])
BOT_TYPE = {s: ("spring" if UP[s] else "button") for s in CELLS}       # 아래: − 끝이 닿는 곳이 스프링
TOP_TYPE = {s: ("button" if UP[s] else "spring") for s in CELLS}

# 나사 · 핀 · 자석 · 가이드: 4S 자리를 긴 쪽(X)으로 13씩 벌림
MP = b.MAG_POS                                                          # 26.5
CORNERS = [(sx * (MP + h), sy * MP) for sx in (-1, 1) for sy in (-1, 1)]    # (±39.5, ±26.5)
MAG_MID = [(-h, -MP), (h, MP)]               # 긴 변의 셀 사이 두 곳 중 가이드가 없는 쪽
MAGS = CORNERS + MAG_MID                     # 6곳 (스프링 6개 ↔ 4S 는 4개 · 4곳)
BOT_SCREWS = [(b.BASE_SCREW + h, b.BASE_SCREW), (-(b.BASE_SCREW + h), -b.BASE_SCREW)]   # (39, 26) · (−39, −26)
BOT_PINS = [(x + math.copysign(h, x), y) for x, y in t.C2_BOT_PINS]                     # (−39, 26) · (39, −19)
TOP_SCREWS = [(x + math.copysign(h, x), y) for x, y in t.TOP_CSK5] + list(QUADS)        # 모서리 2 + 가운데 2
LID_PINS = [(-(MP + h), 0.0), (h, t.C2_LID_PINS[1][1])]                                # (−39.5, 0) · (13, −22) 비대칭 (−13, 26.5는 P− 패드 탭 자리)
BODY_RIDGES = [(270.0, h), (180.0, h)]       # (각도, X 이동): 동쪽 짧은 변 · 남쪽 긴 변(x = +13)
LID_RIDGES = [(90.0, -h), (0.0, -h)]         # 서쪽 짧은 변 · 북쪽 긴 변(x = −13)

H = v.H7                                      # 높이는 v7 그대로
SPRING = v.SPRING7


# ═════════════════════ 보조 ═════════════════════
def plate(thick, bottom_chamfer):
    p = rbox(BX, BY, thick, EDGE_R)
    return p.faces("<Z" if bottom_chamfer else ">Z").edges().chamfer(b.FOOT_CHAMFER)


def pair_cuts(p, q, seats, z0, depth, gz0, gdepth):
    """짝 사이 탭이 눕는 자리 + 가운데 납땜 홈."""
    (x1, y1, _), (x2, y2, _) = seats[p], seats[q]
    L = math.hypot(x2 - x1, y2 - y1)
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    gl, gw, _ = v.GROOVE7
    if abs(x2 - x1) > abs(y2 - y1):
        return [block(L, v.TABW7, depth, mx, my, z0), block(gl, gw, gdepth, mx, my, gz0)]
    return [block(v.TABW7, L, depth, mx, my, z0), block(gw, gl, gdepth, mx, my, gz0)]


def mark_xy(s):
    """접점판 표시(◎ · ●) 자리: 셀 4개 사이 가운데 쪽."""
    x, y = CELLS[s]
    qx = -h if (x < 0 or (x == 0 and y < 0)) else h
    return qx + math.copysign(v.BMARK7[0], x - qx), math.copysign(v.BMARK7[1], y)


def board_marks(types, z0, depth):
    out = []
    for s in CELLS:
        px, py = mark_xy(s)
        if types[s] == "spring":
            out += [v.ring(4.0, 3.0, depth, px, py, z0), v.ring(2.0, 1.0, depth, px, py, z0)]
        else:
            out.append(cyl(3.0, depth, px, py, z0))
    return union_all(out)


def polarity_marks(Hb):
    """본체 윗면: 셀 4개 사이 가운데 두 곳에 v7 과 같은 + · − 표시 (가운데 셀 2 · 5 는 두 번)."""
    w, d = v.MARK7["w"], v.MARK7["d"]
    out = []
    for qx, qy in QUADS:
        for s, (x, y) in CELLS.items():
            if abs(x - qx) > P / 2 + 0.1:
                continue
            sx, sy = math.copysign(1, x - qx), math.copysign(1, y)
            if UP[s]:
                c, L = v.MARK7["plus"]
                out += [block(L, w, d + 0.1, qx + c * sx, c * sy, Hb - d), block(w, L, d + 0.1, qx + c * sx, c * sy, Hb - d)]
            else:
                c, L = v.MARK7["minus"]
                out.append(block(L, w, d + 0.1, qx + c * sx, c * sy, Hb - d))
    return union_all(out)


def probe_signs(tt):
    out = []
    for k, s in PROBE.items():
        x, y = PAD_XY[k]
        cx = x + 10.0
        out.append(block(5.0, 1.0, 0.5, cx, y, tt - 0.4))
        if k == "P+":
            out.append(block(1.0, 5.0, 0.5, cx, y, tt - 0.4))
    return union_all(out)


def ridges(lst, z0, down=False):
    return union_all(t.ridge(a, z0, down=down).translate((dx, 0, 0)) for a, dx in lst)


def ridge_grooves(lst, face_z, direction):
    return union_all(t.ridge_groove(a, face_z, direction).translate((dx, 0, 0)) for a, dx in lst)


# ═════════════════════ 출력 부품 4개 ═════════════════════
def bottom6():
    """④ 아래 접점판 92 × 66 × 6: 짝 1–2 · 3–4 · 5–6."""
    tb, dq = t.BOT_T, v.SQ_DEPTH_BOT7
    gd = v.GROOVE7[2]
    p = plate(tb, True)
    c = [v.seat_cut(x, y, a, tb - dq, dq + 0.1) for x, y, a in BOT.values()]
    for pq in BOT_PAIRS:
        c += pair_cuts(*pq, BOT, tb - dq, dq + 0.1, tb - dq - gd, gd + dq + 0.1)
    c += [v.bottom_csk7(x, y, tb) for x, y in BOT_SCREWS]
    c.append(board_marks(BOT_TYPE, tb - v.BMARK7[2], v.BMARK7[2] + 0.1))
    p = p.cut(union_all(c))
    p = p.union(union_all(v.seat_ribs(x, y, a, tb - dq - 0.01, dq + 0.01) for x, y, a in BOT.values()))
    return p.union(union_all(t.pin5(x, y, tb - 0.01) for x, y in BOT_PINS))


def body6():
    """③ 본체 92 × 66 × 56.31: 셀 구멍 6, 바닥 턱, 자석 2장 자리 6곳, 가이드."""
    Hb = H["BODY_H"]
    bd = rbox(BX, BY, Hb, EDGE_R).faces("<Z").edges().chamfer(b.FOOT_CHAMFER)
    fr, fz = t.FUN5
    cuts = []
    for x, y in CELLS.values():
        cuts += [cyl(b.HOLE_D, Hb - v.LEDGE7_T + 1, x, y, v.LEDGE7_T), funnel(b.HOLE_D, fr, fz, x, y, Hb, -1),
                 cyl(v.LEDGE7_D, v.LEDGE7_T + 1, x, y, -0.5), funnel(v.LEDGE7_D, v.LEDGE7_CH, v.LEDGE7_CH, x, y, 0, +1)]
    cuts.append(v.mag_seats7(Hb, -1, v.MAG_BODY_SEAT_S2, pts=MAGS))
    cuts.append(ridge_grooves(LID_RIDGES, Hb, -1))
    cuts += [cyl(v.PILOT7, b.SCREW_DEPTH + 0.1, x, y, -0.1) for x, y in BOT_SCREWS]
    cuts += [t.pin_socket5(x, y, 0, +1) for x, y in BOT_PINS]
    cuts.append(polarity_marks(Hb))
    bd = bd.cut(union_all(cuts))
    return bd.union(ridges(BODY_RIDGES, Hb))


def lid6():
    """② 뚜껑 몸통 92 × 66 × 20.5: 자석 2장 자리 6곳, 위 접점판 나사 밑구멍 4곳, 가이드."""
    cap = b.LID_CAP
    l = rbox(BX, BY, cap, EDGE_R).faces(">Z").edges().chamfer(b.FOOT_CHAMFER)
    fr, fz = t.LID_FUN5
    cuts = []
    for x, y in CELLS.values():
        cuts += [cyl(b.LID_HOLE_D, cap - b.LEDGE_T + 1, x, y, -1), funnel(b.LID_HOLE_D, fr, fz, x, y, 0, +1),
                 cyl(b.LEDGE_D, b.LEDGE_T + 2, x, y, cap - b.LEDGE_T - 1), funnel(b.LEDGE_D, t.LEDGE_CH5, t.LEDGE_CH5, x, y, cap, -1)]
    cuts.append(v.mag_seats7(0, +1, v.MAG_LID_SEAT_S2, v.MAG_PILOT_S2, pts=MAGS))
    cuts += [t.pin_socket5(x, y, cap, -1) for x, y in LID_PINS]
    cuts += [cyl(v.PILOT7, v.TOP_PILOT7 + 0.1, x, y, cap - v.TOP_PILOT7) for x, y in TOP_SCREWS]
    cuts.append(ridge_grooves(BODY_RIDGES, 0, +1))
    l = l.cut(union_all(cuts))
    return l.union(ridges(LID_RIDGES, 0, down=True))


_BTN = None


def btn_off():
    """5223 버튼(판 밑으로 나온 부분)의 가운데 · 지름 (접점 자체 좌표)."""
    global _BTN
    if _BTN is None:
        sh = t.contact_real(False).val()
        bb = sh.intersect(cq.Solid.makeBox(40, 40, 3, cq.Vector(-20, -20, b.CT_T + 0.02))).BoundingBox()
        _BTN = ((bb.xmin + bb.xmax) / 2, (bb.ymin + bb.ymax) / 2, max(bb.xlen, bb.ylen))
    return _BTN


def top6():
    """① 위 접점판 92 × 66 × 4: 짝 2–3 · 4–5, 단독 1 · 6 + 측정 구멍, 위에서 조이는 나사 4개."""
    tt, dq = b.TOP_T, b.SQ_DEPTH_TOP
    gd = v.GROOVE7[2]
    p = plate(tt, False)
    c = [v.seat_cut(x, y, a, -0.1, dq + 0.1) for x, y, a in TOP.values()]
    for pq in TOP_PAIRS:
        c += pair_cuts(*pq, TOP, -0.1, dq + 0.1, -0.1, dq + gd + 0.1)
    for k, s in PROBE.items():
        dp = dq + PAD_RAISE
        c += [v.tab_slot7(*TOP[s], -0.1, dq + 0.1), v.tab_slot7(*PAD[k], -0.1, dp + 0.1), v.seat_cut(*PAD[k], -0.1, dp + 0.1)]
        (h1x, h1y), (h2x, h2y) = v.tab_hole7(*TOP[s]), v.tab_hole7(*PAD[k])
        c.append(block(abs(h2x - h1x) + v.TABW7, v.TABW7, dp + gd + 0.1, (h1x + h2x) / 2, h1y, -0.1))     # 선이 눕는 홈
        cx, cy = PAD_XY[k]
        c.append(cyl(t.TOP_PROBE_D, tt + 1, cx, cy, -0.5))
        c.append(funnel(t.TOP_PROBE_D, t.PROBE_FUN5, t.PROBE_FUN5, cx, cy, tt, -1))
    for x, y in TOP_SCREWS:
        c.append(t.csk5(x, y, tt, t.TOP_CSK_SINK5).mirror("XY").translate((0, 0, tt)))
    c.append(board_marks(TOP_TYPE, -0.1, v.BMARK7[2] + 0.1))
    c.append(probe_signs(tt))
    p = p.cut(union_all(c))
    p = p.union(union_all(v.seat_ribs(x, y, a, -0.01, dq + 0.01) for x, y, a in TOP.values()))
    p = p.union(union_all(v.seat_ribs(x, y, a, PAD_RAISE - 0.01, dq + 0.01) for x, y, a in PAD.values()))
    return p.union(union_all(t.pin5(x, y, -0.01).mirror("XY") for x, y in LID_PINS))


# ═════════════════════ 설비 쪽 (제안) ═════════════════════
FR_CLR = 0.4            # 팩 ↔ 틀 한쪽 틈
FR_H = 8.0              # 받침틀 높이 (v10 받침틀과 같음)
FR_CH = 1.0             # 안쪽 위 모서리 모따기 (작업자가 손으로 올림)
FR_NUT = (7.6, 3.5)     # M4 너트 자리 맞변 · 깊이 (윗면에서)


def frame6():
    """6셀용 팔레트 받침틀 (출력, 제안): 바깥 = 알루미늄 판 98 × 98, 안 = 팩 + 0.4.
    팩은 알루미늄 판 위에 바로 앉는다 (4셀과 같은 높이). 기존 바깥 구멍 4개(±39.5)가 긴 변 쪽 띠 안에 들어와 M4로 고정."""
    ix, iy = BX + 2 * FR_CLR, BY + 2 * FR_CLR
    g = rbox(b.JIG, b.JIG, FR_H, b.JIG_R)
    g = g.cut(rbox(ix, iy, FR_H + 2, EDGE_R + FR_CLR, 0, 0, -1))
    g = g.cut(cq.Workplane("XY").workplane(offset=FR_H - FR_CH).rect(ix, iy)
              .workplane(offset=FR_CH + 0.2).rect(ix + 2 * FR_CH + 0.4, iy + 2 * FR_CH + 0.4).loft(combine=True))
    for x, y in b.JIG_OUTERS:
        g = g.cut(cyl(5.2, FR_H + 2, x, y, -1))
        g = g.cut(b.hexcut(FR_NUT[0], FR_NUT[1] + 0.1, x, y, FR_H - FR_NUT[1]))
    return g


def frame_walls():
    """받침틀 벽 두께: 짧은 변 · 긴 변."""
    return round((b.JIG - BX - 2 * FR_CLR) / 2, 2), round((b.JIG - BY - 2 * FR_CLR) / 2, 2)


# ═════════════════════ 조립 배치 ═════════════════════
GROUPS6 = {
    "top": ("① 위 접점판", b.PLATE_COLOR, "출력"),
    "lid": ("② 뚜껑 몸통", (0.62, 0.72, 0.84), "출력"),
    "body": ("③ 본체", (0.87, 0.83, 0.75), "출력"),
    "bottom": ("④ 아래 접점판 (팩 바닥)", b.PLATE_COLOR, "출력"),
    "cells": ("18650 셀 (빨강 = + 위, 파랑 = − 위)", (0.82, 0.27, 0.23), "구매"),
    "ct": ("접점 (스프링 · 버튼)", (0.80, 0.80, 0.76), "구매"),
    "wire": ("짝 잇는 선", b.GREEN, "직접 납땜"),
    "magnets": ("접시 자석 (자리마다 2장)", (0.80, 0.36, 0.36), "구매"),
    "screws": ("나사 3 × 10 접시머리", (0.30, 0.32, 0.35), "구매"),
    "frame": ("6셀용 받침틀 (출력, 제안)", (0.95, 0.62, 0.20), "출력"),
    "pallet": ("팔레트 알루미늄 판 98 × 98 (기존)", (0.76, 0.78, 0.82), "기존"),
    "m4": ("M4 나사 · 너트 (받침틀 고정)", (0.40, 0.42, 0.46), "구매"),
    "pad": ("측정 패드 (5223 접점, 4셀 측정 자리)", (0.92, 0.80, 0.35), "구매"),
    "padwire": ("패드 ↔ 셀 1 · 6 위 접점 선", (0.90, 0.45, 0.10), "직접 납땜"),
    "probe": ("측정 스테이션 브래킷 (지금 것 그대로)", (0.85, 0.20, 0.20), "참고"),
}
EX = dict(v.EX)


def pack_items6(dx=0.0, dy=0.0, full=True):
    """6S 팩 부품 목록 (팩 바닥 = z 0, 팔레트 윗면). full=False 면 출력 부품과 셀만."""
    out = []

    def add(name, key, shape, group, pos, rx=0, rz=0, color=None, ex=0, kind="ref"):
        out.append(dict(name=name, key=key, shape=shape, pos=(pos[0] + dx, pos[1] + dy, pos[2]), rx=rx, rz=rz,
                        group=group, color=color or GROUPS6[group][1], ex=ex, kind=kind))

    add("bottom6", "bottom6", bottom6(), "bottom", (0, 0, 0), ex=EX["bottom"], kind="print")
    add("body6", "body6", body6(), "body", (0, 0, t.BOT_T), ex=EX["body"], kind="print")
    add("lid6", "lid6", lid6(), "lid", (0, 0, H["Z_LID"]), ex=EX["lid"], kind="print")
    add("top6", "top6", top6(), "top", (0, 0, H["Z_TP"]), ex=EX["top"], kind="print")
    cel = v.cell7()
    for s, (x, y) in CELLS.items():
        if UP[s]:
            add(f"cell_{s}", "cell7", cel, "cells", (x, y, v.FACE_BOT + SPRING), color=v.RED_CELL, ex=EX["cell"])
        else:
            add(f"cell_{s}", "cell7", cel, "cells", (x, y, v.FACE_BOT + v.BTN_UP + v.CELL_L7), rx=180, color=v.BLUE_CELL, ex=EX["cell"])
    if not full:
        return out
    sc, mc = v.screw310(), t.magnet_csk()
    spring, button = t.contact_real(True, spring_len=SPRING), t.contact_real(False)
    for s in CELLS:
        bx, by, ba = BOT[s]
        sp = BOT_TYPE[s] == "spring"
        add(f"ctb_{s}", "ct_spring" if sp else "ct_button", spring if sp else button, "ct", (bx, by, v.Z_BOT_BACK), rz=ba, ex=EX["ct_bot"])
        tx, ty, ta = TOP[s]
        sp = TOP_TYPE[s] == "spring"
        add(f"ctt_{s}", "ct_spring" if sp else "ct_button", spring if sp else button, "ct", (tx, ty, H["Z_LID_TAB"]), rx=180, rz=ta, ex=EX["ct_top"])
    for p, q in BOT_PAIRS:
        add(f"wb_{p}{q}", f"wb_{p}{q}", v.staple7(v.tab_hole7(*BOT[p]), v.tab_hole7(*BOT[q]), v.Z_BOT_BACK, True), "wire", (0, 0, 0), ex=EX["w_bot"])
    for k, s in PROBE.items():
        nm = "p" if k == "P+" else "m"
        px, py, pa = PAD[k]
        add(f"pad_{nm}", "ct_button", button, "pad", (px, py, H["Z_LID_TAB"] + PAD_RAISE), rx=180, rz=pa, ex=EX["ct_top"])
        add(f"wpad_{nm}", f"wpad_{nm}", v.staple7(v.tab_hole7(*TOP[s]), v.tab_hole7(*PAD[k]), H["Z_LID_TAB"], False), "padwire", (0, 0, 0), ex=EX["w_top"])
    for p, q in TOP_PAIRS:
        add(f"wt_{p}{q}", f"wt_{p}{q}", v.staple7(v.tab_hole7(*TOP[p]), v.tab_hole7(*TOP[q]), H["Z_LID_TAB"], False), "wire", (0, 0, 0), ex=EX["w_top"])
    for i, (x, y) in enumerate(BOT_SCREWS):
        add(f"sb_{i}", "screw310", sc, "screws", (x, y, v.BOT_HEAD7), ex=EX["screw_bot"])
    for i, (x, y) in enumerate(TOP_SCREWS):
        add(f"st_{i}", "screw310", sc, "screws", (x, y, H["TOTAL"] - t.TOP_CSK_SINK5 - 0.45), rx=180, ex=EX["screw_top"])
    zb = H["Z_LID"] - (v.MAG_BODY_SEAT7 - b.MAG_H)                     # 본체 바깥 자석 (v7 과 같은 높이)
    zl = H["Z_LID"] + b.MAG_SEAT - b.MAG_H                              # 뚜껑 바깥 자석
    for i, (x, y) in enumerate(MAGS):
        add(f"mb_{i}", "magnet_csk", mc, "magnets", (x, y, zb), rx=180, color=t.N_COL, ex=EX["mag_body"])
        add(f"mb2_{i}", "magnet_csk", mc, "magnets", (x, y, zb - b.MAG_H), rx=180, color=t.N_COL, ex=EX["mag_body"] - 4)
        add(f"smb_{i}", "screw310", sc, "screws", (x, y, zb - 0.4), rx=180, ex=EX["screw_body"])
        add(f"ml_{i}", "magnet_csk", mc, "magnets", (x, y, zl), color=t.S_COL, ex=EX["mag_lid"])
        add(f"ml2_{i}", "magnet_csk", mc, "magnets", (x, y, zl + b.MAG_H), color=t.S_COL, ex=EX["mag_lid"] + 4)
        add(f"sml_{i}", "screw310", sc, "screws", (x, y, zl + 0.4), ex=EX["screw_lid"])
    return out


def chain_check():
    """직렬 확인: P+ 에서 시작해 셀을 하나씩 지나며 + → − 순서가 맞는지, 짝이 위 · 아래로 번갈아 이어지는지."""
    links = {frozenset(pq): "bottom" for pq in BOT_PAIRS}
    links.update({frozenset(pq): "top" for pq in TOP_PAIRS})
    side = "top"                                       # P+ 는 셀 1 윗면
    for i, s in enumerate(CHAIN):
        plus_side = "top" if UP[s] else "bottom"
        if side != plus_side:
            return False, f"셀 {s}: 들어오는 쪽이 + 가 아님"
        out_side = "bottom" if plus_side == "top" else "top"
        if i + 1 < len(CHAIN):
            nxt = CHAIN[i + 1]
            if links.get(frozenset((s, nxt))) != out_side:
                return False, f"셀 {s} → {nxt}: 짝이 {out_side} 에 없음"
            side = out_side
        elif out_side != "top":
            return False, "마지막 셀의 − 가 윗면이 아님"
    return True, "1 → 6 직렬, P+ = 셀 1 윗면(+), P− = 셀 6 윗면(−), 측정 패드는 두 접점에서 선으로 끌어옴"
