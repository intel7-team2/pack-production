"""2번째로 뽑은 판(v7 자석 겹침) ↔ 새 출력 파일(시안 3) 비교 시뮬레이터 (2026-12-11).
    python build_cmp_1211.py [출력 html]   → 기본 ../팩_2번째출력_시안3_비교_1211.html
3D 단계 보기(가상 모델, build_gap_1211 과 같은 형상) + 요청한 것 해결 확인표 + 두 판의 실제 G-code 출력 선 그림(out_cmp_gc_1211.json,
팩하우징/gcode_분석도구/cmp_v7_s3.py 가 만든다) + 납 두께 단면 계산.
"""
import json
import sys
from pathlib import Path

import cadquery as cq

import pack_model as b
import pack_top as t
import pack_v7 as v
import pack_v8 as x
import build_gap_1211 as G
from build_viewer import mesh_blob

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "팩_2번째출력_시안3_비교_1211.html"
KEYS = ["now", "S3"]
LABEL = {"now": "2번째 출력 (v7)", "S3": "새 출력 (시안 3)"}
PLATE, LID, BODY, CT, WIRE, SCREW, RED, BLUE = G.PLATE, G.LID, G.BODY, G.CT, G.WIRE, G.SCREW, G.RED, G.BLUE
DX, SEC_Y, PHOTO = G.DX, G.SEC_Y, G.PHOTO
GC = json.loads((HERE / "out_cmp_gc_1211.json").read_text(encoding="utf-8"))
TAB_END = b.CT_TOTAL - b.CT_H / 2


