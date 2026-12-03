"""
배터리 팩 4S 하우징 v10 — 접점판을 층 사이에 끼우고, 바닥 구멍으로 바로 측정 (2026-12-03, 디자인 확정 전 목업)

원칙
  팩의 겉은 평면 상자 (다섯 부품이 같은 폭). 겉에 홈 · 단 · 테두리를 두지 않는다.
  위치를 잡고 오차를 받아 주는 구조는 팩이 아니라 설비(지그 받침틀, 측정 안착대) 쪽에 둔다.
  접점은 넓은 판(접점판)에 얹어 층 사이에 끼워 고정한다. 홈이나 트임으로 끼우지 않는다.
  기능마다 근거 조건을 build_viewer.py 의 표(trace)에 적는다. 근거가 없으면 넣지 않는다.

팩 (위 → 아래)
  ① 위 접점판   : 뚜껑의 윗면. 아랫면에 접점 짝 자리 2개 (D–A, B–C)
  ② 뚜껑 몸통   : 셀 구멍이 위까지 뚫려 있고 맨 위에 얇은 턱 → 위 접점판에 놓인 접점을 눌러 준다
  ③ 본체        : 셀 통 4개, 입구 깔때기
  ④ 아래 접점판 : 접점 4개가 판 전체로 받쳐 놓이고, 탭은 슬롯으로 꺾어 내린다
  ⑤ 바닥 접시   : 바닥과 둘레 벽만 있는 배선 공간. 바닥에 측정 구멍 2개 (D · C 아래 접점 뒷면이 보인다)
  ①② 는 밑에서 나사 4개로, ③④⑤ 는 밑에서 나사 4개로 함께 조인다.

컨베이어 위:  지그 = 알루미늄 판(가공 없음) + 받침틀(출력). 팩은 받침틀 안에 올려만 둔다.
측정:        R3가 팩만 들어 안착대에 내려놓는다. 안착대의 스프링 접점(남는 Keystone 5201)이 바닥 구멍으로 올라와
             D 아래 접점(P+)과 C 아래 접점(P−)의 뒷면에 바로 닿는다. 패드 · 전선 · 저항이 없다.

셀 배치 (위에서 본 모습, +Y가 위)          직렬 연결 (양 끝이 모두 아래쪽으로 온다)
    A(+위)  B(−위)                          P+ = D 바닥 → D 위 ─(뚜껑)─ A 위 → A 바닥
    D(−위)  C(+위)                          ─(아래)─ B 바닥 → B 위 ─(뚜껑)─ C 위 → C 바닥 = P−
측정 구멍: P+ = D 자리 (−13, −13), P− = C 자리 (13, −13)
뚜껑을 180° 돌려 덮어도 회로가 같다. 90° 돌리면 A · B 두 셀이 위아래로 이어져 단락되므로 자석 극을 대각선끼리 같게 둔다.

★ 표시는 실물 확인이 필요한 가정값.
"""
import math
import cadquery as cq

VERSION = "v10.1"

# ───────── 셀 (UBILIFE BJY18650-1500mAh) ─────────
CELL_D = 18.6          # ★ 셀 최대 지름 (실측 전)
CELL_D_NOM = 18.4
CELL_L = 67.5          # ★ + 볼록 포함 길이 (사진 눈금 67~67.5)
CELL_NUB_D, CELL_NUB_H = 7.0, 0.8   # ★ + 볼록 (그림용)
HOLE_D = 19.8          # 본체 셀 구멍
FUN_R, FUN_Z = 2.8, 5.6        # 본체 입구 깔때기 (입구 Ø25.4)
LID_HOLE_D = 20.6
LID_FUN_R, LID_FUN_Z = 2.5, 5.0

# ───────── 배치 · 외곽 ─────────
PITCH = 26.0
BODY = 66.0            # 팩 한 변 = 그리퍼가 잡는 폭
EDGE_R = 5.0
FOOT_CHAMFER = 0.6     # 팩 맨 밑 · 맨 위 바깥 모서리만 (부품 사이 이음매에는 두지 않는다)

# ───────── Keystone 접점 ─────────
CT_W, CT_H, CT_T = 11.2, 12.0, 0.51
CT_TOTAL = 18.3
TAB_W = 3.0
TAB_END = CT_TOTAL - CT_H / 2          # 접점 중심 → 탭 끝 12.3
TAB_HOLE = TAB_END - 1.5               # 접점 중심 → 탭 끝 구멍(Ø1.52) 10.8
SPRING_FREE = 10.5
SPRING_R0 = 4.6        # ★ 스프링 밑 반지름 (도면 추정)
SPRING_WORK = 7.5      # ★ 뚜껑을 닫았을 때 스프링 길이 (3.0 눌림)
BUTTON_H = 1.4
SQ = 12.4              # 접점 자리 한 변
SQ_DEPTH = 1.0         # 아래 접점판의 접점 자리 깊이
SQ_DEPTH_TOP = 0.6     # 위 접점판의 접점 자리 깊이 (셀 어깨가 뚜껑 턱에 닿지 않게 얕게)

# ───────── 접점판 ─────────
TAB_BEND = CT_H / 2                    # 접점 중심 → 탭이 꺾이는 곳 6.0
TAB_DROP = CT_TOTAL - CT_H             # 꺾인 탭 길이 6.3
TAB_SLOT_L, TAB_SLOT_W = 1.6, 3.8      # 아래 접점판: 탭을 내리는 슬롯 (탭 방향 · 폭)
PAIR_CH_W = 4.0                        # 위 접점판: 탭이 눕는 자리 폭
JUMP_X, JUMP_Y, JUMP_D = 6.0, 8.0, 2.2 # 위 접점판: 잇는 선 자리 (짝 가운데)
LEDGE_T, LEDGE_D = 1.2, 10.4           # 뚜껑 몸통 맨 위 턱: 두께 · 구멍 지름 (접점을 눌러 준다)
DECK_PROBE_D = 8.0                     # 아래 접점판: D · C 접점 아래 구멍 (스프링이 지나감)
DISH_PROBE = 14.4                      # 바닥 접시: 측정 구멍 (네모, 스프링 접점 판이 들어옴)

# ───────── 높이 ─────────
DISH_H = 7.5           # 바닥 접시 높이 (바닥 2 + 빈 공간)
DECK_T = 3.0           # 아래 접점판 두께
PLATE_T = DISH_H + DECK_T   # 본체 밑면 높이
LID_CAP = 20.5         # 뚜껑 몸통 높이 = 셀 윗부분을 덮는 깊이
TOP_T = 4.0            # 위 접점판 두께

