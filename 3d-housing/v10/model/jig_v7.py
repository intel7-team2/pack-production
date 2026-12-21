"""받침틀 v7 (2026-12-11) — 처음 드린 받침틀(pack_model.make_guide)에서 바꾼 것만.

사용자 결정 (2026-12-11, 현장 사진 · 실물 받침틀을 보고):
  ③ 귀 바깥: 알루미늄 팔레트 바깥선에 맞춘다 (모서리 곡선 포함).
  ② 귀와 벽이 만나는 안쪽 직각: 깨질 수 있으니 둥글게 붙인다.
  틈: 맞고 잘 들어가지만 뺄 때 받침틀이 같이 들릴 것 같아 '아주 살짝' 여유를 준다. (한쪽 0.4 → 0.6)
  ① 안쪽 구멍(부싱)은 쓰지 않으니 그대로 덮는다. ④ 팩 자리 모서리는 팩 모양에 맞춘 그대로.
12-11 밤 사용자: "이전 버전 오프셋도 쓸만한 것 같아, 안 걸리네. 형상은 유지하고 그 사이즈로 가자"
  + "이전 버전 지그 오프셋, 그러니까 안쪽 부분 다듬는 것. 모양은 이번에 수정한 게 맞아"
  → 지그 오프셋 = 팩 자리(안쪽)가 팩보다 큰 양. 처음 받침틀과 같은 한쪽 0.4로 (팩 자리 66.8, v7 첫 출력 67.2).
    모양(귀 = 팔레트 곡선 · 가장자리 0.3 안쪽, 이음 R4, 둥근 깔때기, 꺾임 R2)은 v7 그대로.
그대로: 높이 8, 벽 6, 45° 입구 5, M4 구멍(Ø5.2) · 윗면 너트 자리.
추가 (같은 날, 사용자 "안 걸리게 라운딩"): 45° 입구를 팩 자리 모서리를 따라 둥근 깔때기로(처음은 네모 깔때기라
  모서리에 골과 작은 턱이 생김), 곧은 벽 → 45° 꺾이는 곳 R2.
"""
import math

import cadquery as cq

import pack_model as b

CLR = b.GUIDE_CLR                 # 지그 오프셋(팩 자리 − 팩, 전체) 0.8 = 한쪽 0.4. 처음 0.8 → v7 첫 출력 1.2 → 12-11 밤 처음 값으로
CLR_V7_FIRST = 1.2                # PRINT_jig_v7_1211 첫 출력 파일(이전_틈0.6)의 값, 기록용
IN = b.BODY + CLR                 # 팩 자리 한 변 66.8 (첫 출력 67.2)
IN_R = b.EDGE_R + CLR / 2         # 팩 자리 모서리 (팩 R5 + 틈)
WALL = b.GUIDE_WALL               # 6
OUT = IN + 2 * WALL               # 벽 바깥 한 변 79.2 (모서리는 귀가 덮음)
H = b.GUIDE_H                     # 8
STRAIGHT = b.GUIDE_STRAIGHT       # 곧은 구간 3
LEAD = H - STRAIGHT               # 45° 입구 5
INSET = 0.3                       # 팔레트 가장자리에서 안쪽으로 (출력 오차로 밖으로 나오지 않게)
EDGE = b.JIG / 2 - INSET          # 귀 바깥 끝 48.7
CORNER_R = b.JIG_R - INSET        # 귀 바깥 모서리 7.7 = 팔레트 모서리(R8, 사진 눈대중)와 같은 중심
EAR_IN = b.JIG_OUTER - b.GUIDE_EAR / 2   # 귀 안쪽 끝 31.0 (처음과 같음)
EAR_SIDE_R = 2.0                  # 귀 옆 모서리
JOIN_R = 4.0                      # 귀 ↔ 벽 이음 둥글기
LEAD_FILLET = 2.0                 # 곧은 벽 → 45° 꺾이는 곳 둥글기 (12-11 사용자 '안 걸리게')
LEAD_TOP = LEAD + 0.2             # 45° 입구 위 끝 (윗면보다 0.2 위까지 잘라 냄, 처음과 같음)


def _join_fill(xa, xb, ya, yb, cx, cy):
    """안쪽 직각을 메우는 조각: 사각 조각 − 원 (반지름 JOIN_R)."""
    blk = (cq.Workplane("XY").box(abs(xb - xa), abs(yb - ya), H, centered=False)
           .translate((min(xa, xb), min(ya, yb), 0)))
    return blk.cut(cq.Workplane("XY").circle(JOIN_R).extrude(H + 2).translate((cx, cy, -1)))


