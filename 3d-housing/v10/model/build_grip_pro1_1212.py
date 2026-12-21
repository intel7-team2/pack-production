"""전문가안 한 몸 버전 도면 그림 + 3D 목업 (2026-12-12 밤)
    python build_grip_pro1_1212.py          → ../그리퍼손가락_전문가안_한몸_도면_1212.png, ../그리퍼손가락_전문가안_한몸_목업_1212.html
    python build_grip_pro1_1212.py --sheet  → 그림만
출력용 파일은 만들지 않는다 (확정 뒤).
"""
import json
import math
import sys
from pathlib import Path

import cadquery as cq
import numpy as np
from PIL import Image, ImageDraw

import pack_model as b
import pack_v7 as v
import build_v7mag as mg
import jig_v7 as j
import grip_pro as p
import grip_pro1 as q
from build_v7 import located
from build_viewer import mesh_blob
from ortho_render import render, iso, to_px
from build_grip_pro_1212 import F, NAVY, INK, SUB, C_TIP, C_PL, C_HW, C_PAD, C_PACK, RED, GREEN, note, panel

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "그리퍼손가락_전문가안_한몸_목업_1212.html"
PNG = HERE.parent / "그리퍼손가락_전문가안_한몸_도면_1212.png"
PB = q.PB
X = q.X


def sec_on(shape, pnt, nrm):
    return shape.intersect(cq.Face.makePlane(600, 600, basePnt=pnt, dir=nrm)).Faces()


def draw_sec(dr, shapes, pnt, nrm, proj, lw=2):
    allf = []
    for shp, col in shapes:
        try:
            fs = sec_on(shp, pnt, nrm)
        except Exception:
            continue
        for f in fs:
            vs, tris = f.tessellate(0.05)
            for t in tris:
                dr.polygon([proj(vs[i]) for i in t], fill=col)
        allf += fs
    for f in allf:
        for e in f.Edges():
            n = max(1, int(e.Length() / 0.3))
            dr.line([proj(e.positionAt(i / n)) for i in range(n + 1)], fill=INK, width=lw)


def fit_box(view, items, pad=4):
    ex, ey, _ = view
    pts = []
    for s, _c in items:
        bb = s.BoundingBox()
        for cx in (bb.xmin, bb.xmax):
            for cy in (bb.ymin, bb.ymax):
                for cz in (bb.zmin, bb.zmax):
                    w = np.array([cx, cy, cz])
                    pts.append((w @ ex, w @ ey))
    pts = np.array(pts)
    return (pts[:, 0].min() - pad, pts[:, 1].min() - pad, pts[:, 0].max() + pad, pts[:, 1].max() + pad)


