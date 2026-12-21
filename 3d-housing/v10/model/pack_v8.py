"""4셀 팩 v7 s2 → 틈 줄이기 시안 3가지 (2026-12-11, 가상 모델 · 확정 전 · 출력 파일 없음)

12-11 실물(v7 자석 겹침) 사진에서 읽은 틈: 위 접점판 ↔ 뚜껑 약 0.4 · 아래 접점판 ↔ 본체 약 0.8 · 뚜껑 ↔ 본체 약 0.65.
팀 요청 3가지를 모든 시안에 넣고, '납땜으로 뜨는 것을 어디서 받아 줄지'만 시안마다 다르게 한다.
  R1 단자 칸을 조금 묻기(납땜하면 뜸)   R2 접점판 나사 2곳 → 4곳   R3 단자 칸을 조금 넓히기(지금 너무 빡빡함)

  S1 칸 전체 묻기   : 칸 깊이 0.6 → 1.0. 접점이 0.4씩 물러나므로 본체를 0.8 낮추고 턱을 1.2 → 0.8로(스프링 눌림 · 꼭지 여유 유지)
  S2 납땜 자리만    : 칸 깊이 0.6 그대로(접점 높이 그대로). 납땜 자리를 8 × 5 · 깊이 2.0으로, 맞은편(뚜껑 윗면 · 본체 밑면)에도 홈 0.6
  S3 반반           : 칸 깊이 0.8 + 납땜 자리 깊이 1.6 + 맞은편 홈 0.6. 본체 높이 그대로(눌림 3.1 → 2.7), 턱 1.2 → 1.0으로 + 꼭지 여유 0.6 유지
공통: 칸 12.3 × 11.5 + 돌기 → 12.6 × 11.8 돌기 없음, 탭 자리 3.3 → 3.8, 위 나사 모서리 4 + 가운데, 아래 나사 모서리 4,
      아래 핀은 변 가운데로(26.5, 0) · (−22, 0), 나사 밑구멍 입구 자리 Ø3.4 × 0.6 (제안: 나사가 밀어 올린 살이 판을 띄우지 않게)
"""
import math
import cadquery as cq
import pack_model as b
import pack_top as t
import pack_v7 as v
from pack_model import block, rbox, cyl, funnel, union_all

h, SLOTS, BODY, EDGE_R = b.h, b.SLOTS, b.BODY, b.EDGE_R
CT = (b.CT_H, b.CT_W, b.CT_T)                    # 접점 판 12.0 × 11.2 × 0.51
SEAT8, TABW8 = (12.6, 11.8), 3.8                 # 칸 (탭 방향 × 폭) · 탭 자리 폭 (탭 3.0)
TOP_SCREWS8 = [(x, y) for x in (-b.MAG_POS, b.MAG_POS) for y in (-b.MAG_POS, b.MAG_POS)] + [(0.0, 0.0)]
BOT_SCREWS8 = [(x, y) for x in (-b.BASE_SCREW, b.BASE_SCREW) for y in (-b.BASE_SCREW, b.BASE_SCREW)]
BOT_PINS8 = [(26.5, 0.0), (-22.0, 0.0)]          # 변 가운데, 일부러 비대칭 (180° 돌리면 안 맞음). 위 판 핀 (0, 26.5) · (0, −22)과도 다른 방향
# 12-11 저녁 (시안 3 선택 + 팀: 짝 접점 탭 끝이 살짝 겹침) → 짝 자리를 0.7 → 0.35만 옮김 = 탭 끝 사이 0.7.
#   가장 나쁜 경우(자리 안에서 둘 다 안쪽으로 0.305씩 + 도면 길이 18.34로 0.045씩 김)에도 0 → 겹치지 않는 딱 그만큼
PAIR8 = 0.35
CT_DS = (11.99, 18.34)                           # 5201 · 5223 도면: 판 길이(탭 방향) · 탭 포함 전체
MOUTH = (3.4, 0.6)                               # 나사 밑구멍 입구 자리 (제안)
SHRINK = 0.12                                    # 출력하면 안쪽 치수가 한쪽 이만큼 줄어듦 (Ø4.6 → 약 4.35, Ø8.4 → 약 8.15 기록에서)
SPRING_MIN = 10.52 - 0.81 - b.CT_T               # 5201 도면 자유 높이 최소 (판 앞면 위) 9.2
CELL_MIN = v.CELL_LS[0]

