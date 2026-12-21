"""그리퍼 손가락 3안 — 2안 + 위로 늘림 + 선반 + 바깥 벽 (2026-12-12 밤, 목업 · 확정 전)

왜:
  · 사용자 (12-12): v1은 평소 하우징 나사(3 × 10 접시머리 철판피스)로 달았고 안 뚫고 나왔음.
    2안 잡는 벽 4.3에 3 × 10을 박으면 끝이 잡는 면 밖으로 약 0.5 나옴 → 판 바깥에 벽을 덧대고 바깥에서 박음.
  · 사용자 동작 영상: "그리퍼 부분이 아주 미묘하게 휜다" → 조 아랫면 ~ 손가락 윗면 사이 흰 판이 맨몸으로 드러난 구간이 굽음.
    손가락 위 끝을 조 아랫면 바로 밑까지 올리고, 팩 쪽으로 뻗는 선반을 붙여 조 아랫면을 넓게 받침
    (손가락 아래가 바깥으로 벌어지려면 선반 끝이 위로 들려야 하는데 조가 막음).
  · 사용자: "위쪽은 너무 딱 붙이지 마, 측정 오차 때문에 장착 안 되면 귀찮아짐" + "아랫부분도 그대로"
    → 조 아랫면은 사진 어림 23 ~ 25(grip_v2 P3) → 위 끝 22.5 (가장 낮게 봐도 0.5 남음).
    선반이 길수록(지렛대가 길수록) 남은 틈이 벌어짐에 덜 옮겨짐 → 선반 끝 u −10 (조 안쪽 끝 어림 −12.7보다 2.7 안).
아래 끝 · 두께 5.3 · 턱 · 밑구멍 높이 9.2 · 간격 28.4는 2안 그대로 → 닫힘 센서 83.0 · 티칭 그대로.
나사: 3 × 10 접시머리 철판피스(머리 Ø5.7 · 나사산 바깥 약 2.9). 바깥 벽은 Ø3.4 지나가는 구멍 + 얕은 접시 자리,
      판 구멍 Ø3.7을 지나 안쪽 몸 밑구멍 Ø2.3에 박힘 → 바깥 벽 · 판 · 안쪽 몸이 한 덩어리로 조여짐.
"""
import math

import cadquery as cq

import grip_v2 as g2
import grip_v3 as g3
import grip_v4 as g4
import grip_easy as e

PB, PAD, U_IN, U_PO, PT, PW = e.PB, e.PAD, e.U_IN, e.U_PO, e.PT, e.PW
X, ubox, _ax, _prism, _tri_y = e.X, e.ubox, e._ax, e._prism, e._tri_y
PITCH, H_NOM, PLATE_HOLE = e.PITCH, e.H_NOM, e.PLATE_HOLE
LONG_BOT, SHORT_BOT, BACK_BOT, CH, LEDGE = e.LONG_BOT, e.SHORT_BOT, e.BACK_BOT, e.CH, e.LEDGE
W3 = 44.0                          # 12-12 보강 3: 양 끝 옆 벽 (2안 42 → 44, 1안과 같음)
SIDE_IN = PW / 2 + 0.5             # 19.7 옆 벽 안쪽면 (판 폭 38.4 + 한쪽 0.5)
FIL = 2.0                          # 12-12 보강 2: 선반 뿌리 둥글게 R2
GROOVE_D, GROOVE_U0, GROOVE_U1, GROOVE_Y = 0.5, -9.0, 4.3, W3 / 2 + 0.5   # 12-12 보강 1: 선반 윗면 고무 띠 자리 (깊이 0.5, 끝까지 뚫음 → 출력 때 천장 없음, 띠 두께 2 ~ 3 붙임)
STRIP_Y = 17.0                     # 띠 폭 ±17
PACK_TOP = e.PACK_TOP              # 86.81 = PB + 16.5

JAW_LO, JAW_HI = 23.0, 25.0        # 조 아랫면 (판 아래 끝 기준, 사진 어림 범위)
TOP3 = PB + 22.5                   # 위 끝 = 가장 낮은 어림보다 0.5 아래
SHELF_Z0 = PB + 19.0               # 선반 밑면 (팩 윗면 PB + 16.5보다 2.5 위)
SHELF_U = -10.0                    # 선반 끝 (팩 옆면에서 안쪽으로 10)
JAW_IN_END = U_IN - g2.JAW_T       # −12.7 조 안쪽 끝 (어림)
OW0 = U_PO + 0.3                   # 8.8 바깥 벽 안쪽면 (판 3.2 + 0.3 = 홈 3.5, 2안과 같음)
OW1 = OW0 + 3.5                    # 12.3 바깥 벽 바깥면 (12-12 머리 묻힘 자리 때문에 3.0 → 3.5)
LEAD = 1.0                         # 홈 입구 모따기 (위에서 판이 들어옴)

