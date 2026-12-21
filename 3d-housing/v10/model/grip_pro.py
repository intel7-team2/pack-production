"""그리퍼 손가락 — 처음부터 다시 한 설계 (전문가 방식 제안, 2026-12-12 밤, 목업 · 확정 전)

사용자 (12-12): "로봇 그리퍼 설계 직무 전문가라면 이 상황에서 어떤 구조로 조정 가능한 설계안을 낼까.
                 내가 말한 방향은 지우고, 내가 준 치수만 가지고 이 용도에 맞게 설계"

── 조건표 (실측 · 기록에서 온 값만) ──────────────────────────────────────────────
  I1 흰 판: 두께 3.2(12-11 사진) · 폭 38.4(12-12 캘리퍼) · 높이 약 42.5(12-12 사진 13)
  I2 판 작은 구멍: Ø3.7(캘리퍼) 2개, 사이 28.4(v1에서 맞음, 블록 27.6 ~ 28.9),
     판 아래 끝 → 구멍 가운데 7.6 ~ 9.3 (사진 7.6 ~ 8.2 / 12-12 실물 맞춤 8.5 ~ 9.3) ← 불확실
  I3 판 바깥면: 아래 끝에서 29.85 위에 M5 육각 머리 (그 아래는 비어 있음)
  I4 알루미늄 조 아랫면: 판 아래 끝에서 약 24 위 (사진 어림)
  I5 그리퍼 행정(흰 판 바깥 폭): 다 열림 105.3 · 다 닫힘 74.3 · 지금 센서가 켜지는 폭 83.0 (12-11 캘리퍼)
  L1 잡는 힘: 한쪽 약 45 N (같은 형식 카탈로그 0.5 MPa)
  P1 팩: 66 × 66, 본체 ~ 62.31 · 뚜껑 62.31 ~ 82.81 · 윗판 ~ 86.81, 뚜껑 안쪽 턱 아래 끝 58.31 (모델)
  P2 뚜껑만 잡고 들면 본체가 빠질 수 있음 (자석 약 23 N ↔ 스프링 약 22 N, 12-10 실측) → 팩은 본체까지 잡아야 함
  P3 뚜껑을 본체에 눌러 덮을 때 반력 약 15 N (12-10 실측)
  P4 뚜껑만 집는 일(바닥 · 매거진)도 있음 → 손가락 아래 끝이 바닥 · 본체에 닿지 않는 짧은 끝도 필요

── 설계 원칙 (그리퍼 손가락 설계에서 보통 하는 것) ───────────────────────────────
  D1 위치는 면으로 잡고, 나사는 조이기만 한다.
       높이 기준 = 판 아래 끝(턱에 얹힘), 두께 기준 = 판 안쪽면. 폭 방향은 기준을 두지 않음(잡는 데 영향 없음).
       나사 구멍은 세로로 긴 구멍 + 옆 여유, 너트는 육각 홈 안에서 미끄러짐 → 판 구멍이 7.6 ~ 9.3 어디든 달림.
  D2 판에 한 번 다는 '어댑터'와 팩에 닿는 '손가락 끝'을 나눈다.
       끝(긴 · 짧은)은 아래에서 나사 2개로 바꿔 끼움. 닳거나 깨지거나 폭을 바꿀 때 끝만 다시 뽑음(같은 높이 · 같은 티칭).
  D3 PLA에 나사를 직접 박지 않는다. 모든 체결은 M3 쇠 볼트 + 너트 → 여러 번 풀었다 조여도 됨.
  D4 꺾이는 힘은 판 아래 끝을 감싸는 갈고리(ㄴ)와 볼트 당김으로 받는다. 작은 나사 하나에 매달리지 않음.
  D5 잡는 자리는 행정 가운데 근처(흰 판 바깥 89.4, 가운데 89.8)로 두고, 센서를 그 자리에 다시 맞춘다
       (같은 형식 설명서: 잡는 자리는 행정 가운데 쪽, 센서는 잡은 자리에서 맞춤). 열림 여유 · 더 닫힐 여유가 한쪽 약 8 · 7.5로 고르게 됨.
       → 손가락 한쪽 두께 8.5 = 패드 1.0 + 끝 앞벽 2.7 + 어댑터 4.8 (너트가 들어갈 두께)
  D6 출력 자세: 옆 단면(u–z)이 층이 되게 끝면을 바닥에 → 갈고리 뿌리 · 다리가 층을 가로지르지 않음.
좌표: grip_v3와 같음 (팩 가운데 (0, 0), 팔레트 윗면 z = 0, 왼쪽(−X) 손가락, u = 팩 옆면에서 바깥으로 잰 거리).
"""
import cadquery as cq