def offset_at(z):
    """팩 자리 경계가 바깥으로 물러난 양 d(z): 곧은 벽 0 → R 둥글기 → 45° (d = z − STRAIGHT)."""
    rf = LEAD_FILLET
    zc = STRAIGHT - rf * (math.sqrt(2) - 1)            # 둥글기 중심 높이 = 곧은 벽이 끝나는 높이
    z45 = zc + rf / math.sqrt(2)                        # 45° 면이 시작하는 높이
    if z <= zc:
        return 0.0
    if z < z45:
        return rf - math.sqrt(max(rf * rf - (z - zc) ** 2, 0.0))
    return z - STRAIGHT


def _rrect(side, r, z):
    w = cq.Workplane("XY").rect(side, side).val()
    return w.fillet2D(r, w.Vertices()).translate(cq.Vector(0, 0, z))


def pocket_cut():
    """팩 자리(곧은 벽) + 입구. 각 높이의 단면 = 팩 자리 둥근 네모를 d(z)만큼 바깥으로 민 것 → 모서리도 둥근 깔때기."""
    rf = LEAD_FILLET
    zc = STRAIGHT - rf * (math.sqrt(2) - 1)
    z45 = zc + rf / math.sqrt(2)
    zs = [zc + (z45 - zc) * k / 8 for k in range(9)] + [STRAIGHT + 1.5, STRAIGHT + 3.0, STRAIGHT + LEAD_TOP]
    wires = [_rrect(IN + 2 * offset_at(z), IN_R + offset_at(z), z) for z in zs]
    funnel = cq.Workplane("XY").add(cq.Solid.makeLoft(wires, True))
    return b.rbox(IN, IN, zc + 1.01, IN_R, 0, 0, -1).union(funnel, clean=False)


def make_guide_v7():
    half, r = OUT / 2, JOIN_R
    g = cq.Workplane("XY").rect(OUT, OUT).extrude(H)
    clip = b.rbox(2 * EDGE, 2 * EDGE, H, CORNER_R)                       # 팔레트 바깥선 (0.3 안쪽)
    s = EDGE - EAR_IN
    for sx in (-1, 1):
        for sy in (-1, 1):
            c = EAR_IN + s / 2
            ear = (cq.Workplane("XY").box(s, s, H, centered=(True, True, False)).edges("|Z").fillet(EAR_SIDE_R)
                   .translate((sx * c, sy * c, 0)))
            g = g.union(ear.intersect(clip))
            # 이음 두 곳: 귀 옆면(x = ±31) ↔ 벽 바깥면(y = ±39.6), 귀 옆면(y = ±31) ↔ 벽 바깥면(x = ±39.6)
            g = g.union(_join_fill(sx * EAR_IN, sx * (EAR_IN - r), sy * half, sy * (half + r), sx * (EAR_IN - r), sy * (half + r)))
            g = g.union(_join_fill(sx * half, sx * (half + r), sy * EAR_IN, sy * (EAR_IN - r), sx * (half + r), sy * (EAR_IN - r)))
    for x, y in b.JIG_OUTERS:                                            # M4 구멍 + 윗면 너트 자리 (처음과 같음)
        g = g.cut(b.cyl(5.2, H + 2, x, y, -1))
        g = g.cut(b.hexcut(b.NUT4_AF + 0.6, b.GUIDE_NUT_DEPTH + 0.1, x, y, H - b.GUIDE_NUT_DEPTH))
    # 팩이 앉는 자리 + 둥근 45° 입구는 맨 끝에 (깔때기 면이 정리(clean) 단계에서 OCC 오류를 내서 정리하지 않음)
    return g.cut(pocket_cut(), clean=False)


def numbers():
    """비교용 숫자 (처음 · v7)."""
    old, new = b.make_guide().val(), make_guide_v7().val()
    ob, nb = old.BoundingBox(), new.BoundingBox()
    rim = lambda inn, out: round(out / 2 - (inn / 2 + LEAD), 2)
    return {
        "gap": (round(b.GUIDE_CLR / 2, 2), round(CLR / 2, 2)),
        "in": (round(b.GUIDE_IN, 2), round(IN, 2)),
        "in_r": (round(b.EDGE_R + b.GUIDE_CLR / 2, 2), round(IN_R, 2)),
        "span": (round(ob.xlen, 2), round(nb.xlen, 2)),
        "edge_gap": (round(b.JIG / 2 - ob.xmax, 2), round(b.JIG / 2 - nb.xmax, 2)),
        "rim": (rim(b.GUIDE_IN, b.GUIDE_IN + 2 * b.GUIDE_WALL), rim(IN, OUT)),
        "vol": (round(old.Volume() / 1000, 2), round(new.Volume() / 1000, 2)),
        "valid": (old.isValid(), new.isValid()),
        "straight": (b.GUIDE_STRAIGHT, round(STRAIGHT - LEAD_FILLET * (math.sqrt(2) - 1), 2)),
        "ledge": (round(b.GUIDE_CLR / 2 * 0 + (b.EDGE_R + b.GUIDE_CLR / 2) * (math.sqrt(2) - 1), 2), 0.0),
    }


if __name__ == "__main__":
    print(numbers())