# 3 × 10 접시머리 철판피스 (12-09 실측: 머리 Ø약 5.7 · 길이 10(머리 포함) · 나사산 바깥 약 2.9)
S_LEN, S_HEAD_D, S_D = 10.0, 5.7, 2.9
CS_D0, CS_D1 = 6.1, 3.4            # 접시 자리: 바깥면 Ø6.1 → Ø3.4 (90°, 깊이 1.35) → 머리가 면보다 0.2 들어감 (12-12 사용자 "나사가 튀어나오지 않게")
S_TOP = OW1 + (S_HEAD_D - CS_D0) / 2                # 12.1 나사 머리 윗면 (바깥면 12.3보다 0.2 안)
S_TIP = S_TOP - S_LEN                               # 2.1 나사 끝
PILOT_D, PILOT_U = 2.2, 2.0                         # 밑구멍 Ø2.2(하우징 s3h와 같음, 골 2.08 ~ 2.18 · 바깥 2.9 → 한쪽 약 0.35 물림): 판 안쪽면 → u 2.0
# 헛돌지 않게 (12-12 사용자 "하우징 나사 헛돌지 않게 하는 방법론도"): ① 밑구멍 = 골지름 근처 Ø2.2(v5 Ø2.8은 물림 13%로 헛돎)
#   ② 출력 벽 4줄 1.6 → 나사산이 채움(20%)이 아니라 꽉 찬 벽에 물림  ③ 물리는 길이 3.2 ≥ 나사 지름 2.9
#   ④ 바깥 벽은 지나가는 구멍 → 한 곳에서만 물림  ⑤ 접시 자리에 머리가 앉으면 힘이 확 걸림 = 멈춤점


def f3(long=True, h_p=H_NOM):
    bot = LONG_BOT if long else SHORT_BOT
    arc = [(PAD - FIL + FIL * math.cos(math.radians(a)), SHELF_Z0 - FIL + FIL * math.sin(math.radians(a))) for a in range(0, 91, 10)]
    head = arc + [(SHELF_U + 1.0, SHELF_Z0), (SHELF_U, SHELF_Z0 + 1.0), (SHELF_U, TOP3 - 0.6),
            (SHELF_U + 0.6, TOP3), (OW1 - 0.8, TOP3), (OW1, TOP3 - 0.8)]
    if long:
        pts = [(PAD, bot + CH)] + head + [(OW1, PB - LEDGE), (BACK_BOT, bot), (PAD + CH, bot)]
    else:
        pts = [(PAD, bot + CH)] + head + [(OW1, bot + CH), (OW1 - CH, bot), (PAD + CH, bot)]
    f = _prism(pts, W3)
    ee = 0.01
    S = SIDE_IN
    f = f.cut(ubox(U_IN, OW0, -S, S, PB, TOP3 + 1))                                               # 판 홈 3.5 (위로 열림, 양 끝은 옆 벽)
    f = f.cut(_tri_y([(U_IN + ee, TOP3 - LEAD), (U_IN + ee, TOP3 + ee), (U_IN - LEAD, TOP3 + ee)], -S - ee, S + ee))   # 홈 입구 모따기
    f = f.cut(_tri_y([(OW0 - ee, TOP3 - LEAD), (OW0 - ee, TOP3 + ee), (OW0 + LEAD, TOP3 + ee)], -S - ee, S + ee))
    for s in (-1, 1):                                                                               # 옆 벽 입구 모따기
        y0 = s * S
        f = f.cut(cq.Workplane("YZ").polyline([(y0 - s * ee, TOP3 - LEAD), (y0 - s * ee, TOP3 + ee), (y0 + s * LEAD, TOP3 + ee)]).close()
                  .extrude(OW0 - U_IN + 0.02).translate((X(OW0) - 0.01, 0, 0)))
    f = f.cut(ubox(U_IN - 0.4, U_IN + 0.5, -S, S, PB - 0.5, PB))                                  # 판 아래 모서리 비킴
    f = f.cut(ubox(OW0 - 0.5, OW0 + 0.01, -S, S, PB - 0.5, PB))
    f = f.cut(ubox(GROOVE_U0, GROOVE_U1, -GROOVE_Y, GROOVE_Y, TOP3 - GROOVE_D, TOP3 + 1))         # 고무 띠 자리
    for s in (-1, 1):
        y, z = s * PITCH / 2, PB + h_p
        f = f.cut(_ax(PILOT_D / 2, U_IN + 0.5, PILOT_U, y, z))                                    # 밑구멍 (안쪽 몸)
        f = f.cut(_ax(CS_D1 / 2, OW1 + 0.1, OW0 - 0.1, y, z))                                    # 바깥 벽 지나가는 구멍
        cone = cq.Solid.makeCone(CS_D0 / 2, CS_D1 / 2, (CS_D0 - CS_D1) / 2, cq.Vector(X(OW1) - 0.001, y, z), cq.Vector(1, 0, 0))
        f = f.cut(cq.Workplane().add(cone))
    return f