import grip_v2 as g2
import grip_v3 as g3

PACK_HALF, JOINT, PACK_TOP = g3.PACK_HALF, g3.JOINT, g3.PACK_TOP
PB = g3.PB_B                       # 70.31 판 아래 끝 (팩 윗면보다 16.5 아래, 지금 티칭과 같음)
LID_LOW = 58.31                    # 뚜껑 안쪽 턱 아래 끝 (바닥에 놓으면 여기가 바닥)

# ── 흰 판 ──
PT, PW, PH = 3.2, 38.4, 42.5
HOLE_Y, PLATE_HOLE = 14.2, 3.7
H_LO, H_HI, H_DRAW = 7.6, 9.3, 8.5

# ── 두께 (u, 팩 옆면 = 0) ──
PAD = 1.0
TIP_T = 2.7
AD_T = 4.8
U_AF = PAD + TIP_T                 # 3.7  어댑터 앞면 (= 끝 뒷면)
U_PI = U_AF + AD_T                 # 8.5  판 안쪽면
U_PO = U_PI + PT                   # 11.7 판 바깥면
GAP = 0.3
U_HI = U_PO + GAP                  # 12.0 갈고리 안쪽면
HOOK_T, HOOK_H = 2.5, 4.0
U_HO = U_HI + HOOK_T               # 14.5 갈고리 바깥면
T_GRIP = U_PI                      # 8.5 판 안쪽면 → 팩 옆면
W_GRIP = round(2 * PACK_HALF + 2 * T_GRIP + 2 * PT, 2)   # 89.4

# ── 크기 (y, z) ──
WA = 42.0                          # 어댑터 · 끝 폭
TOP = PB + 18.5                    # 어댑터 · 끝 위 끝 (조 아랫면 PB + 24보다 5.5 아래)
LEDGE = 6.0                        # 판 아래 턱 두께 (PB − 6 ~ PB)
# 판 볼트
BOLT_W = 4.4                       # 긴 구멍 폭 → 볼트 한 개당 옆 ±0.7 (구멍 사이 27.0 ~ 29.8)
BZ0, BZ1 = H_LO - 1.0, H_HI + 1.0  # 6.6 ~ 10.3 긴 구멍 가운데 범위 (판 아래 끝 기준)
NUT_AF, NUT_D, NUT_T = 5.6, 2.6, 2.4
# 끝 고정 나사 (아래에서 위로)
TS_Y, TS_U = 11.0, 9.0
TS_NUT_Z = (-4.4, -1.8)            # 턱 안 너트 홈 (판 아래 끝 기준)
CS_D, CS_H = 6.2, 1.9              # M3 접시머리 자리
# 끝
LONG_BOT = PB - 20.0               # 50.31 긴 끝: 본체를 12 잡음
SHORT_FRONT_BOT = JOINT + 2.0      # 64.31 짧은 끝 앞벽: 뚜껑 아래 끝보다 2 위
TIP_BLOCK_BOT = PB - 10.0          # 60.31 짧은 끝 받침: 뚜껑을 바닥에 놓았을 때 바닥(58.31)보다 2 위
CH = 1.5

