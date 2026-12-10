"""
배터리 팩 4S 하우징 — 위에서 실린더로 찍어 측정하는 안 (2026-12-04, 디자인 확정 전 목업)

C안  : 팩은 지그에 올린 채 컨베이어를 타고 측정 자리(스토퍼)에서 멈춘다. 실린더가 측정 머리를 내리면
       머리 안 스프링 접점 2개가 팩 윗면 구멍으로 들어가 직렬 양 끝 접점에 닿는다. R3가 팩을 옮기지 않는다.
       셀 방향은 v10 그대로 두고, 잇는 선의 짝만 바꿔 직렬 양 끝(B · C)이 위로 오게 했다.
C2안 : C안 + 조립 개선. 나사 16 → 4개, 비대칭 정렬 핀(한 방향으로만 끼워짐), 자석 압입, 접점 짝 납땜 지그.
C3안 : C2안 + 팀 요청(12-04 오후). 뚜껑 ↔ 본체에 위 2개 · 아래 2개가 엇갈려 끼워지는 가이드(키 핀 대신),
       본체는 자석 대신 철 조각(M5 육각너트), 자석은 뚜껑에만. 측정은 기존 스테이션(검은 브래킷 · 원뿔 스프링 2개)을
       그대로 쓰고 팩 구멍을 맞춘다. 측정 자리 컨베이어 가이드 안쪽에 폭 맞춤 덧판.

셀 배치 (위에서 본 모습, +Y가 위)          직렬 연결 (양 끝이 모두 위로 온다)
    A(+위)  B(−위)                          P+ = C 위 → C 아래 ─(아래)─ D 아래 → D 위 ─(뚜껑)─ A 위
    D(−위)  C(+위)                          → A 아래 ─(아래)─ B 아래 → B 위 = P−
  위 접점판: A–D 짝 1개(v10의 왼쪽 짝 그대로) + B · C 단독(측정 구멍 아래)
  아래 접점판: A–B, D–C 짝 2개. 바닥에 배선 공간이 필요 없어 팩 바닥이 판 한 장이 된다.

뚜껑 방향: C · C2를 만들 때는 180° 돌려 덮으면 단락이라고 보고 키 핀을 두었으나, 12-04 밤 점검에서 틀린 판단으로 확인했다.
           180°는 직렬이 그대로이고 측정 구멍만 A · D 위로 가서 0 V, 90° · 270°는 회로가 끊긴다. 단락은 없다.
           단락이 나는 것은 접점판을 뚜껑 몸통 · 바닥에 돌려 조립할 때이고 비대칭 핀이 막는다. C3부터는 엇갈림 가이드가 방향을 잡는다.

v10 의 치수와 부품 함수(pack_model.py)를 그대로 쓰고, 다른 곳만 여기서 정의한다. ★ 는 실물 확인이 필요한 가정값.
"""
import math
import cadquery as cq
import pack_model as b
from pack_model import (block, rbox, cyl, cone, funnel, hexcut, hexnut, union_all, contact, cell, magnet,
                        m3_csk, m3_pan, m4_csk, tube, ball, seg, staple, loc, make_jig, make_guide)

VERSION = "C · C2 · C3"

# ───────── 12-04 실물 부품 실측 (사용자가 캘리퍼스 사진으로 준 값. pack_model.py 는 건드리지 않고 여기서 덮어씀) ─────────
b.SPRING_FREE = 11.1          # 5201: 판 밑면 → 스프링 끝 11.6 (눈금) − 판 두께 0.51. 전 10.5
b.SPRING_R0 = 3.75            # 5201: 스프링 밑 바깥 Ø약 7.5 (사진 비율). 전 Ø9.2 추정
CELL_L_DESIGN, SPRING_WORK_DESIGN = b.CELL_L, b.SPRING_WORK   # 본체 높이를 정한 값 (67.5 · 7.5). 본체는 이 값 그대로
b.CELL_L = 68.0               # 셀 1개 캘리퍼스 사진 (눈금 68.05 안팎, 사진 각도 보정 67.9~68.1). 전 67.5 (사진 눈금 67~67.5)
b.CELL_D_NOM = 18.5           # 셀 지름, 피복 포함 (눈금 18.50~18.55). 전 18.4. 최대 가정 18.6 (b.CELL_D) 은 그대로
b.SPRING_WORK = round(b.CELL_SPAN - b.CELL_L - (b.BUTTON_H - b.CT_T), 2)   # 본체 그대로 → 닫았을 때 스프링 길이 7.5 → 7.0
b.MAG_D = 7.7                 # 접시 구멍 자석 바깥지름 (눈금 약 7.7). 전 8.0
MAG_HOLE, MAG_CSK = 3.2, 6.5  # 자석 구멍 (안쪽 턱 눈금 약 3.2) · 접시 자리 큰 지름 (눈금 약 6.5)
BTN_OFF = 1.0                 # ★ 5223 · 5201: 버튼 · 스프링이 판 가운데에서 탭 반대쪽으로 치우친 양 (사진 비율, 캘리퍼스 확인 전)
ROOT_HOLE, ROOT_HOLE_D = 4.8, 1.4   # ★ 판 가운데 → 탭 뿌리 구멍 (뒷면 테두리가 솟아 있음, 높이 미확인)


def contact_real(spring, spring_len=None):
    """실물 5223(버튼) · 5201(스프링). 판 밑면 z = 0, 셀 쪽 +z, 탭 +x. 버튼 · 스프링은 탭 반대쪽으로 BTN_OFF."""
    spring_len = b.SPRING_WORK if spring_len is None else spring_len
    p = block(b.CT_H, b.CT_W, b.CT_T).union(
        cq.Workplane("XY").box(b.CT_TOTAL - b.CT_H, b.TAB_W, b.CT_T, centered=(False, True, False)).translate((b.CT_H / 2, 0, 0)))
    p = p.cut(cyl(ROOT_HOLE_D, b.CT_T + 1, ROOT_HOLE, 0, -0.5)).cut(cyl(1.52, b.CT_T + 1, b.TAB_HOLE, 0, -0.5))
    if spring:
        tip = cq.Solid.makeCone(b.SPRING_R0, 2.6, spring_len, cq.Vector(-BTN_OFF, 0, b.CT_T), cq.Vector(0, 0, 1))
    else:
        tip = cq.Solid.makeCylinder(3.0, b.BUTTON_H - b.CT_T, cq.Vector(-BTN_OFF, 0, b.CT_T), cq.Vector(0, 0, 1))
    return p.union(cq.Workplane("XY").add(tip))
h, SLOTS = b.h, b.SLOTS
BODY, EDGE_R = b.BODY, b.EDGE_R

# ───────── 셀 방향 · 접점 ─────────
UP_PLUS = b.UP_PLUS                                         # v10과 같음: A · C가 + 위
TOP_TAB = {"A": -90, "D": 90, "B": 0, "C": 0}               # 위: A–D 짝(v10과 같음), B · C 탭은 오른쪽(+X)
BOT_TAB = {"A": 0, "B": 180, "D": 0, "C": 180}              # 아래: A–B, D–C 짝
PROBES = {"P+": SLOTS["C"], "P-": SLOTS["B"]}

# ───────── 높이 ─────────
BOT_T = 6.0            # 아래 접점판 = 팩 바닥 한 장
SQ_DEPTH_BOT = 1.0
BOT_LIFT5 = 0.4        # PRINT_v5 계열: 아래 접점 자리가 0.6이라 접점이 이만큼 높다 (SQ_DEPTH_BOT − SQ_DEPTH_BOT5)
FACE_BOT = BOT_T - SQ_DEPTH_BOT + b.CT_T
FACE_TOP = FACE_BOT + b.CELL_SPAN
Z_TP = FACE_TOP + b.CT_T - b.SQ_DEPTH_TOP          # 위 접점판 밑면
Z_LID = Z_TP - b.LID_CAP                            # 뚜껑 몸통 밑면 = 본체 윗면
BODY_H = Z_LID - BOT_T
TOTAL_H = Z_TP + b.TOP_T
Z_LID_TAB = Z_TP + b.SQ_DEPTH_TOP                   # 위 접점 판 뒷면
Z_BOT_BACK = BOT_T - SQ_DEPTH_BOT                   # 아래 접점 판 뒷면
TOP_PROBE_D = 9.6      # 위 접점판 측정 구멍 (접점 판 11.2 × 12 의 가장자리 0.8 이상이 받쳐짐)
BACK_DEPTH = b.TOP_T - b.SQ_DEPTH_TOP               # 팩 윗면에서 접점 뒷면까지 3.4

# ───────── 나사 · 핀 · 키 ─────────
BOT_SINK = 1.0         # 바닥 M3×10 접시머리를 묻는 깊이 (본체에 5 물림)
C_BOT_SCREWS = b.BASE_SCREWS                                   # C: 4개
C2_BOT_SCREWS = [(b.BASE_SCREW, b.BASE_SCREW), (-b.BASE_SCREW, -b.BASE_SCREW)]   # C2: 대각선 2개
C2_BOT_PINS = [(-26.0, 26.0), (26.0, -19.0)]                   # C2: 정렬 핀 (일부러 비대칭)
C_LID_SCREWS = b.LID_SCREWS                                    # C: 변 가운데 4개
C2_LID_SCREWS = [(b.MAG_POS, 0.0), (-b.MAG_POS, 0.0)]          # C2: 2개
C2_LID_PINS = [(0.0, 26.5), (0.0, -22.0)]                      # C2: 위 접점판 아랫면 → 뚜껑 몸통 윗면 (비대칭)
PIN_D, PIN_H, PIN_HOLE, PIN_HOLE_D = 4.0, 3.0, 4.4, 3.5
KEY = (0.0, 3.5)       # 본체 윗면 가운데에서 3.5 비킨 키 핀 → 뚜껑이 한 방향으로만 앉는다
KEY_D, KEY_H, KEY_HOLE, KEY_HOLE_D, KEY_FUN = 3.5, 2.5, 4.2, 3.2, 0.4
MAG_PRESS_D = 8.05     # ★ C2 자석 압입 자리 (시험 조각으로 지름 확인 뒤 순간접착제)