def pad3(long=True):
    bot = LONG_BOT if long else SHORT_BOT
    return ubox(0, PAD, -W3 / 2 + 1, W3 / 2 - 1, bot + CH, SHELF_Z0 - FIL - 0.3)


def strip3():
    """선반 위 고무 띠 (붙일 때 두께 3, 그림은 조 아랫면(모델 PB + 24)에 눌린 모양)."""
    return ubox(GROOVE_U0 + 0.3, GROOVE_U1 - 0.3, -STRIP_Y, STRIP_Y, TOP3 - GROOVE_D, PB + g2.JAW_UP)


def screw3(s, h=H_NOM, u_top=S_TOP):
    """3 × 10 접시머리 철판피스 (끝이 뾰족). 머리 윗면 u_top."""
    y, z = s * PITCH / 2, PB + h
    hh = (S_HEAD_D - S_D) / 2                         # 머리 원뿔 높이 (90°)
    head = cq.Solid.makeCone(S_HEAD_D / 2, S_D / 2, hh, cq.Vector(X(u_top), y, z), cq.Vector(1, 0, 0))
    tip_l = 1.6
    shank = _ax(S_D / 2, u_top - hh, u_top - S_LEN + tip_l, y, z).val()
    tip = cq.Solid.makeCone(S_D / 2, 0.15, tip_l, cq.Vector(X(u_top - S_LEN + tip_l), y, z), cq.Vector(1, 0, 0))
    sc = cq.Workplane().add(head).union(cq.Workplane().add(shank)).union(cq.Workplane().add(tip))
    a = S_HEAD_D * 0.36
    for wy, wz in ((2 * a, 0.7), (0.7, 2 * a)):
        sc = sc.cut(ubox(u_top - 0.9, u_top + 0.1, y - wy / 2, y + wy / 2, z - wz / 2, z + wz / 2))
    return sc


def jaw_block(lo=JAW_LO):
    """조 아랫면 점검용 상자 (u: 판 안쪽면 → 안쪽 18, 아랫면 PB + lo)."""
    return ubox(JAW_IN_END, U_IN, -g2.JAW_W / 2, g2.JAW_W / 2, PB + lo, PB + lo + 10)


def checks():
    grip_n = g3.GRIP_N
    arm = (PB + JAW_LO) - (SHORT_BOT + (SHELF_Z0 - 1.5)) / 2      # 조 아랫면 ↔ 패드 가운데 (짧은 손가락)
    lever = U_IN - SHELF_U                                          # 판 안쪽면 ↔ 선반 끝 (선반 끝이 조를 누름)
    lever_old = U_IN - PAD                                          # 선반 없이 손가락 두께만
    return dict(
        top_to_jaw=(round(PB + JAW_LO - TOP3, 2), round(PB + JAW_HI - TOP3, 2)),
        shelf_to_pack_top=round(SHELF_Z0 - PACK_TOP, 2), shelf_in=round(-SHELF_U, 1), shelf_to_jaw_end=round(SHELF_U - JAW_IN_END, 2),
        screw_tip_u=round(S_TIP, 2), tip_to_face=round(S_TIP - PAD, 2), head_out=round(S_TOP - U_PO, 2),
        engage=round(U_IN - S_TIP, 2), pilot_left=round(PILOT_U - PAD, 2),
        # 틈 g가 남았을 때 패드 가운데가 벌어지는 길이 ≈ g × arm / lever
        splay_per_mm_gap=round(arm / lever, 2), splay_per_mm_gap_no_shelf=round(arm / lever_old, 2),
        shelf_push_n=round(grip_n * arm / lever, 1),
        h_short=round(TOP3 - SHORT_BOT, 1), h_long=round(TOP3 - LONG_BOT, 1),
        w_closed_out=round(2 * (e.PACK_HALF + S_TOP), 1))


def parts():
    out = {}
    pl = g4.plate_real().val()
    hw = [screw3(1).val(), screw3(-1).val()]
    jb = jaw_block().val()
    pack_top = ubox(-60, 0, -40, 40, PACK_TOP - 5, PACK_TOP).val()
    for k, lg in (("f3_long", True), ("f3_short", False)):
        s = f3(lg).val()
        bb = s.BoundingBox()
        out[k] = dict(valid=bool(s.isValid()), solids=len(s.Solids()), size=[round(bb.xlen, 1), round(bb.ylen, 1), round(bb.zlen, 1)],
                      vol=round(s.Volume() / 1000, 2), est_g=round(g3.print_est(s) * 1.23, 1),
                      ov_plate=round(s.intersect(pl).Volume(), 3), ov_jaw23=round(s.intersect(jb).Volume(), 3),
                      ov_pack_top=round(s.intersect(pack_top).Volume(), 3),
                      ov_screw=[round(s.intersect(o).Volume(), 2) for o in hw])
    out["screw_plate"] = [round(pl.intersect(o).Volume(), 3) for o in hw]
    return out


if __name__ == "__main__":
    print(checks())
    for k, v in parts().items():
        print(k, v)
