"""그리퍼 손가락 5안 비교 (2026-12-11): 3D 목업 뷰어 + 단면 비교 그림 한 장.
    python build_grip5_1211.py            → ../그리퍼손가락_5안_목업_1211.html, ../그리퍼손가락_5안_단면_1211.png
출력용 파일은 만들지 않는다 (안을 고른 뒤).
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
import grip_v2 as g
from build_v7 import located
from build_viewer import mesh_blob

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "그리퍼손가락_5안_목업_1211.html"
PNG = HERE.parent / "그리퍼손가락_5안_단면_1211.png"
ALU, WHITE, JIGC, NEW, PAD, SCREW = (0.78, 0.80, 0.83), (0.93, 0.93, 0.92), (0.86, 0.85, 0.80), (0.95, 0.60, 0.20), (0.15, 0.15, 0.16), (0.62, 0.63, 0.66)

SHORT = {"v1": "v1 (지금)", "a1": "1안 자리 파기", "a2": "2안 안장", "a3": "3안 신발", "a4": "4안 신발 + 어깨 턱", "a5": "5안 신발 + 긴 다리"}
# 힘을 무엇이 받나: (글, 종류) 종류 g = 모양이 받음, a = 나사 · 마찰에 기댐, n = 해당 없음
MATRIX_ROWS = ["흰 판에 맞는 곳", "뚜껑 누를 때 ① 뚜껑 → 손가락", "뚜껑 누를 때 ② 손가락 → 판", "아래쪽을 잡아 꺾일 때"]
MATRIX = {"v1": [("나사 2개뿐", "a"), ("마찰", "a"), ("나사", "a"), ("나사가 당겨 받음", "a")],
          "a1": [("판 옆 · 아래", "g"), ("마찰", "a"), ("아래 턱", "g"), ("나사가 당겨 받음", "a")],
          "a2": [("판 아래 · 앞뒤", "g"), ("마찰", "a"), ("아래 턱", "g"), ("바깥 턱", "g")],
          "a3": [("다섯 면", "g"), ("마찰", "a"), ("아래 턱", "g"), ("바깥 벽", "g")],
          "a4": [("다섯 면", "g"), ("어깨 턱", "g"), ("아래 턱", "g"), ("바깥 벽", "g")],
          "a5": [("다섯 면", "g"), ("뚜껑은 못 잡음", "n"), ("아래 턱", "g"), ("바깥 벽", "g")]}


# ───────────────────────────── 단면 비교 그림 ─────────────────────────────
SS = 2                      # 크게 그려 줄임
S = 8.6 * SS                # px / mm
FONT = "C:/Windows/Fonts/malgun.ttf"
FONTB = "C:/Windows/Fonts/malgunbd.ttf"
COL = dict(finger=(242, 154, 58), finger_o=(150, 84, 14), pad=(40, 40, 44), plate=(250, 250, 250), plate_o=(120, 124, 132),
           jaw=(206, 210, 216), jaw_o=(140, 144, 152), screw=(150, 153, 162), screw_o=(84, 87, 96),
           body=(232, 224, 202), lid=(219, 205, 170), top=(203, 186, 146), pack_o=(150, 136, 100),
           ink=(34, 40, 52), sub=(92, 100, 114), hi=(200, 40, 40), g=(214, 238, 218), a=(253, 232, 196), n=(232, 234, 238),
           gt=(22, 96, 50), at=(140, 82, 0), nt=(96, 102, 114))


def font(size, bold=False):
    return ImageFont.truetype(FONTB if bold else FONT, int(size * SS))


def faces_at(shape, kind, c):
    if kind == "y":
        pl = cq.Face.makePlane(600, 600, basePnt=(0, c, 60), dir=(0, 1, 0))
    else:
        pl = cq.Face.makePlane(600, 600, basePnt=(0, 0, c), dir=(0, 0, 1))
    return shape.intersect(pl).Faces()


def draw_faces(dr, faces, proj, fill, outline, lw=2):
    for f in faces:
        vs, tris = f.tessellate(0.05)
        for t in tris:
            dr.polygon([proj(vs[i]) for i in t], fill=fill)
    for f in faces:
        for e in f.Edges():
            n = max(1, int(e.Length() / 0.4))
            dr.line([proj(e.positionAt(i / n)) for i in range(n + 1)], fill=outline, width=int(lw * SS / 2 + 0.5))


def label(dr, text, at, to, f, col=None, anchor="lm"):
    col = col or COL["ink"]
    dr.line([at, to], fill=col, width=SS)
    r = 2.2 * SS
    dr.ellipse([at[0] - r, at[1] - r, at[0] + r, at[1] + r], fill=col)
    bb = dr.textbbox(to, text, font=f, anchor=anchor)
    dr.rectangle([bb[0] - 3 * SS, bb[1] - 2 * SS, bb[2] + 3 * SS, bb[3] + 2 * SS], fill=(255, 255, 255))
    dr.text(to, text, font=f, fill=col, anchor=anchor)


def make_sheet(vs):
    X0, X1 = -53.0, -24.5                 # 보이는 범위 (mm)
    ZLO, ZHI = 35.0, 41.0                 # 판 아래 끝 기준 아래 · 위
    Y0, Y1 = -26.0, 3.0
    pw = int((X1 - X0) * S)
    ph_side = int((ZLO + ZHI) * S)
    ph_top = int((Y1 - Y0) * S)
    gap, left, top = 26 * SS, 232 * SS, 104 * SS
    row_h = 34 * SS
    W = left + len(vs) * (pw + gap) + 8 * SS
    y_side = top + 34 * SS
    y_top = y_side + ph_side + 40 * SS
    y_mat = y_top + ph_top + 30 * SS
    H = y_mat + len(MATRIX_ROWS) * row_h + 74 * SS
    im = Image.new("RGB", (W, H), (255, 255, 255))
    dr = ImageDraw.Draw(im)
    fT, fH, fL, fS, fM = font(25, True), font(18, True), font(13.5), font(12.5), font(14)
    dr.text((24 * SS, 20 * SS), "그리퍼 손가락 — 지금(v1)과 다섯 가지 안", font=fT, fill=COL["ink"])
    dr.text((24 * SS, 58 * SS), "위 줄: 옆에서 본 단면 (왼쪽이 흰 판, 오른쪽이 팩)   ·   아래 줄: 작은 나사 높이에서 잘라 위에서 본 단면 (절반만)", font=fL, fill=COL["sub"])
    dr.text((24 * SS, y_side + ph_side / 2), "옆 단면", font=fH, fill=COL["sub"], anchor="lm")
    dr.text((24 * SS, y_top + ph_top / 2), "위에서 본\n단면", font=fH, fill=COL["sub"], anchor="lm", spacing=6 * SS)
    BG, FR = (247, 248, 250), (206, 210, 218)
    for i, d in enumerate(vs):
        ox = left + i * (pw + gap)
        pb, key = d["pb"], d["key"]
        fin, pads = d["finger"].val(), [p.val() for p in d["pads"]]
        plate, screws, jaw = g.plate_left(pb).val(), g.screws_left(pb).val(), g.jaw_left(pb).val()
        hi = key == "a4"
        dr.text((ox + pw / 2, top + 8 * SS), SHORT[key] + ("  (추천)" if hi else ""), font=fH, fill=COL["hi"] if hi else COL["ink"], anchor="mm")
        # ── 옆 단면: 몸은 가운데(y = 0)에서, 나사는 나사 자리에서 잘라 겹쳐 그림 ──
        z1 = pb + ZHI
        sub = Image.new("RGB", (pw, ph_side), BG); ds = ImageDraw.Draw(sub)
        ps = lambda p, z1=z1: ((p.x - X0) * S, (z1 - p.z) * S)
        qs = lambda x, z, z1=z1: ((x - X0) * S, (z1 - z) * S)
        for z0, zt, c in ((max(6.0, pb - ZLO - 1), g.JOINT, "body"), (g.JOINT, 82.81, "lid"), (82.81, g.PACK_TOP, "top")):
            ds.rectangle([qs(-33, zt), qs(X1 + 1, z0)], fill=COL[c], outline=COL["pack_o"], width=SS)
        draw_faces(ds, faces_at(jaw, "y", 0), ps, COL["jaw"], COL["jaw_o"])
        draw_faces(ds, faces_at(plate, "y", 0), ps, COL["plate"], COL["plate_o"])
        draw_faces(ds, faces_at(fin, "y", 0), ps, COL["finger"], COL["finger_o"])
        for p in pads:
            draw_faces(ds, faces_at(p, "y", 0), ps, COL["pad"], COL["pad"], 1)
        draw_faces(ds, faces_at(screws, "y", g.HOLE_PITCH / 2), ps, COL["screw"], COL["screw_o"])
        im.paste(sub, (ox, y_side))
        dr.rectangle([ox, y_side, ox + pw, y_side + ph_side], outline=FR, width=SS)
        pxz = lambda x, z, ox=ox, z1=z1: (ox + (x - X0) * S, y_side + (z1 - z) * S)
        L = lambda text, at, to, col=None, anchor="lm": label(dr, text, pxz(*at), pxz(*to), fS, col, anchor)
        if key == "v1":
            dr.text(pxz(-32.5, pb + 33.5), "알루미늄 조\n(어림)", font=fS, fill=COL["ink"], anchor="mm", align="center", spacing=4 * SS)
            L("육각 나사", (-48.5, pb + g.CAP_UP - 2), (-52.4, pb + 26.0))
            L("흰 판", (-42.6, pb + 20.5), (-52.4, pb + 17.0))
            L("작은 나사", (-46.0, pb + 8), (-52.4, pb + 2.0))
            L("손가락", (-38, pb - 12), (-52.4, pb - 14))
            L("패드", (-33.5, pb - 15), (-46.5, pb - 23))
            L("윗판", (-29.5, 84.8), (-25.0, 92.5), anchor="rm")
            L("팩 뚜껑", (-29.5, 73), (-25.0, 73), anchor="rm")
            L("팩 본체", (-29.5, 48), (-25.0, 48), anchor="rm")
        if key == "a1":
            L("아래 턱", (-42.6, pb - 0.4), (-52.4, pb - 12), COL["hi"])
        if key == "a2":
            L("바깥 턱 14", (-46.0, pb + 12.5), (-52.4, pb + 21), COL["hi"])
            L("아래 턱", (-43.0, pb - 0.4), (-52.4, pb - 12), COL["hi"])
        if key == "a3":
            L("바깥 벽 20", (-45.8, pb + 18.5), (-52.4, pb + 26), COL["hi"])
            L("아래 턱", (-43.0, pb - 0.4), (-52.4, pb - 12), COL["hi"])
        if key == "a4":
            L("어깨 턱", (-32.0, g.PACK_TOP + 1.6), (-28.0, g.PACK_TOP + 9), COL["hi"], "mm")
            L("본체 쪽 0.3 앞으로", (-34.1, g.JOINT - 6), (-52.4, pb - 27), COL["hi"])
            L("아래 턱", (-43.0, pb - 0.4), (-52.4, pb - 12), COL["hi"])
        if key == "a5":
            L("뚜껑 쪽은 띄움", (-34.4, 76), (-52.4, pb - 10), COL["hi"])
            L("본체만 잡는 띠 22", (-34.5, 50), (-52.4, pb - 27), COL["hi"])
        # ── 위에서 본 단면 ──
        zc = pb + g.HOLE_UP
        sub = Image.new("RGB", (pw, ph_top), BG); dt = ImageDraw.Draw(sub)
        pt = lambda p: ((p.x - X0) * S, (p.y - Y0) * S)
        dt.rectangle([((-33 - X0) * S, -5), (pw + 5, ph_top + 5)], fill=COL["lid"], outline=COL["pack_o"], width=SS)
        draw_faces(dt, faces_at(plate, "z", zc), pt, COL["plate"], COL["plate_o"])
        draw_faces(dt, faces_at(fin, "z", zc), pt, COL["finger"], COL["finger_o"])
        for p in pads:
            draw_faces(dt, faces_at(p, "z", zc), pt, COL["pad"], COL["pad"], 1)
        draw_faces(dt, faces_at(screws, "z", zc), pt, COL["screw"], COL["screw_o"])
        for k in range(0, pw, 14 * SS):                                   # 가운데선
            dt.line([(k, (0 - Y0) * S), (k + 7 * SS, (0 - Y0) * S)], fill=(150, 156, 168), width=SS)
        im.paste(sub, (ox, y_top))
        dr.rectangle([ox, y_top, ox + pw, y_top + ph_top], outline=FR, width=SS)
        pxy = lambda x, y, ox=ox: (ox + (x - X0) * S, y_top + (y - Y0) * S)
        Lt = lambda text, at, to, col=None, anchor="lm": label(dr, text, pxy(*at), pxy(*to), fS, col, anchor)
        if key == "v1":
            Lt("판 폭 39.5", (-42.6, -19.6), (-52.5, -23.5))
            Lt("가운데", (-50.0, 0.0), (-52.5, -3.5))
        if key == "a1":
            Lt("옆 레일", (-42.2, -21.2), (-52.5, -24.0), COL["hi"])
        if key == "a2":
            Lt("옆은 열림", (-42.6, -20.2), (-52.5, -23.8))
            Lt("나사 창", (-46.3, -11.5), (-52.5, -7.0), COL["hi"])
        if key in ("a3", "a4", "a5"):
            Lt("옆 벽", (-42.8, -21.2), (-52.5, -24.0), COL["hi"])
        # ── 힘을 무엇이 받나 ──
        for r, (text, kind) in enumerate(MATRIX[key]):
            y = y_mat + r * row_h
            dr.rounded_rectangle([ox, y + 3 * SS, ox + pw, y + row_h - 3 * SS], radius=6 * SS, fill=COL[kind])
            dr.text((ox + pw / 2, y + row_h / 2), text, font=fM, fill=COL[kind + "t"], anchor="mm")
    for r, text in enumerate(MATRIX_ROWS):
        dr.text((24 * SS, y_mat + r * row_h + row_h / 2), text, font=fL, fill=COL["ink"], anchor="lm")
    yk = y_mat + len(MATRIX_ROWS) * row_h + 18 * SS
    x = left
    for kind, text in (("g", "모양(턱 · 벽)이 받음"), ("a", "나사 · 마찰에 기댐"), ("n", "이 안으로는 안 됨")):
        dr.rounded_rectangle([x, yk, x + 22 * SS, yk + 22 * SS], radius=5 * SS, fill=COL[kind])
        dr.text((x + 30 * SS, yk + 11 * SS), text, font=fL, fill=COL["ink"], anchor="lm")
        x += (30 + 8) * SS + int(dr.textlength(text, font=fL)) + 24 * SS
    dr.text((x + 10 * SS, yk + 11 * SS), "그리퍼 쪽 모양(조 · 나사 위치)은 사진 어림입니다. 옆 단면의 나사는 나사 자리에서 잘라 겹쳐 그렸습니다.", font=fL, fill=COL["sub"], anchor="lm")
    im = im.resize((W // SS, H // SS), Image.LANCZOS)
    im.save(PNG)
    return im.size


# ───────────────────────────── 3D 목업 ─────────────────────────────
def main():
    vs = [fn() for fn in g.VARIANTS]
    nums = {d["key"]: g.numbers(d) for d in vs}
    for k, n in nums.items():
        print(n)
    print("단면 그림:", make_sheet(vs), PNG)
    if "--sheet" in sys.argv:
        return

    pack = [it for it in mg.kind_items(v.pack_items("v7"), "s2") if it["role"] in ("bottom", "body", "lid", "top")]
    cutter = cq.Workplane("XY").box(200, 200, 400, centered=False).translate((0, -200, -50)).val()   # x > 0, y < 0 을 잘라 냄
    R = lambda wp: g.mirror_x(wp).val().cut(cutter)
    L = lambda wp: wp.val()
    # (key, 범례 그룹, 형상, 색, 나오는 단계, 마지막 단계, 움직임 그룹)
    parts = [("pallet", "base", b.make_jig().val(), ALU, 1, 0, None),
             ("guide", "base", j.make_guide_v7().val(), JIGC, 1, 0, None),
             ("body_g", "grip", g.body().val(), ALU, 1, 0, "gB"),
             ("jaw_l", "grip", L(g.jaw_left()), ALU, 1, 0, "gL"), ("jaw_r", "grip", R(g.jaw_left()), ALU, 1, 0, "gR"),
             ("plate_l", "plate", L(g.plate_left()), WHITE, 1, 0, "gL"), ("plate_r", "plate", R(g.plate_left()), WHITE, 1, 0, "gR"),
             ("scr_l", "grip", L(g.screws_left()), SCREW, 1, 0, "gL"), ("scr_r", "grip", R(g.screws_left()), SCREW, 1, 0, "gR")]
    for it in pack:
        parts.append((f"pack_{it['role']}", "pack", located(it).cut(cutter), tuple(it["color"]), 1, 0, "pk"))
    for i, d in enumerate(vs, start=1):
        dz = g.PB0 - d["pb"]                                    # 그리퍼를 기본 높이에 그려 두고 단계에서 올림
        fin = d["finger"].translate((0, 0, dz))
        parts.append((f"{d['key']}_l", "new", L(fin), NEW, i, i, "gL"))
        parts.append((f"{d['key']}_r", "new", R(fin), NEW, i, i, "gR"))
        for k, p in enumerate(d["pads"]):
            p = p.translate((0, 0, dz))
            parts.append((f"{d['key']}_pl{k}", "pad", L(p), PAD, i, i, "gL"))
            parts.append((f"{d['key']}_pr{k}", "pad", R(p), PAD, i, i, "gR"))

    meshes, insts = {}, []
    for key, grp, shp, col, st, u, fg in parts:
        meshes[key] = mesh_blob(shp, 0.03 if grp in ("new", "pad") else 0.06, 0.3)
        bb = shp.BoundingBox()
        d = {"m": key, "g": grp, "p": [0, 0, 0], "rx": 0, "rz": 0, "c": [round(c, 3) for c in col], "st": st,
             "bb": [round(q, 2) for q in (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)]}
        if u:
            d["u"] = u
        if fg:
            d["fg"] = fg
        insts.append(d)
    groups = [{"id": "base", "label": "팔레트 + 받침틀 v7", "color": list(JIGC), "shell": False, "kind": "기존"},
              {"id": "pack", "label": "4셀 팩 v7 (오른쪽 앞은 잘라 보임)", "color": [0.80, 0.76, 0.66], "shell": True, "kind": "출력"},
              {"id": "grip", "label": "그리퍼 몸통 · 조 · 나사 (사진 어림 모양)", "color": list(ALU), "shell": False, "kind": "기존"},
              {"id": "plate", "label": "흰 판 (두께 3.2 · 폭 39.5 · 높이 43.8)", "color": list(WHITE), "shell": False, "kind": "기존"},
              {"id": "new", "label": "손가락 (단계마다 다른 안)", "color": list(NEW), "shell": False, "kind": "출력"},
              {"id": "pad", "label": "고무 패드 (1 mm로 그림)", "color": list(PAD), "shell": False, "kind": "구매"}]

    T = lambda yaw, pitch, dist, tg: {"yaw": yaw, "pitch": pitch, "dist": dist, "target": list(tg)}
    cam = T(14, 9, 300, (14, 0, 76))
    cam_tall = T(14, 9, 320, (14, 0, 70))
    still = [[0, 0, 0, 0]]

    def K(d):
        up = [[0, 0, d["pb"] - g.PB0, 0]]
        return {"gL": up, "gR": up, "gB": up, "pk": still}

    n = nums
    steps = [
        dict(t="v1 (지금 출력 파일) — 블록 하나 + 나사 2개", ms=1200, cam=cam, kf=K(vs[0]),
             d=["오른쪽 앞 4분의 1을 잘라 낸 그림입니다. 오른쪽 손가락과 흰 판이 어떻게 붙는지 단면으로 보입니다.",
                "손가락 뒷면이 판에 평평하게 닿기만 합니다. 위치를 잡아 주는 것은 나사 2개뿐이라, 나사 구멍 틈만큼 움직일 수 있습니다.",
                f"판 아래로 {n['v1']['hang']:.0f} mm 내려온 부분을 세게 잡으면 판 아래 끝을 축으로 꺾이려 하고, 그 힘을 나사 2개가 당겨서 받습니다(가장 나쁜 경우 약 {n['v1']['react']} N).",
                "뚜껑을 스프링에 대고 누를 때는 고무 패드의 마찰과 나사만으로 버팁니다."]),
        dict(t="1안 자리 파기형 — 판이 손가락 뒷면에 들어앉음", ms=1200, cam=cam, kf=K(vs[1]),
             d=["손가락 뒷면에 판 모양대로 자리를 팠습니다. 양옆 레일이 판 옆 모서리를, 아래 턱이 판 아래 끝을 받습니다.",
                "좌우 · 높이가 판에 맞춰 정해지고, 뚜껑을 누르는 힘은 아래 턱이 받습니다.",
                "꺾이는 힘은 v1처럼 나사가 받습니다. v1에서 가장 적게 바꾸는 안입니다."]),
        dict(t="2안 안장형 — 판 아래 끝에 U자로 걸터앉음", ms=1200, cam=cam, kf=K(vs[2]),
             d=[f"판 아래 끝이 U자 홈(폭 {g.SLOT})에 들어갑니다. 바깥 턱(높이 14)이 판을 뒤에서 받쳐서, 꺾이는 힘을 나사 대신 턱이 받습니다.",
                "폭이 판과 같아(39.5) 가장 날씬합니다. 옆은 열려 있어 좌우는 나사로 맞춥니다.",
                "바깥 턱에 둥근 창을 내서 기존 나사 2개를 그대로 씁니다."]),
        dict(t="3안 신발형 — 다섯 면이 판을 감쌈", ms=1200, cam=cam, kf=K(vs[3]),
             d=["안쪽 · 바깥 · 양옆 · 아래 다섯 면이 판을 감쌉니다. 아래에서 끼워 올리면 더 갈 곳이 없어 자리가 한 군데로 정해집니다.",
                f"바깥 벽은 높이 20입니다. 판 바깥면은 육각 나사 머리 아래까지 {g.CAP_FREE} mm가 비어 있어 {n['a3']['lip_to_cap']} mm 남습니다.",
                "나사 2개는 아래로 빠지지 않게 잡아 주는 일만 합니다."]),
        dict(t="4안 신발 + 어깨 턱 — 뚜껑 누르기까지 모양으로 (추천)", ms=1200, cam=cam, kf=K(vs[4]),
             d=["3안의 신발 자리에, 팩(뚜껑) 윗면 테두리에 걸치는 어깨 턱을 더했습니다. 뚜껑을 누를 때 마찰이 아니라 턱이 누릅니다.",
                f"잡는 면은 두 단입니다. 본체 쪽({g.A4_BODY:.0f} mm)이 {g.A4_STEP} mm 앞으로 나와 있어, 팩을 들 때는 무거운 본체가 먼저 확실히 잡힙니다. 뚜껑만 집을 때는 위쪽 면이 뚜껑을 잡습니다.",
                "어깨 턱이 높이 기준이 되어, 뚜껑 · 팩을 늘 같은 높이로 잡습니다.",
                f"어깨 턱 두께를 내려고 그리퍼가 다른 안보다 2 mm 높게 섭니다. 팩 윗면 위로 {g.A4_SH} mm 들어오고, 다 열면 한쪽 {n['a4']['open_a']} mm 이상 비켜서 내려갈 때 걸리지 않습니다."]),
        dict(t="5안 신발 + 긴 다리 — 본체만 깊게 (팩 운반 전용)", ms=1200, cam=cam_tall, kf=K(vs[5]),
             d=[f"다리를 길게 내려 본체를 {g.A5_BAND:.0f} mm 높이로 잡습니다. 뚜껑 쪽은 {g.A5_GAP:.0f} mm 띄워서 닿지 않습니다.",
                "팩을 옮기기만 하는 로봇에는 가장 안정적입니다. 대신 뚜껑만 집는 일은 못 합니다.",
                f"다리가 길어 꺾이는 힘이 가장 큽니다(가장 나쁜 경우 바깥 벽에 약 {n['a5']['react']} N). 바깥 벽을 24로 높였습니다."]),
    ]
    tags = []
    tag = lambda p, t, k, t0=300, fg="gR": tags.append({"p": [round(q, 2) for q in p], "t": t, "k": k, "t0": t0, **({"fg": fg} if fg else {})})
    zb = g.PB0
    tag((46, 0, zb + g.HOLE_UP + 5), "나사 2개뿐", 1)
    tag((46, 0, zb - 2), "아래 턱", 2)
    tag((-46, -24, zb + 10), "옆 레일", 2, 700, "gL")
    tag((50, 0, zb + 13), "바깥 턱", 3)
    tag((50, 0, zb + 19), "바깥 벽", 4)
    tag((-47, -24, zb + 10), "옆 벽", 4, 700, "gL")
    tag((30, 0, zb + 21), "어깨 턱", 5)
    tag((35, 0, zb - 14), "본체 쪽 0.3 앞으로", 5, 700)
    tag((36, 0, zb + 6), "뚜껑 쪽은 띄움", 6)
    tag((36, 0, zb - 20), f"본체만 {g.A5_BAND:.0f}", 6, 700)

    keys = ["v1", "a1", "a2", "a3", "a4", "a5"]
    row = lambda name, fn: [name] + [fn(n[k]) for k in keys]
    rows = [["항목", "v1", "1안", "2안", "3안", "4안", "5안"],
            ["흰 판에 맞는 곳"] + [MATRIX[k][0][0] for k in keys],
            ["뚜껑 누를 때 (뚜껑 쪽)"] + [MATRIX[k][1][0] for k in keys],
            ["뚜껑 누를 때 (판 쪽)"] + [MATRIX[k][2][0] for k in keys],
            ["꺾이는 힘 받는 곳"] + [MATRIX[k][3][0] for k in keys],
            row("가장 나쁠 때 그 힘", lambda q: f"{q['react_by']} 약 {q['react']} N"),
            row("판 아래로 내려온 길이", lambda q: f"{q['hang']:.0f}"),
            row("본체를 잡는 높이", lambda q: f"{q['body_grip']:.0f}"),
            row("크기 (두께 × 폭 × 높이)", lambda q: " × ".join(f"{s:g}" for s in q["size"])),
            row("잡았을 때 바깥 폭", lambda q: f"{q['out_w']}"),
            row("부피 (한 개)", lambda q: f"{q['vol_cm3']} cm³"),
            ["뚜껑 덮기 (R2)", "됨", "됨", "됨", "됨", "가장 좋음", "안 됨"],
            ["팩 옮기기", "됨", "됨", "됨", "됨", "좋음", "가장 좋음"]]
    q = n["a4"]
    data = {"title": "그리퍼 손가락 — 다섯 가지 안 (2026-12-11, 목업)",
            "subtitle": "흰 판에 끼워 맞는 자리를 가진 손가락 다섯 가지를 지금 v1과 나란히 봅니다. 단계를 넘기면 손가락만 바뀝니다. 출력 파일은 안을 고른 뒤에 만듭니다.",
            "h": {"steps": "안 하나씩 보기", "tools": "한눈에 비교", "checks": "실물로 확인할 것", "cautions": "근거 · 어림"},
            "meshes": meshes, "instances": insts, "groups": groups, "steps": steps, "tags": tags,
            "fg": {"gL": [0, 0, 0], "gR": [0, 0, 0], "gB": [0, 0, 0], "pk": [0, 0, 0]}, "final": 5,
            "done_cam": cam, "tools": rows,
            "checks": [f"홈 폭: 판 두께를 사진으로 약 {g.PT}로 읽어 홈을 {g.SLOT}로 그렸습니다. 홈 3.3 / 3.5 / 3.7을 한 조각에 낸 맞춤 조각을 먼저 뽑아 판에 끼워 보고 정합니다.",
                       f"작은 나사 높이: 판 아래 끝에서 7.4 ~ 8.5로 읽혀 {g.HOLE_UP}로 그렸습니다. 아래 턱이 생기면 이 값이 맞아야 나사가 들어갑니다. 맞춤 조각에 창을 내서 같이 확인합니다.",
                       f"알루미늄 조 아랫면: 판 아래 끝에서 약 {g.JAW_UP:.0f}(사진 어림). 손가락 윗면은 기존 손가락과 같은 높이(약 {g.IN_TOP})까지만 올렸습니다.",
                       "공급 공기 압력(레귤레이터 눈금)과 그리퍼 이름표 글자: 한쪽 45 N은 SMC MHL2-16D 카탈로그의 0.5 MPa 값입니다.",
                       f"바깥 턱 · 벽이 있는 안은 잡았을 때 바깥 폭이 {n['v1']['out_w']} → {q['out_w']}로 한쪽 약 3 mm 늘어납니다. 뚜껑 매거진 · 트레이 옆 간격을 봐 주세요."],
            "cautions": [["흰 판:", f"12-11 추가 사진 눈금 — 두께 약 {g.PT}, 높이 {g.PH}, 아래 끝 → 육각 나사 머리 아래 {g.CAP_FREE}, 폭 약 {g.PW}."],
                         ["그리퍼 힘 · 벌림:", "SMC MHL2-16D 카탈로그 — 한쪽 45 N(0.5 MPa), 닫힘 68 · 열림 98(조 바깥면). 12-03 기록 100 · 70이 판 바깥 폭이든 안쪽 폭이든 되도록 잡는 폭(판 안쪽 82)을 정했습니다."
                          f" 열림 여유 한쪽 {q['open_a']} ~ {q['open_b']}, 더 닫힐 수 있는 길이 한쪽 {q['close_b']} ~ {q['close_a']}."],
                         ["누르는 힘:", "ROBOT/r2.py — 뚜껑을 스프링 4개에 대고 끝까지 눌러 앉힌 뒤 놓습니다. 12-10 실측(남는 눌림 2.8 ~ 3.1)으로 약 15 N."],
                         ["고무 패드:", "1 mm 고무는 45 N으로 0.02 mm쯤만 눌립니다. 뚜껑과 본체가 0.1 mm만 어긋나도 한쪽만 닿습니다. 그래서 4안은 본체 쪽 면을 0.3 앞으로 냈습니다(제안)."],
                         ["출력 방향:", "옆으로 눕혀(단면 모양이 바닥에 닿게) 뽑으면 받침 없이 나오고 결이 힘 방향과 나란합니다(제안, 시험 전)."]],
            "unverified": "목업입니다. 출력 파일은 없습니다. 그리퍼 쪽 모양(조 위치, 나사 위치)은 사진 어림이고, 실물에 달아 본 안은 아직 없습니다."}
    html = (HERE / "viewer_grip_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    OUT.write_text(html, encoding="utf-8")
    print(f"목업: 형상 {len(meshes)}종, 삼각형 {sum(m['n'] for m in meshes.values())}, {len(html.encode('utf-8')) / 1e6:.2f} MB → {OUT}")


if __name__ == "__main__":
    main()