OPT = {   # depth 칸 깊이 · well 납땜 자리(길이 × 폭 × 칸 바닥에서 더 깊이) · relief 맞은편 홈(길이 × 폭 × 깊이) · dz 본체 높이 · ledge 턱 두께
    "S1": dict(name="시안 1 · 칸 전체 묻기", depth=1.0, well=(3.4, 4.0, 1.0), relief=None, dz=-0.8, ledge=0.8),
    "S2": dict(name="시안 2 · 납땜 자리만 깊게", depth=0.6, well=(8.0, 5.0, 2.0), relief=(7.0, 4.6, 0.6), dz=0.0, ledge=1.2),
    "S3": dict(name="시안 3 · 반반", depth=0.8, well=(8.0, 5.0, 1.6), relief=(7.0, 4.6, 0.6), dz=0.0, ledge=1.0, pair=PAIR8),
}
NOW = dict(name="지금 (v7 자석 겹침)", depth=0.6, well=v.GROOVE7, relief=None, dz=0.0, ledge=1.2)


def pos8(o):
    """짝 접점 자리 위치. pair = 짝 자리를 칸 가운데에서 서로 쪽으로 옮긴 양 (v7 0.7 → 탭 끝이 딱 맞닿음)."""
    s = o.get("pair", v.SHIFT7)
    bot = {"A": (-h + s, h, 0), "B": (h - s, h, 180), "D": (-h + s, -h, 0), "C": (h - s, -h, 180)}
    top = dict(v.TOP7)
    top["B"], top["C"] = (h, h - s, -90), (h, -h + s, 90)
    return s, bot, top


def H8(o):
    return {k: val + o["dz"] for k, val in v.H7.items()}


def seat8(x, y, a, z0, depth):
    along, across = SEAT8
    sx, sy = (along, across) if abs(math.cos(math.radians(a))) > 0.5 else (across, along)
    return block(sx, sy, depth, x, y, z0)


def tab_slot8(x, y, ang, z0, depth):
    a = math.radians(ang)
    L = b.TAB_END + 0.5
    cx, cy = x + L / 2 * math.cos(a), y + L / 2 * math.sin(a)
    sx, sy = (L, TABW8) if abs(math.cos(a)) > 0.5 else (TABW8, L)
    return block(sx, sy, depth, cx, cy, z0)


def bottom8(o):
    """④ 아래 접점판: 칸 넓힘 · 깊이 o.depth · 납땜 자리 · 나사 4곳 · 핀 변 가운데."""
    tb, dq = t.BOT_T, o["depth"]
    p = rbox(BODY, BODY, tb, EDGE_R).faces("<Z").edges().chamfer(b.FOOT_CHAMFER)
    sh, bot, _ = pos8(o)
    c = [seat8(x, y, a, tb - dq, dq + 0.1) for x, y, a in bot.values()]
    xp = h - sh
    gl, gw, gd = o["well"]
    for sy in (-1, 1):
        c.append(block(2 * xp, TABW8, dq + 0.1, 0, sy * h, tb - dq))
        c.append(block(gl, gw, gd + dq + 0.1, 0, sy * h, tb - dq - gd))
    c += [v.bottom_csk7(x, y, tb) for x, y in BOT_SCREWS8]
    c.append(v.board_marks(v.BOT_TYPE7, tb - v.BMARK7[2], v.BMARK7[2] + 0.1))
    p = p.cut(union_all(c))
    return p.union(union_all(t.pin5(x, y, tb - 0.01) for x, y in BOT_PINS8))


