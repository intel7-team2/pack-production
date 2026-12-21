"""그리퍼 손가락 v2 후보 5안 (2026-12-11, 목업 · 확정 전 · 출력 파일 없음)

v1(블록 하나 + 나사 2개)이 "딱 맞는 느낌이 부족하다"는 말에, 흰 판에 끼워 맞는 자리를 가진 형상 5가지를 비교한다.

근거 (날것 자료)
  P1 흰 판 실측(12-11 추가 사진 4장, 캘리퍼 눈금): 두께 약 3.2, 높이 43.8(아래 끝 → 알루미늄 단),
     아래 끝 → 육각 나사 머리 아래 29.85, 폭 약 39.5(12-11 앞 사진과 같음)
  P2 기존 작은 나사 2개: 간격 약 28.4, 판 아래 끝에서 7.4 ~ 8.5 (사진 어림 → 게이지 조각으로 확정할 값)
  P3 알루미늄 조 아랫면(판 안쪽): 판 아래 끝에서 약 23 ~ 25 (앞에서 찍은 사진 어림). 기존 손가락 윗면은 약 19
  G1 그리퍼: TPC 넓게 열리는 평행 그리퍼(이름표 글자 못 읽음). 같은 형식인 SMC MHL2-16D 카탈로그 값 =
     한쪽 45 N(0.5 MPa, 잡는 점 40 mm), 닫힘 폭 68 · 열림 폭 98(조 바깥면), 손가락 부착 M5.
     12-03 기록 "벌림 100 · 닫힘 70"은 이 값과 가까움 → 판 안쪽(= 조 바깥면) 폭일 수 있음. 두 해석 모두 되게 잡는 폭 82.
  R1 ROBOT/r2.py: 뚜껑을 스프링 4개에 대고 끝까지 눌러 앉힌 뒤 놓음 → 손가락이 받는 가장 큰 힘은 누르는 힘
  K1 팩 v7 s2 옆면(모델): 0 ~ 86.81까지 66 × 66 평평, 이음 62.31, 튀어나온 부품 없음, 윗면 모서리 0.6 깎임
좌표: 팩 가운데 (0, 0), 팔레트 윗면 z = 0, 잡는 방향 X. 왼쪽(−X) 손가락을 만들고 오른쪽은 mirror.
u = 팩 옆면에서 바깥으로 잰 거리 (u = −x − 33).
"""
import cadquery as cq

PACK_HALF = 33.0
JOINT = 62.31
PACK_TOP = 86.81

# ── 흰 판 · 그리퍼 ──
PT = 3.2                     # 판 두께 (P1)
PW = 39.5                    # 판 폭
PH = 43.8                    # 판 높이 (아래 끝 → 알루미늄 단)
CAP_FREE = 29.85             # 판 아래 끝 → 육각 나사 머리 아래 (바깥면에서 쓸 수 있는 높이)
CAP_UP = CAP_FREE + 4.25     # 육각 나사 중심 (M5 머리 Ø8.5로 봄)
CAP_PITCH = 30.0             # 사진 어림
JAW_UP = 24.0                # 알루미늄 조 아랫면 (P3 어림)
JAW_T = 18.0                 # 조 두께 (어림)
JAW_W = 43.0
HOLE_PITCH = 28.4            # 작은 나사 간격 (P2)
HOLE_UP = 8.0                # 작은 나사 높이 (7.4 ~ 8.5 가운데)
HOLE_D, HOLE_DEPTH = 2.3, 6.0
GRIP_N = 45.0                # 손가락 하나가 미는 힘 (G1, 0.5 MPa)
IN_RANGE_A = (70.0 - 2 * PT, 100.0 - 2 * PT)   # 12-03 값이 판 바깥 폭일 때 판 안쪽 폭 범위
IN_RANGE_B = (68.0, 98.0)                       # SMC MHL2-16D 값(조 바깥면 = 판 안쪽면)