# ───────── C3: 엇갈림 가이드 · 철 조각 (12-04 팀 요청) ─────────
LG_D, LG_H, LG_TIP = 7.0, 4.5, 1.2          # 가이드 돌기 Ø7 × 4.5, 끝 모따기 1.2
LG_HOLE, LG_HOLE_D, LG_FUN = 7.6, 5.0, 0.6  # 가이드 구멍 Ø7.6 깊이 5.0, 입구 0.6
BODY_GUIDES = [(b.MAG_POS, 0.0), (0.0, -b.MAG_POS)]    # 본체 윗면에서 위로 (동 · 남). 이웃한 두 변이라 180°도 막힘
LID_GUIDES = [(-b.MAG_POS, 0.0), (0.0, b.MAG_POS)]     # 뚜껑 몸통 밑면에서 아래로 (서 · 북)
NUT5_AF, NUT5_H, NUT5_HOLE = 8.0, 4.0, 5.0  # ★ 본체 철 조각 = M5 육각너트 (강 · 아연도금, 높이 4.0 DIN 934 / 4.7 ISO 4032)
NUT_POCKET_AF, NUT_POCKET_D = 8.3, NUT5_H + 0.2   # 너트 자리: 맞변 8.3(출력하면 약 8.05) · 깊이 = 너트 높이 + 0.2 → 접착제를 깔고 눌러도 0.2 넘게 못 내려감 (12-04 밤 점검)
C3_LID_SCREWS = [(0.0, 0.0)]                # 뚜껑 몸통 ↔ 위 접점판 가운데 1개 (변 가운데는 가이드 자리)
C3_LID_PINS = C2_LID_PINS
PROBE_FUN = {"c": 0.6, "c2": 0.6, "c3": 2.2, "c3r": 2.2, "v5": 1.2, "v5m": 1.2}  # 윗면 측정 구멍 입구 깊이 (C3: Ø9.6 → Ø14.0, 12-04 밤 1.2 → 2.2)
MAGSCREW_L = 8.0                            # C3 뚜껑 자석 고정 M3 접시머리 길이 (자석 3 + 뚜껑 5)

# ───────── C3-R: 산맥형 선 가이드 (12-04 저녁 요청: 로봇이 흔들려도 부드럽게 들어가게) ─────────
# 평면 모양 = 바깥쪽은 곧은 변, 안쪽은 활(셀 깔때기 사이 빈 곳을 따라 안쪽으로 볼록). 단면은 비스듬한 산등성이, 끝은 완만하게.
# 코어 (반길이 u, 바깥 v, 가운데 안쪽 v, 둥글림 r): 둥글림까지 더한 실제 크기는 아래 주석.
RG_H = 4.0
RG_BASE = (16.2, 29.9, 26.8, 0.8)          # 밑: 길이 34, 바깥 30.7, 가운데 안쪽 26.0 (가운데 폭 4.7)
RG_TOP = (10.6, 29.1, 28.9, 0.4)           # 등성이: 길이 22, 바깥 29.5, 안쪽 28.5 (폭 1.0)
RG_CLR, RG_MOUTH = 0.3, 0.7                # 받는 골: 등성이와 틈 0.3, 입구 면에서 0.7
RG_DEPTH = RG_H + 0.4
BODY_RIDGES = (270.0, 180.0)               # 본체 윗면 → 위로 (동 · 남), 각도 = 로컬 +v(바깥)를 돌리는 각
LID_RIDGES = (90.0, 0.0)                   # 뚜껑 밑면 → 아래로 (서 · 북)
V3 = ("c3", "c3r")                         # C3 계열 (철 너트 · 뚜껑 자석 · 기존 스테이션)

# ───────── 12-04 밤 외부 검수 반영 ─────────
RELIEF_X, RELIEF_Y, RELIEF_D = 5.0, 4.8, 0.6      # 뚜껑 윗면 안쪽 납땜 여유 홈 (A–D 탭 끝 아래). |y| ≤ 2.4 = A 셀 구멍 위 턱(1.2)을 남기는 폭
PTC_L, PTC_W, PTC_T, PTC_END = 4.5, 3.2, 1.0, 0.6  # ★ 1812 크기 PTC 퓨즈 (길이 · 폭 · 두께 · 양 끝 전극). 두께는 제품마다 다름

# ───────── 12-04 밤 스프링 간격 실측(30) + 모델 전체 점검 반영 (C3 계열만, C · C2는 그대로) ─────────
TOP_TAB3 = {"A": -90, "D": 90, "B": 90, "C": -90}   # B · C 탭을 바깥(±Y)으로: 측정 스프링이 셀 가운데에서 2 mm 바깥에 닿아도 판 + 탭 위
PROBE_SLOT = {"P+": "C", "P-": "B"}
PIN_HOLE3, PIN_SLOT, PIN_CHAMFER = 4.6, 0.8, 0.5    # 핀 구멍 Ø4.6(출력하면 약 4.35) · 둘째 구멍은 0.8 긴 구멍 · 베드 쪽 입구 모따기
MAG_SEAT_D3 = 8.4                                    # 뚜껑 자석 자리 (출력하면 약 8.15 → Ø8 자석이 끼지 않음)
LID_ENGAGE3 = 2.5                                    # 가운데 나사가 위 접점판에 물리는 길이 (3.0 → 2.5, 윗면 남는 살 0.5 → 1.0)
PAD_L, PAD_H = 24.0, 9.0                             # 시험 조각 끝의 맞춤 확인 자리 (너트 · 자석 · 핀 · 핀 구멍)

# ───────── PRINT_v5 (다른 컴퓨터에서 고쳐 출력한 판) : 12-09 G-code 층별 외벽에서 되읽은 치수, ±0.1 ─────────
V5 = ("v5", "v5m")                 # v5 = 받은 그대로 (본체 철 너트) / v5m = v5 + 본체에도 접시 자석 (자석 위아래, 12-09 제안)
PILOT5 = 2.8                       # 나사 밑구멍 (내 모델 2.5)
SQ_DEPTH_BOT5 = 0.6                # 아래 접점 자리 깊이 (내 모델 1.0) → 아래 접점 · − 위 셀이 0.4 높다
FUN5, LID_FUN5 = (2.5, 5.6), (2.1, 5.0)     # 셀 입구 깔때기 (반지름이 커지는 양 · 높이): 본체 · 뚜껑 모두 입구 Ø24.8
NUT_AF5, NUT_D5, NUT_CH5 = 8.4, 5.0, 0.4    # v5 너트 자리 맞변 · 깊이 · 입구 모따기
MAG_SEAT_D5 = 8.5                  # 자석 자리 지름 (뚜껑 쪽 깊이는 내 모델과 같은 3.05)
PIN_ROOT5 = (0.3, 0.4)             # 핀 뿌리가 굵어지는 양 (반지름) · 높이
PROBE_FUN5 = 1.2                   # 윗면 측정 구멍 입구 깊이 (Ø9.6 → Ø12). 구멍은 셀 가운데 = 간격 26
TOP_CSK5 = [(-b.MAG_POS, b.MAG_POS), (b.MAG_POS, -b.MAG_POS)]   # 위 접점판을 위에서 조이는 접시머리 2개 (대각)
TOP_CSK_SINK5, TOP_CSK_DEPTH5, TOPSCREW5_L = 1.0, 6.0, 8.0     # 머리 묻는 깊이 · 뚜껑 몸통 밑구멍 깊이 · 그림의 나사 길이
LEDGE_CH5 = 0.5                    # 뚜껑 몸통 맨 위 턱 구멍 입구 모따기 (베드 쪽)
MARK5 = (2.6, 2.8, 0.8, 0.4)       # 본체 윗면 극성 표시: 가운데에서 ±2.6, 막대 2.8 × 0.8, 깊이 0.4 (+ 위 셀 쪽은 십자)
MAG_BODY_REC5 = 0.45               # ★ v5m 제안값: 본체 자석 면을 윗면보다 낮추는 양. 뚜껑은 v5 그대로(0.05) → 자석 사이 0.5

# ───────── 셀 구멍 시험 조각 (12-04 저녁): 지름만 바꾼 구멍 3개, 실제 셀 · R1으로 고름 ─────────
GAUGE_D = (19.4, 19.8, 20.2)               # 19.8 = 지금 설계값
GAUGE_H = 25.0

# ───────── 컨베이어 · 측정 머리 · 실린더 ─────────
BELT_W, BELT_GAP, BELT_T, BELT_L = 40.0, 15.0, 3.0, 220.0   # 컨베이어 벨트 2줄 (12-03 사용자 값, 두께 · 길이는 참고)
RAIL_IN = 105.0        # 가이드 안쪽 간격 (12-03 사용자 값)
HEAD_IN = BODY + 0.8   # 측정 머리 안쪽 (팩 윗부분을 감쌈, 한쪽 0.4)
HEAD_OUT = 84.0
HEAD_STRAIGHT, HEAD_LEAD = 7.0, 4.0     # 곧은 구간 · 45° 입구 (±4 받아 줌)
HEAD_H = 24.0
HEAD_TOP = HEAD_H - HEAD_STRAIGHT - HEAD_LEAD   # 머리 천장 → 머리 윗면 13
HEAD_GAP = 1.5         # 실린더가 끝까지 내려왔을 때 머리 천장 ↔ 팩 윗면 (팩을 누르지 않음)
PROBE_LEN = 7.0        # 측정 스프링(5201)이 눌린 길이 (자유 10.5 → 3.5 눌림)
PROBE_POCKET = PROBE_LEN - BACK_DEPTH - HEAD_GAP + b.CT_T + 0.1   # 천장에서 위로 판 접점 자리 깊이
ROD_THREAD = 8.0       # ★ 실린더 로드 끝 나사 (M8 가정)
NUT8_AF, NUT8_H = 13.0, 6.5
CYL_D, CYL_L, ROD_D, ROD_OUT = 32.0, 90.0, 10.0, 25.0   # ★ 실린더 (참고 형상)
EAR_X = -(HEAD_OUT / 2 + 6.0)          # 돌림 막기 귀 (가이드 봉 Ø8)
GUIDE_ROD_D = 8.0
Z_CEIL = TOTAL_H + HEAD_GAP            # 눌렀을 때 머리 천장
STROKE_MIN = HEAD_STRAIGHT + HEAD_LEAD + HEAD_GAP + 10.0   # 올렸을 때 머리 밑이 팩 위 10 mm

