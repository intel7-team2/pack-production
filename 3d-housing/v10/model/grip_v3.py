"""그리퍼 손가락 v3 — 3안 · 4안 사이 길이 + 닫힘 신호 위치에 맞춘 두께 (2026-12-11 저녁)

사용자 결정 (12-11 저녁): "3번과 4번의 중간 정도의 길이" → 판 아래로 내려오는 길이 20 (3안 18 · 4안 22 사이)
사용자 결정 (12-11 밤): "시간이 제일 적게 · 아래쪽까지 잡는다 · 턱은 없애도 됨" → n_f (B 빠른 출력판) 출력

근거 (날것 자료)
  W1 12-11 저녁 사진 3장, 캘리퍼로 흰 판 바깥 폭 (내가 눈금을 읽은 값)
       최대 벌림 105.3 · 완전 닫힘 74.3 (움직이는 길이 31.0) · 닫힘 신호(위 센서 초록불) 83.0
       완전 닫힘 사진에서는 두 센서 모두 불이 꺼져 있음 → 이 센서는 '물체를 잡고 멈췄을 때'만 켜지게 맞춰져 있음
  S1 같은 형식 SMC MHL2 설명서: 물체를 잡은 자리에서 센서를 밀어 불이 켜지는 점보다 0.3 ~ 0.5 더 가서 고정,
       MHL2-16 히스테리시스 0.5. 잡는 자리는 행정 가운데 쪽이 좋다고 적혀 있음
  R1 ROBOT/r2.py pick_lid: 닫고 0.4초 뒤 M240(X10B)이 꺼져 있으면 '뚜껑 파지 실패', 2번 해 보고 에러 1(M308)
       → 뚜껑(66)을 잡았을 때 판 바깥 폭이 신호 자리(83.0)에 와야 함
       → 손가락 한쪽 두께(패드 포함) = (83.0 − 2 × 3.2 − 66) / 2 = 5.3   (지난 5안은 8 → 88.4에서 멈춤, 신호 자리보다 5.4 넓음)
  R2 r2.py: 뚜껑만 집어(매거진) 본체 위로 내리고 끝까지 누름 → 손가락 아래쪽이 본체 옆면을 지나감
       → 지난 4안의 '본체 쪽 0.3 앞으로' 단은 내릴 때 본체 윗모서리에 걸림. 이번에는 없앰(뚜껑 쪽 · 본체 쪽 같은 면)
       → 뚜껑만 잡을 때와 팩을 잡을 때 멈추는 폭이 같아져 신호도 같게 켜짐
좌표: grip_v2와 같음 (팩 가운데 (0, 0), 팔레트 윗면 z = 0, 왼쪽(−X) 손가락, u = 팩 옆면에서 바깥으로 잰 거리).
"""
import cadquery as cq

import grip_v2 as g2

PACK_HALF, JOINT, PACK_TOP = g2.PACK_HALF, g2.JOINT, g2.PACK_TOP
PACK_W = 2 * PACK_HALF
PT, PW, PH = g2.PT, g2.PW, g2.PH
W_OPEN, W_CLOSE, W_SIG = 105.3, 74.3, 83.0       # 흰 판 바깥 폭 (W1)
W_MID = (W_OPEN + W_CLOSE) / 2                    # 행정 가운데 89.8
HYST = 0.5                                        # SMC MHL2-16 센서 히스테리시스 (S1)

T_GRIP = round((W_SIG - 2 * PT - PACK_W) / 2, 2)  # 5.3  판 안쪽면 → 팩 옆면
PAD = 1.0                                         # 고무 패드 (뚜껑 쪽에만)
FT = T_GRIP - PAD                                 # 4.3  판 안쪽면 → 패드 붙는 면
U_IN = T_GRIP
U_OUT = U_IN + PT
SLOT = g2.SLOT                                    # 3.5 (맞춤 조각으로 3.3 / 3.5 / 3.7 중 확정)
POCKET_W = g2.POCKET_W
SIDE_T = g2.SIDE_T
W_WIDE = g2.W_WIDE                                # 44.7
LIP_T, LIP_H = 2.6, 20.0                          # 바깥 벽 두께 · 높이 (3안 · 4안과 같음)
U_EDGE = U_IN + SLOT + LIP_T                      # 11.4  손가락 바깥면
HANG = 20.0                                       # 판 아래로 내려오는 길이 (3안 18 · 4안 22 사이)
IN_TOP = g2.IN_TOP                                # 18.5
CH, CH_OUT = 1.5, 3.0                             # 아래 안쪽 · 바깥 모서리 깎음
WINDOW_D = g2.WINDOW_D
HOLE_PITCH, HOLE_UP, HOLE_D = g2.HOLE_PITCH, g2.HOLE_UP, g2.HOLE_D
HOLE_DEPTH = round(FT - 1.0, 2)                   # 3.3  잡는 면 쪽 1.0 막힘 → 작은 나사는 6 mm (판 3.2 + 2.8)
SH_DROP, SH_IN = 14.5, 2.5                        # 어깨 턱: 팩 윗면이 판 아래 끝보다 14.5 위, 윗면 위로 2.5 들어옴
PB_A = PACK_TOP - SH_DROP                         # 72.31
PB_B = PACK_TOP - 16.5                            # 70.31
GRIP_N = g2.GRIP_N

