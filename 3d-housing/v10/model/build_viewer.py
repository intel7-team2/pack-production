"""팩 하우징 v10 목업 뷰어 만들기. 디자인이 확정되기 전에는 뷰어(HTML) 하나만 만든다.

실행 (3d-housing/v10/model 에서, CadQuery 2.8 이 있는 파이썬):
    python build_viewer.py           # 목업 뷰어만 (간섭 · 전기 거리 검사 포함)
    python build_viewer.py --full    # 확정 뒤: 출력용 STL · STEP까지 (../out/ 아래)
결과: ../팩_어셈블리_뷰어.html
"""
import argparse
import base64
import gzip
import json
import math
from pathlib import Path

import cadquery as cq
import numpy as np

import pack_model as p

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "out"            # --full 출력용 파일
VIEWER = HERE.parent / "팩_어셈블리_뷰어.html"

# 출력 무게 · 시간 어림식 (v5 부품 3개의 슬라이싱 값에 맞춘 것). 벽 1.2 · 채움 20% 기준
RHO, K_FIT, RAFT = 1.24, 0.994, 0.119
T0, T_M, T_H = 37.9, 4.78, 0.90
WALL_CM, FILL = 0.12, 0.20


def estimate(shape):
    bb = shape.BoundingBox()
    v, s, a = shape.Volume() / 1000, shape.Area() / 100, bb.xlen * bb.ylen / 100
    shell = min(s * WALL_CM, v)
    grams = RHO * K_FIT * (shell + (v - shell) * FILL) + RAFT * a
    return grams, T0 + T_M * grams + T_H * bb.zlen


def hm(minutes):
    hh, mm = divmod(int(round(minutes)), 60)
    return f"{hh}시간 {mm:02d}분"


def located(it):
    return it["shape"].val().located(p.loc(*it["pos"], it["rx"], it["rz"]))


EXPECTED = [("body", "m3_"), ("topplate", "m3lid_")]   # 나사가 밑구멍에 물리는 부분은 겹쳐야 정상


def interference(items):
    """출력 부품 · 지그와 다른 모든 부품(전선 포함)이 겹치는 부피. (겹친 쌍 목록, 검사한 쌍 수)"""
    locs = [(it["name"], located(it), it["kind"] == "print" or it["name"] == "jig", it["sc"]) for it in items]
    hits, pairs = [], 0
    for i, (n1, s1, solid1, sc1) in enumerate(locs):
        if not solid1:
            continue
        for j, (n2, s2, solid2, sc2) in enumerate(locs):
            if j == i or (solid2 and j < i) or any(n1 == a and n2.startswith(b) for a, b in EXPECTED):
                continue
            if sc1 and sc2 and sc1 != sc2:                             # 지그 장면과 안착대 장면은 같은 자리를 쓴다
                continue
            pairs += 1
            b1, b2 = s1.BoundingBox(), s2.BoundingBox()
            if (b1.xmax < b2.xmin or b2.xmax < b1.xmin or b1.ymax < b2.ymin or b2.ymax < b1.ymin
                    or b1.zmax < b2.zmin or b2.zmax < b1.zmin):
                continue
            vol = s1.intersect(s2).Volume()
            if vol > 0.3:
                hits.append((n1, n2, vol))
    return hits, pairs


def net_clearance(items):
    """전기가 흐르는 묶음끼리, 그리고 묶음과 다른 금속 사이의 가장 가까운 거리."""
    locs = {it["name"]: located(it) for it in items}
    nets = {k: cq.Compound.makeCompound([locs[n] for n in names]) for k, names in p.NETS.items()}
    flo = {k: cq.Compound.makeCompound([s for n, s in locs.items() if any(n.startswith(pre) for pre in pres)])
           for k, pres in p.FLOATING.items()}
    rows, keys = [], list(nets)
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            rows.append((a, b, nets[a].distance(nets[b])))
        for f, comp in flo.items():
            rows.append((a, f, nets[a].distance(comp)))
    return sorted(rows, key=lambda r: r[2])


def mesh_blob(shape, tol=0.06, ang=0.35):
    verts, tris = shape.tessellate(tol, ang)
    v = np.array([(q.x, q.y, q.z) for q in verts], dtype=np.float64)
    t = np.array(tris, dtype=np.int64)
    fn = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    vn = np.zeros_like(v)
    for k in range(3):
        np.add.at(vn, t[:, k], fn)
    ln = np.linalg.norm(vn, axis=1, keepdims=True)
    vn = vn / np.where(ln == 0, 1, ln)
    pos = v[t].reshape(-1, 3).astype("<f4")
    nrm = np.round(vn[t].reshape(-1, 3) * 127).astype(np.int8)
    return {"n": int(len(t)), "b64": base64.b64encode(gzip.compress(pos.tobytes() + nrm.tobytes(), 9)).decode()}