# ───────── C3: 기존 측정 스테이션 (사진 어림, 참고 형상) ─────────
SPRING_PITCH = 30.0        # 기존 원뿔 스프링 두 개 간격 (12-04 밤 사용자 실측 3 cm. 전에는 사진 어림 25)
OLD_PROBES = {"P+": (h, -SPRING_PITCH / 2), "P-": (h, SPRING_PITCH / 2)}   # 흐름(X)을 가로질러 놓임
OLD_SPRING_LEN = 7.0       # ★ 실린더 끝에서 원뿔 스프링 길이
OLD_SPRING_R = (4.8, 2.5)  # ★ 원뿔 스프링 넓은 쪽(위) · 끝(아래) 반지름
OLD_RING_T, OLD_NUT_AF, OLD_NUT_H, OLD_SCREW_D = 1.6, 7.0, 3.2, 4.0   # ★ 스프링 고리 · M4 너트 · 나사
Z_OLD_TIP = TOTAL_H - BACK_DEPTH                     # 스프링 끝 = B · C 위 접점 뒷면
Z_BRK = Z_OLD_TIP + OLD_SPRING_LEN + OLD_RING_T + OLD_NUT_H   # 검은 브래킷 밑면 (실린더 끝에서)
BRK_T = 5.0
LINER_IN = b.JIG + 0.6     # 폭 맞춤 덧판 안쪽 간격 (지그 98 → 한쪽 0.3)
LINER_T = (RAIL_IN - LINER_IN) / 2
LINER_X0, LINER_X1, LINER_LEAD, LINER_Z = -80.0, b.JIG / 2, 20.0, (-7.0, 3.0)   # 흐름 +X, 위쪽 끝 20 mm는 비스듬


# ═════════════════════ 보조 ═════════════════════
def csk(x, y, thick, sink):
    """밑면에서 들어가는 M3 접시머리 자리."""
    return union_all([cyl(b.SCREW_CLEAR, thick + 1, x, y, -0.5),
                      cyl(b.SCREW_HEAD + 0.2, sink + 0.1, x, y, -0.1),
                      cone(b.SCREW_HEAD / 2, b.SCREW_CLEAR / 2, (b.SCREW_HEAD - b.SCREW_CLEAR) / 2, x, y, sink)])


def csk5(x, y, thick, sink):
    """v5 위 접점판의 접시머리 자리: 원뿔이 머리 자리 지름(6.6)에서 바로 시작한다 (G-code 층별 지름 6.4 · 6.0 · … · 3.6으로 확인, 12-09)."""
    d = b.SCREW_HEAD + 0.2
    return union_all([cyl(b.SCREW_CLEAR, thick + 1, x, y, -0.5), cyl(d, sink + 0.1, x, y, -0.1),
                      cone(d / 2, b.SCREW_CLEAR / 2, (d - b.SCREW_CLEAR) / 2, x, y, sink)])


def pin(x, y, z0, d=PIN_D, hgt=PIN_H):
    """끝을 깎은 정렬 핀."""
    c = min(0.8, d / 4)
    return cyl(d, hgt - c, x, y, z0).union(cone(d / 2, d / 2 - c, c, x, y, z0 + hgt - c))


def top_tab(v):
    return TOP_TAB3 if v in V3 else TOP_TAB


def probe_xy(v):
    """윗면 측정 구멍 자리. C3 계열은 기존 스프링 자리(간격 30), C · C2는 셀 가운데."""
    return OLD_PROBES if v in V3 else PROBES


def pin_socket(x, y, face_z, direction, slot_ang=None):
    """C3 계열 핀 구멍 Ø4.6 + 입구 모따기. slot_ang를 주면 그 방향으로 PIN_SLOT만큼 긴 구멍.
    direction +1: face_z(밑면)에서 위로, -1: face_z(윗면)에서 아래로."""
    d, dep, c = PIN_HOLE3, PIN_HOLE_D, PIN_CHAMFER
    z0 = face_z - 0.1 if direction > 0 else face_z - dep
    if slot_ang is None:
        return cyl(d, dep + 0.1, x, y, z0).union(funnel(d, c, c, x, y, face_z, direction))
    wire = lambda z, grow: cq.Workplane("XY").workplane(offset=z).center(x, y).slot2D(PIN_SLOT + d + grow, d + grow, slot_ang).val()
    hole = cq.Workplane("XY").workplane(offset=z0).center(x, y).slot2D(PIN_SLOT + d, d, slot_ang).extrude(dep + 0.1)
    big = 2 * (c + 0.1)
    ws = [wire(face_z - 0.1, big), wire(face_z + c, 0)] if direction > 0 else [wire(face_z - c, 0), wire(face_z + 0.1, big)]
    return hole.union(cq.Workplane("XY").add(cq.Solid.makeLoft(ws)))


def pin_ang(pins):
    (x0, y0), (x1, y1) = pins
    return math.degrees(math.atan2(y1 - y0, x1 - x0))


def mag_seats(face_z, direction, press, dd=None):
    out = []
    dd = dd or (MAG_PRESS_D if press else b.MAG_D + b.MAG_CLR)
    for x, y in b.CORNERS:
        if direction < 0:
            out.append(cyl(dd, b.MAG_SEAT + 0.1, x, y, face_z - b.MAG_SEAT))
            if not press:
                out.append(cyl(b.SCREW_PILOT, b.SCREW_DEPTH, x, y, face_z - b.MAG_SEAT - b.SCREW_DEPTH + 0.1))
        else:
            out.append(cyl(dd, b.MAG_SEAT + 0.1, x, y, face_z - 0.1))
            if not press:
                out.append(cyl(b.SCREW_PILOT, b.SCREW_DEPTH, x, y, face_z + b.MAG_SEAT - 0.1))
    return union_all(out)


def tab_hole(slot, tabs):
    x, y = SLOTS[slot]
    a = math.radians(tabs[slot])
    return (x + b.TAB_HOLE * math.cos(a), y + b.TAB_HOLE * math.sin(a))


def staple_down(h1, h2, z):
    """접점 뒷면이 아래일 때(아래 접점판) 두 탭 구멍을 잇는 선. z = 탭 뒷면."""
    (x1, y1), (x2, y2) = h1, h2
    zb = z - 0.4
    return union_all([seg((x1, y1, zb), (x2, y2, zb), 0.8), seg((x1, y1, zb), (x1, y1, z + 0.4), 0.8),
                      seg((x2, y2, zb), (x2, y2, z + 0.4), 0.8), ball((x1, y1, zb), 0.4), ball((x2, y2, zb), 0.4),
                      ball((x1, y1, z - 0.45), 0.7), ball((x2, y2, z - 0.45), 0.7)])


def guide_boss(x, y, z0, down=False):
    """C3 엇갈림 가이드 돌기 (끝 모따기). down=True면 z0 면에서 아래로."""
    s = cyl(LG_D, LG_H - LG_TIP, x, y, -0.01).union(cone(LG_D / 2, LG_D / 2 - LG_TIP, LG_TIP, x, y, LG_H - LG_TIP - 0.01))
    return (s.mirror("XY") if down else s).translate((0, 0, z0))


def guide_socket(x, y, face_z, direction):
    """C3 가이드 구멍 + 입구. direction -1: face_z 면에서 아래로, +1: 위로."""
    z0 = face_z - LG_HOLE_D if direction < 0 else face_z - 0.1
    return cyl(LG_HOLE, LG_HOLE_D + 0.1, x, y, z0).union(funnel(LG_HOLE, LG_FUN, LG_FUN, x, y, face_z, direction))


def nut_angle(x, y):
    """육각 자리 돌림각: 평평한 면 하나가 팩 가운데(셀 쪽)를 보게 (polygon 기본은 꼭짓점이 0°)."""
    return math.degrees(math.atan2(-y, -x)) - 30.0


def hex_prism(af, hgt, x, y, z0, ang):
    return (cq.Workplane("XY").polygon(6, af / math.cos(math.pi / 6)).extrude(hgt)
            .rotate((0, 0, 0), (0, 0, 1), ang).translate((x, y, z0)))


def hex_extent(af, ang, theta):
    """육각(맞변 af, 돌림각 ang)의 중심에서 theta 방향 끝까지 거리."""
    rel = (theta - ang - 30.0) % 60.0
    return af / 2 / math.cos(math.radians(min(rel, 60.0 - rel)))


def magnet_csk():
    """접시 구멍 자석 Ø7.7×3 실측 (접시 쪽이 z = 0)."""
    return cyl(b.MAG_D, b.MAG_H).cut(cyl(MAG_HOLE, b.MAG_H + 1, 0, 0, -0.5)).cut(
        cone(MAG_CSK / 2, MAG_HOLE / 2, (MAG_CSK - MAG_HOLE) / 2, 0, 0, -0.01))


def m3_csk_l(length):
    """M3 접시머리: 머리 윗면 z = 0, 나사부는 +z."""
    return cone(3.0, 1.5, 1.5, 0, 0, 0).union(cyl(3.0, length - 1.5, 0, 0, 1.5))


def d_wire(core, extra, z):
    """산맥형 가이드 평면 모양 (로컬 u = 변을 따라, v = 바깥쪽). 바깥은 곧은 변, 안쪽은 활. extra만큼 더 키움."""
    u, vo, vm, r = core
    w = (cq.Workplane("XY").workplane(offset=z).moveTo(-u, vo).lineTo(u, vo)
         .threePointArc((0, vm), (-u, vo)).close().val())
    return w.offset2D(r + extra, "arc")[0]


def ridge(ang, z0, down=False):
    """C3-R 산등성이 (밑 → 등성이를 이은 매끈한 면). ang = 변 방향, down=True면 z0 면에서 아래로."""
    s = cq.Workplane("XY").add(cq.Solid.makeLoft([d_wire(RG_BASE, 0, -0.01), d_wire(RG_TOP, 0, RG_H)]))
    s = s.rotate((0, 0, 0), (0, 0, 1), ang)
    return (s.mirror("XY") if down else s).translate((0, 0, z0))