# ── 손가락 공통 ──
PAD = 1.0                    # 고무 패드
FT = 7.0                     # 판 안쪽면 → 잡는 면
U_IN = PAD + FT              # 8.0  판 안쪽면
U_OUT = U_IN + PT            # 11.2 판 바깥면
SLOT = 3.5                   # 판이 들어가는 홈 폭 (게이지로 3.3 / 3.5 / 3.7 중 확정)
POCKET_W = PW + 0.4          # 판 폭 + 틈
SIDE_T = 2.4                 # 옆 벽
W_WIDE = POCKET_W + 2 * SIDE_T      # 44.7
IN_TOP = 18.5                # 판 안쪽에서 손가락이 올라가는 높이 (기존 손가락 약 19 → 조와 안 닿음)
FOOT = 6.0                   # 홈 바닥 아래 두꺼운 구간
CH = 1.5                     # 아래 안쪽 모서리 깎음
WINDOW_D = 7.0               # 바깥 턱의 나사 창
PB0 = PACK_TOP - 16.5        # 70.31  기본 판 아래 끝 높이 (팩 윗면이 판 아래 끝보다 16.5 위)


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def ubox(u0, u1, y0, y1, z0, z1):
    return box(-PACK_HALF - u1, -PACK_HALF - u0, y0, y1, z0, z1)


def mirror_x(wp):
    return wp.mirror("YZ")


def _lead(f, u_face, z_bot, w):
    """잡는 면 아래 모서리 깎기."""
    xf = -PACK_HALF - u_face
    tri = cq.Workplane("XZ").polyline([(xf + 0.01, z_bot - 0.01), (xf + 0.01, z_bot + CH), (xf - CH, z_bot - 0.01)]).close().extrude(w, both=True)
    return f.cut(tri)


def _pilots(f, pb):
    for y in (-HOLE_PITCH / 2, HOLE_PITCH / 2):
        f = f.cut(cq.Workplane("YZ").circle(HOLE_D / 2).extrude(HOLE_DEPTH).translate((-PACK_HALF - U_IN, y, pb + HOLE_UP)))
    return f


def _windows(f, pb, lip_t):
    for y in (-HOLE_PITCH / 2, HOLE_PITCH / 2):
        f = f.cut(cq.Workplane("YZ").circle(WINDOW_D / 2).extrude(lip_t + 2).translate((-PACK_HALF - U_IN - SLOT - lip_t - 1, y, pb + HOLE_UP)))
    return f


def _relief(f, pb, w):
    """판 아래 안쪽 모서리가 뜨지 않게 홈 바닥 구석을 살짝 파 둠."""
    return f.cut(ubox(U_IN - 0.5, U_IN + 0.6, -w / 2 - 1, w / 2 + 1, pb - 0.6, pb))


def _shoe(f, pb, w, z_bot, lip_h, lip_t, sides):
    """판 아래 끝을 받는 발 + 바깥 턱(+ 옆 벽)."""
    foot_bot = max(z_bot, pb - FOOT)
    f = f.union(ubox(U_IN, U_IN + SLOT + lip_t, -w / 2, w / 2, foot_bot, pb))
    f = f.union(ubox(U_IN + SLOT, U_IN + SLOT + lip_t, -w / 2, w / 2, pb, pb + lip_h))
    if sides:
        for s in (-1, 1):
            y0, y1 = sorted((s * POCKET_W / 2, s * w / 2))
            f = f.union(ubox(U_IN, U_IN + SLOT, y0, y1, pb, pb + lip_h))
    return _windows(f, pb, lip_t)


def v1(pb=PB0):
    """지금 출력 파일이 있는 v1: 블록 하나 + 나사 2개."""
    w, zb = 37.0, pb - 18
    f = ubox(PAD, U_IN, -w / 2, w / 2, zb, pb + 18)
    f = _pilots(_lead(f, PAD, zb, w), pb)
    pads = [ubox(0, PAD, -w / 2 + 1, w / 2 - 1, zb + 2, pb + 17)]
    return dict(key="v1", name="v1 (지금 출력 파일)", pb=pb, w=w, z_bot=zb, top=pb + 18, lip_h=0, lip_t=0, finger=f, pads=pads)


def a1(pb=PB0):
    """1안 자리 파기형: 판이 손가락 뒷면에 2.4 들어앉음 (양옆 레일 + 아래 턱). 바깥 턱 없음."""
    w, zb = W_WIDE, pb - 18
    f = ubox(PAD, U_IN, -w / 2, w / 2, zb, pb + IN_TOP)
    f = f.union(ubox(U_IN, U_OUT, -w / 2, w / 2, pb - FOOT, pb))                       # 발: 윗면이 아래 턱
    for s in (-1, 1):
        y0, y1 = sorted((s * POCKET_W / 2, s * w / 2))
        f = f.union(ubox(U_IN, U_IN + 2.4, y0, y1, pb, pb + IN_TOP))                   # 옆 레일
    f = _pilots(_relief(_lead(f, PAD, zb, w), pb, w), pb)
    pads = [ubox(0, PAD, -w / 2 + 1, w / 2 - 1, zb + 2, pb + IN_TOP - 1.5)]
    return dict(key="a1", name="1안 자리 파기형", pb=pb, w=w, z_bot=zb, top=pb + IN_TOP, lip_h=0, lip_t=0, finger=f, pads=pads)


