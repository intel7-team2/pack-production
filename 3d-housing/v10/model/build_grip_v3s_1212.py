"""그리퍼 손가락 짧은 버전(뚜껑만 잡음) 목업 (2026-12-12)
    python build_grip_v3s_1212.py          → ../그리퍼손가락_짧은버전_비교_1212.png, ../그리퍼손가락_짧은버전_목업_1212.html
    python build_grip_v3s_1212.py --sheet  → 그림만
12-12 사용자: "지금 손가락이 긴 버전용이라 생각하고, 저것보다 짧은 길이의 뚜껑 잡는 짧은 버전도 하나"
출력용 파일은 만들지 않는다 (확정 뒤).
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
import grip_v3 as g
from build_v7 import located
from build_viewer import mesh_blob
from build_grip5_1211 import SS, S, COL, font, faces_at, draw_faces, label

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "그리퍼손가락_짧은버전_목업_1212.html"
PNG = HERE.parent / "그리퍼손가락_짧은버전_비교_1212.png"
ALU, WHITE, JIGC, NEW, PADC, SCREW, FLOORC = (0.78, 0.80, 0.83), (0.93, 0.93, 0.92), (0.86, 0.85, 0.80), (0.95, 0.60, 0.20), (0.15, 0.15, 0.16), (0.62, 0.63, 0.66), (0.70, 0.72, 0.76)
GREEN, RED = (30, 150, 60), (200, 40, 40)

PACK = [it for it in mg.kind_items(v.pack_items("v7"), "s2") if it["role"] in ("bottom", "body", "lid", "top")]
SHAPE = {it["role"]: located(it) for it in PACK}
LID_LOW = round(SHAPE["lid"].BoundingBox().zmin, 2)          # 58.31 뚜껑 안쪽 턱 아래 끝 (바닥에 놓으면 여기가 닿음)
PCOL = {"bottom": "body", "body": "body", "lid": "lid", "top": "top"}


# ───────────────────────────── 옆 단면 그림 ─────────────────────────────
X0, X1 = -60.0, -14.0
ZLO, ZHI = 30.0, 26.0                  # 판 아래 끝 기준 아래 · 위


def panel(im, dr, ox, oy, d, roles, floor, title, sub, notes, hit=None):
    pw, ph = int((X1 - X0) * S), int((ZLO + ZHI) * S)
    pb = d["pb"]
    z1 = pb + ZHI
    sub_im = Image.new("RGB", (pw, ph), (247, 248, 250))
    ds = ImageDraw.Draw(sub_im)
    ps = lambda p: ((p.x - X0) * S, (z1 - p.z) * S)
    qs = lambda x, z: ((x - X0) * S, (z1 - z) * S)
    if floor is not None:                                                   # 바닥 (매거진 · 작업대)
        ds.rectangle([qs(X0 - 1, floor), qs(X1 + 1, pb - ZLO - 1)], fill=(214, 218, 226))
        for k in range(-40, 80, 3):
            ds.line([qs(X0 + k, floor), qs(X0 + k + 6, floor - 6)], fill=(176, 182, 194), width=SS)
        ds.line([qs(X0 - 1, floor), qs(X1 + 1, floor)], fill=(110, 116, 128), width=2 * SS)
    for r in roles:
        draw_faces(ds, faces_at(SHAPE[r], "y", 0), ps, COL[PCOL[r]], COL["pack_o"])
    draw_faces(ds, faces_at(g.jaw_left(pb).val(), "y", 0), ps, COL["jaw"], COL["jaw_o"])
    draw_faces(ds, faces_at(g.plate_left(pb).val(), "y", 0), ps, COL["plate"], COL["plate_o"])
    draw_faces(ds, faces_at(d["finger"].val(), "y", 0), ps, COL["finger"], COL["finger_o"])
    for p in d["pads"]:
        draw_faces(ds, faces_at(p.val(), "y", 0), ps, COL["pad"], COL["pad"], 1)
    draw_faces(ds, faces_at(g.screws_left(pb).val(), "y", g.HOLE_PITCH / 2), ps, COL["screw"], COL["screw_o"])
    if hit:                                                                 # 바닥과 겹치는 곳
        x0, x1, za, zb_ = hit
        ds.rectangle([qs(x0, za), qs(x1, zb_)], outline=RED, width=3 * SS)
    im.paste(sub_im, (ox, oy))
    dr.rectangle([ox, oy, ox + pw, oy + ph], outline=(206, 210, 218), width=SS)
    dr.text((ox + pw / 2, oy - 40 * SS), title, font=font(17, True), fill=COL["ink"], anchor="mb")
    dr.text((ox + pw / 2, oy - 14 * SS), sub, font=font(12.5), fill=COL["sub"], anchor="mb")
    pxz = lambda x, z: (ox + (x - X0) * S, oy + (z1 - z) * S)
    for text, at, to, col, anc in notes:
        label(dr, text, pxz(*at), pxz(*to), font(12.5, col != COL["ink"]), col, anc)
    return pw, ph


def make_sheet(nf, ns):
    pw, ph = int((X1 - X0) * S), int((ZLO + ZHI) * S)
    gap = 26 * SS
    W = 40 * SS + 4 * pw + 3 * gap
    y0 = 150 * SS
    H = y0 + ph + 96 * SS
    im = Image.new("RGB", (W, H), (255, 255, 255))
    dr = ImageDraw.Draw(im)
    dr.text((20 * SS, 18 * SS), "그리퍼 손가락 — 긴 버전(지금) ↔ 짧은 버전(뚜껑만)", font=font(25, True), fill=COL["ink"])
    dr.text((20 * SS, 58 * SS), "판 위치 · 두께 5.3 · 홈 · 나사 자리 · 바깥 벽은 같고, 판 아래로 내려오는 길이만 20 → 6 입니다. 로봇 티칭(손가락 위 끝 = 팩 윗면 + 2)도 같습니다.",
            font=font(13.5), fill=COL["sub"])
    J, L = g.JOINT, LID_LOW
    P = lambda u, z: (-33 - u, z)
    T = -59.0                                                               # 글 자리 x
    long_bot, short_bot = nf["z_bot"], ns["z_bot"]
    panels = [
        (nf, ("bottom", "body", "lid", "top"), None, "① 긴 버전 — 팩 잡기", "뚜껑 + 본체 12를 같이 잡음",
         [("본체 12 같이 잡음", P(0.5, J - 6), (T, J - 14), COL["ink"], "lm"),
          ("뚜껑 · 본체 이음", P(0, J), (T, J + 6), COL["ink"], "lm")], None),
        (nf, ("lid", "top"), L, "② 긴 버전으로 바닥의 뚜껑 집기", "손가락이 바닥에 먼저 닿음",
         [(f"바닥에 {L - long_bot:.0f} mm 박힘\n→ 이 높이까지 못 내려감", P(4, (L + long_bot) / 2), (T, L - 13), RED, "lm"),
          ("뚜껑 안쪽 턱이 바닥에 닿음", (-27, L), (T, L + 9), COL["ink"], "lm")], (-33 - g.U_EDGE, -33, L, long_bot)),
        (ns, ("lid", "top"), L, "③ 짧은 버전 — 바닥의 뚜껑 집기", "뚜껑만 잡음",
         [(f"바닥에서 {short_bot - L:.0f} 위", P(3, short_bot), (T, L - 8), GREEN, "lm"),
          (f"뚜껑 아래 끝보다 {short_bot - J:.0f} 위", P(0.5, short_bot + 0.5), (T, short_bot + 7), GREEN, "lm"),
          (f"잡는 높이 {g.PACK_TOP - short_bot:.1f}", P(0.5, (short_bot + g.PACK_TOP) / 2), (T, 80), COL["ink"], "lm")], None),
        (ns, ("bottom", "body", "lid", "top"), None, "④ 짧은 버전 — 본체 위에 눌러 덮기", "본체 윗모서리에 안 닿음",
         [(f"본체 윗모서리와 {short_bot - J:.0f} 떨어짐", P(0.5, J + 0.5), (T, J - 9), GREEN, "lm"),
          ("판 아래 6", P(9, ns["pb"] - 3), (T, ns["pb"] + 8), COL["ink"], "lm")], None),
    ]
    for i, (d, roles, floor, t, s, notes, hit) in enumerate(panels):
        panel(im, dr, 20 * SS + i * (pw + gap), y0, d, roles, floor, t, s, notes, hit)
    dr.text((20 * SS, y0 + ph + 22 * SS), "옆 단면은 팩 가운데(y = 0)에서 잘랐고, 나사는 나사 자리에서 잘라 겹쳐 그렸습니다. 그리퍼 쪽 모양(조 · 나사 위치)은 사진 어림입니다.",
            font=font(13), fill=COL["sub"])
    dr.text((20 * SS, y0 + ph + 48 * SS), "바닥에 놓인 뚜껑은 안쪽 턱(바깥 벽 아래 끝보다 4 아래)이 바닥에 닿는다고 보고 그렸습니다.",
            font=font(13), fill=COL["sub"])
    im = im.resize((W // SS, H // SS), Image.LANCZOS)
    im.save(PNG)
    return im.size


# ───────────────────────────── 3D 목업 ─────────────────────────────
def main():
    nf, ns = g.n_f(), g.n_s()
    qf, qs = g.numbers(nf), g.numbers(ns)
    print(qf)
    print(qs)
    print("그림:", make_sheet(nf, ns), PNG)
    if "--sheet" in sys.argv:
        return

    w = g.widths()
    pb = ns["pb"]
    cutter = cq.Workplane("XY").box(200, 200, 400, centered=False).translate((0, -200, -50)).val()
    R = lambda wp: g.mirror_x(wp).val().cut(cutter)
    Lf = lambda wp: wp.val()
    floor = cq.Workplane("XY").box(130, 96, 3).translate((0, 0, LID_LOW - 1.5)).val()
    # (이름, 그룹, 모양, 색, 보이기 시작 단계, 마지막 단계, 움직임 묶음)
    parts = [("floor", "floor", floor, FLOORC, 1, 2, None),
             ("pallet", "base", b.make_jig().val(), ALU, 3, 0, None),
             ("guide", "base", j.make_guide_v7().val(), JIGC, 3, 0, None),
             ("body_g", "grip", g.body(pb).val(), ALU, 1, 0, "gB"),
             ("jaw_l", "grip", Lf(g.jaw_left(pb)), ALU, 1, 0, "gL"), ("jaw_r", "grip", R(g.jaw_left(pb)), ALU, 1, 0, "gR"),
             ("plate_l", "plate", Lf(g.plate_left(pb)), WHITE, 1, 0, "gL"), ("plate_r", "plate", R(g.plate_left(pb)), WHITE, 1, 0, "gR"),
             ("scr_l", "grip", Lf(g.screws_left(pb)), SCREW, 1, 0, "gL"), ("scr_r", "grip", R(g.screws_left(pb)), SCREW, 1, 0, "gR")]
    for it in PACK:
        role = it["role"]
        if role in ("lid", "top"):
            parts.append((f"pack_{role}", "lid", SHAPE[role].cut(cutter), tuple(it["color"]), 1, 0, "lk"))
        else:
            parts.append((f"pack_{role}", "pack", SHAPE[role].cut(cutter), tuple(it["color"]), 3, 0, None))
    # 긴 버전과의 비교(바닥에 박힘)는 그림 ②에서 보여 주고, 3D에는 짧은 버전만 넣음
    parts.append(("ns_l", "new", Lf(ns["finger"]), NEW, 1, 0, "gL"))
    parts.append(("ns_r", "new", R(ns["finger"]), NEW, 1, 0, "gR"))
    for k, p in enumerate(ns["pads"]):
        parts.append((f"ns_pl{k}", "pad", Lf(p), PADC, 1, 0, "gL"))
        parts.append((f"ns_pr{k}", "pad", R(p), PADC, 1, 0, "gR"))

    meshes, insts = {}, []
    for key, grp, shp, col, st, u, fg in parts:
        meshes[key] = mesh_blob(shp, 0.03 if grp in ("new", "old", "pad") else 0.06, 0.3)
        bb = shp.BoundingBox()
        d = {"m": key, "g": grp, "p": [0, 0, 0], "rx": 0, "rz": 0, "c": [round(c, 3) for c in col], "st": st,
             "bb": [round(q, 2) for q in (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)]}
        if u:
            d["u"] = u
        if fg:
            d["fg"] = fg
        insts.append(d)
    groups = [{"id": "floor", "label": "바닥 (매거진 · 작업대)", "color": list(FLOORC), "shell": False, "kind": "기존"},
              {"id": "base", "label": "팔레트 + 받침틀 v7", "color": list(JIGC), "shell": False, "kind": "기존"},
              {"id": "pack", "label": "팩 본체 · 아래판 (오른쪽 앞은 잘라 보임)", "color": [0.85, 0.80, 0.68], "shell": True, "kind": "출력"},
              {"id": "lid", "label": "뚜껑 + 윗판", "color": [0.80, 0.72, 0.55], "shell": True, "kind": "출력"},
              {"id": "grip", "label": "그리퍼 몸통 · 조 · 나사 (사진 어림 모양)", "color": list(ALU), "shell": False, "kind": "기존"},
              {"id": "plate", "label": "흰 판 (두께 3.2)", "color": list(WHITE), "shell": False, "kind": "기존"},
              {"id": "new", "label": "손가락 짧은 버전 (판 아래 6)", "color": list(NEW), "shell": False, "kind": "출력"},
              {"id": "pad", "label": "고무 패드", "color": list(PADC), "shell": False, "kind": "구매"}]

    Tc = lambda yaw, pitch, dist, tg: {"yaw": yaw, "pitch": pitch, "dist": dist, "target": list(tg)}
    cam = Tc(10, 6, 260, (10, 0, 74))
    cam_wide = Tc(10, 12, 360, (0, 0, 70))
    still = [[0, 0, 0, 0]]
    op = (w["open"] - w["sig"]) / 2
    grab = {"gL": [[0, 0, 40, -op], [1000, 0, 0, -op], [1700, 0, 0, 0]], "gR": [[0, 0, 40, op], [1000, 0, 0, op], [1700, 0, 0, 0]],
            "gB": [[0, 0, 40, 0], [1000, 0, 0, 0]], "lk": still}
    down = [[0, 0, 45, 0], [1400, 0, 0, 0]]
    place = {"gL": down, "gR": down, "gB": down, "lk": down}
    stay = {"gL": still, "gR": still, "gB": still, "lk": still}
    gap_floor = round(ns["z_bot"] - LID_LOW, 1)
    gap_body = round(ns["z_bot"] - g.JOINT, 1)
    steps = [
        dict(t="짧은 버전 — 판 아래 6, 뚜껑만 잡음", ms=900, cam=cam, kf=stay,
             d=[f"판 위치 · 두께 {g.T_GRIP} · 홈 · 나사 자리 · 바깥 벽은 지금 손가락(긴 버전)과 같습니다. 판 아래로 내려오는 길이만 20 → {g.HANG_S:.0f}입니다.",
                f"손가락 높이 {qf['size'][2]} → {qs['size'][2]}. 판 아래 6은 긴 버전의 '발'과 같은 높이라, 긴 버전에서 발 아래 잡는 벽만 떼어 낸 모양입니다.",
                f"아래 끝은 뚜껑 바깥 벽 아래 끝보다 {gap_body:.0f} mm 위입니다. 뚜껑 · 윗판 {g.PACK_TOP - g.JOINT:.1f} 중 {g.PACK_TOP - ns['z_bot']:.1f}를 잡습니다.",
                f"고무 패드는 같은 폭(42쯤)에 높이 약 {ns['top'] - 1.5 - ns['z_bot'] - g.CH:.0f}로 붙입니다(긴 버전은 약 35)."]),
        dict(t="바닥에 놓인 뚜껑 집기", ms=1800, cam=cam_wide, kf=grab,
             d=[f"뚜껑을 바닥(매거진 · 작업대)에 놓으면 안쪽 턱이 바닥에 닿고, 바깥 벽 아래 끝은 바닥에서 {g.JOINT - LID_LOW:.0f} 떠 있습니다.",
                f"짧은 손가락 아래 끝은 바닥에서 {gap_floor:.0f} mm 위에서 멈춥니다. 티칭은 긴 버전과 같은 높이(손가락 위 끝 = 팩 윗면 + 2)입니다.",
                f"닫으면 뚜껑(66)에 닿아 흰 판 바깥 {w['grip']}에서 멈춰 닫힘 신호가 켜집니다. 두께가 같아 긴 버전과 같은 폭입니다."]),
        dict(t="본체 위에 내려 눌러 덮기", ms=1400, cam=cam_wide, kf=place,
             d=[f"뚜껑을 잡은 채 본체 위로 내려 끝까지 누릅니다. 손가락 아래 끝은 본체 윗모서리보다 {gap_body:.0f} mm 위에서 멈춥니다.",
                "긴 버전은 이때 패드 아래쪽이 본체 옆면을 스치며 내려갔습니다. 짧은 버전은 본체에 닿지 않습니다.",
                "티칭이 2 mm보다 더 낮으면 손가락 아래 끝이 본체 윗모서리에 닿습니다. 처음에는 낮은 속도로 내려 봐 주세요.",
                f"긴 버전이었다면 뚜껑 아랫면보다 {qf['below_lid']:.0f} mm 더 내려와, 바닥의 뚜껑을 집을 때 바닥에 {LID_LOW - nf['z_bot']:.0f} mm 박힙니다(그림 ②)."]),
    ]
    tags = []
    tag = lambda p, t, k, t0=300, fg="gR": tags.append({"p": [round(q, 2) for q in p], "t": t, "k": k, "t0": t0, **({"fg": fg} if fg else {})})
    tag((42, 0, pb - 3), "판 아래 6", 1, 300)
    tag((40, 0, ns["z_bot"] - 1), f"뚜껑 아래 끝 + {gap_body:.0f}", 1, 600)
    tag((44, 0, ns["z_bot"] - 2), f"바닥에서 {gap_floor:.0f} 위", 2, 1700)
    tag((44, 0, ns["z_bot"] - 2), f"본체와 {gap_body:.0f} 떨어짐", 3, 1400)

    rows = [["항목", "긴 버전 (지금)", "짧은 버전"],
            ["잡는 것", "뚜껑 + 본체 12 (팩 전체)", "뚜껑 + 윗판만"],
            ["판 아래로 내려온 길이", f"{qf['hang']:.0f}", f"{qs['hang']:.0f}"],
            ["손가락 아래 끝 ↔ 뚜껑 아래 끝", f"{qf['below_lid']:.0f} 아래", f"{-qs['below_lid']:.0f} 위"],
            ["바닥에 놓인 뚜껑", f"바닥에 {LID_LOW - nf['z_bot']:.0f} 박힘 → 못 집음", f"바닥에서 {gap_floor:.0f} 위"],
            ["뚜껑을 본체 위로 내릴 때", "패드가 본체 옆면을 스침", f"본체와 {gap_body:.0f} 떨어짐"],
            ["두께 · 홈 · 나사 자리 · 바깥 벽", "5.3 · 3.5 · 같음", "같음"],
            ["닫힘 신호 폭", f"{w['grip']}", f"{w['grip']} (같음)"],
            ["크기 (두께 × 폭 × 높이)", " × ".join(f"{s:g}" for s in qf["size"]), " × ".join(f"{s:g}" for s in qs["size"])],
            ["부피 (한 개)", f"{qf['vol_cm3']} cm³", f"{qs['vol_cm3']} cm³"],
            ["고무 패드 (한 장)", "42 × 35쯤", f"42 × {ns['top'] - 1.5 - ns['z_bot'] - g.CH:.0f}쯤"]]
    data = {"title": "그리퍼 손가락 짧은 버전 — 뚜껑만 잡기 (2026-12-12)",
            "subtitle": "지금 손가락(긴 버전)에서 판 아래 길이만 20 → 6으로 줄였습니다. 바닥에 놓인 뚜껑을 집고 본체 위에 눌러 덮을 때 손가락이 바닥 · 본체에 닿지 않게 합니다.",
            "h": {"steps": "단계별 보기", "tools": "긴 버전과 비교", "checks": "정할 것 · 확인할 것", "cautions": "근거 · 어림"},
            "meshes": meshes, "instances": insts, "groups": groups, "steps": steps, "tags": tags,
            "fg": {"gL": [0, 0, 0], "gR": [0, 0, 0], "gB": [0, 0, 0], "lk": [0, 0, 0]}, "final": 2,
            "done_cam": cam, "tools": rows,
            "checks": [f"길이: 손가락 아래 끝을 뚜껑 바깥 벽 아래 끝보다 {g.LID_CLEAR:.0f} mm 위로 잡았습니다. 더 짧게(뚜껑 윗부분만) · 더 길게(뚜껑 아래 끝까지) 하려면 말씀해 주세요.",
                       "티칭은 긴 버전과 같은 높이로 둡니다(손가락 위 끝 = 팩 윗면 + 2 = 흰 판 아래 끝이 팩 윗면보다 16.5 아래).",
                       "뚜껑을 바닥에 놓았을 때 안쪽 턱이 닿는다고 봤습니다. 매거진이 뚜껑 가장자리를 받치는 모양이면 바닥과의 틈이 4 줄어 2가 됩니다.",
                       "작은 나사 6 mm · 고무 패드 1 mm는 긴 버전과 같습니다."],
            "cautions": [["모양:", "grip_v3.n_s — n_f(긴 버전 출력판)와 같은 함수에서 판 아래 길이만 6으로. 판 아래 6은 통째(발)."],
                         ["팩 높이 (모델):", f"본체 ~ {g.JOINT} · 뚜껑 바깥 벽 {g.JOINT} ~ 82.81 · 윗판 ~ {g.PACK_TOP}, 뚜껑 안쪽 턱 아래 끝 {LID_LOW}."],
                         ["그리퍼:", "그리퍼 쪽 모양(조 · 나사 위치)은 12-11 사진 어림. 두께 5.3은 닫힘 신호 사진(83.0) 기준."]],
            "unverified": "12-12 출력 파일을 만들었습니다(DP200 한 판: 받침틀 2 + 긴 손가락 2 + 짧은 손가락 2). 실물 출력 · 조립 전입니다."}
    html = (HERE / "viewer_grip_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    OUT.write_text(html, encoding="utf-8")
    print(f"목업: 형상 {len(meshes)}종, 삼각형 {sum(m['n'] for m in meshes.values())}, {len(html.encode('utf-8')) / 1e6:.2f} MB → {OUT}")


if __name__ == "__main__":
    main()