def make_sheet():
    fl, fs = q.finger(True).val(), q.finger(False).val()
    pl, bo, nu = p.plate().val(), q.bolts().val(), q.nuts().val()
    pdl, pds = q.pad(True).val(), q.pad(False).val()
    ck = q.checks()
    W, H = 2200, 1390
    im = Image.new("RGB", (W, H), "white")
    dr = ImageDraw.Draw(im)
    dr.text((24, 14), "그리퍼 손가락 — 전문가안 한 몸 버전 (긴 · 짧은 각각 한 부품)", font=F(36, True), fill=NAVY)
    dr.text((24, 62), "주황 = 손가락(출력) · 흰색 = 그리퍼 흰 판 · 회색 = M3 × 8 볼트 · M3 너트 · 검정 = 고무 패드   (왼쪽 손가락, 긴 손가락을 단 상태)", font=F(18), fill=SUB)
    top, k = 100, 9.0
    box = (-25, PB - 24, 25, PB + 26)
    # ① 바깥 정면
    x0, y0 = 24, top
    panel(dr, x0, y0, 470, 560, "① 바깥에서 본 정면")
    im.paste(render([(fl, C_TIP), (pl, C_PL), (bo, C_HW)], "xm", box, k), (x0 + 10, y0 + 44))
    P = lambda w: tuple(a + c for a, c in zip(to_px("xm", box, k, w), (x0 + 10, y0 + 44)))
    for s in (-1, 1):
        a1, a2 = P((0, s * q.HOLE_Y - 2.2, PB + q.BZ1 + 1.5)), P((0, s * q.HOLE_Y + 2.2, PB + q.BZ0 - 1.5))
        dr.rectangle([min(a1[0], a2[0]), a1[1], max(a1[0], a2[0]), a2[1]], outline=GREEN, width=3)
    note(dr, P((0, -q.HOLE_Y - 2, PB + q.BZ1 + 1.5)), (x0 + 190, y0 + 70), "초록 칸 안 어디든 볼트가 들어감", GREEN)
    note(dr, P((0, 15, PB + 2)), (x0 + 250, y0 + 330), "갈고리: 판 바깥면을 받침")
    note(dr, P((0, 0, PB)), (x0 + 250, y0 + 380), "판 아래 끝 = 높이 기준", RED)
    note(dr, P((0, 21, PB + 8.5)), (x0 + 250, y0 + 250), "옆면에 너트 넣는 칸")
    # ② 팩 쪽 정면 (패드 뗌)
    x1 = x0 + 490
    panel(dr, x1, y0, 470, 560, "② 팩 쪽에서 본 정면 (패드 뗌)")
    im.paste(render([(fl, C_TIP), (pl, C_PL)], "xp", box, k), (x1 + 10, y0 + 44))
    P2 = lambda w: tuple(a + c for a, c in zip(to_px("xp", box, k, w), (x1 + 10, y0 + 44)))
    note(dr, P2((0, 0, PB + 8)), (x1 + 190, y0 + 90), "잡는 면: 구멍 없이 매끈 (패드 자리)")
    note(dr, P2((0, 15, q.LONG_BOT + 3)), (x1 + 240, y0 + 470), "본체까지 12 잡음")
    # ③ 옆 단면 (볼트 줄)
    ks = 11.0
    xs = x1 + 490
    panel(dr, xs, y0, 580, 560, "③ 옆 단면 — 볼트 지나는 곳")
    u0, z0 = -q.PACK_HALF - 18, PB - 23
    Pq = lambda w: (xs + 30 + (w.x - u0) * ks, y0 + 530 - (w.z - z0) * ks)
    xp = xs + 30 + (-q.PACK_HALF - u0) * ks
    dr.line([xp, y0 + 50, xp, y0 + 530], fill=(200, 180, 130), width=3)
    dr.text((xp + 6, y0 + 54), "팩 옆면", font=F(15), fill=(160, 140, 90))
    clip = cq.Workplane("XY").box(200, 200, 43, centered=False).translate((-150, -100, z0)).val()
    draw_sec(dr, [(pl.intersect(clip), C_PL), (fl, C_TIP), (pdl, C_PAD), (bo, C_HW), (nu, C_HW)], (0, q.HOLE_Y, 60), (0, 1, 0), Pq)
    V = lambda u, z: Pq(cq.Vector(X(u), 0, z))
    note(dr, V(5.1, PB + q.H_DRAW + 2.5), (xs + 270, y0 + 110), "너트: 칸 안에서 위아래로 따라감")
    note(dr, V(q.U_PO + 1.2, PB + q.H_DRAW), (xs + 270, y0 + 160), "M3 × 8 볼트 (판 바깥에서)")
    note(dr, V(1.8, PB + 15), (xs + 270, y0 + 230), f"두께 {p.T_GRIP} = 패드 1 + 앞벽 {q.FRONT}")
    dr.text((xs + 284, y0 + 262), f"+ 너트 칸 {ck['nut_room']} + 바닥 {ck['floor']}", font=F(17), fill=INK, anchor="lm")
    note(dr, V(q.U_HI + 1.2, PB + 2), (xs + 270, y0 + 330), "갈고리 (판 두께 + 0.3)")
    note(dr, V(q.U_PI + 1.5, PB - 3), (xs + 270, y0 + 380), "턱: 판 아래 끝이 얹힘", RED)
    note(dr, V(9.5, PB - 14), (xs + 270, y0 + 450), "뒤를 비스듬히 깎음")
    # ④ 위에서 본 단면 (볼트 높이)
    x4 = xs + 600
    panel(dr, x4, y0, 580, 560, "④ 위에서 본 단면 — 볼트 높이")
    kt = 11.0
    Pt = lambda w: (x4 + 290 + w.y * kt, y0 + 140 + (-q.PACK_HALF - w.x) * kt)     # 위 = 팩 쪽, 아래 = 바깥
    zc = PB + q.H_DRAW
    draw_sec(dr, [(pl, C_PL), (fl, C_TIP), (pdl, C_PAD), (bo, C_HW), (nu, C_HW)], (0, 0, zc), (0, 0, 1), Pt)
    dr.text((x4 + 20, y0 + 110), "팩 쪽", font=F(16, True), fill=(160, 140, 90))
    dr.text((x4 + 20, y0 + 330), "바깥(판 쪽)", font=F(16, True), fill=SUB)
    T4 = lambda u, y: Pt(cq.Vector(X(u), y, zc))
    for s in (-1, 1):
        a = T4(4.85, s * 23.5)
        dr.line([a[0] - s * 0, a[1], T4(4.85, s * 18.0)[0], a[1]], fill=NAVY, width=3)
        e = T4(4.85, s * 18.0)
        dr.polygon([(e[0], e[1]), (e[0] + s * 10, e[1] - 6), (e[0] + s * 10, e[1] + 6)], fill=NAVY)
    note(dr, T4(4.85, -q.END_Y), (x4 + 40, y0 + 440), "끝벽에 너트 한 면이 닿음 → 볼트 줄에 옴 · 안 돎")
    note(dr, T4(4.85, 21.2), (x4 + 360, y0 + 150), "옆에서 밀어 넣음", NAVY)
    note(dr, T4(q.U_PO + 0.8, 14.2 + 1.2), (x4 + 300, y0 + 500), "볼트는 판 구멍 Ø3.7 안에서 ±0.35")
    # ⑤ 분해 그림
    y1 = top + 580
    panel(dr, 24, y1, 760, 690, "⑤ 다는 순서 ① → ③")
    view = iso(-125, 22)
    nuts_out = q.nut_one(1).val().translate(cq.Vector(0, 13, 0)).fuse(q.nut_one(-1).val().translate(cq.Vector(0, -13, 0)))
    ex_items = [(fl.translate(cq.Vector(0, 0, -16)), C_TIP), (pdl.translate(cq.Vector(0, 0, -16)), C_PAD), (pl, C_PL),
                (bo.translate(cq.Vector(-18, 0, 0)), C_HW), (nuts_out.translate(cq.Vector(0, 0, -16)), C_HW)]
    bx = fit_box(view, ex_items)
    ki = min(430 / (bx[2] - bx[0]), 630 / (bx[3] - bx[1]))
    im.paste(render(ex_items, view, bx, ki), (34, y1 + 44))
    Pi = lambda w: tuple(a + c for a, c in zip(to_px(view, bx, ki, w), (34, y1 + 44)))
    note(dr, Pi((X(q.U_HO), -21, PB - 3 - 16)), (480, y1 + 470), "① 판 아래 끝에 걸어 올림", NAVY, F(18, True))
    note(dr, Pi((X(4.8), 14.2 + 13, PB + 8.5 - 16)), (480, y1 + 330), "② 너트를 옆 칸에 밀어 넣음", NAVY, F(18, True))
    note(dr, Pi((X(q.U_PO) - 18, 14.2, PB + 8.5)), (480, y1 + 170), "③ 볼트를 판 바깥에서 조임", NAVY, F(18, True))
    # ⑥ 긴 · 짧은 + 팩
    x6 = 804
    panel(dr, x6, y1, 700, 690, "⑥ 긴 손가락 · 짧은 손가락 (팩 가운데 단면)")
    pack = [it for it in mg.kind_items(v.pack_items("v7"), "s2") if it["role"] in ("body", "lid", "top", "bottom")]
    packs = [located(it) for it in pack]
    ks2 = 6.2
    for i, (fg, pd, title) in enumerate(((fl, pdl, "긴 손가락: 팩 옮기기"), (fs, pds, "짧은 손가락: 뚜껑만"))):
        xx = x6 + 20 + i * 345
        u0b, z0b = -q.PACK_HALF - 16, 44
        Pk = lambda w, xx=xx: (xx + (w.x - u0b) * ks2, y1 + 660 - (w.z - z0b) * ks2)
        dr.text((xx, y1 + 44), title, font=F(18, True), fill=INK)
        clip = cq.Workplane("XY").box(60, 200, 150, centered=False).translate((-q.PACK_HALF - 20, -100, 46)).val()
        shapes = []
        for s_, it_ in zip(packs, pack):
            if i == 1 and it_["role"] not in ("lid", "top"):
                continue
            c_ = s_.intersect(clip)
            if not c_.isNull() and c_.Faces():
                shapes.append((c_, C_PACK))
        clp = cq.Workplane("XY").box(200, 200, 30, centered=False).translate((-150, -100, PB)).val()
        draw_sec(dr, shapes + [(pl.intersect(clp), C_PL), (fg, C_TIP), (pd, C_PAD)], (0, 0, 60), (0, 1, 0), Pk, lw=1)
        if i == 1:
            f0 = Pk(cq.Vector(-q.PACK_HALF - 16, 0, p.LID_LOW))
            dr.line([f0[0], f0[1], f0[0] + 300, f0[1]], fill=(120, 120, 120), width=3)
            dr.text((f0[0] + 2, f0[1] + 6), "바닥", font=F(15), fill=SUB)
            note(dr, Pk(cq.Vector(X(8), 0, q.SHORT_BOT)), (xx + 200, y1 + 655), f"바닥과 {ck['short_to_floor']:.0f}", RED, F(15))
            note(dr, Pk(cq.Vector(X(1), 0, q.SHORT_BOT)), (xx + 190, y1 + 590), f"뚜껑 아래 끝 + {ck['short_to_body']:.0f}", RED, F(15))
        else:
            note(dr, Pk(cq.Vector(X(1), 0, q.LONG_BOT + 5)), (xx + 190, y1 + 560), "본체 12 잡음", RED, F(15))
    # ⑦ 요점
    x7 = 1524
    panel(dr, x7, y1, 652, 690, "⑦ 조정 · 확인")
    lines = [("두 부품안에서 바뀐 것", True),
             ("  어댑터 + 끝 → 한 부품. 손가락 하나에 볼트 2 · 너트 2만", False),
             ("  긴 ↔ 짧은: 판 볼트 2개 풀고 손가락째 바꿈", False),
             ("판 구멍이 어디 있든", True),
             (f"  높이 {ck['hole_z'][0]} ~ {ck['hole_z'][1]}, 구멍 사이 {ck['pitch_ok'][0]} ~ {ck['pitch_ok'][1]}이면 달림", False),
             ("  (근거 범위 높이 7.6 ~ 9.3 · 사이 28.2 ~ 28.9)", False),
             ("손가락 높이는 판 아래 끝이 정함", True),
             ("  구멍 높이와 상관없이 늘 같은 높이 → 티칭 그대로", False),
             ("꺾이는 힘(가장 나쁠 때)", True),
             (f"  판 아래 20에서 45 N → 볼트 한 개 약 {ck['bolt_t_each']} N 당김", False),
             ("잡는 폭 = 행정 가운데", True),
             (f"  흰 판 바깥 {ck['w_grip']} (가운데 {ck['w_mid']}) → 닫힘 센서를 이 자리로", False),
             ("틈 점검", True),
             (f"  볼트 끝 ↔ 앞벽 {ck['tip_gap']} · 조 아랫면과 {ck['top_to_jaw']} · 너트 칸 위 벽 {ck['nut_top_wall']}", False)]
    yy = y1 + 48
    for t, bold in lines:
        dr.text((x7 + 16, yy), t, font=F(17, bold), fill=NAVY if bold else INK)
        yy += 38 if bold else 33
    im.save(PNG)
    return PNG