def ridge_groove(ang, face_z, direction):
    """C3-R 받는 골: 입구는 넓고(+0.7) 바닥 쪽은 등성이 + 0.3. direction -1: face_z 면에서 아래로, +1: 위로."""
    s = cq.Workplane("XY").add(cq.Solid.makeLoft([d_wire(RG_BASE, RG_MOUTH, 0.01), d_wire(RG_TOP, RG_CLR, -RG_DEPTH)]))
    s = s.rotate((0, 0, 0), (0, 0, 1), ang)
    return (s if direction < 0 else s.mirror("XY")).translate((0, 0, face_z))


def make_gauge():
    """셀 구멍 시험 조각: 지름만 다른 구멍 3개 (입구 깔때기는 본체와 같은 바깥 지름). 원점 = 밑면 가운데, 구멍은 X 방향."""
    n, p = len(GAUGE_D), b.PITCH
    g = rbox(n * p + 6.0, p + 4.0, GAUGE_H, 4.0)
    for i, d in enumerate(GAUGE_D):
        x = (i - (n - 1) / 2) * p
        fr = (b.HOLE_D + 2 * b.FUN_R - d) / 2
        g = g.cut(cyl(d, GAUGE_H + 2, x, 0, -1)).cut(funnel(d, fr, b.FUN_Z, x, 0, GAUGE_H, -1))
        g = g.cut(union_all(block(1.2, 2.0, 1.2, x - 2.0 * (k - (i) / 2), -(p + 4.0) / 2, GAUGE_H - 1.2) for k in range(i + 1)))  # 앞면 눈금 (1 · 2 · 3개)
    # 12-04 밤: 끝에 낮은 자리를 붙여 너트 자리 · 자석 자리 + 나사 밑구멍 · 핀 · 핀 구멍을 본체 한 벌 전에 확인
    e = (n * p + 6.0) / 2
    g = g.union(rbox(PAD_L, p + 4.0, PAD_H, 3.0, e + PAD_L / 2 - 4.0, 0, 0))
    x1, x2, yy = e + 5.5, e + 14.5, 7.5
    g = g.cut(hex_prism(NUT_POCKET_AF, NUT_POCKET_D + 0.1, x1, yy, PAD_H - NUT_POCKET_D, 0))
    g = g.cut(cyl(MAG_SEAT_D3, b.MAG_SEAT + 0.1, x1, -yy, PAD_H - b.MAG_SEAT)).cut(cyl(b.SCREW_PILOT, 5.0, x1, -yy, PAD_H - b.MAG_SEAT - 4.9))
    g = g.cut(pin_socket(x2, -yy, 0, +1))
    return g.union(pin(x2, yy, PAD_H - 0.01))


def tab_slot(x, y, ang, z0, depth):
    """단독 접점의 탭 자리 (접점 중심에서 ang 방향으로)."""
    a = math.radians(ang)
    L = b.TAB_END + 0.5
    cx, cy = x + L / 2 * math.cos(a), y + L / 2 * math.sin(a)
    sx, sy = (L, b.PAIR_CH_W) if abs(math.cos(a)) > 0.5 else (b.PAIR_CH_W, L)
    return block(sx, sy, depth, cx, cy, z0)


# ═════════════════════ PRINT_v5 계열 (v5 · v5m) ═════════════════════
def pin5(x, y, z0):
    """v5 핀: 끝 모따기 + 뿌리가 조금 굵다."""
    r, hh = PIN_ROOT5
    return pin(x, y, z0).union(cone(PIN_D / 2 + r, PIN_D / 2, hh, x, y, z0))


def pin_socket5(x, y, face_z, direction):
    """v5 핀 구멍: Ø4.4 둥근 구멍 + 입구 모따기 (긴 구멍 없음)."""
    z0 = face_z - 0.1 if direction > 0 else face_z - PIN_HOLE_D
    return cyl(PIN_HOLE, PIN_HOLE_D + 0.1, x, y, z0).union(funnel(PIN_HOLE, PIN_CHAMFER, PIN_CHAMFER, x, y, face_z, direction))


def mag_seats5(face_z, direction, depth):
    """v5 자석 자리 Ø8.5 + 나사 밑구멍 Ø2.8 (자리 바닥에서 SCREW_DEPTH). direction -1: face_z 면에서 아래로, +1: 위로."""
    out = []
    for x, y in b.CORNERS:
        if direction < 0:
            out += [cyl(MAG_SEAT_D5, depth + 0.1, x, y, face_z - depth),
                    cyl(PILOT5, b.SCREW_DEPTH, x, y, face_z - depth - b.SCREW_DEPTH + 0.1)]
        else:
            out += [cyl(MAG_SEAT_D5, depth + 0.1, x, y, face_z - 0.1), cyl(PILOT5, b.SCREW_DEPTH, x, y, face_z + depth - 0.1)]
    return union_all(out)


def nut_pocket5(x, y, face_z):
    """v5 너트 자리: 맞변 8.4 · 깊이 5.0 + 입구 모따기 0.4."""
    k, c, ang = math.cos(math.pi / 6), NUT_CH5, nut_angle(x, y)
    mouth = (cq.Workplane("XY").polygon(6, NUT_AF5 / k).workplane(offset=c + 0.1).polygon(6, (NUT_AF5 + 2 * (c + 0.1)) / k).loft(combine=True)
             .rotate((0, 0, 0), (0, 0, 1), ang).translate((x, y, face_z - c)))
    return hex_prism(NUT_AF5, NUT_D5 + 0.1, x, y, face_z - NUT_D5, ang).union(mouth)


def polarity_marks5():
    """v5 본체 윗면 가운데 극성 표시 (음각): + 위 셀(A · C) 쪽은 십자, − 위 셀(B · D) 쪽은 막대."""
    o, ln, w, d = MARK5
    out = []
    for s_, (x, y) in SLOTS.items():
        cx, cy = math.copysign(o, x), math.copysign(o, y)
        out.append(block(ln, w, d + 0.1, cx, cy, BODY_H - d))
        if UP_PLUS[s_]:
            out.append(block(w, ln, d + 0.1, cx, cy, BODY_H - d))
    return union_all(out)


def _bottom5(v):
    t, dq = BOT_T, SQ_DEPTH_BOT5
    p = rbox(BODY, BODY, t, EDGE_R).faces("<Z").edges().chamfer(b.FOOT_CHAMFER)
    zj = t - SQ_DEPTH_BOT - b.JUMP_D                                    # 잇는 선 자리 바닥 높이는 내 모델과 같다 (2.8)
    c = [block(b.SQ, b.SQ, dq + 0.1, x, y, t - dq) for x, y in SLOTS.values()]
    for sy in (-1, 1):
        c.append(block(2 * h, b.PAIR_CH_W, dq + 0.1, 0, sy * h, t - dq))
        c.append(block(b.JUMP_Y, b.JUMP_X, t - zj + 0.1, 0, sy * h, zj))
    for x, y in C2_BOT_SCREWS:
        c.append(csk(x, y, t, BOT_SINK))
    return p.cut(union_all(c)).union(union_all(pin5(x, y, t - 0.01) for x, y in C2_BOT_PINS))


def _body5(v):
    bd = rbox(BODY, BODY, BODY_H, EDGE_R).faces("<Z").edges().chamfer(b.FOOT_CHAMFER)   # 베드 쪽 모서리 모따기
    fr, fz = FUN5
    for x, y in SLOTS.values():
        bd = bd.cut(cyl(b.HOLE_D, BODY_H + 2, x, y, -1))
        bd = bd.cut(funnel(b.HOLE_D, fr, fz, x, y, BODY_H, -1))
        bd = bd.cut(funnel(b.HOLE_D, 0.5, 0.5, x, y, 0, +1))
    if v == "v5m":                                                      # 본체에도 접시 자석 + 나사 (자석 면이 윗면보다 MAG_BODY_REC5 낮음)
        bd = bd.cut(mag_seats5(BODY_H, -1, b.MAG_H + MAG_BODY_REC5))
    else:                                                               # v5 그대로: 철 너트 자리
        bd = bd.cut(union_all(nut_pocket5(x, y, BODY_H) for x, y in b.CORNERS))
    bd = bd.cut(union_all(ridge_groove(a, BODY_H, -1) for a in LID_RIDGES))
    bd = bd.cut(union_all(cyl(PILOT5, b.SCREW_DEPTH + 0.1, x, y, -0.1) for x, y in C2_BOT_SCREWS))
    bd = bd.cut(union_all(pin_socket5(x, y, 0, +1) for x, y in C2_BOT_PINS))
    bd = bd.cut(polarity_marks5())
    return bd.union(union_all(ridge(a, BODY_H) for a in BODY_RIDGES))


def _lid5(v):
    cap = b.LID_CAP
    l = rbox(BODY, BODY, cap, EDGE_R).faces(">Z").edges().chamfer(b.FOOT_CHAMFER)       # 윗면이 베드 쪽
    fr, fz = LID_FUN5
    for x, y in SLOTS.values():
        l = l.cut(cyl(b.LID_HOLE_D, cap - b.LEDGE_T + 1, x, y, -1))
        l = l.cut(funnel(b.LID_HOLE_D, fr, fz, x, y, 0, +1))
        l = l.cut(cyl(b.LEDGE_D, b.LEDGE_T + 2, x, y, cap - b.LEDGE_T - 1))
        l = l.cut(funnel(b.LEDGE_D, LEDGE_CH5, LEDGE_CH5, x, y, cap, -1))
    l = l.cut(mag_seats5(0, +1, b.MAG_SEAT))
    zh = cap - (b.LID_SCREW_L - b.LID_SCREW_ENGAGE)
    l = l.cut(cyl(b.LID_SCREW_CB, zh + 0.1, 0, 0, -0.1)).cut(cyl(b.SCREW_CLEAR, cap + 1, 0, 0, -0.5))
    l = l.cut(union_all(pin_socket5(x, y, cap, -1) for x, y in C2_LID_PINS))
    l = l.cut(union_all(cyl(PILOT5, TOP_CSK_DEPTH5 + 0.1, x, y, cap - TOP_CSK_DEPTH5) for x, y in TOP_CSK5))
    l = l.cut(union_all(ridge_groove(a, 0, +1) for a in BODY_RIDGES))
    return l.union(union_all(ridge(a, 0, down=True) for a in LID_RIDGES))


