"""그리퍼 손가락 — 구멍이 어긋나도 달 수 있는 다섯 시안 목업 (2026-12-12 저녁)
    python build_grip_v4_1212.py          → ../그리퍼손가락_안전장착_5시안_1212.png, ../그리퍼손가락_안전장착_5시안_목업_1212.html
    python build_grip_v4_1212.py --sheet  → 그림만
출력용 파일은 만들지 않는다 (시안을 고른 뒤).
"""
import json
import sys
from pathlib import Path

import cadquery as cq
from PIL import Image, ImageDraw

import pack_model as b
import pack_v7 as v
import build_v7mag as mg
import jig_v7 as j
import grip_v2 as g2
import grip_v3 as g3
import grip_v4 as g
from build_v7 import located
from build_viewer import mesh_blob
from build_grip5_1211 import SS, COL, font, draw_faces, label

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "그리퍼손가락_안전장착_5시안_목업_1212.html"
PNG = HERE.parent / "그리퍼손가락_안전장착_5시안_1212.png"
ALU, WHITE, JIGC, NEW, PADC, SCREW = (0.78, 0.80, 0.83), (0.93, 0.93, 0.92), (0.86, 0.85, 0.80), (0.95, 0.60, 0.20), (0.15, 0.15, 0.16), (0.55, 0.57, 0.62)
BUSHC = (0.30, 0.55, 0.85)
NAVY, GOLD = (31, 45, 90), (245, 190, 0)
GREEN, RED, AMBER = (40, 160, 80), (210, 50, 50), (230, 160, 20)


def sec_faces(shape, y):
    pl = cq.Face.makePlane(600, 600, basePnt=(0, y, 60), dir=(0, 1, 0))
    return shape.intersect(pl).Faces()


# ───────────────────────────── 그림 ─────────────────────────────
def fit_panel(dr, ox, oy, w, h, d, title, tf, sf):
    """앞에서 본 판 구멍 한 개 둘레: 초록 = 구멍 가운데가 여기 있으면 달림. 노랑 띠 = 실제 구멍 높이 근거 범위."""
    k = 20 * SS                               # px / mm
    cx, zc = ox + w / 2, oy + 40 * SS + 6.5 * k   # 화면 가운데 높이 = 구멍 높이 8.5
    Z = lambda hz: zc - (hz - 8.5) * k
    Yp = lambda dy: cx + dy * k
    top, bot = Z(12.6), Z(4.4)
    dr.rectangle([ox, oy, ox + w, oy + h], fill=(255, 255, 255), outline=(200, 204, 212), width=SS)
    dr.text((ox + 10 * SS, oy + 8 * SS), title, font=tf, fill=NAVY)
    left, right = ox + 10 * SS, ox + w - 10 * SS
    dr.rectangle([left, top, right, bot], fill=(244, 245, 248))
    # 근거 띠 (구멍 높이 7.6 ~ 9.3)
    dr.rectangle([left, Z(9.3), right, Z(7.6)], fill=(255, 240, 190))
    dy, hh = d["fit"]["dy"], d["fit"]["h"]
    y0 = Yp(dy[0]) if dy[0] is not None else left
    y1 = Yp(dy[1]) if dy[1] is not None else right
    z1 = Z(hh[1]) if hh[1] is not None else top
    z0 = Z(hh[0]) if hh[0] is not None else bot
    ok = (hh[0] is None or hh[0] <= 7.6) and (hh[1] is None or hh[1] >= 9.3)
    col = GREEN if ok else RED
    fill = (205, 238, 214) if ok else (250, 214, 214)
    dr.rectangle([max(y0, left), max(z1, top), min(y1, right), min(z0, bot)], fill=fill, outline=col, width=2 * SS)
    for hz in (6, 8, 10, 12):
        dr.line([left, Z(hz), left + 6 * SS, Z(hz)], fill=(120, 124, 132), width=SS)
        dr.text((left + 8 * SS, Z(hz)), f"{hz}", font=sf, fill=(120, 124, 132), anchor="lm")
    r = 3.7 / 2 * k
    dr.ellipse([cx - r, Z(8.5) - r, cx + r, Z(8.5) + r], outline=(90, 90, 90), width=SS)
    word = "근거 범위 다 들어옴" if ok else "근거 범위 일부만"
    dr.text((cx, bot + 14 * SS), word, font=sf, fill=col, anchor="mm")