ubox = g2.ubox
X = lambda u: -PACK_HALF - u


def _axu(r, u0, u1, y, z):
    """u0(바깥) → u1(안쪽) X축 원기둥."""
    return cq.Workplane("YZ").circle(r).extrude(u0 - u1).translate((X(u0), y, z))


def _slot_u(w, z0, z1, u0, u1, y):
    return cq.Workplane("YZ").slot2D(z1 - z0 + w, w, 90).extrude(u0 - u1).translate((X(u0), y, (z0 + z1) / 2))


def _cut_tri(f, pts, w):
    return f.cut(cq.Workplane("XZ").polyline(pts).close().extrude(w, both=True))


def adapter():
    """어댑터 (판에 한 번 다는 부품). 판 안쪽 판 + 판 아래 턱 + 판 바깥 갈고리."""
    a = ubox(U_AF, U_PI, -WA / 2, WA / 2, PB - LEDGE, TOP)                 # 안쪽 판 (판 안쪽면에 닿음)
    a = a.union(ubox(U_PI, U_HO, -WA / 2, WA / 2, PB - LEDGE, PB))          # 턱 (판 아래 끝이 얹힘 = 높이 기준)
    a = a.union(ubox(U_HI, U_HO, -WA / 2, WA / 2, PB, PB + HOOK_H))         # 갈고리 (판 바깥면을 받침)
    e = 0.01
    a = _cut_tri(a, [(X(U_HO) - e, PB + HOOK_H + e), (X(U_HO) - e, PB + HOOK_H - 1.2), (X(U_HO) + 1.2, PB + HOOK_H + e)], WA)  # 갈고리 위 바깥 깎음
    a = a.cut(ubox(U_PI - 0.4, U_PI + 0.5, -WA / 2 - 1, WA / 2 + 1, PB - 0.5, PB))     # 판 아래 안쪽 모서리 비킴
    a = a.cut(ubox(U_PO - 0.5, U_HI + 0.4, -WA / 2 - 1, WA / 2 + 1, PB - 0.5, PB))     # 판 아래 바깥 모서리 비킴
    for s in (-1, 1):
        y = s * HOLE_Y
        a = a.cut(_slot_u(BOLT_W, PB + BZ0, PB + BZ1, U_PI + 1, U_AF + NUT_D - 0.01, y))          # 볼트 긴 구멍 (바닥 2.2)
        a = a.cut(ubox(U_AF - 1, U_AF + NUT_D, y - NUT_AF / 2, y + NUT_AF / 2,
                       PB + BZ0 - 3.3, PB + BZ1 + 3.3))                                            # 너트 미끄럼 홈 (앞에서 넣음)
        yt = s * TS_Y
        a = a.cut(ubox(U_AF - 1, TS_U + 3.3, yt - NUT_AF / 2, yt + NUT_AF / 2, PB + TS_NUT_Z[0], PB + TS_NUT_Z[1]))  # 끝 나사 너트 홈
        a = a.cut(cq.Workplane("XY").circle(1.7).extrude(LEDGE - 0.6).translate((X(TS_U), yt, PB - LEDGE - 0.01)))   # 끝 나사 구멍
    return a


