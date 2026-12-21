"""
6셀(6S) 팩 하우징 — 4셀 시안 3(틈 줄이기) 개선을 옮긴 출력용 모델 (2026-12-11)

12-11 사용자: "6팩짜리도 지금까지 개선된 설계를 고려해서 한번 만들어줘 3d 프린터용으로".
배치 · 직렬 · 측정 패드 · 자석 6곳 · 가이드는 6셀 목업(pack_6s.py)을 그대로 쓰고, 4셀 시안 3(pack_v8.OPT["S3"])에서 바뀐 것을 모두 옮긴다.

  4셀 시안 3에서 옮긴 것
    칸 12.3 × 11.5 + 돌기 → 12.6 × 11.8 돌기 없음, 탭 자리 3.3 → 3.8
    칸 깊이 0.6 → 0.8, 납땜 자리 3.4 × 4.0 × 1.0 → 8 × 5 × 1.6, 맞은편(본체 밑면 · 뚜껑 윗면) 홈 7.0 × 4.6 × 0.6
    턱 1.2 → 1.0 (본체 · 뚜껑), 짝 자리 0.7 → 0.35 (탭 끝 사이 0 → 0.7)
    나사 밑구멍 입구 자리 Ø3.4 × 0.6 (본체 밑 · 뚜껑 위)
    나사: 위 · 아래 모두 모서리 4곳 (4셀은 위에 가운데 1곳 더)
  6셀이라 더한 것 (제 판단)
    판이 92로 길어서 셀 넷 사이 가운데 두 곳 (±13, 0)에도 위 · 아래 나사 → 위 6 · 아래 6
      (목업은 위 4 = 모서리 2 + 가운데 2, 아래 2). 4셀 가운데 나사와 같은 자리 성격(셀 넷 사이)이라 표시 · 칸과 안 부딪힘
    아래 핀: 4셀 시안 3 (26.5, 0) · (−22, 0) 을 긴 쪽으로 13씩 → (39.5, 0) · (−35, 0) (일부러 비대칭)
    측정 패드 선(셀 1 · 6 위 접점 ↔ 패드)도 납땜 두 곳이라 같은 원칙: 위 접점판 홈을 접점 뒤 1.6 이상(깊이 3.1),
      셀 1 · 6 탭 구멍 아래 뚜껑 윗면에 홈 4.6 × 4.0 × 0.6. 패드 탭 아래는 이미 0.99 떠 있어 뚜껑 홈 없음
    패드 칸 깊이 1.5는 목업과 같게 (패드 버튼이 뚜껑 윗면에서 0.1 뜸 → 측정 깊이 2.5 그대로)
"""
import math

import cadquery as cq

import pack_model as b
import pack_top as t
import pack_v7 as v
import pack_v8 as x
import pack_6s as s6
from pack_model import block, rbox, cyl, funnel, union_all, seg, ball

O = x.OPT["S3"]
P, h = b.PITCH, b.h
BX, BY, EDGE_R = s6.BX, s6.BY, b.EDGE_R
CELLS, UP, CHAIN, PROBE, QUADS = s6.CELLS, s6.UP, s6.CHAIN, s6.PROBE, s6.QUADS
BOT_PAIRS, TOP_PAIRS = s6.BOT_PAIRS, s6.TOP_PAIRS
PAD_XY, OUT_ANG, MAGS = s6.PAD_XY, s6.OUT_ANG, s6.MAGS
BOT_TYPE, TOP_TYPE = s6.BOT_TYPE, s6.TOP_TYPE
BODY_RIDGES, LID_RIDGES = s6.BODY_RIDGES, s6.LID_RIDGES

PAIR = x.PAIR8                               # 0.35
DQ = O["depth"]                              # 0.8
WL, WW, WD = O["well"]                       # 8 × 5 × 1.6
RL, RW, RD = O["relief"]                     # 7 × 4.6 × 0.6
LEDGE = O["ledge"]                           # 1.0
SEAT, TABW, MOUTH = x.SEAT8, x.TABW8, x.MOUTH
PAD_DEPTH = 1.5                              # 패드 칸 깊이 (목업 0.6 + 0.9 와 같음)
PADWIRE_DEPTH = PAD_DEPTH + WD               # 패드 선 홈 깊이 3.1 (패드 접점 뒤로 1.6)
LID_POCKET = (4.6, 4.0, RD)                  # 셀 1 · 6 탭 구멍 아래 뚜껑 윗면 홈 (x × y × 깊이)
LID_POCKET_OUT = 0.5                         # 탭 구멍보다 바깥쪽으로 옮김 (셀 구멍 위 턱 가장자리를 덜 파려고)

