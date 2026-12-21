"""그리퍼 손가락 — 구멍이 어긋나도 달 수 있는 다섯 시안 (2026-12-12 저녁, 목업 · 확정 전)

사용자 (12-12): "지금 저게 안 맞을 수도 있으니 안전하게 장착할 수 있는 모델도 고려해서 5가지 시안,
                 여유 있게, 가능하면 어느 정도 강성 확보. 초기에 만든 아주 심플한 버전(v1)은 피스 위치 정확했음"

근거
  F1 12-12 실물: v3(홈 39.9 · 높이 8.0)에 끼우니 판 구멍이 창보다 옆 1.5 ~ 1.7 · 위 0.5 ~ 1.3 어긋남
  F2 12-12 사진 14번 캘리퍼: 흰 판 폭 약 38.4 (v3는 39.5로 그림 → 홈 39.9에서 판이 1.5 놂)
  F3 12-12 사진 13 · 14번을 판 폭으로 재면: 구멍 사이 28.5(28.2 ~ 28.9) · 판 아래 끝 → 구멍 7.6 ~ 8.2 (±0.4)
     F1을 판이 홈 바닥에 닿았다고 보고 풀면 8.5 ~ 9.3 → 높이는 7.6 ~ 9.3 범위로 둠
  F4 v1(구멍 사이 28.4 · 판 끝에 맞추는 곳 없이 나사 2개로만 자리 잡음)은 피스 위치가 맞았음 (사용자)
     → 구멍 사이 28.4는 맞다. 어긋남은 '판 끝(옆 · 아래)에 맞춘 홈'이 구멍과 다른 자리를 강요해서 생김
설계 원칙: 판 두께(3.2, 캘리퍼)처럼 확실한 값에만 꼭 맞추고, 불확실한 값(구멍 높이 · 판 끝 → 구멍)은
  ① 나사가 자리를 잡게 비워 두거나(A · B) ② 조립 때 맞추거나(C · D) ③ 아예 안 씀(E).
좌표: grip_v3와 같음 (팩 가운데 (0, 0), 팔레트 윗면 z = 0, 왼쪽(−X) 손가락, u = 팩 옆면에서 바깥으로 잰 거리).
두께 5.3(닫힘 신호 83.0) · 길이(판 아래 20) · 패드 · 출력 자세는 v3 긴 버전(n_f)과 같음. 짧은 버전은 판 아래만 6으로.
"""
import cadquery as cq

import grip_v2 as g2
import grip_v3 as g3

PACK_HALF, JOINT, PACK_TOP = g3.PACK_HALF, g3.JOINT, g3.PACK_TOP
PAD, U_IN, SLOT, LIP_T = g3.PAD, g3.U_IN, g3.SLOT, g3.LIP_T     # 1.0 · 5.3 · 3.5 · 2.6
U_GAP = U_IN + SLOT                                               # 8.8 바깥 벽 안쪽면
U_EDGE = g3.U_EDGE                                                # 11.4 바깥 벽 바깥면
PT = g3.PT                                                        # 3.2 판 두께
PB = g3.PB_B                                                      # 70.31 판 아래 끝 (티칭 그대로)
HANG, IN_TOP, W = g3.HANG, g3.IN_TOP, g3.W_WIDE                  # 20 · 18.5 · 44.7
CH = g3.CH

# ── 흰 판 (12-12 값) ──
PW_REAL = 38.4               # F2
PITCH = 28.4                 # F4 (v1에서 맞았음)
H_NOM = 8.5                  # 그림에 쓰는 구멍 높이 (v1 값, 7.6 ~ 9.3 가운데쯤)
H_LO, H_HI = 7.6, 9.3        # F3
PLATE_HOLE = 3.7             # 12-12 캘리퍼

# ── 시안 공통 ──
SIDE_ROOM = 1.0              # 여유형 홈: 판 옆으로 한쪽 1.0씩 (판 끝 → 구멍 불확실 ±0.4 + 여유)
POCKET_LOOSE = PW_REAL + 2 * SIDE_ROOM          # 40.4
POCKET_SNUG = PW_REAL + 0.4                     # 38.8 (한쪽 0.2)
FLOAT = H_HI + 0.5 - H_NOM   # 1.3  나사가 자리 잡는 시안: 홈 바닥을 판 아래 끝보다 1.3 낮춤 → 구멍이 9.8까지 높아도 판이 바닥에 안 닿음
PILOT_D, PILOT_DEPTH = 2.3, 3.3                 # 기존 작은 나사용 밑구멍 (잡는 면 쪽 1.0 막힘)
WIN_D = 8.0                  # 바깥 벽 나사 창 (v3 7.0 → 8.0)
M3_CLR, M3_NUT_AF, M3_NUT_T, M3_HEAD = 3.4, 5.6, 2.6, 6.0
SLOT_LO, SLOT_HI = 7.1, 9.8  # D: 세로 긴 구멍 가운데가 움직일 수 있는 높이 (H_LO − 0.5 ~ H_HI + 0.5)
C_WIN = 11.0                 # C: 드릴 · 부싱이 들어가는 큰 창 (가운데 8.45, ±2.25까지)
C_MID = (H_LO + H_HI) / 2    # 8.45
E_Y, E_Z, E_BOSS_D, E_BOSS_T = 8.0, 12.0, 11.0, 3.9   # E: 조임 나사 자리 (판 구멍 ±14.2와 떨어짐)