def _tip(front_bot, block_full):
    """손가락 끝. front_bot: 앞벽 아래 끝. block_full: 받침을 잡는 면까지 통째로(긴 끝)."""
    f = ubox(PAD, U_AF, -WA / 2, WA / 2, front_bot, TOP)                    # 앞벽 (패드 붙는 면 u = 1)
    if block_full:
        f = f.union(ubox(PAD, U_HO, -WA / 2, WA / 2, front_bot, PB - LEDGE))  # 긴 끝: 턱 아래를 통째로
        zseat = TIP_BLOCK_BOT
        for s in (-1, 1):                                                    # 아래에서 나사 넣는 깊은 자리
            f = f.cut(cq.Workplane("XY").circle(3.6).extrude(zseat - front_bot + 0.01).translate((X(TS_U), s * TS_Y, front_bot - 0.01)))
    else:
        f = f.union(ubox(U_AF - 0.01, U_HO, -WA / 2, WA / 2, TIP_BLOCK_BOT, PB - LEDGE))   # 짧은 끝: 턱 아래 받침
        zseat = TIP_BLOCK_BOT
    for s in (-1, 1):
        f = f.cut(cq.Workplane("XY").circle(1.7).extrude(LEDGE + 1).translate((X(TS_U), s * TS_Y, zseat - 0.5)))
        f = f.cut(cq.Workplane("XY").circle(CS_D / 2).workplane(offset=CS_H).circle(1.7).loft()
                  .translate((X(TS_U), s * TS_Y, zseat - 0.001)))           # 접시머리 자리
    e = 0.01
    xi = X(PAD)
    f = _cut_tri(f, [(xi + e, front_bot - e), (xi + e, front_bot + CH), (xi - CH, front_bot - e)], WA)   # 아래 안쪽 깎음
    f = _cut_tri(f, [(xi + e, TOP + e), (xi + e, TOP - 1.0), (xi - 1.0, TOP + e)], WA)                   # 위 안쪽 깎음
    xo = X(U_HO)
    zb = front_bot if block_full else TIP_BLOCK_BOT
    f = _cut_tri(f, [(xo - e, zb - e), (xo - e, zb + 1.5), (xo + 1.5, zb - e)], WA)                      # 아래 바깥 깎음
    return f


def tip_long():
    return _tip(LONG_BOT, True)


def tip_short():
    return _tip(SHORT_FRONT_BOT, False)


def pad(front_bot):
    return ubox(0, PAD, -WA / 2 + 1, WA / 2 - 1, front_bot + CH, TOP - 1.5)


def plate(h=H_DRAW):
    p = ubox(U_PI, U_PO, -PW / 2, PW / 2, PB, PB + PH)
    for s in (-1, 1):
        p = p.cut(_axu(PLATE_HOLE / 2, U_PO + 1, U_PI - 1, s * HOLE_Y, PB + h))
    return p


def plate_bolts(h=H_DRAW):
    """M3 × 8 둥근머리(머리 Ø5.5 × 2.4) + 너트, 판 구멍 높이 h."""
    out = []
    for s in (-1, 1):
        y = s * HOLE_Y
        b = _axu(2.75, U_PO + 2.4, U_PO, y, PB + h).union(_axu(1.5, U_PO, U_PO - 8.0, y, PB + h))
        out.append(b)
    return out[0].union(out[1])


def plate_nuts(h=H_DRAW):
    out = None
    for s in (-1, 1):
        n = cq.Workplane("YZ").polygon(6, NUT_AF / 0.8660254 - 0.2).extrude(NUT_T).rotate((0, 0, 0), (1, 0, 0), 30).translate((X(U_AF + NUT_T + 0.1), s * HOLE_Y, PB + h))
        out = n if out is None else out.union(n)
    return out


def tip_screws(zseat=TIP_BLOCK_BOT):
    """M3 × 8 접시머리 (아래에서 위로) + 턱 안 너트."""
    out = None
    for s in (-1, 1):
        y = s * TS_Y
        head = cq.Workplane("XY").circle(CS_D / 2 - 0.1).workplane(offset=CS_H - 0.1).circle(1.5).loft().translate((X(TS_U), y, zseat))
        sh = cq.Workplane("XY").circle(1.5).extrude(8.0).translate((X(TS_U), y, zseat))
        nut = cq.Workplane("XY").polygon(6, NUT_AF / 0.8660254 - 0.2).extrude(NUT_T).translate((X(TS_U), y, PB + TS_NUT_Z[0] + 0.1))
        s3 = head.union(sh).union(nut)
        out = s3 if out is None else out.union(s3)
    return out