# ───────── 자석 · 나사 ─────────
MAG_D, MAG_H = 8.0, 3.0
MAG_CLR = 0.2
MAG_SEAT = MAG_H + 0.05
MAG_POS = 26.5
SCREW_PILOT = 2.5
SCREW_DEPTH = 8.0
SCREW_CLEAR = 3.4
SCREW_HEAD = 6.4
SCREW_SINK = 5.5       # 바닥 나사 머리를 묻는 깊이 (M3×10이 본체에 5.0 물림)
BASE_SCREW = 26.0      # 바닥 접시 · 아래 접점판 · 본체를 함께 조이는 나사 위치 (±)
LID_SCREW_L = 10.0     # 뚜껑 몸통 ↔ 위 접점판 나사 길이
LID_SCREW_ENGAGE = 3.0 # 위 접점판에 물리는 길이
LID_SCREW_CB = 6.6     # 뚜껑 몸통 밑면에서 들어가는 머리 구멍
LID_HEAD_H = 2.5

# ───────── 바닥 접시 ─────────
BASE_X, BASE_Y, BASE_R = BODY, BODY, EDGE_R   # 본체와 같은 폭
BASE_WALL, BASE_FLOOR = 2.4, 2.0       # 둘레 벽 · 바닥 두께 (안은 비워 둔다)

# ───────── 지그: 기존 알루미늄 판 (12-03 사진으로 읽은 값, 가공하지 않음) ─────────
JIG, JIG_T, JIG_R = 98.0, 5.0, 8.0     # ★ 모서리 R은 눈대중
JIG_HOLE, JIG_CSK = 4.5, 8.5           # ★ 접시 자리가 밑으로 가게 놓는다
JIG_OUTER = 39.5
JIG_INNER_X, JIG_INNER_Y = 34.7, 29.5  # ★ 사진으로 읽은 값 (쓰지 않음)
NUT4_AF, NUT4_H = 7.0, 3.2

# ───────── 지그 받침틀 (출력, 알루미늄 판 위에 나사나 양면테이프로) ─────────
GUIDE_CLR = 0.8        # 팩과 받침틀 사이 틈 (전체)
GUIDE_WALL = 6.0       # 벽 두께
GUIDE_H = 8.0          # 높이
GUIDE_STRAIGHT = 3.0   # 곧은 구간
GUIDE_LEAD = GUIDE_H - GUIDE_STRAIGHT  # 위쪽 45° 구간 = 받아 주는 범위 (한쪽)
GUIDE_EAR = 17.0       # 모서리 귀 한 변 (바깥 구멍에 나사)
GUIDE_NUT_DEPTH = 3.5

# ───────── 측정 안착대 (한 덩어리) ─────────
NEST_CLR = 0.8         # 팩과 벽 사이 틈 (전체)
NEST_WALL = 8.6        # 벽 두께
NEST_T = 20.0          # 팩이 앉는 면 아래 두께
NEST_FLOOR = 3.0       # 바닥 판 두께
NEST_LEDGE = 3.4       # 팩 밑면 가장자리가 걸치는 턱 폭
WIN_W, WIN_H = 14.0, 10.0   # 전선이 나가는 창 (네 면)
NEST_STRAIGHT = 7.0    # 벽의 곧은 구간 (여기까지 내려오면 가운데가 맞음)
NEST_TAPER_H, NEST_TAPER = 6.0, 3.46   # 30° 구간: 높이, 벌어지는 양
NEST_CHAMFER = 3.0     # 맨 위 45° 구간
NEST_LEAD = NEST_TAPER + NEST_CHAMFER  # 받아 주는 범위 (한쪽)
NEST_WALL_H = NEST_STRAIGHT + NEST_TAPER_H + NEST_CHAMFER
# 측정 받침: 남는 Keystone 5201 스프링 접점을 위에 얹는 작은 기둥. 열린 칸 바닥에 테이프나 글루건으로 붙인다.
POST_W = 10.0          # 기둥 윗면 한 변 (접점 판 12 × 11.2보다 작게)
POST_FOOT, POST_FOOT_T = 18.0, 2.0
PROBE_PRESS = 2.0      # ★ 팩을 올렸을 때 스프링이 눌리는 길이 (받침 밑에 얇은 판을 끼워 조절)
# 안착대 B: 판스프링 클립(7 × 20, 주문품)을 얇은 날개에 끼워, 혀가 팩 안 D · C의 꺾인 탭을 옆에서 누른다.
LEAF_W, LEAF_T = 7.0, 0.3           # ★ 클립 폭 · 두께 (사진으로 어림)
LEAF_PLATE_L, LEAF_TAIL_L, LEAF_TAIL_W = 11.0, 6.0, 1.5   # ★ 판 길이 · 꼬리 길이 · 꼬리 폭
LEAF_GAP = 1.0         # ★ 클립 판과 탭 사이 (혀가 이만큼 눌린 상태. 혀 자유 높이 약 1.6으로 어림)
LEAF_TOP = 6.0         # 날개 윗면 높이 (팩 밑면 = 0, 아래 접점판 밑면 7.5보다 낮게)
FIN_T, FIN_W = 2.5, 8.0              # 날개 두께 · 폭
LEAF_COL_D = 10.0      # 날개 아래 기둥 깊이 (탭 반대쪽으로)
# ───────── 파생 ─────────
h = PITCH / 2
SLOTS = {"A": (-h, h), "B": (h, h), "C": (h, -h), "D": (-h, -h)}
UP_PLUS = {"A": True, "B": False, "C": True, "D": False}
BOT_TAB = {"A": 0, "B": 180, "C": -90, "D": 90}       # 아래 접점 탭 방향 (꺾기 전)
LID_TAB = {"A": -90, "B": -90, "C": 90, "D": 90}      # 위 접점 탭 방향 (짝끼리 마주 봄)
CORNERS = [(sx * MAG_POS, sy * MAG_POS) for sx in (-1, 1) for sy in (-1, 1)]
MAGS = CORNERS                                        # 자석 4쌍 (모서리)
LID_SCREWS = [(0, MAG_POS), (0, -MAG_POS), (MAG_POS, 0), (-MAG_POS, 0)]   # 뚜껑 몸통 ↔ 위 접점판 나사 (변 가운데)
BASE_SCREWS = [(sx * BASE_SCREW, sy * BASE_SCREW) for sx in (-1, 1) for sy in (-1, 1)]
PROBES = {"P+": SLOTS["D"], "P-": SLOTS["C"]}           # 측정 구멍 = D · C 아래 접점 자리
JIG_INNER = [(sx * JIG_INNER_X, sy * JIG_INNER_Y) for sx in (-1, 1) for sy in (-1, 1)]
JIG_OUTERS = [(sx * JIG_OUTER, sy * JIG_OUTER) for sx in (-1, 1) for sy in (-1, 1)]


