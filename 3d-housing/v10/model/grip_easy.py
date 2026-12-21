"""그리퍼 손가락 — 조립이 쉬운 두 안 (2026-12-12 밤, 목업 · 확정 전)

사용자 (12-12): "조립의 간편함은 생각하긴 했니? 저걸 어떻게 조립하려고, 겁나 빡센데" → "1 2 안 시뮬레이터로"
  전문가안 한 몸 버전은 손이 셋 필요했음(손가락 받치기 · 처지는 너트 받치기 · 안 보이는 너트 구멍에 볼트 찾기).
  조립 기준: 두 손 + 공구 하나, 로봇에 달린 채로 할 수 있게, 로봇 앞에서는 따로 노는 작은 부품 없음.

1안 끼우고 조이기 — 판 구멍을 아예 안 씀
  손가락 홈(판 두께 3.2 + 0.6)에 판 아래 끝을 밀어 올리면 턱에 닿아 높이가 정해지고, 옆 벽이 가운데를 맞춤(판 폭 38.4 + 한쪽 0.5).
  바깥 벽의 M3 × 8 나사 2개가 판을 안쪽 벽으로 눌러 고정. 너트는 작업대에서 위 홈에 떨어뜨려 넣고 나사를 몇 바퀴 걸어 둠
  → 나사가 지나가면 너트는 못 빠지고 못 돎(한 덩어리). PLA에 나사산을 직접 내지 않음(여러 번 풀었다 조여도 됨).
2안 v1처럼 판 구멍에 나사 바로 박기 + 턱
  v1(기존 작은 나사 2개, 판 안쪽면에 평평하게)에 판 아래 끝을 받는 턱 + 바깥 걸림 턱(높이 2.5)을 더함.
  턱이 높이를 정하므로 밑구멍 높이 = 판 아래 끝 → 구멍 가운데.
  12-12 밤 사용자 "검정색 블록 치수 측정한 거 보면 알지 않나?" → 구멍 높이 9.2:
    · 검정 블록(원래 손가락) 높이 18.4, 구멍은 그 가운데(사진 35fbb950: 양쪽 끝에서 8.8 ~ 9.35) = 9.2
    · 블록 아래 끝 = 판 아래 끝 (사진 add22025, 캘리퍼 아래 턱에 둘 다 닿음)
    · 맨 판 사진 17912920: 판 폭 38.4를 자로 재면 판 아래 끝 → 구멍 가운데 약 9.2
    · 12-12 오후 v3(8.0)를 끼웠을 때 판 구멍이 0.5 ~ 1.3 위 → 8.5 ~ 9.3
    (예전 7.6 ~ 8.2는 사진 13 · 14번 기울기 때문에 낮게 읽은 값)
  판 구멍 Ø3.7 안에서 작은 나사(Ø약 2.6)가 한쪽 0.55까지 비킬 수 있음.

공통: 두께 5.3(v3와 같음 → 닫힘 센서 83.0 그대로) · 판 아래 끝 PB 70.31(티칭 그대로) · 위 끝 PB + 18.5(조 아랫면 PB + 24)
      긴 손가락 아래 끝 PB − 20(본체 12 잡음) · 짧은 손가락 아래 끝 PB − 6(뚜껑만)
좌표: grip_v3와 같음 (팩 가운데 (0, 0), 팔레트 윗면 z = 0, 왼쪽(−X) 손가락, u = 팩 옆면에서 바깥으로 잰 거리).
"""
import cadquery as cq

import grip_v2 as g2
import grip_v3 as g3
import grip_v4 as g4

PACK_HALF, JOINT, PACK_TOP = g3.PACK_HALF, g3.JOINT, g3.PACK_TOP
PB = g3.PB_B                       # 70.31
LID_LOW = 58.31
PAD = 1.0
U_IN = g3.T_GRIP                   # 5.3 판 안쪽면 (= 손가락 두께, 패드 포함)
PT = 3.2
U_PO = U_IN + PT                   # 8.5 판 바깥면
PW = 38.4
PITCH, H_NOM, PLATE_HOLE = 28.4, 9.2, 3.7      # H_NOM: 검정 블록 18.4의 가운데 (위 설명)
g4.H_NOM = H_NOM                   # 흰 판 모델 구멍도 같은 높이로
TOP = PB + 18.5
LEDGE = 6.0
LONG_BOT, SHORT_BOT = PB - 20.0, PB - LEDGE      # 50.31 / 64.31
BACK_BOT = 6.0                     # 긴 손가락 아래 끝 두께 (u)
CH = 1.5

