"""6셀 팩 출력용(시안 3 개선 반영) 보기 시뮬레이터 (2026-12-11).
    python build_6s3_viewer.py [출력 html]   → 기본 ../팩_6셀_시안3_출력용_시뮬레이터_1211.html
목업(pack_6s.py, v7 기반) ↔ 출력용(pack_6s3.py)을 '보기' 버튼으로 바꿔 본다. 틀은 viewer_gap_template.html (4셀 시안 3 시뮬레이터와 같음).
G-code 되읽기 결과(out_6s3_gc.json, 팩하우징/gcode_분석도구/check_6s3.py)가 있으면 출력 시간 · 무게를 표에 넣는다.
"""
import json
import math
import sys
from pathlib import Path

import cadquery as cq

import pack_model as b
import pack_top as t
import pack_v7 as v
import pack_v8 as x
import pack_6s as s6
import pack_6s3 as n
import build_gap_1211 as G
from build_viewer import mesh_blob

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "팩_6셀_시안3_출력용_시뮬레이터_1211.html"
GCJ = HERE / "out_6s3_gc.json"
KEYS = ["mock", "s3"]
LABEL = {"mock": "목업 (12-11 오전, v7 기반)", "s3": "출력용 (시안 3 반영)"}
PLATE, LID, BODY, CT, WIRE, SCREW, RED, BLUE = G.PLATE, G.LID, G.BODY, G.CT, G.WIRE, G.SCREW, G.RED, G.BLUE
PADC, PADW = (0.92, 0.80, 0.35), (0.90, 0.45, 0.10)
DY = 40.0                                    # 1단계: 두 판을 앞뒤로 놓는 거리
SEC = -13.0                                  # 2단계: 짝 1–2 가운데 줄에서 자름
comp, place = G.comp, G.place


def build(key):
    if key == "mock":
        o, s = x.NOW, x.stack("now")
        bot, body, lid, top = s6.bottom6(), s6.body6(), s6.lid6(), s6.top6()
        BOT, TOP, PAD = s6.BOT, s6.TOP, s6.PAD
        ts, bs, pins, lpins = s6.TOP_SCREWS, s6.BOT_SCREWS, s6.BOT_PINS, s6.LID_PINS
        pad_d = v.SQ_DEPTH_BOT7 + s6.PAD_RAISE
    else:
        o, s = n.O, n.stack()
        bot, body, lid, top = n.bottom6(), n.body6(), n.lid6(), n.top6()
        BOT, TOP, PAD = n.BOT, n.TOP, n.PAD
        ts, bs, pins, lpins = n.TOP_SCREWS, n.BOT_SCREWS, n.BOT_PINS, n.LID_PINS
        pad_d = n.PAD_DEPTH
    H = v.H7
    dq = o["depth"]
    spl = round(v.SPRING_FREE7 - s["press"], 3)
    spring, button = t.contact_real(True, spring_len=spl), t.contact_real(False)
    zb = t.BOT_T - dq
    ctb = comp(place(spring if s6.BOT_TYPE[k] == "spring" else button, bx, by, zb, 0, ba) for k, (bx, by, ba) in BOT.items())
    ctt = comp(place(spring if s6.TOP_TYPE[k] == "spring" else button, tx, ty, dq, 180, ta) for k, (tx, ty, ta) in TOP.items())
    pads = comp(place(button, px, py, pad_d, 180, pa) for px, py, pa in PAD.values())
    wb = comp(v.staple7(v.tab_hole7(*BOT[p]), v.tab_hole7(*BOT[q]), zb, True).val() for p, q in s6.BOT_PAIRS)
    wt = comp(v.staple7(v.tab_hole7(*TOP[p]), v.tab_hole7(*TOP[q]), dq, False).val() for p, q in s6.TOP_PAIRS)
    wp = []
    for k, c in s6.PROBE.items():
        h1, h2 = v.tab_hole7(*TOP[c]), v.tab_hole7(*PAD[k])
        wp.append((n.wire_steps(h1, h2, dq, pad_d) if key == "s3" else v.staple7(h1, h2, dq, False)).val())
    return dict(o=o, s=s, H=H, bot=bot.val(), body=body.val(), lid=lid.val(), top=top.val(), ctb=ctb, ctt=ctt, pads=pads, wb=wb, wt=wt,
                wp=comp(wp), ts=ts, bs=bs, pins=pins, lpins=lpins, spl=spl, face_bot=zb + b.CT_T, BOT=BOT, TOP=TOP, PAD=PAD, pad_d=pad_d)