def tab_hole(slot, tabs):
    """눕힌 탭 끝 구멍의 (x, y)."""
    x, y = SLOTS[slot]
    a = math.radians(tabs[slot])
    return (x + TAB_HOLE * math.cos(a), y + TAB_HOLE * math.sin(a))


FACE_BOT = PLATE_T - SQ_DEPTH + CT_T                  # 아래 접점 면
CELL_SPAN = CELL_L + BUTTON_H - CT_T + SPRING_WORK
FACE_TOP = FACE_BOT + CELL_SPAN                       # 위 접점 면
Z_TP = FACE_TOP + CT_T - SQ_DEPTH_TOP                 # 위 접점판 밑면 = 뚜껑 몸통 윗면
Z_LID = Z_TP - LID_CAP                                # 뚜껑 몸통 밑면 = 본체 윗면
BODY_H = Z_LID - PLATE_T
LID_H = LID_CAP + TOP_T
TOTAL_H = Z_LID + LID_H
Z_LID_TAB = Z_TP + SQ_DEPTH_TOP                       # 위 접점 판 뒷면
Z_BEND = PLATE_T - SQ_DEPTH                           # 아래 접점 판 밑면 = 탭이 꺾이는 높이
Z_TABHOLE = Z_BEND - (TAB_HOLE - TAB_BEND)            # 꺾인 탭 끝 구멍 높이
CONTACT_BACK_Z = Z_BEND                               # 측정 구멍 안 접점 뒷면 높이 (팩 밑면 = 0)
PROBE_FACE_Z = CONTACT_BACK_Z - (SPRING_FREE - PROBE_PRESS)   # 안착대 스프링 접점 판 윗면
POST_TOP = PROBE_FACE_Z - CT_T                        # 측정 받침 윗면
GUIDE_IN = BODY + GUIDE_CLR
NEST_INX, NEST_INY = BASE_X + NEST_CLR, BASE_Y + NEST_CLR
NEST_OUTX, NEST_OUTY = NEST_INX + 2 * NEST_WALL, NEST_INY + 2 * NEST_WALL
BAY = NEST_INX - 2 * NEST_LEDGE                       # 안착대 안 빈 칸 한 변
BAY_D = NEST_T - NEST_FLOOR                           # 빈 칸 깊이
Z_NEST0 = -NEST_T                                     # 안착대 밑면 (팩 밑면 = 0)


# ═════════════════════ 기본 도형 ═════════════════════
def block(sx, sy, sz, x=0, y=0, z0=0):
    return cq.Workplane("XY").box(sx, sy, sz, centered=(True, True, False)).translate((x, y, z0))


def rbox(sx, sy, sz, r, x=0, y=0, z0=0):
    return cq.Workplane("XY").box(sx, sy, sz, centered=(True, True, False)) \
        .edges("|Z").fillet(r).translate((x, y, z0))


def cyl(d, hgt, x=0, y=0, z0=0):
    return cq.Workplane("XY").workplane(offset=z0).center(x, y).circle(d / 2).extrude(hgt)


def cone(r0, r1, hgt, x, y, z0):
    return cq.Workplane("XY").add(cq.Solid.makeCone(r0, r1, hgt, cq.Vector(x, y, z0), cq.Vector(0, 0, 1)))


def hexcut(af, hgt, x, y, z0):
    return cq.Workplane("XY").workplane(offset=z0).center(x, y).polygon(6, af / math.cos(math.pi / 6)).extrude(hgt)


def chan(p1, p2, w, z0, hgt):
    """두 점을 잇는 끝이 둥근 통로."""
    (x1, y1), (x2, y2) = p1, p2
    length = math.hypot(x2 - x1, y2 - y1)
    ang = math.degrees(math.atan2(y2 - y1, x2 - x1))
    return cq.Workplane("XY").workplane(offset=z0).center((x1 + x2) / 2, (y1 + y2) / 2) \
        .slot2D(length + w, w, ang).extrude(hgt)


def funnel(d, fr, fz, x, y, face_z, direction):
    """구멍 입구 깔때기. direction -1: face_z 면에서 아래로 좁아짐, +1: 위로 좁아짐."""
    e = 0.2
    k = fr / fz
    if direction < 0:
        return cone(d / 2, d / 2 + fr + e * k, fz + e, x, y, face_z - fz)
    return cone(d / 2 + fr + e * k, d / 2, fz + e, x, y, face_z - e)


def hexnut(af, hgt, hole):
    return cq.Workplane("XY").polygon(6, af / math.cos(math.pi / 6)).extrude(hgt).cut(cyl(hole, hgt + 1, 0, 0, -0.5))


def union_all(shapes):
    r = None
    for s in shapes:
        r = s if r is None else r.union(s)
    return r


def magnet_seats(face_z, direction):
    out = []
    for x, y in MAGS:
        if direction < 0:
            out.append(cyl(MAG_D + MAG_CLR, MAG_SEAT + 0.1, x, y, face_z - MAG_SEAT))
            out.append(cyl(SCREW_PILOT, SCREW_DEPTH, x, y, face_z - MAG_SEAT - SCREW_DEPTH + 0.1))
        else:
            out.append(cyl(MAG_D + MAG_CLR, MAG_SEAT + 0.1, x, y, face_z - 0.1))
            out.append(cyl(SCREW_PILOT, SCREW_DEPTH, x, y, face_z + MAG_SEAT - 0.1))
    return union_all(out)


def csk_from_below(x, y, thick):
    return union_all([
        cyl(SCREW_CLEAR, thick + 1, x, y, -0.5),
        cyl(SCREW_HEAD + 0.2, SCREW_SINK + 0.1, x, y, -0.1),
        cone(SCREW_HEAD / 2, SCREW_CLEAR / 2, (SCREW_HEAD - SCREW_CLEAR) / 2, x, y, SCREW_SINK)])


# ═════════════════════ ③ 본체 ═════════════════════
def make_body():
    b = rbox(BODY, BODY, BODY_H, EDGE_R)
    for x, y in SLOTS.values():
        b = b.cut(cyl(HOLE_D, BODY_H + 2, x, y, -1))
        b = b.cut(funnel(HOLE_D, FUN_R, FUN_Z, x, y, BODY_H, -1))
        b = b.cut(funnel(HOLE_D, 0.5, 0.5, x, y, 0, +1))
    b = b.cut(magnet_seats(BODY_H, -1))
    b = b.cut(union_all(cyl(SCREW_PILOT, SCREW_DEPTH + 0.1, x, y, -0.1) for x, y in BASE_SCREWS))
    return b