ubox = g2.ubox
X = lambda u: -PACK_HALF - u                    # u → x (왼쪽 손가락)


def _ax(r, u0, u1, y, z):
    """u0(바깥) → u1(안쪽)으로 가는 X축 원기둥 (u0 > u1)."""
    return cq.Workplane("YZ").circle(r).extrude(u0 - u1).translate((X(u0), y, z))


def _ax_slot(w, z0, z1, u0, u1, y):
    """세로 긴 구멍 (폭 w, 가운데가 z0 ~ z1)."""
    return cq.Workplane("YZ").slot2D(z1 - z0 + w, w, 90).extrude(u0 - u1).translate((X(u0), y, (z0 + z1) / 2))


def _ax_rect(wy, wz, u0, u1, y, z, r=0.0):
    s = cq.Workplane("YZ").rect(wy, wz).extrude(u0 - u1)
    if r:
        s = s.edges("|X").fillet(r)
    return s.translate((X(u0), y, z))


def _shoe(pocket_w, floor_dz, lip=True, side=True, foot=6.0, foot_full=False, hang=HANG):
    """기본 모양: 안쪽 벽(잡는 면, 패드 자리 u = 1) + 발 + (바깥 벽) + (옆 벽).
    floor_dz: 홈 바닥 높이 − 판 아래 끝 (0 = 판이 바닥에 앉음, −1.3 = 1.3 띄움)."""
    pb = PB
    zb, top = pb - hang, pb + IN_TOP
    ff = pb + floor_dz
    f = ubox(PAD, U_IN, -W / 2, W / 2, zb, top)
    fb = zb if foot_full else max(zb, ff - foot)
    f = f.union(ubox(U_IN, U_EDGE, -W / 2, W / 2, fb, ff))
    if lip:
        f = f.union(ubox(U_GAP, U_EDGE, -W / 2, W / 2, ff, top))
    if side:
        for s in (-1, 1):
            y0, y1 = sorted((s * pocket_w / 2, s * W / 2))
            f = f.union(ubox(U_IN, U_GAP, y0, y1, ff, top))
    e = 0.01
    xi, xo = X(PAD), X(U_EDGE)
    f = g3._cut_tri(f, [(xi + e, zb - e), (xi + e, zb + CH), (xi - CH, zb - e)], W)        # 아래 안쪽 깎음
    f = g3._cut_tri(f, [(xo - e, fb - e), (xo - e, fb + 1.5), (xo + 1.5, fb - e)], W)      # 발 아래 바깥 깎음
    if floor_dz == 0:
        f = f.cut(ubox(U_IN - 0.5, U_IN + 0.6, -W / 2 - 1, W / 2 + 1, pb - 0.6, pb))        # 판 아래 안쪽 모서리 비킴
    return f, zb, top


def _pads(zb, top):
    return [ubox(0, PAD, -W / 2 + 1, W / 2 - 1, zb + CH, top - 1.5)]


def _small_screws(z):
    """기존 작은 십자 나사 (머리 Ø5 · 높이 2, 길이 6), 판 바깥에서."""
    out = None
    for y in (-PITCH / 2, PITCH / 2):
        s = _ax(2.5, U_IN + PT + 2.0, U_IN + PT, y, z).union(_ax(1.3, U_IN + PT, U_IN + PT - 6.0, y, z))
        out = s if out is None else out.union(s)
    return out


def s_a():
    """A 여유 신발 — 나사가 자리 잡음. 홈 옆 한쪽 1.0, 바닥 1.3 띄움. 바깥 벽이 꺾임을 받음."""
    f, zb, top = _shoe(POCKET_LOOSE, -FLOAT)
    z = PB + H_NOM
    for y in (-PITCH / 2, PITCH / 2):
        f = f.cut(_ax(PILOT_D / 2, U_IN + 0.5, U_IN - PILOT_DEPTH, y, z))
        f = f.cut(_ax(WIN_D / 2, U_EDGE + 1, U_GAP - 1, y, z))
    return dict(key="sa", short="A 여유 신발", name="A 여유 신발 — 나사가 자리 잡음", finger=f, pads=_pads(zb, top),
                hw=[("small", _small_screws(z))], z_bot=zb, top=top, lip=True,
                fit=dict(dy=(-SIDE_ROOM, SIDE_ROOM), h=(None, H_NOM + FLOAT)), kit="기존 작은 나사 2개 (그대로)",
                bend="바깥 벽", tools="드라이버")


