"""받침틀 v8 + 스토퍼 막는 블록 목업 뷰어 (2026-12-16).
    python -X utf8 build_jig_v8_1216.py [출력 html]   → 기본 ../받침틀_v8_스토퍼블록_목업_1216.html
틀은 휴대폰용으로 고친 viewer_grip_template.html.
"""
import json
import sys
from pathlib import Path

import cadquery as cq

import pack_model as b
import pack_v7 as v
import build_v7mag as mg
import jig_v8_1216 as k
from build_v7 import located
from build_viewer import mesh_blob

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "받침틀_v8_스토퍼블록_목업_1216.html"
ALU, OLD, NEW, BLK = (0.60, 0.64, 0.70), (0.90, 0.89, 0.84), (0.95, 0.60, 0.20), (0.55, 0.50, 0.85)
STEEL, BELT, CYL = (0.55, 0.57, 0.60), (0.22, 0.22, 0.24), (0.70, 0.78, 0.74)


def main():
    n = k.numbers()
    v7, v8, blk = k.make_v7().val(), k.make_v8().val(), k.make_stop_block().val()
    merged = cq.Workplane("XY").add(v8).union(cq.Workplane("XY").add(blk), clean=False).val()
    rod_out, face, yc = k.make_rod(out=True)
    rod_in, _, _ = k.make_rod(out=False)
    print("블록 덩어리 수", len(blk.Solids()))
    cyl = k.make_cylinder(face, yc)
    sx = sy = b.JIG_OUTER
    # 판 밖으로 나온 곳 (v7 바깥선 − 판 바깥선), 지그 윗면보다 0.4 높여 빨갛게 보이게
    prot = b.rbox(2 * (b.JIG / 2 - k.INSET), 2 * (b.JIG / 2 - k.INSET), 8.4, b.JIG_R - k.INSET).cut(
        b.rbox(k.PLATE, k.PLATE, 12, k.PLATE_R, 0, 0, -2))
    belt = b.block(80, 300, 1.0, 0, 0, k.BELT_Z - 1.0)
    pack = [it for it in mg.kind_items(v.pack_items("v7"), "s2") if it["role"] in ("bottom", "body", "lid", "top")]

    # (키, 그룹, 형상, 색, 나타나는 단계 st, 마지막 단계 u, 떨어지는 높이 dr, 늦춤 dl, 위치)
    parts = [("plate", "pallet", k.make_plate().val(), ALU, 1, 0, 0, 0, (0, 0, 0)),
             ("belt", "belt", belt.val(), BELT, 1, 0, 0, 0, (0, 0, 0)),
             ("v7", "v7", v7, OLD, 1, 1, 0, 0, (0, 0, 0)),
             ("prot", "prot", prot.val(), (0.89, 0.29, 0.29), 1, 1, 0, 0, (0, 0, 0)),
             ("v8", "v8", v8, NEW, 2, 6, 14, 0, (0, 0, 0)),
             ("blk", "blk", blk, BLK, 3, 6, 30, 300, (0, 0, 0)),
             ("screw", "hw", k.make_screw().val(), STEEL, 3, 0, -40, 900, (sx, sy, k.BELT_Z)),
             ("nut", "hw", k.make_nut().val(), STEEL, 3, 0, 25, 1300, (sx, sy, k.STACK - k.PLATE_T + k.STOP_H - b.GUIDE_NUT_DEPTH)),
             ("rod_out", "rod", rod_out.val(), STEEL, 4, 5, 0, 0, (0, 0, 0)),
             ("rod_in", "rod", rod_in.val(), STEEL, 6, 6, 0, 0, (0, 0, 0)),
             ("cyl", "cyl", cyl.val(), CYL, 5, 6, 0, 0, (0, 0, 0)),
             ("mergedA", "A", merged, NEW, 7, 0, 14, 0, (0, 0, 0))]
    for j_, it in enumerate(pack):
        parts.append((f"pack_{it['role']}", "pack", located(it), tuple(it["color"]), 3, 3, 60, 1700 + 120 * j_, (0, 0, 0)))

    meshes, insts = {}, []
    for key, g, shp, col, st, u, dr, dl, p in parts:
        meshes[key] = mesh_blob(shp, 0.03 if g in ("v7", "v8", "blk", "A", "prot") else 0.06, 0.3)
        bb = shp.BoundingBox()
        d = {"m": key, "g": g, "p": list(p), "rx": 0, "rz": 0, "c": [round(c, 3) for c in col], "st": st,
             "bb": [round(q + o, 2) for q, o in zip((bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax), list(p) * 2)]}
        if u:
            d["u"] = u
        if dr:
            d["dr"], d["dl"] = dr, dl
        insts.append(d)
    groups = [{"id": "pallet", "label": "알루미늄 판 (실측 100 × 100 · R15)", "color": list(ALU), "shell": False, "kind": "기존"},
              {"id": "belt", "label": "벨트 (대략)", "color": list(BELT), "shell": False, "kind": "기존"},
              {"id": "v7", "label": "지금 받침틀 v7", "color": list(OLD), "shell": False, "kind": "출력"},
              {"id": "prot", "label": "v7이 판 밖으로 나온 곳", "color": [0.89, 0.29, 0.29], "shell": False, "kind": "보기"},
              {"id": "v8", "label": "고친 받침틀 v8", "color": list(NEW), "shell": False, "kind": "출력"},
              {"id": "blk", "label": "막는 블록 (B, 따로 출력)", "color": list(BLK), "shell": False, "kind": "출력"},
              {"id": "hw", "label": "M4 × 30 접시머리 · 너트", "color": list(STEEL), "shell": False, "kind": "구매"},
              {"id": "pack", "label": "4셀 팩", "color": [0.80, 0.76, 0.66], "shell": True, "kind": "출력"},
              {"id": "rod", "label": "스토퍼 봉 Ø6", "color": list(STEEL), "shell": False, "kind": "기존"},
              {"id": "cyl", "label": "실린더 CDUJB12-10D (모양 대략)", "color": list(CYL), "shell": True, "kind": "기존"},
              {"id": "A", "label": "A: 받침틀 + 블록 한 몸", "color": list(NEW), "shell": False, "kind": "보기"}]

    T = lambda yaw, pitch, dist, tg: {"yaw": yaw, "pitch": pitch, "dist": dist, "target": list(tg)}
    corner = T(0, 89, 50, (42, 39, 4))
    side = T(90, 2, 95, (40, 44, 12))
    top = T(0, 89, 95, (48, 46, 10))
    over_out, gap_in = n["over_out"], n["gap_in"]
    steps = [
        dict(t="지금 받침틀(v7)이 판과 안 맞는 곳", ms=3000, cam=corner,
             d=["판을 98 · 모서리 R8로 잡아 만들었습니다. 실측은 100 × 100 · 모서리 R14.5 ~ 15입니다.",
                "그래서 모서리는 판보다 덜 둥글어 대각으로 약 1 mm 밖으로 나오고, 옆은 1.3 mm 안쪽에서 끝납니다."]),
        dict(t="고친 받침틀 v8 — 판 100 · R15 기준", ms=3000, cam=corner,
             d=[f"바깥은 판 가장자리에서 0.3 안쪽(한 변 {n['span'][1]}), 모서리는 판과 같은 중심의 R{k.CORNER_R_V8}입니다.",
                "판 실제 R이 14.5여도 15여도 어디서나 0.3 ~ 0.5 안쪽에 들어옵니다.",
                "팩 자리(틈 한쪽 0.5) · 높이 8 · 구멍 자리는 그대로입니다."]),
        dict(t="막는 블록 얹기 (B)", ms=3400, cam=T(135, 32, 150, (36, 36, 12)),
             d=["블록 아래 육각 돌기가 받침틀 귀의 너트 자리에 끼워져 돌지 않습니다.",
                "지금 모서리 나사를 M4 × 30 접시머리로 바꿔 판 밑에서 끼우고, 너트는 블록 위 자리에 넣어 조입니다.",
                f"스토퍼 쪽 옆면은 판 끝에서 {k.SIDE_IN} 안쪽에서 끝납니다. 봉이 들어가도 끝이 판 안쪽 약 {n['reach_in']:.0f} 남아 있어서, 끝까지 채우면 들어간 봉에도 걸립니다.",
                f"블록 안쪽은 45° 입구 위 끝보다 {-k.FUNNEL_GAP} 안으로 들어와 두께를 늘렸습니다. 이 모서리만 팩 위치 여유가 5 → 4로 줄어듭니다."]),
        dict(t="옆에서 본 높이 — 봉과 블록", ms=2600, cam=side,
             d=[f"벨트에서 봉은 약 {n['rod_z_belt'][0]:.0f} ~ {n['rod_z_belt'][1]:.0f}, 지그 윗면은 {n['jig_top_belt']}이라 봉이 {n['gap_rod_jig']} 위를 지나갑니다.",
                f"블록 높이 {k.STOP_H:.0f} → 윗면 벨트 위 {n['blk_top_belt']}, 봉 윗면보다 {n['over_rod']} 높습니다.",
                "봉이 닿는 면은 진행 방향에 직각으로 평평합니다. 둥근 면에 닿으면 봉이 옆으로 밀립니다."]),
        dict(t="위에서 본 겹침 — 봉이 나왔을 때", ms=2400, cam=top,
             d=[f"봉은 실린더 앞면에서 {k.P_EXT} 나옵니다(버니어 실측). 팔레트가 앞면에서 약 {k.GAP_G} 떨어져 지나가니(사진 8 어림) 판 안쪽 약 {n['reach_out']:.0f}까지 들어옵니다.",
                f"블록과 {over_out} 겹칩니다. 팔레트가 5 mm 멀어져도 {n['over_out_g5']} 겹칩니다.",
                "봉이 닿는 앞면은 평평하고, 판의 네모 바깥선(100 × 100) 안에 있습니다."]),
        dict(t="봉이 들어갔을 때", ms=2400, cam=top,
             d=[f"행정 10만큼 물러나도 봉이 {k.P_RET} 남아 판 안쪽 약 {n['reach_in']:.0f}까지 와 있습니다.",
                f"블록을 판 끝에서 {k.SIDE_IN} 안쪽에서 끝내서 봉 끝과 {gap_in} 떨어집니다. 팔레트가 프로파일에 딱 붙어 가도 {n['gap_in_g0']} 남습니다.",
                "봉 아래와 지그 윗면 사이는 3.3이라, 들어간 봉은 귀 위를 그대로 지나갑니다."]),
        dict(t="A로 합치면 — 받침틀 + 블록 한 몸", ms=2600, cam=T(135, -10, 70, (46, 46, 9)),
             d=["모양은 B와 같고, 한 번에 뽑습니다.",
                "다만 블록 바깥 모서리 밑이 비어 있어(둥근 귀 바깥) 바로 세워 뽑으면 받침(서포트)이 필요합니다.",
                "높이가 틀리면 받침틀째 다시 뽑아야 해서, B로 높이를 맞춘 뒤 합치는 순서를 권합니다."]),
    ]
    tags = []
    tag = lambda p, t, s, t0=0: tags.append({"p": [round(q, 2) for q in p], "t": t, "k": s, "t0": t0})
    tag((46.4, 46.4, 8.5), "모서리 약 1 밖으로", 1, 300)
    tag((48.7, 30, 8.5), "옆은 판보다 1.3 안쪽", 1, 900)
    tag((45.4, 45.4, 8.5), f"판 R15에 맞춤 (R{k.CORNER_R_V8})", 2, 300)
    tag((49.7, 30, 8.5), "옆도 0.3 안쪽", 2, 900)
    tag((44, 49.7, 15), f"막는 블록 (높이 {k.STOP_H:.0f})", 3, 600)
    tag((sx, sy, k.BELT_Z - 1), "M4 × 30 접시머리 (판 밑에서)", 3, 1100)
    tag((sx, sy, 22), "너트는 블록 위로", 3, 1500)
    tag((40, yc + 8, k.ROD_ZC + 6), f"봉 벨트 위 {n['rod_z_belt'][0]:.0f} ~ {n['rod_z_belt'][1]:.0f}", 4, 300)
    tag((40, 22, 8.6), f"지그 윗면 {n['jig_top_belt']}", 4, 800)
    tag((40, 38, 21), f"블록 윗면 {n['blk_top_belt']}", 4, 1300)
    tag((41, 49.7, 21), f"겹침 {over_out}", 5, 400)
    tag((46, yc, k.ROD_ZC + 4), f"틈 {gap_in}", 6, 400)
    tag((44, 40, 21), f"판 끝에서 {k.SIDE_IN} 안쪽", 6, 1000)
    tag((48.5, 48.5, 7.5), "밑이 빈 곳 → 서포트 필요", 7, 600)

    rows = [["항목", "지금 v7", "고친 v8"],
            ["판 기준", "98 · R8 (눈대중)", "100 · R15 (실측 14.5 ~ 15)"],
            ["바깥 한 변", f"{n['span'][0]}", f"{n['span'][1]}"],
            ["모서리", "R7.7", f"R{k.CORNER_R_V8}"],
            ["판 밖으로 나온 곳", "모서리 대각 약 1", "없음 (0.3 ~ 0.5 안쪽)"],
            ["옆 가장자리까지", "1.3", "0.3"],
            ["팩 자리 · 높이 · 벽", "67.0 · 8 · 6", "그대로"],
            ["막는 블록", "—", f"높이 {k.STOP_H:.0f} · 판 끝에서 {k.SIDE_IN} 안쪽 · 약 {n['vol'][2]} cm³ · M4 × 30"]]
    data = {"title": "받침틀 v8 + 스토퍼 막는 블록 (2026-12-16, 목업)",
            "subtitle": "판 실측(100 × 100 · 모서리 R14.5 ~ 15)에 바깥선을 맞춘 받침틀과, 스토퍼 봉에 걸리게 하는 막는 블록(B). 봉 길이 실측(나옴 14.5 · 들어감 4.5)을 넣었고, 팔레트와 실린더 사이 약 2.5는 사진으로 어림했습니다. 스토퍼가 진행 방향 오른쪽인 경우로 그렸습니다 — 사진 8 실물은 왼쪽이라 블록이 거울 모양입니다(출력 STL은 실물 방향).",
            "h": {"steps": "단계별로 보기", "tools": "v7 → v8", "checks": "확인해 주실 것", "cautions": "근거 · 어림"},
            "meshes": meshes, "instances": insts, "groups": groups, "steps": steps, "tags": tags,
            "fg": {}, "final": 5, "done_cam": T(-135, 30, 260, (20, 20, 6)), "tools": rows,
            "checks": ["팔레트가 지나갈 때 판 옆 가장자리와 실린더 앞면 사이 (사진 8로는 약 2 ~ 3), 벨트 위에서 옆으로 얼마나 움직이는지",
                       "M4 × 30 접시머리 나사가 있는지 (지금 모서리 나사보다 깁니다)",
                       "라인에 스토퍼가 여러 개면 모두 같은 쪽 · 같은 높이인지 (다르면 블록 자리가 늘어납니다)"],
            "cautions": [["높이:", "벨트 기준 측정(봉 위 26 · 최대 31)과 판 + 지그 16.7(사진 7)로 잡았습니다. 판 · 지그 두께 나눔은 모르고 합만 맞췄습니다."],
                         ["봉 · 실린더:", "봉 Ø6과 실린더 몸통은 사진 비율로 그린 대략 모양입니다. 봉이 몸통 높이 가운데 있다고 보면 두 측정값이 서로 맞습니다."],
                         ["구멍 바깥 벽:", "옆쪽은 1 두꺼워지고, 대각선 쪽은 약 1.5 얇아집니다(너트 자리 바깥 약 4.4 남음). 앞서 '오히려 두꺼워진다'고 한 말은 대각선 쪽이 틀렸습니다."],
                         ["블록 출력:", "뒤집어서(너트 자리가 베드, 돌기가 위) 뽑으면 받침 없이 됩니다. 봉이 미는 힘은 팔레트 + 팩 약 0.5 kg 수준이라 작습니다."],
                         ["블록 자리:", "스토퍼 쪽을 6 물렸기 때문에 대각선 대칭이 아닙니다. 스토퍼가 반대쪽 모서리면 거울 모양으로 뽑습니다. 지금 v7 받침틀에도 너트 자리가 같아 그대로 달립니다."],
                         ["블록 위 너트 자리:", "스토퍼 쪽 옆면까지 벽 1.5, 깔때기 쪽 2.8입니다. 봉이 미는 면(진행 방향 앞면)이 아니라 힘은 거의 받지 않고, 너트가 돌지 않게만 잡아 줍니다."]],
            "unverified": "목업입니다. 출력 파일은 만들지 않았습니다. 팔레트와 실린더 사이 2.5는 사진 어림입니다."}
    html = (HERE / "viewer_grip_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    OUT.write_text(html, encoding="utf-8")
    print(n)
    print(f"목업: 형상 {len(meshes)}종, 삼각형 {sum(m['n'] for m in meshes.values())}, {len(html.encode('utf-8')) / 1e6:.2f} MB → {OUT}")


if __name__ == "__main__":
    main()