def main():
    ck = q.checks()
    print(ck)
    print("그림:", make_sheet())
    if "--sheet" in sys.argv:
        return
    pb = PB
    pack = [it for it in mg.kind_items(v.pack_items("v7"), "s2") if it["role"] in ("bottom", "body", "lid", "top")]
    cutter = cq.Workplane("XY").box(200, 200, 400, centered=False).translate((0, -200 + q.HOLE_Y, -50)).val()   # 오른쪽 손가락은 볼트 줄(y = 14.2)에서 잘라 속이 보이게
    R = lambda s: s.mirror("YZ").cut(cutter)
    ALU, WHITE, JIGC = (0.78, 0.80, 0.83), (0.93, 0.93, 0.92), (0.86, 0.85, 0.80)
    ORG, HW, PADC = (0.95, 0.60, 0.20), (0.58, 0.60, 0.65), (0.15, 0.15, 0.16)
    fl, fs = q.finger(True).val(), q.finger(False).val()
    pl, bo = p.plate().val(), q.bolts().val()
    nP, nM = q.nut_one(1).val(), q.nut_one(-1).val()
    pdl, pds = q.pad(True).val(), q.pad(False).val()
    parts = [("pallet", "base", b.make_jig().val(), ALU, 5, 0, None), ("guide", "base", j.make_guide_v7().val(), JIGC, 5, 0, None),
             ("body_g", "grip", p.body().val(), ALU, 1, 0, None),
             ("jaw_l", "grip", p.jaw().val(), ALU, 1, 0, None), ("jaw_r", "grip", R(p.jaw().val()), ALU, 1, 0, None),
             ("cap_l", "grip", p.caps().val(), HW, 1, 0, None), ("cap_r", "grip", R(p.caps().val()), HW, 1, 0, None),
             ("plate_l", "plate", pl, WHITE, 1, 0, None), ("plate_r", "plate", R(pl), WHITE, 1, 0, None),
             ("fl_l", "fin", fl, ORG, 2, 5, "fL"), ("fl_r", "fin", R(fl), ORG, 2, 5, None),
             ("pdl_l", "pad", pdl, PADC, 2, 5, "fL"), ("pdl_r", "pad", R(pdl), PADC, 2, 5, None),
             ("nP_l", "hw", nP, HW, 3, 0, "nP"), ("nM_l", "hw", nM, HW, 3, 0, "nM"), ("nu_r", "hw", R(nP.fuse(nM)), HW, 3, 0, None),
             ("bo_l", "hw", bo, HW, 4, 0, "bL"), ("bo_r", "hw", R(bo), HW, 4, 0, None),
             ("fs_l", "fin", fs, ORG, 6, 0, None), ("fs_r", "fin", R(fs), ORG, 6, 0, None),
             ("pds_l", "pad", pds, PADC, 6, 0, None), ("pds_r", "pad", R(pds), PADC, 6, 0, None)]
    for it in pack:
        role = it["role"]
        shp = located(it).cut(cutter.translate(cq.Vector(0, -q.HOLE_Y, 0)))
        parts.append((f"pack_{role}", "pack", shp, tuple(it["color"]), 1, 0 if role in ("lid", "top") else 5, None))
    meshes, insts = {}, []
    for key, grp, shp, col, st, u, fg in parts:
        meshes[key] = mesh_blob(shp, 0.03 if grp in ("fin", "pad", "hw") else 0.06, 0.3)
        bb = shp.BoundingBox()
        d = {"m": key, "g": grp, "p": [0, 0, 0], "rx": 0, "rz": 0, "c": [round(c, 3) for c in col], "st": st,
             "bb": [round(w, 2) for w in (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)]}
        if u:
            d["u"] = u
        if fg:
            d["fg"] = fg
        insts.append(d)
    groups = [{"id": "base", "label": "팔레트 + 받침틀 v7", "color": list(JIGC), "shell": False},
              {"id": "pack", "label": "4셀 팩 v7 (앞쪽은 잘라 보임)", "color": [0.80, 0.76, 0.66], "shell": True},
              {"id": "grip", "label": "그리퍼 몸통 · 조 · 육각 나사 (사진 어림)", "color": list(ALU), "shell": False},
              {"id": "plate", "label": "흰 판 (두께 3.2 · 폭 38.4 · 구멍 Ø3.7)", "color": list(WHITE), "shell": False},
              {"id": "fin", "label": "손가락 (한 부품, 긴 / 짧은)", "color": list(ORG), "shell": False},
              {"id": "pad", "label": "고무 패드", "color": list(PADC), "shell": False},
              {"id": "hw", "label": "M3 × 8 볼트 · M3 너트", "color": list(HW), "shell": False}]
    T = lambda yaw, pitch, dist, tg: {"yaw": yaw, "pitch": pitch, "dist": dist, "target": list(tg)}
    out_cam = T(-58, 14, 170, (-42, 0, pb))
    side_cam = T(-160, 18, 150, (-40, 14, pb + 6))
    cut_cam = T(22, 10, 170, (40, 16, pb + 2))
    wide = T(-40, 16, 330, (0, 0, 60))
    up = lambda d: [[0, 0, d, 0], [1300, 0, 0, 0]]
    side = lambda d: [[0, 0, 0, d], [1100, 0, 0, 0]]
    R0 = 1000.0
    slide = lambda dy: [[0, math.degrees(math.asin(dy / R0)), 0, 0], [500, math.degrees(math.asin(dy / R0)), 0, 0], [1900, 0, 0, 0]]   # 카메라가 도착한 뒤 밀어 넣음     # 먼 축으로 아주 조금 돌려 y로 미는 것처럼
    steps = [
        dict(t="조건 — 흰 판 구멍 자리가 확실하지 않음", ms=900, cam=out_cam, kf={},
             d=["확실한 값: 판 두께 3.2 · 폭 38.4 · 판 아래 끝(곧은 모서리) · 구멍 지름 3.7 · 구멍 사이 28.4(v1에서 맞음).",
                "불확실한 값: 판 아래 끝 → 구멍 높이(7.6 ~ 9.3).",
                "그래서 확실한 면(판 아래 끝 · 판 안쪽면)으로 자리를 잡고, 불확실한 구멍은 볼트로 '조이기만' 합니다."]),
        dict(t="① 손가락을 판 아래 끝에 걸어 올림", ms=1500, cam=out_cam, kf={"fL": up(-30)},
             d=["손가락 뒤쪽 턱에 판 아래 끝이 얹힙니다. 손가락 높이는 이 턱이 정합니다(구멍 높이와 상관없음).",
                "바깥 갈고리가 판 바깥면을 받쳐서, 아래쪽을 세게 잡아 꺾이려는 힘을 면으로 받습니다.",
                "판 두께 3.2에 틈 0.3. 폭 방향은 기준을 두지 않습니다(잡는 데 영향 없음)."]),
        dict(t="② 너트를 옆면 칸에 밀어 넣음", ms=2200, cam=side_cam, kf={"nP": slide(12), "nM": slide(-12)},
             d=["손가락 양 옆면에 너트 칸이 있습니다. 너트를 끝까지 밀면 칸 끝벽에 한 면이 닿아 볼트 줄에 옵니다.",
                f"칸은 위아래로 길어서 너트가 판 구멍 높이({q.BZ0} ~ {q.BZ1})를 따라갑니다. 볼트가 들어가면 너트는 끝벽 때문에 돌지 않습니다.",
                "잡는 면(앞벽)에는 구멍이 없어서 패드가 매끈하게 붙습니다."]),
        dict(t="③ 볼트를 판 바깥에서 조임", ms=1400, cam=cut_cam, kf={"bL": side(-18)},
             d=["M3 × 8 볼트가 판 구멍(Ø3.7) → 손가락 세로 긴 구멍 → 너트로 들어갑니다. 오른쪽 손가락은 볼트 줄에서 잘라 속을 보였습니다.",
                "너트가 처지면 칸 입구로 드라이버 끝을 넣어 볼트 높이까지 받친 채 돌리면 됩니다.",
                f"두께 {p.T_GRIP} = 패드 1 + 앞벽 {q.FRONT} + 너트 칸 {ck['nut_room']} + 바닥 {ck['floor']}. 볼트 끝은 앞벽과 {ck['tip_gap']} 떨어집니다."]),
        dict(t="팩 잡기 — 행정 가운데에서", ms=1000, cam=wide, kf={},
             d=[f"팩(66)을 잡으면 흰 판 바깥이 {ck['w_grip']}입니다. 그리퍼 행정(74.3 ~ 105.3) 가운데 {ck['w_mid']}와 거의 같습니다.",
                f"다 열면 손가락과 팩 사이가 한쪽 {ck['open_side']}, 잡은 뒤 더 닫힐 수 있는 길이가 한쪽 {ck['close_side']}로 고르게 남습니다.",
                "닫힘 센서는 지금 83.0 자리에 맞춰져 있습니다. 이 손가락으로 가면 센서를 89.4 자리로 옮겨 다시 맞춥니다.",
                f"긴 손가락은 본체를 {ck['long_body_grip']:.0f} mm 잡습니다(뚜껑만 잡으면 본체가 빠질 수 있음)."]),
        dict(t="짧은 손가락 — 뚜껑만 집을 때", ms=1000, cam=cut_cam, kf={},
             d=["판 볼트 2개만 풀고 손가락째 바꿉니다. 높이는 판 아래 끝이 정하니 티칭은 그대로입니다.",
                f"짧은 손가락 아래 끝은 뚜껑 아래 끝보다 {ck['short_to_body']:.0f} 위라 본체 위에 덮을 때 본체에 안 닿습니다.",
                f"뚜껑을 바닥에 놓았을 때 바닥보다 {ck['short_to_floor']:.0f} 위입니다."]),
    ]
    tags = []
    tag = lambda w, t, k, t0=300: tags.append({"p": [round(a, 2) for a in w], "t": t, "k": k, "t0": t0})
    tag((X(q.U_HO) - 1, 0, pb + 2), "갈고리", 2, 1400)
    tag((X(q.U_PI), 0, pb - 4), "턱 = 높이 기준", 2, 1500)
    tag((X(4.85), 23, pb + 15), "너트 칸", 3, 1300)
    tag((X(q.U_PO) - 3, -q.HOLE_Y, pb + q.BZ1 + 3), "세로 긴 구멍", 4, 1300)
    tag((-60, 0, pb + 10), f"판 바깥 {ck['w_grip']}", 5)
    tag((-X(1), 16, q.SHORT_BOT - 2), "짧은 손가락", 6)
    rows = [["조건 (근거)", "값", "설계에서"],
            ["흰 판 두께 (12-11 사진)", "3.2", "갈고리 틈 0.3"],
            ["흰 판 폭 (12-12 캘리퍼)", "38.4", "기준 안 함 (손가락 폭 42)"],
            ["판 구멍 · 사이 (캘리퍼 · v1)", "Ø3.7 · 28.4", f"판 구멍 안에서 한쪽 ±0.35 → 사이 {ck['pitch_ok'][0]} ~ {ck['pitch_ok'][1]}"],
            ["판 아래 끝 → 구멍 높이", "7.6 ~ 9.3 (불확실)", f"긴 구멍 · 너트 칸 {q.BZ0} ~ {q.BZ1}"],
            ["판 바깥 육각 머리 아래", "29.85", f"갈고리 높이 {q.HOOK_H}"],
            ["조 아랫면 (사진 어림)", "약 24", f"손가락 위 끝 18.5 (여유 {ck['top_to_jaw']})"],
            ["행정 (흰 판 바깥)", "74.3 ~ 105.3", f"잡는 폭 {ck['w_grip']} = 가운데 근처"],
            ["잡는 힘 (카탈로그)", "한쪽 약 45 N", f"볼트 한 개 약 {ck['bolt_t_each']} N 당김"],
            ["뚜껑만 들면 본체 빠짐 (12-10)", "자석 23 ↔ 스프링 22 N", "긴 손가락이 본체 12 잡음"],
            ["뚜껑 바닥 · 본체 간섭", "뚜껑 아래 62.31 · 턱 58.31", f"짧은 손가락 +{ck['short_to_body']:.0f} · 바닥 +{ck['short_to_floor']:.0f}"],
            ["출력량 (한 개)", "-", "긴 약 12 g · 짧은 약 8.5 g"]]
    data = {"title": "그리퍼 손가락 — 전문가안 한 몸 버전 (2026-12-12, 목업)",
            "subtitle": "어댑터와 끝을 한 부품으로 합쳤습니다. 판 아래 끝으로 높이를 잡고, 불확실한 판 구멍은 세로 긴 구멍 + 옆에서 넣는 너트로 조이기만 합니다. 긴 · 짧은 손가락은 각각 한 부품이고 볼트 2개로 바꿉니다. 출력 파일은 확정 뒤 만듭니다.",
            "h": {"steps": "단계별 보기", "tools": "조건표", "checks": "정할 것 · 확인할 것", "cautions": "근거 · 어림"},
            "meshes": meshes, "instances": insts, "groups": groups, "steps": steps, "tags": tags,
            "fg": {"fL": [0, 0, 0], "bL": [0, 0, 0], "nP": [0, q.HOLE_Y, pb + q.H_DRAW + R0], "nM": [0, -q.HOLE_Y, pb + q.H_DRAW + R0]},
            "final": 5, "done_cam": wide, "tools": rows,
            "checks": ["닫힘 센서 자리: 잡는 폭이 89.4입니다. 센서를 지금 83.0 자리에서 옮겨 맞춰야 합니다. 못 옮기면 두께 5.3에 너트가 안 들어가서 이 구조는 쓸 수 없습니다.",
                       "M3 × 8 볼트 4 · M3 너트 4 (그리퍼 한 대, 손가락 2개)가 공구함에 있는지.",
                       "판 바깥 구멍이 접시 모양이면 판 볼트도 접시머리로 하면 머리가 판 밖으로 안 나옵니다.",
                       "고무 패드 두께가 1이 아니면 앞벽(2.4)을 그만큼 바꿔 같은 폭을 맞춥니다.",
                       "처음엔 짧은 손가락 1개만 뽑아(약 8.5 g) 판에 달아 보고, 맞으면 나머지를 뽑습니다."],
            "cautions": [["흰 판:", "12-12 사진 14번 캘리퍼 폭 38.4, 13번 높이 약 42.5, 12-11 사진 두께 3.2, 구멍 Ø3.7. 구멍 높이는 사진 7.6 ~ 8.2 · 12-12 실물 맞춤 8.5 ~ 9.3. 구멍 사이 사진 28.2 ~ 28.9."],
                         ["그리퍼:", "12-11 캘리퍼 사진: 다 열림 105.3 · 다 닫힘 74.3 · 센서 켜지는 폭 83.0. 힘 45 N은 같은 형식 카탈로그 0.5 MPa 값. 조 위치 · 육각 나사 위치는 사진 어림."],
                         ["팩:", "4셀 v7 s2 모델 높이. 자석 · 스프링 힘은 12-10 실측에서 계산."],
                         ["힘 계산:", "판 아래 20 지점을 45 N으로 미는 가장 나쁜 경우를 판 아래 끝을 축으로 보고, 볼트(높이 8.5)만 받는다고 계산. 갈고리가 함께 받으면 더 작아짐."]],
            "unverified": "목업입니다. 출력 파일은 없습니다. 그리퍼 쪽 모양 일부(조 · 육각 나사)는 사진 어림이고, 실물에 달아 보지 않았습니다."}
    html = (HERE / "viewer_grip_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    OUT.write_text(html, encoding="utf-8")
    print(f"목업: 형상 {len(meshes)}종, 삼각형 {sum(m['n'] for m in meshes.values())}, {len(html.encode('utf-8')) / 1e6:.2f} MB → {OUT}")


if __name__ == "__main__":
    main()