def s_b():
    """B v1 블록 + 받침 다리 — v1처럼 판 안쪽에 평평하게 대고 나사 2개. 판 아래는 통째로 두껍게(11.4)."""
    f, zb, top = _shoe(None, -FLOAT, lip=False, side=False, foot_full=True)
    z = PB + H_NOM
    for y in (-PITCH / 2, PITCH / 2):
        f = f.cut(_ax(PILOT_D / 2, U_IN + 0.5, U_IN - PILOT_DEPTH, y, z))
    return dict(key="sb", short="B v1 + 다리", name="B v1 블록 + 받침 다리 — 가장 단순", finger=f, pads=_pads(zb, top),
                hw=[("small", _small_screws(z))], z_bot=zb, top=top, lip=False,
                fit=dict(dy=(None, None), h=(None, H_NOM + FLOAT)), kit="기존 작은 나사 2개 (그대로)",
                bend="나사 2개가 당김", tools="드라이버")


def bushing():
    """C용 가운데 맞춤 부싱: 판 구멍(Ø3.7)에 끼워 드릴(Ø2.3)을 가운데로 안내. 바깥 Ø3.5 · 안 Ø2.4 · 길이 3.2 + 테 Ø6.5 × 1."""
    t = cq.Workplane("YZ").circle(3.5 / 2).circle(2.4 / 2).extrude(PT)
    fl = cq.Workplane("YZ").circle(6.5 / 2).circle(2.4 / 2).extrude(1.0).translate((PT, 0, 0))
    return t.union(fl)


def s_c():
    """C 맞춰 뚫기 — 꽉 끼는 신발(홈 38.8, 판이 바닥에 앉음), 밑구멍 없이 뽑고 조립 때 판 구멍으로 뚫음."""
    f, zb, top = _shoe(POCKET_SNUG, 0.0)
    for y in (-PITCH / 2, PITCH / 2):
        f = f.cut(_ax_rect(C_WIN, C_WIN, U_EDGE + 1, U_GAP - 1, y, PB + C_MID, r=3.0))
    hw = None
    for y in (-PITCH / 2, PITCH / 2):
        bsh = bushing().rotate((0, 0, 0), (0, 0, 1), 180).translate((X(U_IN), y, PB + H_NOM))
        hw = bsh if hw is None else hw.union(bsh)
    return dict(key="sc", short="C 맞춰 뚫기", name="C 맞춰 뚫기 — 꽉 끼게 달고 판 구멍으로 밑구멍", finger=f, pads=_pads(zb, top),
                hw=[("bush", hw)], z_bot=zb, top=top, lip=True,
                fit=dict(dy=(-2.25, 2.25), h=(C_MID - 2.25, C_MID + 2.25)), kit="기존 작은 나사 2개 + 출력 부싱 2개",
                bend="바깥 벽 (판이 꽉 낌)", tools="손드릴 · Ø2.3 드릴 날")


def s_d():
    """D 세로 긴 구멍 + M3 볼트 · 너트 — 판이 바닥에 앉고, 높이 차이는 긴 구멍이 받음. 너트는 바깥 벽 긴 창에 끼워 안 돎."""
    f, zb, top = _shoe(POCKET_LOOSE, 0.0)
    z0, z1 = PB + SLOT_LO, PB + SLOT_HI
    for y in (-PITCH / 2, PITCH / 2):
        f = f.cut(_ax_slot(M3_CLR, z0, z1, U_IN + 0.5, PAD - 1, y))                       # 볼트 긴 구멍 (안쪽 벽 관통)
        f = f.cut(_ax_slot(M3_HEAD, z0, z1, PAD + 2.0, PAD - 1, y))                       # 머리 자리 (잡는 면에서 2.0, 패드가 덮음)
        f = f.cut(_ax_rect(M3_NUT_AF, (z1 - z0) + 6.6, U_EDGE + 1, U_GAP - 1, y, (z0 + z1) / 2))   # 너트 긴 창 (폭 5.6 → 안 돎)
    z = PB + H_NOM
    hw = None
    for y in (-PITCH / 2, PITCH / 2):
        head = _ax(2.75, PAD + 2.0, PAD + 0.2, y, z)
        shank = _ax(1.5, U_IN + PT + 2.4, PAD + 2.0, y, z)
        nut = cq.Workplane("YZ").polygon(6, M3_NUT_AF / 0.8660254 - 0.2).extrude(2.4).rotate((0, 0, 0), (1, 0, 0), 30).translate((X(U_IN + PT + 2.4), y, z))
        s = head.union(shank).union(nut)
        hw = s if hw is None else hw.union(s)
    return dict(key="sd", short="D 긴 구멍 + 볼트", name="D 세로 긴 구멍 + M3 볼트 · 너트", finger=f, pads=_pads(zb, top),
                hw=[("bolt", hw)], z_bot=zb, top=top, lip=True,
                fit=dict(dy=(-SIDE_ROOM, SIDE_ROOM), h=(SLOT_LO, SLOT_HI)), kit="M3 × 8 볼트 2 + M3 너트 2 (기존 작은 나사 대신)",
                bend="바깥 벽 + 쇠 볼트로 조임", tools="드라이버 · 5.5 스패너(또는 손)")