TOP_SCREWS = [(sx * (b.MAG_POS + h), sy * b.MAG_POS) for sx in (-1, 1) for sy in (-1, 1)] + list(QUADS)     # (±39.5, ±26.5) + (±13, 0)
BOT_SCREWS = [(sx * (b.BASE_SCREW + h), sy * b.BASE_SCREW) for sx in (-1, 1) for sy in (-1, 1)] + list(QUADS)   # (±39, ±26) + (±13, 0)
BOT_PINS = [(x.BOT_PINS8[0][0] + h, 0.0), (x.BOT_PINS8[1][0] - h, 0.0)]                                        # (39.5, 0) · (−35, 0)
LID_PINS = s6.LID_PINS                                                                                         # (−39.5, 0) · (13, −22)

H = x.H8(O)                                  # 높이는 4셀 시안 3과 같음 (= v7)


def _ang(a):
    return (a + 180.0) % 360.0 - 180.0


def pair_seats(p, q):
    (x1, y1), (x2, y2) = CELLS[p], CELLS[q]
    ux, uy = (x2 - x1) / P, (y2 - y1) / P
    a = math.degrees(math.atan2(uy, ux))
    return {p: (x1 + PAIR * ux, y1 + PAIR * uy, _ang(a)), q: (x2 - PAIR * ux, y2 - PAIR * uy, _ang(a + 180))}


BOT, TOP = {}, {}
for _p, _q in BOT_PAIRS:
    BOT.update(pair_seats(_p, _q))
for _p, _q in TOP_PAIRS:
    TOP.update(pair_seats(_p, _q))
PAD = {}
for _k, _s in PROBE.items():                 # 단독 · 패드는 목업 · 4셀 단독(A · D)과 같게 탭 쪽으로 0.7
    _d = math.copysign(v.SHIFT7, CELLS[_s][1])
    TOP[_s] = (CELLS[_s][0], CELLS[_s][1] + _d, OUT_ANG[_k])
    PAD[_k] = (PAD_XY[_k][0], PAD_XY[_k][1] + _d, OUT_ANG[_k])


def pair_mid(p, q, seats):
    (x1, y1, _), (x2, y2, _) = seats[p], seats[q]
    return (x1 + x2) / 2, (y1 + y2) / 2, abs(x2 - x1) > abs(y2 - y1), math.hypot(x2 - x1, y2 - y1)


def pair_cuts(p, q, seats, top):
    """짝 사이 탭이 눕는 자리 + 가운데 납땜 자리."""
    mx, my, horiz, L = pair_mid(p, q, seats)
    if top:
        zc, dc, zw, dw = -0.1, DQ + 0.1, -0.1, DQ + WD + 0.1
    else:
        tb = t.BOT_T
        zc, dc, zw, dw = tb - DQ, DQ + 0.1, tb - DQ - WD, WD + DQ + 0.1
    if horiz:
        return [block(L, TABW, dc, mx, my, zc), block(WL, WW, dw, mx, my, zw)]
    return [block(TABW, L, dc, mx, my, zc), block(WW, WL, dw, mx, my, zw)]


def relief(p, q, seats, z0):
    mx, my, horiz, _ = pair_mid(p, q, seats)
    return block(RL, RW, RD + 0.1, mx, my, z0) if horiz else block(RW, RL, RD + 0.1, mx, my, z0)


def padwire_holes(k):
    s = PROBE[k]
    return v.tab_hole7(*TOP[s]), v.tab_hole7(*PAD[k])


# ═════════════════════ 출력 부품 4개 ═════════════════════
def bottom6():
    """④ 아래 접점판 92 × 66 × 6: 짝 1–2 · 3–4 · 5–6, 나사 6, 핀 2."""
    tb = t.BOT_T
    p = s6.plate(tb, True)
    c = [x.seat8(px, py, a, tb - DQ, DQ + 0.1) for px, py, a in BOT.values()]
    for pq in BOT_PAIRS:
        c += pair_cuts(*pq, BOT, False)
    c += [v.bottom_csk7(px, py, tb) for px, py in BOT_SCREWS]
    c.append(s6.board_marks(BOT_TYPE, tb - v.BMARK7[2], v.BMARK7[2] + 0.1))
    p = p.cut(union_all(c))
    return p.union(union_all(t.pin5(px, py, tb - 0.01) for px, py in BOT_PINS))


