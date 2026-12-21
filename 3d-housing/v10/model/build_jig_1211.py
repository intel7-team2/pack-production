"""받침틀 v7 목업 뷰어 (2026-12-11): 처음 받침틀 ↔ v7 비교, 팩 넣기, 단면.
    python build_jig_1211.py [출력 html]   → 기본 ../받침틀_v7_목업_1211.html
"""
import json
import sys
from pathlib import Path

import cadquery as cq

import pack_model as b
import pack_v7 as v
import build_v7mag as mg
import jig_v7 as j
from build_v7 import located
from build_viewer import mesh_blob

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "받침틀_v7_목업_1211.html"
ALU, OLD, NEW = (0.78, 0.80, 0.83), (0.86, 0.85, 0.80), (0.95, 0.60, 0.20)


def main():
    pack = [it for it in mg.kind_items(v.pack_items("v7"), "s2") if it["role"] in ("bottom", "body", "lid", "top")]
    slab = cq.Workplane("XY").box(200, 2, 300, centered=(True, False, True)).val()   # 0 ≤ y ≤ 2 만 남겨 얇은 단면
    parts = [("pallet", "pallet", b.make_jig().val(), ALU, 1, 4, 0, 0),
             ("old", "old", b.make_guide().val(), OLD, 1, 1, 0, 0),
             ("new", "new", j.make_guide_v7().val(), NEW, 2, 4, 14, 0)]
    for k, it in enumerate(pack):
        parts.append((f"pack_{it['role']}", "pack", located(it), tuple(it["color"]), 4, 4, 70, 120 * k))
    for key, g, shp, col, st, u, dr, dl in list(parts):
        if g in ("pallet", "new", "pack"):
            parts.append((key + "_sec", "sec" if g != "pack" else "pack", shp.intersect(slab), col, 5, 0, 0, 0))

    meshes, insts = {}, []
    for key, g, shp, col, st, u, dr, dl in parts:
        meshes[key] = mesh_blob(shp, 0.03 if g in ("new", "old", "sec") else 0.06, 0.3)
        bb = shp.BoundingBox()
        d = {"m": key, "g": g, "p": [0, 0, 0], "rx": 0, "rz": 0, "c": [round(c, 3) for c in col], "st": st,
             "bb": [round(q, 2) for q in (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)]}
        if u:
            d["u"] = u
        if dr:
            d["dr"], d["dl"] = dr, dl
        insts.append(d)
    groups = [{"id": "pallet", "label": "팔레트 (알루미늄, 기존)", "color": list(ALU), "shell": False, "kind": "기존"},
              {"id": "old", "label": "처음 받침틀 (지금 쓰는 것)", "color": list(OLD), "shell": False, "kind": "출력"},
              {"id": "new", "label": "받침틀 v7 (이번 안)", "color": list(NEW), "shell": False, "kind": "출력"},
              {"id": "pack", "label": "4셀 팩 v7", "color": [0.80, 0.76, 0.66], "shell": True, "kind": "출력"},
              {"id": "sec", "label": "단면 (팔레트 · 받침틀)", "color": list(NEW), "shell": False, "kind": "보기"}]

    n = j.numbers()
    T = lambda yaw, pitch, dist, tg: {"yaw": yaw, "pitch": pitch, "dist": dist, "target": list(tg)}
    KF = {"pair": [[0, 0, 0]], "lid": [[0, 0, 0]]}
    near = T(-45, 48, 125, (-36, -36, 2))
    steps = [
        dict(t="지금 받침틀 (처음 드린 모양)", ms=3000, cam=near, kf=KF,
             d=[f"귀 바깥 모서리가 R4라 팔레트 모서리(R8쯤)와 모양이 다르고, 팔레트 가장자리에서 {n['edge_gap'][0]} 안쪽에서 끝납니다.",
                "귀와 벽이 만나는 곳이 직각입니다. 힘이 몰리는 자리라 깨질 수 있습니다.",
                f"팩과의 틈이 한쪽 {n['gap'][0]}입니다. 써 보니 넣고 뺄 때 걸리지 않습니다."]),
        dict(t="받침틀 v7 — 바꾼 두 곳", ms=3400, cam=near, kf=KF,
             d=[f"③ 귀 바깥을 팔레트 바깥선에 맞췄습니다: 가장자리에서 {j.INSET} 안쪽, 모서리는 팔레트 곡선과 같은 중심(R{j.CORNER_R}).",
                f"② 귀와 벽이 만나는 안쪽 직각을 R{j.JOIN_R:.0f}로 둥글게 붙였습니다.",
                f"틈은 처음과 같은 한쪽 {n['gap'][1]}입니다(팩 자리 {n['in'][1]}). 한때 0.6으로 넓혔다가 처음 받침틀이 안 걸려서 되돌렸습니다(12-11 밤)."]),
        dict(t="45° 입구 다듬기 — 안 걸리게", ms=3000, cam=T(-45, 40, 115, (28, 28, 3)), kf=KF,
             d=[f"처음 입구는 네모 깔때기라 모서리에 골이 지고, 둥근 팩 자리와 만나는 곳에 대각선으로 {n['ledge'][0]} mm 작은 턱이 생겼습니다. 기울어 들어온 팩 모서리가 여기 걸릴 수 있습니다.",
                "이번 입구는 팩 자리 둥근 모서리를 그대로 키운 둥근 깔때기입니다. 골과 턱이 없습니다.",
                f"곧은 벽에서 45°로 꺾이는 곳을 R{j.LEAD_FILLET:.0f}로 둥글게 이었습니다. 곧은 벽은 {n['straight'][0]:.0f} → {n['straight'][1]} mm(팩 밑판을 잡기엔 충분)."]),
        dict(t="팩 넣기", ms=3200, cam=T(-45, 26, 330, (0, 0, 30)), kf=KF,
             d=[f"팩 66 × 66이 {n['in'][1]} × {n['in'][1]} 자리에 앉습니다. 네 면 모두 {n['gap'][1]}씩 남습니다.",
                "위쪽 45° 입구(높이 5)는 그대로라 대충 내려놓아도 자리로 미끄러져 들어갑니다."]),
        dict(t="단면 — 틈과 45° 입구", ms=2500, cam=T(0, 4, 70, (-36, 0, 4)), kf=KF,
             d=[f"가운데를 2 mm 두께로 얇게 잘라 앞에서 본 모습입니다. 받침틀 벽(주황)과 팩 사이가 {n['gap'][1]}입니다.",
                f"아래 {n['straight'][1]} mm는 곧은 벽, R{j.LEAD_FILLET:.0f}로 꺾여 45°로 벌어집니다. 맨 위 테두리 두께 {n['rim'][1]}는 처음과 같습니다."]),
    ]
    tags = []
    tag = lambda p, t, k, t0=0: tags.append({"p": [round(q, 2) for q in p], "t": t, "k": k, "t0": t0})
    tag((-47, -47, 11), "귀 모서리 R4", 1, 300)
    tag((-30, -42, 11), "귀 ↔ 벽 직각", 1, 900)
    tag((-14, -33.5, 11), f"틈 한쪽 {n['gap'][0]}", 1, 1500)
    tag((-47, -47, 11), f"팔레트 곡선에 맞춤 R{j.CORNER_R}", 2, 300)
    tag((-30, -42, 11), f"이음 R{j.JOIN_R:.0f}", 2, 900)
    tag((-14, -33.5, 11), f"틈 한쪽 {n['gap'][1]} (처음과 같음)", 2, 1500)
    tag((36.6, 36.6, 7), "모서리도 둥근 깔때기", 3, 300)
    tag((33.8, 8, 3.2), f"꺾이는 곳 R{j.LEAD_FILLET:.0f}", 3, 1000)
    tag((-37, -37, 7.5), f"입구 모서리 각짐 · 턱 {n['ledge'][0]}", 1, 2100)
    tag((0, -40, 96), f"팩 66 → 자리 {n['in'][1]}", 4, 1500)
    tag((-33.3, 1, 12.5), f"틈 한쪽 {n['gap'][1]} ↓", 5, 300)
    tag((-45, 1, 6.5), "45° 입구", 5, 800)
    tag((-45, 1, 1.2), f"곧은 벽 {n['straight'][1]}", 5, 800)
    tag((-44, 1, 3.4), f"R{j.LEAD_FILLET:.0f}", 5, 1200)

    rows = [["항목", "처음", "v7"],
            ["팩과의 틈 (한쪽)", f"{n['gap'][0]}", f"{n['gap'][1]}"],
            ["팩 자리 한 변", f"{n['in'][0]}", f"{n['in'][1]}"],
            ["팩 자리 모서리", f"R{n['in_r'][0]}", f"R{n['in_r'][1]}"],
            ["바깥 한 변 (귀 포함)", f"{n['span'][0]}", f"{n['span'][1]}"],
            ["팔레트 가장자리까지", f"{n['edge_gap'][0]}", f"{n['edge_gap'][1]}"],
            ["귀 바깥 모서리", "R4", f"R{j.CORNER_R} (팔레트와 같은 중심)"],
            ["귀 ↔ 벽 이음", "직각", f"R{j.JOIN_R:.0f}"],
            ["입구 모양", "네모 깔때기 (모서리 골 · 턱)", "둥근 깔때기"],
            ["곧은 벽 → 45° 꺾이는 곳", "각짐", f"R{j.LEAD_FILLET:.0f}"],
            ["곧은 벽 높이", f"{n['straight'][0]:.0f}", f"{n['straight'][1]}"],
            ["높이 · 벽 · 45° 경사", "8 · 6 · 45°", "그대로"],
            ["부피 (cm³)", f"{n['vol'][0]}", f"{n['vol'][1]}"]]
    data = {"title": "받침틀 v7 (2026-12-11)",
            "subtitle": "처음 드린 받침틀에서 말씀하신 곳만 바꿨습니다: ③ 귀 바깥을 팔레트 곡선에, ② 귀와 벽 이음을 둥글게, 45° 입구를 안 걸리게 둥글게. 틈은 처음과 같은 한쪽 0.4(12-11 밤). 출력 파일은 팩하우징\\PRINT_jig_v7_1211 (3DWOX 1 · 3시간 15분 · 20.1 g).",
            "h": {"steps": "바꾼 곳 보기", "tools": "처음 → v7", "checks": "확인해 주실 것", "cautions": "그대로 둔 것"},
            "meshes": meshes, "instances": insts, "groups": groups, "steps": steps, "tags": tags,
            "fg": {"pair": [0, 0, 0], "lid": [0, 0, 0]}, "final": 4, "done_cam": T(-45, 32, 300, (0, 0, 20)),
            "tools": rows,
            "checks": [f"팔레트 모서리 반지름은 사진으로 본 8쯤으로 잡았습니다. 실제가 10이면 귀 모서리가 약 0.5 mm 밖으로 나옵니다. 재 주시면 맞춥니다.",
                       f"틈 한쪽 {n['gap'][1]}은 처음 받침틀에서 안 걸리는 것을 확인하셨습니다(12-11 밤). v7에서 바뀐 입구(둥근 깔때기)로도 같은지 한 번 넣어 봐 주세요."],
            "cautions": [["높이 8 · 벽 6 · 45° 입구 5:", "처음과 같습니다."],
                         ["M4 구멍 · 윗면 너트 자리:", "처음과 같은 자리(가운데에서 ±39.5)입니다."],
                         ["안쪽 구멍(부싱):", "쓰지 않으니 덮은 그대로 둡니다."],
                         ["팩 자리 모서리:", "팩 모양(R5)에 틈만 더했습니다."],
                         ["출력 설정:", "벽 1.6 · 채움 25% (처음 받침틀 1.2 · 10%보다 튼튼하게), 라프트 틈 0.30 · 바닥 줄 간격 3.0은 같음."]],
            "unverified": "출력 파일(STL · 3DWOX 1 G-code)을 만들었습니다. 실물로 뽑아 팔레트 · 팩에 맞춰 본 결과는 아직 없습니다."}
    html = (HERE / "viewer_jig_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    OUT.write_text(html, encoding="utf-8")
    print(n)
    print(f"받침틀 목업: 형상 {len(meshes)}종, 삼각형 {sum(m['n'] for m in meshes.values())}, {len(html.encode('utf-8')) / 1e6:.2f} MB → {OUT}")


if __name__ == "__main__":
    main()