def export_full(by):
    """확정 뒤에만 쓰는 출력용 파일."""
    OUT.mkdir(parents=True, exist_ok=True)
    def ex(wp, folder, name, print_wp=None):
        folder.mkdir(parents=True, exist_ok=True)
        cq.exporters.export(wp, str(folder / f"{name}.step"))
        cq.exporters.export(print_wp if print_wp is not None else wp, str(folder / f"{name}.stl"),
                            tolerance=0.02, angularTolerance=0.1)
    tp, lid, nest = by["topplate"]["shape"], by["lid"]["shape"], by["nest"]["shape"]
    flip = lambda wp, hgt: wp.rotate((0, 0, 0), (1, 0, 0), 180).translate((0, 0, hgt))   # 윗면이 베드에 닿게
    ex(tp, OUT / "출력부품", "01_위접점판", flip(tp, p.TOP_T))
    ex(lid, OUT / "출력부품", "02_뚜껑몸통", flip(lid, p.LID_CAP))
    ex(by["body"]["shape"], OUT / "출력부품", "03_본체")
    ex(by["deck"]["shape"], OUT / "출력부품", "04_아래접점판")
    ex(by["base"]["shape"], OUT / "출력부품", "05_바닥접시")
    ex(p.make_coupon(), OUT / "출력부품", "00_시험조각")
    ex(nest, OUT / "스테이션", "안착대", nest.translate((0, 0, -p.Z_NEST0)))
    ex(by["post_P+"]["shape"], OUT / "스테이션", "A_측정받침", by["post_P+"]["shape"].translate((0, 0, p.BAY_D)))
    for k in ("P+", "P-"):
        lb = by[f"leafblock_{k}"]["shape"]
        ex(lb, OUT / "스테이션", f"B_날개받침_{'D' if k == 'P+' else 'C'}", lb.translate((0, 0, p.BAY_D)))
    ex(by["guide"]["shape"], OUT / "지그", "지그_받침틀")
    (OUT / "조립").mkdir(exist_ok=True)
    p.assembly(True).export(str(OUT / "조립" / "전체조립_스테이션포함.step"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true", help="출력용 STL · STEP까지 만든다 (디자인 확정 뒤)")
    args = ap.parse_args()

    items = p.placements(station=True)
    by = {it["name"]: it for it in items}
    locs = {it["name"]: located(it) for it in items}

    hits, pairs = interference(items)
    nets = net_clearance(items)
    w_base = locs["w_ab"]
    w_lid = cq.Compound.makeCompound([locs[n] for n in ("w_da", "w_bc")])
    gap_body = w_base.distance(locs["deck"])
    gap_lid = min(w_lid.distance(locs["lid"]), w_lid.distance(locs["topplate"]))
    shoulder = p.FACE_TOP - (p.BUTTON_H - p.CT_T) - p.CELL_NUB_H         # + 위 셀의 어깨 높이
    gap_ledge = (p.Z_TP - p.LEDGE_T) - shoulder
    gap_fin = p.DISH_PROBE / 2 - p.TAB_BEND                             # 혀 꼭대기(탭 면) ↔ 바닥 구멍 가장자리 (가장 가까운 쪽)

    parts = [("topplate", 1), ("lid", 1), ("body", 1), ("deck", 1), ("base", 1)]
    set_g = set_m = 0.0
    for n, q in parts:
        g, m = estimate(by[n]["shape"].val())
        set_g += g * q
        set_m += m + T_M * g * (q - 1)
    # 납작한 판 3장(위 접점판 · 아래 접점판 · 바닥 접시)을 한 베드에 같이 뽑는 경우
    flat = [estimate(by[n]["shape"].val()) for n in ("topplate", "deck", "base")]
    flat_m = T0 + sum(T_M * g for g, _ in flat) + T_H * p.DISH_H
    job_m = sum(estimate(by[n]["shape"].val())[1] for n in ("lid", "body")) + flat_m

    print(f"간섭 검사: {pairs}쌍 확인 →", "겹침 없음" if not hits else hits)
    print(f"아래 전선 ↔ 아래 접점판 {gap_body:.2f} mm, 뚜껑 배선 ↔ 뚜껑 {gap_lid:.2f} mm, 셀 어깨 ↔ 뚜껑 턱 {gap_ledge:.2f} mm")
    print("전기 거리 (가까운 순):")
    for a, b, d in nets[:8]:
        print(f"  {d:6.2f} mm  {a}  ↔  {b}")
    nest_g, nest_m = estimate(by["nest"]["shape"].val())
    guide_g, guide_m = estimate(by["guide"]["shape"].val())
    lg, lm = estimate(by["leafblock_P+"]["shape"].val())
    cg, cm = estimate(by["post_P+"]["shape"].val())
    nestb_g, nestb_m = nest_g + 2 * lg, nest_m + lm + T_M * lg               # 안착대 B: 날개 받침 2개
    nest_g, nest_m = nest_g + 2 * cg, nest_m + cm + T_M * cg                # 측정 받침 2개는 한 번에 출력
    print(f"판 3장 한 번에 뽑으면 팩 한 벌 {hm(job_m)}")
    print(f"출력 어림: 팩 한 벌 {set_g:.0f} g, {hm(set_m)} / 받침틀 {guide_g:.0f} g, {hm(guide_m)} / 안착대 {nest_g:.0f} g, {hm(nest_m)}")

    wall_side = p.BODY / 2 - p.MAG_POS - (p.MAG_D + p.MAG_CLR) / 2
    wall_fun = math.hypot(p.MAG_POS - p.h, p.MAG_POS - p.h) - p.HOLE_D / 2 - p.FUN_R - (p.MAG_D + p.MAG_CLR) / 2
    dims = [
        ("팩 외곽 (다섯 부품이 같은 폭)", f"{p.BODY:.0f} × {p.BODY:.0f}, R{p.EDGE_R:.0f}"),
        ("높이: 바닥 접시 + 아래 접점판", f"{p.DISH_H} + {p.DECK_T}"),
        ("높이: 본체", f"{p.BODY_H:.2f}"),
        ("높이: 뚜껑 몸통 + 위 접점판", f"{p.LID_CAP} + {p.TOP_T}"),
        ("팩 높이 / 지그 위에 올렸을 때", f"{p.TOTAL_H:.2f} / {p.TOTAL_H + p.JIG_T:.2f}"),
        ("셀 간격", f"{p.PITCH:.1f}"),
        ("셀 구멍 / 입구", f"Ø{p.HOLE_D:.1f} / Ø{p.HOLE_D + 2 * p.FUN_R:.1f} (깊이 {p.FUN_Z})"),
        ("뚜껑 셀 홈 / 입구 / 맨 위 턱", f"Ø{p.LID_HOLE_D:.1f} / Ø{p.LID_HOLE_D + 2 * p.LID_FUN_R:.1f} / 두께 {p.LEDGE_T}, 구멍 Ø{p.LEDGE_D}"),
        ("아래 접점판", f"접점 자리 □{p.SQ} 깊이 {p.SQ_DEPTH}, 탭 슬롯 {p.TAB_SLOT_W} × {p.TAB_SLOT_L}"),
        ("위 접점판", f"접점 자리 깊이 {p.SQ_DEPTH_TOP}, 잇는 선 자리 깊이 {p.JUMP_D}"),
        ("바닥 접시 (배선 공간)", f"바닥 {p.BASE_FLOOR:.0f} · 벽 {p.BASE_WALL}, 안쪽 빈 높이 {p.DISH_H - p.BASE_FLOOR}"),
        ("측정 구멍 (P+ = D 자리, P− = C 자리)", f"바닥 접시 □{p.DISH_PROBE}, 아래 접점판 Ø{p.DECK_PROBE_D:.0f}, 접점 뒷면까지 {p.CONTACT_BACK_Z:.1f}"),
        ("고정 나사", "M3×10 접시머리 4개(바닥) + M3×10 4개(뚜껑)"),
        ("지그: 알루미늄 판", f"{p.JIG:.0f} × {p.JIG:.0f} × {p.JIG_T:.0f}, 가공 없음"),
        ("지그 받침틀 (출력)", f"벽 높이 {p.GUIDE_H:.0f}, 안쪽 {p.GUIDE_IN:.1f}, M4×12 4개"),
        ("안착대 (출력)", f"{p.NEST_OUTX:.0f} × {p.NEST_OUTY:.0f} × {p.NEST_T + p.NEST_WALL_H:.0f}, 열린 칸 {p.BAY:.0f} × {p.BAY:.0f} × {p.BAY_D:.0f}"),
        ("안착대 A 측정 받침 (출력, 2개)", f"발 {p.POST_FOOT:.0f} × {p.POST_FOOT:.0f}, 기둥 {p.POST_W:.0f} × {p.POST_W:.0f}, 스프링 눌림 {p.PROBE_PRESS:.0f}"),
        ("안착대 B 날개 받침 (출력, 2개)", f"날개 {p.FIN_W:.0f} × {p.FIN_T} × {p.LEAF_PLATE_L:.0f}, 윗면 높이 {p.LEAF_TOP:.0f} (팩 밑면 기준)"),
        ("출력 어림: 팩 한 벌 (5개를 따로)", f"약 {set_g:.0f} g · {hm(set_m)}"),
        ("출력 어림: 팩 한 벌 (납작한 판 3장을 한 번에)", f"약 {hm(job_m)}"),
        ("출력 어림: 받침틀 1개", f"약 {guide_g:.0f} g · {hm(guide_m)}"),
        ("출력 어림: 안착대 A + 측정 받침", f"약 {nest_g:.0f} g · {hm(nest_m)}"),
        ("출력 어림: 안착대 B + 날개 받침", f"약 {nestb_g:.0f} g · {hm(nestb_m)}"),
    ]
    live = [r for r in nets if r[1] in p.NETS]                        # 전기가 흐르는 묶음끼리
    metal = [r for r in nets if r[1] not in p.NETS]                   # 묶음과 다른 금속(지그 · 나사 · 자석)
    pad_jig = min(r[2] for r in nets if r[1] == "지그 (알루미늄)" and ("P+" in r[0] or "P−" in r[0]))
    checks = [
        ("출력 부품 · 지그와 다른 부품이 겹치는 곳", "없음" if not hits else f"{len(hits)}곳", f"전선 포함 {pairs}쌍 확인"),
        ("A–B 전선 ↔ 아래 접점판 아랫면", f"{gap_body:.1f} mm", ""),
        ("뚜껑 배선 ↔ 뚜껑 몸통 · 위 접점판", f"{gap_lid:.1f} mm", "잇는 선 자리 안"),
        ("셀 어깨 ↔ 뚜껑 턱", f"{gap_ledge:.1f} mm", "+ 위 셀 (A · C)"),
        ("스프링 ↔ 턱 구멍 (한쪽)", f"{p.LEDGE_D / 2 - p.SPRING_R0:.1f} mm", "스프링 밑 지름 추정값 기준"),
        ("전기가 다른 배선끼리 가장 가까운 곳", f"{live[0][2]:.1f} mm", f"{live[0][0]} ↔ {live[0][1]}"),
        ("측정 접점(구멍 안) ↔ 알루미늄 판", f"{pad_jig:.1f} mm", "꺾인 탭 끝까지. 판 위에 놓여도 닿지 않음"),
        ("안착대 B 클립 혀 ↔ 바닥 구멍 가장자리", f"{gap_fin:.1f} mm", "팩이 내려올 때 지나가는 틈 (안착대가 ±0.4로 잡아 줌)"),
        ("안착대 스프링 ↔ 아래 접점판 구멍 (한쪽)", f"{(p.DECK_PROBE_D - 2 * (p.SPRING_R0 - 2 * (p.DISH_H - p.PROBE_FACE_Z) / (p.SPRING_FREE - p.PROBE_PRESS))) / 2:.1f} mm", "구멍을 지나는 높이에서"),
        ("셀 ↔ 본체 구멍 (한쪽)", f"{(p.HOLE_D - p.CELL_D_NOM) / 2:.1f} mm", "셀 Ø18.4 기준"),
        ("셀 ↔ 뚜껑 홈 (한쪽)", f"{(p.LID_HOLE_D - p.CELL_D_NOM) / 2:.1f} mm", ""),
        ("팩 ↔ 지그 받침틀 (한쪽)", f"{p.GUIDE_CLR / 2:.1f} mm", ""),
        ("팩 ↔ 안착대 벽 (한쪽)", f"{p.NEST_CLR / 2:.1f} mm", ""),
    ]

    meshes, insts, counts = {}, [], {}
    for it in items:
        if it["key"] not in meshes:
            small = it["group"].startswith("w_")
            meshes[it["key"]] = mesh_blob(it["shape"].val(), 0.03 if small else 0.06, 0.5 if small else 0.35)
        bb = locs[it["name"]].BoundingBox()
        insts.append({"m": it["key"], "g": it["group"], "n": it["name"], "p": [round(v, 3) for v in it["pos"]],
                      "rx": it["rx"], "rz": it["rz"], "c": [round(v, 3) for v in it["color"]], "ex": it["ex"], "sc": it["sc"],
                      "bb": [round(v, 2) for v in (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)]})
        counts[it["group"]] = counts.get(it["group"], 0) + 1
    groups = [{"id": g, "label": lab, "color": list(col), "shell": shell, "kind": kind, "count": counts.get(g, 0),
               "station": g in ("nest", "posts", "pins", "w_st", "leafblocks", "leafclips", "w_leaf"), "off": g in p.DEFAULT_OFF,
               "sc": p.SCENE.get(g), "elec": g in ("cells", "ct_top", "ct_bot", "pins", "w_lid", "w_base", "w_st", "leafclips", "w_leaf")}
              for g, (lab, col, shell, kind) in p.GROUPS.items()]

    ZL, E = p.Z_LID, p.EXPLODE
    base_set = ["base", "ct_bot", "w_base"]                             # 아래 접점판을 숨기고 배선을 보는 묶음
    pack = ["topplate", "lid", "body", "deck", "base"]
    yaw_nest = math.degrees(math.asin(min(1.0, (p.NEST_INY + 2 * p.NEST_LEAD) / math.hypot(p.BASE_X, p.BASE_Y)))
                            - math.atan2(p.BASE_Y, p.BASE_X))
    reqs = [
        ("R1", "18650 4셀 직렬 팩. R1이 셀을 넣고, R2가 뚜껑을 덮고, R3가 집어 분류한다", "확정"),
        ("R2", "3D 프린터(DP200 1대)로 뽑을 수 있는 것만 설계한다. 알루미늄 판은 있는 그대로 쓴다", "확정"),
        ("R3", "팩은 지그 위에 올려 컨베이어를 타고, 측정할 때는 팩만 들어 스테이션에 놓는다", "확정"),
        ("R4", "전압 측정 단자는 팩 밑면에 두고 바로 닿게 한다", "확정"),
        ("R5", "뚜껑은 자석으로 붙이고, 구조는 기존 프로젝트 하우징(같은 폭으로 쌓는 상자)을 따른다", "확정"),
        ("R6", "겉에 쓸데없이 들어간 부분을 두지 않는다", "확정"),
        ("R7", "셀 입구를 넓게 해서 로봇이 정확하지 않아도 들어가게 한다. 팩은 넓은 쪽(66)으로 한다", "확정"),
        ("R8", "스테이션은 튼튼하고 대충 놓아도 측정된다. 로봇의 불안정한 동작은 기구로 받아 준다", "확정"),
        ("R9", "배선 길을 홈으로 정하지 않고 빈 공간으로 둔다(필라멘트 절약, 전선 방향 자유). 부품끼리 겹치지 않고 우리가 할 수 있는 배선이어야 한다", "확정"),
        ("R10", "마감 12-22, 프린터 1대. 디자인 확정 전에는 목업만 만든다", "확정"),
        ("R11", "측정 접점은 넣고 고정하기 쉽고 배선하기 쉬워야 한다. 대충 붙이고 우리가 바꾸기 쉬워야 한다", "확정"),
        ("R12", "접점은 넓은 판에 얹어 층 사이에 끼워 고정한다. 홈이나 트임으로 끼우지 않는다", "확정"),
        ("R13", "포고핀은 없다. 팩 바닥에 구멍을 내서 측정 접점이 팩 안 접점에 바로 닿게 한다 (팀 의견)", "확정"),
        ("A1", "셀 길이 67.5 · 최대 지름 18.6 mm", "가정"),
        ("A2", "컨베이어가 멈출 때 팩이 판 위에서 밀리므로 판 위에 팩 자리를 잡아 주는 틀이 필요하다", "가정"),
        ("A3", "알루미늄 판 바깥 구멍 4개는 모서리에서 약 9.5 mm, Ø4.5", "미확인"),
        ("A4", "안착대 측정 접점: A안 남는 Keystone 5201 2개, B안 판스프링 클립 2개. 두 안 모두 팩은 같음", "가정"),
        ("A5", "5201 스프링을 2 mm 눌렀을 때 힘이 팩 무게(약 0.37 kg)의 절반보다 작다", "미확인"),
        ("A7", "판스프링 클립: 폭 7 · 길이 20 · 두께 0.3, 혀가 약 1.6 튀어나옴 (사진으로 어림)", "미확인"),
        ("A6", "자석용 접시머리 나사는 굵기 3 mm, 길이 10 mm 안팎", "미확인"),
    ]
    trace = [
        ("겉은 평면 상자 66 × 66 (다섯 부품이 같은 폭, 이음매에 모따기 없음)", "R5 · R6 · R7", "기본"),
        ("본체: 셀 구멍 여유와 입구 깔때기", "R7", "기본"),
        ("뚜껑 몸통: 셀 홈 깔때기, 맨 위 턱(접점을 눌러 줌), 자석 4쌍", "R5 · R8 · R12", "기본"),
        ("위 접점판: 접점 짝 자리 2개, 밑에서 나사 4개로 뚜껑 몸통에 고정", "R9 · R12", "기본"),
        ("아래 접점판: 접점 자리 4개 + 탭 슬롯 + D · C 아래 구멍", "R12 · R13", "기본"),
        ("바닥 접시: 빈 배선 공간, 나사 자리 4개, 측정 구멍 2개", "R9 · R13", "기본"),
        ("지그 받침틀 (출력, 나사나 양면테이프로 판 위에 붙임)", "R2 · R3 · R11 · A2", "기본"),
        ("측정 안착대: 사방 벽 + 팩이 걸치는 턱 + 그 아래 열린 칸, 네 면에 전선 창", "R3 · R8 · R9 · R11", "기본"),
        ("안착대 A: 측정 받침 2개 + 남는 5201 스프링 (칸 바닥에 붙임, 높이는 얇은 판으로 조절)", "R8 · R11 · R13 · A4", "두 안 중 하나"),
        ("안착대 B: 날개 받침 2개 + 판스프링 클립 (혀가 꺾인 탭을 옆에서 누름)", "R8 · R11 · R13 · A4", "두 안 중 하나"),
        ("자석 극을 대각선끼리 같게 (90° 돌려 덮으면 밀어냄)", "90° 오조립 때 두 셀 단락 방지", "제안 · 안전"),
        ("세로 모서리 둥글림 R5", "출력 들뜸 줄이기", "제안 · 빼도 됨"),
    ]
    stages = [
        "조건표 확인 (끝)",
        "실측: 셀 지름, 포고핀, 알루미늄 판 구멍 위치, 그리퍼",
        "목업 확정: 이 화면에서 기능마다 근거 조건을 대조 (지금 여기)",
        "시험 조각 출력: 셀 구멍 · 자석 자리 · 패드 자리 · 베드 접착",
        "한 벌 출력: 팩 1개 + 받침틀 + 안착대를 라인에서 한 바퀴",
        "수량 출력",
    ]
    removed = [
        "패드 나사 · 너트 · 패드 기둥, D · C에서 패드로 가는 전선, 직렬 저항 1 kΩ → 바닥 구멍으로 접점에 바로 닿게 함 (팀 의견)",
        "포고핀과 클램프 → 남는 5201 스프링과 측정 받침",
        "뚜껑의 셀 홈 사이 트임, 하단 판의 섬 같은 접점 받침, 이음매 모따기 → 접점판 2장",
        "자석 예비 자리 4곳(변 가운데) → 뚜껑 몸통과 위 접점판을 잇는 나사 자리",
        "이전 판에서 뺀 것: 하단 판의 배선 홈, 세 번째 포고핀, 옆면 V홈 · 뚜껑 테두리",
    ]
    vs = [
        ("", "A: 남는 5201 스프링", "B: 판스프링 클립"),
        ("닿는 곳", "D · C 접점 뒷면을 아래에서 누름", "꺾인 D · C 탭을 옆에서 누름 (내려오며 문질러 닿음)"),
        ("팩을 들어 올리는 힘", "있음. 두 개 합이 팩 무게의 절반을 넘으면 팩이 뜸", "없음. 옆으로 누르고 두 개가 서로 반대 방향"),
        ("어긋남 허용", "원뿔이라 앞뒤 · 좌우 ±1 mm", f"좌우 ±1 mm, 앞뒤는 혀 눌림 {p.LEAF_GAP:.0f} mm 안쪽 (안착대가 ±0.4로 잡아 줌)"),
        ("높이 맞추기", "필요 (받침 밑에 얇은 판)", "필요 없음 (탭 길이 안 어디든 닿음)"),
        ("받침 출력", "네모 기둥, 단순", f"기둥 + 얇은 날개 (두께 {p.FIN_T}) — 날개가 부러지지 않는지 확인"),
        ("부품", "5201 60개 중 남는 2개", "판스프링 클립 100개 중 2개"),
        ("모르는 값", "스프링 힘", "클립 실제 치수 · 혀 높이 (사진으로 어림)"),
        ("팩", "같음 — 두 받침을 다 뽑아 바꿔 끼우며 시험할 수 있음", "같음"),
    ]
    comp = [
        ("지그 위에 팩 올리기", f"좌우 · 앞뒤 ±{p.GUIDE_LEAD:.0f} mm", "받침틀 벽의 비스듬한 안쪽 면"),
        ("R1 셀 넣기", "좌우 · 앞뒤 약 ±3 mm", f"본체 입구 깔때기 Ø{p.HOLE_D + 2 * p.FUN_R:.1f} → Ø{p.HOLE_D:.1f}"),
        ("R2 뚜껑 덮기", "좌우 · 앞뒤 약 ±2 mm, 높이 2~3 mm", "뚜껑 안쪽 셀 홈 깔때기 4곳, 자석이 당김"),
        ("R3 팩 집기", f"위로 {p.GUIDE_H + 2:.0f} mm 든 뒤 이동", "옆면이 평면이라 손가락에 고무 패드를 붙여 잡음"),
        ("R3 안착대에 놓기", f"좌우 · 앞뒤 ±{p.NEST_LEAD:.1f} mm, 회전 약 ±{yaw_nest:.0f}°", "사방 벽이 2단으로 비스듬함, 바닥이 높이를 받음"),
        ("측정 접점 A", f"스프링 눌림 {p.PROBE_PRESS:.0f} mm, 원뿔 스프링이라 ±1 mm 어긋나도 닿음", "높이는 받침 밑에 얇은 판을 끼워 조절"),
        ("측정 접점 B", "높이 무관, 앞뒤는 혀 눌림 안쪽", "팩이 내려오며 탭이 혀를 문지르고 지나감"),
    ]
    jig_set = ["jig", "guide", "jigpins"]
    points = [
        {"id": 1, "cat": "design", "label": "1", "scene": "jig", "title": "셀이 들어가는 깔때기", "pos": [p.h, -p.h, ZL], "ex": E["body"], "hi": ["body"],
         "desc": f"입구 Ø{p.HOLE_D + 2 * p.FUN_R:.1f}에서 Ø{p.HOLE_D:.1f}로 좁아집니다(깊이 {p.FUN_Z}). 셀을 약 ±3 mm 틀어지게 놓아도 미끄러져 들어갑니다. 구멍과 셀 사이 틈은 한쪽 약 0.7 mm입니다. (조건 R7)",
         "show": ["body", "deck", "base", "ct_bot"] + jig_set, "cam": {"yaw": -32, "pitch": 46, "dist": 250, "target": [0, 0, ZL - 19]}},
        {"id": 2, "cat": "design", "label": "2", "scene": "jig", "title": "뚜껑: 몸통 + 위 접점판", "pos": [-p.h, 0, p.Z_TP], "ex": E["topplate"], "hi": ["topplate", "lid"],
         "desc": f"뚜껑을 두 장으로 나눴습니다. 뚜껑 몸통은 셀 구멍이 위까지 뚫려 있고 맨 위에 두께 {p.LEDGE_T} mm 턱이 있습니다. 위 접점판 아랫면의 짝 자리에 접점 짝 2개를 놓고 몸통을 덮으면 턱이 접점을 눌러 줘서 접착제가 필요 없습니다. 두 장은 밑에서 나사 4개로 조이고 겉은 평면 그대로입니다. 단면은 셀 D · A를 지나는 면입니다. (조건 R5 · R6 · R12)",
         "show": ["topplate", "lid", "ct_top", "w_lid", "cells", "body", "magnets", "screws"], "clip": {"axis": "x", "val": -p.h, "flip": False},
         "cam": {"yaw": -90, "pitch": 8, "dist": 250, "target": [-p.h, 0, p.Z_TP - 14]}},
        {"id": 3, "cat": "design", "label": "3", "scene": "jig", "title": "하단: 바닥 접시 + 아래 접점판", "pos": [-24, 6, p.DISH_H], "ex": E["deck"], "hi": ["deck", "base"],
         "desc": f"하단도 두 장입니다. 아래 접점판(두께 {p.DECK_T:.0f} mm)에 접점 4개가 판 전체로 받쳐 놓이고, 탭은 판의 슬롯으로 꺾어 내려 돌지도 들뜨지도 않습니다. 접점과 A–B 전선이 달린 아래 접점판을 한 묶음으로 만든 뒤 바닥 접시에 내려놓습니다. 나사 4개가 바닥 접시 · 아래 접점판 · 본체를 함께 조입니다. D · C 접점 아래에는 측정 구멍이 뚫려 있습니다. 판을 반투명으로 보여 줍니다. (조건 R9 · R12 · R13)",
         "show": ["base", "deck", "ct_bot", "w_base", "screws"], "explode": 50, "xray": True, "cam": {"yaw": -28, "pitch": 30, "dist": 270, "target": [0, 0, 16]}},
        {"id": 4, "cat": "design", "label": "4", "scene": "jig", "title": "지그: 알루미늄 판은 그대로, 받침틀만 출력", "pos": [p.JIG_OUTER, -p.JIG_OUTER, p.GUIDE_H], "ex": E["guide"], "hi": ["guide"],
         "desc": f"알루미늄 판은 깎거나 뚫지 않습니다. 보이는 구멍 8개는 원래 있던 것입니다. 출력한 받침틀을 바깥 구멍 4개에 M4 나사로 올려 고정하고, 팩은 그 안에 올려만 둡니다. 벽 안쪽이 비스듬해서 ±{p.GUIDE_LEAD:.0f} mm 어긋나게 올려도 제자리로 들어갑니다. (조건 R2 · R3)",
         "show": pack + jig_set, "explode": 45, "cam": {"yaw": -36, "pitch": 24, "dist": 440, "target": [0, 0, 22]}},
        {"id": 5, "cat": "design", "label": "5", "scene": "jig", "title": "팩 밑면: 측정 구멍 2개", "pos": [p.h, -p.h, 0], "ex": E["base"], "hi": ["base"],
         "desc": f"바닥 구멍으로 D 아래 접점(P+)과 C 아래 접점(P−)의 뒷면이 바로 보입니다. 패드 · 패드로 가는 전선 · 저항이 없어졌습니다. 접점 뒷면은 밑면에서 {p.CONTACT_BACK_Z:.1f} mm, 꺾인 탭 끝도 3 mm 넘게 안쪽에 있어 알루미늄 판 위에 놓여도 닿지 않습니다. (조건 R3 · R4 · R13)",
         "show": ["base", "deck", "ct_bot", "screws", "cells"], "cam": {"yaw": -25, "pitch": -62, "dist": 200, "target": [0, 0, 4]}},
        {"id": 6, "cat": "design", "label": "6", "scene": "jig", "title": "자석 자리", "pos": [p.MAG_POS, p.MAG_POS, ZL], "ex": E["body"], "hi": ["magnets"],
         "desc": "모서리 4곳에 자석을 넣되 대각선끼리 같은 극으로 둡니다(빨강 N, 파랑 S, 뚜껑은 반대). 뚜껑을 180° 돌려 덮으면 그대로 붙고 회로도 같아 문제없습니다. 90° 돌려 덮으면 A · B 두 셀이 위아래로 이어져 단락되는데, 이때는 자석끼리 밀어내서 덮이지 않습니다. 주문한 N극 · S극 자석으로 팩마다 4개씩이면 됩니다. (조건 R5, 안전 제안)",
         "show": ["body", "magnets", "deck", "base"] + jig_set, "cam": {"yaw": -35, "pitch": 52, "dist": 250, "target": [0, 0, ZL - 17]}},
        {"id": 7, "cat": "design", "label": "7", "scene": "nest", "title": "측정 안착대: 팩만 내려놓음", "pos": [p.NEST_INX / 2 + 5, -p.NEST_INY / 2 - 5, p.NEST_WALL_H], "ex": E["nest"], "hi": ["nest"],
         "desc": f"R3가 팩만 들어 여기에 내려놓습니다. 벽이 사방을 두르고 안쪽이 2단으로 비스듬해서 ±{p.NEST_LEAD:.1f} mm 어긋나도 제자리로 미끄러져 들어갑니다. 팩은 가장자리 턱에 걸치고, 그 아래는 열린 칸입니다. 한 덩어리로 출력하고, 귀 4개에 나사를 쓰거나 양면테이프로 테이블에 붙입니다. (조건 R3 · R8)",
         "show": ["nest", "posts", "pins", "w_st"] + pack, "cam": {"yaw": -34, "pitch": 26, "dist": 380, "target": [0, 0, 30]}},
        {"id": 8, "cat": "design", "label": "8", "scene": "nest", "title": "안착대 A: 남는 5201 스프링 2개", "pos": [-p.h, -p.h, p.POST_TOP], "ex": E["post"], "hi": ["posts", "pins"],
         "desc": f"포고핀 대신 주문해 둔 Keystone 5201(원뿔 스프링 접점) 중 남는 2개를 씁니다. 작은 받침 기둥 윗면에 접점을 순간접착제로 붙이고 탭을 옆으로 꺾어 전선을 납땜합니다. 받침은 열린 칸 바닥에 양면테이프나 글루건으로 붙이고 팩을 올려 보며 위치를 맞춥니다. 스프링이 바닥 구멍으로 올라가 접점 뒷면을 {p.PROBE_PRESS:.0f} mm 누릅니다. 원뿔이라 ±1 mm 어긋나도 닿습니다. (조건 R8 · R11 · R13)",
         "show": ["nest", "posts", "pins", "w_st"], "explode": 0, "cam": {"yaw": -24, "pitch": 50, "dist": 250, "target": [0, -10, -6]}},
        {"id": 9, "cat": "design", "label": "9", "scene": "nest", "title": "안착대 A 단면: 벽과 측정 접점", "pos": [0, 0, 2], "ex": E["pin"], "hi": ["pins"],
         "desc": f"셀 D를 지나는 단면입니다. 벽은 아래 {p.NEST_STRAIGHT:.0f} mm가 곧고 그 위가 30°, 45°로 벌어집니다. 팩이 가운데 맞은 뒤에야 스프링 끝이 바닥 구멍을 지나 D 접점 뒷면에 닿고, 팩이 턱에 닿으면 더 눌리지 않습니다. (조건 R4 · R8 · R13)",
         "clip": {"axis": "x", "val": -p.h, "flip": False}, "cam": {"yaw": -90, "pitch": 6, "dist": 200, "target": [-p.h, -p.h, 0]}},
        {"id": 10, "cat": "design", "label": "10", "scene": "nest", "title": "전체 단면", "pos": [p.h, -p.h, 40], "ex": E["body"], "hi": [],
         "desc": "셀 D · C를 지나는 단면입니다. 아래부터 안착대, 바닥 접시, 아래 접점판, 본체, 뚜껑 몸통, 위 접점판이 쌓이는 순서와 스프링 · 버튼 위치를 볼 수 있습니다.",
         "clip": {"axis": "y", "val": -p.h, "flip": False}, "cam": {"yaw": 0, "pitch": 6, "dist": 340, "target": [0, -p.h, 38]}},

        {"id": 11, "cat": "wire", "label": "가", "scene": "jig", "title": "아래: A와 B 잇기", "pos": [0, p.h, p.Z_TABHOLE], "ex": E["w_bot"], "hi": [],
         "desc": "A와 B 접점의 탭을 아래 접점판 슬롯으로 꺾어 내리면 탭 끝이 판 아래로 4 mm쯤 나옵니다. 두 탭 끝 구멍을 녹색 전선으로 잇고 납땜합니다(2곳). 판을 뒤집어 놓고 하면 인두가 쉽게 들어갑니다. 아래쪽 배선은 이것 하나뿐이고, D · C 탭은 꺾어 두기만 합니다. 그림은 아래 접점판을 숨긴 모습입니다.",
         "show": base_set, "cam": {"yaw": 0, "pitch": 30, "dist": 115, "target": [0, p.h, 6]}},
        {"id": 14, "cat": "wire", "label": "나", "scene": "jig", "title": "뚜껑: 접점 짝 2개", "pos": [-p.h, 0, p.Z_LID_TAB], "ex": E["w_top"], "hi": [],
         "desc": "가와 같은 방법으로 접점 두 개를 녹색 전선으로 이어 짝을 만듭니다(짝마다 납땜 2곳). 위 접점판을 뒤집어 놓고 짝 자리에 내려놓은 뒤, 뚜껑 몸통을 뒤집어 덮고 나사 4개로 조입니다. 몸통의 턱이 접점을 눌러 줘서 접착제가 필요 없습니다.",
         "show": ["topplate", "ct_top", "w_lid"], "cam": {"yaw": -24, "pitch": -54, "dist": 170, "target": [0, 0, p.Z_TP + 2]}},
        {"id": 16, "cat": "design", "label": "11", "scene": "leaf", "title": "안착대 B: 판스프링 클립 2개", "pos": [-p.h, -9.5, p.LEAF_TOP], "ex": E["post"], "hi": ["leafblocks", "leafclips"],
         "desc": f"주문한 판스프링 클립을 얇은 날개(두께 {p.FIN_T} mm)에 위에서 끼웁니다. 날개는 팩 바닥 구멍으로 올라가 꺾인 D · C 탭 옆에 서고, 클립의 혀가 탭을 옆에서 누릅니다. 팩이 내려오며 탭이 혀를 문지르고 지나가서 접촉면이 깨끗해지고, 위로 미는 힘이 없어 팩이 뜨지 않습니다. 두 혀는 서로 반대 방향으로 눌러 팩이 한쪽으로 밀리지 않습니다. 클립 치수는 사진으로 어림한 값입니다. (조건 R8 · R11 · R13)",
         "show": ["nest", "leafblocks", "leafclips", "w_leaf"], "explode": 0, "cam": {"yaw": -24, "pitch": 46, "dist": 250, "target": [0, -12, -4]}},
        {"id": 17, "cat": "design", "label": "12", "scene": "leaf", "title": "안착대 B 단면: 혀와 탭", "pos": [-p.h, -7.5, 4.5], "ex": E["pin"], "hi": ["leafclips"],
         "desc": f"셀 D를 지나는 단면입니다. 혀가 꺾인 탭의 안쪽 면을 {p.LEAF_GAP:.0f} mm 눌린 채로 누르고 있습니다. 탭은 아래 접점판 밑으로 약 4 mm 나와 있고, 혀는 그 범위 안 어디에 닿아도 됩니다. (조건 R4 · R8 · R13)",
         "show": ["nest", "leafblocks", "leafclips", "w_leaf"] + pack + ["ct_bot", "cells"], "clip": {"axis": "x", "val": -p.h, "flip": False},
         "cam": {"yaw": -90, "pitch": 6, "dist": 150, "target": [-p.h, -10, 2]}},
        {"id": 18, "cat": "wire", "label": "라", "scene": "leaf", "title": "안착대 B: 클립 2개 → INA226", "pos": [-p.h, -9.5, -10], "ex": E["w_st"], "hi": [],
         "desc": "클립 꼬리에 22AWG 전선을 납땜하고 열수축 튜브를 씌운 뒤(2곳) 클립을 날개에 위에서 끼웁니다. D 쪽(빨강)은 INA226 입력 쪽 나사 단자(IN+)에, C 쪽(흰색)은 모듈의 GND 핀에 연결합니다. 출력 쪽 나사 단자는 비워 둡니다.",
         "show": ["nest", "leafblocks", "leafclips", "w_leaf"], "cam": {"yaw": -8, "pitch": 58, "dist": 240, "target": [0, -18, -10]}},
        {"id": 15, "cat": "wire", "label": "다", "scene": "nest", "title": "안착대 A: 측정 접점 2개 → INA226", "pos": [0, -28, -14], "ex": E["w_st"], "hi": [],
         "desc": "받침에 붙인 5201 탭 끝에 22AWG 전선을 납땜하고 열수축 튜브를 씌웁니다(2곳). D 쪽(빨강)은 INA226 모듈의 입력 쪽 나사 단자(IN+)에, C 쪽(흰색)은 모듈의 GND 핀(ESP32 GND와 같은 선)에 연결합니다. 출력 쪽 나사 단자는 비워 둡니다. C 쪽을 나사 단자 다른 칸에 물리면 팩이 모듈의 분류 저항으로 단락되니 주의하세요.",
         "show": ["nest", "posts", "pins", "w_st"], "cam": {"yaw": -8, "pitch": 58, "dist": 240, "target": [0, -18, -10]}},
    ]
    steps = [
        "접점 탭에 전선을 하우징 밖에서 먼저 납땜합니다(배선 가 · 나). PLA는 약 60 ℃에서 물러집니다.",
        "아래 접점판: 접점 4개를 자리에 놓고 탭을 슬롯으로 꺾어 내립니다. A–B는 판 아래에서 전선으로 잇고, D · C 탭은 꺾어 두기만 합니다.",
        "아래 접점판을 바닥 접시에 올리고 본체를 얹은 뒤, 밑에서 M3×10 접시머리 4개로 셋을 함께 조입니다.",
        "뚜껑: 위 접점판을 뒤집어 놓고 접점 짝 2개를 자리에 놓은 뒤, 뚜껑 몸통을 뒤집어 덮고 밑에서 M3×10 4개로 조입니다.",
        "자석: 본체 윗면과 뚜껑 몸통 밑면에 대각선끼리 같은 극이 되게 고정합니다(그림의 빨강 N · 파랑 S). 뚜껑을 90° 돌려 대 보고 밀어내는지 확인합니다.",
        "지그: 받침틀을 알루미늄 판에 올리고 양면테이프로 붙이거나, 판에 원래 있는 구멍 4개에 M4×12 나사를 밑에서 끼워 조입니다. 판은 가공하지 않습니다.",
        "팩을 받침틀 안에 올리고, 셀을 넣고 뚜껑을 덮어 바닥 구멍 두 곳 사이 전압을 멀티미터로 확인합니다.",
    ]
    tools = [
        "주문한 것: 22AWG 전선(3색), 열수축 튜브, Keystone 5201 · 5223 (안착대 A용 5201 2개 포함), 판스프링 클립 (안착대 B용 2개), 자석 8×3(N · S)과 자석용 나사, INA226 모듈",
        "실습실 공구: 인두 · 실납 · 멀티미터 · 니퍼 · 스트리퍼. 니켈 도금 탭에는 플럭스가 있어야 잘 붙습니다",
        "주문 목록에 없는 것: 고정용 M3×10 (팩마다 8개, 주문한 자석용 접시머리 나사의 길이가 맞으면 대신 씀), 양면테이프나 글루건, 순간접착제",
        "필요 없어진 것: 포고핀, 패드용 나사 · 너트, 저항 1 kΩ",
    ]
    tests = [
        "아래쪽만: A ↔ B 접점 = 0 Ω, 두 측정 구멍(D · C 접점 뒷면) 사이 = 끊김",
        "뚜껑만: D ↔ A = 0 Ω, B ↔ C = 0 Ω, 두 짝 사이 = 끊김",
        "셀을 넣고 뚜껑을 덮으면 두 측정 구멍 사이 = 셀 4개 전압의 합 (약 14~16 V), 뚜껑을 떼면 0 V",
        "뚜껑을 90° 돌려 대면 자석이 밀어내는지 (덮이면 안 됨)",
    ]
    data = {"title": f"팩 하우징 {p.VERSION} 목업",
            "subtitle": "18650 4셀 직렬 · 출력 부품만 설계 · 알루미늄 판은 그대로 · 디자인 확정 전",
            "meshes": meshes, "instances": insts, "groups": groups, "points": points,
            "reqs": [list(c) for c in reqs], "vs": [list(c) for c in vs], "trace": [list(c) for c in trace], "stages": stages, "removed": removed, "comp": [list(c) for c in comp], "dims": [list(d) for d in dims], "checks": [list(c) for c in checks], "steps": steps, "tools": tools, "tests": tests,
            "worknote": "배선 길은 정해져 있지 않습니다. 그림의 전선은 한 가지 예입니다. 팩 하나에 납땜 6곳(아래 2, 뚜껑 4)과 고정 나사 8곳입니다. 처음에는 40분쯤, 익숙해지면 20분쯤 걸립니다(어림)."}
    html = (HERE / "viewer_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    VIEWER.write_text(html, encoding="utf-8")
    tri = sum(m["n"] for m in meshes.values())
    print(f"뷰어: 형상 {len(meshes)}종, 부품 {len(insts)}개, 삼각형 {tri}, 파일 {len(html.encode('utf-8')) / 1e6:.2f} MB")
    if args.full:
        export_full(by)
        print("출력용 파일을 만들었습니다:", OUT)