def side_panel(im, dr, ox, oy, w, h, d, ysec, title, tf, sf, notes):
    k = 6.2 * SS
    u0, z0 = -g.PACK_HALF - 16.5, g.PB - 22.0         # 그림 왼쪽 아래 (x, z)
    P = lambda q: (ox + 12 * SS + (q.x - u0) * k, oy + h - 88 * SS - (q.z - z0) * k)
    dr.rectangle([ox, oy, ox + w, oy + h], fill=(255, 255, 255), outline=(200, 204, 212), width=SS)
    dr.text((ox + 10 * SS, oy + 8 * SS), title, font=tf, fill=NAVY)
    # 팩 옆면 선
    xp = ox + 12 * SS + (-g.PACK_HALF - u0) * k
    dr.line([xp, oy + 40 * SS, xp, oy + h - 88 * SS], fill=(200, 186, 150), width=2 * SS)
    clip = cq.Workplane("XY").box(200, 200, g.PB + 26 - z0, centered=False).translate((-150, -100, z0)).val()
    draw_faces(dr, sec_faces(g.plate_real().val().intersect(clip), ysec), P, COL["plate"], COL["plate_o"])
    draw_faces(dr, sec_faces(d["finger"].val(), ysec), P, COL["finger"], COL["finger_o"])
    for p in d["pads"]:
        draw_faces(dr, sec_faces(p.val(), ysec), P, COL["pad"], COL["pad"])
    for _, hw in d["hw"]:
        draw_faces(dr, sec_faces(hw.val(), ysec), P, (150, 170, 200) if d["key"] == "sc" else COL["screw"], COL["screw_o"])
    for i, t in enumerate(notes):
        dr.text((ox + 10 * SS, oy + h - 82 * SS + i * 19 * SS), t, font=sf, fill=(40, 44, 56))