ubox = g2.ubox
X = lambda u: -PACK_HALF - u

# ── 1안 ──
W1 = 44.0
SLOT1 = PT + 0.6                   # 3.8 판 홈 (나사가 판을 안쪽 벽으로 밀어 붙임)
U_OW0 = U_IN + SLOT1               # 9.1 바깥 벽 안쪽면
U_OW1 = U_OW0 + 3.0                # 12.1 바깥 벽 바깥면
SIDE_IN = PW / 2 + 0.5             # 19.7 옆 벽 안쪽면 (판 폭 38.4 + 한쪽 0.5)
CL_Y, CL_Z = 8.0, 12.0             # 조임 나사 자리 (판 아래 끝 기준) — 판 구멍(±14.2, 7.6 ~ 9.3)과 떨어짐
BOSS_R, U_BOSS = 5.5, 15.0         # 나사 자리 혹
NUT_AF, NUT_T, NUT_C = 5.5, 2.4, 6.35
N1_U0, N1_U1 = U_OW0 + 1.0, U_OW0 + 3.6          # 10.1 ~ 12.7 너트 홈 (위에서 떨어뜨림)
CL_LEN = 8.0                       # M3 × 8
LEAD = 1.0                         # 홈 입구 모따기

# ── 2안 ──
W2 = 42.0
LIP_U0, LIP_U1, LIP_H = U_PO + 0.3, U_PO + 1.5, 2.5   # 8.8 ~ 10.0 바깥 걸림 턱
PILOT_D, PILOT_DEPTH = 2.3, 3.3    # 기존 작은 나사 밑구멍 (v1 · A와 같음)
SCR_D, SCR_HEAD_D, SCR_HEAD_T, SCR_LEN = 2.6, 5.0, 2.0, 6.0   # 기존 작은 십자 나사 (어림)
FIT_R = round((PLATE_HOLE - SCR_D) / 2, 2)        # 0.55 판 구멍 안에서 나사가 비킬 수 있는 거리


def _ax(r, u0, u1, y, z):
    """u0(바깥) → u1(안쪽) X축 원기둥 (u0 > u1)."""
    return cq.Workplane("YZ").circle(r).extrude(u0 - u1).translate((X(u0), y, z))


def _prism(pts, w):
    return cq.Workplane("XZ").polyline([(X(u), z) for u, z in pts]).close().extrude(w / 2, both=True)


def _tri_y(pts, y0, y1):
    """u–z 삼각형을 y0 ~ y1로 민 것 (깎는 데 씀)."""
    return cq.Workplane("XZ").polyline([(X(u), z) for u, z in pts]).close().extrude(y1 - y0).translate((0, y1, 0))