def _top5(v):
    tt = b.TOP_T
    p = rbox(BODY, BODY, tt, EDGE_R).faces(">Z").edges().chamfer(b.FOOT_CHAMFER)
    c = [block(b.SQ, b.SQ, b.SQ_DEPTH_TOP + 0.1, x, y, -0.1) for x, y in SLOTS.values()]
    c.append(block(b.PAIR_CH_W, 2 * h, b.SQ_DEPTH_TOP + 0.1, -h, 0, -0.1))
    c.append(block(b.JUMP_X, b.JUMP_Y, b.JUMP_D + 0.1, -h, 0, -0.1))
    for k, s_ in PROBE_SLOT.items():
        x, y = SLOTS[s_]
        c.append(tab_slot(x, y, TOP_TAB[s_], -0.1, b.SQ_DEPTH_TOP + 0.1))               # B · C 탭은 +X
        c.append(cyl(TOP_PROBE_D, tt + 1, x, y, -0.5))                                  # 측정 구멍 = 셀 가운데 (간격 26)
        c.append(funnel(TOP_PROBE_D, PROBE_FUN5, PROBE_FUN5, x, y, tt, -1))
    c.append(cyl(PILOT5, b.LID_SCREW_ENGAGE + 0.5, 0, 0, -0.1))
    for x, y in TOP_CSK5:                                                               # 위에서 조이는 접시머리 자리
        c.append(csk5(x, y, tt, TOP_CSK_SINK5).mirror("XY").translate((0, 0, tt)))
    return p.cut(union_all(c)).union(union_all(pin5(x, y, -0.01).mirror("XY") for x, y in C2_LID_PINS))


# ═════════════════════ 팩 부품 ═════════════════════
def lid_screws(v):
    return {"c": C_LID_SCREWS, "c2": C2_LID_SCREWS, "c3": C3_LID_SCREWS, "c3r": C3_LID_SCREWS}.get(v, C3_LID_SCREWS)


def lid_engage(v):
    return LID_ENGAGE3 if v in V3 else b.LID_SCREW_ENGAGE


def make_bottom(v):
    """④ 아래 접점판 = 팩 바닥 한 장. 윗면에 A–B, D–C 짝 자리. v = 'c' 또는 'c2'."""
    if v in V5:
        return _bottom5(v)
    t = BOT_T
    p = rbox(BODY, BODY, t, EDGE_R).faces("<Z").edges().chamfer(b.FOOT_CHAMFER)
    c = [block(b.SQ, b.SQ, SQ_DEPTH_BOT + 0.1, x, y, t - SQ_DEPTH_BOT) for x, y in SLOTS.values()]
    for sy in (-1, 1):
        c.append(block(2 * h, b.PAIR_CH_W, SQ_DEPTH_BOT + 0.1, 0, sy * h, t - SQ_DEPTH_BOT))
        c.append(block(b.JUMP_Y, b.JUMP_X, SQ_DEPTH_BOT + b.JUMP_D + 0.1, 0, sy * h, t - SQ_DEPTH_BOT - b.JUMP_D))
    for x, y in (C_BOT_SCREWS if v == "c" else C2_BOT_SCREWS):
        c.append(csk(x, y, t, BOT_SINK))
    p = p.cut(union_all(c))
    if v != "c":                                                        # C2 · C3 같음
        p = p.union(union_all(pin(x, y, t - 0.01) for x, y in C2_BOT_PINS))
    return p


def make_body(v):
    """③ 본체 (v10과 같고, 밑면 나사 · 핀 자리와 윗면 키 핀만 다름). 밑면이 z = 0."""
    if v in V5:
        return _body5(v)
    bd = rbox(BODY, BODY, BODY_H, EDGE_R)
    for x, y in SLOTS.values():
        bd = bd.cut(cyl(b.HOLE_D, BODY_H + 2, x, y, -1))
        bd = bd.cut(funnel(b.HOLE_D, b.FUN_R, b.FUN_Z, x, y, BODY_H, -1))
        bd = bd.cut(funnel(b.HOLE_D, 0.5, 0.5, x, y, 0, +1))
    if v in V3:                                                         # 철 너트 자리
        bd = bd.cut(union_all(hex_prism(NUT_POCKET_AF, NUT_POCKET_D + 0.1, x, y, BODY_H - NUT_POCKET_D, nut_angle(x, y))
                              for x, y in b.CORNERS))
    if v == "c3":                                                       # 뚜껑 돌기가 들어갈 구멍
        bd = bd.cut(union_all(guide_socket(x, y, BODY_H, -1) for x, y in LID_GUIDES))
    elif v == "c3r":                                                    # 뚜껑 산등성이가 들어갈 골
        bd = bd.cut(union_all(ridge_groove(a, BODY_H, -1) for a in LID_RIDGES))
    else:
        bd = bd.cut(mag_seats(BODY_H, -1, press=(v == "c2")))
    screws = C_BOT_SCREWS if v == "c" else C2_BOT_SCREWS
    bd = bd.cut(union_all(cyl(b.SCREW_PILOT, b.SCREW_DEPTH + 0.1, x, y, -0.1) for x, y in screws))
    if v in V3:                                                         # 밑면(베드 쪽) 핀 구멍: 둥근 구멍 1 + 긴 구멍 1, 입구 모따기
        bd = bd.cut(pin_socket(*C2_BOT_PINS[1], 0, +1)).cut(pin_socket(*C2_BOT_PINS[0], 0, +1, pin_ang(C2_BOT_PINS)))   # 긴 구멍은 셀 구멍에서 먼 쪽 핀에
    elif v != "c":
        bd = bd.cut(union_all(cyl(PIN_HOLE, PIN_HOLE_D + 0.1, x, y, -0.1) for x, y in C2_BOT_PINS))
    if v == "c3":                                                       # 키 핀 대신 엇갈림 가이드 돌기 2개
        return bd.union(union_all(guide_boss(x, y, BODY_H) for x, y in BODY_GUIDES))
    if v == "c3r":                                                      # 산맥형 등성이 2개
        return bd.union(union_all(ridge(a, BODY_H) for a in BODY_RIDGES))
    return bd.union(pin(KEY[0], KEY[1], BODY_H - 0.01, KEY_D, KEY_H))


def make_lid(v):
    """② 뚜껑 몸통 (v10과 같고 나사 · 자석 · 핀 · 키 자리만 다름). 밑면이 z = 0."""
    if v in V5:
        return _lid5(v)
    l = rbox(BODY, BODY, b.LID_CAP, EDGE_R)
    for x, y in SLOTS.values():
        l = l.cut(cyl(b.LID_HOLE_D, b.LID_CAP - b.LEDGE_T + 1, x, y, -1))
        l = l.cut(funnel(b.LID_HOLE_D, b.LID_FUN_R, b.LID_FUN_Z, x, y, 0, +1))
        l = l.cut(cyl(b.LEDGE_D, b.LEDGE_T + 2, x, y, b.LID_CAP - b.LEDGE_T - 1))
    l = l.cut(mag_seats(0, +1, press=(v == "c2"), dd=MAG_SEAT_D3 if v in V3 else None))   # C3: 접시 자석 + M3 나사 (C와 같은 자리)
    zh = b.LID_CAP - (b.LID_SCREW_L - lid_engage(v))
    for x, y in lid_screws(v):
        l = l.cut(cyl(b.LID_SCREW_CB, zh + 0.1, x, y, -0.1)).cut(cyl(b.SCREW_CLEAR, b.LID_CAP + 1, x, y, -0.5))
    if v in V3:                                                         # 윗면(베드 쪽) 핀 구멍: 둥근 구멍 1 + 긴 구멍 1, 입구 모따기
        l = l.cut(pin_socket(*C2_LID_PINS[0], b.LID_CAP, -1)).cut(pin_socket(*C2_LID_PINS[1], b.LID_CAP, -1, pin_ang(C2_LID_PINS)))
    elif v != "c":                                                      # 핀은 위 접점판에 (뚜껑 몸통은 윗면을 베드에 놓고 뽑음)
        l = l.cut(union_all(cyl(PIN_HOLE, PIN_HOLE_D + 0.1, x, y, b.LID_CAP - PIN_HOLE_D) for x, y in C2_LID_PINS))
    if v in V3:                                                         # 위 짝(A–D) 탭 끝 아래 납땜 여유 홈 (12-04 밤 검수)
        l = l.cut(block(RELIEF_X, RELIEF_Y, RELIEF_D + 0.1, -h, 0, b.LID_CAP - RELIEF_D))
    if v == "c3":                                                       # 본체 돌기가 들어갈 구멍 + 아래로 나온 돌기 2개
        l = l.cut(union_all(guide_socket(x, y, 0, +1) for x, y in BODY_GUIDES))
        return l.union(union_all(guide_boss(x, y, 0, down=True) for x, y in LID_GUIDES))
    if v == "c3r":                                                      # 본체 등성이가 들어갈 골 + 아래로 나온 등성이 2개
        l = l.cut(union_all(ridge_groove(a, 0, +1) for a in BODY_RIDGES))
        return l.union(union_all(ridge(a, 0, down=True) for a in LID_RIDGES))
    kx, ky = KEY
    return l.cut(cyl(KEY_HOLE, KEY_HOLE_D + 0.1, kx, ky, -0.1)).cut(funnel(KEY_HOLE, KEY_FUN, KEY_FUN, kx, ky, 0, +1))