box, ubox, mirror_x = g2.box, g2.ubox, g2.mirror_x


def _cut_tri(f, pts, w):
    """XZ 평면 삼각형을 Y로 밀어 깎음."""
    return f.cut(cq.Workplane("XZ").polyline(pts).close().extrude(w, both=True))


def _finger(pb, zb, top, shoulder, foot=None, pad_full=False, ch_out=None, lip_h=LIP_H):
    """foot: 판 아래 발 깊이 (None = 손가락 아래 끝까지 통째로). pad_full: 패드를 아래 끝까지 (출력 면은 전부 u = 1)."""
    w = W_WIDE
    xi, xo = -PACK_HALF, -PACK_HALF - U_EDGE                                        # 잡는 면 쪽 · 바깥면 x
    if pad_full:
        f = ubox(PAD, U_IN, -w / 2, w / 2, zb, top)                                  # 잡는 면 전체가 고무 패드 자리 (u = 1)
        xi = -PACK_HALF - PAD
    else:
        f = ubox(0, U_IN, -w / 2, w / 2, zb, JOINT - 0.3)                            # 본체 쪽: 출력 면이 바로 잡는 면 (u = 0)
        f = f.union(ubox(PAD, U_IN, -w / 2, w / 2, JOINT - 0.3, top))                # 뚜껑 쪽: 고무 패드 자리 (u = 1)
    fb = zb if foot is None else max(zb, pb - foot)
    f = f.union(ubox(U_IN, U_EDGE, -w / 2, w / 2, fb, pb))                           # 발 (판 아래 끝을 받음)
    f = f.union(ubox(U_IN + SLOT, U_EDGE, -w / 2, w / 2, pb, pb + lip_h))             # 바깥 벽
    for s in (-1, 1):                                                                # 옆 벽
        y0, y1 = sorted((s * POCKET_W / 2, s * w / 2))
        f = f.union(ubox(U_IN, U_IN + SLOT, y0, y1, pb, pb + lip_h))
    if shoulder:
        f = f.union(ubox(-SH_IN, U_IN, -w / 2, w / 2, PACK_TOP, top))                # 어깨 턱 (뚜껑 윗면 테두리에 얹힘)
    e = 0.01
    f = _cut_tri(f, [(xi + e, zb - e), (xi + e, zb + CH), (xi - CH, zb - e)], w)      # 아래 안쪽 깎음 (본체로 들어가는 입구)
    c = CH_OUT if ch_out is None else ch_out
    f = _cut_tri(f, [(xo - e, fb - e), (xo - e, fb + c), (xo + c, fb - e)], w)       # 발 아래 바깥 깎음
    f = f.cut(ubox(U_IN - 0.5, U_IN + 0.6, -w / 2 - 1, w / 2 + 1, pb - 0.6, pb))      # 판 아래 안쪽 모서리 비킴
    for y in (-HOLE_PITCH / 2, HOLE_PITCH / 2):
        f = f.cut(cq.Workplane("YZ").circle(HOLE_D / 2).extrude(HOLE_DEPTH).translate((-PACK_HALF - U_IN, y, pb + HOLE_UP)))
        f = f.cut(cq.Workplane("YZ").circle(WINDOW_D / 2).extrude(LIP_T + 2).translate((xo - 1, y, pb + HOLE_UP)))
    return f


