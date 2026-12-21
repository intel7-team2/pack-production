"""그리퍼 손가락 3안(위로 늘림 + 선반 + 바깥 벽) 목업 — 지금 2안과 비교 (2026-12-12 밤)
    python build_grip_up_1212.py  → ../그리퍼손가락_3안_위로늘림_목업_1212.html
틀: viewer_grip_sim_template.html (두 안 모두 구멍 맞춤 종류 fk = 2)
출력용 파일은 만들지 않는다 (확정 뒤).
"""
import json
from pathlib import Path

import cadquery as cq

import pack_model as b
import pack_v7 as v
import build_v7mag as mg
import jig_v7 as j
import grip_v3 as g3
import grip_v4 as g4
import grip_easy as e
import grip_up as u
from build_v7 import located
from build_viewer import mesh_blob

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "그리퍼손가락_3안_위로늘림_목업_1212.html"
PB, X = e.PB, e.X
U2_TOP = e.U_PO + (u.S_HEAD_D - e.PLATE_HOLE) / 2      # 2안: 머리가 판 구멍 Ø3.7 가장자리에 걸림 → 9.5


def main():
    ck = u.checks()
    pt = u.parts()
    print(ck)
    for k, val in pt.items():
        print(k, val)
    g2l, g2s = e.parts()["e2_long"]["est_g"], e.parts()["e2_short"]["est_g"]
    g3l, g3s = pt["f3_long"]["est_g"], pt["f3_short"]["est_g"]
    ALU, WHITE, JIGC = (0.78, 0.80, 0.83), (0.93, 0.93, 0.92), (0.86, 0.85, 0.80)
    ORG, HW, PADC, RED = (0.95, 0.60, 0.20), (0.58, 0.60, 0.65), (0.15, 0.15, 0.16), (0.88, 0.25, 0.22)

    cut = cq.Workplane("XY").box(200, 200, 400, centered=False).translate((0, -200 + e.PITCH / 2, -50)).val()
    R = lambda s: s.mirror("YZ").cut(cut)            # 오른쪽: 나사 줄에서 앞을 잘라 속이 보임
    V = lambda w: w.val() if hasattr(w, "val") else w

    pl = g4.plate_real().val()
    parts = [  # (key, 묶음, 형상, 색, 나타나는 단계, 이 단계까지만, 움직임 묶음, 안)
        ("pallet", "base", b.make_jig().val(), ALU, 4, 0, None, 0), ("guide", "base", j.make_guide_v7().val(), JIGC, 4, 0, None, 0),
        ("body_g", "grip", g3.body(PB).val(), ALU, 1, 0, None, 0),
        ("jaw_l", "grip", g3.jaw_left(PB).val(), ALU, 1, 0, None, 0), ("jaw_r", "grip", g3.jaw_left(PB).val().mirror("YZ"), ALU, 1, 0, None, 0),
        ("cap_l", "grip", g4.caps().val(), HW, 1, 0, None, 0), ("cap_r", "grip", g4.caps().val().mirror("YZ"), HW, 1, 0, None, 0),
        ("plate_l", "plate", pl, WHITE, 1, 0, None, 0), ("plate_r", "plate", R(pl), WHITE, 1, 0, None, 0),
    ]
    # ── 1: 지금 2안 + 3 × 10 하우징 나사 ──
    f2l, f2s = e.f2(True).val(), e.f2(False).val()
    p2l, p2s = e.pad(True, e.W2).val(), e.pad(False, e.W2).val()
    s2P, s2M = u.screw3(1, u_top=U2_TOP).val(), u.screw3(-1, u_top=U2_TOP).val()
    hw2 = s2P.fuse(s2M)
    parts += [
        ("f2l_l", "fin", f2l, ORG, 1, 0, "fL2", 1), ("p2l_l", "pad", p2l, PADC, 1, 0, "fL2", 1),
        ("s2P_l", "hw", s2P, RED, 1, 0, "s2P", 1), ("s2M_l", "hw", s2M, RED, 1, 0, "s2M", 1),
        ("f2l_r", "fin", R(f2l), ORG, 1, 0, None, 1), ("p2l_r", "pad", R(p2l), PADC, 1, 0, None, 1), ("s2_r", "hw", R(s2P), RED, 1, 0, None, 1),
    ]
    # ── 2: 3안 ──
    f3l, f3s = u.f3(True).val(), u.f3(False).val()
    p3l, p3s = u.pad3(True).val(), u.pad3(False).val()
    s3P, s3M = u.screw3(1).val(), u.screw3(-1).val()
    hw3 = s3P.fuse(s3M)
    parts += [
        ("f3l_l", "fin", f3l, ORG, 1, 5, "fL3", 2), ("p3l_l", "pad", p3l, PADC, 1, 5, "fL3", 2),
        ("s3P_l", "hw", s3P, HW, 2, 5, "s3P", 2), ("s3M_l", "hw", s3M, HW, 2, 5, "s3M", 2),
        ("f3l_r", "fin", R(f3l), ORG, 2, 5, None, 2), ("p3l_r", "pad", R(p3l), PADC, 2, 5, None, 2), ("s3_r", "hw", R(s3P), HW, 2, 5, None, 2),
        ("st3_l", "pad", u.strip3().val(), PADC, 1, 5, "fL3", 2), ("st3s_l", "pad", u.strip3().val(), PADC, 6, 0, "fS3", 2),
        ("st3_r", "pad", R(u.strip3().val()), PADC, 2, 0, None, 2),
        ("f3s_l", "fin", f3s, ORG, 6, 0, "fS3", 2), ("p3s_l", "pad", p3s, PADC, 6, 0, "fS3", 2), ("hw3s_l", "hw", hw3, HW, 6, 0, "fS3", 2),
        ("f3s_r", "fin", R(f3s), ORG, 6, 0, None, 2), ("p3s_r", "pad", R(p3s), PADC, 6, 0, None, 2), ("hw3s_r", "hw", R(hw3), HW, 6, 0, None, 2),
    ]
    pack = [it for it in mg.kind_items(v.pack_items("v7"), "s2") if it["role"] in ("bottom", "body", "lid", "top")]
    pc = cq.Workplane("XY").box(200, 200, 400, centered=False).translate((0, -200, -50)).val()
    for it in pack:
        parts.append((f"pack_{it['role']}", "pack", located(it).cut(pc), tuple(it["color"]), 4, 0, None, 0))

    meshes, insts = {}, []
    for key, grp, shp, col, st, un, fg, o in parts:
        shp = V(shp)
        meshes[key] = mesh_blob(shp, 0.03 if grp in ("fin", "pad", "hw") else 0.06, 0.3)
        bb = shp.BoundingBox()
        d = {"m": key, "g": grp, "p": [0, 0, 0], "rx": 0, "rz": 0, "c": [round(c, 3) for c in col], "st": st,
             "bb": [round(w, 2) for w in (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)]}
        if un:
            d["u"] = un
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
              {"id": "hw", "label": "3 × 10 하우징 나사", "color": list(HW), "shell": False}]
    T = lambda yaw, pitch, dist, tg: {"yaw": yaw, "pitch": pitch, "dist": dist, "target": [round(a, 2) for a in tg]}
    wide = T(-40, 16, 330, (0, 0, 60))
    out_cam = T(-62, 16, 190, (-41, 0, PB - 4))
    scr_cam = T(-96, 8, 140, (-44, 0, PB + 6))
    cutc = dict(T(7, 6, 95, (40, e.PITCH / 2, PB + 8)), at=1650)
    side_cut = T(2, 4, 110, (38, e.PITCH / 2, PB + 10))
    shelf_cam = T(0, 3, 85, (34, e.PITCH / 2, PB + 12))
    short_cam = T(-62, 14, 190, (-36, 0, PB + 2))
    D_ = -26.0
    up = lambda: [[0, 0, D_, 0], [300, 0, D_, 0], [1400, 0, 0, 0]]
    tags1, tags2 = [], []
    tag = lambda lst, w, t, k, t0=300, fg=None, t1=None: lst.append({k_: v_ for k_, v_ in (("p", [round(a, 2) for a in w]), ("t", t), ("k", k), ("t0", t0), ("fg", fg), ("t1", t1)) if v_ is not None})
    # 1 지금 2안
    tag(tags1, (33 + 0.5, e.PITCH / 2, PB + e.H_NOM - 5), "나사 끝이 잡는 면 밖으로 나옴", 1, 300)
    tag(tags1, (X(e.U_PO) - 1, 0, PB + 21.5), "조 아래 맨몸 구간", 2, 300)
    # 2 3안
    tag(tags2, (X(10), 0, PB - 3), "턱 = 높이 기준 (그대로)", 1, 1500)
    tag(tags2, (X(6), -18, u.TOP3 + 1), "위 끝 22.5 · 조와 0.5 ~ 2.5 띄움", 1, 1600, "fL3")
    tag(tags2, (X(u.OW1) - 4, -e.PITCH / 2, PB + e.H_NOM + 4), "바깥에서 3 × 10", 2, 300, None, 1600)
    tag(tags2, (33 + 2, e.PITCH / 2, PB + e.H_NOM - 5), f"끝이 {ck['tip_to_face']} 안에서 멈춤", 2, 2300)
    tag(tags2, (33 + 3.5, e.PITCH / 2, PB + e.H_NOM + 3), "여기만 물림 (Ø2.2 · 벽 1.6)", 3, 300)
    tag(tags2, (X(u.SHELF_U) + 2, 12, u.SHELF_Z0 - 3), "선반 (팩 윗면 2.5 위)", 4, 300)
    tag(tags2, (33 + u.SHELF_U + 1, e.PITCH / 2, u.TOP3 + 2.5), "선반 끝이 조를 받침", 5, 300)
    tag(tags2, (X(4), -20, e.SHORT_BOT + 3), "짧은 손가락 (뚜껑만)", 6, 1300, "fS3")

    steps1 = [
        dict(t="3 × 10 하우징 나사로 박으면", ms=1800, cam=scr_cam, cam2=cutc, kf={},
             d=["v1(벽 7)은 3 × 10이 벽 안에서 멈췄습니다. 2안은 잡는 벽이 4.3뿐입니다.",
                "머리가 판 구멍(Ø3.7)에 걸려 약 1 뜨고, 판 3.2를 지나 손가락에 약 5.8 박힙니다.",
                "그래서 끝이 잡는 면 밖으로 약 0.5 나옵니다(빨강). 오른쪽은 나사 줄에서 잘라 보였습니다."]),
        dict(t="잡을 때 휘는 곳", ms=1200, cam=out_cam, kf={},
             d=["흰 판은 위에서 조에 물려 있고, 조 아랫면부터 손가락 윗면까지 약 5.5(사진 어림 4.5 ~ 6.5)가 맨몸입니다.",
                "세게 잡으면 이 구간이 굽어 손가락 아래가 바깥으로 벌어집니다. 손가락이 판 안쪽에만 붙어 있어 아래쪽도 받쳐 주지 못합니다."]),
    ]
    steps2 = [
        dict(t="밑에서 밀어 올리기", ms=1700, cam=out_cam, kf={"fL3": up()},
             d=["손: 한 손 (손가락을 쥐고 밀어 올림)",
                "흰 판이 위에서 홈(3.5)으로 들어갑니다. 홈 입구가 비스듬해서 쉽게 들어가고, 턱이 판 아래 끝에 닿으면 멈춥니다.",
                "위 끝은 22.5라 조 아랫면(사진 어림 23 ~ 25)과 0.5 ~ 2.5 떨어집니다. 높이가 조금 틀려도 걸리지 않습니다.",
                "선반은 조 밑으로 들어가는데, 밑에서 곧게 올리면 아무 데도 안 닿습니다."]),
        dict(t="받친 채 바깥에서 나사 2개", ms=3100, cam=scr_cam, cam2=cutc,
             kf={"s3P": [[0, 0, 0, -12], [200, 0, 0, -12], [1500, -720, 0, 0]], "s3M": [[0, 0, 0, -12], [200, 0, 0, -12], [1500, -720, 0, 0]]},
             d=["손: 한 손으로 받치고, 다른 손으로 십자 드라이버",
                "평소 하우징 나사 3 × 10을 바깥 벽 → 흰 판 → 안쪽 몸 순서로 박습니다. 바깥 벽 구멍으로 판 구멍과 밑구멍이 한 줄로 보입니다.",
                f"나사 끝은 잡는 면에서 {ck['tip_to_face']} 안에서 멈춥니다. 바깥 벽 · 판 · 안쪽 몸이 한 덩어리로 조여집니다.",
                "오른쪽 손가락은 나사 줄에서 잘라 속을 보였습니다."]),
        dict(t="나사가 헛돌지 않게", ms=1200, cam=side_cut, kf={},
             d=["밑구멍 Ø2.2 — 하우징 최신 출력(s3h)과 같은 값. 3 × 10은 골 약 2.1 · 바깥 약 2.9라 한쪽 약 0.35가 물립니다(예전 Ø2.8은 거의 안 물려 헛돌았음).",
                "출력 벽을 4줄(1.6)로 — 구멍 둘레가 꽉 찬 플라스틱이라 나사산이 속 채움(20%)이 아니라 벽에 물립니다.",
                f"물리는 곳은 안쪽 몸 한 곳(길이 {ck['engage']}, 나사 지름보다 김). 바깥 벽 · 흰 판은 지나가는 구멍이라 나사를 붙잡지 않습니다.",
                "조일 때: 두 개를 번갈아 조이고, 머리가 접시 자리에 앉아 손에 힘이 확 걸리면 거기서 멈춥니다. 더 돌리면 나사산이 갈립니다.",
                "다시 끼울 때: 먼저 거꾸로 돌려 '딸깍' 하고 원래 나사산에 걸리면 그때 조입니다. 새 산을 내면 금방 헛돕니다."]),
        dict(t="팩 잡기", ms=1200, cam=wide, kf={},
             d=["두께가 2안과 같아서(5.3) 흰 판 바깥은 83.0 — 닫힘 센서 그대로입니다.",
                f"선반 밑면은 팩 윗면보다 {ck['shelf_to_pack_top']} 위라 팩에 안 닿습니다. 벌린 채 내려올 때도 선반이 팩 윗면보다 위에 있습니다.",
                f"바깥 벽 때문에 판 바깥으로 약 {u.OW1 - e.U_PO:.1f} 나옵니다. 나사 머리는 벽 속 접시 자리에 0.2 묻혀서 튀어나오지 않습니다."]),
        dict(t="휘려고 할 때 — 선반이 조를 받침", ms=1200, cam=shelf_cam, kf={},
             d=["손가락 아래가 바깥으로 벌어지려면 팩 쪽 선반 끝이 위로 들려야 합니다. 그 위에 알루미늄 조가 있어서 막힙니다.",
                f"띄워 둔 틈만큼은 움직입니다. 틈 1 mm면 패드 가운데가 약 {ck['splay_per_mm_gap']} mm 벌어진 뒤 조에 닿습니다(선반 없이 손가락 두께만이면 약 {ck['splay_per_mm_gap_no_shelf']}).",
                "그래서 선반을 길게(팩 옆면에서 안쪽으로 10) 뺐습니다. 실제 틈이 0.5면 0.6쯤, 2.5면 2.8쯤입니다.",
                "실제 틈을 나중에 재면, 선반 윗면만 그만큼 높여 다시 뽑으면 됩니다."]),
        dict(t="짧은 손가락으로 바꿀 때", ms=1800, cam=short_cam, kf={"fS3": up()},
             d=["나사 2개를 풀고 바꿉니다. 아래 끝 −6 · 위 끝 22.5, 높이 28.5.",
                "긴 손가락은 아래 끝 −20 그대로, 높이 42.5."]),
    ]
    fitnote = ("색 원 = 나사, 점선 = 손가락 밑구멍, 회색 테두리 = 판 구멍. 턱이 판 아래 끝에 닿은 채로 나사가 판 구멍 안에 들어가는지 봅니다. "
               f"3 × 10 나사(나사산 바깥 약 2.9)는 판 구멍(3.7) 안에서 한쪽 {round((e.PLATE_HOLE - u.S_D) / 2, 2)}까지 비킬 수 있습니다. 두 안 모두 밑구멍 9.2.")
    fitl = [["h", ""], ["hp", ""], ["p", ""]]
    opts = [
        dict(id=1, fk=2, name="지금 2안 (출력한 것)", short="2안", final=1, done_cam=out_cam, steps=steps1, tags=tags1,
             desc="잡는 벽 4.3. 하우징 나사 3 × 10이 뚫고 나오고, 조 아래 맨몸 구간이 휩니다.", fit=fitl, fitnote=fitnote),
        dict(id=2, fk=2, name="3안 · 위로 늘림 + 선반 + 바깥 벽", short="3안", final=5, done_cam=wide, steps=steps2, tags=tags2,
             desc="2안에 판 바깥 벽(3 × 10용)과, 조 바로 밑까지 올린 위 끝 + 조를 받치는 선반을 더했습니다. 아래 · 두께 · 구멍은 2안 그대로.",
             fit=fitl, fitnote=fitnote),
    ]
    fr = round((e.PLATE_HOLE - u.S_D) / 2, 2)
    fit = {"s": {"h": {"t": "실제 판 구멍 높이", "n": "판 아래 끝 → 구멍 가운데 (검정 블록 18.4의 가운데 = 9.2)", "min": 7.0, "max": 10.5, "step": 0.05, "v": e.H_NOM},
                 "hp": {"t": "손가락 밑구멍 높이 (뽑을 값)", "n": "9.2", "min": 7.0, "max": 10.5, "step": 0.05, "v": e.H_NOM},
                 "p": {"t": "실제 구멍 사이", "n": "v1에서 맞은 값 28.4", "min": 27.6, "max": 29.2, "step": 0.05, "v": 28.4}},
           "g": {"u_in": e.U_IN, "pad": e.PAD, "slot1": round(e.SLOT1, 2), "u_ow0": round(e.U_OW0, 2), "u_ow1": round(e.U_OW1, 2), "u_boss": e.U_BOSS,
                 "boss_r": e.BOSS_R, "cl_y": e.CL_Y, "cl_z": e.CL_Z, "cl_len": e.CL_LEN, "n_u0": round(e.N1_U0, 2), "n_u1": round(e.N1_U1, 2),
                 "side_in": e.SIDE_IN, "w1": e.W1, "w2": e.W2, "top": 22.5, "pitch": e.PITCH, "hole": e.PLATE_HOLE, "scr": u.S_D,
                 "pilot": e.PILOT_D, "lip_h": e.LIP_H, "pw": e.PW, "fit_r": fr}}
    compare = [["3 × 10 하우징 나사", "끝이 잡는 면 밖으로 약 0.5", f"끝이 잡는 면 {ck['tip_to_face']} 안에서 멈춤"],
               ["조 아래 맨몸 구간", "약 5.5 (휨)", f"0.5 ~ 2.5 (일부러 띄움)"],
               ["휘려 할 때 받치는 것", "흰 판만", "선반 끝 → 알루미늄 조"],
               ["위 끝 / 아래 끝 (판 아래 끝 기준)", "18.5 / −6 (긴 −20)", "22.5 / −6 (긴 −20)"],
               ["높이 (짧은 / 긴)", "24.5 / 38.5", f"{ck['h_short']} / {ck['h_long']}"],
               ["다는 법", "턱에 얹고 판 바깥에서 나사 2개", "밑에서 밀어 올려 턱에 닿게 하고, 바깥 벽에서 나사 2개"],
               ["판 바깥으로 나옴", "나사 머리 약 1", f"바깥 벽 약 {u.OW1 - e.U_PO:.1f} (나사 머리는 0.2 묻힘)"],
               ["무게 (긴 / 짧은)", f"약 {g2l:.0f} g / {g2s:.0f} g", f"약 {g3l:.0f} g / {g3s:.0f} g"],
               ["닫힘 센서", "그대로 (83.0)", "그대로 (83.0)"]]
    checks = ["선반 끝(팩 옆면에서 안쪽 10)이 조 아랫면에 실제로 걸리는지 — 조 안쪽 끝은 사진 어림(판에서 18)입니다.",
              "조 아랫면 쪽에 볼트 머리 · 센서 같은 튀어나온 것이 선반 자리에 없는지.",
              "달아 보고 위 끝과 조 사이 틈을 한 번 보기 — 크면 선반 윗면만 높여 다시 뽑습니다.",
              f"다 열었을 때 바깥 폭이 2안보다 약 {2 * (u.OW1 - e.LIP_U1):.0f} 넓어집니다. 매거진 · 옆 팩과 부딪히지 않는지.",
              "나사 헛돎: 밑구멍 Ø2.2 · 벽 4줄(1.6) · 머리가 앉으면 멈춤 · 다시 끼울 땐 거꾸로 돌려 원래 산 찾기. 그래도 헛돌면 3 × 12로 한 번 더, 자주 풀 곳이면 황동 인서트(M3) + 볼트로 바꾸는 안.",
              "처음엔 짧은 손가락 1개만 뽑아 달아 봅니다."]
    cautions = [["보강 (12-12):", "① 선반 윗면 고무 띠 자리(깊이 0.5, 끝까지 뚫림) — 두께 2 ~ 3 고무 · 펠트 띠를 붙이면 끼울 때 눌리고 달고 나면 조를 처음부터 받침 ② 선반 뿌리 R2 ③ 양 끝 옆 벽(판 폭 38.4 + 한쪽 0.5, 길이 42 → 44)."],
                ["조 아랫면:", "판 아래 끝에서 23 ~ 25는 앞 사진 어림(12-11). 위 끝 22.5는 가장 낮은 값보다 0.5 아래."],
                ["선반:", f"틈 g가 남으면 패드 가운데가 약 g × {ck['splay_per_mm_gap']} 벌어진 뒤 막힘. 막힌 뒤 선반 끝이 조를 누르는 힘은 약 {ck['shelf_push_n']:.0f} N(45 N 기준)."],
                ["나사:", "3 × 10 접시머리 철판피스(12-09 실측: 머리 Ø약 5.7, 머리 포함 10, 골 2.08 ~ 2.18). 바깥 벽은 Ø3.4 지나가는 구멍 + 접시 자리 Ø6.1(머리가 0.2 묻힘), 안쪽 몸 밑구멍 Ø2.2(하우징 s3h와 같음)."],
                ["패드:", "사진의 갈색 패드는 두께 약 6 ~ 7로 보임(모델은 1). 두꺼우면 닫힘 센서 83.0이 맞지 않을 수 있음 — 지금 달린 패드 그대로 쓸지 확인 필요."]]
    data = {"title": "그리퍼 손가락 3안 — 위로 늘림 + 선반 + 바깥 벽 (2026-12-12)",
            "subtitle": "위 버튼으로 지금 2안과 3안을 바꿉니다. 3안은 아래 · 두께 · 구멍 높이를 2안 그대로 두고, 바깥 벽(하우징 나사 3 × 10용)과 조를 받치는 선반을 더했습니다. 위는 조와 0.5 ~ 2.5 띄웠습니다. 출력 파일은 확인 뒤 만듭니다.",
            "meshes": meshes, "instances": insts, "groups": groups, "opts": opts, "fit": fit, "compare": compare,
            "fg": {"fL2": [0, 0, 0], "s2P": [0, e.PITCH / 2, PB + e.H_NOM], "s2M": [0, -e.PITCH / 2, PB + e.H_NOM],
                   "fL3": [0, 0, 0], "s3P": [0, e.PITCH / 2, PB + e.H_NOM], "s3M": [0, -e.PITCH / 2, PB + e.H_NOM], "fS3": [0, 0, 0]},
            "done_cam": wide, "checks": checks, "cautions": cautions,
            "unverified": "목업입니다. 출력 파일은 없습니다. 조 아랫면 높이 · 조 안쪽 끝은 사진 어림입니다."}
    html = (HERE / "viewer_grip_sim_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    OUT.write_text(html, encoding="utf-8")
    print(f"목업: 형상 {len(meshes)}종, {len(html.encode('utf-8')) / 1e6:.2f} MB → {OUT}")


if __name__ == "__main__":
    main()