def a2(pb=PB0):
    """2안 안장형: 판 아래 끝에 U자로 걸터앉음 (바깥 턱 14). 옆 벽 없음, 폭 = 판 폭."""
    w, zb, lip_h, lip_t = PW, pb - 18, 14.0, 3.0
    f = ubox(PAD, U_IN, -w / 2, w / 2, zb, pb + IN_TOP)
    f = _shoe(f, pb, w, zb, lip_h, lip_t, sides=False)
    f = _pilots(_relief(_lead(f, PAD, zb, w), pb, w), pb)
    pads = [ubox(0, PAD, -w / 2 + 1, w / 2 - 1, zb + 2, pb + IN_TOP - 1.5)]
    return dict(key="a2", name="2안 안장형", pb=pb, w=w, z_bot=zb, top=pb + IN_TOP, lip_h=lip_h, lip_t=lip_t, finger=f, pads=pads)


def a3(pb=PB0):
    """3안 신발형: 안쪽 · 바깥 · 양옆 · 아래 다섯 면이 판을 감쌈 (바깥 벽 20)."""
    w, zb, lip_h, lip_t = W_WIDE, pb - 18, 20.0, 2.6
    f = ubox(PAD, U_IN, -w / 2, w / 2, zb, pb + IN_TOP)
    f = _shoe(f, pb, w, zb, lip_h, lip_t, sides=True)
    f = _pilots(_relief(_lead(f, PAD, zb, w), pb, w), pb)
    pads = [ubox(0, PAD, -w / 2 + 1, w / 2 - 1, zb + 2, pb + IN_TOP - 1.5)]
    return dict(key="a3", name="3안 신발형", pb=pb, w=w, z_bot=zb, top=pb + IN_TOP, lip_h=lip_h, lip_t=lip_t, finger=f, pads=pads)


A4_DROP = 14.5      # 4안: 팩 윗면이 판 아래 끝보다 14.5 위 (어깨 턱 두께 3.5를 내려고 2 낮춤)
A4_BODY = 12.0      # 이음 아래로 잡는 본체 높이
A4_STEP = 0.3       # 본체 쪽 면을 이만큼 앞으로
A4_SH = 2.5         # 어깨 턱이 팩 윗면 위로 들어오는 길이


def a4(pb=PACK_TOP - A4_DROP):
    """4안 신발 + 어깨 턱: 팩(뚜껑) 윗면 테두리에 걸치는 턱 + 본체 쪽 0.3 돌출."""
    w, zb, lip_h, lip_t = W_WIDE, JOINT - A4_BODY, 20.0, 2.6
    top = pb + 18.0
    lid_u = PAD + A4_STEP                                                              # 뚜껑 쪽 면 (0.3 뒤)
    f = ubox(lid_u, U_IN, -w / 2, w / 2, zb, top)
    f = f.union(ubox(PAD, lid_u, -w / 2, w / 2, zb, JOINT - 0.6))                       # 본체 쪽 면
    f = f.union(ubox(-A4_SH, lid_u, -w / 2, w / 2, PACK_TOP, top))                      # 어깨 턱
    f = _shoe(f, pb, w, zb, lip_h, lip_t, sides=True)
    f = _pilots(_relief(_lead(f, PAD, zb, w), pb, w), pb)
    pads = [ubox(A4_STEP, lid_u, -w / 2 + 1, w / 2 - 1, JOINT + 0.8, PACK_TOP - 0.8),   # 뚜껑 쪽 (팩을 들 때는 0.3 뜸)
            ubox(0, PAD, -w / 2 + 1, w / 2 - 1, zb + 2, JOINT - 0.8)]                   # 본체 쪽
    return dict(key="a4", name="4안 신발 + 어깨 턱", pb=pb, w=w, z_bot=zb, top=top, lip_h=lip_h, lip_t=lip_t, finger=f, pads=pads)


A5_BAND = 22.0      # 본체를 잡는 띠 높이
A5_GAP = 1.0        # 뚜껑 쪽을 띄우는 양 (패드 면 기준)