def make_top(v):
    """① 위 접점판 (뚜껑 윗면). 아랫면에 A–D 짝 자리와 B · C 자리, 측정 구멍 2개. 밑면이 z = 0."""
    if v in V5:
        return _top5(v)
    t = rbox(BODY, BODY, b.TOP_T, EDGE_R).faces(">Z").edges().chamfer(b.FOOT_CHAMFER)
    c = [block(b.SQ, b.SQ, b.SQ_DEPTH_TOP + 0.1, x, y, -0.1) for x, y in SLOTS.values()]
    c.append(block(b.PAIR_CH_W, 2 * h, b.SQ_DEPTH_TOP + 0.1, -h, 0, -0.1))            # A–D 탭 자리
    c.append(block(b.JUMP_X, b.JUMP_Y, b.JUMP_D + 0.1, -h, 0, -0.1))                    # 잇는 선 자리
    for k, s in PROBE_SLOT.items():
        x, y = SLOTS[s]
        c.append(tab_slot(x, y, top_tab(v)[s], -0.1, b.SQ_DEPTH_TOP + 0.1))             # B · C 탭 자리 (C3 계열은 바깥쪽)
        px, py = probe_xy(v)[k]
        c.append(cyl(TOP_PROBE_D, b.TOP_T + 1, px, py, -0.5))                           # 측정 구멍 (C3 계열은 스프링 간격 30에 맞춤)
        c.append(funnel(TOP_PROBE_D, PROBE_FUN[v], PROBE_FUN[v], px, py, b.TOP_T, -1))
    for x, y in lid_screws(v):
        c.append(cyl(b.SCREW_PILOT, lid_engage(v) + 0.5, x, y, -0.1))
    t = t.cut(union_all(c))
    if v != "c":                                                        # 아랫면에서 아래로 나온 핀 (출력할 때는 뒤집혀 위를 향함)
        t = t.union(union_all(pin(x, y, -0.01).mirror("XY") for x, y in C2_LID_PINS))
    return t


SJ_T = 14.0        # 납땜 지그 두께 (스프링 자유 길이 실측 11.1이 구멍 안에 들어가고 바닥과 0.8 남음. 전 13.0)
SJ_POS = (118.0, 118.0, 0.0)   # 그림에서 지그를 놓는 자리 (두 방향 컨베이어 모두에서 비킨 곳)
GAUGE_POS = (-118.0, 118.0, 0.0)  # 셀 구멍 시험 조각을 놓는 자리


def make_solder_jig():
    """C2 공구: 접점 짝 납땜 지그. 접점 두 개를 앞면이 아래로 가게 간격 26에 놓고, 탭 끝 구멍을 잇는 선을 납땜한다.
    팩의 세 짝(A–D, A–B, D–C)이 모두 같은 모양이라 지그 하나로 된다. 원점 = 지그 밑면 가운데, 짝은 X 방향."""
    j = rbox(2 * h + 20.0, 24.0, SJ_T, 3.0)
    for sx in (-1, 1):
        j = j.cut(block(b.SQ, b.SQ, 1.2, sx * h, 0, SJ_T - 1.1))
        j = j.cut(cyl(10.0, SJ_T, sx * h, 0, 1.0))                        # 스프링 · 버튼이 들어가는 구멍
    j = j.cut(block(2 * h, b.PAIR_CH_W, 1.2, 0, 0, SJ_T - 1.1))
    return j.cut(block(9.0, 7.0, 3.0, 0, 0, SJ_T - 2.9))                   # 선 다리 · 인두 열이 빠지는 창


# ═════════════════════ 측정 머리 · 컨베이어 ═════════════════════
def make_head():
    """측정 머리 (출력, 윗면을 베드에 놓고 뽑음). 아래는 팩 윗부분을 감싸는 네모 컵(45° 입구),
    천장에 측정 접점 자리 2개와 전선 구멍, 가운데에 로드 나사 구멍 + 너트 자리, 옆에 돌림 막기 귀. 원점 = 천장 가운데."""
    zb = -(HEAD_STRAIGHT + HEAD_LEAD)
    hd = rbox(HEAD_OUT, HEAD_OUT, HEAD_H, 8.0, 0, 0, zb)
    hd = hd.union(rbox(14.0, 16.0, 10.0, 3.0, EAR_X, 0, HEAD_TOP - 10.0)).union(block(8.0, 16.0, 10.0, EAR_X + 7.0, 0, HEAD_TOP - 10.0))
    hd = hd.cut(rbox(HEAD_IN, HEAD_IN, -zb + 0.01, EDGE_R + 0.4, 0, 0, zb - 0.01))
    w = HEAD_IN + 2 * HEAD_LEAD
    hd = hd.cut(cq.Workplane("XY").workplane(offset=zb - 0.2).rect(w + 0.4, w + 0.4)
                .workplane(offset=HEAD_LEAD + 0.2).rect(HEAD_IN, HEAD_IN).loft(combine=True))
    for x, y in PROBES.values():
        hd = hd.cut(block(b.SQ, b.SQ, PROBE_POCKET + 0.01, x, y, -0.01))                    # 접점 자리
        hd = hd.cut(tab_slot(x, y, 0, -0.01, PROBE_POCKET + 0.01))
        hd = hd.cut(cyl(4.0, HEAD_TOP + 1, x + b.TAB_HOLE, y, -0.5))                          # 전선 구멍 (위로)
    hd = hd.cut(cyl(ROD_THREAD + 0.4, HEAD_TOP + 1, 0, 0, -0.5))                             # 로드 나사 구멍
    hd = hd.cut(hexcut(NUT8_AF + 0.3, NUT8_H + 0.5, 0, 0, -0.01))                             # 아래 너트 자리 (천장 쪽)
    return hd.cut(cyl(GUIDE_ROD_D + 0.6, 12.0, EAR_X, 0, HEAD_TOP - 11.0))                    # 가이드 봉 구멍


def make_cylinder():
    """실린더 · 로드 · 너트 2개 · 가이드 봉 (참고 형상, 기존 설비). 원점 = 머리 천장 가운데."""
    zt = HEAD_TOP
    rod = cyl(ROD_THREAD, zt + NUT8_H - 0.6, 0, 0, 0.6)                                         # 로드 끝 나사 (천장 밑으로 안 나옴)
    nuts = hexnut(NUT8_AF, NUT8_H, ROD_THREAD).translate((0, 0, 0.2)).union(
        hexnut(NUT8_AF, NUT8_H, ROD_THREAD).translate((0, 0, zt)))
    body = cyl(ROD_D, ROD_OUT, 0, 0, zt + NUT8_H).union(cyl(CYL_D, CYL_L, 0, 0, zt + NUT8_H + ROD_OUT))
    guide = cyl(GUIDE_ROD_D, CYL_L + ROD_OUT + 20.0, EAR_X, 0, zt - 16.0)
    return union_all([rod, nuts, body, guide])


def make_conveyor(axis="y"):
    """컨베이어 (참고 형상): 벨트 · 양쪽 가이드 · 스토퍼. axis 'y' = 흐름 +Y (C · C2), 'x' = 흐름 +X (C3). 지그 밑면 = z −JIG_T."""
    z0 = -b.JIG_T
    xb = (BELT_W + BELT_GAP) / 2
    parts = [block(BELT_W, BELT_L, BELT_T, sx * xb, 0, z0 - BELT_T) for sx in (-1, 1)]
    parts += [block(16.0, BELT_L, 20.0, sx * (RAIL_IN / 2 + 8.0), 0, z0 - BELT_T - 4.0) for sx in (-1, 1)]
    parts.append(block(16.0, 8.0, 10.0, 0, b.JIG / 2 + 4.2, z0 - BELT_T - 4.0))              # 측정 스토퍼
    c = union_all(parts)
    return c if axis == "y" else c.rotate((0, 0, 0), (0, 0, 1), -90)


def make_liner():
    """C3 폭 맞춤 덧판 (출력, 2장 중 +Y 쪽 1장). 컨베이어 가이드 안쪽 면에 붙여 측정 자리에서 지그를 한쪽 0.3으로 잡는다.
    들어오는 쪽(−X) 끝은 비스듬해서 지그가 걸리지 않는다. 원점 = 팩 가운데, 흐름 +X."""
    yi, yo = LINER_IN / 2, RAIL_IN / 2
    z0, z1 = LINER_Z
    return (cq.Workplane("XY").workplane(offset=z0)
            .polyline([(LINER_X0, yo), (LINER_X0 + LINER_LEAD, yi), (LINER_X1, yi), (LINER_X1, yo)]).close()
            .extrude(z1 - z0).edges("|Z").fillet(0.8))


def make_ptc():
    """1812 PTC 퓨즈 (참고 형상): (몸통, 양 끝 전극). 원점 = 가운데 밑면, 길이 방향 = Y. A–D 두 탭 끝 위에 얹어 납땜."""
    body = block(PTC_W, PTC_L - 2 * PTC_END, PTC_T, 0, 0, 0)
    ends = union_all([block(PTC_W, PTC_END, PTC_T, 0, s_ * (PTC_L - PTC_END) / 2, 0) for s_ in (-1, 1)])
    return body, ends


def make_old_probe():
    """기존 측정 접점 한 개 (참고, 사진 어림): 원뿔 스프링 + 고리 + M4 나사 + 너트 2개.
    원점 = 스프링 축, z는 팩 밑면 기준 높이 그대로 (실린더 끝까지 내렸을 때)."""
    r_top, r_tip = OLD_SPRING_R
    z = Z_OLD_TIP + 0.02
    spring = cone(r_tip, r_top, OLD_SPRING_LEN - 0.02, 0, 0, z)
    ring = cyl(2 * r_top + 0.4, OLD_RING_T, 0, 0, Z_OLD_TIP + OLD_SPRING_LEN)
    nut_lo = hexnut(OLD_NUT_AF, OLD_NUT_H, OLD_SCREW_D).translate((0, 0, Z_BRK - OLD_NUT_H))
    nut_hi = hexnut(OLD_NUT_AF, OLD_NUT_H, OLD_SCREW_D).translate((0, 0, Z_BRK + BRK_T))
    screw = cyl(OLD_SCREW_D, (Z_BRK + BRK_T + OLD_NUT_H + 2.0) - (Z_OLD_TIP + 4.0), 0, 0, Z_OLD_TIP + 4.0)
    return union_all([spring, ring, nut_lo, nut_hi, screw])


