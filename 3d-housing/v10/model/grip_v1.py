"""그리퍼 손가락 v1 (2026-12-11, 목업 · 확정 전)

기존 검은 손가락(셀용 블록)과 같은 형식: 흰 판 안쪽에 블록 하나, 판 바깥에서 십자 나사 2개로 박음.
바뀌는 것만: 두께 27 → 7 (팩 66을 잡게), 잡는 면은 평평하게 + 얇은 고무 패드, 판 아래로 18 더 내려와
본체 · 뚜껑 이음을 걸쳐 잡음(뚜껑만 잡으면 스프링 약 22 N ↔ 자석 약 23 N이라 본체가 빠질 수 있음).

근거
  G1 그리퍼 최대 벌림 100 · 닫힘 70 (12-03 사용자) — 흰 판 바깥 폭으로 봄. 판 안쪽 폭이면 여유가 더 큼
  G2 사진 12장(12-11): 흰 판 폭 약 39.5, 기존 손가락 37.2 × 18.1 × 약 27, 나사 간격 28.1 ~ 28.8,
     손가락 구멍 Ø약 2.3, 나사 중심은 판 아래 끝에서 8 ~ 9. 사진 상태(판 바깥 81.2)는 중간 열림
  G3 팩 v7 s2 옆면(모델): 아래판 0 ~ 6, 본체 6 ~ 62.31, 뚜껑 62.31 ~ 82.81, 윗판 ~ 86.81, 66 × 66 · 모서리 R5
  G4 조(알루미늄 블록) 아랫면은 손가락 윗면보다 약 4 ~ 7 위(사진 어림) → 팩 윗면이 그보다 아래여야 함
좌표: 팩 가운데 = (0, 0), 팔레트 윗면 z = 0, 잡는 방향 = X. 기본 자세 = 잡은 상태.
"""
import cadquery as cq

import pack_model as b

# ── 팩 (모델에서 읽은 값) ──
PACK_HALF = 33.0
JOINT = 62.31                 # 본체 ↔ 뚜껑 이음 (옆면)
PACK_TOP = 86.81

# ── 그리퍼 (사진 · 12-03 기록, 어림) ──
OPEN_OUT, CLOSE_OUT = 100.0, 70.0   # 흰 판 바깥 폭
PLATE_T = 3.6                 # 흰 판 두께 (사진 어림: 81.2 − 20 − 2 × 27)
PLATE_W = 39.5
PLATE_H = 48.0                # 판 아래 끝 ~ 조
JAW_GAP = 4.0                 # 손가락 윗면 ~ 조 아랫면 (사진 4 ~ 7 중 작은 쪽)
JAW_IN = 18.0                 # 조가 판에서 안쪽으로 나온 길이 (사진 어림)

# ── 손가락 v1 ──
PAD_T = 1.0                   # 고무 패드 (얇은 제품 가정, 0.5 ~ 2 모두 됨)
FT = 7.0                      # 손가락 두께 (판 → 잡는 면)
FL = 37.0                     # 길이 (기존 37.2)
ON_PLATE = 18.0               # 판에 붙는 높이 (기존 손가락 높이)
HANG = 18.0                   # 판 아래로 내려오는 길이
JOINT_MARK = 10.0             # 손가락 아래 끝 → 이음 표시 (= 본체를 잡는 높이)
HOLE_D, HOLE_DEPTH = 2.3, 6.0 # 나사 밑구멍 (기존 손가락과 같은 지름), 잡는 면까지 1.0 남김
HOLE_PITCH = 28.4             # 28.1 ~ 28.8 가운데
HOLE_UP = 8.5                 # 판 아래 끝 → 나사 중심
CH_BOT, CH_SIDE = 1.5, 1.0    # 아래 안쪽 모서리 · 세로 안쪽 모서리 모따기
MARK_W, MARK_D = 0.6, 0.5     # 이음 표시 홈

# ── 잡은 상태의 위치 ──
FACE_X = PACK_HALF + PAD_T                      # 34.0  손가락 면
PLATE_IN = FACE_X + FT                          # 41.0  판 안쪽 면
PLATE_OUT = PLATE_IN + PLATE_T                  # 44.6
F_BOT = JOINT - JOINT_MARK                      # 52.31 손가락 아래 끝
PLATE_BOT = F_BOT + HANG                        # 70.31 판 아래 끝
F_TOP = PLATE_BOT + ON_PLATE                    # 88.31
JAW_BOT = F_TOP + JAW_GAP
OPEN_DX = OPEN_OUT / 2 - PLATE_OUT              # 열림까지 한쪽 (+ 바깥)
CLOSE_DX = PLATE_OUT - CLOSE_OUT / 2            # 잡은 뒤 더 닫힐 수 있는 한쪽
PHOTO_DX = PLATE_OUT - 81.2 / 2                 # 사진 상태(81.2)까지 한쪽 안쪽


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def mirror_x(wp):
    return wp.mirror("YZ")