def a5(pb=PB0):
    """5안 신발 + 긴 다리: 본체만 깊게 잡고 뚜껑 쪽은 띄움 (팩 운반 전용)."""
    w, lip_h, lip_t = W_WIDE, 24.0, 2.6
    zb = JOINT - 1.0 - A5_BAND
    back_u = PAD + A5_GAP
    f = ubox(back_u, U_IN, -w / 2, w / 2, zb, pb + IN_TOP)
    f = f.union(ubox(PAD, back_u, -w / 2, w / 2, zb, JOINT - 1.0))                      # 본체 잡는 띠
    f = _shoe(f, pb, w, zb, lip_h, lip_t, sides=True)
    f = _pilots(_relief(_lead(f, PAD, zb, w), pb, w), pb)
    pads = [ubox(0, PAD, -w / 2 + 1, w / 2 - 1, zb + 2, JOINT - 1.2)]
    return dict(key="a5", name="5안 신발 + 긴 다리", pb=pb, w=w, z_bot=zb, top=pb + IN_TOP, lip_h=lip_h, lip_t=lip_t, finger=f, pads=pads)


VARIANTS = (v1, a1, a2, a3, a4, a5)


# ── 그리퍼 쪽 (사진 어림 모양) ──
def plate_left(pb=PB0):
    p = ubox(U_IN, U_OUT, -PW / 2, PW / 2, pb, pb + PH)
    for y in (-HOLE_PITCH / 2, HOLE_PITCH / 2):
        p = p.cut(cq.Workplane("YZ").circle(1.6).extrude(PT + 2).translate((-PACK_HALF - U_OUT - 1, y, pb + HOLE_UP)))
    return p


def screws_left(pb=PB0):
    """작은 나사 2개(머리 Ø5 · 길이 8) + 육각 나사 2개(M5 머리 Ø8.5 × 5)."""
    out = None
    for y in (-HOLE_PITCH / 2, HOLE_PITCH / 2):
        head = cq.Workplane("YZ").circle(2.5).extrude(2.0).translate((-PACK_HALF - U_OUT - 2.0, y, pb + HOLE_UP))
        shank = cq.Workplane("YZ").circle(1.3).extrude(8.0).translate((-PACK_HALF - U_OUT, y, pb + HOLE_UP))
        out = head.union(shank) if out is None else out.union(head).union(shank)
    for y in (-CAP_PITCH / 2, CAP_PITCH / 2):
        out = out.union(cq.Workplane("YZ").circle(4.25).extrude(6.0).translate((-PACK_HALF - U_OUT - 6.0, y, pb + CAP_UP)))
    return out


def jaw_left(pb=PB0):
    return ubox(U_IN - JAW_T, U_IN, -JAW_W / 2, JAW_W / 2, pb + JAW_UP, pb + PH + 22)


def body(pb=PB0):
    z0 = pb + PH + 22
    return box(-52, 52, -24, 24, z0, z0 + 30)


def numbers(d):
    """안 하나의 숫자."""
    pb, f = d["pb"], d["finger"].val()
    bb = f.BoundingBox()
    in_w = 2 * (PACK_HALF + U_IN)                                    # 잡았을 때 판 안쪽 폭 82
    hang = pb - d["z_bot"]
    worst = GRIP_N * hang                                            # 힘이 손가락 맨 아래에 몰렸을 때 꺾는 힘 (N·mm)
    lever = d["lip_h"] * 0.8 if d["lip_h"] else HOLE_UP
    return dict(key=d["key"], pb=round(pb, 2), size=[round(bb.xlen, 1), round(bb.ylen, 1), round(bb.zlen, 1)], vol_cm3=round(f.Volume() / 1000, 2),
                valid=bool(f.isValid()), solids=len(f.Solids()), hang=round(hang, 1), body_grip=round(JOINT - d["z_bot"], 1),
                in_w=in_w, out_w=round(in_w + 2 * (PT + (SLOT - PT + d["lip_t"] if d["lip_t"] else 0)), 1),
                open_a=round((IN_RANGE_A[1] - in_w) / 2, 1), close_a=round((in_w - IN_RANGE_A[0]) / 2, 1),
                open_b=round((IN_RANGE_B[1] - in_w) / 2, 1), close_b=round((in_w - IN_RANGE_B[0]) / 2, 1),
                top_to_jaw=round(pb + JAW_UP - max(PACK_TOP, d["top"]), 1), lip_to_cap=round(CAP_FREE - d["lip_h"], 1) if d["lip_h"] else None,
                worst_moment=round(worst), react=round(worst / lever), react_by="바깥 턱" if d["lip_h"] else "나사")


if __name__ == "__main__":
    for fn in VARIANTS:
        print(numbers(fn()))