# ═════════════════════ ② 뚜껑 몸통 ═════════════════════
def make_lid():
    """본체와 같은 폭. 셀 구멍이 위까지 뚫려 있고 맨 위에 얇은 턱이 있다. 밑면(본체와 맞닿는 면)이 z = 0."""
    l = rbox(BODY, BODY, LID_CAP, EDGE_R)
    for x, y in SLOTS.values():
        l = l.cut(cyl(LID_HOLE_D, LID_CAP - LEDGE_T + 1, x, y, -1))
        l = l.cut(funnel(LID_HOLE_D, LID_FUN_R, LID_FUN_Z, x, y, 0, +1))
        l = l.cut(cyl(LEDGE_D, LEDGE_T + 2, x, y, LID_CAP - LEDGE_T - 1))       # 턱 구멍 (스프링 · 버튼이 지나감)
    l = l.cut(magnet_seats(0, +1))
    zh = LID_CAP - (LID_SCREW_L - LID_SCREW_ENGAGE)                         # 나사 머리 윗면 높이
    for x, y in LID_SCREWS:                                                 # 밑에서 넣는 나사 (머리는 안에 묻힘)
        l = l.cut(cyl(LID_SCREW_CB, zh + 0.1, x, y, -0.1))
        l = l.cut(cyl(SCREW_CLEAR, LID_CAP + 1, x, y, -0.5))
    return l


# ═════════════════════ ① 위 접점판 ═════════════════════
def make_topplate():
    """뚜껑의 윗면. 아랫면에 접점 짝 자리 2개 (접점 두 개 + 눕힌 탭 + 잇는 선). 밑면이 z = 0."""
    t = rbox(BODY, BODY, TOP_T, EDGE_R).faces(">Z").edges().chamfer(FOOT_CHAMFER)
    c = []
    for x, y in SLOTS.values():
        c.append(block(SQ, SQ, SQ_DEPTH_TOP + 0.1, x, y, -0.1))
    for sx in (-1, 1):
        x = sx * h
        c.append(block(PAIR_CH_W, 2 * h, SQ_DEPTH_TOP + 0.1, x, 0, -0.1))   # 탭이 눕는 자리
        c.append(block(JUMP_X, JUMP_Y, JUMP_D + 0.1, x, 0, -0.1))            # 잇는 선 자리
    for x, y in LID_SCREWS:
        c.append(cyl(SCREW_PILOT, LID_SCREW_ENGAGE + 0.5, x, y, -0.1))
    return t.cut(union_all(c))


# ═════════════════════ ④ 아래 접점판 ═════════════════════
def make_deck():
    """접점 4개가 얹히는 평평한 판. 탭은 슬롯으로 꺾어 내린다. 밑면이 z = 0."""
    d = rbox(BASE_X, BASE_Y, DECK_T, BASE_R)
    c = []
    for s, (x, y) in SLOTS.items():
        c.append(block(SQ, SQ, SQ_DEPTH + 0.1, x, y, DECK_T - SQ_DEPTH))
        a = math.radians(BOT_TAB[s])
        dx, dy = round(math.cos(a)), round(math.sin(a))
        r = TAB_BEND + TAB_SLOT_L / 2 - 0.2
        sx_, sy_ = (TAB_SLOT_L, TAB_SLOT_W) if dx else (TAB_SLOT_W, TAB_SLOT_L)
        c.append(block(sx_, sy_, DECK_T + 1, x + dx * r, y + dy * r, -0.5))
    for x, y in PROBES.values():                                           # D · C 접점 아래 구멍
        c.append(cyl(DECK_PROBE_D, DECK_T + 1, x, y, -0.5))
    for x, y in BASE_SCREWS:
        c.append(cyl(SCREW_CLEAR, DECK_T + 1, x, y, -0.5))
    return d.cut(union_all(c))


# ═════════════════════ ⑤ 바닥 접시 ═════════════════════
def make_dish():
    """바닥과 둘레 벽만 두고 안은 비운다. 나사 자리 4개와 측정 구멍 2개. 밑면이 z = 0."""
    b = rbox(BASE_X, BASE_Y, DISH_H, BASE_R).faces("<Z").edges().chamfer(FOOT_CHAMFER)
    inner = BASE_X - 2 * BASE_WALL
    b = b.cut(rbox(inner, inner, DISH_H, BASE_R - BASE_WALL, 0, 0, BASE_FLOOR))
    hh = DISH_H - BASE_FLOOR
    add = []
    c0 = BASE_SCREW - 4.5                                                  # 나사 자리 (모서리를 채움)
    for sx in (-1, 1):
        for sy in (-1, 1):
            w = inner / 2 - c0 + 0.1
            add.append(block(w, w, hh, sx * (c0 + w / 2), sy * (c0 + w / 2), BASE_FLOOR))
    b = b.union(union_all(add)).intersect(rbox(BASE_X, BASE_Y, DISH_H, BASE_R))
    c = [rbox(DISH_PROBE, DISH_PROBE, BASE_FLOOR + 1, 2.0, x, y, -0.5) for x, y in PROBES.values()]
    for x, y in BASE_SCREWS:
        c.append(csk_from_below(x, y, DISH_H))
    return b.cut(union_all(c))


# ═════════════════════ 지그 (기존 알루미늄 판, 가공 없음) ═════════════════════
def make_jig():
    j = rbox(JIG, JIG, JIG_T, JIG_R, 0, 0, -JIG_T)
    c = []
    for x, y in JIG_OUTERS + JIG_INNER:
        c.append(cyl(JIG_HOLE, JIG_T + 2, x, y, -JIG_T - 1))
        c.append(cone(JIG_CSK / 2 + 0.2, JIG_HOLE / 2, (JIG_CSK - JIG_HOLE) / 2 + 0.2, x, y, -JIG_T - 0.2))
    return j.cut(union_all(c))


def make_guide():
    """지그 받침틀: 팩 둘레를 두르는 낮은 벽 + 모서리 귀 4개. 알루미늄 판 윗면이 z = 0.
    벽 안쪽 위는 45°로 벌어져 팩을 대충 내려놓아도 제자리로 들어간다."""
    out = GUIDE_IN + 2 * GUIDE_WALL
    g = rbox(out, out, GUIDE_H, EDGE_R + GUIDE_WALL, 0, 0, 0)
    for x, y in JIG_OUTERS:                                            # 귀: 기존 바깥 구멍 자리
        g = g.union(rbox(GUIDE_EAR, GUIDE_EAR, GUIDE_H, 4.0, x, y, 0))
    g = g.cut(rbox(GUIDE_IN, GUIDE_IN, GUIDE_H + 2, EDGE_R + GUIDE_CLR / 2, 0, 0, -1))     # 팩이 앉는 자리
    w = GUIDE_IN + 2 * GUIDE_LEAD
    g = g.cut(cq.Workplane("XY").workplane(offset=GUIDE_STRAIGHT).rect(GUIDE_IN, GUIDE_IN)
              .workplane(offset=GUIDE_LEAD + 0.2).rect(w + 0.4, w + 0.4).loft(combine=True))  # 45° 입구
    for x, y in JIG_OUTERS:                                            # M4 구멍 + 윗면 너트 자리
        g = g.cut(cyl(5.2, GUIDE_H + 2, x, y, -1))
        g = g.cut(hexcut(NUT4_AF + 0.6, GUIDE_NUT_DEPTH + 0.1, x, y, GUIDE_H - GUIDE_NUT_DEPTH))
    return g


