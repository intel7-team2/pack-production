"""전문가 방식 손가락(어댑터 + 바꿔 끼우는 끝) 도면 그림 + 3D 목업 (2026-12-12 밤)
    python build_grip_pro_1212.py          → ../그리퍼손가락_전문가안_도면_1212.png, ../그리퍼손가락_전문가안_목업_1212.html
    python build_grip_pro_1212.py --sheet  → 그림만
출력용 파일은 만들지 않는다 (확정 뒤).
"""
import json
import sys
from pathlib import Path

import cadquery as cq
from PIL import Image, ImageDraw, ImageFont

import pack_model as b
import pack_v7 as v
import build_v7mag as mg
import jig_v7 as j
import grip_v3 as g3
import grip_pro as p
from build_v7 import located
from build_viewer import mesh_blob
from ortho_render import render, iso, to_px

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "그리퍼손가락_전문가안_목업_1212.html"
PNG = HERE.parent / "그리퍼손가락_전문가안_도면_1212.png"
F = lambda s, bold=False: ImageFont.truetype("C:/Windows/Fonts/malgunbd.ttf" if bold else "C:/Windows/Fonts/malgun.ttf", int(s))
NAVY, INK, SUB = (31, 45, 90), (34, 40, 52), (96, 100, 114)
C_AD, C_TIP, C_PL, C_HW, C_PAD, C_PACK = (90, 140, 215), (242, 154, 58), (244, 244, 240), (150, 154, 164), (50, 50, 54), (222, 210, 176)
RED, GREEN = (205, 50, 50), (40, 150, 80)


def sec_faces(shape, y):
    pl = cq.Face.makePlane(600, 600, basePnt=(0, y, 60), dir=(0, 1, 0))
    return shape.intersect(pl).Faces()


def draw_sec(dr, shapes, y, proj, lw=2):
    allf = []
    for shp, col in shapes:
        try:
            fs = sec_faces(shp, y)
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


def note(dr, xy, to, text, col=INK, f=None):
    f = f or F(17)
    dr.line([xy, to], fill=col, width=2)
    dr.ellipse([xy[0] - 4, xy[1] - 4, xy[0] + 4, xy[1] + 4], fill=col)
    bb = dr.textbbox(to, text, font=f, anchor="lm")
    dr.rectangle([bb[0] - 4, bb[1] - 2, bb[2] + 4, bb[3] + 2], fill=(255, 255, 255))
    dr.text(to, text, font=f, fill=col, anchor="lm")


def panel(dr, x, y, w, h, title):
    dr.rectangle([x, y, x + w, y + h], outline=(205, 209, 218), width=2)
    dr.text((x + 12, y + 8), title, font=F(22, True), fill=NAVY)