def finger_left():
    """왼쪽(−X) 손가락. 오른쪽은 mirror_x."""
    f = box(-PLATE_IN, -FACE_X, -FL / 2, FL / 2, F_BOT, F_TOP)
    f = f.edges("|Y and <Z and >X").chamfer(CH_BOT)                    # 아래 안쪽: 팩이 비껴 있어도 걸리지 않게
    f = f.edges("|Z and >X").chamfer(CH_SIDE)                          # 세로 안쪽 모서리
    for y in (-HOLE_PITCH / 2, HOLE_PITCH / 2):                         # 나사 밑구멍 (판 쪽에서 막힌 구멍)
        f = f.cut(cq.Workplane("YZ").circle(HOLE_D / 2).extrude(HOLE_DEPTH).translate((-PLATE_IN, y, PLATE_BOT + HOLE_UP)))
    for y0, y1 in ((-FL / 2 - 1, -FL / 2 + MARK_D), (FL / 2 - MARK_D, FL / 2 + 1)):   # 이음 표시: 양 끝면에 가로 홈
        f = f.cut(box(-PLATE_IN - 1, -FACE_X + 1, y0, y1, JOINT - MARK_W / 2, JOINT + MARK_W / 2))
    return f


def pad_left():
    return box(-FACE_X, -FACE_X + PAD_T, -FL / 2 + 1, FL / 2 - 1, F_BOT + CH_BOT + 0.5, F_TOP - 1)


def screw_left(y):
    """M2.6 × 8 십자 나사 (머리 Ø5 · 높이 2), 판 바깥에서."""
    head = cq.Workplane("YZ").circle(2.5).extrude(2.0).translate((-PLATE_OUT - 2.0, y, PLATE_BOT + HOLE_UP))
    shank = cq.Workplane("YZ").circle(1.3).extrude(8.0).translate((-PLATE_OUT, y, PLATE_BOT + HOLE_UP))
    return head.union(shank)


def plate_left():
    p = box(-PLATE_OUT, -PLATE_IN, -PLATE_W / 2, PLATE_W / 2, PLATE_BOT, PLATE_BOT + PLATE_H)
    for y in (-HOLE_PITCH / 2, HOLE_PITCH / 2):
        p = p.cut(cq.Workplane("YZ").circle(1.6).extrude(PLATE_T + 2).translate((-PLATE_OUT - 1, y, PLATE_BOT + HOLE_UP)))
    return p


def jaw_left():
    return box(-PLATE_IN, -PLATE_IN + JAW_IN, -10, 10, JAW_BOT, PLATE_BOT + PLATE_H)


def body():
    z0 = PLATE_BOT + PLATE_H
    return box(-50, 50, -16, 16, z0, z0 + 30)


def old_finger_left():
    """기존 셀용 손가락 (사진 어림 모양): 37 × 18 × 27, 안쪽 끝 세로 반원 홈."""
    f = box(-PLATE_IN, -PLATE_IN + 27, -18.6, 18.6, PLATE_BOT, PLATE_BOT + 18.1)
    g = cq.Workplane("XY").circle(3.5).extrude(20).translate((-PLATE_IN + 27, 0, PLATE_BOT - 1))
    return f.cut(g)


def numbers():
    v = finger_left().val()
    return dict(face_x=FACE_X, plate_in=PLATE_IN, plate_out_grip=round(2 * PLATE_OUT, 2),
                open_clear=round(OPEN_DX, 2), close_more=round(CLOSE_DX, 2), photo_dx=round(PHOTO_DX, 2),
                f_bot=round(F_BOT, 2), plate_bot=round(PLATE_BOT, 2), f_top=round(F_TOP, 2), jaw_bot=round(JAW_BOT, 2),
                pack_top=PACK_TOP, top_to_jaw=round(JAW_BOT - PACK_TOP, 2), body_grip=JOINT_MARK, lid_grip=round(PACK_TOP - JOINT, 2),
                vol_cm3=round(v.Volume() / 1000, 2), valid=v.isValid(),
                screw_engage=round(8.0 - PLATE_T, 2), screw_tip_to_face=round(FT - (8.0 - PLATE_T), 2))


if __name__ == "__main__":
    for k, val in numbers().items():
        print(k, val)
