"""틈 줄이기 시안 3가지 시뮬레이터 (2026-12-11): 지금(v7 자석 겹침) ↔ 시안 1 · 2 · 3, 3D 단계 보기 + 납 두께 단면 계산.
    python build_gap_1211.py [출력 html]   → 기본 ../팩_틈줄이기_시안3_시뮬레이터_1211.html
가상 모델(pack_v8.py)만 쓴다. 출력 파일은 만들지 않는다.
"""
import json
import sys
from pathlib import Path

import cadquery as cq

import pack_model as b
import pack_top as t
import pack_v7 as v
import pack_v8 as x
from build_viewer import mesh_blob

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "팩_틈줄이기_시안3_시뮬레이터_1211.html"
KEYS = ["now", "S1", "S2", "S3"]
LABEL = {"now": "지금", "S1": "시안 1", "S2": "시안 2", "S3": "시안 3"}
PLATE, LID, BODY, CT, WIRE, SCREW = (0.35, 0.64, 0.66), (0.62, 0.72, 0.84), (0.87, 0.83, 0.75), (0.80, 0.80, 0.76), (0.85, 0.62, 0.15), (0.30, 0.32, 0.35)
RED, BLUE = (0.82, 0.27, 0.23), (0.25, 0.42, 0.78)
DX = 38.0                                   # 1단계: 두 판을 나란히 놓는 거리
PHOTO = dict(top=0.4, bot=0.8, joint=0.65)  # 12-11 사진에서 읽은 틈 (± 0.1)
SEC_Y = 13.0


def comp(shapes):
    return cq.Compound.makeCompound(list(shapes))


def place(wp, x0, y0, z0, rx=0, rz=0):
    return wp.val().located(b.loc(x0, y0, z0, rx, rz))


def build(key):
    """한 시안의 형상 묶음 (부품 자기 좌표: 접점판 · 본체 · 뚜껑은 밑면 z = 0)."""
    o = x.NOW if key == "now" else x.OPT[key]
    H = v.H7 if key == "now" else x.H8(o)
    s = x.stack(key)
    if key == "now":
        bot, body, lid, top = v.bottom7(), v.body7("s2"), v.lid7("s2"), v.top7()
        ts, bs, pins = v.TOP_SCREWS7, t.C2_BOT_SCREWS, t.C2_BOT_PINS
    else:
        bot, body, lid, top = x.bottom8(o), x.body8(o), x.lid8(o), x.top8(o)
        ts, bs, pins = x.TOP_SCREWS8, x.BOT_SCREWS8, x.BOT_PINS8
    spl = round(v.SPRING_FREE7 - s["press"], 3)
    spring, button = t.contact_real(True, spring_len=spl), t.contact_real(False)
    zb, dq = t.BOT_T - o["depth"], o["depth"]
    _, P_BOT, P_TOP = x.pos8(o)
    ctb = comp(place(spring if v.BOT_TYPE7[k] == "spring" else button, bx, by, zb, 0, ba) for k, (bx, by, ba) in P_BOT.items())
    ctt = comp(place(spring if v.TOP_TYPE7[k] == "spring" else button, tx, ty, dq, 180, ta) for k, (tx, ty, ta) in P_TOP.items())
    wb = comp([v.staple7(v.tab_hole7(*P_BOT["A"]), v.tab_hole7(*P_BOT["B"]), zb, True).val(),
               v.staple7(v.tab_hole7(*P_BOT["D"]), v.tab_hole7(*P_BOT["C"]), zb, True).val()])
    wt = v.staple7(v.tab_hole7(*P_TOP["B"]), v.tab_hole7(*P_TOP["C"]), dq, False).val()
    return dict(o=o, H=H, s=s, bot=bot.val(), body=body.val(), lid=lid.val(), top=top.val(), ctb=ctb, ctt=ctt, wb=wb, wt=wt,
                ts=ts, bs=bs, pins=pins, spl=spl, face_bot=zb + b.CT_T)


def vol(a, c):
    try:
        return round(a.intersect(c).Volume(), 3)
    except Exception:
        return -1.0