def s_e():
    """E 조임 클램프 — 판 구멍을 안 씀. 판이 바닥에 앉고, 바깥 벽의 M3 무두볼트 2개가 판을 안쪽 벽으로 눌러 조임."""
    f, zb, top = _shoe(POCKET_LOOSE, 0.0)
    ze = PB + E_Z
    for y in (-E_Y, E_Y):
        f = f.union(_ax(E_BOSS_D / 2, U_EDGE + E_BOSS_T, U_EDGE - 0.5, y, ze))            # 바깥 혹
    for y in (-E_Y, E_Y):
        f = f.cut(_ax(M3_CLR / 2, U_EDGE + E_BOSS_T + 1, U_GAP - 1, y, ze))               # 나사 구멍
        f = f.cut(ubox(10.0, 12.6, y - M3_NUT_AF / 2, y + M3_NUT_AF / 2, ze - 3.3, PB + IN_TOP + 1))   # 너트 넣는 홈 (위에서 끼움)
    hw = None
    for y in (-E_Y, E_Y):
        ss = _ax(1.5, U_IN + PT + 6.0, U_IN + PT, y, ze)                                  # M3 × 6 무두볼트
        nut = cq.Workplane("YZ").polygon(6, M3_NUT_AF / 0.8660254 - 0.2).extrude(2.4).rotate((0, 0, 0), (1, 0, 0), 30).translate((X(12.5), y, ze))
        s = ss.union(nut)
        hw = s if hw is None else hw.union(s)
    return dict(key="se", short="E 조임 클램프", name="E 조임 클램프 — 판 구멍을 안 씀", finger=f, pads=_pads(zb, top),
                hw=[("set", hw)], z_bot=zb, top=top, lip=True,
                fit=dict(dy=(None, None), h=(None, None)), kit="M3 × 6 무두볼트 2 + M3 너트 2",
                bend="바깥 벽 + 조임 나사", tools="1.5 육각 렌치")


VARIANTS = (s_a, s_b, s_c, s_d, s_e)


def plate_real():
    """흰 판 (12-12 값: 폭 38.4 · 구멍 사이 28.4 · 구멍 높이 그림값 8.5 · 구멍 Ø3.7)."""
    p = ubox(U_IN, U_IN + PT, -PW_REAL / 2, PW_REAL / 2, PB, PB + g2.PH)
    for y in (-PITCH / 2, PITCH / 2):
        p = p.cut(_ax(PLATE_HOLE / 2, U_IN + PT + 1, U_IN - 1, y, PB + H_NOM))
    return p


def caps():
    out = None
    for y in (-g2.CAP_PITCH / 2, g2.CAP_PITCH / 2):
        c = _ax(4.25, U_IN + PT + 6.0, U_IN + PT, y, PB + g2.CAP_UP)
        out = c if out is None else out.union(c)
    return out


def v3_now():
    """비교용: 지금 v3 긴 버전 (홈 39.9 · 구멍 높이 8.0)."""
    d = g3.n_f()
    return dict(key="v3", short="지금 v3", finger=d["finger"], fit=dict(dy=(-0.45, 0.45), h=(8.0 - 0.45, 8.0 + 0.45)))


def numbers(d):
    f = d["finger"].val()
    bb = f.BoundingBox()
    hang = PB - d["z_bot"]
    worst = g3.GRIP_N * hang
    lever = (IN_TOP if d["lip"] else H_NOM) * 0.8
    est = g3.print_est(f)
    return dict(key=d["key"], size=[round(bb.xlen, 1), round(bb.ylen, 1), round(bb.zlen, 1)], vol=round(f.Volume() / 1000, 2),
                valid=bool(f.isValid()), solids=len(f.Solids()), est_cm3=est, est_g=round(est * 1.23, 1),
                react=round(worst / lever), out_u=round(bb.xmax - bb.xmin + 0.0, 1))


if __name__ == "__main__":
    for fn in VARIANTS:
        d = fn()
        print(d["name"], numbers(d))