# ═════════════════════ 측정 안착대 (한 덩어리) ═════════════════════
EAR_X, EAR_Y = NEST_OUTX / 2 + 6.5, 26.0


def make_nest():
    """사방 벽(곧은 구간 → 30° → 45°) + 팩 가장자리가 걸치는 턱 + 그 아래 열린 칸.
    열린 칸에는 측정 받침 2개를 붙여 두고, 전선은 네 면의 창 어디로든 내보낸다. 팩 밑면 = z 0."""
    n = rbox(NEST_OUTX, NEST_OUTY, NEST_T + NEST_WALL_H, 12.0, 0, 0, Z_NEST0)
    n = n.cut(rbox(NEST_INX, NEST_INY, NEST_WALL_H + 1, BASE_R + NEST_CLR / 2, 0, 0, 0))          # 팩이 앉는 자리
    z1 = NEST_STRAIGHT
    t1, t2 = 2 * NEST_TAPER, 2 * (NEST_TAPER + NEST_CHAMFER)
    n = n.cut(cq.Workplane("XY").workplane(offset=z1).rect(NEST_INX, NEST_INY)
              .workplane(offset=NEST_TAPER_H).rect(NEST_INX + t1, NEST_INY + t1).loft(combine=True))      # 30° 구간
    n = n.cut(cq.Workplane("XY").workplane(offset=z1 + NEST_TAPER_H - 0.01).rect(NEST_INX + t1, NEST_INY + t1)
              .workplane(offset=NEST_CHAMFER + 0.2).rect(NEST_INX + t2 + 0.4, NEST_INY + t2 + 0.4).loft(combine=True))  # 45° 구간
    n = n.cut(rbox(BAY, BAY, BAY_D + 0.1, 5.0, 0, 0, -BAY_D))                                     # 열린 칸
    n = n.cut(block(WIN_W, NEST_OUTY + 2, WIN_H, 0, 0, -BAY_D))                                   # 전선 창 (앞 · 뒤)
    n = n.cut(block(NEST_OUTX + 2, WIN_W, WIN_H, 0, 0, -BAY_D))                                   # 전선 창 (좌 · 우)
    for sx in (-1, 1):
        for sy in (-1, 1):
            n = n.union(rbox(15.0, 22.0, 6.0, 3.0, sx * EAR_X, sy * EAR_Y, Z_NEST0))            # 고정 귀 (긴 구멍)
            n = n.cut(chan((sx * EAR_X - 1.5, sy * EAR_Y), (sx * EAR_X + 1.5, sy * EAR_Y), 5.5, Z_NEST0 - 1, 8))
    return n


def make_post():
    """측정 받침: 발 + 네모 기둥. 윗면에 5201 접점을 얹고(순간접착제), 탭은 옆으로 꺾어 내린다. 원점 기준."""
    p = rbox(POST_FOOT, POST_FOOT, POST_FOOT_T, 3.0, 0, 0, -BAY_D)
    return p.union(rbox(POST_W, POST_W, POST_TOP + BAY_D, 1.5, 0, 0, -BAY_D))


def yblock(x, y0, y1, w, z0, z1):
    """y0 ~ y1 사이, 가운데 x, 폭 w, 높이 z0 ~ z1 인 상자."""
    return block(w, abs(y1 - y0), z1 - z0, x, (y0 + y1) / 2, z0)


def leaf_layout(slot):
    """판스프링 클립 자리. 반환: (x, 탭 안쪽 면 y, 탭을 향하는 방향 d, 클립 판 바깥 면 y)."""
    x, y = SLOTS[slot]
    d = round(math.sin(math.radians(BOT_TAB[slot])))       # 탭이 접점 중심에서 뻗은 방향 (y)
    y_tab = y + d * TAB_BEND                                 # 탭의 안쪽 면 (접점 중심 쪽)
    return x, y_tab, d, y_tab - d * LEAF_GAP


def make_leaf_block(slot):
    """안착대 B 받침: 발 + 기둥 + 얇은 날개. 날개는 팩 바닥 구멍으로 올라가 꺾인 탭 옆에 선다."""
    x, y_tab, d, y_p = leaf_layout(slot)
    yf0, yf1 = y_p - d * LEAF_T, y_p - d * (LEAF_T + FIN_T)                # 날개 (클립 판 뒤)
    yc1 = y_p - d * (LEAF_T + LEAF_COL_D)                                    # 기둥 (탭 반대쪽으로)
    z_col = LEAF_TOP - LEAF_PLATE_L
    foot_y = (yf0 + yc1) / 2
    b = rbox(POST_FOOT, POST_FOOT, POST_FOOT_T, 3.0, x, foot_y, -BAY_D)
    b = b.union(yblock(x, yf0, yc1, FIN_W, -BAY_D, z_col))
    return b.union(yblock(x, yf0, yf1, FIN_W, z_col - 0.01, LEAF_TOP))


def make_leaf_clip(slot):
    """판스프링 클립 (참고 형상): 날개 위를 감싸는 말림 + 판 + 혀 + 꼬리."""
    x, y_tab, d, y_p = leaf_layout(slot)
    y0 = y_p - d * LEAF_T
    plate = yblock(x, y_p, y0, LEAF_W, LEAF_TOP - LEAF_PLATE_L, LEAF_TOP)
    tail = yblock(x, y_p, y0, LEAF_TAIL_W, LEAF_TOP - LEAF_PLATE_L - LEAF_TAIL_L, LEAF_TOP - LEAF_PLATE_L + 0.01)
    ro = (2 * LEAF_T + FIN_T) / 2                                          # 말림: 클립 판 바깥 면 ~ 뒷날개 바깥 면
    yc = y_p - d * ro
    curl = cq.Workplane("YZ").workplane(offset=x - LEAF_W / 2).center(yc, LEAF_TOP).circle(ro).circle(ro - LEAF_T).extrude(LEAF_W)
    curl = curl.intersect(block(LEAF_W + 1, 2 * ro + 2, ro + 1, x, yc, LEAF_TOP))
    flap = yblock(x, y_p - d * (LEAF_T + FIN_T), y_p - d * (2 * LEAF_T + FIN_T), LEAF_W, LEAF_TOP - 2.0, LEAF_TOP + 0.01)
    za, zm, zb = LEAF_TOP - 4.5, LEAF_TOP - 1.2, LEAF_TOP - 0.3            # 혀: 아래 · 꼭대기 · 위
    tongue = cq.Workplane("YZ").workplane(offset=x - 1.5).polyline(
        [(y_p, za), (y_tab, zm), (y_p, zb)]).close().extrude(3.0)
    return union_all([plate, tail, curl, flap, tongue])