def body6():
    """③ 본체 92 × 66 × 56.31: 셀 구멍 6 · 턱 1.0 · 자석 2장 자리 6곳 · 밑구멍 6 + 입구 자리 · 맞은편 홈 3곳 · 가이드."""
    Hb = H["BODY_H"]
    bd = rbox(BX, BY, Hb, EDGE_R).faces("<Z").edges().chamfer(b.FOOT_CHAMFER)
    fr, fz = t.FUN5
    c = []
    for px, py in CELLS.values():
        c += [cyl(b.HOLE_D, Hb - LEDGE + 1, px, py, LEDGE), funnel(b.HOLE_D, fr, fz, px, py, Hb, -1),
              cyl(v.LEDGE7_D, LEDGE + 1, px, py, -0.5), funnel(v.LEDGE7_D, v.LEDGE7_CH, v.LEDGE7_CH, px, py, 0, +1)]
    c.append(v.mag_seats7(Hb, -1, v.MAG_BODY_SEAT_S2, pts=MAGS))
    c.append(s6.ridge_grooves(LID_RIDGES, Hb, -1))
    c += [cyl(v.PILOT7, b.SCREW_DEPTH + 0.1, px, py, -0.1) for px, py in BOT_SCREWS]
    c += [cyl(MOUTH[0], MOUTH[1] + 0.1, px, py, -0.1) for px, py in BOT_SCREWS]
    c += [t.pin_socket5(px, py, 0, +1) for px, py in BOT_PINS]
    c += [relief(*pq, BOT, -0.1) for pq in BOT_PAIRS]
    c.append(s6.polarity_marks(Hb))
    bd = bd.cut(union_all(c))
    return bd.union(s6.ridges(BODY_RIDGES, Hb))


def lid6():
    """② 뚜껑 몸통 92 × 66 × 20.5: 턱 1.0 · 자석 2장 자리 6곳 · 위 나사 밑구멍 6 + 입구 자리 · 맞은편 홈 2 + 패드 선 홈 2 · 가이드."""
    cap = b.LID_CAP
    l = rbox(BX, BY, cap, EDGE_R).faces(">Z").edges().chamfer(b.FOOT_CHAMFER)
    fr, fz = t.LID_FUN5
    c = []
    for px, py in CELLS.values():
        c += [cyl(b.LID_HOLE_D, cap - LEDGE + 1, px, py, -1), funnel(b.LID_HOLE_D, fr, fz, px, py, 0, +1),
              cyl(b.LEDGE_D, LEDGE + 2, px, py, cap - LEDGE - 1), funnel(b.LEDGE_D, t.LEDGE_CH5, t.LEDGE_CH5, px, py, cap, -1)]
    c.append(v.mag_seats7(0, +1, v.MAG_LID_SEAT_S2, v.MAG_PILOT_S2, pts=MAGS))
    c += [t.pin_socket5(px, py, cap, -1) for px, py in LID_PINS]
    c += [cyl(v.PILOT7, v.TOP_PILOT7 + 0.1, px, py, cap - v.TOP_PILOT7) for px, py in TOP_SCREWS]
    c += [cyl(MOUTH[0], MOUTH[1] + 0.1, px, py, cap - MOUTH[1]) for px, py in TOP_SCREWS]
    c += [relief(*pq, TOP, cap - RD) for pq in TOP_PAIRS]
    for k, s in PROBE.items():
        hx, hy = padwire_holes(k)[0]
        c.append(block(LID_POCKET[0], LID_POCKET[1], RD + 0.1, hx, hy + math.copysign(LID_POCKET_OUT, hy), cap - RD))
    c.append(s6.ridge_grooves(BODY_RIDGES, 0, +1))
    l = l.cut(union_all(c))
    return l.union(s6.ridges(LID_RIDGES, 0, down=True))


