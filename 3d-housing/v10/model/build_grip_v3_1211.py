"""그리퍼 손가락 v3 검토 (2026-12-11 저녁): 벌림 · 신호 · 닫힘 그림 + 옆 단면 + 3D 목업.
    python build_grip_v3_1211.py            → ../그리퍼손가락_v3_검토_1211.png, ../그리퍼손가락_v3_목업_1211.html
    python build_grip_v3_1211.py --sheet    → 그림만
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
import grip_v2 as g2
import grip_v3 as g
from build_v7 import located
from build_viewer import mesh_blob
from build_grip5_1211 import SS, S, COL, font, faces_at, draw_faces, label

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "그리퍼손가락_v3_목업_1211.html"
PNG = HERE.parent / "그리퍼손가락_v3_검토_1211.png"
ALU, WHITE, JIGC, NEW, PADC, SCREW = (0.78, 0.80, 0.83), (0.93, 0.93, 0.92), (0.86, 0.85, 0.80), (0.95, 0.60, 0.20), (0.15, 0.15, 0.16), (0.62, 0.63, 0.66)
GREEN, GREY, RED = (40, 170, 70), (150, 156, 166), (200, 40, 40)


# ───────────────────────────── 위: 벌림 · 신호 · 닫힘 ─────────────────────────────
def front_state(dr, ox, oy, k, w_out, pack, lamp, title, sub, d):
    """앞에서 본 그리퍼 한 상태. (ox, oy) = 그림 칸 왼쪽 위, k = px/mm, w_out = 흰 판 바깥 폭, d = 손가락 안."""
    cx = ox + 70 * k
    zpx = lambda z: oy + FRONT_HEAD + (FRONT_ZTOP - z) * k   # z: 팔레트 윗면 = 0, 판 아래 끝 = PB_A
    pb = d["pb"]
    # 팩 (뚜껑 + 본체)
    rect = lambda x0, x1, z0, z1, c, o: dr.rectangle([min(x0, x1), zpx(max(z0, z1)), max(x0, x1), zpx(min(z0, z1))], fill=c, outline=o, width=SS)
    if pack:
        rect(cx - 33 * k, cx + 33 * k, pb - 32, g.JOINT, COL["body"], COL["pack_o"])
        rect(cx - 33 * k, cx + 33 * k, g.JOINT, g.PACK_TOP, COL["lid"], COL["pack_o"])
    rect(cx - 46 * k, cx + 46 * k, pb + g.PH + 6, pb + g.PH + 30, COL["jaw"], COL["jaw_o"])          # 그리퍼 몸통
    for s in (-1, 1):
        xo = cx + s * w_out / 2 * k                          # 판 바깥면
        xi = cx + s * (w_out / 2 - g.PT) * k                 # 판 안쪽면
        xf = cx + s * (w_out / 2 - g.PT - g.T_GRIP) * k      # 손가락 잡는 면
        xe = cx + s * (w_out / 2 - g.PT + g.U_EDGE - g.U_IN) * k
        xl = xe - s * g.LIP_T * k
        rect(xi, xi - s * 18 * k, pb + g2.JAW_UP, pb + g.PH + 6, COL["jaw"], COL["jaw_o"])            # 알루미늄 조
        rect(xf, xi, d["z_bot"], d["top"], COL["finger"], COL["finger_o"])                            # 손가락 안쪽 벽
        rect(xf, xe, pb - g.FOOT_F, pb, COL["finger"], COL["finger_o"])                               # 판 아래 발
        rect(xl, xe, pb, pb + d["lip_h"], COL["finger"], COL["finger_o"])                             # 바깥 벽
        rect(xf, xf + s * g.PAD * k, d["z_bot"] + 1, d["top"] - 1.5, COL["pad"], COL["pad"])           # 고무 패드
        rect(xo, xi, pb, pb + g.PH, COL["plate"], COL["plate_o"])                                     # 흰 판
    # 센서 불
    r = 9 * SS
    lx, ly = cx + 34 * k, zpx(pb + g.PH + 18)
    dr.ellipse([lx - r, ly - r, lx + r, ly + r], fill=GREEN if lamp else GREY, outline=(60, 64, 72), width=SS)
    dr.text((lx + r + 6 * SS, ly), "닫힘 신호 " + ("켜짐" if lamp else "꺼짐"), font=font(13, True), fill=GREEN if lamp else GREY, anchor="lm")
    # 캘리퍼 폭
    yb = zpx(pb - g.HANG - 9)
    xl, xr = cx - w_out / 2 * k, cx + w_out / 2 * k
    dr.line([(xl, yb), (xr, yb)], fill=COL["ink"], width=2 * SS)
    for x in (xl, xr):
        dr.line([(x, yb - 7 * SS), (x, yb + 7 * SS)], fill=COL["ink"], width=2 * SS)
    dr.text(((xl + xr) / 2, yb + 18 * SS), f"흰 판 바깥 {w_out}", font=font(15, True), fill=COL["ink"], anchor="mm")
    dr.text((cx, oy), title, font=font(17, True), fill=COL["ink"], anchor="mt")
    dr.text((cx, oy + 26 * SS), sub, font=font(12.5), fill=COL["sub"], anchor="mt")


FRONT_HEAD = 58 * SS                         # 위 그림 칸 제목 자리
FRONT_ZTOP = g.PB_A + g.PH + 32              # 위 그림에 보이는 높이 범위
FRONT_ZBOT = g.PB_A - g.HANG - 24


def ruler(dr, ox, oy, wpx, W):
    lo, hi = 70.0, 110.0
    xp = lambda w: ox + (w - lo) / (hi - lo) * wpx
    y = oy + 40 * SS
    dr.line([(xp(lo), y), (xp(hi), y)], fill=COL["sub"], width=2 * SS)
    for t in range(70, 111, 5):
        dr.line([(xp(t), y - 6 * SS), (xp(t), y + 6 * SS)], fill=COL["sub"], width=SS)
        dr.text((xp(t), y + 10 * SS), str(t), font=font(11.5), fill=COL["sub"], anchor="mt")
    # 신호 켜지는 범위: 83.0에서 켜짐은 확인, 양 끝은 모름
    dr.rounded_rectangle([xp(g.W_SIG - 3), y - 14 * SS, xp(g.W_SIG + 3), y - 4 * SS], radius=4 * SS, outline=GREEN, width=SS)
    dr.text((xp(g.W_SIG), y - 18 * SS), "신호 켜지는 범위 (양 끝은 아직 모름)", font=font(11.5), fill=GREEN, anchor="mb")
    w = g.widths()
    marks = [(g.W_CLOSE, "완전 닫힘 74.3\n(못 잡음 → 신호 꺼짐)", COL["ink"], "ma", 0),
             (g.W_SIG, "새 두께 5.3으로 잡는 폭 83.0\n= 사진 2 신호 켜진 폭", GREEN, "ra", -8),
             (w["old_grip"], f"지난 5안 두께 8로 잡는 폭 {w['old_grip']}\n(신호 자리보다 {w['old_off']} 넓음)", RED, "la", 8),
             (g.W_OPEN, "최대 벌림 105.3", COL["ink"], "ma", 0)]
    for wv, text, col, anc, dx in marks:
        dr.ellipse([xp(wv) - 6 * SS, y - 6 * SS, xp(wv) + 6 * SS, y + 6 * SS], fill=col)
        ty = y + 30 * SS
        dr.line([(xp(wv), y + 6 * SS), (xp(wv), ty + 4 * SS)], fill=col, width=SS)
        dr.text((xp(wv) + dx * SS, ty), text, font=font(12.5, col != COL["ink"]), fill=col, anchor=anc,
                align="center" if anc == "ma" else ("right" if anc == "ra" else "left"), spacing=3 * SS)
    dr.text((xp(w["mid"]) + 4 * SS, y - 8 * SS), "행정 가운데 89.8", font=font(11), fill=COL["sub"], anchor="lb")


# ───────────────────────────── 아래: 옆 단면 ─────────────────────────────
SIDE_WIN = (-70.0, -21.5, 37.0, 33.0)        # 옆 단면 보이는 범위: x0, x1, 판 아래 끝 기준 아래 · 위


def side_panel(im, dr, ox, oy, d, mod, title, hi, notes):
    X0, X1, ZLO, ZHI = SIDE_WIN
    pw, ph = int((X1 - X0) * S), int((ZLO + ZHI) * S)
    pb = d["pb"]
    z1 = pb + ZHI
    fin, pads = d["finger"].val(), [p.val() for p in d["pads"]]
    plate, screws, jaw = mod.plate_left(pb).val(), mod.screws_left(pb).val(), mod.jaw_left(pb).val()
    sub = Image.new("RGB", (pw, ph), (247, 248, 250))
    ds = ImageDraw.Draw(sub)
    ps = lambda p: ((p.x - X0) * S, (z1 - p.z) * S)
    qs = lambda x, z: ((x - X0) * S, (z1 - z) * S)
    for z0, zt, c in ((pb - ZLO - 1, g.JOINT, "body"), (g.JOINT, 82.81, "lid"), (82.81, g.PACK_TOP, "top")):
        ds.rectangle([qs(-33, zt), qs(X1 + 1, z0)], fill=COL[c], outline=COL["pack_o"], width=SS)
    draw_faces(ds, faces_at(jaw, "y", 0), ps, COL["jaw"], COL["jaw_o"])
    draw_faces(ds, faces_at(plate, "y", 0), ps, COL["plate"], COL["plate_o"])
    draw_faces(ds, faces_at(fin, "y", 0), ps, COL["finger"], COL["finger_o"])
    for p in pads:
        draw_faces(ds, faces_at(p, "y", 0), ps, COL["pad"], COL["pad"], 1)
    draw_faces(ds, faces_at(screws, "y", g.HOLE_PITCH / 2), ps, COL["screw"], COL["screw_o"])
    im.paste(sub, (ox, oy))
    dr.rectangle([ox, oy, ox + pw, oy + ph], outline=(206, 210, 218), width=SS)
    dr.text((ox + pw / 2, oy - 14 * SS), title, font=font(17, True), fill=COL["hi"] if hi else COL["ink"], anchor="mb")
    pxz = lambda x, z: (ox + (x - X0) * S, oy + (z1 - z) * S)
    for text, at, to, col, anc in notes:
        label(dr, text, pxz(*at), pxz(*to), font(12.5), col, anc)
    return pw, ph


def make_sheet(vs):
    k = 3.0 * SS                                   # 위 그림 px/mm
    fw = int(140 * k)
    W = 40 * SS + 3 * fw + 2 * 30 * SS
    old = g2.a4()
    X0, X1, ZLO, ZHI = SIDE_WIN
    pw, ph = int((X1 - X0) * S), int((ZLO + ZHI) * S)
    gap = (W - 40 * SS - 3 * pw) // 2
    y_front = 100 * SS
    fh = int(FRONT_HEAD + (FRONT_ZTOP - FRONT_ZBOT) * k)
    y_rul = y_front + fh + 6 * SS
    y_side = y_rul + 172 * SS
    H = y_side + ph + 70 * SS
    im = Image.new("RGB", (W, H), (255, 255, 255))
    dr = ImageDraw.Draw(im)
    dr.text((20 * SS, 18 * SS), "그리퍼 손가락 v3 출력판 — 벌림 · 닫힘 신호 · 닫힘 사진으로", font=font(25, True), fill=COL["ink"])
    dr.text((20 * SS, 58 * SS), "흰 판 바깥 폭은 12-11 저녁 사진 3장의 캘리퍼 눈금을 읽은 값입니다. 손가락은 v3 출력판(신발, 두께 5.3, 판 아래 20, 패드 아래 끝까지, 어깨 턱 없음)입니다.",
            font=font(13.5), fill=COL["sub"])
    w = g.widths()
    states = [(g.W_OPEN, True, False, "① 최대 벌림 (사진 1)", f"손가락 ↔ 팩 한쪽 {w['open_gap']:.1f} mm 비킴"),
              (g.W_SIG, True, True, "② 뚜껑 · 팩을 잡고 멈춤 (사진 2)", "새 두께면 여기서 멈춤 → 신호 켜짐"),
              (g.W_CLOSE, False, False, "③ 완전 닫힘 (사진 3)", f"못 잡으면 여기까지 → 신호 꺼짐 → '파지 실패'")]
    for i, (wv, pack, lamp, t, s) in enumerate(states):
        front_state(dr, 20 * SS + i * (fw + 30 * SS), y_front, k, wv, pack, lamp, t, s, vs[1])
    ruler(dr, 60 * SS, y_rul, W - 120 * SS, W)
    # 옆 단면 3칸
    P = lambda u, z: (-33 - u, z)
    nb, nf = vs
    L0 = 36.0                                                                          # 글 시작 u (왼쪽 빈자리)
    n_old = [("두께 8 (패드 1 + 7)", P(4.5, 70), P(L0, 64), RED, "lm"),
             ("본체 쪽 0.3 단 → 뚜껑을 내릴 때\n본체 윗모서리에 걸림", P(0.2, g.JOINT - 3), P(L0, 44), RED, "lm")]
    n_b = [("판 아래를 바깥 벽까지\n통째로 채움", P(8.0, nb["pb"] - 12), P(L0, 54), COL["ink"], "lm"),
           ("패드는 뚜껑 쪽만", P(0.5, 79), P(L0, 88), COL["ink"], "lm"),
           ("바깥 벽 20 (안쪽 벽보다 1.5 높음)", P(10.0, nb["pb"] + 19.5), P(L0, 100), COL["ink"], "lm")]
    n_f = [("고무 패드 아래 끝까지\n(뚜껑 + 본체 12 잡음)", P(0.5, 58), P(L0, 44), COL["hi"], "lm"),
           ("판 아래 발은 6만", P(9.0, nf["pb"] - 3), P(L0, 62), COL["hi"], "lm"),
           ("두께 5.3", P(3.0, 76), P(L0, 76), COL["hi"], "lm"),
           ("바깥 벽 18.5 (안쪽 벽과 같은 높이)\n→ 재료 · 시간 줄임", P(8.0, nf["top"] - 0.5), P(L0, 98), COL["hi"], "lm")]
    panels = [(old, g2, "지난 4안 (두께 8)", False, n_old), (nb, g, "B 앞 판 (판 아래 통째로)", False, n_b), (nf, g, "v3 출력판 (2개 1시간 51분)", True, n_f)]
    for i, (d, mod, t, hi, notes) in enumerate(panels):
        side_panel(im, dr, 20 * SS + i * (pw + gap), y_side, d, mod, t, hi, notes)
    dr.text((20 * SS, y_side + ph + 22 * SS), "옆 단면은 가운데(y = 0)에서, 나사는 나사 자리에서 잘라 겹쳐 그렸습니다. 그리퍼 쪽 모양(조 · 나사 위치)은 사진 어림입니다.",
            font=font(13), fill=COL["sub"])
    im = im.resize((W // SS, H // SS), Image.LANCZOS)
    im.save(PNG)
    return im.size


# ───────────────────────────── 3D 목업 ─────────────────────────────
def main():
    vs = [fn() for fn in g.VARIANTS]
    print(g.widths())
    nums = {d["key"]: g.numbers(d) for d in vs}
    for q in nums.values():
        print(q)
    print("그림:", make_sheet(vs), PNG)
    if "--sheet" in sys.argv:
        return

    w = g.widths()
    pack = [it for it in mg.kind_items(v.pack_items("v7"), "s2") if it["role"] in ("bottom", "body", "lid", "top")]
    cutter = cq.Workplane("XY").box(200, 200, 400, centered=False).translate((0, -200, -50)).val()
    R = lambda wp: g.mirror_x(wp).val().cut(cutter)
    L = lambda wp: wp.val()
    nf = [d for d in vs if d["key"] == "nf"][0]
    pb = nf["pb"]
    parts = [("pallet", "base", b.make_jig().val(), ALU, 1, 0, None),
             ("guide", "base", j.make_guide_v7().val(), JIGC, 1, 0, None),
             ("body_g", "grip", g.body(pb).val(), ALU, 1, 0, "gB"),
             ("jaw_l", "grip", L(g.jaw_left(pb)), ALU, 1, 0, "gL"), ("jaw_r", "grip", R(g.jaw_left(pb)), ALU, 1, 0, "gR"),
             ("plate_l", "plate", L(g.plate_left(pb)), WHITE, 1, 0, "gL"), ("plate_r", "plate", R(g.plate_left(pb)), WHITE, 1, 0, "gR"),
             ("scr_l", "grip", L(g.screws_left(pb)), SCREW, 1, 0, "gL"), ("scr_r", "grip", R(g.screws_left(pb)), SCREW, 1, 0, "gR")]
    for it in pack:
        parts.append((f"pack_{it['role']}", "pack", located(it).cut(cutter), tuple(it["color"]), 1, 0, "pk"))
    for d in [nf]:
        dz, st, u = 0.0, 1, 0
        parts.append((f"{d['key']}_l", "new", L(d["finger"].translate((0, 0, dz))), NEW, st, u, "gL"))
        parts.append((f"{d['key']}_r", "new", R(d["finger"].translate((0, 0, dz))), NEW, st, u, "gR"))
        for k, p in enumerate(d["pads"]):
            p = p.translate((0, 0, dz))
            parts.append((f"{d['key']}_pl{k}", "pad", L(p), PADC, st, u, "gL"))
            parts.append((f"{d['key']}_pr{k}", "pad", R(p), PADC, st, u, "gR"))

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
              {"id": "new", "label": "손가락 v3 출력판 (두께 5.3 · 판 아래 20)", "color": list(NEW), "shell": False, "kind": "출력"},
              {"id": "pad", "label": "고무 패드 (아래 끝까지, 1 mm로 그림)", "color": list(PADC), "shell": False, "kind": "구매"}]

    T = lambda yaw, pitch, dist, tg: {"yaw": yaw, "pitch": pitch, "dist": dist, "target": list(tg)}
    cam = T(14, 9, 300, (14, 0, 68))
    cam_wide = T(8, 12, 380, (0, 0, 78))
    still = [[0, 0, 0, 0]]
    op = (w["open"] - w["sig"]) / 2                     # 다 열 때 한쪽이 움직이는 길이 11.15
    grab = {"gL": [[0, 0, 40, -op], [1000, 0, 0, -op], [1700, 0, 0, 0]], "gR": [[0, 0, 40, op], [1000, 0, 0, op], [1700, 0, 0, 0]],
            "gB": [[0, 0, 40, 0], [1000, 0, 0, 0]], "pk": still}
    stay = {"gL": still, "gR": still, "gB": still, "pk": still}
    opened = {"gL": [[0, 0, 0, 0], [900, 0, 0, -op]], "gR": [[0, 0, 0, 0], [900, 0, 0, op]], "gB": still, "pk": still}
    q = nums["nf"]
    steps = [
        dict(t="열고 내려가 잡기 — 사진 3장의 폭으로", ms=1800, cam=cam_wide, kf=grab,
             d=[f"다 열면 흰 판 바깥이 {w['open']}입니다(사진 1). 손가락은 팩 옆면에서 한쪽 {w['open_gap']:.1f} mm 떨어져 내려갑니다.",
                f"닫으면 손가락이 팩(66)에 닿아 흰 판 바깥 {w['grip']}에서 멈춥니다. 사진 2에서 닫힘 신호가 켜진 폭과 같습니다.",
                f"못 잡으면 {w['close']}까지 닫히고(사진 3) 신호가 꺼집니다. r2.py는 이것을 '뚜껑 파지 실패'로 알고 다시 집습니다.",
                f"지난 5안 두께(8)로는 {w['old_grip']}에서 멈춥니다. 신호 자리보다 {w['old_off']} 넓어 신호가 안 켜질 가능성이 큽니다."]),
        dict(t="출력판 — 신발 · 패드 아래 끝까지 (어깨 턱 없음)", ms=1000, cam=cam, kf=stay,
             d=[f"판 아래로 {g.HANG:.0f} mm 내려옵니다(3안 18 · 4안 22 사이). 손가락 높이는 {q['size'][2]:.1f}입니다.",
                f"두께는 판 안쪽면에서 팩까지 {g.T_GRIP}(고무 패드 1 + 출력 {g.FT:.1f})입니다. 사진 2의 신호 자리에서 멈추는 두께입니다.",
                f"고무 패드를 손가락 아래 끝까지 붙입니다. 뚜껑과 본체 아래쪽({q['body_grip']:.0f} mm)까지 같은 면으로 같이 잡습니다.",
                "어깨 턱은 없습니다(필요하면 나중에 붙임). 판 아래 발은 6 mm만 두고 그 아래는 잡는 벽만 남겨 출력 시간을 줄였습니다.",
                "지난 4안의 '본체 쪽 0.3 단'도 없습니다. 위아래가 한 면이라 뚜껑만 집어 본체 위로 내릴 때 걸리는 단이 없습니다."]),
        dict(t="다 열었을 때 옆 공간 — 매거진 · 트레이", ms=1100, cam=cam_wide, kf=opened,
             d=[f"다 열면 손가락 바깥끼리 {w['ext_open']}입니다. 잡았을 때는 {w['ext_grip']}입니다.",
                f"손가락이 뚜껑 아랫면보다 {q['below_lid']:.0f} mm 더 내려옵니다. 매거진에서 뚜껑만 집을 때 이만큼 아래가 비어 있어야 합니다.",
                "옆 뚜껑 · 칸막이가 이 바깥 폭 안에 들어오면 부딪힙니다. 매거진 모양을 정할 때 이 두 숫자를 넣어 주세요."]),
    ]
    tags = []
    tag = lambda p, t, k, t0=300, fg="gR": tags.append({"p": [round(q, 2) for q in p], "t": t, "k": k, "t0": t0, **({"fg": fg} if fg else {})})
    tag((44, 0, pb - 6), f"잡음 {w['grip']} — 신호 켜짐", 1, 1700)
    tag((40, 0, pb - 17), "판 아래 20", 2, 300)
    tag((36, 0, pb - 4), "패드 아래 끝까지", 2, 600)
    tag((30, 0, g.PACK_TOP + 5), "어깨 턱 없음", 2, 900)
    tag((58, 0, pb + 12), f"바깥끼리 {w['ext_open']}", 3, 900)

    rows = [["항목", "지난 4안", "v3 출력판"],
            ["두께 (판 안쪽면 → 팩)", "8.0", f"{g.T_GRIP}"],
            ["잡았을 때 흰 판 바깥 폭", f"{w['old_grip']}", f"{w['grip']}"],
            ["닫힘 신호 (사진 2 = 83.0)", f"{w['old_off']} 넓음 → 안 켜질 수 있음", "같은 폭 → 켜짐"],
            ["다 열었을 때 팩과 한쪽 틈", "8.3", f"{w['open_gap']:.1f}"],
            ["잡은 뒤 더 닫힐 수 있는 길이 (한쪽)", "7.0", f"{w['close_more']}"],
            ["판 아래로 내려온 길이", "22", f"{q['hang']:.0f}"],
            ["고무 패드", "뚜껑 쪽", "아래 끝까지 (뚜껑 + 본체)"],
            ["크기 (두께 × 폭 × 높이)", "16.6 × 44.7 × 42", " × ".join(f"{s:g}" for s in q["size"])],
            ["부피 (한 개)", "16.7 cm³", f"{q['vol_cm3']} cm³"],
            ["출력 (3DWOX 1, 층 0.3)", "—", "2개 1시간 51분 · 20.9 g"],
            ["뚜껑을 본체 위로 내릴 때", "0.3 단이 걸림", "한 면 · 아래 입구 깎음"]]
    data = {"title": "그리퍼 손가락 v3 출력판 (2026-12-11)",
            "subtitle": "사진 3장(최대 벌림 · 닫힘 신호 · 완전 닫힘)의 폭으로 두께를 정하고, 어깨 턱 없이 고무 패드를 아래 끝까지 붙여 뚜껑과 본체를 같이 잡습니다.",
            "h": {"steps": "단계별 보기", "tools": "지난 4안과 비교", "checks": "달기 전 · 단 뒤 확인할 것", "cautions": "근거 · 어림"},
            "meshes": meshes, "instances": insts, "groups": groups, "steps": steps, "tags": tags,
            "fg": {"gL": [0, 0, 0], "gR": [0, 0, 0], "gB": [0, 0, 0], "pk": [0, 0, 0]}, "final": 2,
            "done_cam": cam, "tools": rows,
            "checks": ["신호가 켜지는 범위의 양 끝: 공기를 빼고 손으로 천천히 닫으면서 불이 켜질 때 · 꺼질 때 흰 판 바깥 폭을 캘리퍼로 재 주세요. 지금은 83.0에서 켜진다는 것만 압니다.",
                       "어긋나면 센서를 레일에서 밀어 맞추면 됩니다(SMC 설명서: 잡은 상태에서 불이 켜지는 점보다 0.3 ~ 0.5 더 가서 고정).",
                       f"작은 나사 길이: 6 mm(판 3.2 + 물림 2.8). 8 mm면 잡는 면으로 뚫고 나옵니다.",
                       "고무 패드 두께: 1.0으로 계산했습니다. 0.2 다르면 잡는 폭이 0.4 바뀝니다.",
                       "뚜껑만 집어 본체 위로 내릴 때 패드 아래쪽이 본체 윗모서리를 스칩니다. 처음에는 낮은 속도로 내려 보세요.",
                       f"매거진: 뚜껑 아랫면보다 {q['below_lid']:.0f} mm 아래가 비어 있고, 다 열었을 때 바깥끼리 {w['ext_open']} 안에 옆 뚜껑 · 칸막이가 없어야 합니다."],
            "cautions": [["흰 판 바깥 폭:", f"12-11 저녁 사진 3장 캘리퍼 눈금 — 최대 벌림 {w['open']} · 닫힘 신호 {w['sig']} · 완전 닫힘 {w['close']}. 완전 닫힘에서는 두 센서 모두 꺼짐."],
                         ["그리퍼:", "이름표 TPC NFW2-16A(뒤 글자 가려짐). TPC 사양서는 찾지 못함. 움직이는 길이 31.0이 같은 형식 SMC MHL2-16D(30)와 맞아 한쪽 힘 45 N(0.5 MPa) · 센서 히스테리시스 0.5는 SMC 값으로 씀."],
                         ["두께 계산:", f"(83.0 − 2 × {g.PT} − 66) / 2 = {g.T_GRIP}. 판 두께 3.2는 12-11 사진 값(3.2 ~ 3.3)."],
                         ["r2.py:", "뚜껑을 닫고 0.4초 뒤 M240(X10B)이 꺼져 있으면 파지 실패, 2번 해 보고 에러 1(M308)."],
                         ["출력:", "끝면을 바닥에 세워 출력(받침 없음). G-code를 층별로 다시 읽어 홈 3.5 · 안쪽 벽 4.3 · 바깥 벽 2.6 · 나사 자리 1.0 막힘이 모델과 같음을 확인."]],
            "unverified": "실물 출력 · 조립 전입니다. 신호 켜지는 범위의 양 끝, 그리퍼 쪽 모양(조 · 나사 위치)은 아직 재지 않았습니다."}
    html = (HERE / "viewer_grip_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    OUT.write_text(html, encoding="utf-8")
    print(f"목업: 형상 {len(meshes)}종, 삼각형 {sum(m['n'] for m in meshes.values())}, {len(html.encode('utf-8')) / 1e6:.2f} MB → {OUT}")


if __name__ == "__main__":
    main()