# ═════════════════════ 시험 조각 ═════════════════════
def make_coupon():
    """왼쪽 고리: 셀 구멍 + 깔때기 (높이 10). 오른쪽 판(두께 = 아래 접점판): 자석 자리, 접점 자리 + 탭 슬롯 + 접점 아래 구멍."""
    t, ring_h = DECK_T + 3.0, 10.0
    b = cyl(31.0, ring_h, -19, 0).union(rbox(44, 26, t, 3.0, 16, 0))
    b = b.cut(cyl(HOLE_D, ring_h + 2, -19, 0, -1)).cut(funnel(HOLE_D, FUN_R, FUN_Z, -19, 0, ring_h, -1))
    b = b.cut(funnel(HOLE_D, 0.5, 0.5, -19, 0, 0, +1))
    b = b.cut(cyl(MAG_D + MAG_CLR, MAG_SEAT + 0.1, 3, 0, t - MAG_SEAT)).cut(cyl(SCREW_PILOT, t + 2, 3, 0, -1))
    b = b.cut(block(SQ, SQ, SQ_DEPTH + 0.1, 22, 0, t - SQ_DEPTH))
    b = b.cut(block(TAB_SLOT_L, TAB_SLOT_W, t + 1, 22 + TAB_BEND + TAB_SLOT_L / 2 - 0.2, 0, -0.5))
    b = b.cut(cyl(DECK_PROBE_D, t + 1, 22, 0, -0.5))
    return b


# ═════════════════════ 구매 부품 (배치 · 간섭 확인용 참고 형상) ═════════════════════
def contact(spring, bent=False, spring_len=SPRING_WORK):
    """판 밑면 z = 0, 셀 쪽이 +z, 탭은 +x. bent: 탭을 판 가장자리에서 90° 꺾어 아래로."""
    p = block(CT_H, CT_W, CT_T)
    if bent:
        tab = cq.Workplane("XY").box(CT_T, TAB_W, TAB_DROP + CT_T, centered=(False, True, False)) \
            .translate((CT_H / 2, 0, -TAB_DROP))
        hole = cq.Workplane("YZ").workplane(offset=CT_H / 2 - 0.5).center(0, -(TAB_HOLE - TAB_BEND)).circle(0.76).extrude(2)
        p = p.union(tab.cut(hole))
    else:
        p = p.union(cq.Workplane("XY").box(CT_TOTAL - CT_H, TAB_W, CT_T, centered=(False, True, False))
                    .translate((CT_H / 2, 0, 0)))
    if spring:
        tip = cq.Solid.makeCone(SPRING_R0, 2.6, spring_len, cq.Vector(0, 0, CT_T), cq.Vector(0, 0, 1))
    else:
        tip = cq.Solid.makeCylinder(3.0, BUTTON_H - CT_T, cq.Vector(0, 0, CT_T), cq.Vector(0, 0, 1))
    return p.union(cq.Workplane("XY").add(tip))


def cell():
    body = cq.Workplane("XY").circle(CELL_D_NOM / 2).extrude(CELL_L - CELL_NUB_H).edges().chamfer(0.5)
    return body.union(cyl(CELL_NUB_D, CELL_NUB_H, 0, 0, CELL_L - CELL_NUB_H))


def magnet():
    return cyl(MAG_D, MAG_H).cut(cyl(3.0, MAG_H + 1, 0, 0, -0.5))


def m3_csk():
    return cone(3.0, 1.5, 1.5, 0, 0, 0).union(cyl(3.0, 8.5, 0, 0, 1.5))


def m3_pan():
    """M3 × 10 둥근머리: 머리 밑면이 z = 0 (머리는 아래), 나사부는 위로."""
    return cyl(5.5, LID_HEAD_H, 0, 0, -LID_HEAD_H).union(cyl(3.0, LID_SCREW_L))


def m4_csk():
    """M4 × 12 접시머리: 머리 윗면 z = 0, 나사부는 위로 (지그 밑에서 끼운다)."""
    return cone(4.2, 2.0, 2.2, 0, 0, 0).union(cyl(4.0, 12.0 - 2.2, 0, 0, 2.2))


# ───────── 전선 · 납땜 (목업에서 배선 방법을 보여 주기 위한 형상) ─────────
def seg(p1, p2, d):
    v1, v2 = cq.Vector(*p1), cq.Vector(*p2)
    dv = v2 - v1
    return cq.Workplane("XY").add(cq.Solid.makeCylinder(d / 2, dv.Length, v1, dv))


def ball(pt, r):
    return cq.Workplane("XY").sphere(r).translate(pt)


def tube(pts, d):
    parts = [seg(a, b, d) for a, b in zip(pts, pts[1:])] + [ball(q, d / 2) for q in pts[1:-1]]
    return union_all(parts)


def staple(h1, h2, z, leg=0.4):
    """두 탭 구멍을 잇는 ㄷ자 선 Ø0.8 + 납땜 2곳 (탭 뒷면 쪽). z = 탭 뒷면, leg = 구멍으로 들어가는 길이 (끝은 잘라 냄)."""
    (x1, y1), (x2, y2) = h1, h2
    zb = z + 0.4
    return union_all([seg((x1, y1, zb), (x2, y2, zb), 0.8), seg((x1, y1, zb), (x1, y1, z - leg), 0.8),
                      seg((x2, y2, zb), (x2, y2, z - leg), 0.8), ball((x1, y1, zb), 0.4), ball((x2, y2, zb), 0.4),
                      ball((x1, y1, z + 0.45), 0.7), ball((x2, y2, z + 0.45), 0.7)])


def bent_hole(slot):
    """꺾어 내린 탭 끝 구멍의 (x, y, z)."""
    x, y = SLOTS[slot]
    a = math.radians(BOT_TAB[slot])
    r = TAB_BEND + CT_T / 2
    return (x + r * round(math.cos(a)), y + r * round(math.sin(a)), Z_TABHOLE)


GREEN, RED, WHITE = (0.22, 0.62, 0.34), (0.86, 0.22, 0.20), (0.93, 0.93, 0.90)