def body8(o):
    """③ 본체 (자석 2장 겹침 그대로): 밑구멍 4곳 + 입구 자리, 핀 구멍 옮김, 높이 · 턱 · 맞은편 홈은 시안에 따라."""
    H = v.H7["BODY_H"] + o["dz"]
    lt = o["ledge"]
    bd = rbox(BODY, BODY, H, EDGE_R).faces("<Z").edges().chamfer(b.FOOT_CHAMFER)
    fr, fz = t.FUN5
    for x, y in SLOTS.values():
        bd = bd.cut(cyl(b.HOLE_D, H - lt + 1, x, y, lt))
        bd = bd.cut(funnel(b.HOLE_D, fr, fz, x, y, H, -1))
        bd = bd.cut(cyl(v.LEDGE7_D, lt + 1, x, y, -0.5))
        bd = bd.cut(funnel(v.LEDGE7_D, v.LEDGE7_CH, v.LEDGE7_CH, x, y, 0, +1))
    bd = bd.cut(v.mag_seats7(H, -1, v.MAG_BODY_SEAT_S2))
    bd = bd.cut(union_all(t.ridge_groove(a, H, -1) for a in t.LID_RIDGES))
    c = [cyl(v.PILOT7, b.SCREW_DEPTH + 0.1, x, y, -0.1) for x, y in BOT_SCREWS8]
    c += [cyl(MOUTH[0], MOUTH[1] + 0.1, x, y, -0.1) for x, y in BOT_SCREWS8]
    c += [t.pin_socket5(x, y, 0, +1) for x, y in BOT_PINS8]
    if o["relief"]:
        rl, rw, rd = o["relief"]
        c += [block(rl, rw, rd + 0.1, 0, sy * h, -0.1) for sy in (-1, 1)]
    bd = bd.cut(union_all(c)).cut(v.polarity_marks7(H))
    return bd.union(union_all(t.ridge(a, H) for a in t.BODY_RIDGES))


def lid8(o):
    """② 뚜껑 몸통 (자석 2장 겹침 그대로): 위 나사 밑구멍 모서리 4 + 가운데 + 입구 자리, 턱 · 맞은편 홈은 시안에 따라."""
    cap, lt = b.LID_CAP, o["ledge"]
    l = rbox(BODY, BODY, cap, EDGE_R).faces(">Z").edges().chamfer(b.FOOT_CHAMFER)
    fr, fz = t.LID_FUN5
    for x, y in SLOTS.values():
        l = l.cut(cyl(b.LID_HOLE_D, cap - lt + 1, x, y, -1))
        l = l.cut(funnel(b.LID_HOLE_D, fr, fz, x, y, 0, +1))
        l = l.cut(cyl(b.LEDGE_D, lt + 2, x, y, cap - lt - 1))
        l = l.cut(funnel(b.LEDGE_D, t.LEDGE_CH5, t.LEDGE_CH5, x, y, cap, -1))
    l = l.cut(v.mag_seats7(0, +1, v.MAG_LID_SEAT_S2, v.MAG_PILOT_S2))
    c = [t.pin_socket5(x, y, cap, -1) for x, y in t.C2_LID_PINS]
    c += [cyl(v.PILOT7, v.TOP_PILOT7 + 0.1, x, y, cap - v.TOP_PILOT7) for x, y in TOP_SCREWS8]
    c += [cyl(MOUTH[0], MOUTH[1] + 0.1, x, y, cap - MOUTH[1]) for x, y in TOP_SCREWS8]
    if o["relief"]:
        rl, rw, rd = o["relief"]
        c.append(block(rw, rl, rd + 0.1, h, 0, cap - rd))
    l = l.cut(union_all(c)).cut(union_all(t.ridge_groove(a, 0, +1) for a in t.BODY_RIDGES))
    return l.union(union_all(t.ridge(a, 0, down=True) for a in t.LID_RIDGES))


def top8(o):
    """① 위 접점판: 칸 넓힘 · 깊이 o.depth · 납땜 자리 · 나사 모서리 4 + 가운데."""
    tt, dq = b.TOP_T, o["depth"]
    p = rbox(BODY, BODY, tt, EDGE_R).faces(">Z").edges().chamfer(b.FOOT_CHAMFER)
    sh, _, top = pos8(o)
    c = [seat8(x, y, a, -0.1, dq + 0.1) for x, y, a in top.values()]
    yp = h - sh
    gl, gw, gd = o["well"]
    c.append(block(TABW8, 2 * yp, dq + 0.1, h, 0, -0.1))
    c.append(block(gw, gl, dq + gd + 0.1, h, 0, -0.1))
    for s in v.PROBE7.values():
        x, y, a = v.TOP7[s]
        c.append(tab_slot8(x, y, a, -0.1, dq + 0.1))
        cx, cy = SLOTS[s]
        c.append(cyl(t.TOP_PROBE_D, tt + 1, cx, cy, -0.5))
        c.append(funnel(t.TOP_PROBE_D, t.PROBE_FUN5, t.PROBE_FUN5, cx, cy, tt, -1))
    for x, y in TOP_SCREWS8:
        c.append(t.csk5(x, y, tt, t.TOP_CSK_SINK5).mirror("XY").translate((0, 0, tt)))
    c.append(v.board_marks(v.TOP_TYPE7, -0.1, v.BMARK7[2] + 0.1))
    c.append(v.probe_signs7(tt))
    p = p.cut(union_all(c))
    return p.union(union_all(t.pin5(x, y, -0.01).mirror("XY") for x, y in t.C2_LID_PINS))