def top6():
    """① 위 접점판 92 × 66 × 4: 짝 2–3 · 4–5, 단독 1 · 6, 측정 패드 2 + 선 홈, 나사 6."""
    tt = b.TOP_T
    p = s6.plate(tt, False)
    c = [x.seat8(px, py, a, -0.1, DQ + 0.1) for px, py, a in TOP.values()]
    for pq in TOP_PAIRS:
        c += pair_cuts(*pq, TOP, True)
    for k, s in PROBE.items():
        c += [x.tab_slot8(*TOP[s], -0.1, DQ + 0.1), x.seat8(*PAD[k], -0.1, PAD_DEPTH + 0.1), x.tab_slot8(*PAD[k], -0.1, PAD_DEPTH + 0.1)]
        (h1x, h1y), (h2x, h2y) = padwire_holes(k)
        c.append(block(abs(h2x - h1x) + WW, WW, PADWIRE_DEPTH + 0.1, (h1x + h2x) / 2, h1y, -0.1))     # 선 · 납이 눕는 홈
        cx, cy = PAD_XY[k]
        c.append(cyl(t.TOP_PROBE_D, tt + 1, cx, cy, -0.5))
        c.append(funnel(t.TOP_PROBE_D, t.PROBE_FUN5, t.PROBE_FUN5, cx, cy, tt, -1))
    for px, py in TOP_SCREWS:
        c.append(t.csk5(px, py, tt, t.TOP_CSK_SINK5).mirror("XY").translate((0, 0, tt)))
    c.append(s6.board_marks(TOP_TYPE, -0.1, v.BMARK7[2] + 0.1))
    c.append(s6.probe_signs(tt))
    p = p.cut(union_all(c))
    return p.union(union_all(t.pin5(px, py, -0.01).mirror("XY") for px, py in LID_PINS))


# ═════════════════════ 조립 배치 (보기 · 간섭 점검용) ═════════════════════
def stack():
    s = x.stack("S3")
    s["pad_depth_from_top"] = round(b.TOP_T - PAD_DEPTH, 2)
    s["pad_btn_clear"] = round(PAD_DEPTH - b.CT_T - 0.89, 2)
    s["padwire_room"] = [round(PADWIRE_DEPTH - DQ, 2), round(PADWIRE_DEPTH - PAD_DEPTH, 2)]   # 판 뒤로 남는 깊이: 셀 1 · 6 접점 뒤 · 패드 뒤
    s["padwire_skin"] = round(b.TOP_T - PADWIRE_DEPTH, 2)
    s["n_top"], s["n_bot"] = len(TOP_SCREWS), len(BOT_SCREWS)
    return s