def wire_parts():
    """(이름, 형상, 그룹, 색, 분해 키) 목록. 주문한 22AWG 3색(적 · 백 · 녹) 기준."""
    ha, hb = bent_hole("A"), bent_hole("B")
    out = []
    ab = tube([ha, (ha[0] + 1.8, ha[1], 3.6), (hb[0] - 1.8, hb[1], 3.6), hb], 1.4)
    out.append(("w_ab", union_all([ab, ball(ha, 1.0), ball(hb, 1.0)]), "w_base", GREEN, "w_bot"))
    out.append(("w_da", staple(tab_hole("D", LID_TAB), tab_hole("A", LID_TAB), Z_LID_TAB), "w_lid", GREEN, "w_top"))
    out.append(("w_bc", staple(tab_hole("B", LID_TAB), tab_hole("C", LID_TAB), Z_LID_TAB), "w_lid", GREEN, "w_top"))
    zh = POST_TOP - (TAB_HOLE - TAB_BEND)                               # 받침 접점의 꺾인 탭 구멍 높이
    zb, ye = -BAY_D + POST_FOOT_T + 1.0, -NEST_OUTY / 2 - 14.0           # 칸 바닥을 따라 앞쪽 창으로 (다른 창으로 내도 됨)
    for name, (x, y), col, xo in (("w_st_red", PROBES["P+"], RED, -3.5), ("w_st_wht", PROBES["P-"], WHITE, 3.5)):
        yt = y - (TAB_BEND + CT_T / 2)
        w = tube([(x, yt, zh), (x, yt - 2.0, zh - 3.0), (x, yt - 3.0, zb), (xo, -27.0, zb), (xo, ye, zb)], 1.6)
        out.append((name, union_all([w, ball((x, yt, zh), 1.0)]), "w_st", col, "w_st"))
    zt = LEAF_TOP - LEAF_PLATE_L - LEAF_TAIL_L + 0.6                     # 클립 꼬리 끝
    for name, slot, col, xo in (("w_lf_red", "D", RED, -3.5), ("w_lf_wht", "C", WHITE, 3.5)):
        x, y_tab, d, y_p = leaf_layout(slot)
        yt, yo = y_p + d * 0.6, y_p + d * 1.8                           # 꼬리 바깥 면에 납땜 → 기둥 반대쪽으로 비켜서 내려감
        xs = x + (FIN_W / 2 + 3.0) * (1 if x < 0 else -1)
        w = tube([(x, yt, zt), (x, yo, zt - 1.0), (x, yo, zb), (xs, yo, zb), (xo, -27.0, zb), (xo, ye, zb)], 1.6)
        out.append((name, union_all([w, ball((x, yt, zt), 0.8)]), "w_leaf", col, "w_st"))
    return out


def loc(x=0, y=0, z=0, rx=0, rz=0):
    l = cq.Location(cq.Vector(x, y, z))
    if rz:
        l = l * cq.Location(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), rz)
    if rx:
        l = l * cq.Location(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), rx)
    return l


# 그룹: (표시 이름, 색, 껍데기 여부(투시 때 반투명), 종류)
PLATE_COLOR = (0.35, 0.64, 0.66)
GROUPS = {
    "topplate": ("① 위 접점판", PLATE_COLOR, True, "출력"),
    "lid": ("② 뚜껑 몸통", (0.62, 0.72, 0.84), True, "출력"),
    "body": ("③ 본체", (0.87, 0.83, 0.75), True, "출력"),
    "deck": ("④ 아래 접점판", PLATE_COLOR, True, "출력"),
    "base": ("⑤ 바닥 접시", (0.42, 0.47, 0.53), True, "출력"),
    "cells": ("18650 셀", (0.82, 0.27, 0.23), False, "구매"),
    "ct_top": ("위 접점 (짝 2개)", (0.80, 0.80, 0.76), False, "구매"),
    "ct_bot": ("아래 접점 (탭을 꺾음)", (0.80, 0.80, 0.76), False, "구매"),
    "w_lid": ("뚜껑 배선", GREEN, False, "직접 납땜"),
    "w_base": ("아래 배선 (A–B)", GREEN, False, "직접 납땜"),
    "magnets": ("자석 Ø8×3 (빨강 N · 파랑 S)", (0.80, 0.36, 0.36), False, "구매"),
    "screws": ("고정 나사 (M3)", (0.30, 0.32, 0.35), False, "구매"),
    "jig": ("지그: 알루미늄 판 (가공 없음)", (0.78, 0.80, 0.83), True, "기존"),
    "guide": ("지그 받침틀", (0.93, 0.62, 0.25), False, "출력"),
    "jigpins": ("받침틀 고정 나사 (M4 + 너트)", (0.45, 0.47, 0.50), False, "구매"),
    "nest": ("측정 안착대 (한 덩어리)", (0.30, 0.52, 0.44), True, "출력"),
    "posts": ("안착대 A: 측정 받침 2개", (0.25, 0.42, 0.62), False, "출력"),
    "pins": ("안착대 A: 남는 5201 2개", (0.90, 0.75, 0.25), False, "보유"),
    "leafblocks": ("안착대 B: 날개 받침 2개", (0.25, 0.42, 0.62), False, "출력"),
    "leafclips": ("안착대 B: 판스프링 클립 2개", (0.90, 0.75, 0.25), False, "보유"),
    "w_st": ("안착대 A 배선", RED, False, "직접 납땜"),
    "w_leaf": ("안착대 B 배선", RED, False, "직접 납땜"),
}
DEFAULT_OFF = ()
SCENE = {"jig": "jig", "guide": "jig", "jigpins": "jig", "nest": ["nest", "leaf"], "posts": "nest", "pins": "nest", "w_st": "nest",
         "leafblocks": "leaf", "leafclips": "leaf", "w_leaf": "leaf"}   # 그룹이 보이는 장면 (안착대 A = nest, B = leaf)   # 그룹이 속한 장면
EXPLODE = {
    "topplate": 178, "ct_top": 162, "w_top": 162, "lid": 134, "lidscrew": 112, "mag_lid": 120, "cell": 92,
    "mag_body": 66, "body": 50, "ct_bot": 30, "w_bot": 30, "deck": 30, "base": 0,
    "m3": -26, "nut4": -30, "guide": -44, "jig": -62, "m4": -78,
    "pin": -26, "post": -40, "nest": -70, "w_st": -40,
}
# 전기가 흐르는 묶음 (서로 닿으면 안 되는 것끼리 거리 검사에 쓴다)
NETS = {
    "P+ 쪽 (D 아래 접점)": ["ct_bot_D"],
    "A–B (아래)": ["ct_bot_A", "ct_bot_B", "w_ab"],
    "P− 쪽 (C 아래 접점)": ["ct_bot_C"],
    "D–A (뚜껑)": ["ct_top_D", "ct_top_A", "w_da"],
    "B–C (뚜껑)": ["ct_top_B", "ct_top_C", "w_bc"],
}
FLOATING = {
    "바닥 고정 나사 M3": ["m3_"], "뚜껑 나사 M3": ["m3lid_"], "받침틀 나사 M4 · 너트": ["m4_", "nut4_"],
    "지그 (알루미늄)": ["jig"], "자석": ["mag_"],
}