def caps():
    out = None
    for y in (-g2.CAP_PITCH / 2, g2.CAP_PITCH / 2):
        c = _axu(4.25, U_PO + 6.0, U_PO, y, PB + g2.CAP_UP)
        out = c if out is None else out.union(c)
    return out


def jaw():
    return ubox(U_PI - g2.JAW_T, U_PI, -g2.JAW_W / 2, g2.JAW_W / 2, PB + g2.JAW_UP, PB + PH + 22)


def body():
    z0 = PB + PH + 22
    return g2.box(-56, 56, -24, 24, z0, z0 + 30)


def checks():
    """숫자 점검: 조정 범위 · 틈 · 힘."""
    grip_n = g3.GRIP_N
    w_open, w_close, w_mid = 105.3, 74.3, (105.3 + 74.3) / 2
    lever_bolt = H_DRAW
    m_long = grip_n * (PB - LONG_BOT)
    bolt_t = m_long / lever_bolt
    return dict(
        t_grip=T_GRIP, w_grip=W_GRIP, w_mid=round(w_mid, 2), open_side=round((w_open - W_GRIP) / 2, 2), close_side=round((W_GRIP - w_close) / 2, 2),
        hole_z=(round(BZ0 + 0.0, 2), round(BZ1, 2)), hole_y_each=round((BOLT_W - 3.0) / 2, 2), pitch_ok=(round(2 * HOLE_Y - (BOLT_W - 3.0), 2), round(2 * HOLE_Y + (BOLT_W - 3.0), 2)),
        top_to_jaw=round(PB + g2.JAW_UP - TOP, 2), hook_to_hole=round(H_LO - 2.6 - HOOK_H, 2), hook_to_cap=round(g2.CAP_FREE - HOOK_H, 2),
        short_to_body=round(SHORT_FRONT_BOT - JOINT, 2), short_block_to_floor=round(TIP_BLOCK_BOT - LID_LOW, 2),
        long_body_grip=round(JOINT - LONG_BOT, 2), lid_grip=round(PACK_TOP - JOINT, 2),
        out_extra=round(U_HO - U_PO, 2), open_outer=round(w_open + 2 * (U_HO - U_PO), 1),
        m_long=round(m_long), bolt_t_total=round(bolt_t), bolt_t_each=round(bolt_t / 2),
        bolt_len=round(PT + (AD_T - NUT_D) + NUT_T, 2), tip_screw_reach=round((PB + TS_NUT_Z[0] + NUT_T) - TIP_BLOCK_BOT, 2))


def parts():
    a, tl, ts = adapter(), tip_long(), tip_short()
    out = {}
    for k, s in (("adapter", a), ("tip_long", tl), ("tip_short", ts)):
        v = s.val()
        bb = v.BoundingBox()
        est = g3.print_est(v)
        out[k] = dict(valid=bool(v.isValid()), solids=len(v.Solids()), size=[round(bb.xlen, 1), round(bb.ylen, 1), round(bb.zlen, 1)],
                      vol=round(v.Volume() / 1000, 2), est_g=round(est * 1.23, 1))
    # 겹침 점검 (조립 상태에서 부품끼리 부피 겹침이 없어야 함)
    pl = plate().val()
    hw = [plate_bolts().val(), plate_nuts().val(), tip_screws().val()]
    for k1, s1 in (("adapter", a.val()), ("tip_long", tl.val()), ("tip_short", ts.val())):
        ov = [round(s1.intersect(o).Volume(), 3) for o in [pl] + hw]
        out[k1]["overlap_plate_bolt_nut_screw"] = ov
    out["adapter_tip_long"] = round(a.val().intersect(tl.val()).Volume(), 3)
    out["adapter_tip_short"] = round(a.val().intersect(ts.val()).Volume(), 3)
    return out


if __name__ == "__main__":
    print(checks())
    for k, v in parts().items():
        print(k, v)