def vol(a, c):
    try:
        return round(a.intersect(c).Volume(), 3)
    except Exception:
        return -1.0


def checks_of(B):
    H = B["H"]
    up = lambda shp, z: shp.moved(cq.Location(cq.Vector(0, 0, z)))
    body, lid, top = up(B["body"], t.BOT_T), up(B["lid"], H["Z_LID"]), up(B["top"], H["Z_TP"])
    return dict(ct_bot=vol(B["ctb"], B["bot"]), ct_top=vol(B["ctt"], B["top"]), pad_top=vol(B["pads"], B["top"]),
                pad_lid=vol(up(B["pads"], H["Z_TP"]), lid), ct_body=vol(B["ctb"], body), ct_lid=vol(up(B["ctt"], H["Z_TP"]), lid),
                wire_bot=vol(B["wb"], B["bot"]), wire_top=vol(B["wt"], B["top"]), wpad_top=vol(B["wp"], B["top"]),
                wpad_lid=vol(up(B["wp"], H["Z_TP"]), lid), bot_body=vol(B["bot"], body), lid_top=vol(lid, top), body_lid=vol(body, lid))


def tab_gaps(B):
    out = []
    for pairs, seats in ((s6.BOT_PAIRS, B["BOT"]), (s6.TOP_PAIRS, B["TOP"])):
        for p, q in pairs:
            (x1, y1, _), (x2, y2, _) = seats[p], seats[q]
            out.append(round(math.hypot(x2 - x1, y2 - y1) - 2 * (b.CT_TOTAL - b.CT_H / 2), 2))
    return out