def make_old_bracket():
    """기존 검은 브래킷 + 전압계 (참고, 사진 어림). 가로 판에 나사 구멍 2개, 뒤쪽 세로 판이 실린더 판에 붙음."""
    xc = h
    plate = rbox(30.0, 52.0, BRK_T, 3.0, xc, 0, Z_BRK)
    plate = plate.cut(union_all(cyl(OLD_SCREW_D + 0.4, BRK_T + 2, x, y, Z_BRK - 1) for x, y in OLD_PROBES.values()))
    web = block(6.0, 52.0, 26.0, xc + 12.0, 0, Z_BRK + BRK_T - 0.01)
    meter = block(10.0, 26.0, 16.0, xc + 20.0, 0, Z_BRK + 6.0)                # 3자리 전압계 (크기 모름)
    return union_all([plate, web, meter])


def make_old_cylinder():
    """기존 실린더 (참고, 사진 어림): SMC 2축 가이드형. 끝판 + 로드 2개 + 몸통. 크기는 모름."""
    xc = h + 12.0
    zp = Z_BRK + BRK_T + 26.0
    plate = block(16.0, 60.0, 8.0, xc, 0, zp - 0.01)
    rods = union_all(cyl(8.0, 24.0, xc, y, zp + 8.0 - 0.01) for y in (-17.0, 17.0))
    body = block(30.0, 64.0, 46.0, xc, 0, zp + 32.0 - 0.02)
    return union_all([plate, rods, body])


# ═════════════════════ 배치 ═════════════════════
GROUPS = {
    "top": ("① 위 접점판", b.PLATE_COLOR, True, "출력"),
    "lid": ("② 뚜껑 몸통", (0.62, 0.72, 0.84), True, "출력"),
    "body": ("③ 본체", (0.87, 0.83, 0.75), True, "출력"),
    "bottom": ("④ 아래 접점판 (팩 바닥)", b.PLATE_COLOR, True, "출력"),
    "cells": ("18650 셀", (0.82, 0.27, 0.23), False, "구매"),
    "ct_top": ("위 접점 (A–D 짝 · B · C)", (0.80, 0.80, 0.76), False, "구매"),
    "ct_bot": ("아래 접점 (A–B · D–C 짝)", (0.80, 0.80, 0.76), False, "구매"),
    "w_pack": ("잇는 선 (팩 안)", b.GREEN, False, "직접 납땜"),
    "ptc": ("PTC 퓨즈 1812 (A–D 사이)", (0.22, 0.27, 0.36), False, "구매"),
    "magnets": ("자석 Ø8×3", (0.80, 0.36, 0.36), False, "구매"),
    "screws": ("바닥 나사 M3 접시머리", (0.30, 0.32, 0.35), False, "구매"),
    "screws_lid": ("뚜껑 나사 M3 · C3 자석 나사", (0.30, 0.32, 0.35), False, "구매"),
    "jig": ("지그: 알루미늄 판 (가공 없음)", (0.78, 0.80, 0.83), True, "기존"),
    "guide": ("지그 받침틀 (v10과 같음)", (0.93, 0.62, 0.25), False, "출력"),
    "jigpins": ("받침틀 나사 M4 · 너트", (0.30, 0.32, 0.35), False, "구매"),
    "conveyor": ("컨베이어 · 스토퍼 (참고)", (0.34, 0.35, 0.38), True, "기존"),
    "head": ("측정 머리", (0.25, 0.42, 0.62), True, "출력"),
    "probes": ("측정 접점 (남는 5201 2개)", (0.90, 0.75, 0.25), False, "보유"),
    "w_probe": ("측정 배선 → INA226", b.RED, False, "직접 납땜"),
    "cylinder": ("실린더 · 너트 · 가이드 봉 (참고)", (0.70, 0.72, 0.75), True, "기존"),
    "tool": ("공구: 접점 짝 납땜 지그 (C2 · C3)", (0.55, 0.45, 0.70), False, "출력"),
    "steel": ("C3 철 조각: M5 육각너트 (강 · 아연도금)", (0.56, 0.58, 0.62), False, "구매"),
    "liner": ("C3 폭 맞춤 덧판 2장", (0.36, 0.66, 0.52), True, "출력"),
    "gauge": ("시험 조각 (셀 구멍 3 + 너트 · 자석 · 핀 자리)", (0.55, 0.45, 0.70), True, "출력"),
    "oldprobe": ("기존 원뿔 스프링 · 나사 (P+ · P−)", (0.86, 0.76, 0.36), False, "기존"),
    "oldhead": ("기존 검은 브래킷 · 전압계 (사진 어림)", (0.16, 0.16, 0.18), True, "기존"),
    "oldcyl": ("기존 실린더 SMC 2축 (사진 어림)", (0.72, 0.74, 0.77), True, "기존"),
}
STATION = ("jig", "guide", "jigpins", "conveyor", "head", "probes", "w_probe", "cylinder", "tool",
           "liner", "oldprobe", "oldhead", "oldcyl", "gauge")
EXPLODE = {"cylinder": 150, "head": 118, "probes": 118, "w_probe": 118, "top": 88, "ct_top": 78, "w_top": 78,
           "lid": 64, "lidscrew": 50, "mag_lid": 56, "cell": 38, "mag_body": 26, "body": 18, "ct_bot": 8,
           "w_bot": 8, "bottom": 0, "m3": -16, "guide": -30, "jig": -46, "m4": -60, "nut4": -30, "conveyor": -70, "tool": 0,
           "magscrew": 46, "liner": -70, "oldprobe": 118, "oldhead": 118, "oldcyl": 150}
N_COL, S_COL = (0.80, 0.36, 0.36), (0.36, 0.46, 0.80)


VARIANTS = ("c", "c2", "c3", "c3r") + V5