def parts(key):
    """네 부품 (자리 잡은 좌표: 팔레트 윗면 z = 0). key = now · S1 · S2 · S3."""
    if key == "now":
        o, H = NOW, v.H7
        bot, body, lid, top = v.bottom7(), v.body7("s2"), v.lid7("s2"), v.top7()
    else:
        o, H = OPT[key], H8(OPT[key])
        bot, body, lid, top = bottom8(o), body8(o), lid8(o), top8(o)
    return o, H, dict(bottom=bot, body=body.translate((0, 0, t.BOT_T)), lid=lid.translate((0, 0, H["Z_LID"])), top=top.translate((0, 0, H["Z_TP"])))


def stack(key):
    """접점 · 스프링 · 여유 계산 (단면 방향 쌓기). 모두 mm."""
    o = NOW if key == "now" else OPT[key]
    H = v.H7 if key == "now" else H8(o)
    face_bot = t.BOT_T - o["depth"] + b.CT_T                 # 아래 접점 앞면
    face_top = H["Z_TP"] + o["depth"] - b.CT_T               # 위 접점 앞면
    spring = face_top - face_bot - v.BTN_UP - v.CELL_L7
    press = v.SPRING_FREE7 - spring
    worst = SPRING_MIN - (face_top - face_bot - v.BTN_UP - CELL_MIN)
    ledge_top = t.BOT_T + o["ledge"]
    btn = face_bot + v.BTN_UP
    seat = (v.SEAT7, True) if key == "now" else (SEAT8, False)
    side = [(seat[0][i] - CT[i]) / 2 - (v.RIB_IN if seat[1] else 0) for i in (0, 1)]      # 한쪽 틈(설계): 돌기가 있으면 돌기 기준
    gd = o["well"][2]
    sh = o.get("pair", v.SHIFT7)
    tab_end = b.CT_TOTAL - b.CT_H / 2                       # 판 가운데 → 탭 끝 (모델 12.3)
    gap = round(2 * (h - sh - tab_end), 3)                    # 짝 탭 끝 사이 (설계)
    slide = (seat[0][0] - CT_DS[0]) / 2 - (v.RIB_IN if seat[1] else 0)      # 자리 안에서 탭 쪽으로 밀릴 수 있는 양 (도면 판 길이)
    longer = (CT_DS[1] - CT_DS[0] / 2) - tab_end                # 도면 길이가 모델보다 긴 양
    return dict(tab_gap=gap, tab_gap_worst=round(gap - 2 * (max(slide, 0) + longer), 3), tab_gap_print=round(gap - 2 * (max(slide - SHRINK, 0) + longer), 3),
                pair_shift=sh, depth=o["depth"], free=round(o["depth"] - b.CT_T, 2), well=o["well"], well_room=round(o["depth"] + gd - b.CT_T, 2),
                relief=o["relief"][2] if o["relief"] else 0.0, press=round(press, 2), press_worst=round(worst, 2),
                nub=round(v.NUB_H7 - (ledge_top - btn), 2), flat=round(ledge_top - btn, 2), ledge=o["ledge"],
                side_design=[round(q, 2) for q in side], side_print=[round(q - SHRINK, 2) for q in side],
                skin_top=round(b.TOP_T - o["depth"] - gd, 2), skin_bot=round(t.BOT_T - o["depth"] - gd, 2),
                body_h=round(H["BODY_H"], 2), total=round(H["TOTAL"], 2), joint=round(H["Z_LID"], 2),
                n_top=len(v.TOP_SCREWS7 if key == "now" else TOP_SCREWS8), n_bot=len(t.C2_BOT_SCREWS if key == "now" else BOT_SCREWS8))


if __name__ == "__main__":
    for k in ("now", "S1", "S2", "S3"):
        print(k, stack(k))