def make_sheet():
    ad, tl, ts = p.adapter().val(), p.tip_long().val(), p.tip_short().val()
    pl, bo, nu, sc = p.plate().val(), p.plate_bolts().val(), p.plate_nuts().val(), p.tip_screws().val()
    pad_l = p.pad(p.LONG_BOT).val()
    ck = p.checks()
    W, H = 2200, 1390
    im = Image.new("RGB", (W, H), "white")
    dr = ImageDraw.Draw(im)
    dr.text((24, 14), "그리퍼 손가락 — 처음부터 다시 한 설계: 어댑터 + 바꿔 끼우는 손가락 끝", font=F(36, True), fill=NAVY)
    dr.text((24, 62), "파랑 = 어댑터(판에 한 번 고정) · 주황 = 손가락 끝(긴 / 짧은 교체) · 흰색 = 그리퍼 흰 판 · 회색 = M3 볼트 · 너트 · 검정 = 고무 패드   (왼쪽 손가락, 긴 끝을 단 상태)",
            font=F(18), fill=SUB)
    top = 100
    k = 9.0
    zlo, zhi = p.PB - 24, p.PB + 26
    # ① 바깥 정면
    box = (-25, zlo, 25, zhi)
    items = [(ad, C_AD), (tl, C_TIP), (pl, C_PL), (bo, C_HW), (nu, C_HW), (sc, C_HW)]
    x0, y0 = 24, top
    panel(dr, x0, y0, 470, 560, "① 바깥에서 본 정면")
    r = render(items, "xm", box, k)
    im.paste(r, (x0 + 10, y0 + 44))
    P = lambda q: tuple(a + b2 for a, b2 in zip(to_px("xm", box, k, q), (x0 + 10, y0 + 44)))
    # 볼트가 들어갈 수 있는 높이 띠
    for s in (-1, 1):
        a1 = P((0, s * p.HOLE_Y - 2.2, p.PB + p.BZ1 + 1.5))
        a2 = P((0, s * p.HOLE_Y + 2.2, p.PB + p.BZ0 - 1.5))
        dr.rectangle([min(a1[0], a2[0]), a1[1], max(a1[0], a2[0]), a2[1]], outline=GREEN, width=3)
    note(dr, P((0, -p.HOLE_Y - 2, p.PB + p.BZ1 + 1.5)), (x0 + 190, y0 + 70), "초록 칸 안 어디든 볼트가 들어감", GREEN)
    note(dr, P((0, 15, p.PB + 2)), (x0 + 250, y0 + 330), "갈고리: 판 바깥면을 받침", INK)
    note(dr, P((0, 0, p.PB)), (x0 + 250, y0 + 380), "판 아래 끝 = 높이 기준", RED)
    # ② 팩 쪽 정면 (패드 뗌)
    x1 = x0 + 490
    panel(dr, x1, y0, 470, 560, "② 팩 쪽에서 본 정면 (패드 뗌)")
    r = render([(ad, C_AD), (tl, C_TIP), (pl, C_PL)], "xp", box, k)
    im.paste(r, (x1 + 10, y0 + 44))
    P2 = lambda q: tuple(a + b2 for a, b2 in zip(to_px("xp", box, k, q), (x1 + 10, y0 + 44)))
    note(dr, P2((0, 0, p.PB + 8)), (x1 + 190, y0 + 90), "잡는 면 = 끝의 앞벽 (패드 자리)", INK)
    note(dr, P2((0, 15, p.LONG_BOT + 3)), (x1 + 240, y0 + 470), "긴 끝: 본체까지 12 잡음", INK)
    # ③ 옆 단면 A-A (판 볼트) ④ B-B (끝 나사)
    ks = 11.0
    for i, (ysec, title) in enumerate(((p.HOLE_Y, "③ 옆 단면 — 판 볼트 지나는 곳"), (p.TS_Y, "④ 옆 단면 — 끝 고정 나사 지나는 곳"))):
        xs = x1 + 490 + i * 600
        panel(dr, xs, y0, 580, 560, title)
        u0, z0 = -p.PACK_HALF - 18, p.PB - 23
        Pq = lambda q, xs=xs: (xs + 30 + (q.x - u0) * ks, y0 + 530 - (q.z - z0) * ks)
        xp = xs + 30 + (-p.PACK_HALF - u0) * ks
        dr.line([xp, y0 + 50, xp, y0 + 530], fill=(200, 180, 130), width=3)
        dr.text((xp + 6, y0 + 54), "팩 옆면", font=F(15), fill=(160, 140, 90))
        clip = cq.Workplane("XY").box(200, 200, 43, centered=False).translate((-150, -100, z0)).val()
        draw_sec(dr, [(pl.intersect(clip), C_PL), (ad, C_AD), (tl, C_TIP), (pad_l, C_PAD), (bo, C_HW), (nu, C_HW), (sc, C_HW)], ysec, Pq)
        V = lambda u, z: Pq(cq.Vector(-p.PACK_HALF - u, 0, z))
        if i == 0:
            note(dr, V(p.U_AF + 1.3, p.PB + p.H_DRAW), (xs + 330, y0 + 120), "너트: 홈 안에서 위아래로 미끄러짐")
            note(dr, V(p.U_PO + 1.2, p.PB + p.H_DRAW), (xs + 330, y0 + 170), "M3 × 8 볼트 (판 바깥에서)")
            note(dr, V(p.U_HI + 1.2, p.PB + 2), (xs + 330, y0 + 330), "갈고리 (판 두께 + 0.3)")
            note(dr, V(p.U_PI + 1.5, p.PB - 3), (xs + 330, y0 + 380), "턱: 판 아래 끝이 얹힘", RED)
            note(dr, V(0.5, p.PB + 5), (xs + 330, y0 + 230), f"두께 {p.T_GRIP} = 패드 1 + 끝 2.7 + 어댑터 4.8")
        else:
            note(dr, V(p.TS_U, p.PB - 3.1), (xs + 330, y0 + 300), "턱 안 너트 (앞에서 밀어 넣음)")
            note(dr, V(p.TS_U, p.TIP_BLOCK_BOT + 0.5), (xs + 330, y0 + 400), "M3 × 8 접시머리 (아래에서)")
            note(dr, V(2.0, p.PB + 12), (xs + 330, y0 + 160), "끝 앞벽이 어댑터 앞면에 기댐")
    # ⑤ 분해 그림
    y1 = top + 580
    panel(dr, 24, y1, 760, 690, "⑤ 분해 그림 — 조립 순서 ① → ④")
    view = iso(-125, 22)
    ex_items = [(ad, C_AD), (pl, C_PL),
                (bo.translate(cq.Vector(-16, 0, 0)), C_HW), (nu.translate(cq.Vector(14, 0, 0)), C_HW),
                (tl.translate(cq.Vector(0, 0, -26)), C_TIP), (sc.translate(cq.Vector(0, 0, -44)), C_HW)]
    import numpy as np
    ex_, ey_, _ = view
    pts = []
    for s_, _c in ex_items:
        bb_ = s_.BoundingBox()
        for cx_ in (bb_.xmin, bb_.xmax):
            for cy_ in (bb_.ymin, bb_.ymax):
                for cz_ in (bb_.zmin, bb_.zmax):
                    q_ = np.array([cx_, cy_, cz_]); pts.append((q_ @ ex_, q_ @ ey_))
    pts = np.array(pts)
    bx = (pts[:, 0].min() - 4, pts[:, 1].min() - 4, pts[:, 0].max() + 4, pts[:, 1].max() + 4)
    ki = min(420 / (bx[2] - bx[0]), 630 / (bx[3] - bx[1]))
    r = render(ex_items, view, bx, ki)
    im.paste(r, (34, y1 + 44))
    Pi = lambda q: tuple(a + b2 for a, b2 in zip(to_px(view, bx, ki, q), (34, y1 + 44)))
    X = lambda u: -p.PACK_HALF - u
    note(dr, Pi((X(p.U_HO), -21, p.PB - 3)), (470, y1 + 300), "① 어댑터를 판 아래 끝에 걸어 올림", NAVY, F(18, True))
    note(dr, Pi((X(p.U_PO) - 18, 14.2, p.PB + 8.5)), (470, y1 + 200), "② 볼트를 판 바깥에서, 너트를 앞에서", NAVY, F(18, True))
    note(dr, Pi((X(3), 21, p.PB - 30)), (470, y1 + 420), "③ 손가락 끝을 아래에서 밀어 올림", NAVY, F(18, True))
    note(dr, Pi((X(p.TS_U), -11, p.PB - 52)), (470, y1 + 560), "④ 아래에서 접시머리 2개", NAVY, F(18, True))
    # ⑥ 긴 끝 · 짧은 끝 + 팩 (단면 y = 0)
    x6 = 804
    panel(dr, x6, y1, 700, 690, "⑥ 긴 끝 · 짧은 끝 (팩 가운데 단면)")
    pack = [it for it in mg.kind_items(v.pack_items("v7"), "s2") if it["role"] in ("body", "lid", "top", "bottom")]
    packs = [located(it) for it in pack]
    ks2 = 6.2
    for i, (tip, title, fb) in enumerate(((tl, "긴 끝: 팩 옮기기", p.LONG_BOT), (ts, "짧은 끝: 뚜껑만", p.SHORT_FRONT_BOT))):
        xx = x6 + 20 + i * 345
        u0, z0 = -p.PACK_HALF - 16, 44
        Pq = lambda q, xx=xx: (xx + (q.x - u0) * ks2, y1 + 660 - (q.z - z0) * ks2)
        dr.text((xx, y1 + 44), title, font=F(18, True), fill=INK)
        clip = cq.Workplane("XY").box(60, 200, 150, centered=False).translate((-p.PACK_HALF - 20, -100, 46)).val()
        shapes = []
        for s_, it_ in zip(packs, pack):
            if i == 1 and it_["role"] not in ("lid", "top"):
                continue
            q_ = s_.intersect(clip)
            if not q_.isNull() and q_.Faces():
                shapes.append((q_, C_PACK))
        clp = cq.Workplane("XY").box(200, 200, 30, centered=False).translate((-150, -100, p.PB)).val()
        draw_sec(dr, shapes + [(pl.intersect(clp), C_PL), (ad, C_AD), (tip, C_TIP), (p.pad(fb).val(), C_PAD)], 0.0, Pq, lw=1)
        if i == 1:
            fl = Pq(cq.Vector(-p.PACK_HALF - 16, 0, p.LID_LOW))
            dr.line([fl[0], fl[1], fl[0] + 300, fl[1]], fill=(120, 120, 120), width=3)
            dr.text((fl[0] + 2, fl[1] + 6), "바닥", font=F(15), fill=SUB)
            note(dr, Pq(cq.Vector(-p.PACK_HALF - 10, 0, p.TIP_BLOCK_BOT)), (xx + 200, y1 + 655), f"바닥과 {ck['short_block_to_floor']:.0f}", RED, F(15))
            note(dr, Pq(cq.Vector(-p.PACK_HALF - 1, 0, p.SHORT_FRONT_BOT)), (xx + 190, y1 + 590), f"뚜껑 아래 끝 + {ck['short_to_body']:.0f}", RED, F(15))
        else:
            note(dr, Pq(cq.Vector(-p.PACK_HALF - 1, 0, p.LONG_BOT + 5)), (xx + 190, y1 + 560), "본체 12 잡음", RED, F(15))
    # ⑦ 요점
    x7 = 1524
    panel(dr, x7, y1, 652, 690, "⑦ 조정 · 확인")
    lines = [("판 구멍이 어디 있든", True),
             (f"  높이 {ck['hole_z'][0]} ~ {ck['hole_z'][1]}, 구멍 사이 {ck['pitch_ok'][0]} ~ {ck['pitch_ok'][1]}이면 달림", False),
             ("  (근거 범위 7.6 ~ 9.3 · 27.6 ~ 28.9를 다 받음)", False),
             ("손가락 높이는 판 아래 끝이 정함", True),
             ("  구멍 높이와 상관없이 늘 같은 높이 → 티칭 그대로", False),
             ("긴 끝 ↔ 짧은 끝: 아래 나사 2개만 풀고 바꿈", True),
             ("  닳거나 깨지면 끝만 다시 뽑음 (어댑터는 그대로)", False),
             ("모든 체결 = M3 쇠 볼트 + 너트", True),
             ("  손가락 하나에 M3 × 8 둥근머리 2 · 접시머리 2 · 너트 4", False),
             ("꺾이는 힘(가장 나쁠 때)", True),
             (f"  판 아래 20에서 45 N → 볼트 한 개 약 {ck['bolt_t_each']} N 당김 (M3는 수백 N 이상)", False),
             ("잡는 폭 = 행정 가운데", True),
             (f"  흰 판 바깥 {ck['w_grip']} (가운데 {ck['w_mid']}), 열림 여유 한쪽 {ck['open_side']} · 더 닫힐 여유 {ck['close_side']}", False),
             ("  → 닫힘 센서를 83.0 자리에서 89.4 자리로 옮겨 맞춤 (결정 필요)", False),
             ("틈 점검", True),
             (f"  조 아랫면과 {ck['top_to_jaw']} · 갈고리 ↔ 판 구멍 접시 {ck['hook_to_hole']} · 다 열면 바깥 {ck['open_outer']}", False)]
    yy = y1 + 48
    for t, bold in lines:
        dr.text((x7 + 16, yy), t, font=F(17, bold), fill=NAVY if bold else INK)
        yy += 38 if bold else 33
    im.save(PNG)
    return PNG