def placements(variants=VARIANTS):
    """variants에 든 안만 배치한다. sc = 그 부품이 보이는 안 목록."""
    items = []
    variants = tuple(variants)

    def add(name, key, shape, group, pos=(0, 0, 0), rx=0, rz=0, color=None, ex=0, kind="ref", sc=None):
        scs = [sc] if isinstance(sc, str) else list(sc or variants)
        scs = [v for v in scs if v in variants]
        if not scs:
            return
        items.append(dict(name=name, key=key, shape=shape, pos=pos, rx=rx, rz=rz, group=group,
                          color=color or GROUPS[group][1], ex=ex, kind=kind, sc=scs))

    E = EXPLODE
    mag, magc, nut5, mscr = magnet(), magnet_csk(), hexnut(NUT5_AF, NUT5_H, NUT5_HOLE), m3_csk_l(MAGSCREW_L)
    for v in variants:                                                  # 안마다 다른 팩 부품
        add(f"bottom_{v}", f"bottom_{v}", make_bottom(v), "bottom", ex=E["bottom"], kind="print", sc=v)
        add(f"body_{v}", f"body_{v}", make_body(v), "body", (0, 0, BOT_T), ex=E["body"], kind="print", sc=v)
        add(f"lid_{v}", f"lid_{v}", make_lid(v), "lid", (0, 0, Z_LID), ex=E["lid"], kind="print", sc=v)
        add(f"top_{v}", f"top_{v}", make_top(v), "top", (0, 0, Z_TP), ex=E["top"], kind="print", sc=v)
        m3, mp = m3_csk(), m3_pan()
        for i, (x, y) in enumerate(C_BOT_SCREWS if v == "c" else C2_BOT_SCREWS):
            add(f"m3_{v}_{i}", "m3", m3, "screws", (x, y, BOT_SINK), ex=E["m3"], sc=v)
        for i, (x, y) in enumerate(lid_screws(v)):
            add(f"m3lid_{v}_{i}", "m3lid", mp, "screws_lid", (x, y, Z_TP - (b.LID_SCREW_L - lid_engage(v))),
                ex=E["lidscrew"], sc=v)
        if v in V5:                                                     # 위 접점판을 위에서 조이는 접시머리 2개
            for i, (x, y) in enumerate(TOP_CSK5):
                add(f"m3top_{v}_{i}", "m3top", m3_csk_l(TOPSCREW5_L), "screws_lid", (x, y, TOTAL_H - TOP_CSK_SINK5), rx=180,
                    ex=E["top"] + 14, sc=v)
        for i, (x, y) in enumerate(b.CORNERS):
            if v == "v5m":                                              # 자석 위아래: 본체에도 접시 자석(접시 면이 위) + 나사
                zb = Z_LID - MAG_BODY_REC5
                add(f"mag_body_{v}_{i}", "magnet_csk", magc, "magnets", (x, y, zb), rx=180, ex=E["mag_body"], color=N_COL, sc=v)
                add(f"magscrew_body_{v}_{i}", "magscrew", mscr, "screws_lid", (x, y, zb), rx=180, ex=E["mag_body"] + 6, sc=v)
            elif v in V3 or v in V5:                                    # 본체 = 철 너트 (윗면에 맞춤), 뚜껑 = 접시 자석 + M3×8
                add(f"nut5_{v}_{i}", "nut5", nut5, "steel", (x, y, Z_LID - NUT5_H), rz=nut_angle(x, y), ex=E["mag_body"], sc=v)
            if v in V3 or v in V5:
                add(f"mag_lid_{v}_{i}", "magnet_csk", magc, "magnets", (x, y, Z_LID + 0.05), ex=E["mag_lid"], color=S_COL, sc=v)
                add(f"magscrew_{v}_{i}", "magscrew", mscr, "screws_lid", (x, y, Z_LID + 0.05), ex=E["magscrew"], sc=v)
                continue
            add(f"mag_body_{v}_{i}", "magnet", mag, "magnets", (x, y, Z_LID - b.MAG_SEAT), ex=E["mag_body"], color=N_COL, sc=v)
            add(f"mag_lid_{v}_{i}", "magnet", mag, "magnets", (x, y, Z_LID + b.MAG_SEAT - b.MAG_H), ex=E["mag_lid"],
                color=S_COL, sc=v)

    spring, button, cel = contact_real(True), contact_real(False), cell()
    OLDV = [v for v in variants if v not in V5]                         # 내 모델 계열
    NEWV = [v for v in variants if v in V5]                             # PRINT_v5 계열
    for s, (x, y) in SLOTS.items():                                     # 두 안에서 같은 부품
        up = UP_PLUS[s]
        if up:
            add(f"cell_{s}", "cell", cel, "cells", (x, y, FACE_BOT + b.SPRING_WORK), color=(0.82, 0.27, 0.23), ex=E["cell"], sc=OLDV)
        else:
            add(f"cell_{s}", "cell", cel, "cells", (x, y, FACE_BOT + b.BUTTON_H - b.CT_T + b.CELL_L), rx=180,
                color=(0.18, 0.40, 0.79), ex=E["cell"], sc=OLDV)
        add(f"ct_bot_{s}", "ct_spring" if up else "ct_button", spring if up else button, "ct_bot",
            (x, y, Z_BOT_BACK), rz=BOT_TAB[s], ex=E["ct_bot"], sc=OLDV)
        for nm, scs, tabs in ((f"ct_top_{s}_c", ["c", "c2"], TOP_TAB), (f"ct_top_{s}", list(V3), TOP_TAB3)):
            same = TOP_TAB[s] == TOP_TAB3[s]                                # A · D는 내 모델 계열 모든 안에서 같음
            if same:
                nm, scs = f"ct_top_{s}", OLDV
            add(nm, "ct_button" if up else "ct_spring", button if up else spring, "ct_top",
                (x, y, Z_LID_TAB), rx=180, rz=tabs[s], ex=E["ct_top"], sc=scs)
            if same:
                break                                                       # C3 계열만 B · C 탭이 바깥쪽이라 따로 둠
    if NEWV:                # PRINT_v5 계열: 아래 접점 자리가 0.4 얕다 → 아래 접점과 − 위 셀이 0.4 높고 스프링이 그만큼 더 눌린다
        dz = BOT_LIFT5
        spring5 = contact_real(True, spring_len=b.SPRING_WORK - dz)
        for s, (x, y) in SLOTS.items():
            up = UP_PLUS[s]
            if up:
                add(f"cell_{s}_5", "cell", cel, "cells", (x, y, FACE_BOT + b.SPRING_WORK), color=(0.82, 0.27, 0.23), ex=E["cell"], sc=NEWV)
            else:
                add(f"cell_{s}_5", "cell", cel, "cells", (x, y, FACE_BOT + dz + b.BUTTON_H - b.CT_T + b.CELL_L), rx=180,
                    color=(0.18, 0.40, 0.79), ex=E["cell"], sc=NEWV)
            add(f"ct_bot_{s}_5", "ct_spring5" if up else "ct_button", spring5 if up else button, "ct_bot",
                (x, y, Z_BOT_BACK + dz), rz=BOT_TAB[s], ex=E["ct_bot"], sc=NEWV)
            add(f"ct_top_{s}_5", "ct_button" if up else "ct_spring5", button if up else spring5, "ct_top",
                (x, y, Z_LID_TAB), rx=180, rz=TOP_TAB[s], ex=E["ct_top"], sc=NEWV)
        add("w_ad_5", "w_ad", staple(tab_hole("A", TOP_TAB), tab_hole("D", TOP_TAB), Z_LID_TAB), "w_pack", ex=E["w_top"], sc=NEWV)
        add("w_ab_5", "w_ab", staple_down(tab_hole("A", BOT_TAB), tab_hole("B", BOT_TAB), Z_BOT_BACK), "w_pack", (0, 0, dz), ex=E["w_bot"], sc=NEWV)
        add("w_dc_5", "w_dc", staple_down(tab_hole("D", BOT_TAB), tab_hole("C", BOT_TAB), Z_BOT_BACK), "w_pack", (0, 0, dz), ex=E["w_bot"], sc=NEWV)
    add("w_ad", "w_ad", staple(tab_hole("A", TOP_TAB), tab_hole("D", TOP_TAB), Z_LID_TAB), "w_pack", ex=E["w_top"], sc=["c", "c2"])
    pb, pe = make_ptc()                                                 # C3 계열: A–D 사이는 연결선 대신 PTC 퓨즈
    add("ptc_ad", "ptc_body", pb, "ptc", (-h, 0, Z_LID_TAB + 0.02), ex=E["w_top"], sc=list(V3))
    add("ptc_ad_end", "ptc_end", pe, "ptc", (-h, 0, Z_LID_TAB + 0.02), color=(0.80, 0.80, 0.82), ex=E["w_top"], sc=list(V3))
    add("w_ab", "w_ab", staple_down(tab_hole("A", BOT_TAB), tab_hole("B", BOT_TAB), Z_BOT_BACK), "w_pack", ex=E["w_bot"], sc=OLDV)
    add("w_dc", "w_dc", staple_down(tab_hole("D", BOT_TAB), tab_hole("C", BOT_TAB), Z_BOT_BACK), "w_pack", ex=E["w_bot"], sc=OLDV)

    CC, ALL, V3X = ["c", "c2"], list(VARIANTS), list(V3) + list(V5)
    add("jig", "jig", make_jig(), "jig", ex=E["jig"], sc=ALL)
    add("guide", "guide", make_guide(), "guide", ex=E["guide"], kind="print", sc=ALL)
    m4, n4 = m4_csk(), hexnut(b.NUT4_AF, b.NUT4_H, 4.0)
    for i, (x, y) in enumerate(b.JIG_OUTERS):
        add(f"m4_{i}", "m4", m4, "jigpins", (x, y, -b.JIG_T), ex=E["m4"], sc=ALL)
        add(f"nut4_{i}", "nut4", n4, "jigpins", (x, y, b.GUIDE_H - b.GUIDE_NUT_DEPTH), ex=E["nut4"], color=(0.62, 0.64, 0.67), sc=ALL)
    add("conveyor", "conveyor", make_conveyor("y"), "conveyor", ex=E["conveyor"], sc=CC)
    add("conveyor_x", "conveyor_x", make_conveyor("x"), "conveyor", ex=E["conveyor"], sc=V3X)
    add("head", "head", make_head(), "head", (0, 0, Z_CEIL), ex=E["head"], kind="print", sc=CC)
    add("cylinder", "cylinder", make_cylinder(), "cylinder", (0, 0, Z_CEIL), ex=E["cylinder"], sc=CC)
    probe = contact(True, spring_len=PROBE_LEN)
    zf = TOTAL_H - BACK_DEPTH + PROBE_LEN + b.CT_T                        # 측정 접점 판 뒷면 (머리 안)
    zt = Z_CEIL + HEAD_TOP
    for k, (x, y) in PROBES.items():
        add(f"probe_{k}", "probe", probe, "probes", (x, y, zf), rx=180, ex=E["probes"], sc=CC)
        xh = x + b.TAB_HOLE
        w = union_all([tube([(xh, y, zf + 0.3), (xh, y, zt + 5.0), (xh + 8.0, y * 0.85, zt + 11.0), (xh + 24.0, y * 0.75, zt + 13.0)], 1.6),
                       ball((xh, y, zf + 0.3), 0.8)])
        add(f"w_probe_{k}", f"w_probe_{k}", w, "w_probe", color=b.RED if k == "P+" else b.WHITE, ex=E["w_probe"], sc=CC)

    # C3: 기존 측정 스테이션 그대로 + 폭 맞춤 덧판
    op = make_old_probe()
    for k, (x, y) in OLD_PROBES.items():
        add(f"oldprobe_{k}", "oldprobe", op, "oldprobe", (x, y, 0), ex=E["oldprobe"], sc=V3X)
    add("oldhead", "oldhead", make_old_bracket(), "oldhead", ex=E["oldhead"], sc=V3X)
    add("oldcyl", "oldcyl", make_old_cylinder(), "oldcyl", ex=E["oldcyl"], sc=V3X)
    ln = make_liner()
    add("liner_L", "liner", ln, "liner", ex=E["liner"], kind="print", sc=V3X)
    add("liner_R", "liner_r", ln.mirror("XZ"), "liner", ex=E["liner"], kind="print", sc=V3X)
    add("gauge", "gauge", make_gauge(), "gauge", GAUGE_POS, ex=E["tool"], kind="print", sc=V3)

    sx0, sy0, sz0 = SJ_POS
    TS = ["c2", "c3", "c3r"]
    add("solder_jig", "solder_jig", make_solder_jig(), "tool", SJ_POS, ex=E["tool"], kind="print", sc=TS)
    zj = sz0 + SJ_T - 1.1 + b.CT_T                                      # 지그 위 접점 판 뒷면 (앞면이 아래)
    add("sj_spring", "ct_free", contact_real(True, spring_len=b.SPRING_FREE), "tool", (sx0 - h, sy0, zj), rx=180, rz=0,
        color=GROUPS["ct_top"][1], ex=E["tool"], sc=TS)
    add("sj_button", "ct_button", button, "tool", (sx0 + h, sy0, zj), rx=180, rz=180, color=GROUPS["ct_top"][1], ex=E["tool"], sc=TS)
    add("sj_wire", "sj_wire", staple((sx0 - h + b.TAB_HOLE, sy0), (sx0 + h - b.TAB_HOLE, sy0), zj), "tool", color=b.GREEN,
        ex=E["tool"], sc=TS)
    return items


NETS = {
    "P+ (C 위 · 측정 접점)": ["ct_top_C", "ct_top_C_c", "ct_top_C_5", "probe_P+", "w_probe_P+", "oldprobe_P+"],
    "P− (B 위 · 측정 접점)": ["ct_top_B", "ct_top_B_c", "ct_top_B_5", "probe_P-", "w_probe_P-", "oldprobe_P-"],
    "A–D (뚜껑)": ["ct_top_A", "ct_top_D", "w_ad", "ct_top_A_5", "ct_top_D_5", "w_ad_5", "ptc_ad", "ptc_ad_end"],
    "A–B (아래)": ["ct_bot_A", "ct_bot_B", "w_ab", "ct_bot_A_5", "ct_bot_B_5", "w_ab_5"],
    "D–C (아래)": ["ct_bot_D", "ct_bot_C", "w_dc", "ct_bot_D_5", "ct_bot_C_5", "w_dc_5"],
}
FLOATING = {
    "바닥 · 뚜껑 나사 M3": ["m3_", "m3lid_", "m3top_"], "받침틀 나사 M4 · 너트": ["m4_", "nut4_"],
    "지그 (알루미늄)": ["jig"], "자석 · 자석 나사": ["mag_", "magscrew_"], "실린더 · 너트 · 가이드 봉": ["cylinder"],
    "C3 철 너트 M5": ["nut5_"], "기존 실린더 (금속)": ["oldcyl"],
}