def pack_items(dx=0.0, dy=0.0):
    """pack_6s.pack_items6 와 같은 모양의 부품 목록 (build_6s.interference · net_gaps 에 그대로 넣을 수 있게 이름도 같게)."""
    out = []
    G = s6.GROUPS6
    EX = s6.EX

    def add(name, key, shape, group, pos, rx=0, rz=0, color=None, ex=0, kind="ref"):
        out.append(dict(name=name, key=key, shape=shape, pos=(pos[0] + dx, pos[1] + dy, pos[2]), rx=rx, rz=rz,
                        group=group, color=color or G[group][1], ex=ex, kind=kind, set="6", see=kind == "print"))

    st = stack()
    spl = round(v.SPRING_FREE7 - st["press"], 3)
    zb_back = t.BOT_T - DQ
    face_bot = zb_back + b.CT_T
    ztop_back = H["Z_TP"] + DQ
    add("bottom6", "bottom6s3", bottom6(), "bottom", (0, 0, 0), ex=EX["bottom"], kind="print")
    add("body6", "body6s3", body6(), "body", (0, 0, t.BOT_T), ex=EX["body"], kind="print")
    add("lid6", "lid6s3", lid6(), "lid", (0, 0, H["Z_LID"]), ex=EX["lid"], kind="print")
    add("top6", "top6s3", top6(), "top", (0, 0, H["Z_TP"]), ex=EX["top"], kind="print")
    cel = v.cell7()
    for s, (cx, cy) in CELLS.items():
        if UP[s]:
            add(f"cell_{s}", "cell7", cel, "cells", (cx, cy, face_bot + spl), color=v.RED_CELL, ex=EX["cell"])
        else:
            add(f"cell_{s}", "cell7", cel, "cells", (cx, cy, face_bot + v.BTN_UP + v.CELL_L7), rx=180, color=v.BLUE_CELL, ex=EX["cell"])
    sc, mc = v.screw310(), t.magnet_csk()
    spring, button = t.contact_real(True, spring_len=spl), t.contact_real(False)
    for s in CELLS:
        bx, by, ba = BOT[s]
        sp = BOT_TYPE[s] == "spring"
        add(f"ctb_{s}", "ct_spring3" if sp else "ct_button", spring if sp else button, "ct", (bx, by, zb_back), rz=ba, ex=EX["ct_bot"])
        tx, ty, ta = TOP[s]
        sp = TOP_TYPE[s] == "spring"
        add(f"ctt_{s}", "ct_spring3" if sp else "ct_button", spring if sp else button, "ct", (tx, ty, ztop_back), rx=180, rz=ta, ex=EX["ct_top"])
    for p, q in BOT_PAIRS:
        add(f"wb_{p}{q}", f"wb3_{p}{q}", v.staple7(v.tab_hole7(*BOT[p]), v.tab_hole7(*BOT[q]), zb_back, True), "wire", (0, 0, 0), ex=EX["w_bot"])
    for k, s in PROBE.items():
        nm = "p" if k == "P+" else "m"
        px, py, pa = PAD[k]
        add(f"pad_{nm}", "ct_button", button, "pad", (px, py, H["Z_TP"] + PAD_DEPTH), rx=180, rz=pa, ex=EX["ct_top"])
        h1, h2 = padwire_holes(k)
        add(f"wpad_{nm}", f"wpad3_{nm}", wire_steps(h1, h2, ztop_back, H["Z_TP"] + PAD_DEPTH), "padwire", (0, 0, 0), ex=EX["w_top"])
    for p, q in TOP_PAIRS:
        add(f"wt_{p}{q}", f"wt3_{p}{q}", v.staple7(v.tab_hole7(*TOP[p]), v.tab_hole7(*TOP[q]), ztop_back, False), "wire", (0, 0, 0), ex=EX["w_top"])
    for i, (px, py) in enumerate(BOT_SCREWS):
        add(f"sb_{i}", "screw310", sc, "screws", (px, py, v.BOT_HEAD7), ex=EX["screw_bot"])
    for i, (px, py) in enumerate(TOP_SCREWS):
        add(f"st_{i}", "screw310", sc, "screws", (px, py, H["TOTAL"] - t.TOP_CSK_SINK5 - 0.45), rx=180, ex=EX["screw_top"])
    zb = H["Z_LID"] - (v.MAG_BODY_SEAT7 - b.MAG_H)                     # 자석 배치는 pack_6s 목업과 같음 (바깥 자석 · 안쪽 자석)
    zl = H["Z_LID"] + b.MAG_SEAT - b.MAG_H
    for i, (px, py) in enumerate(MAGS):
        add(f"mb_{i}", "magnet_csk", mc, "magnets", (px, py, zb), rx=180, color=t.N_COL, ex=EX["mag_body"])
        add(f"mb2_{i}", "magnet_csk", mc, "magnets", (px, py, zb - b.MAG_H), rx=180, color=t.N_COL, ex=EX["mag_body"] - 4)
        add(f"smb_{i}", "screw310", sc, "screws", (px, py, zb - 0.4), rx=180, ex=EX["screw_body"])
        add(f"ml_{i}", "magnet_csk", mc, "magnets", (px, py, zl), color=t.S_COL, ex=EX["mag_lid"])
        add(f"ml2_{i}", "magnet_csk", mc, "magnets", (px, py, zl + b.MAG_H), color=t.S_COL, ex=EX["mag_lid"] + 4)
        add(f"sml_{i}", "screw310", sc, "screws", (px, py, zl + 0.4), ex=EX["screw_lid"])
    return out


def wire_steps(h1, h2, z1, z2):
    """셀 1 · 6 위 접점(뒷면 z1) ↔ 패드(뒷면 z2, 0.7 더 높음): 두 구멍에 다리 · 납, 선은 높은 쪽 뒤로 (홈 깊이 3.1 안)."""
    (x1, y1), (x2, y2) = h1, h2
    zt = max(z1, z2) + 0.4
    k = 0.36
    ux = math.copysign(1, x2 - x1)
    p1, p2 = (x1 + ux * k, y1), (x2 - ux * k, y2)
    return union_all([seg((*p1, zt), (*p2, zt), 0.8), seg((*p1, zt), (*p1, z1 - 0.4), 0.8), seg((*p2, zt), (*p2, z2 - 0.4), 0.8),
                      ball((*p1, zt), 0.4), ball((*p2, zt), 0.4), ball((*p1, z1 + 0.4), 0.55), ball((*p2, z2 + 0.4), 0.55)])


def chain_check():
    s6_bot, s6_top = s6.BOT_PAIRS, s6.TOP_PAIRS
    assert s6_bot == BOT_PAIRS and s6_top == TOP_PAIRS
    return s6.chain_check()


if __name__ == "__main__":
    print(stack())
    print("BOT", BOT)
    print("TOP", TOP)
    print("PAD", PAD)
    print("screws top", TOP_SCREWS, "bot", BOT_SCREWS, "pins", BOT_PINS, LID_PINS)
    for nm, f in (("bottom", bottom6), ("body", body6), ("lid", lid6), ("top", top6)):
        s = f().val()
        print(nm, s.isValid(), len(s.Solids()), round(s.Volume(), 1))