# ───────── 1안 ─────────
def f1(long=True):
    bot = LONG_BOT if long else SHORT_BOT
    if long:
        pts = [(PAD, bot + CH), (PAD, TOP - 1), (PAD + 1, TOP), (U_OW1 - 0.8, TOP), (U_OW1, TOP - 0.8),
               (U_OW1, PB - LEDGE), (BACK_BOT, bot), (PAD + CH, bot)]
    else:
        pts = [(PAD, bot + CH), (PAD, TOP - 1), (PAD + 1, TOP), (U_OW1 - 0.8, TOP), (U_OW1, TOP - 0.8),
               (U_OW1, bot + CH), (U_OW1 - CH, bot), (PAD + CH, bot)]
    f = _prism(pts, W1)
    f = f.cut(ubox(U_IN, U_OW0, -SIDE_IN, SIDE_IN, PB, TOP + 1))                               # 판 홈 (옆 벽은 남음)
    e = 0.01
    f = f.cut(_tri_y([(U_IN + e, TOP - LEAD), (U_IN + e, TOP + e), (U_IN - LEAD, TOP + e)], -SIDE_IN - e, SIDE_IN + e))   # 홈 입구 모따기 (안쪽 벽)
    f = f.cut(_tri_y([(U_OW0 - e, TOP - LEAD), (U_OW0 - e, TOP + e), (U_OW0 + LEAD, TOP + e)], -SIDE_IN - e, SIDE_IN + e))  # (바깥 벽)
    for s in (-1, 1):                                                                            # (옆 벽)
        y0 = s * SIDE_IN
        f = f.cut(cq.Workplane("YZ").polyline([(y0 - s * e, TOP - LEAD), (y0 - s * e, TOP + e), (y0 + s * LEAD, TOP + e)]).close()
                  .extrude(U_OW0 - U_IN + 0.02).translate((X(U_OW0) - 0.01, 0, 0)))
    f = f.cut(ubox(U_IN - 0.4, U_IN + 0.5, -SIDE_IN, SIDE_IN, PB - 0.5, PB))                  # 판 아래 모서리 비킴
    f = f.cut(ubox(U_OW0 - 0.5, U_OW0 + 0.4, -SIDE_IN, SIDE_IN, PB - 0.5, PB))
    for s in (-1, 1):
        y, z = s * CL_Y, PB + CL_Z
        f = f.union(_ax(BOSS_R, U_BOSS, U_OW1 - 0.5, y, z))                                   # 나사 자리 혹
    for s in (-1, 1):
        y, z = s * CL_Y, PB + CL_Z
        f = f.cut(_ax(1.7, U_BOSS + 1, U_OW0 - 0.1, y, z))                                    # 나사 구멍 Ø3.4
        f = f.cut(ubox(N1_U0, N1_U1, y - 2.85, y + 2.85, z - NUT_C / 2 - 0.15, TOP + 1))       # 너트 홈 (위로 열림)
    return f


def pad(long=True, w=W1):
    bot = LONG_BOT if long else SHORT_BOT
    return ubox(0, PAD, -w / 2 + 1, w / 2 - 1, bot + CH, TOP - 1.5)


def _nut_x(u_out, y, z):
    """M3 너트 (축 = u), 평평한 면이 ±y. u_out − 2.4 ~ u_out."""
    d = NUT_AF / 0.8660254 - 0.1
    return cq.Workplane("YZ").polygon(6, d).extrude(NUT_T).rotate((0, 0, 0), (1, 0, 0), 30).translate((X(u_out), y, z))


def nut1(s):
    return _nut_x(N1_U1 - 0.1, s * CL_Y, PB + CL_Z)


def _pan_screw(u_tip, length, y, z, d=3.0, hd=5.5, ht=2.0):
    """둥근머리 십자 나사, 끝이 u_tip. 머리 바깥면에 십자 홈(돌아가는 게 보이게)."""
    u_h = u_tip + length
    s = _ax(d / 2, u_h, u_tip, y, z).union(_ax(hd / 2, u_h + ht, u_h, y, z))
    a = hd * 0.36
    for wy, wz in ((2 * a, 0.7), (0.7, 2 * a)):
        s = s.cut(ubox(u_h + ht - 0.9, u_h + ht + 0.1, y - wy / 2, y + wy / 2, z - wz / 2, z + wz / 2))
    return s


def screw1(s, u_tip=U_PO):
    return _pan_screw(u_tip, CL_LEN, s * CL_Y, PB + CL_Z)