def main():
    ck = p.checks()
    print(ck)
    print("그림:", make_sheet())
    if "--sheet" in sys.argv:
        return
    pb = p.PB
    pack = [it for it in mg.kind_items(v.pack_items("v7"), "s2") if it["role"] in ("bottom", "body", "lid", "top")]
    cutter = cq.Workplane("XY").box(200, 200, 400, centered=False).translate((0, -200 + 11.0, -50)).val()   # 오른쪽 손가락은 y = 11에서 잘라 끝 나사 · 볼트 단면이 보이게
    R = lambda s: s.mirror("YZ").cut(cutter)
    ALU, WHITE, JIGC = (0.78, 0.80, 0.83), (0.93, 0.93, 0.92), (0.86, 0.85, 0.80)
    AD, TIP, HW, PADC = (0.35, 0.55, 0.85), (0.95, 0.60, 0.20), (0.58, 0.60, 0.65), (0.15, 0.15, 0.16)
    ad, tl, ts = p.adapter().val(), p.tip_long().val(), p.tip_short().val()
    pl, bo, nu, sc = p.plate().val(), p.plate_bolts().val(), p.plate_nuts().val(), p.tip_screws().val()
    pdl, pds = p.pad(p.LONG_BOT).val(), p.pad(p.SHORT_FRONT_BOT).val()
    # (key, 범례, 형상, 색, 나오는 단계, 마지막 단계, 움직임 묶음)
    parts = [("pallet", "base", b.make_jig().val(), ALU, 5, 0, None), ("guide", "base", j.make_guide_v7().val(), JIGC, 5, 0, None),
             ("body_g", "grip", p.body().val(), ALU, 1, 0, None),
             ("jaw_l", "grip", p.jaw().val(), ALU, 1, 0, None), ("jaw_r", "grip", R(p.jaw().val()), ALU, 1, 0, None),
             ("cap_l", "grip", p.caps().val(), HW, 1, 0, None), ("cap_r", "grip", R(p.caps().val()), HW, 1, 0, None),
             ("plate_l", "plate", pl, WHITE, 1, 0, None), ("plate_r", "plate", R(pl), WHITE, 1, 0, None),
             ("ad_l", "ad", ad, AD, 2, 0, "aL"), ("ad_r", "ad", R(ad), AD, 2, 0, None),
             ("bo_l", "hw", bo, HW, 3, 0, "bL"), ("bo_r", "hw", R(bo), HW, 3, 0, None),
             ("nu_l", "hw", nu, HW, 3, 0, "nL"), ("nu_r", "hw", R(nu), HW, 3, 0, None),
             ("tl_l", "tip", tl, TIP, 4, 5, "tL"), ("tl_r", "tip", R(tl), TIP, 4, 5, None),
             ("pdl_l", "pad", pdl, PADC, 4, 5, "tL"), ("pdl_r", "pad", R(pdl), PADC, 4, 5, None),
             ("sc_l", "hw", sc, HW, 4, 0, "sL"), ("sc_r", "hw", R(sc), HW, 4, 0, None),
             ("ts_l", "tip", ts, TIP, 6, 0, None), ("ts_r", "tip", R(ts), TIP, 6, 0, None),
             ("pds_l", "pad", pds, PADC, 6, 0, None), ("pds_r", "pad", R(pds), PADC, 6, 0, None)]
    for it in pack:
        role = it["role"]
        shp = located(it).cut(cutter.translate(cq.Vector(0, -11.0, 0)))
        if role in ("lid", "top"):
            parts.append((f"pack_{role}", "pack", shp, tuple(it["color"]), 1, 0, None))
        else:
            parts.append((f"pack_{role}", "pack", shp, tuple(it["color"]), 1, 5, None))
    meshes, insts = {}, []
    for key, grp, shp, col, st, u, fg in parts:
        meshes[key] = mesh_blob(shp, 0.03 if grp in ("ad", "tip", "pad", "hw") else 0.06, 0.3)
        bb = shp.BoundingBox()
        d = {"m": key, "g": grp, "p": [0, 0, 0], "rx": 0, "rz": 0, "c": [round(c, 3) for c in col], "st": st,
             "bb": [round(q, 2) for q in (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)]}
        if u:
            d["u"] = u
        if fg:
            d["fg"] = fg
        insts.append(d)
    groups = [{"id": "base", "label": "팔레트 + 받침틀 v7", "color": list(JIGC), "shell": False, "kind": "기존"},
              {"id": "pack", "label": "4셀 팩 v7 (앞쪽은 잘라 보임)", "color": [0.80, 0.76, 0.66], "shell": True, "kind": "출력"},
              {"id": "grip", "label": "그리퍼 몸통 · 조 · 육각 나사 (사진 어림)", "color": list(ALU), "shell": False, "kind": "기존"},
              {"id": "plate", "label": "흰 판 (두께 3.2 · 폭 38.4 · 구멍 Ø3.7)", "color": list(WHITE), "shell": False, "kind": "기존"},
              {"id": "ad", "label": "어댑터 (판에 한 번 고정)", "color": list(AD), "shell": False, "kind": "출력"},
              {"id": "tip", "label": "손가락 끝 (긴 / 짧은 교체)", "color": list(TIP), "shell": False, "kind": "출력"},
              {"id": "pad", "label": "고무 패드", "color": list(PADC), "shell": False, "kind": "구매"},
              {"id": "hw", "label": "M3 볼트 · 너트", "color": list(HW), "shell": False, "kind": "구매"}]
    T = lambda yaw, pitch, dist, tg: {"yaw": yaw, "pitch": pitch, "dist": dist, "target": list(tg)}
    out_cam = T(-58, 14, 170, (-42, 0, pb))
    cut_cam = T(22, 10, 190, (40, 6, pb - 2))
    wide = T(-40, 16, 330, (0, 0, 60))
    up = lambda d: [[0, 0, d, 0], [1300, 0, 0, 0]]
    side = lambda d: [[0, 0, 0, d], [1100, 0, 0, 0]]
    steps = [
        dict(t="조건 — 흰 판 구멍 자리가 확실하지 않음", ms=900, cam=out_cam, kf={},
             d=["확실한 값: 판 두께 3.2 · 폭 38.4 · 판 아래 끝(곧은 모서리) · 구멍 지름 3.7 · 구멍 사이 28.4(v1에서 맞음).",
                "불확실한 값: 판 아래 끝 → 구멍 높이(7.6 ~ 9.3), 판 옆 끝 → 구멍(±0.4).",
                "그래서 확실한 면(판 아래 끝 · 판 안쪽면)으로 자리를 잡고, 불확실한 구멍은 볼트로 '조이기만' 합니다."]),
        dict(t="① 어댑터를 판 아래 끝에 걸어 올림", ms=1500, cam=out_cam, kf={"aL": up(-30)},
             d=["파란 어댑터의 턱에 판 아래 끝이 얹힙니다. 손가락 높이는 이 턱이 정합니다(구멍 높이와 상관없음).",
                "바깥 갈고리가 판 바깥면을 받쳐서, 아래쪽을 세게 잡아 꺾이려는 힘을 면으로 받습니다.",
                "판 두께 3.2에 틈 0.3. 폭 방향은 기준을 두지 않아 좌우로 조금 움직여도 됩니다(잡는 데 영향 없음)."]),
        dict(t="② M3 볼트는 판 바깥에서, 너트는 앞에서", ms=1500, cam=out_cam, kf={"bL": side(-18), "nL": side(14)},
             d=["볼트는 판 구멍(Ø3.7)을 지나 어댑터의 세로 긴 구멍으로 들어갑니다.",
                f"너트는 어댑터 앞면의 육각 홈에 넣습니다. 홈이 너트 면을 잡아 안 돌고, 위아래로만 미끄러집니다. 그래서 구멍이 높이 {p.BZ0} ~ {p.BZ1} 어디에 있어도 맞습니다.",
                "드라이버로 바깥에서 조이면 끝. PLA에 나사를 박지 않으니 여러 번 풀었다 조여도 됩니다."]),
        dict(t="③ 손가락 끝(긴)을 아래에서 밀어 올리고 ④ 접시머리 2개", ms=1600, cam=cut_cam, kf={"tL": up(-26), "sL": up(-44)},
             d=["주황 손가락 끝의 앞벽이 어댑터 앞면을 덮고, 받침이 어댑터 턱 밑에 닿습니다. 잡는 힘은 앞벽 → 어댑터 → 판으로 면끼리 전해집니다.",
                "아래에서 M3 × 8 접시머리 2개로 턱 안 너트에 조입니다. 너트는 턱 앞에서 밀어 넣어 둡니다.",
                f"한쪽 두께 {p.T_GRIP} = 패드 1 + 끝 앞벽 2.7 + 어댑터 4.8(너트가 들어갈 두께)."]),
        dict(t="팩 잡기 — 행정 가운데에서", ms=1000, cam=wide, kf={},
             d=[f"팩(66)을 잡으면 흰 판 바깥이 {ck['w_grip']}입니다. 그리퍼 행정(74.3 ~ 105.3) 가운데 {ck['w_mid']}와 거의 같습니다.",
                f"다 열면 손가락과 팩 사이가 한쪽 {ck['open_side']}, 잡은 뒤 더 닫힐 수 있는 길이가 한쪽 {ck['close_side']}로 고르게 남습니다.",
                "닫힘 센서는 지금 83.0 자리에 맞춰져 있습니다. 이 설계로 가면 센서를 89.4 자리로 옮겨 다시 맞춥니다(그리퍼 설명서의 보통 순서).",
                f"긴 끝은 본체를 {ck['long_body_grip']:.0f} mm 잡습니다(뚜껑만 잡으면 본체가 빠질 수 있음)."]),
        dict(t="짧은 끝으로 바꾸기 — 뚜껑만 집을 때", ms=1000, cam=cut_cam, kf={},
             d=["아래 나사 2개만 풀어 끝을 바꿉니다. 어댑터 · 볼트는 그대로라 높이도 티칭도 그대로입니다.",
                f"짧은 끝의 앞벽은 뚜껑 아래 끝보다 {ck['short_to_body']:.0f} 위에서 끝나 본체 위에 덮을 때 본체에 안 닿습니다.",
                f"받침은 뒤로 물러나 있고, 뚜껑을 바닥에 놓았을 때 바닥보다 {ck['short_block_to_floor']:.0f} 위입니다.",
                "닳거나 깨지거나 잡는 폭을 바꾸고 싶을 때도 끝만 다시 뽑으면 됩니다."]),
    ]
    tags = []
    tag = lambda q, t, k, t0=300: tags.append({"p": [round(a, 2) for a in q], "t": t, "k": k, "t0": t0})
    X = lambda u: -p.PACK_HALF - u
    tag((X(p.U_HO) - 1, 0, pb + 2), "갈고리", 2, 1400)
    tag((X(p.U_PI), 0, pb - 4), "턱 = 높이 기준", 2, 1500)
    tag((X(p.U_PO) - 3, p.HOLE_Y, pb + p.BZ1 + 3), "세로 긴 구멍", 3, 1400)
    tag((X(p.TS_U), -p.TS_Y, p.TIP_BLOCK_BOT - 3), "접시머리 2개", 4, 1500)
    tag((-60, 0, pb + 10), f"판 바깥 {ck['w_grip']}", 5)
    tag((-X(1), 14, p.SHORT_FRONT_BOT - 2), "짧은 끝", 6)
    rows = [["조건 (근거)", "값", "설계에서"],
            ["흰 판 두께 (12-11 사진)", "3.2", "갈고리 틈 0.3"],
            ["흰 판 폭 (12-12 캘리퍼)", "38.4", "기준 안 함 (어댑터 폭 42)"],
            ["판 구멍 · 사이 (캘리퍼 · v1)", "Ø3.7 · 28.4", f"긴 구멍 폭 4.4 → 사이 {ck['pitch_ok'][0]} ~ {ck['pitch_ok'][1]}"],
            ["판 아래 끝 → 구멍 높이", "7.6 ~ 9.3 (불확실)", f"긴 구멍 {p.BZ0} ~ {p.BZ1}"],
            ["판 바깥 육각 머리 아래", "29.85", f"갈고리 높이 {p.HOOK_H} (여유 {ck['hook_to_cap']})"],
            ["조 아랫면 (사진 어림)", "약 24", f"손가락 위 끝 18.5 (여유 {ck['top_to_jaw']})"],
            ["행정 (흰 판 바깥)", "74.3 ~ 105.3", f"잡는 폭 {ck['w_grip']} = 가운데 근처"],
            ["잡는 힘 (카탈로그)", "한쪽 약 45 N", f"볼트 한 개 약 {ck['bolt_t_each']} N 당김"],
            ["뚜껑만 들면 본체 빠짐 (12-10)", "자석 23 ↔ 스프링 22 N", "긴 끝이 본체 12 잡음"],
            ["뚜껑 바닥 · 본체 간섭", "뚜껑 아래 62.31 · 턱 58.31", f"짧은 끝 +{ck['short_to_body']:.0f} · 받침 +{ck['short_block_to_floor']:.0f}"],
            ["출력량 (한 개)", "-", "어댑터 약 7 g · 긴 끝 약 10 g · 짧은 끝 약 5 g"]]
    data = {"title": "그리퍼 손가락 — 처음부터 다시 한 설계: 어댑터 + 바꿔 끼우는 끝 (2026-12-12, 목업)",
            "subtitle": "판에 한 번 다는 어댑터(파랑)가 판 아래 끝으로 높이를 잡고, 불확실한 판 구멍은 세로 긴 구멍 + 미끄러지는 너트로 조이기만 합니다. 팩에 닿는 손가락 끝(주황)은 아래 나사 2개로 긴 · 짧은 것을 바꿔 끼웁니다. 출력 파일은 확정 뒤 만듭니다.",
            "h": {"steps": "단계별 보기", "tools": "조건표", "checks": "정할 것 · 확인할 것", "cautions": "근거 · 어림"},
            "meshes": meshes, "instances": insts, "groups": groups, "steps": steps, "tags": tags,
            "fg": {"aL": [0, 0, 0], "bL": [0, 0, 0], "nL": [0, 0, 0], "tL": [0, 0, 0], "sL": [0, 0, 0]}, "final": 5,
            "done_cam": wide, "tools": rows,
            "checks": ["닫힘 센서 자리: 이 설계는 잡는 폭이 89.4입니다. 센서를 지금 83.0 자리에서 옮겨 맞춰야 합니다. 센서를 못 옮기면 두께 5.3에 너트가 안 들어가서 이 구조는 쓸 수 없습니다.",
                       "M3 × 8 둥근머리(또는 접시머리) 4 · M3 × 8 접시머리 4 · M3 너트 8 (그리퍼 한 대, 손가락 2개)이 공구함에 있는지.",
                       "판 바깥 구멍이 접시 모양이면 판 볼트도 접시머리로 하면 머리가 판 밖으로 안 나옵니다.",
                       "고무 패드 두께가 1이 아니면 끝 앞벽(2.7)을 그만큼 줄이거나 늘려 같은 폭을 맞춥니다(끝만 다시 뽑음).",
                       "처음엔 어댑터 1개 + 짧은 끝 1개만 뽑아(합쳐 약 13 g) 판에 달아 보고, 맞으면 나머지를 뽑습니다."],
            "cautions": [["흰 판:", "12-12 사진 14번 캘리퍼 폭 38.4, 13번 높이 약 42.5, 12-11 사진 두께 3.2, 구멍 Ø3.7. 구멍 높이는 사진 7.6 ~ 8.2 · 12-12 실물 맞춤 8.5 ~ 9.3."],
                         ["그리퍼:", "12-11 캘리퍼 사진: 다 열림 105.3 · 다 닫힘 74.3 · 센서 켜지는 폭 83.0. 힘 45 N은 같은 형식 카탈로그 0.5 MPa 값. 조 위치 · 육각 나사 위치는 사진 어림."],
                         ["팩:", "4셀 v7 s2 모델 높이. 자석 · 스프링 힘과 누르는 힘은 12-10 실측에서 계산."],
                         ["힘 계산:", "판 아래 20 지점을 45 N으로 미는 가장 나쁜 경우를 판 아래 끝을 축으로 보고, 볼트(높이 8.5)만 받는다고 계산. 갈고리가 함께 받으면 더 작아짐."]],
            "unverified": "목업입니다. 출력 파일은 없습니다. 그리퍼 쪽 모양 일부(조 · 육각 나사)는 사진 어림이고, 실물에 달아 보지 않았습니다."}
    html = (HERE / "viewer_grip_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    OUT.write_text(html, encoding="utf-8")
    print(f"목업: 형상 {len(meshes)}종, 삼각형 {sum(m['n'] for m in meshes.values())}, {len(html.encode('utf-8')) / 1e6:.2f} MB → {OUT}")


if __name__ == "__main__":
    main()