def checks_of(B):
    """CAD 간섭 계산: 접점 ↔ 판, 맞닿는 부품끼리."""
    H = B["H"]
    up = lambda shp, z: shp.moved(cq.Location(cq.Vector(0, 0, z)))
    body, lid, top = up(B["body"], t.BOT_T), up(B["lid"], H["Z_LID"]), up(B["top"], H["Z_TP"])
    return dict(valid=all(B[k].isValid() for k in ("bot", "body", "lid", "top")),
                solids=[len(B[k].Solids()) for k in ("bot", "body", "lid", "top")],
                ct_bot=vol(B["ctb"], B["bot"]), ct_top=vol(B["ctt"], B["top"]),
                ct_body=vol(B["ctb"], body), ct_lid=vol(up(B["ctt"], H["Z_TP"]), lid),
                bot_body=vol(B["bot"], body), lid_top=vol(lid, top), body_lid=vol(body, lid),
                wire_bot=vol(B["wb"], B["bot"]), wire_top=vol(B["wt"], B["top"]),
                wire_body=vol(B["wb"], body), wire_lid=vol(up(B["wt"], H["Z_TP"]), lid))


def main():
    built = {k: build(k) for k in KEYS}
    chk = {k: checks_of(built[k]) for k in KEYS}
    for k in KEYS:
        print(k, built[k]["s"])
        print("   간섭", chk[k])
    meshes, insts, tags = {}, [], []
    meshes["screw"] = mesh_blob(v.screw310().val(), 0.05, 0.4)
    meshes["cell"] = mesh_blob(v.cell7().val(), 0.08, 0.4)

    def inst(m, g, col, p, st, u, vk, rx=0, bb=None, dr=0, dl=0):
        d = {"m": m, "g": g, "p": [round(q, 3) for q in p], "rx": rx, "rz": 0, "c": [round(c, 3) for c in col], "st": st, "u": u, "v": vk,
             "bb": [round(q, 2) for q in bb]}
        if dr:
            d["dr"], d["dl"] = dr, dl
        insts.append(d)

    tag = lambda vk, k, p, text, t0=300: tags.append({"p": [round(q, 2) for q in p], "t": text, "k": k, "t0": t0, "v": vk})
    slab = cq.Workplane("XY").box(70, 1.2, 17.0, centered=(True, False, False)).translate((0, SEC_Y, -1.0)).val()
    for k in KEYS:
        B = built[k]
        o, H, s = B["o"], B["H"], B["s"]
        for name, tol in (("bot", 0.04), ("top", 0.04), ("body", 0.08), ("lid", 0.08), ("ctb", 0.05), ("ctt", 0.05), ("wb", 0.05), ("wt", 0.05)):
            meshes[f"{name}_{k}"] = mesh_blob(B[name], tol, 0.4)
        flat = [-33, -33, 0, 33, 33, 6]
        # 1단계: 두 판을 칸이 위로 오게 나란히 (왼쪽 = 아래 접점판, 오른쪽 = 위 접점판을 뒤집어 놓음)
        inst(f"bot_{k}", "plate", PLATE, (-DX, 0, 0), 1, 1, k, bb=flat)
        inst(f"ctb_{k}", "ct", CT, (-DX, 0, 0), 1, 1, k, bb=flat, dr=16, dl=500)
        inst(f"wb_{k}", "wire", WIRE, (-DX, 0, 0), 1, 1, k, bb=flat, dr=16, dl=1500)
        inst(f"top_{k}", "plate", PLATE, (DX, 0, b.TOP_T), 1, 1, k, rx=180, bb=flat)
        inst(f"ctt_{k}", "ct", CT, (DX, 0, b.TOP_T), 1, 1, k, rx=180, bb=flat, dr=16, dl=900)
        inst(f"wt_{k}", "wire", WIRE, (DX, 0, b.TOP_T), 1, 1, k, rx=180, bb=flat, dr=16, dl=1900)
        # 2단계: 납땜 자리 단면 (아래 접점판 + 본체 아랫부분, y = 13에서 자름)
        body_at = B["body"].moved(cq.Location(cq.Vector(0, 0, t.BOT_T)))
        for name, shp, g, col in (("bot", B["bot"], "plate", PLATE), ("body", body_at, "body", BODY), ("ctb", B["ctb"], "ct", CT), ("wb", B["wb"], "wire", WIRE)):
            sec = shp.intersect(slab)
            if sec.Volume() > 1e-4:
                meshes[f"sec_{name}_{k}"] = mesh_blob(sec, 0.03, 0.3)
                inst(f"sec_{name}_{k}", g, col, (0, 0, 0), 2, 2, k, bb=[-33, 13, 0, 33, 14.2, 16])
        # 3 ~ 5단계: 조립한 모습
        zl, zt = H["Z_LID"], H["Z_TP"]
        inst(f"bot_{k}", "plate", PLATE, (0, 0, 0), 3, 5, k, bb=flat)
        inst(f"ctb_{k}", "ct", CT, (0, 0, 0), 3, 5, k, bb=flat)
        inst(f"wb_{k}", "wire", WIRE, (0, 0, 0), 3, 5, k, bb=flat)
        inst(f"body_{k}", "body", BODY, (0, 0, t.BOT_T), 3, 5, k, bb=[-33, -33, 0, 33, 33, H["BODY_H"]])
        for n, (sx, sy) in enumerate(B["bs"]):
            inst("screw", "screw", SCREW, (sx, sy, v.BOT_HEAD7), 3, 5, k, bb=[-3, -3, 0, 3, 3, 10], dr=-20, dl=400 + 350 * n)
        inst(f"lid_{k}", "lid", LID, (0, 0, zl), 4, 5, k, bb=[-33, -33, 0, 33, 33, b.LID_CAP])
        inst(f"top_{k}", "plate", PLATE, (0, 0, zt), 4, 5, k, bb=[-33, -33, 0, 33, 33, 4])
        inst(f"ctt_{k}", "ct", CT, (0, 0, zt), 4, 5, k, bb=flat)
        inst(f"wt_{k}", "wire", WIRE, (0, 0, zt), 4, 5, k, bb=flat)
        for sl, (cx, cy) in b.SLOTS.items():
            if v.UP7[sl]:
                inst("cell", "cell", RED, (cx, cy, B["face_bot"] + B["spl"]), 4, 5, k, bb=[-10, -10, 0, 10, 10, 69])
            else:
                inst("cell", "cell", BLUE, (cx, cy, B["face_bot"] + v.BTN_UP + v.CELL_L7), 4, 5, k, rx=180, bb=[-10, -10, -69, 10, 10, 0])
        for n, (sx, sy) in enumerate(B["ts"]):
            inst("screw", "screw", SCREW, (sx, sy, H["TOTAL"] - t.TOP_CSK_SINK5 - 0.45), 4, 5, k, rx=180, bb=[-3, -3, -10, 3, 3, 0], dr=20, dl=400 + 300 * n)

        # 꼬리표
        seat = v.SEAT7 if k == "now" else x.SEAT8
        gl, gw, gd = o["well"]
        tag(k, 1, (-DX, -40, 8), "아래 접점판", 200)
        tag(k, 1, (DX, -40, 8), "위 접점판 (뒤집어 놓음)", 200)
        tag(k, 1, (-DX - 12.3, 13 + 10, 9), f"칸 {seat[0]} × {seat[1]} · 깊이 {o['depth']}" + (" · 돌기 4곳" if k == "now" else " · 돌기 없음"), 2300)
        tag(k, 1, (-DX, -13 - 7, 9), f"납땜 자리 {gl} × {gw} · 칸 바닥에서 {gd} 더", 2700)
        tag(k, 2, (-19, SEC_Y, 1.6), "아래 접점판", 200)
        tag(k, 2, (-1.5, SEC_Y, 11.0), "본체", 200)
        tag(k, 2, (-13, SEC_Y, t.BOT_T - o["depth"] - 1.3), f"칸 깊이 {o['depth']} (접점 판 {b.CT_T})", 600)
        tag(k, 2, (-1, SEC_Y, t.BOT_T - o["depth"] - gd - 1.1), f"납땜 자리 (접점 뒤로 {s['well_room']})", 1000)
        tag(k, 2, (-1, SEC_Y, t.BOT_T + 2.0), f"맞은편 홈 {s['relief']}" if s["relief"] else "맞은편은 평평함", 1400)
        tag(k, 2, (-19.5, SEC_Y, t.BOT_T + o["ledge"] + 1.4), f"턱 {o['ledge']}", 1800)
        tag(k, 3, (0, 0, -9), f"아래 나사 {len(B['bs'])}곳" + (" (대각)" if k == "now" else " (모서리 네 곳)"), 600)
        tag(k, 4, (0, 0, H["TOTAL"] + 9), "위 나사 " + ("모서리 2 + 가운데" if k == "now" else "모서리 4 + 가운데"), 600)

    T = lambda yaw, pitch, dist, tg: {"yaw": yaw, "pitch": pitch, "dist": dist, "target": list(tg)}
    S = {k: built[k]["s"] for k in KEYS}
    n0 = S["now"]
    r = lambda q: f"{q:g}"
    steps = [
        dict(t="단자 칸 — 넓히고, 묻기", ms=4200, cam=T(-8, 52, 250, (0, 0, 2)), kf={},
             d=["두 접점판을 칸이 위로 오게 나란히 놓은 모습입니다. 접점 → 짝을 잇는 선(납땜) 순서로 내려옵니다."],
             dv={"now": [f"지금 칸은 옆벽 돌기 사이가 {x.CT[1] + 2 * n0['side_design'][1]:.1f}인데 접점 폭은 {x.CT[1]}입니다(뽑은 G-code에서 다시 읽은 값). 출력하면 안쪽이 더 줄어 접점이 꽉 끼거나 돌기 위에 걸칩니다.",
                         f"칸 깊이 {n0['depth']}에 접점 판 {b.CT_T} → 남는 자리 {n0['free']}. 접점이 이보다 조금만 떠도 판이 뜹니다."],
                 **{k: [f"칸을 {x.SEAT8[0]} × {x.SEAT8[1]}로 넓히고 돌기를 없앴습니다. 한쪽 여유는 그림값 {S[k]['side_design'][0]}, 출력하면 약 {S[k]['side_print'][0]:.2f}로 봅니다.",
                        f"칸 깊이 {S[k]['depth']} → 접점이 {S[k]['free']}까지 떠 있어도 판이 붙습니다." + ("" if k != "S2" else " (지금과 같음: 접점 높이를 바꾸지 않습니다)")] for k in ("S1", "S2", "S3")}}),
        dict(t="납땜 자리 — 옆에서 자른 모습", ms=3600, cam=T(0, 0, 40, (-8, SEC_Y, 5.6)), kf={},
             d=["아래 접점판과 본체 아랫부분을 짝 접점 가운데에서 잘라 본 모습입니다(왼쪽 접점과 가운데 납땜 자리). 위 접점판 쪽도 같은 모양입니다.",
                "가운데 금색이 짝을 잇는 선과 납입니다(그림은 작은 납). 실제 납이 더 크면 어떻게 되는지는 위 '납 두께 넣어 보기'에서 봅니다."],
             dv={"now": ["납이 들어갈 곳은 가운데 3.4 × 4.0 홈뿐이고, 맞은편(본체 밑면)은 평평합니다."],
                 "S1": ["칸 전체를 0.4 더 팠습니다. 납땜 홈은 지금 크기 그대로입니다.",
                        f"접점이 0.4씩 물러나므로 본체를 {-x.OPT['S1']['dz']} 낮추고 턱을 {x.OPT['S1']['ledge']}로 얇게 해서 스프링 눌림과 + 꼭지 여유를 지금과 같게 맞췄습니다."],
                 "S2": ["칸 깊이는 그대로 두고 납땜 자리만 8 × 5 · 깊이 2.0으로 키웠습니다. 맞은편에도 0.6 홈을 팠습니다.", "접점 높이가 그대로라 스프링 · 턱 · 본체 높이를 건드리지 않습니다."],
                 "S3": ["칸을 0.2 더 파고, 납땜 자리를 8 × 5 · 깊이 1.6으로, 맞은편 홈 0.6을 더했습니다.",
                        f"본체 높이는 그대로 둡니다. 대신 스프링 눌림이 {n0['press']} → {S['S3']['press']}로 줄어듭니다. 턱은 {n0['ledge']} → {S['S3']['ledge']}로 0.2 얇게 해서 + 꼭지가 버튼에 닿는 여유({S['S3']['nub']})를 지금과 같게 맞췄습니다."]}),
        dict(t="아래 접점판 나사", ms=3600, cam=T(-38, -38, 300, (0, 0, 22)), kf={},
             d=["팩을 밑에서 올려다본 모습입니다."],
             dv={"now": ["지금은 대각 두 곳만 조입니다. 나머지 두 모서리는 핀만 있어서 접점 · 납이 밀면 그쪽이 들립니다."],
                 **{k: ["모서리 네 곳을 조입니다. 핀 2개는 변 가운데로 옮겼습니다(180° 돌리면 안 맞게 한쪽은 4.5 안쪽).",
                        "본체 밑구멍 입구에 Ø3.4 × 0.6 자리를 팠습니다(제안): 나사가 밀어 올린 살이 판을 띄우지 않게."] for k in ("S1", "S2", "S3")}}),
        dict(t="위 접점판 나사", ms=3600, cam=T(-38, 36, 300, (0, 0, 66)), kf={},
             d=["위에서 본 모습입니다."],
             dv={"now": ["지금은 모서리 두 곳 + 가운데입니다."],
                 **{k: ["모서리 네 곳 + 가운데를 조입니다. 새 두 모서리의 뚜껑 밑구멍은 지금 두 곳과 같은 모양입니다(아래 자석 나사 구멍과 0.95 떨어짐)."] for k in ("S1", "S2", "S3")}}),
        dict(t="전체", ms=2600, cam=T(-40, 18, 330, (0, 0, 44)), kf={},
             d=["'투시'를 누르면 안쪽이 보입니다."],
             dv={"S1": [f"팩 높이가 {n0['total']} → {S['S1']['total']}로 0.8 낮아집니다. 본체 · 뚜껑 이음도 0.8 내려가므로 그리퍼 티칭 높이와 측정 스테이션 높이를 다시 맞춰야 합니다."],
                 "S2": ["겉모양과 높이는 지금과 같습니다."], "S3": ["겉모양과 높이는 지금과 같습니다."], "now": []}),
    ]

    def vinfo(k):
        s, o = S[k], built[k]["o"]
        ch = lambda a, c: (a, c, k != "now" and c != rowv["now"][a]) if k != "now" else (a, c, False)
        return s, o

    def rowvals(k):
        s, o = S[k], built[k]["o"]
        seat = v.SEAT7 if k == "now" else x.SEAT8
        return {"단자 칸": f"{seat[0]} × {seat[1]}" + (" + 돌기" if k == "now" else ", 돌기 없음"),
                "칸 한쪽 여유 (출력 뒤 어림)": f"{s['side_print'][0]:+.2f}" + (" (끼임)" if s["side_print"][0] < 0 else ""),
                "칸 깊이": f"{s['depth']}",
                "짝 탭 끝 사이 (설계 · 가장 나쁜 경우)": f"{s['tab_gap']} · {s['tab_gap_worst']}" + (" (겹침)" if s["tab_gap_worst"] < 0 else ""),
                "접점이 떠도 되는 양": f"{s['free']}",
                "납 자리 (판 쪽)": f"{o['well'][0]} × {o['well'][1]}, 접점 뒤로 {s['well_room']}",
                "납 자리 (반대쪽)": f"{s['relief']}" if s["relief"] else "없음",
                "위 나사": "모서리 2 + 가운데" if k == "now" else "모서리 4 + 가운데",
                "아래 나사": "대각 2" if k == "now" else "모서리 4",
                "본체 높이": f"{s['body_h']}",
                "팩 높이": f"{s['total']}",
                "턱 두께": f"{s['ledge']}",
                "스프링 눌림": f"{s['press']}",
                "+ 꼭지 여유": f"{s['nub']}"}

    rowv = {k: rowvals(k) for k in KEYS}
    desc = {"now": ["12-11 사진의 실물입니다.", f"사진에서 읽은 틈: 위 접점판 ↔ 뚜껑 약 {PHOTO['top']}, 아래 접점판 ↔ 본체 약 {PHOTO['bot']}, 뚜껑 ↔ 본체 약 {PHOTO['joint']}."],
            "S1": ["팀원 의견 그대로: 칸 전체를 0.4 더 묻습니다.", "접점이 물러나는 만큼 본체를 0.8 낮추고 턱을 얇게 해야 합니다 → 팩 높이가 바뀝니다.",
                   "접점 자체가 뜨는 것에는 가장 넉넉하지만, 큰 납은 못 받습니다."],
            "S2": ["칸 깊이는 그대로, 납이 생기는 자리만 크고 깊게 팝니다(양쪽 모두).", "접점 높이 · 스프링 · 팩 높이가 지금과 같습니다.",
                   "큰 납에 가장 넉넉하지만, 접점 자체가 뜨는 것은 못 받습니다."],
            "S3": ["12-11 선택. 팀 의견(짝 접점 탭 끝이 살짝 겹침)도 반영: 짝 자리를 서로 쪽으로 0.7 옮기던 것을 0.35만 → 탭 끝 사이 0.7.", "칸을 0.2만 더 묻고, 납 자리도 크고 깊게 팝니다.", "팩 높이는 그대로. 스프링 눌림만 3.1 → 2.7로 줄어듭니다(턱을 0.2 얇게 해서 + 꼭지 여유는 그대로).",
                   "두 가지를 다 조금씩 받습니다."]}
    vi = {k: {"t": (x.NOW if k == "now" else x.OPT[k])["name"], "d": desc[k],
              "rows": [[a, c, bool(k != "now" and c != rowv["now"][a])] for a, c in rowv[k].items()]} for k in KEYS}
    rows = [["항목"] + [LABEL[k] for k in KEYS]] + [[a] + [rowv[k][a] for k in KEYS] for a in rowv["now"]]

    sim = {"ct": b.CT_T, "press0": n0["press"],
           "v": {k: {"depth": S[k]["depth"], "well": built[k]["o"]["well"][2], "wl": built[k]["o"]["well"][0], "relief": S[k]["relief"],
                     "rl": (built[k]["o"]["relief"] or (0, 0, 0))[0], "press": S[k]["press"], "ribs": k == "now"} for k in KEYS},
           "preset": [["사진 위쪽 틈 0.4쯤이 나오는 한 예", 1.2, 0.3, 0], ["사진 아래쪽 틈 0.8쯤이 나오는 한 예", 1.5, 0.4, 0],
                      ["접점만 0.25 뜬 경우", 0, 0, 0.25], ["납이 큰 경우", 2.2, 0.6, 0.1], ["납 없음", 0, 0, 0]],
           "note": "단순 계산입니다: (접점이 칸 바닥에서 뜬 양 + 접점 판 0.51 + 반대쪽 납) − 칸 깊이 = 판이 뜨는 양. 납이 납땜 자리보다 높으면 그만큼 접점이 바닥에서 뜹니다. "
                   "위 · 아래 접점판이 같은 상태라고 보고 스프링 눌림을 계산했습니다. '미리 넣기'의 숫자는 사진의 틈이 나오도록 어림으로 고른 값이고, 실제 납 두께는 아직 재지 않았습니다."}

    c_now, c_new = chk["now"], chk["S3"]
    data = {"title": "팩 틈 줄이기 — 시안 3가지 (2026-12-11, 시안 3 선택)",
            "subtitle": "지금 실물(v7 자석 겹침)에서 접점판이 뜨는 틈을 줄이는 세 가지 안입니다. 위 '보기'에서 시안을 바꾸고, '납 두께 넣어 보기'에서 납 크기에 따라 판이 얼마나 뜨는지 비교합니다. 가상 모델이고 출력 파일은 아직 없습니다.",
            "unverified": "가상 모델입니다. 납 두께는 아직 재지 않았고, 틈 값은 사진의 캘리퍼스 눈금을 읽은 것입니다(± 0.1). 뚜껑 ↔ 본체 틈은 이 시안들과 원인이 다를 수 있습니다.",
            "h": {"steps": "단계별로 보기", "tools": "지금 ↔ 시안 비교", "checks": "먼저 재 주시면 좋은 것", "cautions": "정한 값 · 어림 · 제안"},
            "meshes": meshes, "instances": insts, "groups": [
                {"id": "plate", "label": "접점판 (위 · 아래)", "color": list(PLATE), "shell": True, "kind": "출력"},
                {"id": "lid", "label": "뚜껑 몸통", "color": list(LID), "shell": True, "kind": "출력"},
                {"id": "body", "label": "본체", "color": list(BODY), "shell": True, "kind": "출력"},
                {"id": "ct", "label": "접점 (스프링 · 버튼)", "color": list(CT), "shell": False, "kind": "구매"},
                {"id": "wire", "label": "짝을 잇는 선 + 납", "color": list(WIRE), "shell": False, "kind": "납땜"},
                {"id": "screw", "label": "나사 3 × 10", "color": list(SCREW), "shell": False, "kind": "구매"},
                {"id": "cell", "label": "셀 (빨강 = + 위)", "color": list(RED), "shell": False, "kind": "구매"}],
            "steps": steps, "tags": tags, "fg": {}, "final": 5, "done_cam": T(-40, 18, 330, (0, 0, 44)), "tools": rows,
            "variants": [[k, LABEL[k]] for k in KEYS], "v0": "S3", "vinfo": vi, "sim": sim,
            "checks": ["납땜한 짝 접점에서 가장 두꺼운 곳의 두께(캘리퍼스로 집어서). 납이 판 쪽 · 반대쪽 어디로 더 불룩한지도. → 이 숫자 하나가 시안을 가릅니다.",
                       "판의 틈을 네 모서리에서 각각. 나사를 조인 모서리는 붙고 안 조인 모서리만 뜨는지.",
                       "접점을 칸에 끝까지 눌러 넣었을 때 판 면보다 낮게 들어가는지, 돌기 위에 걸쳐 있는지.",
                       f"뚜껑 ↔ 본체 틈 약 {PHOTO['joint']}: 자석 · 가이드 · 면 중 어디가 먼저 닿는지(유성펜을 칠하고 맞대면 닿은 곳만 지워집니다). 스프링이 미는 것이면 틈이 훨씬 크게 벌어지므로, 무엇인가 걸려서 생긴 틈으로 봅니다.",
                       "돌기를 없애면 접점이 칸에서 그냥 빠집니다. 조립할 때 괜찮은지(짝은 선으로 이어져 있고, 판을 뒤집어 얹는 순서)."],
            "cautions": [["칸 넓힘:", f"접점 {x.CT[0]} × {x.CT[1]}에 한쪽 0.3. 출력하면 안쪽이 한쪽 약 {x.SHRINK} 줄어드는 것으로 봤습니다(핀 구멍 Ø4.6 → 4.35, 자석 자리 Ø8.4 → 8.15 기록)."],
                         ["지금 칸:", f"뽑은 G-code에서 돌기 사이 11.0 · 벽 사이 11.5를 다시 읽었습니다. CAD로 접점과 판이 겹치는 부피: 지금 {c_now['ct_bot']} mm³(아래) · {c_now['ct_top']} mm³(위), 시안은 {c_new['ct_bot']} · {c_new['ct_top']}."],
                         ["스프링:", f"눌림 {n0['press']}은 스프링 10.9 · 셀 68.3 기준. 가장 짧은 스프링(도면 최소) · 가장 짧은 셀이면 지금 {n0['press_worst']}, 시안 3은 {S['S3']['press_worst']}."],
                         ["밑구멍 입구 자리:", "요청에 없던 제안입니다(Ø3.4 × 0.6). 철판피스가 밀어 올린 살이 판 밑에 끼는 것을 막습니다."],
                         ["다시 뽑는 부품:", "나사 자리가 늘어 네 부품 모두 다시 뽑아야 합니다(지금 본체 · 뚜껑에는 새 밑구멍과 핀 구멍이 없음)."],
                         ["출력 파일:", "시안을 고르신 뒤에 만듭니다."]]}
    html = (HERE / "viewer_gap_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    OUT.write_text(html, encoding="utf-8")
    ntri = sum(m["n"] for m in meshes.values())
    print(f"틈 줄이기 시뮬레이터: 형상 {len(meshes)}종, 삼각형 {ntri}, {OUT.stat().st_size / 1e6:.2f} MB → {OUT}")
    json.dump({"stack": S, "checks": chk}, open(HERE / "out_gap_1211.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