def placements(station=True):
    """부품 배치 목록. 각 항목: name, key, shape, pos, rx, rz, group, color, ex(분해 거리), kind, sc(장면)."""
    items = []

    def add(name, key, shape, group, pos=(0, 0, 0), rx=0, rz=0, color=None, ex=0, kind="ref", sc=None):
        g_sc = SCENE.get(group)
        items.append(dict(name=name, key=key, shape=shape, pos=pos, rx=rx, rz=rz, group=group,
                          color=color or GROUPS[group][1], ex=ex, kind=kind,
                          sc=sc or (g_sc if isinstance(g_sc, str) or g_sc is None else g_sc[0])))

    E = EXPLODE
    add("base", "base", make_dish(), "base", ex=E["base"], kind="print")
    add("deck", "deck", make_deck(), "deck", (0, 0, DISH_H), ex=E["deck"], kind="print")
    add("body", "body", make_body(), "body", (0, 0, PLATE_T), ex=E["body"], kind="print")
    add("lid", "lid", make_lid(), "lid", (0, 0, Z_LID), ex=E["lid"], kind="print")
    add("topplate", "topplate", make_topplate(), "topplate", (0, 0, Z_TP), ex=E["topplate"], kind="print")

    spring_b, button_b = contact(True, bent=True), contact(False, bent=True)
    spring, button, cel, mag = contact(True), contact(False), cell(), magnet()
    for s, (x, y) in SLOTS.items():
        plus_up = UP_PLUS[s]
        if plus_up:
            add(f"cell_{s}", "cell", cel, "cells", (x, y, FACE_BOT + SPRING_WORK), color=(0.82, 0.27, 0.23), ex=E["cell"])
        else:
            add(f"cell_{s}", "cell", cel, "cells", (x, y, FACE_BOT + BUTTON_H - CT_T + CELL_L), rx=180,
                color=(0.18, 0.40, 0.79), ex=E["cell"])
        add(f"ct_bot_{s}", "ct_spring_b" if plus_up else "ct_button_b", spring_b if plus_up else button_b, "ct_bot",
            (x, y, Z_BEND), rz=BOT_TAB[s], ex=E["ct_bot"])
        add(f"ct_top_{s}", "ct_button" if plus_up else "ct_spring", button if plus_up else spring, "ct_top",
            (x, y, Z_LID_TAB), rx=180, rz=LID_TAB[s], ex=E["ct_top"])
    N_COL, S_COL = (0.80, 0.36, 0.36), (0.36, 0.46, 0.80)
    for i, (x, y) in enumerate(CORNERS):                               # 대각선끼리 같은 극 → 90° 돌리면 밀어냄
        same = (x > 0) == (y > 0)
        add(f"mag_body_{i}", "magnet", mag, "magnets", (x, y, Z_LID - MAG_SEAT), ex=E["mag_body"], color=N_COL if same else S_COL)
        add(f"mag_lid_{i}", "magnet", mag, "magnets", (x, y, Z_LID + MAG_SEAT - MAG_H), ex=E["mag_lid"], color=S_COL if same else N_COL)

    m3, mp = m3_csk(), m3_pan()
    for i, (x, y) in enumerate(BASE_SCREWS):
        add(f"m3_{i}", "m3", m3, "screws", (x, y, SCREW_SINK), ex=E["m3"])
    for i, (x, y) in enumerate(LID_SCREWS):
        add(f"m3lid_{i}", "m3lid", mp, "screws", (x, y, Z_TP - (LID_SCREW_L - LID_SCREW_ENGAGE)), ex=E["lidscrew"])

    for name, shape, group, color, exk in wire_parts():
        if group in ("w_st", "w_leaf") and not station:
            continue
        add(name, name, shape, group, color=color, ex=E[exk])

    add("jig", "jig", make_jig(), "jig", ex=E["jig"])                  # 장면: 컨베이어 위
    add("guide", "guide", make_guide(), "guide", ex=E["guide"], kind="print")
    m4, n4 = m4_csk(), hexnut(NUT4_AF, NUT4_H, 4.0)
    for i, (x, y) in enumerate(JIG_OUTERS):
        add(f"m4_{i}", "m4", m4, "jigpins", (x, y, -JIG_T), ex=E["m4"])
        add(f"nut4_{i}", "nut4", n4, "jigpins", (x, y, GUIDE_H - GUIDE_NUT_DEPTH), ex=E["nut4"], color=(0.62, 0.64, 0.67))

    if station:                                                        # 장면: 측정 안착대
        add("nest", "nest", make_nest(), "nest", ex=E["nest"], kind="print")
        post = make_post()
        probe = contact(True, bent=True, spring_len=SPRING_FREE - PROBE_PRESS)
        for k, (x, y) in PROBES.items():
            add(f"post_{k}", "post", post, "posts", (x, y, 0), ex=E["post"], kind="print")
            add(f"pin_{k}", "probe", probe, "pins", (x, y, POST_TOP), rz=-90, ex=E["pin"])
        nest = items[[it["name"] for it in items].index("nest")]["shape"]
        add("nest_leaf", "nest", nest, "nest", ex=E["nest"], kind="print", sc="leaf")   # 안착대 B (몸체는 A와 같음)
        for k, slot in (("P+", "D"), ("P-", "C")):
            add(f"leafblock_{k}", f"leafblock_{slot}", make_leaf_block(slot), "leafblocks", ex=E["post"], kind="print")
            add(f"leafclip_{k}", f"leafclip_{slot}", make_leaf_clip(slot), "leafclips", ex=E["pin"])
    return items


def assembly(station=True):
    asm = cq.Assembly(name=f"pack_4s_{VERSION}")
    for it in placements(station):
        if it["sc"] in (("jig", "leaf") if station else ("nest", "leaf")):
            continue                                                   # 한 파일에는 한 장면만 (안착대 A 또는 지그)
        x, y, z = it["pos"]
        asm.add(it["shape"], name=it["name"], loc=loc(x, y, z, it["rx"], it["rz"]), color=cq.Color(*it["color"], 1.0))
    return asm