# ───────── 2안 ─────────
def f2(long=True, h_p=H_NOM):
    bot = LONG_BOT if long else SHORT_BOT
    lip = [(U_IN, PB), (LIP_U0, PB), (LIP_U0, PB + LIP_H), (LIP_U1 - 0.6, PB + LIP_H), (LIP_U1, PB + LIP_H - 0.6)]
    if long:
        pts = [(PAD, bot + CH), (PAD, TOP - 1), (PAD + 1, TOP), (U_IN, TOP)] + lip + [(LIP_U1, PB - LEDGE), (BACK_BOT, bot), (PAD + CH, bot)]
    else:
        pts = [(PAD, bot + CH), (PAD, TOP - 1), (PAD + 1, TOP), (U_IN, TOP)] + lip + [(LIP_U1, bot + CH), (LIP_U1 - CH, bot), (PAD + CH, bot)]
    f = _prism(pts, W2)
    f = f.cut(ubox(U_IN - 0.4, U_IN + 0.5, -W2, W2, PB - 0.5, PB))                            # 판 아래 모서리 비킴
    f = f.cut(ubox(LIP_U0 - 0.5, LIP_U0 + 0.01, -W2, W2, PB - 0.5, PB))
    for s in (-1, 1):
        f = f.cut(_ax(PILOT_D / 2, U_IN + 0.5, U_IN - PILOT_DEPTH, s * PITCH / 2, PB + h_p))    # 밑구멍
    return f


def screw2(s, h=H_NOM, u_tip=U_PO - SCR_LEN):
    return _pan_screw(u_tip, SCR_LEN, s * PITCH / 2, PB + h, d=SCR_D, hd=SCR_HEAD_D, ht=SCR_HEAD_T)


# ───────── 점검 ─────────
def checks():
    grip_n = g3.GRIP_N
    m = grip_n * (PB - LONG_BOT)                       # 판 아래 20을 45 N으로 미는 가장 나쁜 경우 (N·mm)
    return dict(
        t_grip=U_IN, w_grip=round(2 * PACK_HALF + 2 * U_IN + 2 * PT, 2),
        slot1=SLOT1, side_room=round(SIDE_IN - PW / 2, 2), clamp_travel=round(U_OW0 - (U_BOSS - CL_LEN + 0.0), 2),
        plate_t_ok=(round(U_BOSS - CL_LEN - U_IN, 2), SLOT1),            # 나사 머리가 혹에 닿기 전까지 누를 수 있는 판 두께 (1.7 ~ 3.8)
        head_gap=round(U_PO + CL_LEN - U_BOSS, 2), out1=round(U_PO + CL_LEN + 2.0 - U_PO, 1), out1_body=round(U_BOSS - U_PO, 1),
        out2=round(LIP_U1 - U_PO, 1), out2_head=round(SCR_HEAD_T, 1),
        nut_back=round(U_BOSS - N1_U1, 2), nut_front=round(N1_U0 - U_OW0, 2),
        clamp_to_hole=round(PITCH / 2 - CL_Y - PLATE_HOLE / 2 - 1.7, 2),
        m=round(m), react1=round(m / CL_Z), react1_each=round(m / CL_Z / 2), react2_each=round(m / H_NOM / 2),
        fit_r=FIT_R, top_to_jaw=round(PB + g2.JAW_UP - TOP, 2), lip_to_head=round(7.6 - SCR_HEAD_D / 2 - LIP_H, 2),
        short_to_body=round(SHORT_BOT - JOINT, 2), short_to_floor=round(SHORT_BOT - LID_LOW, 2), long_body=round(JOINT - LONG_BOT, 2))


def parts():
    out = {}
    pl = g4.plate_real().val()
    hw1 = [nut1(1).val(), nut1(-1).val(), screw1(1).val(), screw1(-1).val()]
    hw2 = [screw2(1).val(), screw2(-1).val()]
    for k, fn, lg, hw in (("e1_long", f1, True, hw1), ("e1_short", f1, False, hw1), ("e2_long", f2, True, hw2), ("e2_short", f2, False, hw2)):
        s = fn(lg).val()
        bb = s.BoundingBox()
        out[k] = dict(valid=bool(s.isValid()), solids=len(s.Solids()), size=[round(bb.xlen, 1), round(bb.ylen, 1), round(bb.zlen, 1)],
                      vol=round(s.Volume() / 1000, 2), est_g=round(g3.print_est(s) * 1.23, 1),
                      ov_plate=round(s.intersect(pl).Volume(), 3), ov_hw=[round(s.intersect(o).Volume(), 3) for o in hw])
    out["screw1_plate"] = [round(pl.intersect(o).Volume(), 3) for o in hw1[2:]]
    return out


if __name__ == "__main__":
    print(checks())
    for k, v in parts().items():
        print(k, v)