def n_a(pb=PB_A):
    """새 안 A: 신발 + 어깨 턱, 길이 20, 두께 5.3 (같은 면)."""
    zb, top = pb - HANG, pb + 18.0
    pads = [ubox(0, PAD, -W_WIDE / 2 + 1, W_WIDE / 2 - 1, JOINT + 0.8, PACK_TOP - 0.8)]
    return dict(key="na", name="새 안 A — 신발 + 어깨 턱", pb=pb, w=W_WIDE, z_bot=zb, top=top, lip_h=LIP_H, lip_t=LIP_T,
                finger=_finger(pb, zb, top, True), pads=pads)


def n_b(pb=PB_B):
    """새 안 B: 신발만 (어깨 턱 없음), 길이 20, 두께 5.3."""
    zb, top = pb - HANG, pb + IN_TOP
    pads = [ubox(0, PAD, -W_WIDE / 2 + 1, W_WIDE / 2 - 1, JOINT + 0.8, top - 1.5)]
    return dict(key="nb", name="새 안 B — 신발 (어깨 턱 없음)", pb=pb, w=W_WIDE, z_bot=zb, top=top, lip_h=LIP_H, lip_t=LIP_T,
                finger=_finger(pb, zb, top, False), pads=pads)


FOOT_F = 6.0        # 빠른 출력판: 판 아래 발은 6만 (3안과 같음), 그 아래는 잡는 벽만


def n_f(pb=PB_B):
    """B 빠른 출력판 (12-11 밤 사용자: 시간 제일 적게 · 아래쪽까지 잡음 · 어깨 턱 없음).
    B에서 판 아래를 통째로 채운 것을 발 6으로 줄이고, 고무 패드를 아래 끝까지 이어 붙임.
    바깥 벽 · 옆 벽 높이를 안쪽 벽과 같은 18.5로 (재료 · 시간 줄임).
    출력 자세: 끝면(y = −22.35)이 베드 → 옆모습(단면)이 층마다 그대로 쌓여 받침 없음, 길이 방향이 층 안이라 굽힘에 강함."""
    zb, top = pb - HANG, pb + IN_TOP
    pads = [ubox(0, PAD, -W_WIDE / 2 + 1, W_WIDE / 2 - 1, zb + CH, top - 1.5)]
    return dict(key="nf", name="B 빠른 출력판 — 신발, 패드 아래 끝까지", pb=pb, w=W_WIDE, z_bot=zb, top=top, lip_h=IN_TOP, lip_t=LIP_T,
                finger=_finger(pb, zb, top, False, foot=FOOT_F, pad_full=True, ch_out=1.5, lip_h=IN_TOP), pads=pads)


VARIANTS = (n_b, n_f)        # 그림 · 목업: B 앞 판과 출력판 비교 (A는 12-11 밤 뺌)

# ── 짧은 버전 (12-12 사용자: "지금 손가락은 긴 버전, 뚜껑 잡는 짧은 버전도 하나") ──
#   뚜껑(+ 윗판)만 잡음. 판 위치 · 두께 · 홈 · 나사 자리 · 바깥 벽은 n_f(긴 버전)와 같고, 판 아래만 짧음.
#   아래 끝 = 뚜껑 바깥 벽 아래 끝(JOINT 62.31)보다 2 위 → 판 아래 6 = 긴 버전의 발 높이와 같음
#     · 뚜껑을 본체 위로 내려 끝까지 눌러도 손가락이 본체 윗모서리에 안 닿음(티칭 어긋남 2까지)
#     · 뚜껑을 바닥에 놓으면 안쪽 턱(58.31)이 바닥에 닿아, 손가락 아래 끝은 바닥에서 6 위
#   잡는 높이: 손가락 아래 끝 64.31 ~ 팩 윗면 86.81 = 22.5 (뚜껑 · 윗판 24.5 중)
LID_CLEAR = 2.0
HANG_S = round(PB_B - (JOINT + LID_CLEAR), 2)     # 6.0


def n_s(pb=PB_B):
    """짧은 버전: 뚜껑만 잡음. 판 아래 6(발 높이)까지만, 그 아래 잡는 벽을 없앰."""
    zb, top = pb - HANG_S, pb + IN_TOP
    pads = [ubox(0, PAD, -W_WIDE / 2 + 1, W_WIDE / 2 - 1, zb + CH, top - 1.5)]
    return dict(key="ns", name="짧은 버전 — 뚜껑만", pb=pb, w=W_WIDE, z_bot=zb, top=top, lip_h=IN_TOP, lip_t=LIP_T,
                finger=_finger(pb, zb, top, False, foot=None, pad_full=True, ch_out=1.5, lip_h=IN_TOP), pads=pads)