def main():
    built = {k: G.build(k) for k in KEYS}
    chk = {k: G.checks_of(built[k]) for k in KEYS}
    S = {k: built[k]["s"] for k in KEYS}
    M = {k: GC[k]["m"] for k in KEYS}
    for k in KEYS:
        print(k, "간섭", chk[k])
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
        o, H, s, m = B["o"], B["H"], S[k], M[k]
        for name, tol in (("bot", 0.04), ("top", 0.04), ("body", 0.08), ("lid", 0.08), ("ctb", 0.05), ("ctt", 0.05), ("wb", 0.05), ("wt", 0.05)):
            meshes[f"{name}_{k}"] = mesh_blob(B[name], tol, 0.4)
        flat = [-33, -33, 0, 33, 33, 6]
        # 1단계: 두 판을 칸이 위로 오게 나란히
        inst(f"bot_{k}", "plate", PLATE, (-DX, 0, 0), 1, 1, k, bb=flat)
        inst(f"ctb_{k}", "ct", CT, (-DX, 0, 0), 1, 1, k, bb=flat, dr=16, dl=500)
        inst(f"wb_{k}", "wire", WIRE, (-DX, 0, 0), 1, 1, k, bb=flat, dr=16, dl=1500)
        inst(f"top_{k}", "plate", PLATE, (DX, 0, b.TOP_T), 1, 1, k, rx=180, bb=flat)
        inst(f"ctt_{k}", "ct", CT, (DX, 0, b.TOP_T), 1, 1, k, rx=180, bb=flat, dr=16, dl=900)
        inst(f"wt_{k}", "wire", WIRE, (DX, 0, b.TOP_T), 1, 1, k, rx=180, bb=flat, dr=16, dl=1900)
        # 2단계: 납땜 자리 단면
        body_at = B["body"].moved(cq.Location(cq.Vector(0, 0, t.BOT_T)))
        for name, shp, g, col in (("bot", B["bot"], "plate", PLATE), ("body", body_at, "body", BODY), ("ctb", B["ctb"], "ct", CT), ("wb", B["wb"], "wire", WIRE)):
            sec = shp.intersect(slab)
            if sec.Volume() > 1e-4:
                meshes[f"sec_{name}_{k}"] = mesh_blob(sec, 0.03, 0.3)
                inst(f"sec_{name}_{k}", g, col, (0, 0, 0), 2, 2, k, bb=[-33, 13, 0, 33, 14.2, 16])
        # 3단계: 짝 탭 끝 (아래 접점판 위에서)
        inst(f"bot_{k}", "plate", PLATE, (0, 0, 0), 3, 3, k, bb=flat)
        inst(f"ctb_{k}", "ct", CT, (0, 0, 0), 3, 3, k, bb=flat, dr=10, dl=400)
        # 4 ~ 6단계: 조립한 모습
        zl, zt = H["Z_LID"], H["Z_TP"]
        inst(f"bot_{k}", "plate", PLATE, (0, 0, 0), 4, 6, k, bb=flat)
        inst(f"ctb_{k}", "ct", CT, (0, 0, 0), 4, 6, k, bb=flat)
        inst(f"wb_{k}", "wire", WIRE, (0, 0, 0), 4, 6, k, bb=flat)
        inst(f"body_{k}", "body", BODY, (0, 0, t.BOT_T), 4, 6, k, bb=[-33, -33, 0, 33, 33, H["BODY_H"]])
        for n, (sx, sy) in enumerate(B["bs"]):
            inst("screw", "screw", SCREW, (sx, sy, v.BOT_HEAD7), 4, 6, k, bb=[-3, -3, 0, 3, 3, 10], dr=-20, dl=400 + 350 * n)
        inst(f"lid_{k}", "lid", LID, (0, 0, zl), 5, 6, k, bb=[-33, -33, 0, 33, 33, b.LID_CAP])
        inst(f"top_{k}", "plate", PLATE, (0, 0, zt), 5, 6, k, bb=[-33, -33, 0, 33, 33, 4])
        inst(f"ctt_{k}", "ct", CT, (0, 0, zt), 5, 6, k, bb=flat)
        inst(f"wt_{k}", "wire", WIRE, (0, 0, zt), 5, 6, k, bb=flat)
        for sl, (cx, cy) in b.SLOTS.items():
            if v.UP7[sl]:
                inst("cell", "cell", RED, (cx, cy, B["face_bot"] + B["spl"]), 5, 6, k, bb=[-10, -10, 0, 10, 10, 69])
            else:
                inst("cell", "cell", BLUE, (cx, cy, B["face_bot"] + v.BTN_UP + v.CELL_L7), 5, 6, k, rx=180, bb=[-10, -10, -69, 10, 10, 0])
        for n, (sx, sy) in enumerate(B["ts"]):
            inst("screw", "screw", SCREW, (sx, sy, H["TOTAL"] - t.TOP_CSK_SINK5 - 0.45), 5, 6, k, rx=180, bb=[-3, -3, -10, 3, 3, 0], dr=20, dl=400 + 300 * n)

        # 꼬리표 (G-code 에서 잰 값)
        gl, gw, gd = m["well_bot"]
        tag(k, 1, (-DX, -40, 8), "아래 접점판", 200)
        tag(k, 1, (DX, -40, 8), "위 접점판 (뒤집어 놓음)", 200)
        tag(k, 1, (-DX - 12.3, 13 + 10, 9), (f"돌기 사이 {m['seat_across'][0]} · 접점 {b.CT_W} → 빡빡함" if k == "now" else f"칸 {m['seat_across'][1]} · 돌기 없음 · 접점 {b.CT_W}"), 2300)
        tag(k, 1, (-DX, -13 - 7, 9), f"납땜 자리 {gl:g} × {gw:g} · 칸 바닥에서 {gd:g} 더", 2700)
        tag(k, 2, (-19, SEC_Y, 1.6), "아래 접점판", 200)
        tag(k, 2, (-1.5, SEC_Y, 11.0), "본체", 200)
        tag(k, 2, (-13, SEC_Y, t.BOT_T - o["depth"] - 1.3), f"칸 깊이 {m['depth_bot']} · 접점 {b.CT_T} → 남는 {m['free']}", 600)
        tag(k, 2, (-1, SEC_Y, t.BOT_T - o["depth"] - gd - 1.1), f"납땜 자리 (접점 뒤로 {m['well_room']})", 1000)
        tag(k, 2, (-1, SEC_Y, t.BOT_T + 2.0), f"맞은편 홈 {m['body_relief'][0]}" if m["body_relief"][0] else "맞은편은 평평함", 1400)
        tag(k, 2, (-19.5, SEC_Y, t.BOT_T + o["ledge"] + 1.4), f"턱 {m['ledge']}", 1800)
        g = m["tab_gap"][0]
        tag(k, 3, (0, 13 + 7.5, 7), f"탭 끝 사이 {g:g}" + (" → 칸 안에서 밀리면 겹침" if g < 0.3 else " (밀려도 겹치지 않음)"), 900)
        tag(k, 3, (0, -13 - 7.5, 7), f"탭 끝 사이 {m['tab_gap'][1]:g}", 1100)
        tag(k, 4, (0, 0, -9), f"아래 나사 {len(m['bot_screw_holes'])}곳" + (" (대각)" if k == "now" else " (모서리 네 곳)"), 600)
        tag(k, 5, (0, 0, H["TOTAL"] + 9), f"위 나사 {len(m['top_screw_holes'])}곳 " + ("(모서리 2 + 가운데)" if k == "now" else "(모서리 4 + 가운데)"), 600)

    T = lambda yaw, pitch, dist, tg: {"yaw": yaw, "pitch": pitch, "dist": dist, "target": list(tg)}
    m0, m3 = M["now"], M["S3"]
    s0, s3 = S["now"], S["S3"]
    steps = [
        dict(t="① 단자 칸 크기 — 빡빡했던 것", ms=4200, cam=T(-8, 52, 250, (0, 0, 2)), kf={},
             d=["두 접점판을 칸이 위로 오게 나란히 놓은 모습입니다. 접점 → 짝을 잇는 선(납땜) 순서로 내려옵니다."],
             dv={"now": [f"칸 옆벽 돌기 사이 {m0['seat_across'][0]} · 벽 사이 {m0['seat_across'][1]}인데 접점 폭은 {b.CT_W}입니다(12-10에 뽑은 G-code에서 잰 값). 접점이 돌기 위에 얹히거나 억지로 끼워집니다.",
                         f"CAD로 겹치는 부피: 판 하나에 {chk['now']['ct_bot']} mm³."],
                 "S3": [f"칸 {m3['seat_across'][1]} × {m3['seat_along'][1]}, 돌기 없음(새 G-code에서 잰 값). 접점 {b.CT_W} × {b.CT_H}에 한쪽 약 0.28, 출력해서 줄어도 약 0.18 남는 것으로 봅니다.",
                        f"CAD로 겹치는 부피: {chk['S3']['ct_bot']} mm³."]}),
        dict(t="② 칸 묻기 · 납땜 자리 — 옆에서 자른 모습", ms=3600, cam=T(0, 0, 40, (-8, SEC_Y, 5.6)), kf={},
             d=["아래 접점판과 본체 아랫부분을 짝 접점 가운데에서 잘라 본 모습입니다(왼쪽 접점과 가운데 납땜 자리). 위 접점판 쪽도 같습니다."],
             dv={"now": [f"칸 깊이 {m0['depth_bot']}에 접점 판 {b.CT_T} → 남는 자리 {m0['free']}. 접점이 이만큼만 떠도 판이 뜹니다.",
                         f"납 자리는 가운데 {m0['well_bot'][0]:g} × {m0['well_bot'][1]:g} · 칸 바닥에서 {m0['well_bot'][2]:g}, 맞은편(본체 밑면)은 평평합니다."],
                 "S3": [f"칸 깊이 {m3['depth_bot']} → 남는 자리 {m3['free']} (0.2 더 묻음).",
                        f"납 자리 {m3['well_bot'][0]:g} × {m3['well_bot'][1]:g} · 칸 바닥에서 {m3['well_bot'][2]:g}(접점 뒤로 {m3['well_room']}), 맞은편 홈 {m3['body_relief'][0]:g}.",
                        f"본체 높이는 그대로라 스프링 눌림이 {s0['press']} → {s3['press']}로 줄고, 턱을 {m0['ledge']} → {m3['ledge']}로 얇게 해서 + 꼭지 여유는 그대로 둡니다."]}),
        dict(t="③ 짝 접점 탭 끝", ms=3000, cam=T(0, 84, 78, (0, 13, 5.6)), kf={},
             d=["아래 접점판 위쪽 짝(A–B)을 위에서 본 모습입니다. 가운데에서 두 탭 끝이 마주 봅니다."],
             dv={"now": [f"짝 칸 가운데 사이 {m0['pair_centre'][0]} → 탭 끝 사이 {m0['tab_gap'][0]:g}. 설계부터 딱 맞닿아 있어서, 접점이 칸 안에서 조금만 밀려도 겹칩니다(팀에서 확인한 것)."],
                 "S3": [f"짝 칸 가운데 사이 {m3['pair_centre'][0]} → 탭 끝 사이 {m3['tab_gap'][0]:g}. 두 접점이 칸 안에서 서로 쪽으로 끝까지 밀리고 실물이 도면 길이여도 0 — 겹치지 않는 딱 그만큼입니다.",
                        "짝 3곳(아래 둘 · 위 하나) 모두 같습니다."]}),
        dict(t="④ 아래 접점판 나사", ms=3600, cam=T(-38, -38, 300, (0, 0, 22)), kf={},
             d=["팩을 밑에서 올려다본 모습입니다."],
             dv={"now": ["대각 두 곳만 조입니다. 나머지 두 모서리는 핀 하나와 빈 모서리라, 접점 · 납이 밀면 그쪽이 들립니다."],
                 "S3": ["모서리 네 곳을 조입니다. 핀 2개는 변 가운데로 옮겼습니다(비대칭이라 거꾸로 안 끼워짐).",
                        f"본체 밑구멍 입구에 Ø{m3['body_mouth'][0]:g} × 0.6 자리(제안): 나사가 밀어 올린 살이 판을 띄우지 않게."]}),
        dict(t="⑤ 위 접점판 나사", ms=3600, cam=T(-38, 36, 300, (0, 0, 66)), kf={},
             d=["위에서 본 모습입니다."],
             dv={"now": ["모서리 두 곳 + 가운데입니다."], "S3": ["모서리 네 곳 + 가운데입니다."]}),
        dict(t="전체", ms=2600, cam=T(-40, 18, 330, (0, 0, 44)), kf={},
             d=["'투시'를 누르면 안쪽이 보입니다. 겉모양 · 크기 · 높이(86.81)는 둘이 같습니다."], dv={"now": [], "S3": []}),
    ]

    def rowvals(k):
        s, m = S[k], M[k]
        return {"단자 칸 (G-code)": (f"돌기 사이 {m['seat_across'][0]} · 벽 사이 {m['seat_across'][1]}" if k == "now" else f"{m['seat_across'][1]} × {m['seat_along'][1]}, 돌기 없음"),
                "칸 깊이 · 남는 자리": f"{m['depth_bot']} · {m['free']}",
                "납 자리 · 접점 뒤로": f"{m['well_bot'][0]:g} × {m['well_bot'][1]:g} · {m['well_room']}",
                "맞은편 홈": f"{m['body_relief'][0]:g}" if m["body_relief"][0] else "없음",
                "짝 탭 끝 사이": f"{m['tab_gap'][0]:g}",
                "아래 나사": f"{len(m['bot_screw_holes'])}곳",
                "위 나사": f"{len(m['top_screw_holes'])}곳",
                "턱 두께": f"{m['ledge']:g}",
                "스프링 눌림 (계산)": f"{s['press']}",
                "팩 높이": f"{s['total']}",
                "출력 시간 · 무게 (ALL4)": "{}시간 {}분 · {} g".format(*[int(q) for q in GC[k]["time"].strip("[]").split(":")[:2]], GC[k]["mass"].strip("[]"))}

    rowv = {k: rowvals(k) for k in KEYS}
    desc = {"now": ["12-10에 '4개 한 번에' 파일로 뽑은 판입니다(12-11 사진 속 팩).",
                    f"사진에서 읽은 틈: 위 접점판 ↔ 뚜껑 약 {PHOTO['top']}, 아래 접점판 ↔ 본체 약 {PHOTO['bot']}, 뚜껑 ↔ 본체 약 {PHOTO['joint']}."],
            "S3": ["12-11에 만든 출력 파일(PRINT_s3_틈줄이기_1211)입니다. 아직 뽑지 않았습니다.",
                   "시안 3 + 짝 탭 끝 띄우기. 팩 크기 · 높이 · 자석 자리는 그대로입니다."]}
    vi = {k: {"t": LABEL[k], "d": desc[k], "rows": [[a, c, bool(k != "now" and c != rowv["now"][a])] for a, c in rowv[k].items()]} for k in KEYS}

    ok, wait = "반영됨 ✔", "뽑아서 확인"
    rows = [["말씀하신 것", "2번째 출력 (v7)", "새 출력 (시안 3)", "결과"],
            ["단자 칸이 너무 빡빡함 → 오프셋 크게", f"돌기 사이 {m0['seat_across'][0]} < 접점 {b.CT_W}", f"{m3['seat_across'][1]}, 돌기 없음 (한쪽 약 0.28)", ok],
            ["단자 칸을 살짝 묻기 (납땜하면 뜸)", f"깊이 {m0['depth_bot']} · 남는 {m0['free']}", f"깊이 {m3['depth_bot']} · 남는 {m3['free']}", ok],
            ["납이 들어갈 자리", f"{m0['well_bot'][0]:g} × {m0['well_bot'][1]:g} · 접점 뒤로 {m0['well_room']} · 맞은편 평평",
             f"{m3['well_bot'][0]:g} × {m3['well_bot'][1]:g} · 접점 뒤로 {m3['well_room']} · 맞은편 홈 {m3['body_relief'][0]:g}", ok + " (납 두께 재기 전)"],
            ["나사 위아래 2곳 → 4곳", f"아래 {len(m0['bot_screw_holes'])} · 위 {len(m0['top_screw_holes'])} (모서리 2 + 가운데)",
             f"아래 {len(m3['bot_screw_holes'])} · 위 {len(m3['top_screw_holes'])} (모서리 4 + 가운데)", ok],
            ["짝 접점 탭 끝이 겹침", f"탭 끝 사이 {m0['tab_gap'][0]:g} (밀리면 겹침)", f"탭 끝 사이 {m3['tab_gap'][0]:g}", ok],
            ["판 틈 (위 약 0.4 · 아래 약 0.8)", "사진 값", "같은 납이면 계산상 0 (납이 접점 뒤로 1.89 넘으면 뜸)", wait],
            ["뚜껑 ↔ 본체 틈 약 0.65", "사진 값", "이번 수정과 원인이 다를 수 있음", "원인 확인 필요"]]

    sim = {"ct": b.CT_T, "press0": s0["press"],
           "v": {k: {"depth": S[k]["depth"], "well": built[k]["o"]["well"][2], "wl": built[k]["o"]["well"][0], "relief": S[k]["relief"],
                     "rl": (built[k]["o"]["relief"] or (0, 0, 0))[0], "press": S[k]["press"], "ribs": k == "now"} for k in KEYS},
           "preset": [["사진 위쪽 틈 0.4쯤이 나오는 한 예", 1.2, 0.3, 0], ["사진 아래쪽 틈 0.8쯤이 나오는 한 예", 1.5, 0.4, 0],
                      ["접점만 0.25 뜬 경우", 0, 0, 0.25], ["납이 큰 경우", 2.2, 0.6, 0.1], ["납 없음", 0, 0, 0]],
           "note": "단순 계산입니다: (접점이 칸 바닥에서 뜬 양 + 접점 판 0.51 + 반대쪽 납) − 칸 깊이 = 판이 뜨는 양. 납이 납땜 자리보다 높으면 그만큼 접점이 바닥에서 뜹니다. "
                   "'미리 넣기'의 숫자는 사진의 틈이 나오도록 어림으로 고른 값이고, 실제 납 두께는 아직 재지 않았습니다."}

    gc_items = [
        dict(k="seat", t="① 단자 칸 크기", d="칸 안 높이(바닥에서 5.6 ~ 5.8)에서 프린터 노즐이 실제로 지나가는 선입니다. 주황 점선 = 접점(12.0 × 11.2 + 탭), 빨간 점 = 접점이 출력 살과 부딪히는 곳.",
             v={"now": f"벽 가운데 둥근 돌기 4개가 접점 윤곽 안으로 들어옵니다(빨간 점, 약 {m0['seat_hit_mm2']} mm²). 돌기 사이 {m0['seat_across'][0]} · 벽 사이 {m0['seat_across'][1]}.",
                "S3": f"돌기가 없고 접점 둘레에 고르게 틈이 있습니다(부딪히는 곳 {m3['seat_hit_mm2']:g}). 벽 사이 {m3['seat_across'][1]} × {m3['seat_along'][1]}."}),
        dict(k="section", t="② 칸 묻기 · 납땜 자리 (옆에서 자른 모습, 높이 3배)", d="짝 접점 줄에서 자른 단면을 층마다 G-code로 다시 그렸습니다. 점선 = 판 윗면, 회색 = 접점 두 개. 아래쪽 성긴 기둥은 채움 10%입니다.",
             v={"now": f"접점 윗면이 판 윗면에 거의 닿습니다(남는 {m0['free']}). 가운데 납 홈은 좁고 얕습니다.",
                "S3": f"접점이 {m3['free']} 아래로 들어가 있고, 가운데 납 자리가 넓고 깊습니다."}),
        dict(k="screw_b", t="③ 아래 접점판 나사 (가운데 높이 층)", d="초록 고리 = 나사가 지나가는 구멍, 빨간 점선 = 나사가 없는 모서리.",
             v={"now": "대각 두 곳뿐입니다(왼쪽 위는 핀 자리).", "S3": "모서리 네 곳 모두 구멍입니다."}),
        dict(k="screw_d", t="③ 위 접점판 나사 (출력할 때 놓이는 그대로, 겉면이 바닥)", d="큰 동그라미 둘은 측정 구멍입니다.",
             v={"now": "모서리 두 곳 + 가운데.", "S3": "모서리 네 곳 + 가운데. 오른쪽 사각형은 납땜 자리 바닥입니다."}),
        dict(k="tabs", t="④ 짝 접점 탭 끝 (아래 접점판 A–B)", d="칸 안 높이의 출력 선 위에 두 접점을 설계 자리에 놓은 그림입니다. 가운데 세로선 = 두 탭 끝이 마주 보는 곳, 빨간 점 = 출력 살과 부딪히는 곳.",
             v={"now": f"탭 끝 사이 {m0['tab_gap'][0]:g} — 딱 맞닿음. 칸 안에서 조금만 밀려도 겹칩니다.",
                "S3": f"탭 끝 사이 {m3['tab_gap'][0]:g}. 끝까지 밀려도 0 → 겹치지 않습니다."}),
    ]
    gc = {"title": "실제 출력 선 비교 — 두 판의 G-code를 같은 방법으로 잰 그림",
          "sub": f"왼쪽: 2번째로 뽑은 파일 {GC['now']['file']} · 오른쪽: 새 출력 파일 {GC['S3']['file']}. 둘 다 '4개 한 번에' 파일입니다.",
          "items": [dict(t=i["t"], d=i["d"], cards=[dict(h=LABEL[k], svg=GC[k]["svg"][i["k"]], c=i["v"][k]) for k in KEYS]) for i in gc_items]}

    data = {"title": "2번째 출력 ↔ 새 출력 (시안 3) — 말씀하신 것 해결됐나 (2026-12-11)",
            "subtitle": "2번째로 뽑은 판(v7 자석 겹침, 12-10 출력, 12-11 사진 속 팩)과 새 출력 파일(시안 3, PRINT_s3_틈줄이기_1211)을 비교합니다. 위 '보기'로 둘을 바꿔 보고, '실제 출력 선 비교'에서 두 G-code 그림을, '납 두께 넣어 보기'에서 판이 뜨는 양을 봅니다.",
            "unverified": "새 출력 파일은 아직 뽑지 않았습니다. 값은 CAD와 G-code에서 잰 것이고 실물 확인 전입니다. 납 두께는 아직 재지 않았습니다.",
            "h": {"steps": "단계별로 보기", "tools": "말씀하신 것 — 해결됐나 (G-code에서 잰 값)", "checks": "뽑은 뒤 확인할 것", "cautions": "비교 기준 · 같이 바뀌는 것"},
            "meshes": meshes, "instances": insts, "groups": [
                {"id": "plate", "label": "접점판 (위 · 아래)", "color": list(PLATE), "shell": True, "kind": "출력"},
                {"id": "lid", "label": "뚜껑 몸통", "color": list(LID), "shell": True, "kind": "출력"},
                {"id": "body", "label": "본체", "color": list(BODY), "shell": True, "kind": "출력"},
                {"id": "ct", "label": "접점 (스프링 · 버튼)", "color": list(CT), "shell": False, "kind": "구매"},
                {"id": "wire", "label": "짝을 잇는 선 + 납", "color": list(WIRE), "shell": False, "kind": "납땜"},
                {"id": "screw", "label": "나사 3 × 10", "color": list(SCREW), "shell": False, "kind": "구매"},
                {"id": "cell", "label": "셀 (빨강 = + 위)", "color": list(RED), "shell": False, "kind": "구매"}],
            "steps": steps, "tags": tags, "fg": {}, "final": 6, "done_cam": T(-40, 18, 330, (0, 0, 44)), "tools": rows,
            "variants": [[k, LABEL[k]] for k in KEYS], "v0": "S3", "vinfo": vi, "sim": sim, "gc": gc,
            "checks": ["판 두 장(DB, 5시간 31분)을 먼저 뽑아, 납땜한 짝 접점이 손으로 쉽게 들어가는지 · 판 윗면보다 낮게 앉는지 · 탭 끝이 안 닿는지.",
                       "납땜한 짝 접점의 가장 두꺼운 곳(접점 판 바닥 ~ 납 끝). 1.89(맞은편 홈까지 2.49)보다 작으면 판이 뜨지 않는 계산입니다.",
                       "조립 뒤 판의 틈을 네 모서리에서 각각(나사 4곳이 효과가 있었는지).",
                       f"뚜껑 ↔ 본체 틈(사진 약 {PHOTO['joint']})이 남으면: 맞닿는 면에 유성펜을 칠하고 닫았다 열어 먼저 닿는 곳 찾기."],
            "cautions": [["비교 기준:", "'2번째로 뽑은 버전'은 12-10에 뽑은 v7 자석 겹침(사진 속 팩)으로 봤습니다. 그 G-code(1_4개한번에)와 새 G-code를 같은 스크립트로 쟀습니다(cmp_v7_s3.py)."],
                         ["재는 법:", "압출 선 가운데에서 0.22 안을 살로 봅니다. 그래서 폭이 설계보다 0.04쯤 작게 읽힙니다(11.8 → 11.76)."],
                         ["같이 바뀌는 것:", f"스프링 눌림 {s0['press']} → {s3['press']} · 짝 접점의 버튼 가운데가 셀 축에서 0.3 → 0.65 벗어남(꼭지는 여전히 버튼 위) · 나사 13 → 17개."],
                         ["섞어 쓰기:", "나사 · 핀 자리가 바뀌어 2번째 출력 부품과 새 부품은 섞어 쓸 수 없습니다. 네 부품 모두 새로 뽑습니다."],
                         ["3D 그림:", "가상 모델(CAD)입니다. 꼬리표 숫자는 G-code에서 잰 값입니다."]]}
    html = (HERE / "viewer_gap_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    html = add_gc_overlay(html)
    OUT.write_text(html, encoding="utf-8")
    ntri = sum(mm["n"] for mm in meshes.values())
    print(f"비교 시뮬레이터: 형상 {len(meshes)}종, 삼각형 {ntri}, {OUT.stat().st_size / 1e6:.2f} MB → {OUT}")


CSS = """
#gco{position:absolute;inset:0;background:var(--bg);overflow:auto;padding:12px 14px;z-index:6}
#gco[hidden]{display:none}
#gco .hd{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap;margin-bottom:4px}
#gco .hd b{font-size:16px}
#gco .hd span{color:var(--muted);font-size:12.5px;flex:1 1 100%;order:3;overflow-wrap:anywhere}
#gco .hd b{flex:1}
#gco h3{font-size:15px;margin:16px 2px 2px}
#gco .d{font-size:12.5px;color:var(--muted);margin:0 2px 6px}
#gco .grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
#gco .card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:8px 10px}
#gco .card h4{margin:0 0 4px;font-size:13.5px}
#gco .card svg{width:100%;height:auto;display:block;border-radius:6px}
#gco .card p{font-size:13px;margin:6px 0 0}
#gco .card.new{border-color:var(--accent)}
@media (max-width:560px){#gco .grid{grid-template-columns:1fr}}
"""
JS = """
// ───────── 실제 출력 선 비교 (두 판의 G-code) ─────────
(function () { const g = D.gc, el = $("#gco");
  const hd = document.createElement("div"); hd.className = "hd"; const hb = document.createElement("b"); hb.textContent = g.title; hd.appendChild(hb);
  const hs = document.createElement("span"); hs.textContent = g.sub; hd.appendChild(hs);
  const xb = document.createElement("button"); xb.textContent = "3D로 돌아가기 ✕"; xb.addEventListener("click", () => { el.hidden = true; $("#gcb").classList.remove("on"); }); hd.appendChild(xb); el.appendChild(hd);
  g.items.forEach(it => { const h3 = document.createElement("h3"); h3.textContent = it.t; el.appendChild(h3);
    const d = document.createElement("p"); d.className = "d"; d.textContent = it.d; el.appendChild(d);
    const gr = document.createElement("div"); gr.className = "grid"; el.appendChild(gr);
    it.cards.forEach((c, i) => { const cd = document.createElement("div"); cd.className = "card" + (i ? " new" : ""); const h4 = document.createElement("h4"); h4.textContent = c.h; cd.appendChild(h4);
      const box = document.createElement("div"); box.innerHTML = c.svg; cd.appendChild(box); const p = document.createElement("p"); p.textContent = c.c; cd.appendChild(p); gr.appendChild(cd); }); });
  $("#gcb").addEventListener("click", () => { el.hidden = !el.hidden; $("#gcb").classList.toggle("on", !el.hidden); if (!el.hidden) { $("#sim").hidden = true; $("#simb").classList.remove("on"); } });
  $("#simb").addEventListener("click", () => { if (!$("#sim").hidden) { el.hidden = true; $("#gcb").classList.remove("on"); } });
})();
"""


def add_gc_overlay(html):
    rep = [("</style>", CSS + "</style>"),
           ('<div class="box"><button id="simb" class="big">납 두께 넣어 보기</button></div>',
            '<div class="box"><button id="gcb" class="big">실제 출력 선 비교</button><button id="simb" class="big">납 두께 넣어 보기</button></div>'),
           ('<div id="sim" hidden></div>', '<div id="sim" hidden></div>\n    <div id="gco" hidden></div>'),
           ("막대를 끌면 네 가지가 같이 바뀝니다.", "막대를 끌면 두 가지가 같이 바뀝니다."),
           ("syncV();\n</script>", "syncV();\n" + JS + "</script>")]
    for a, c in rep:
        assert html.count(a) == 1, a[:50]
        html = html.replace(a, c)
    return html


if __name__ == "__main__":
    main()