def make_sheet(vs):
    cols = len(vs) + 1
    pw, ph1, ph2 = 300 * SS, 300 * SS, 450 * SS
    Wd, Hd = cols * pw + 20 * SS, 90 * SS + ph1 + ph2 + 30 * SS
    im = Image.new("RGB", (Wd, Hd), "white")
    dr = ImageDraw.Draw(im)
    tf, sf, hf = font(17, True), font(13), font(26, True)
    dr.text((14 * SS, 14 * SS), "손가락 안전 장착 5시안 — 구멍이 어긋나도 달리는가", font=hf, fill=NAVY)
    dr.text((14 * SS, 52 * SS), "위: 판 구멍 하나를 앞에서 본 그림. 초록 칸 안에 구멍 가운데가 있으면 달림. 노랑 띠 = 실제 구멍 높이 근거(사진 7.6 ~ 8.2, 실물 맞춤 8.5 ~ 9.3)",
            font=font(14), fill=(70, 74, 86))
    y1 = 90 * SS
    v3 = g.v3_now()
    fit_panel(dr, 10 * SS, y1, pw - 10 * SS, ph1 - 10 * SS, v3, "지금 v3 (빨강 = 좁음)", tf, sf)
    for i, d in enumerate(vs, start=1):
        fit_panel(dr, 10 * SS + i * pw, y1, pw - 10 * SS, ph1 - 10 * SS, d, d["short"], tf, sf)
    y2 = y1 + ph1 + 10 * SS
    dr.rectangle([10 * SS, y2, pw, y2 + ph2 - 10 * SS], fill=(246, 247, 250))
    lines = ["아래: 옆 단면 (구멍 지나는 자리)", "", "주황 = 손가락", "흰색 = 그리퍼 흰 판", "회색 = 나사 · 볼트 · 너트",
             "파랑 = C의 출력 부싱", "검정 = 고무 패드", "", "오른쪽 노란 선 = 팩 옆면", "", "꺾이는 힘(가장 나쁠 때):",
             "바깥 벽이 받으면 약 60 N", "나사가 당겨 받으면 약 130 N"]
    for i, t in enumerate(lines):
        dr.text((22 * SS, y2 + 14 * SS + i * 22 * SS), t, font=font(14, i == 0), fill=NAVY if i == 0 else (50, 54, 66))
    notes = {"sa": ["판이 옆 1.0 · 아래 1.3 떠 있게 홈을 넓힘", "→ 나사 2개가 자리 잡음 (v1처럼)", "바깥 벽이 꺾임을 받음", "준비물: 기존 나사 그대로"],
             "sb": ["v1 블록 그대로 + 판 아래를 두껍게", "판 끝에 맞추는 곳이 없음", "꺾임은 나사가 당겨 받음 (약하다)", "준비물: 기존 나사 그대로"],
             "sc": ["판에 꽉 끼게 (홈 38.8, 바닥에 앉음)", "밑구멍 없이 뽑고, 달아 놓고 뚫음", "부싱이 드릴을 구멍 가운데로", "준비물: 손드릴 · Ø2.3 날"],
             "sd": ["안쪽 벽에 세로 긴 구멍 (높이 ±1.4)", "볼트 머리는 패드 밑, 너트는 바깥 창", "쇠 볼트 · 너트로 조여 단단함", "준비물: M3 × 8 볼트 · 너트 2벌"],
             "se": ["판 구멍을 안 씀", "바깥 혹의 무두볼트가 판을 눌러 조임", "혹 때문에 바깥으로 3.9 나옴", "준비물: M3 무두볼트 · 너트 2벌"]}
    for i, d in enumerate(vs, start=1):
        ysec = g.E_Y if d["key"] == "se" else g.PITCH / 2
        side_panel(im, dr, 10 * SS + i * pw, y2, pw - 10 * SS, ph2 - 10 * SS, d, ysec, d["name"].split(" — ")[0], tf, font(12.5), notes[d["key"]])
    im = im.resize((Wd // SS, Hd // SS), Image.LANCZOS)
    im.save(PNG)
    return PNG


# ───────────────────────────── 3D 목업 ─────────────────────────────
def main():
    vs = [fn() for fn in g.VARIANTS]
    nums = {d["key"]: g.numbers(d) for d in vs}
    for k, n in nums.items():
        print(n)
    print("그림:", make_sheet(vs))
    if "--sheet" in sys.argv:
        return

    pb = g.PB
    pack = [it for it in mg.kind_items(v.pack_items("v7"), "s2") if it["role"] in ("bottom", "body", "lid", "top")]
    cutter = cq.Workplane("XY").box(200, 200, 400, centered=False).translate((0, -200, -50)).val()
    R = lambda wp: g.mirror_x(wp).val().cut(cutter) if hasattr(g, "mirror_x") else g3.mirror_x(wp).val().cut(cutter)
    L = lambda wp: wp.val()
    plate = g.plate_real()
    caps = g.caps()
    parts = [("pallet", "base", b.make_jig().val(), ALU, 1, 0, None),
             ("guide", "base", j.make_guide_v7().val(), JIGC, 1, 0, None),
             ("body_g", "grip", g3.body(pb).val(), ALU, 1, 0, None),
             ("jaw_l", "grip", L(g3.jaw_left(pb)), ALU, 1, 0, None), ("jaw_r", "grip", R(g3.jaw_left(pb)), ALU, 1, 0, None),
             ("plate_l", "plate", L(plate), WHITE, 1, 0, None), ("plate_r", "plate", R(plate), WHITE, 1, 0, None),
             ("cap_l", "grip", L(caps), SCREW, 1, 0, None), ("cap_r", "grip", R(caps), SCREW, 1, 0, None)]
    for it in pack:
        parts.append((f"pack_{it['role']}", "pack", located(it).cut(cutter), tuple(it["color"]), 1, 0, None))
    for i, d in enumerate(vs, start=1):
        parts.append((f"{d['key']}_l", "new", L(d["finger"]), NEW, i, i, None))
        parts.append((f"{d['key']}_r", "new", R(d["finger"]), NEW, i, i, None))
        for k, p in enumerate(d["pads"]):
            parts.append((f"{d['key']}_pl{k}", "pad", L(p), PADC, i, i, None))
            parts.append((f"{d['key']}_pr{k}", "pad", R(p), PADC, i, i, None))
        for k, (kind, hw) in enumerate(d["hw"]):
            grp = "bush" if kind == "bush" else "hw"
            parts.append((f"{d['key']}_hl{k}", grp, L(hw), BUSHC if kind == "bush" else SCREW, i, i, None))
            parts.append((f"{d['key']}_hr{k}", grp, R(hw), BUSHC if kind == "bush" else SCREW, i, i, None))

    meshes, insts = {}, []
    for key, grp, shp, col, st, u, fg in parts:
        meshes[key] = mesh_blob(shp, 0.03 if grp in ("new", "pad", "hw", "bush") else 0.06, 0.3)
        bb = shp.BoundingBox()
        dd = {"m": key, "g": grp, "p": [0, 0, 0], "rx": 0, "rz": 0, "c": [round(c, 3) for c in col], "st": st,
              "bb": [round(q, 2) for q in (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)]}
        if u:
            dd["u"] = u
        insts.append(dd)
    groups = [{"id": "base", "label": "팔레트 + 받침틀 v7", "color": list(JIGC), "shell": False, "kind": "기존"},
              {"id": "pack", "label": "4셀 팩 v7 (오른쪽 앞은 잘라 보임)", "color": [0.80, 0.76, 0.66], "shell": True, "kind": "출력"},
              {"id": "grip", "label": "그리퍼 몸통 · 조 · 육각 나사 (사진 어림)", "color": list(ALU), "shell": False, "kind": "기존"},
              {"id": "plate", "label": "흰 판 (12-12: 폭 38.4 · 구멍 사이 28.4 · 구멍 Ø3.7)", "color": list(WHITE), "shell": False, "kind": "기존"},
              {"id": "new", "label": "손가락 (단계마다 다른 시안)", "color": list(NEW), "shell": False, "kind": "출력"},
              {"id": "pad", "label": "고무 패드", "color": list(PADC), "shell": False, "kind": "구매"},
              {"id": "hw", "label": "나사 · 볼트 · 너트", "color": list(SCREW), "shell": False, "kind": "구매"},
              {"id": "bush", "label": "C 가운데 맞춤 부싱", "color": list(BUSHC), "shell": False, "kind": "출력"}]

    T = lambda yaw, pitch, dist, tg: {"yaw": yaw, "pitch": pitch, "dist": dist, "target": list(tg)}
    out_cam = T(-62, 12, 150, (-42, 0, pb + 2))          # 왼쪽 손가락을 바깥에서
    cut_cam = T(16, 8, 170, (40, 0, pb + 2))             # 오른쪽 손가락 단면
    n = nums
    steps = [
        dict(t="A 여유 신발 — 나사가 자리 잡음 (추천)", ms=1100, cam=out_cam, kf={},
             d=["v3 모양은 그대로 두고, 판이 들어가는 홈만 여유 있게 했습니다. 옆은 한쪽 1.0, 바닥은 판 아래 끝보다 1.3 낮습니다.",
                "그래서 판 끝이 손가락 자리를 정하지 않고, v1처럼 나사 2개가 자리를 잡습니다. 구멍 높이가 9.8까지 높아도 바닥에 안 닿습니다.",
                f"판 두께(3.2)에만 꼭 맞는 바깥 벽은 남겨서, 아래쪽을 세게 잡아 꺾이는 힘은 바깥 벽이 받습니다(약 {n['sa']['react']} N).",
                "기존 작은 나사 2개를 그대로 씁니다. 바깥 벽의 창은 Ø7 → Ø8로 키웠습니다.",
                "구멍 높이에 따라 손가락이 판에 대해 위아래로 최대 1 mm쯤 달라집니다. 티칭은 손가락 위 끝 = 팩 윗면 + 2 그대로 두면 됩니다."]),
        dict(t="B v1 블록 + 받침 다리 — 가장 단순", ms=1100, cam=cut_cam, kf={},
             d=["피스 위치가 맞았던 v1과 같은 방식입니다. 판 안쪽에 평평하게 대고 나사 2개로 박습니다. 판 끝에 맞추는 곳이 없습니다.",
                "판 아래로 내려온 부분은 통째로 두껍게(11.4) 만들어, 그 부분이 휘지는 않게 했습니다. 받침 다리는 판 아래 끝과 1.3 떨어져 있습니다.",
                f"대신 꺾이는 힘은 v1처럼 나사 2개가 PLA를 당겨서 받습니다(가장 나쁠 때 약 {n['sb']['react']} N). 다섯 중 가장 약합니다.",
                "바깥 벽 · 옆 벽이 없어 끼우기 가장 쉽고, 판 바깥이 그대로 보입니다."]),
        dict(t="C 맞춰 뚫기 — 꽉 끼게 달고 판 구멍으로 밑구멍", ms=1100, cam=out_cam, kf={},
             d=["판에 꽉 끼는 신발입니다(홈 38.8 = 판 38.4 + 0.4, 판이 바닥에 앉음). 다섯 중 가장 단단하고 흔들림이 없습니다.",
                "밑구멍 없이 뽑습니다. 손가락을 끝까지 끼운 뒤, 판 구멍에 파란 부싱(출력)을 끼우고 Ø2.3 드릴로 3.3 깊이만 뚫습니다.",
                "판 구멍이 곧 드릴 안내라 어긋날 수가 없습니다. 바깥 벽 창은 11 × 11로 키워, 구멍 높이 6.2 ~ 10.7까지 드릴이 들어갑니다.",
                "준비물: 손드릴(또는 핀바이스) · Ø2.3 드릴 날 · 깊이 표시 테이프(잡는 면까지 4.3이라 3.3에서 멈춤)."]),
        dict(t="D 세로 긴 구멍 + M3 볼트 · 너트", ms=1100, cam=cut_cam, kf={},
             d=["판은 바닥에 앉히고, 안쪽 벽의 구멍을 세로로 길게(높이 7.1 ~ 9.8) 냈습니다. 옆은 홈 여유 한쪽 1.0이 받습니다.",
                "M3 볼트를 잡는 면 쪽에서 넣어 머리를 2 mm 자리에 묻고, 너트는 바깥 벽의 긴 창(폭 5.6)에 끼웁니다. 창이 너트 면을 잡아 너트가 안 돕니다.",
                "쇠 볼트 · 너트로 판을 조여서 나사가 PLA에서 빠질 걱정이 없습니다. 고무 패드는 볼트를 조인 뒤에 붙입니다.",
                "판 구멍(Ø3.7)에 M3가 들어갑니다. 판 바깥 구멍이 접시 모양이면 너트 대신 접시머리 볼트로 바꿔도 됩니다."]),
        dict(t="E 조임 클램프 — 판 구멍을 안 씀", ms=1100, cam=out_cam, kf={},
             d=["판 구멍을 아예 쓰지 않습니다. 판이 바닥에 앉고, 바깥 벽 혹 두 개의 M3 무두볼트가 판 바깥면을 눌러 안쪽 벽에 조입니다.",
                "너트는 위에서 홈에 떨어뜨려 넣습니다. 조이면 너트가 바깥쪽 PLA에 기대므로 빠지지 않습니다.",
                "구멍 자리가 어디든 상관없는 유일한 안입니다. 대신 미끄럼은 조이는 힘(마찰)으로만 막습니다(뚜껑 누르는 힘 약 15 N보다는 충분).",
                f"혹 때문에 손가락 바깥이 한쪽 3.9 더 나옵니다(손가락 두께 방향 {n['se']['size'][0]}). 매거진 · 트레이 옆 간격을 봐 주세요."]),
    ]
    tags = []
    tag = lambda p, t, k, t0=300: tags.append({"p": [round(q, 2) for q in p], "t": t, "k": k, "t0": t0})
    xo = -g.PACK_HALF - g.U_EDGE - 1
    tag((xo, g.PITCH / 2, pb + g.H_NOM + 6), "창 Ø8", 1)
    tag((xo, 0, pb - 4), "바닥 1.3 띄움", 1, 600)
    tag((-g.PACK_HALF - 8, g.PITCH / 2, pb - 6), "두꺼운 다리", 2)
    tag((xo, g.PITCH / 2, pb + g.C_MID + 7), "큰 창 + 부싱", 3)
    tag((xo, g.PITCH / 2, pb + 15), "너트 긴 창", 4)
    tag((-g.PACK_HALF - 15.5, g.E_Y, pb + g.E_Z + 7), "조임 혹", 5)

    keys = [d["key"] for d in vs]
    rows = [["항목"] + [d["short"] for d in vs],
            ["손가락 자리를 정하는 것", "나사 2개 (v1처럼)", "나사 2개 (v1 그대로)", "판 모양 (꽉 낌)", "판 아래 끝 + 볼트", "판 아래 끝 + 조임"],
            ["구멍 높이 어긋남", "9.8까지 됨", "9.8까지 됨", "6.2 ~ 10.7", "7.1 ~ 9.8", "상관없음"],
            ["판 옆 어긋남", "한쪽 1.0", "상관없음", "창 안이면 됨", "한쪽 1.0", "상관없음"],
            ["꺾이는 힘 받는 곳"] + [d["bend"] for d in vs],
            ["가장 나쁠 때 그 힘"] + [f"약 {nums[k]['react']} N" for k in keys],
            ["준비물"] + [d["kit"] for d in vs],
            ["도구"] + [d["tools"] for d in vs],
            ["손가락 크기 (두께 × 폭 × 높이)"] + [" × ".join(f"{s:g}" for s in nums[k]["size"]) for k in keys],
            ["출력량 어림 (한 개)"] + [f"약 {nums[k]['est_g']} g" for k in keys],
            ["짧은 버전(판 아래 6)", "같은 방식으로 됨", "다리가 6으로 짧아짐", "같은 방식으로 됨", "같은 방식으로 됨", "같은 방식으로 됨"]]
    data = {"title": "그리퍼 손가락 — 구멍이 어긋나도 달 수 있는 5시안 (2026-12-12, 목업)",
            "subtitle": "v3는 흰 판 폭(실제 38.4)을 39.5로 잡아 홈이 판 끝에 맞춰 자리를 강요했고, 그 자리가 구멍과 달랐습니다. 다섯 시안은 판 두께처럼 확실한 값에만 꼭 맞추고, 불확실한 구멍 자리는 나사가 잡게 비우거나(A · B) 조립 때 맞추거나(C · D) 아예 안 씁니다(E). 출력 파일은 시안을 고른 뒤 만듭니다.",
            "h": {"steps": "시안 하나씩 보기", "tools": "한눈에 비교", "checks": "고를 때 볼 것", "cautions": "근거 · 어림"},
            "meshes": meshes, "instances": insts, "groups": groups, "steps": steps, "tags": tags,
            "fg": {}, "final": 1, "done_cam": out_cam, "tools": rows,
            "checks": ["구멍 사이 28.4는 v1에서 맞았으므로 A · B · C · D 모두 28.4로 둡니다.",
                       "A는 기존 나사 그대로 · 도구 그대로라 가장 손이 덜 갑니다. 단단함은 v3와 같습니다(바깥 벽).",
                       "C는 손드릴이 있으면 가장 확실합니다(어긋날 수가 없음). 드릴 깊이 3.3만 지키면 됩니다.",
                       "D · E는 M3 볼트 · 너트가 있어야 합니다. 학교 공구함에 M3가 있는지 봐 주세요.",
                       "E는 바깥으로 3.9 더 나옵니다. 다 벌렸을 때 손가락 바깥끼리 약 119가 됩니다.",
                       "어느 시안이든 판 아래 길이만 바꾸면 짧은 버전(뚜껑만)도 같은 방식으로 만듭니다."],
            "cautions": [["흰 판:", "12-12 사진 14번 캘리퍼 폭 약 38.4, 13번 높이 약 42.5. 구멍 사이 28.4(v1에서 맞음), 구멍 Ø3.7(캘리퍼)."],
                         ["구멍 높이:", "사진 13 · 14번을 판 폭으로 재면 7.6 ~ 8.2, 12-12 실물 맞춤(판이 바닥에 닿았다고 보면) 8.5 ~ 9.3. 그래서 7.6 ~ 9.3을 모두 받게 했습니다."],
                         ["꺾이는 힘:", "그리퍼 한쪽 45 N(SMC MHL2-16D 0.5 MPa)이 판 아래 20 지점을 민다고 본 가장 나쁜 값. 바깥 벽은 높이 18.5 × 0.8, 나사는 구멍 높이 8.5 × 0.8을 지레로 봄."],
                         ["출력량:", "겉 1.4 + 속 25%로 어림 (v3와 같은 방식). 출력 자세는 v3처럼 끝면을 바닥에."]],
            "unverified": "목업입니다. 출력 파일은 없습니다. 그리퍼 쪽 모양(조 · 육각 나사 위치)은 사진 어림이고, 다섯 시안 모두 실물에 달아 보지 않았습니다."}
    html = (HERE / "viewer_grip_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    OUT.write_text(html, encoding="utf-8")
    print(f"목업: 형상 {len(meshes)}종, 삼각형 {sum(m['n'] for m in meshes.values())}, {len(html.encode('utf-8')) / 1e6:.2f} MB → {OUT}")


if __name__ == "__main__":
    main()