def print_est(shape, t_shell=1.4, infill=0.25):
    """출력량 어림 (cm³): 겉 1.4 두께 + 속 25%. v1(9.23 cm³ 블록)에 넣으면 6.2 cm³ = 7.6 g으로 슬라이서 값과 맞음."""
    a, vol = shape.Area(), shape.Volume()
    sh = min(vol, a * t_shell)
    return round((sh + infill * (vol - sh)) / 1000, 2)


# ── 그리퍼 쪽 (사진 어림 모양, 판 위치만 새 두께로) ──
def plate_left(pb=PB_A):
    p = ubox(U_IN, U_OUT, -PW / 2, PW / 2, pb, pb + PH)
    for y in (-HOLE_PITCH / 2, HOLE_PITCH / 2):
        p = p.cut(cq.Workplane("YZ").circle(1.6).extrude(PT + 2).translate((-PACK_HALF - U_OUT - 1, y, pb + HOLE_UP)))
    return p


def screws_left(pb=PB_A):
    """작은 나사 2개(머리 Ø5 · 길이 6) + 육각 나사 2개(M5 머리 Ø8.5)."""
    out = None
    for y in (-HOLE_PITCH / 2, HOLE_PITCH / 2):
        head = cq.Workplane("YZ").circle(2.5).extrude(2.0).translate((-PACK_HALF - U_OUT - 2.0, y, pb + HOLE_UP))
        shank = cq.Workplane("YZ").circle(1.3).extrude(6.0).translate((-PACK_HALF - U_OUT, y, pb + HOLE_UP))
        out = head.union(shank) if out is None else out.union(head).union(shank)
    for y in (-g2.CAP_PITCH / 2, g2.CAP_PITCH / 2):
        out = out.union(cq.Workplane("YZ").circle(4.25).extrude(6.0).translate((-PACK_HALF - U_OUT - 6.0, y, pb + g2.CAP_UP)))
    return out


def jaw_left(pb=PB_A):
    return ubox(U_IN - g2.JAW_T, U_IN, -g2.JAW_W / 2, g2.JAW_W / 2, pb + g2.JAW_UP, pb + PH + 22)


def body(pb=PB_A):
    z0 = pb + PH + 22
    return box(-52, 52, -24, 24, z0, z0 + 30)


def widths():
    """흰 판 바깥 폭 기준 숫자."""
    old = PACK_W + 2 * g2.U_IN + 2 * PT                                   # 지난 5안 두께(8)로 잡았을 때 88.4
    return dict(open=W_OPEN, close=W_CLOSE, sig=W_SIG, mid=round(W_MID, 2), old_grip=round(old, 2), old_off=round(old - W_SIG, 2),
                t_grip=T_GRIP, grip=round(PACK_W + 2 * T_GRIP + 2 * PT, 2),
                open_gap=round((W_OPEN - 2 * PT - PACK_W) / 2 - T_GRIP, 2),        # 다 열었을 때 손가락 ↔ 팩 한쪽
                close_more=round((W_SIG - W_CLOSE) / 2, 2),                        # 잡은 뒤 더 닫힐 수 있는 길이 한쪽
                ext_open=round(W_OPEN + 2 * (U_EDGE - U_OUT), 1),                  # 다 열었을 때 손가락 바깥끼리
                ext_grip=round(W_SIG + 2 * (U_EDGE - U_OUT), 1))


def numbers(d):
    pb, f = d["pb"], d["finger"].val()
    bb = f.BoundingBox()
    hang = pb - d["z_bot"]
    worst = GRIP_N * hang
    return dict(key=d["key"], pb=round(pb, 2), size=[round(bb.xlen, 1), round(bb.ylen, 1), round(bb.zlen, 1)],
                vol_cm3=round(f.Volume() / 1000, 2), valid=bool(f.isValid()), solids=len(f.Solids()),
                hang=round(hang, 1), body_grip=round(JOINT - d["z_bot"], 1), below_lid=round(JOINT - d["z_bot"], 1),
                top_to_jaw=round(pb + g2.JAW_UP - max(PACK_TOP, d["top"]), 1), lip_to_cap=round(g2.CAP_FREE - d["lip_h"], 2),
                worst_moment=round(worst), react=round(worst / (d["lip_h"] * 0.8)), est=print_est(f), est_fast=print_est(f, 1.05, 0.15))


if __name__ == "__main__":
    print(widths())
    for fn in VARIANTS:
        print(numbers(fn()))