def main():
    built = {k: build(k) for k in KEYS}
    chk = {k: checks_of(built[k]) for k in KEYS}
    for k in KEYS:
        print(k, "간섭", chk[k], "탭 끝", tab_gaps(built[k]))
    GC = json.loads(GCJ.read_text(encoding="utf-8")) if GCJ.exists() else {}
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
    slab = cq.Workplane("XY").box(96, 1.2, 17.0, centered=(True, False, False)).translate((0, SEC, -1.0)).val()
    for k in KEYS:
        B = built[k]
        o, H, s = B["o"], B["H"], B["s"]
        for name, tol in (("bot", 0.04), ("top", 0.04), ("body", 0.08), ("lid", 0.08), ("ctb", 0.05), ("ctt", 0.05), ("pads", 0.05),
                          ("wb", 0.05), ("wt", 0.05), ("wp", 0.05)):
            meshes[f"{name}_{k}"] = mesh_blob(B[name], tol, 0.4)
        flat = [-47, -34, 0, 47, 34, 6]
        # 1단계: 두 판을 칸이 위로 오게 앞뒤로
        inst(f"bot_{k}", "plate", PLATE, (0, -DY, 0), 1, 1, k, bb=flat)
        inst(f"ctb_{k}", "ct", CT, (0, -DY, 0), 1, 1, k, bb=flat, dr=16, dl=500)
        inst(f"wb_{k}", "wire", WIRE, (0, -DY, 0), 1, 1, k, bb=flat, dr=16, dl=1500)
        inst(f"top_{k}", "plate", PLATE, (0, DY, b.TOP_T), 1, 1, k, rx=180, bb=flat)
        inst(f"ctt_{k}", "ct", CT, (0, DY, b.TOP_T), 1, 1, k, rx=180, bb=flat, dr=16, dl=900)
        inst(f"pads_{k}", "pad", PADC, (0, DY, b.TOP_T), 1, 1, k, rx=180, bb=flat, dr=16, dl=1100)
        inst(f"wt_{k}", "wire", WIRE, (0, DY, b.TOP_T), 1, 1, k, rx=180, bb=flat, dr=16, dl=1900)
        inst(f"wp_{k}", "padwire", PADW, (0, DY, b.TOP_T), 1, 1, k, rx=180, bb=flat, dr=16, dl=2100)
        # 2단계: 짝 1–2 가운데 줄 단면 (아래 접점판 + 본체 아랫부분)
        body_at = B["body"].moved(cq.Location(cq.Vector(0, 0, t.BOT_T)))
        for name, shp, g, col in (("bot", B["bot"], "plate", PLATE), ("body", body_at, "body", BODY), ("ctb", B["ctb"], "ct", CT), ("wb", B["wb"], "wire", WIRE)):
            sec = shp.intersect(slab)
            if sec.Volume() > 1e-4:
                meshes[f"sec_{name}_{k}"] = mesh_blob(sec, 0.03, 0.3)
                inst(f"sec_{name}_{k}", g, col, (0, 0, 0), 2, 2, k, bb=[-47, SEC, 0, 47, SEC + 1.2, 16])
        # 3단계: 아래 접점판 위에서 (짝 탭 끝)
        inst(f"bot_{k}", "plate", PLATE, (0, 0, 0), 3, 3, k, bb=flat)
        inst(f"ctb_{k}", "ct", CT, (0, 0, 0), 3, 3, k, bb=flat, dr=10, dl=400)
        # 4 ~ 6단계: 조립
        zl, zt = H["Z_LID"], H["Z_TP"]
        inst(f"bot_{k}", "plate", PLATE, (0, 0, 0), 4, 6, k, bb=flat)
        inst(f"ctb_{k}", "ct", CT, (0, 0, 0), 4, 6, k, bb=flat)
        inst(f"wb_{k}", "wire", WIRE, (0, 0, 0), 4, 6, k, bb=flat)
        inst(f"body_{k}", "body", BODY, (0, 0, t.BOT_T), 4, 6, k, bb=[-47, -34, 0, 47, 34, H["BODY_H"]])
        for i, (sx, sy) in enumerate(B["bs"]):
            inst("screw", "screw", SCREW, (sx, sy, v.BOT_HEAD7), 4, 6, k, bb=[-3, -3, 0, 3, 3, 10], dr=-20, dl=400 + 300 * i)
        inst(f"lid_{k}", "lid", LID, (0, 0, zl), 5, 6, k, bb=[-47, -34, 0, 47, 34, b.LID_CAP])
        inst(f"top_{k}", "plate", PLATE, (0, 0, zt), 5, 6, k, bb=[-47, -34, 0, 47, 34, 4])
        inst(f"ctt_{k}", "ct", CT, (0, 0, zt), 5, 6, k, bb=flat)
        inst(f"pads_{k}", "pad", PADC, (0, 0, zt), 5, 6, k, bb=flat)
        inst(f"wt_{k}", "wire", WIRE, (0, 0, zt), 5, 6, k, bb=flat)
        inst(f"wp_{k}", "padwire", PADW, (0, 0, zt), 5, 6, k, bb=flat)
        for c, (cx, cy) in s6.CELLS.items():
            if s6.UP[c]:
                inst("cell", "cell", RED, (cx, cy, B["face_bot"] + B["spl"]), 5, 6, k, bb=[-10, -10, 0, 10, 10, 69])
            else:
                inst("cell", "cell", BLUE, (cx, cy, B["face_bot"] + v.BTN_UP + v.CELL_L7), 5, 6, k, rx=180, bb=[-10, -10, -69, 10, 10, 0])
        for i, (sx, sy) in enumerate(B["ts"]):
            inst("screw", "screw", SCREW, (sx, sy, H["TOTAL"] - t.TOP_CSK_SINK5 - 0.45), 5, 6, k, rx=180, bb=[-3, -3, -10, 3, 3, 0], dr=20, dl=400 + 250 * i)

        gl, gw, gd = o["well"]
        tg = tab_gaps(B)
        tag(k, 1, (-30, -DY - 38, 8), "아래 접점판 (짝 1–2 · 3–4 · 5–6)", 200)
        tag(k, 1, (-30, DY + 38, 8), "위 접점판 (뒤집어 놓음, 짝 2–3 · 4–5 + 측정 패드)", 200)
        tag(k, 1, (-25.5, -DY - 13 + 9, 9), (f"칸 {x.SEAT8[1]} · 돌기 없음 · 접점 {b.CT_W}" if k == "s3" else f"돌기 사이 {v.SEAT7[1] - 2 * v.RIB_IN:g} · 접점 {b.CT_W} → 빡빡함"), 2300)
        tag(k, 1, (-13, -DY - 13 - 6, 9), f"납땜 자리 {gl:g} × {gw:g} · 칸 바닥에서 {gd:g} 더", 2700)
        tag(k, 1, (-19.5, DY + 24.5 + 4, 9), ("패드 선 홈 깊이 3.1 (납 자리)" if k == "s3" else "패드 선 홈 깊이 2.5"), 3000)
        tag(k, 2, (-30, SEC, 1.6), "아래 접점판", 200)
        tag(k, 2, (-13, SEC, 11.0), "본체", 200)
        tag(k, 2, (-28, SEC, t.BOT_T - o["depth"] - 1.3), f"칸 깊이 {o['depth']} · 접점 {b.CT_T} → 남는 {s['free']}", 600)
        tag(k, 2, (-13, SEC, t.BOT_T - o["depth"] - gd - 1.1), f"납땜 자리 (접점 뒤로 {s['well_room']})", 1000)
        tag(k, 2, (-13, SEC, t.BOT_T + 2.0), f"맞은편 홈 {s['relief']:g}" if s["relief"] else "맞은편은 평평함", 1400)
        tag(k, 2, (-36, SEC, t.BOT_T + o["ledge"] + 1.4), f"턱 {o['ledge']}", 1800)
        mids = [n.pair_mid(p, q, B["BOT"]) for p, q in s6.BOT_PAIRS]
        for (mx, my, horiz, _), g in zip(mids, tg[:3]):
            tag(k, 3, (mx + (0 if horiz else 9), my + (7 if horiz else 0), 7), f"탭 끝 {g:g}" + (" → 밀리면 겹침" if g < 0.3 else ""), 900)
        tag(k, 4, (0, 0, -9), f"아래 나사 {len(B['bs'])}곳" + (" (모서리 4 + 셀 사이 2)" if k == "s3" else " (대각 2)"), 600)
        tag(k, 5, (39.5, -26.5, H["TOTAL"] + 6), f"위 나사 {len(B['ts'])}곳 " + ("(모서리 4 + 셀 사이 2)" if k == "s3" else "(모서리 2 + 셀 사이 2)"), 600)
        tag(k, 5, (-13, -13 - 4, H["TOTAL"] + 3), "+ 측정 자리 (4셀과 같음)", 900)
        tag(k, 5, (-13, 13 + 4, H["TOTAL"] + 3), "− 측정 자리 (4셀과 같음)", 900)

    T = lambda yaw, pitch, dist, tg: {"yaw": yaw, "pitch": pitch, "dist": dist, "target": list(tg)}
    s0, s3 = built["mock"]["s"], built["s3"]["s"]
    g0, g3 = tab_gaps(built["mock"]), tab_gaps(built["s3"])
    steps = [
        dict(t="① 단자 칸 · 납땜 자리", ms=4200, cam=T(-90, 55, 270, (0, 0, 2)), kf={},
             d=["두 접점판을 칸이 위로 오게 앞뒤로 놓은 모습입니다(앞 = 아래 접점판, 뒤 = 위 접점판). 접점 → 짝을 잇는 선 → 측정 패드 선 순서로 내려옵니다."],
             dv={"mock": [f"칸 {v.SEAT7[0]} × {v.SEAT7[1]}에 돌기 4개 → 돌기 사이 {v.SEAT7[1] - 2 * v.RIB_IN:g}, 접점 폭 {b.CT_W}. 4셀 2번째 출력에서 빡빡했던 그 칸입니다.",
                          f"CAD로 접점이 판에 파고드는 부피: 아래 판 {chk['mock']['ct_bot']} mm³ · 위 판 {chk['mock']['ct_top']} mm³."],
                 "s3": [f"칸 {x.SEAT8[0]} × {x.SEAT8[1]}, 돌기 없음, 탭 자리 {x.TABW8}. 4셀 시안 3과 똑같은 칸입니다.",
                        f"짝 가운데 납땜 자리 {gl:g} × {gw:g} · 칸 바닥에서 {gd:g} 더 (5곳).",
                        f"측정 패드 선(셀 1 · 6 위 접점 ↔ 패드)도 납땜 두 곳이라 같은 원칙으로 홈을 3.1까지 팠습니다(패드 뒤 1.6, 셀 접점 뒤 2.3). 겉면에 남는 살 {s3['padwire_skin']}.",
                        f"CAD로 파고드는 부피: 아래 판 {chk['s3']['ct_bot']} · 위 판 {chk['s3']['ct_top']} · 패드 {chk['s3']['pad_top']} mm³."]}),
        dict(t="② 칸 묻기 · 납땜 자리 — 옆에서 자른 모습", ms=3600, cam=T(-90, 0, 48, (-18, SEC, 5.6)), kf={},
             d=["아래 접점판과 본체 아랫부분을 짝 1–2 가운데 줄에서 잘라 본 모습입니다(왼쪽 = 셀 1 접점, 가운데 = 납땜 자리). 다른 짝과 위 접점판도 같습니다."],
             dv={"mock": [f"칸 깊이 {s0['depth']} − 접점 {b.CT_T} = 남는 자리 {s0['free']}. 납 자리는 {v.GROOVE7[0]:g} × {v.GROOVE7[1]:g} · {v.GROOVE7[2]:g}, 맞은편은 평평합니다."],
                 "s3": [f"칸 깊이 {s3['depth']} → 남는 자리 {s3['free']}, 납 자리 접점 뒤로 {s3['well_room']}, 맞은편(본체 밑면) 홈 {s3['relief']:g}.",
                        f"본체 높이는 그대로라 스프링 눌림 {s0['press']} → {s3['press']}, 턱 {s0['ledge']} → {s3['ledge']}(+ 꼭지 여유 {s3['nub']} 유지). 4셀 시안 3과 같습니다."]}),
        dict(t="③ 짝 접점 탭 끝", ms=3000, cam=T(-90, 84, 150, (0, 0, 5.6)), kf={},
             d=["아래 접점판을 위에서 본 모습입니다. 짝 1–2 · 5–6(왼쪽 가로) · 3–4(오른쪽 세로)의 탭 끝이 가운데에서 마주 봅니다."],
             dv={"mock": [f"탭 끝 사이 {g0[0]:g} — 4셀 2번째 출력처럼 딱 맞닿아서 접점이 칸 안에서 조금만 밀려도 겹칩니다."],
                 "s3": [f"탭 끝 사이 {g3[0]:g}(짝 5곳 모두). 두 접점이 칸 안에서 끝까지 밀리고 실물이 도면 길이여도 0 — 4셀 시안 3과 같습니다."]}),
        dict(t="④ 아래 접점판 나사", ms=3600, cam=T(-50, -38, 330, (0, 0, 22)), kf={},
             d=["팩을 밑에서 올려다본 모습입니다."],
             dv={"mock": ["대각 두 곳만 조였습니다. 판이 92로 길어서 가운데가 뜨기 쉽습니다."],
                 "s3": ["모서리 네 곳 + 셀 넷 사이 가운데 두 곳 = 6곳. 4셀은 모서리 4곳인데, 6셀은 판이 92로 길어 가운데 두 곳을 더했습니다(제 판단).",
                        f"핀은 변 가운데 ({n.BOT_PINS[0][0]:g}, 0) · ({n.BOT_PINS[1][0]:g}, 0) — 일부러 비대칭이라 거꾸로 안 끼워집니다. 밑구멍 입구에 Ø3.4 × 0.6 자리."]}),
        dict(t="⑤ 위 접점판 나사 · 측정 자리", ms=3600, cam=T(-50, 38, 330, (0, 0, 66)), kf={},
             d=["위에서 본 모습입니다. 측정 구멍 두 개는 4셀과 같은 자리 · 간격 26입니다(브래킷 · 스토퍼 그대로)."],
             dv={"mock": ["모서리 2 + 셀 사이 2 = 4곳."],
                 "s3": ["모서리 4 + 셀 사이 2 = 6곳.", f"측정 패드까지 깊이 {s3['pad_depth_from_top']}(4셀 측정 자리는 {round(b.TOP_T - s3['depth'], 2)}) — 목업과 같습니다."]}),
        dict(t="전체", ms=2600, cam=T(-55, 20, 360, (0, 0, 44)), kf={},
             d=["'투시'를 누르면 안쪽이 보입니다. 크기 92 × 66 · 높이 86.81은 목업과 같습니다."], dv={"mock": [], "s3": []}),
    ]

    def gc_time(key):
        r = GC.get(key)
        if not r:
            return "슬라이싱 전"
        hh, mm = [int(q) for q in r["time"].strip("[]").split(":")[:2]]
        return f"{hh}시간 {mm}분 · {r['mass'].strip('[]')} g"

    def rowvals(k):
        B = built[k]
        s = B["s"]
        tg = tab_gaps(B)
        return {"단자 칸": (f"{x.SEAT8[0]} × {x.SEAT8[1]}, 돌기 없음" if k == "s3" else f"{v.SEAT7[0]} × {v.SEAT7[1]} + 돌기 (사이 {v.SEAT7[1] - 2 * v.RIB_IN:g})"),
                "칸 깊이 · 남는 자리": f"{s['depth']} · {s['free']}",
                "납 자리 · 접점 뒤로": f"{s['well'][0]:g} × {s['well'][1]:g} · {s['well_room']}",
                "맞은편 홈": f"{s['relief']:g}" if s["relief"] else "없음",
                "짝 탭 끝 사이": f"{min(tg):g}",
                "아래 나사": f"{len(B['bs'])}곳",
                "위 나사": f"{len(B['ts'])}곳",
                "턱 두께": f"{s['ledge']:g}",
                "스프링 눌림 (계산)": f"{s['press']}",
                "패드 선 홈 깊이": ("3.1" if k == "s3" else "2.5"),
                "크기 · 높이": f"{s6.BX:g} × {s6.BY:g} · {s['total']}",
                "출력 (4개 한 번에)": gc_time("ALL4") if k == "s3" else "출력 파일 없음"}

    rowv = {k: rowvals(k) for k in KEYS}
    desc = {"mock": ["12-11 오전에 만든 6셀 가상 설계입니다(4셀 v7 자석 겹침과 같은 칸 · 나사). 출력 파일은 없었습니다."],
            "s3": ["4셀 시안 3(오늘 출력 시작)에서 바뀐 것을 모두 옮긴 출력용입니다. 배치 · 직렬 · 측정 패드 · 자석 6곳 · 가이드는 목업 그대로입니다."]}
    vi = {k: {"t": LABEL[k], "d": desc[k], "rows": [[a, c, bool(k != "mock" and c != rowv["mock"][a])] for a, c in rowv[k].items()]} for k in KEYS}

    rows = [["바뀐 것", "목업 (v7 기반)", "출력용 (시안 3 반영)", "어디서 왔나"],
            ["단자 칸", "12.3 × 11.5 + 돌기", "12.6 × 11.8, 돌기 없음", "4셀 시안 3"],
            ["칸 깊이 · 납 자리", f"0.6 · {v.GROOVE7[0]:g} × {v.GROOVE7[1]:g} × {v.GROOVE7[2]:g}", f"0.8 · {gl:g} × {gw:g} × {gd:g}", "4셀 시안 3"],
            ["맞은편 홈 (본체 밑 · 뚜껑 위)", "없음", "짝 5곳 + 셀 1 · 6 탭 아래 2곳, 깊이 0.6", "4셀 시안 3 + 6셀 패드 선"],
            ["짝 탭 끝 사이", f"{g0[0]:g}", f"{g3[0]:g}", "4셀 시안 3 (팀 의견)"],
            ["아래 나사", "대각 2", "모서리 4 + 셀 사이 2", "4셀 시안 3 + 6셀 판 길이 (제 판단)"],
            ["위 나사", "모서리 2 + 셀 사이 2", "모서리 4 + 셀 사이 2", "4셀 시안 3"],
            ["아래 핀", "(−39, 26) · (39, −19)", f"({n.BOT_PINS[0][0]:g}, 0) · ({n.BOT_PINS[1][0]:g}, 0)", "4셀 시안 3 (변 가운데)"],
            ["턱 · 스프링 눌림", f"{s0['ledge']} · {s0['press']}", f"{s3['ledge']} · {s3['press']}", "4셀 시안 3"],
            ["나사 밑구멍 입구 자리", "없음", "Ø3.4 × 0.6", "4셀 시안 3 (제안)"],
            ["패드 선 홈", "2.5", "3.1 (+ 뚜껑 홈)", "6셀만"],
            ["필요한 나사 3 × 10", "4 + 2 + 12 = 18", f"{len(n.TOP_SCREWS)} + {len(n.BOT_SCREWS)} + 12 = {len(n.TOP_SCREWS) + len(n.BOT_SCREWS) + 12}", "자석 6곳 × 2"]]

    sim = {"ct": b.CT_T, "press0": s0["press"],
           "v": {k: {"depth": built[k]["s"]["depth"], "well": built[k]["o"]["well"][2], "wl": built[k]["o"]["well"][0], "relief": built[k]["s"]["relief"],
                     "rl": (built[k]["o"]["relief"] or (0, 0, 0))[0], "press": built[k]["s"]["press"], "ribs": k == "mock"} for k in KEYS},
           "preset": [["4셀 사진 위쪽 틈 0.4쯤이 나오는 한 예", 1.2, 0.3, 0], ["4셀 사진 아래쪽 틈 0.8쯤이 나오는 한 예", 1.5, 0.4, 0],
                      ["접점만 0.25 뜬 경우", 0, 0, 0.25], ["납이 큰 경우", 2.2, 0.6, 0.1], ["납 없음", 0, 0, 0]],
           "note": "단순 계산입니다: (접점이 칸 바닥에서 뜬 양 + 접점 판 0.51 + 반대쪽 납) − 칸 깊이 = 판이 뜨는 양. 4셀과 같은 칸 · 납 자리라 결과도 4셀과 같습니다. "
                   "'미리 넣기'의 숫자는 4셀 사진의 틈이 나오도록 어림으로 고른 값이고, 실제 납 두께는 아직 재지 않았습니다."}

    gcs = GC.get("_summary", [])
    checks = ([f"부품끼리 · 접점 · 선 · 셀 · 자석 겹침 0 (CAD, 나사가 밑구멍에 물리는 곳 빼고) · 직렬 1 → 6 확인"]
              + [f"출력 파일 되읽기: {q}" for q in gcs]
              + ["4셀 시안 3(오늘 출력, 내일 11시쯤 끝) 결과를 먼저 보고 뽑는 것을 권합니다. 칸 · 납 자리 · 나사가 같아서 4셀에서 문제가 나오면 6셀도 같이 고쳐야 합니다.",
                 "판 두 장(DB 파일)을 먼저 뽑아 납땜한 짝 접점 · 패드 선이 쉽게 들어가는지 · 판 윗면보다 낮게 앉는지 보기.",
                 "뽑은 뒤: 네 모서리 + 가운데 틈, 측정 패드 깊이(윗면에서 2.5)."])
    cautions = [["받침틀:", "6셀은 4셀 팔레트 흰 틀(안쪽 70)에 안 들어갑니다. 목업의 6셀 받침틀(제안)은 이번 묶음에 넣지 않았습니다."],
                ["4개 한 번에:", "92 × 66 네 개를 2 × 2로 놓으면 194로 판(200)에 너무 빠듯해서, 바람개비처럼 두 개를 90° 돌려 168 × 168에 놓았습니다."],
                ["같은 부품:", "접점(5201 · 5223) 12 + 패드 2, 자석 24장(6곳 × 2장 × 본체 · 뚜껑), 나사 3 × 10 36개."],
                ["4셀과 섞어 쓰기:", "크기가 달라 4셀 부품과는 섞이지 않습니다."],
                ["3D 그림:", "가상 모델(CAD)입니다. 꼬리표 숫자는 모델 값입니다."]]
    data = {"title": "6셀 팩 — 출력용 (시안 3 개선 반영, 2026-12-11)",
            "subtitle": "12-11 오전 6셀 목업에 4셀 시안 3(틈 줄이기)에서 바뀐 것을 옮긴 출력용입니다. 위 '보기'로 목업과 바꿔 보고, '납 두께 넣어 보기'로 판이 뜨는 양을 봅니다.",
            "unverified": "아직 뽑지 않았습니다. 4셀 시안 3 실물 결과(내일)에 따라 같이 고칠 수 있습니다.",
            "h": {"steps": "단계별로 보기", "tools": "목업에서 바뀐 것", "checks": "확인한 것 · 뽑은 뒤 볼 것", "cautions": "알아 둘 것"},
            "meshes": meshes, "instances": insts, "groups": [
                {"id": "plate", "label": "접점판 (위 · 아래)", "color": list(PLATE), "shell": True, "kind": "출력"},
                {"id": "lid", "label": "뚜껑 몸통", "color": list(LID), "shell": True, "kind": "출력"},
                {"id": "body", "label": "본체", "color": list(BODY), "shell": True, "kind": "출력"},
                {"id": "ct", "label": "접점 (스프링 · 버튼)", "color": list(CT), "shell": False, "kind": "구매"},
                {"id": "pad", "label": "측정 패드 (5223)", "color": list(PADC), "shell": False, "kind": "구매"},
                {"id": "wire", "label": "짝을 잇는 선 + 납", "color": list(WIRE), "shell": False, "kind": "납땜"},
                {"id": "padwire", "label": "패드 선 + 납", "color": list(PADW), "shell": False, "kind": "납땜"},
                {"id": "screw", "label": "나사 3 × 10", "color": list(SCREW), "shell": False, "kind": "구매"},
                {"id": "cell", "label": "셀 (빨강 = + 위)", "color": list(RED), "shell": False, "kind": "구매"}],
            "steps": steps, "tags": tags, "fg": {}, "final": 6, "done_cam": T(-55, 20, 360, (0, 0, 44)), "tools": rows,
            "variants": [[k, LABEL[k]] for k in KEYS], "v0": "s3", "vinfo": vi, "sim": sim, "checks": checks, "cautions": cautions}
    html = (HERE / "viewer_gap_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    html = html.replace("막대를 끌면 네 가지가 같이 바뀝니다.", "막대를 끌면 두 가지가 같이 바뀝니다.")
    OUT.write_text(html, encoding="utf-8")
    print(f"보기: 형상 {len(meshes)}종, 삼각형 {sum(m['n'] for m in meshes.values())}, {OUT.stat().st_size / 1e6:.2f} MB → {OUT}")


if __name__ == "__main__":
    main()
