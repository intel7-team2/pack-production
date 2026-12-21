"""조립 쉬운 두 안(1안 끼우고 조이기 · 2안 나사 바로 박기) 시뮬레이터 (2026-12-12 밤)
    python build_grip_easy_1212.py  → ../그리퍼손가락_조립쉬운_1안2안_시뮬레이터_1212.html
틀: viewer_grip_sim_template.html (위 버튼으로 안 바꾸기 · 다는 순서 · 구멍 맞춤 막대 · 두 안 비교)
출력용 파일은 만들지 않는다 (확정 뒤).
"""
import json
from pathlib import Path

import cadquery as cq

import pack_model as b
import pack_v7 as v
import build_v7mag as mg
import jig_v7 as j
import grip_v2 as g2
import grip_v3 as g3
import grip_v4 as g4
import grip_easy as e
from build_v7 import located
from build_viewer import mesh_blob

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "그리퍼손가락_조립쉬운_1안2안_시뮬레이터_1212.html"
PB, X = e.PB, e.X


def main():
    ck = e.checks()
    pt = e.parts()
    print(ck)
    for k, val in pt.items():
        print(k, val)
    g_long1, g_short1 = pt["e1_long"]["est_g"], pt["e1_short"]["est_g"]
    g_long2, g_short2 = pt["e2_long"]["est_g"], pt["e2_short"]["est_g"]
    ALU, WHITE, JIGC = (0.78, 0.80, 0.83), (0.93, 0.93, 0.92), (0.86, 0.85, 0.80)
    ORG, HW, PADC = (0.95, 0.60, 0.20), (0.58, 0.60, 0.65), (0.15, 0.15, 0.16)

    def cutter(y):           # 오른쪽(x > 0)에서 y보다 앞쪽을 잘라냄 → 나사 줄 단면이 보임
        return cq.Workplane("XY").box(200, 200, 400, centered=False).translate((0, -200 + y, -50)).val()
    c1, c2 = cutter(e.CL_Y), cutter(e.PITCH / 2)
    R1 = lambda s: s.mirror("YZ").cut(c1)
    R2 = lambda s: s.mirror("YZ").cut(c2)
    V = lambda w: w.val() if hasattr(w, "val") else w

    pl = g4.plate_real().val()
    parts = [  # (key, 묶음, 형상, 색, 나타나는 단계, 이 단계까지만, 움직임 묶음, 안)
        ("pallet", "base", b.make_jig().val(), ALU, 4, 0, None, 0), ("guide", "base", j.make_guide_v7().val(), JIGC, 4, 0, None, 0),
        ("body_g", "grip", g3.body(PB).val(), ALU, 1, 0, None, 0),
        ("jaw_l", "grip", g3.jaw_left(PB).val(), ALU, 1, 0, None, 0), ("jaw_r", "grip", g3.jaw_left(PB).val().mirror("YZ"), ALU, 1, 0, None, 0),
        ("cap_l", "grip", g4.caps().val(), HW, 1, 0, None, 0), ("cap_r", "grip", g4.caps().val().mirror("YZ"), HW, 1, 0, None, 0),
        ("plate_l", "plate", pl, WHITE, 1, 0, None, 0),
        ("plate_r1", "plate", R1(pl), WHITE, 1, 0, None, 1), ("plate_r2", "plate", R2(pl), WHITE, 1, 0, None, 2),
    ]
    # ── 1안 ──
    f1l, f1s = e.f1(True).val(), e.f1(False).val()
    p1l, p1s = e.pad(True, e.W1).val(), e.pad(False, e.W1).val()
    nuts1 = e.nut1(1).val().fuse(e.nut1(-1).val())
    s1P, s1M = e.screw1(1).val(), e.screw1(-1).val()
    hw1 = nuts1.fuse(s1P).fuse(s1M)
    parts += [
        ("f1l_l", "fin", f1l, ORG, 1, 4, "fL1", 1), ("p1l_l", "pad", p1l, PADC, 1, 4, "fL1", 1),
        ("n1_l", "hw", nuts1, HW, 1, 4, "n1", 1), ("s1P_l", "hw", s1P, HW, 1, 4, "s1P", 1), ("s1M_l", "hw", s1M, HW, 1, 4, "s1M", 1),
        ("f1l_r", "fin", R1(f1l), ORG, 3, 4, None, 1), ("p1l_r", "pad", R1(p1l), PADC, 3, 4, None, 1),
        ("n1_r", "hw", R1(e.nut1(1).val()), HW, 3, 4, None, 1), ("s1_r", "hw", R1(s1P), HW, 3, 4, "rs1", 1),
        ("f1s_l", "fin", f1s, ORG, 5, 0, "fS1", 1), ("p1s_l", "pad", p1s, PADC, 5, 0, "fS1", 1), ("hw1s_l", "hw", hw1, HW, 5, 0, "fS1", 1),
        ("f1s_r", "fin", R1(f1s), ORG, 5, 0, None, 1), ("p1s_r", "pad", R1(p1s), PADC, 5, 0, None, 1), ("hw1s_r", "hw", R1(hw1), HW, 5, 0, None, 1),
    ]
    # ── 2안 ──
    f2l, f2s = e.f2(True).val(), e.f2(False).val()
    p2l, p2s = e.pad(True, e.W2).val(), e.pad(False, e.W2).val()
    s2P, s2M = e.screw2(1).val(), e.screw2(-1).val()
    hw2 = s2P.fuse(s2M)
    parts += [
        ("f2l_l", "fin", f2l, ORG, 2, 4, "fL2", 2), ("p2l_l", "pad", p2l, PADC, 2, 4, "fL2", 2),
        ("s2P_l", "hw", s2P, HW, 3, 4, "s2P", 2), ("s2M_l", "hw", s2M, HW, 3, 4, "s2M", 2),
        ("f2l_r", "fin", R2(f2l), ORG, 3, 4, None, 2), ("p2l_r", "pad", R2(p2l), PADC, 3, 4, None, 2), ("s2_r", "hw", R2(s2P), HW, 3, 4, None, 2),
        ("f2s_l", "fin", f2s, ORG, 5, 0, "fS2", 2), ("p2s_l", "pad", p2s, PADC, 5, 0, "fS2", 2), ("hw2s_l", "hw", hw2, HW, 5, 0, "fS2", 2),
        ("f2s_r", "fin", R2(f2s), ORG, 5, 0, None, 2), ("p2s_r", "pad", R2(p2s), PADC, 5, 0, None, 2), ("hw2s_r", "hw", R2(hw2), HW, 5, 0, None, 2),
    ]
    # ── 팩 (앞오른쪽 1/4을 잘라 속이 보이게) ──
    pack = [it for it in mg.kind_items(v.pack_items("v7"), "s2") if it["role"] in ("bottom", "body", "lid", "top")]
    pc = cq.Workplane("XY").box(200, 200, 400, centered=False).translate((0, -200, -50)).val()
    for it in pack:
        parts.append((f"pack_{it['role']}", "pack", located(it).cut(pc), tuple(it["color"]), 4, 0, None, 0))

    meshes, insts = {}, []
    for key, grp, shp, col, st, u, fg, o in parts:
        shp = V(shp)
        meshes[key] = mesh_blob(shp, 0.03 if grp in ("fin", "pad", "hw") else 0.06, 0.3)
        bb = shp.BoundingBox()
        d = {"m": key, "g": grp, "p": [0, 0, 0], "rx": 0, "rz": 0, "c": [round(c, 3) for c in col], "st": st,
             "bb": [round(w, 2) for w in (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)]}
        if u:
            d["u"] = u
        if fg:
            d["fg"] = fg
        if o:
            d["o"] = o
        insts.append(d)

    groups = [{"id": "base", "label": "팔레트 + 받침틀 v7", "color": list(JIGC), "shell": False},
              {"id": "pack", "label": "4셀 팩 v7 (앞쪽은 잘라 보임)", "color": [0.80, 0.76, 0.66], "shell": True},
              {"id": "grip", "label": "그리퍼 몸통 · 조 · 육각 나사 (사진 어림)", "color": list(ALU), "shell": False},
              {"id": "plate", "label": "흰 판", "color": list(WHITE), "shell": False},
              {"id": "fin", "label": "손가락 (출력)", "color": list(ORG), "shell": True},
              {"id": "pad", "label": "고무 패드", "color": list(PADC), "shell": False},
              {"id": "hw", "label": "나사 · 너트", "color": list(HW), "shell": False}]
    T = lambda yaw, pitch, dist, tg: {"yaw": yaw, "pitch": pitch, "dist": dist, "target": [round(a, 2) for a in tg]}
    wide = T(-40, 16, 330, (0, 0, 60))
    low_cam = T(-62, 26, 200, (-41, 0, PB - 31))
    out_cam = T(-62, 16, 190, (-41, 0, PB - 8))
    scr_cam = T(-96, 8, 140, (-44, 0, PB + 4))
    cut1 = dict(T(7, 6, 105, (41, e.CL_Y, PB + 8)), at=1650)
    cut2 = dict(T(7, 6, 105, (40, e.PITCH / 2, PB + 5)), at=1650)
    short_cam = T(-62, 14, 190, (-36, 0, PB - 2))
    hole_cam = T(-92, 6, 120, (-41, -12, PB - 1))
    D_ = -26.0
    up = lambda: [[0, 0, D_, 0], [300, 0, D_, 0], [1400, 0, 0, 0]]
    R_OUT = 0.7                                       # 1안 나사를 걸어 둔 상태: 끝이 판 홈보다 0.1 바깥 (조인 자리보다 0.7 바깥)
    tags1, tags2 = [], []
    tag = lambda lst, w, t, k, t0=300, fg=None, t1=None: lst.append({k_: v_ for k_, v_ in (("p", [round(a, 2) for a in w]), ("t", t), ("k", k), ("t0", t0), ("fg", fg), ("t1", t1)) if v_ is not None})
    TOPZ = e.TOP
    # 1안 이름표
    tag(tags1, (X(11.4), e.CL_Y, TOPZ + 3), "너트를 위 홈에 떨어뜨림", 1, 200, "fL1", 1500)
    tag(tags1, (X(17.5), -e.CL_Y, PB + e.CL_Z - 5), "나사는 몇 바퀴만 걸어 둠", 1, 1700, "fL1")
    tag(tags1, (X(7.2), -12, TOPZ + 1), "홈 입구가 비스듬함", 2, 100, "fL1")
    tag(tags1, (X(10.5), 0, PB - 3), "턱 = 높이 기준", 2, 1500)
    tag(tags1, (X(7.2), -23, PB + 12), "옆 벽 = 가운데 맞춤", 2, 1700)
    tag(tags1, (X(18), -e.CL_Y, PB + e.CL_Z + 4.5), "드라이버로 조임", 3, 300, None, 1600)
    tag(tags1, (33 + 9.5, e.CL_Y, PB + e.CL_Z + 3.5), "나사 끝이 판을 누름", 3, 2300)
    tag(tags1, (33 + 3, e.CL_Y, PB + 4), "안쪽 벽", 3, 2500)
    tag(tags1, (X(8.5) - 2, 0, PB + 32), "흰 판 바깥 83.0 (센서 그대로)", 4, 300)
    tag(tags1, (X(4), -20, e.SHORT_BOT + 3), "짧은 손가락 (뚜껑만)", 5, 1300, "fS1")
    # 2안 이름표
    tag(tags2, (X(8.5) - 1, -e.PITCH / 2 + 6, PB + 4.2), "판 아래 끝 → 구멍 가운데 9.2", 1, 300)
    tag(tags2, (X(9.4), 0, PB + 1.2), "턱 + 걸림 턱", 2, 1500, "fL2")
    tag(tags2, (X(12.5), -e.PITCH / 2, PB + e.H_NOM + 4), "기존 작은 나사", 3, 300, None, 1600)
    tag(tags2, (33 + 4, e.PITCH / 2, PB + e.H_NOM - 6), "밑구멍에 박힘", 3, 2300)
    tag(tags2, (X(8.5) - 2, 0, PB + 32), "흰 판 바깥 83.0 (센서 그대로)", 4, 300)
    tag(tags2, (X(4), -20, e.SHORT_BOT + 3), "짧은 손가락 (뚜껑만)", 5, 1300, "fS2")

    steps1 = [
        dict(t="작업대에서 — 너트 넣고 나사 걸어 두기", ms=2700, cam=low_cam,
             kf={"fL1": [[0, 0, D_, 0]], "n1": [[0, 0, D_ + 18, 0], [500, 0, D_ + 18, 0], [1300, 0, D_, 0]],
                 "s1P": [[0, 0, D_, -12], [1300, 0, D_, -12], [2500, -720, D_, -R_OUT]], "s1M": [[0, 0, D_, -12], [1300, 0, D_, -12], [2500, -720, D_, -R_OUT]]},
             d=["손: 두 손 + 십자 드라이버 (로봇에서 떼어 놓고 해도 됨)",
                "손가락 바깥 벽 위쪽 홈에 너트를 하나씩 떨어뜨립니다. 홈 바닥에서 저절로 나사 줄에 섭니다.",
                "바깥에서 나사를 넣어 너트에 몇 바퀴만 겁니다. 나사 끝이 판 홈 안으로 나오지 않을 만큼만.",
                "이제 너트는 못 빠지고 못 돕니다. 손가락 · 너트 · 나사가 한 덩어리입니다."]),
        dict(t="밑에서 밀어 올리기", ms=1700, cam=out_cam,
             kf={"fL1": up(), "n1": up(), "s1P": [[0, 0, D_, -R_OUT], [300, 0, D_, -R_OUT], [1400, 0, 0, -R_OUT]],
                 "s1M": [[0, 0, D_, -R_OUT], [300, 0, D_, -R_OUT], [1400, 0, 0, -R_OUT]]},
             d=["손: 한 손 (손가락을 쥐고 밀어 올림)",
                "흰 판 아래 끝이 손가락 홈에 들어가 턱에 닿을 때까지 밉니다. 홈 입구가 비스듬해서 쉽게 들어갑니다.",
                "높이는 턱이 정하고, 옆 벽이 가운데를 맞춥니다. 판 구멍 자리는 보지 않아도 됩니다."]),
        dict(t="받친 채 나사 2개 조이기", ms=3300, cam=scr_cam, cam2=cut1,
             kf={"s1P": [[0, 0, 0, -R_OUT], [300, 0, 0, -R_OUT], [1500, -540, 0, 0]], "s1M": [[0, 0, 0, -R_OUT], [300, 0, 0, -R_OUT], [1500, -540, 0, 0]],
                 "rs1": [[0, 0, 0, R_OUT], [1900, 0, 0, R_OUT], [2900, 0, 0, 0]]},
             d=["손: 한 손으로 받치고, 다른 손으로 드라이버",
                "나사를 조이면 끝이 흰 판을 안쪽 벽으로 눌러 붙입니다. 하나를 살짝 조이면 손을 놓아도 안 떨어집니다.",
                "오른쪽 손가락은 나사 줄에서 잘라 속을 보였습니다 — 나사 → 너트 → 흰 판 → 안쪽 벽 순서입니다."]),
        dict(t="팩 잡기", ms=1200, cam=wide, kf={},
             d=["두께가 v3와 같아서(5.3) 팩을 잡으면 흰 판 바깥이 83.0입니다. 닫힘 센서는 지금 자리 그대로입니다.",
                "뚜껑을 누르는 힘은 턱이 받고, 아래쪽을 세게 잡아 꺾이려는 힘은 나사 끝과 바깥 벽이 받습니다.",
                "긴 손가락은 본체까지 12 잡습니다."]),
        dict(t="짧은 손가락으로 바꿀 때", ms=1800, cam=short_cam, kf={"fS1": up()},
             d=["나사 2개를 몇 바퀴 풀고 손가락을 아래로 빼면 됩니다. 너트 · 나사는 손가락에 붙은 채로 나옵니다.",
                "짧은 손가락을 같은 방법으로 밀어 올리고 조입니다. 높이가 같아서 티칭은 그대로입니다.",
                "짧은 손가락 아래 끝은 뚜껑 아래 끝보다 2 위라, 본체 위에 덮을 때 본체에 안 닿습니다."]),
    ]
    steps2 = [
        dict(t="구멍 높이 — 검정 블록에서 읽음", ms=1200, cam=hole_cam, kf={},
             d=["손: 없음 (이미 잰 값)",
                "원래 검정 블록은 높이 18.4이고 구멍이 그 가운데에 있습니다. 블록 아래 끝은 판 아래 끝과 맞춰 달려 있었습니다.",
                "그래서 판 아래 끝 → 구멍 가운데 = 9.2. 맨 판 사진에서 재도 9.2, v3를 끼웠을 때 구멍이 위로 어긋난 것과도 맞습니다.",
                "밑구멍을 9.2로 뽑았습니다. '구멍 맞춤' 탭에서 값이 어긋나면 어떻게 되는지 볼 수 있습니다."]),
        dict(t="판 아래 끝을 턱에 얹고 판에 대기", ms=1700, cam=out_cam, kf={"fL2": up()},
             d=["손: 한 손 (손가락을 받침)",
                "턱과 바깥 걸림 턱 사이에 흰 판 아래 끝이 들어갑니다. 손가락이 앞뒤로 기울지 않습니다.",
                "아직 나사가 없어서 손을 놓으면 떨어집니다."]),
        dict(t="받친 채 나사 2개 박기", ms=3100, cam=scr_cam, cam2=cut2,
             kf={"s2P": [[0, 0, 0, -12], [200, 0, 0, -12], [1500, -720, 0, 0]], "s2M": [[0, 0, 0, -12], [200, 0, 0, -12], [1500, -720, 0, 0]]},
             d=["손: 한 손으로 받치고, 다른 손으로 드라이버",
                "판 바깥에서 기존 작은 나사를 판 구멍 → 밑구멍으로 박습니다(v1과 같은 나사 · 같은 방법).",
                "판 구멍으로 밑구멍이 보여서 맞추기 쉽습니다. 오른쪽 손가락은 나사 줄에서 잘라 속을 보였습니다."]),
        dict(t="팩 잡기", ms=1200, cam=wide, kf={},
             d=["두께가 v3와 같아서(5.3) 팩을 잡으면 흰 판 바깥이 83.0입니다. 닫힘 센서는 지금 자리 그대로입니다.",
                "뚜껑을 누르는 힘은 턱이 받고, 꺾이려는 힘은 나사 2개가 당겨서 받습니다(v1과 같음).",
                "긴 손가락은 본체까지 12 잡습니다."]),
        dict(t="짧은 손가락으로 바꿀 때", ms=1800, cam=short_cam, kf={"fS2": up()},
             d=["나사 2개를 풀고 바꿉니다. 짧은 손가락도 같은 밑구멍 높이로 뽑습니다.",
                "PLA에 나사산을 직접 내는 방식이라, 여러 번 풀었다 조이면 헐거워질 수 있습니다. 자주 바꾸면 1안이 낫습니다."]),
    ]
    off = "1안은 구멍을 안 써서 결과가 같음"
    opts = [
        dict(id=1, name="1안 · 끼우고 조이기", short="1안", final=4, done_cam=wide, steps=steps1, tags=tags1,
             desc="손가락 홈에 흰 판을 밀어 넣고 바깥 나사 2개로 조입니다. 판 구멍은 안 씁니다.",
             fit=[["t", ""], ["w", ""], ["h", off], ["p", off]],
             fitnote="위: 바깥에서 본 모습(판 구멍은 벽 뒤 점선). 아래: 나사 높이에서 위로 자른 단면. 판 두께 · 폭에 따라 들어가는지가 정해지고, 구멍 막대는 결과를 바꾸지 않습니다."),
        dict(id=2, name="2안 · 나사 바로 박기", short="2안", final=4, done_cam=wide, steps=steps2, tags=tags2,
             desc="v1처럼 판 구멍에 작은 나사 2개를 박습니다. 턱을 더해 높이를 판 아래 끝에 맞춥니다.",
             fit=[["h", ""], ["hp", ""], ["p", ""]],
             fitnote=f"색 원 = 나사, 점선 = 손가락 밑구멍, 회색 테두리 = 판 구멍. 턱이 판 아래 끝에 닿은 채로 나사가 판 구멍 안에 들어가는지 봅니다. 작은 나사(지름 약 2.6)는 판 구멍(3.7) 안에서 한쪽 {e.FIT_R}까지 비킬 수 있습니다. 밑구멍 9.2는 검정 블록(높이 18.4의 가운데)에서 읽은 값입니다. 실제가 8.65 ~ 9.75 안이면 들어가고, 그보다 낮으면 턱이 막습니다."),
    ]
    fit = {"s": {"h": {"t": "실제 판 구멍 높이", "n": "판 아래 끝 → 구멍 가운데 (검정 블록 18.4의 가운데 = 9.2)", "min": 7.0, "max": 10.5, "step": 0.05, "v": e.H_NOM},
                 "hp": {"t": "손가락 밑구멍 높이 (뽑을 값)", "n": "출력 파일 값 9.2", "min": 7.0, "max": 10.5, "step": 0.05, "v": e.H_NOM},
                 "p": {"t": "실제 구멍 사이", "n": "v1에서 맞은 값 28.4", "min": 27.6, "max": 29.2, "step": 0.05, "v": 28.4},
                 "t": {"t": "흰 판 두께", "n": "사진 값 3.2", "min": 2.6, "max": 4.2, "step": 0.05, "v": 3.2},
                 "w": {"t": "흰 판 폭", "n": "캘리퍼 38.4", "min": 37.4, "max": 40.4, "step": 0.1, "v": 38.4}},
           "g": {"u_in": e.U_IN, "pad": e.PAD, "slot1": round(e.SLOT1, 2), "u_ow0": round(e.U_OW0, 2), "u_ow1": round(e.U_OW1, 2), "u_boss": e.U_BOSS,
                 "boss_r": e.BOSS_R, "cl_y": e.CL_Y, "cl_z": e.CL_Z, "cl_len": e.CL_LEN, "n_u0": round(e.N1_U0, 2), "n_u1": round(e.N1_U1, 2),
                 "side_in": e.SIDE_IN, "w1": e.W1, "w2": e.W2, "top": 18.5, "pitch": e.PITCH, "hole": e.PLATE_HOLE, "scr": e.SCR_D,
                 "pilot": e.PILOT_D, "lip_h": e.LIP_H, "pw": e.PW, "fit_r": e.FIT_R}}
    open_w = round(105.3 + 2 * ck["out1"], 0)
    compare = [["다는 법", "밑에서 밀어 올리고, 바깥 나사 2개를 조임", "턱에 얹어 판에 대고, 판 바깥에서 나사 2개를 박음"],
               ["손 · 공구", "두 손 + 십자 드라이버", "두 손 + 십자 드라이버"],
               ["로봇 앞에서 따로 노는 부품", "없음 — 너트 · 나사는 작업대에서 미리 끼움", "작은 나사 2개 (v1과 같음)"],
               ["판 구멍 높이", "상관없음 — 구멍을 안 씀", "검정 블록에서 읽은 9.2로 뽑음"],
               ["높이 · 가운데 맞춤", "턱이 높이, 옆 벽이 가운데", "턱이 높이, 나사 2개가 가운데"],
               ["세게 잡을 때 꺾이는 힘", "나사 끝 + 바깥 벽이 받음", "나사 2개가 당겨서 받음 (v1과 같음)"],
               ["여러 번 바꿀 때", "쇠 너트라 괜찮음", "PLA 나사산이라 헐거워질 수 있음"],
               ["흰 판 바깥으로 더 나옴", f"나사 머리까지 약 {ck['out1']:.0f} (지금 v3는 약 3)", f"나사 머리 약 {ck['out2_head']:.0f} (v1과 같음)"],
               ["무게 (긴 / 짧은)", f"약 {g_long1:.0f} g / {g_short1:.0f} g", f"약 {g_long2:.0f} g / {g_short2:.0f} g"],
               ["닫힘 센서", "그대로 (83.0)", "그대로 (83.0)"]]
    checks = ["1안: M3 × 8 둥근머리 나사 4 · M3 너트 4 (손가락 2개분)가 있는지. 손으로 돌리는 손잡이 나사면 드라이버도 필요 없습니다.",
              f"1안: 다 열면 나사 머리끼리 폭이 약 {open_w:.0f}입니다. 매거진 · 옆 팩과 부딪히지 않는지.",
              "2안: 밑구멍 높이 9.2 = 검정 블록 18.4의 가운데. 달아 볼 때 턱이 판 아래 끝에 닿은 채 나사가 들어가는지 보기.",
              "2안: 기존 작은 나사 지름을 재기 (지금은 약 2.6으로 어림).",
              "두 안 모두 두께 5.3이라 닫힘 센서는 지금 자리(83.0) 그대로입니다.",
              "처음엔 짧은 손가락 1개만 뽑아 달아 보고, 맞으면 나머지를 뽑습니다."]
    cautions = [["흰 판:", "12-12 캘리퍼 폭 38.4, 12-11 사진 두께 3.2, 구멍 지름 3.7, 구멍 사이 28.4(v1에서 맞음), 구멍 높이 9.2(검정 블록 18.4의 가운데, 블록 아래 끝 = 판 아래 끝)."],
                ["작은 나사:", f"지름 약 2.6은 어림(재지 않음). 판 구멍 안에서 비킬 수 있는 {e.FIT_R}은 이 어림에서 나온 값."],
                ["힘:", f"판 아래 20 지점을 45 N(같은 형식 카탈로그)으로 미는 가장 나쁜 경우. 1안은 나사 끝(높이 {e.CL_Z:.0f})이 받아 한 개 약 {ck['react1_each']} N 누름, 2안은 나사(높이 9.2)가 당겨 한 개 약 {ck['react2_each']} N."],
                ["그리퍼:", "조 · 육각 나사 · 몸통 모양은 사진 어림. 행정 74.3 ~ 105.3 · 센서 83.0은 12-11 캘리퍼 사진."]]
    data = {"title": "그리퍼 손가락 — 조립 쉬운 두 안 시뮬레이터 (2026-12-12)",
            "subtitle": "버튼으로 1안 · 2안을 바꿉니다. '다는 순서'는 손 몇 개와 무슨 공구로 다는지, '구멍 맞춤'은 판 구멍이 어긋날 때 들어가는지 막대로 바꿔 봅니다. 두 안 모두 두께 5.3(센서 그대로). 출력 파일은 고른 뒤 만듭니다.",
            "meshes": meshes, "instances": insts, "groups": groups, "opts": opts, "fit": fit, "compare": compare,
            "fg": {"fL1": [0, 0, 0], "n1": [0, 0, 0], "s1P": [0, e.CL_Y, PB + e.CL_Z], "s1M": [0, -e.CL_Y, PB + e.CL_Z], "rs1": [0, e.CL_Y, PB + e.CL_Z],
                   "fS1": [0, 0, 0], "fL2": [0, 0, 0], "s2P": [0, e.PITCH / 2, PB + e.H_NOM], "s2M": [0, -e.PITCH / 2, PB + e.H_NOM], "fS2": [0, 0, 0]},
            "done_cam": wide, "checks": checks, "cautions": cautions,
            "unverified": "목업입니다. 출력 파일은 없습니다. 실물에 달아 보지 않았고, 그리퍼 쪽 모양 일부는 사진 어림입니다."}
    html = (HERE / "viewer_grip_sim_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    OUT.write_text(html, encoding="utf-8")
    print(f"시뮬레이터: 형상 {len(meshes)}종, 삼각형 {sum(m['n'] for m in meshes.values())}, {len(html.encode('utf-8')) / 1e6:.2f} MB → {OUT}")


if __name__ == "__main__":
    main()
