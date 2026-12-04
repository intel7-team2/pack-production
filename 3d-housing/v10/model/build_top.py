"""위에서 실린더로 측정하는 안(C · C2) 목업 뷰어 만들기. 디자인 확정 전이라 뷰어(HTML) 하나만 만든다.

실행 (3d-housing/v10/model 에서, CadQuery 2.8 이 있는 파이썬):
    python build_top.py
결과: ../팩_위측정_뷰어.html
"""
import json
import math
from pathlib import Path

import cadquery as cq

import pack_model as b
import pack_top as t
from build_viewer import estimate, hm, mesh_blob, T_M, T0, T_H

HERE = Path(__file__).resolve().parent
VIEWER = HERE.parent / "팩_위측정_뷰어.html"
h = b.h


def located(it):
    return it["shape"].val().located(b.loc(*it["pos"], it["rx"], it["rz"]))


def scenes(sc):
    return {sc} if isinstance(sc, str) else set(sc)


EXPECTED = [("body_c", "m3_c_"), ("body_c2", "m3_c2_"), ("top_c", "m3lid_c_"), ("top_c2", "m3lid_c2_"),
            ("body_c3", "m3_c3_"), ("top_c3", "m3lid_c3_"), ("lid_c3", "magscrew_c3_")]   # 나사가 파일럿 구멍에 물림
SCS = ("c", "c2", "c3")


def interference(items):
    locs = [(it["name"], located(it), it["kind"] == "print" or it["name"] == "jig", scenes(it["sc"])) for it in items]
    hits, pairs = [], 0
    for i, (n1, s1, solid1, sc1) in enumerate(locs):
        if not solid1:
            continue
        for j, (n2, s2, solid2, sc2) in enumerate(locs):
            if j == i or (solid2 and j < i) or any(n1 == a and n2.startswith(c) for a, c in EXPECTED):
                continue
            if not (sc1 & sc2):
                continue
            pairs += 1
            b1, b2 = s1.BoundingBox(), s2.BoundingBox()
            if (b1.xmax < b2.xmin or b2.xmax < b1.xmin or b1.ymax < b2.ymin or b2.ymax < b1.ymin
                    or b1.zmax < b2.zmin or b2.zmax < b1.zmin):
                continue
            vol = s1.intersect(s2).Volume()
            if vol > 0.3:
                hits.append((n1, n2, round(vol, 2)))
    return hits, pairs


def net_clearance(locs):
    """locs = 한 장면의 부품만. 전기가 흐르는 묶음끼리, 묶음과 다른 금속 사이의 가장 가까운 거리."""
    nets = {k: cq.Compound.makeCompound([locs[n] for n in names if n in locs]) for k, names in t.NETS.items()}
    flo = {}
    for k, pres in t.FLOATING.items():
        found = [s for n, s in locs.items() if any(n.startswith(p) for p in pres)]
        if found:
            flo[k] = cq.Compound.makeCompound(found)
    rows, keys = [], list(nets)
    for i, a in enumerate(keys):
        for c in keys[i + 1:]:
            rows.append((a, c, nets[a].distance(nets[c])))
        for f, comp in flo.items():
            rows.append((a, f, nets[a].distance(comp)))
    return sorted(rows, key=lambda r: r[2])


def key_reject():
    """키 핀을 90° · 180° · 270° 돌린 자리와 뚜껑 키 구멍 사이 거리 (핀 반지름 + 구멍 반지름보다 커야 걸림)."""
    kx, ky = t.KEY
    d = min(math.hypot(kx - (kx * math.cos(a) - ky * math.sin(a)), ky - (kx * math.sin(a) + ky * math.cos(a)))
            for a in (math.pi / 2, math.pi, 3 * math.pi / 2))
    return d, t.KEY_D / 2 + t.KEY_HOLE / 2 + t.KEY_FUN


def key_wall():
    """뚜껑 밑면에서 키 구멍(깔때기 포함) ↔ 셀 홈 깔때기 사이 가장 얇은 곳."""
    kx, ky = t.KEY
    dmin = min(math.hypot(kx - x, ky - y) for x, y in b.SLOTS.values())
    return dmin - (b.LID_HOLE_D / 2 + b.LID_FUN_R) - (t.KEY_HOLE / 2 + t.KEY_FUN)


def pin_reject(pins, holes_other):
    """비대칭 핀: 판을 90° · 180° · 270° 돌렸을 때 핀이 들어갈 구멍(같은 핀 구멍 또는 다른 큰 구멍)이 하나라도 없으면 막힘."""
    ok = []
    for a in (90, 180, 270):
        r = math.radians(a)
        rot = [(x * math.cos(r) - y * math.sin(r), y * math.cos(r) + x * math.sin(r)) for x, y in pins]
        fits = all(any(math.hypot(px - hx, py - hy) < 0.5 for hx, hy in pins + holes_other) for px, py in rot)
        ok.append(not fits)
    return all(ok)


def rot(p, a):
    r = math.radians(a)
    return (p[0] * math.cos(r) - p[1] * math.sin(r), p[0] * math.sin(r) + p[1] * math.cos(r))


def guide_reject():
    """C3 엇갈림 가이드: 뚜껑을 돌려 덮을 때 뚜껑 돌기가 본체 돌기에 부딪히는 곳 수 (0°는 모두 구멍에 들어가야 함)."""
    out = {}
    for a in (0, 90, 180, 270):
        lid_boss = [rot(p, a) for p in t.LID_GUIDES]
        lid_hole = [rot(p, a) for p in t.BODY_GUIDES]
        clash = sum(1 for p in lid_boss if any(math.dist(p, q) < t.LG_D for q in t.BODY_GUIDES))
        fit = all(any(math.dist(p, q) < 0.3 for q in t.LID_GUIDES) for p in lid_boss) and \
            all(any(math.dist(q, p) < 0.3 for p in lid_hole) for q in t.BODY_GUIDES)
        out[a] = (clash, fit)
    return out


def guide_walls():
    """C3 가이드 구멍(입구 포함) ↔ 셀 홈 깔때기 (뚜껑 / 본체), ↔ 바깥 면. 면에서 가장 얇은 곳."""
    rs = t.LG_HOLE / 2 + t.LG_FUN
    d = min(math.dist(p, s) for p in t.BODY_GUIDES + t.LID_GUIDES for s in b.SLOTS.values())
    return (d - (b.LID_HOLE_D / 2 + b.LID_FUN_R) - rs, d - (b.HOLE_D / 2 + b.FUN_R) - rs, b.BODY / 2 - b.MAG_POS - rs)


def nut_walls():
    """C3 너트 자리 ↔ 바깥 면, ↔ 셀 홈 깔때기 (본체 윗면에서 가장 얇은 곳)."""
    out = cellw = 99.0
    af = t.NUT_POCKET_AF
    for x, y in b.CORNERS:
        ang = t.nut_angle(x, y)
        out = min(out, b.BODY / 2 - abs(x) - t.hex_extent(af, ang, 0 if x > 0 else 180),
                  b.BODY / 2 - abs(y) - t.hex_extent(af, ang, 90 if y > 0 else 270))
        for sx, sy in b.SLOTS.values():
            th = math.degrees(math.atan2(sy - y, sx - x))
            cellw = min(cellw, math.dist((x, y), (sx, sy)) - (b.HOLE_D / 2 + b.FUN_R) - t.hex_extent(af, ang, th))
    return out, cellw


def old_hole_fit(fun):
    """기존 원뿔 스프링이 윗면 구멍(입구 깊이 fun, 45°)에 들어갈 때 허용되는 어긋남 = 높이마다 (구멍 반지름 − 스프링 반지름)의 최소."""
    r_top, r_tip = t.OLD_SPRING_R
    best = 99.0
    for i in range(int(t.BACK_DEPTH * 100) + 1):
        z = t.Z_OLD_TIP + i * 0.01
        rc = r_tip + (r_top - r_tip) * (z - t.Z_OLD_TIP) / t.OLD_SPRING_LEN
        rh = t.TOP_PROBE_D / 2 + max(0.0, fun - (t.TOTAL_H - z))
        best = min(best, rh - rc)
    return best


if __name__ == "__main__":
    items = t.placements(SCS)
    by = {it["name"]: it for it in items}
    locs = {it["name"]: located(it) for it in items}

    hits, pairs = interference(items)
    print(f"간섭 검사: {pairs}쌍 →", "겹침 없음" if not hits else hits)
    nets = {sc: net_clearance({n: s for n, s in locs.items() if sc in scenes(by[n]["sc"])}) for sc in SCS}
    for sc in SCS:
        print(f"[{sc}] 전기 거리 (가까운 순):")
        for a, c, d in nets[sc][:6]:
            print(f"  {d:6.2f} mm  {a}  ↔  {c}")
    kd, kneed = key_reject()
    kw = key_wall()
    rej_bot = pin_reject(t.C2_BOT_PINS, [])
    rej_lid = pin_reject(t.C2_LID_PINS, [])
    print(f"키 핀: 돌린 자리 거리 {kd:.2f} (필요 {kneed:.2f}), 뚜껑 밑면 벽 {kw:.2f} / 비대칭 핀 막힘 바닥 {rej_bot} 뚜껑 {rej_lid}")
    grej = guide_reject()
    g_ok = grej[0] == (0, True) and all(grej[a][0] > 0 for a in (90, 180, 270))
    gw_lid, gw_body, gw_out = guide_walls()
    nw_out, nw_cell = nut_walls()
    play_cell = (b.LID_HOLE_D - b.CELL_D_NOM) / 2                 # 뚜껑 홈 안 셀이 허락하는 옆 흔들림
    off_pitch = abs(h - t.SPRING_PITCH / 2)
    off_guide = b.GUIDE_CLR / 2
    off_liner, off_rail = (t.LINER_IN - b.JIG) / 2, (t.RAIL_IN - b.JIG) / 2
    off_l, off_n = off_pitch + off_guide + off_liner, off_pitch + off_guide + off_rail
    fit_c3, fit_c2 = old_hole_fit(t.PROBE_FUN["c3"]), old_hole_fit(t.PROBE_FUN["c2"])
    ring_gap = t.Z_OLD_TIP + t.OLD_SPRING_LEN - t.TOTAL_H
    print(f"C3 가이드: {grej} → {'모두 막힘' if g_ok else '확인'} / 구멍 벽 뚜껑 {gw_lid:.2f} 본체 {gw_body:.2f} 바깥 {gw_out:.2f}")
    print(f"C3 너트 자리 벽: 바깥 {nw_out:.2f} 셀 깔때기 {nw_cell:.2f}")
    print(f"C3 기존 스프링 허용 어긋남: 입구 1.2 → {fit_c3:.2f}, 입구 0.6 → {fit_c2:.2f} / 어긋남 합 덧판 {off_l:.2f} 없음 {off_n:.2f}")

    # 측정 스프링 ↔ 윗면 구멍: 윗면 높이에서 스프링 반지름 (원뿔: 판 쪽 SPRING_R0 → 끝 2.6)
    r_at_top = 2.6 + (b.SPRING_R0 - 2.6) * t.BACK_DEPTH / t.PROBE_LEN
    gap_hole = t.TOP_PROBE_D / 2 - r_at_top
    w_bot = cq.Compound.makeCompound([locs["w_ab"], locs["w_dc"]])
    gap_wbot = w_bot.distance(locs["bottom_c"])
    gap_wtop = locs["w_ad"].distance(locs["top_c"])
    shoulder = t.FACE_TOP - (b.BUTTON_H - b.CT_T) - b.CELL_NUB_H
    gap_ledge = (t.Z_TP - b.LEDGE_T) - shoulder
    press_lo = t.PROBE_LEN - (b.SPRING_FREE - 1.0)          # 1 mm는 눌려 있어야 함

    est = {}
    for sc in SCS:
        g = m = 0.0
        for n in ("bottom", "body", "lid", "top"):
            gg, mm = estimate(by[f"{n}_{sc}"]["shape"].val())
            g += gg
            m += mm
        flat = [estimate(by[f"{n}_{sc}"]["shape"].val()) for n in ("top", "bottom")]
        job = (estimate(by[f"body_{sc}"]["shape"].val())[1] + estimate(by[f"lid_{sc}"]["shape"].val())[1]
               + T0 + sum(T_M * gg for gg, _ in flat) + T_H * (t.BOT_T + (t.PIN_H if sc != "c" else 0)))
        est[sc] = (g, m, job)
    head_g, head_m = estimate(by["head"]["shape"].val())
    guide_g, guide_m = estimate(by["guide"]["shape"].val())
    sj_g, sj_m = estimate(by["solder_jig"]["shape"].val())
    ln_g, ln_m = estimate(by["liner_L"]["shape"].val())
    for sc in SCS:
        print(f"출력 어림 {sc}: 팩 한 벌 {est[sc][0]:.0f} g, {hm(est[sc][1])} (판 2장 한 번에 {hm(est[sc][2])})")
    print(f"측정 머리 {head_g:.0f} g {hm(head_m)} / 받침틀 {guide_g:.0f} g {hm(guide_m)} / 납땜 지그 {sj_g:.0f} g {hm(sj_m)}"
          f" / 덧판 1장 {ln_g:.0f} g {hm(ln_m)}")

    meshes, insts, counts = {}, [], {}
    for it in items:
        if it["key"] not in meshes:
            small = it["group"].startswith("w_") or it["key"] == "sj_wire"
            meshes[it["key"]] = mesh_blob(it["shape"].val(), 0.03 if small else 0.06, 0.5 if small else 0.35)
        bb = locs[it["name"]].BoundingBox()
        insts.append({"m": it["key"], "g": it["group"], "n": it["name"], "p": [round(v, 3) for v in it["pos"]],
                      "rx": it["rx"], "rz": it["rz"], "c": [round(v, 3) for v in it["color"]], "ex": it["ex"], "sc": it["sc"],
                      "bb": [round(v, 2) for v in (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)]})
        counts[it["group"]] = counts.get(it["group"], 0) + 1
    group_sc = {}
    for it in items:
        group_sc.setdefault(it["group"], set()).update(scenes(it["sc"]))
    groups = [{"id": g, "label": lab, "color": list(col), "shell": shell, "kind": kind, "count": counts.get(g, 0),
               "station": g in t.STATION, "off": False, "sc": sorted(group_sc.get(g, set(SCS))),
               "elec": g in ("cells", "ct_top", "ct_bot", "w_pack", "probes", "w_probe", "oldprobe")}
              for g, (lab, col, shell, kind) in t.GROUPS.items()]

    E, ZL, TH, ZC = t.EXPLODE, t.Z_LID, t.TOTAL_H, t.Z_CEIL
    pack = ["top", "lid", "body", "bottom"]
    jig_set = ["jig", "guide", "jigpins"]
    sj = t.SJ_POS
    c_scr, c2_scr, c3_scr = 4 + 4 + 8, 2 + 2, 2 + 1 + 4
    reqs = [
        ("R1", "18650 4셀 직렬 팩. R1이 셀을 넣고, R2가 뚜껑을 덮고, R3가 집어 분류한다", "확정"),
        ("R2", "3D 프린터(DP200 1대)로 뽑을 수 있는 것만 설계한다. 알루미늄 판은 있는 그대로 쓴다", "확정"),
        ("R3", "팩은 지그에 올린 채 컨베이어를 탄다. 측정 자리(스토퍼)에서 멈추면 실린더가 위에서 찍는다 (12-04 요청)", "이번 안"),
        ("R4", "전압 측정 단자는 팩 윗면에 두고, 측정 접점이 구멍으로 바로 닿게 한다 (12-04 요청)", "이번 안"),
        ("R5", "뚜껑은 자석으로 붙이고, 구조는 같은 폭으로 쌓는 상자를 따른다", "확정"),
        ("R6", "겉에 쓸데없이 들어간 부분을 두지 않는다", "확정"),
        ("R7", "셀 입구를 넓게 해서 로봇이 정확하지 않아도 들어가게 한다. 팩은 66 × 66", "확정"),
        ("R8", "측정 설비는 튼튼하고 대충 와도 측정된다. 로봇 · 컨베이어 오차는 설비 쪽 기구로 받아 준다", "확정"),
        ("R9", "배선 길을 홈으로 정하지 않는다. 부품끼리 겹치지 않고 우리가 할 수 있는 배선이어야 한다", "확정"),
        ("R10", "마감 12-22, 프린터 1대. 디자인 확정 전에는 목업만 만든다", "확정"),
        ("R11", "측정 접점은 대충 붙이고 바꾸기 쉬워야 한다", "확정"),
        ("R12", "접점은 넓은 판에 얹어 층 사이에 끼워 고정한다", "확정"),
        ("R13", "포고핀은 없다. 측정 접점이 팩 안 접점에 바로 닿게 한다 (팀 의견)", "확정"),
        ("R14", "조립이 더 쉬워야 한다 (12-04 요청 → C2)", "이번 안"),
        ("A1", "셀 길이 67.5 · 최대 지름 18.6 mm", "가정"),
        ("A8", f"측정 자리에 위아래로 움직이는 실린더가 있다(원래 HMI의 측정 스토퍼 · 실린더 하강/상승 · 하강단 신호). 로드 끝 나사 M8, 행정 {t.STROKE_MIN:.0f} mm 이상으로 가정", "미확인"),
        ("A9", "컨베이어: 벨트 2줄(40 · 틈 15) · 가이드 안쪽 105는 들은 값. 측정 자리 스토퍼 · 실린더 위치와 높이는 그림이 참고 형상", "미확인"),
        ("A5", f"5201 스프링을 {b.SPRING_FREE - t.PROBE_LEN:.1f} mm 눌렀을 때 힘 (2개 합이 팩을 들지 않으면 됨: 위에서 누르므로 문제 적음)", "미확인"),
        ("A10", f"C2 자석 압입 지름 Ø{t.MAG_PRESS_D} (시험 조각으로 확인)", "미확인"),
        ("R15", "자석이나 다른 힘에 뚜껑 방향이 틀어지지 않게, 위 2개 · 아래 2개가 엇갈려 끼워지는 가이드를 둔다 (12-04 팀 요청 → C3)", "이번 안"),
        ("R16", "셀을 넣을 때 본체 자석에 셀이 끌려가지 않게, 본체에는 자석 대신 철 조각을 넣고 자석은 뚜껑에만 둔다 (12-04 팀 요청)", "이번 안"),
        ("R17", "기존 측정 스테이션(2축 실린더 · 검은 브래킷 · 원뿔 스프링 2개 · 전압계)을 그대로 쓰고 팩을 맞춘다 (12-04 팀 결정)", "이번 안"),
        ("A11", f"기존 스프링 간격 {t.SPRING_PITCH:.0f} · 원뿔 Ø{2 * t.OLD_SPRING_R[0]:.1f} → Ø{2 * t.OLD_SPRING_R[1]:.0f} · 눌린 길이 {t.OLD_SPRING_LEN:.0f}, 스토퍼에서 스프링까지 거리, 컨베이어 가운데에서 어긋남 — 모두 사진 어림", "미확인"),
        ("A12", f"M5 너트 높이 {t.NUT5_H} (DIN 934). ISO 4032(4.7)를 사도 자리 깊이 {t.NUT_POCKET_D}라 들어감", "미확인"),
        ("A13", "뚜껑 자석 4개가 철 너트에 붙는 힘 > 셀 스프링 4개가 뚜껑을 밀어 올리는 힘 (시험으로 확인)", "미확인"),
        ("A14", "지그 위 팩 방향을 무엇이 잡는지 (받침틀은 네모라 네 방향 모두 들어감)", "미확인"),
    ]
    trace = [
        ("측정 단자를 윗면으로: 셀 방향은 v10 그대로, 잇는 짝만 바꿈 (위 A–D, 아래 A–B · D–C)", "R3 · R4", "기본"),
        (f"위 접점판: B · C 접점 위에 측정 구멍 Ø{t.TOP_PROBE_D} 2개", "R4 · R13", "기본"),
        (f"팩 바닥 = 아래 접점판 한 장 (두께 {t.BOT_T:.0f}). 바닥 배선 공간이 필요 없어 바닥 접시를 없앰", "R2 · R9", "기본"),
        ("본체 · 뚜껑 몸통 · 셀 깔때기 · 자석 자리는 v10과 같음", "R5 · R7", "기본"),
        (f"키 핀 Ø{t.KEY_D} (본체 윗면, 가운데에서 {t.KEY[1]:.1f} 비킴) + 뚜껑 밑면 구멍", "180° 덮으면 팩 전체 단락 → 막아야 함", "필수 · 안전"),
        (f"측정 머리: 팩 윗부분을 감싸는 네모 컵, 45° 입구 (±{t.HEAD_LEAD:.0f} mm 받아 줌)", "R8", "기본"),
        (f"머리 천장은 팩 위 {t.HEAD_GAP} mm에서 멈춤. 로드 나사 + 너트 2개로 높이 조절", "R8 (팩을 누르지 않음)", "기본"),
        ("돌림 막기: 머리 옆 귀가 가이드 봉 Ø8을 탐", "R8 (로드 하나는 돈다)", "기본 · 실린더가 가이드형이면 뺌"),
        ("측정 접점 = 남는 5201 2개, 머리 천장 자리에 붙이고 전선은 위로", "R11 · R13", "기본"),
        ("지그 받침틀: v10과 같음", "R2 · R3", "기본"),
        ("C2: 비대칭 정렬 핀 (바닥 ↔ 본체, 뚜껑 몸통 ↔ 위 접점판)", "R14 · 판을 돌려 끼우면 단락", "C2"),
        (f"C2: 나사 {c_scr} → {c2_scr}개, 자석은 압입 + 순간접착제", "R14", "C2"),
        ("C2: 접점 짝 납땜 지그 (세 짝 모두 같은 모양)", "R14 · R9", "C2 · 공구"),
        (f"C3: 엇갈림 가이드 — 본체 윗면 돌기 2(동 · 남) ↔ 뚜껑 밑면 돌기 2(서 · 북), 서로 상대 구멍에 끼움. Ø{t.LG_D:.0f} × {t.LG_H}",
         "R15 · 180° 덮으면 팩 전체 단락", "C3 · 안전"),
        ("C3: 키 핀을 없앰 (가이드가 대신 막음)", "R15", "C3"),
        (f"C3: 본체 = M5 철 너트 4개 (깊이 {t.NUT_POCKET_D} 자리에 넣고 판으로 눌러 윗면 맞춤 + 순간접착제), 뚜껑 = 자석 4개 + M3×{t.MAGSCREW_L:.0f} 접시머리",
         "R16", "C3"),
        ("C3: 뚜껑 몸통 ↔ 위 접점판 = 가운데 나사 1개 + 핀 2개 (변 가운데는 가이드 자리)", "R14 · R15", "C3"),
        (f"C3: 측정 구멍 입구 {t.PROBE_FUN['c3']} (Ø{t.TOP_PROBE_D} → Ø{t.TOP_PROBE_D + 2 * t.PROBE_FUN['c3']:.0f})", "R17 · R8", "C3"),
        (f"C3: 측정 자리 컨베이어 가이드 안쪽에 폭 맞춤 덧판 2장 (지그 좌우 ±{off_rail:.1f} → ±{off_liner:.1f})", "R17 · R8 (보정은 설비 쪽)", "C3 · 설비"),
        ("C3: 컨베이어 흐름을 B · C 줄과 직각으로 (기존 스프링 두 개가 흐름을 가로질러 놓인 것으로 봄)", "R17", "C3 · 사진 어림"),
    ]
    removed = [
        "바닥 접시(배선 공간) → 필요 없어짐. 팩 출력 부품 5 → 4개, 높이 89.8 → 85.3",
        "측정 안착대 · 측정 받침 · 날개 받침 → 측정 머리 1개",
        "R3가 팩만 들어 안착대에 놓고 다시 집는 동작",
        "아래 접점 탭 꺾기와 탭 슬롯 → 평평한 짝 자리 (위 접점판과 같은 방식)",
        "자석 극을 대각선끼리 다르게 두기 → 극은 모두 같게, 방향은 키 핀이 잡음",
        "C3: 출력 측정 머리 · 가이드 봉 → 기존 스테이션 그대로",
        "C3: 본체 자석 4개 · 키 핀 → 철 너트 4개 · 엇갈림 가이드",
    ]
    stages = [
        "조건표 확인 (끝)",
        "고르기: 바닥 측정(v10) / 위에서 측정(C · C2 · C3) — 지금 여기",
        "실측: 기존 스프링 간격 · 위치 · 높이, 산 너트 높이, 셀 지름",
        "시험 조각 출력: 가이드 끼움 · 너트 자리 · 뚜껑 붙는 힘(스프링 4개를 이기는지) · 측정 구멍",
        "한 벌 출력: 팩 1개 + 덧판 2장을 라인에서 한 바퀴",
        "수량 출력",
    ]
    hd_g, hd_m = head_g, head_m
    vs = [
        ("", "v10 (바닥 측정)", "C (위에서 측정)", "C2 (C + 조립 개선)", "C3 (C2 + 팀 요청)"),
        ("측정 위치", "팩 밑면 구멍, 안착대에 놓고", "팩 윗면 구멍, 컨베이어 위 측정 자리", "C와 같음", "C와 같음 (기존 스테이션 스프링이 구멍으로)"),
        ("로봇 동작", "R3가 팩을 안착대로 옮겼다가 다시 집음", "옮기지 않음 (측정 뒤 R3가 바로 분류)", "C와 같음", "C와 같음"),
        ("측정 설비 출력", "안착대 + 받침 2개 (약 9시간)", f"측정 머리 1개 (약 {hd_g:.0f} g · {hm(hd_m)})", f"C와 같음 + 납땜 지그 ({hm(sj_m)})",
         f"기존 머리 그대로 + 폭 맞춤 덧판 2장 (약 {hm(2 * ln_m)}) + 납땜 지그"),
        ("팩 출력 부품 · 높이", "5개 · 89.8", f"4개 · {t.TOTAL_H:.1f}", f"4개 · {t.TOTAL_H:.1f}", f"4개 · {t.TOTAL_H:.1f}"),
        ("팩 한 벌 출력 어림", "약 19시간 40분", f"약 {hm(est['c'][1])}", f"약 {hm(est['c2'][1])}", f"약 {hm(est['c3'][1])}"),
        ("나사 (팩 하나)", "16 (바닥 4 · 뚜껑 4 · 자석 8)", f"{c_scr} (같음)", f"{c2_scr} (바닥 2 · 뚜껑 2, 자석 압입)",
         f"{c3_scr} (바닥 2 · 뚜껑 1 · 뚜껑 자석 4)"),
        ("셀 넣을 때 자석", "본체 자석이 셀을 끌 수 있음", "같음", "같음", "본체에 자석 없음 (철 너트)"),
        ("납땜 (팩 하나)", "6곳", "6곳", "6곳 (지그에 놓고)", "6곳 (지그에 놓고)"),
        ("오조립 막기", "자석 극 (뚜껑 90°만)", "키 핀 (뚜껑 방향)", "키 핀 + 비대칭 핀 (판 방향까지)", "엇갈림 가이드 (뚜껑 방향) + 비대칭 핀 (판 방향)"),
        ("높이 오차", "받침 밑에 얇은 판", f"스프링이 −{press_lo:.1f} ~ +{t.HEAD_GAP} mm 받음", "C와 같음", "기존 스프링 나사의 너트로 맞춤"),
        ("모르는 값", "5201 힘 · 클립 치수", "실린더 로드 나사 · 행정, 측정 자리 높이", "C + 자석 압입 지름",
         "기존 스프링 간격 · 위치, 뚜껑 붙는 힘, 너트 높이"),
    ]
    asm = [
        ("", "C", "C2", "C3"),
        ("바닥 붙이기", "나사 4개, 구멍을 맞추며 돌려 봄", "핀 2개가 자리를 잡고 나사 2개", "C2와 같음"),
        ("뚜껑 두 장", "나사 4개, 방향은 눈으로 맞춤", "핀 2개(한 방향만 들어감) + 나사 2개", "핀 2개 + 가운데 나사 1개"),
        ("자석 · 철", "자석 나사 8개, 극 확인", "압입 + 순간접착제. 뚜껑 자석을 본체 자석에 붙여 둔 채 뚜껑을 눌러 끼우면 극이 저절로 맞음",
         "뚜껑에만 자석 4개를 나사로. 본체는 너트를 자리에 넣고 판으로 눌러 맞춘 뒤 순간접착제. 극을 맞출 필요 없음"),
        ("뚜껑 덮기 (R2)", "키 핀 Ø3.5가 구멍을 찾음", "C와 같음", f"Ø{t.LG_D:.0f} 돌기 4개가 먼저 자리를 잡음. 방향이 틀리면 돌기끼리 부딪혀 {t.LG_H} mm 뜸"),
        ("접점 짝 납땜 (3짝)", "손으로 간격 26을 맞추며", "지그에 놓고 (세 짝 모두 같은 지그)", "C2와 같음"),
        ("판을 돌려 끼우는 실수", "가능 — 위 접점판을 90° 돌리면 셀 2개 단락", "핀이 막음", "핀이 막음"),
        ("다시 분해", "쉬움", "나사 · 판은 쉬움, 자석은 빼기 어려움", "나사 · 판 · 자석은 쉬움, 너트는 접착이라 빼기 어려움"),
        ("팩 하나 조립 어림", "처음 40분 · 익숙해지면 20분", "처음 30분 · 익숙해지면 12분", "C2와 비슷 (자석 나사 4개가 늘고 극 맞추기는 없어짐)"),
    ]
    comp = [
        ("지그 위에 팩 올리기", f"좌우 · 앞뒤 ±{b.GUIDE_LEAD:.0f} mm", "받침틀 벽의 비스듬한 안쪽 면 (v10과 같음)"),
        ("R1 셀 넣기", "좌우 · 앞뒤 약 ±3 mm", f"본체 입구 깔때기 Ø{b.HOLE_D + 2 * b.FUN_R:.1f} → Ø{b.HOLE_D:.1f}"),
        ("R2 뚜껑 덮기", "좌우 · 앞뒤 약 ±2 mm", f"뚜껑 셀 홈 깔때기가 먼저 잡고, 키 구멍 입구 Ø{t.KEY_HOLE + 2 * t.KEY_FUN:.1f}이 핀을 받음"),
        ("컨베이어 정지 위치", f"좌우 · 앞뒤 ±{t.HEAD_LEAD:.0f} mm", "측정 머리 컵의 45° 입구가 팩을 가운데로 밀어 줌 (지그째 벨트 위에서 미끄러짐)"),
        ("측정 접점 ↔ 윗면 구멍", f"한쪽 {gap_hole:.1f} mm", "머리 컵이 팩을 ±0.4로 잡은 뒤 스프링이 구멍에 들어감"),
        ("높이", f"−{press_lo:.1f} ~ +{t.HEAD_GAP} mm", f"스프링 {b.SPRING_FREE - t.PROBE_LEN:.1f} mm 눌림. 실린더 끝에서 천장이 팩 위 {t.HEAD_GAP} mm"),
        ("C3 R2 뚜껑 덮기", f"좌우 · 앞뒤 약 ±{t.LG_FUN + (t.LG_HOLE - t.LG_D) / 2:.1f} mm (가이드)",
         f"셀 홈 깔때기가 먼저 잡고, 가이드 구멍 입구 Ø{t.LG_HOLE + 2 * t.LG_FUN:.1f} + 돌기 끝 모따기 {t.LG_TIP}"),
        ("C3 컨베이어 좌우 (지그 98, 가이드 105)", f"±{off_rail:.1f} → ±{off_liner:.1f} mm", "측정 자리에서만 덧판이 지그를 가운데로 (들어오는 쪽 20 mm는 비스듬)"),
        ("C3 기존 스프링 ↔ 윗면 구멍", f"허용 {fit_c3:.2f} mm", f"어긋남 합 {off_l:.1f} = 간격 차 {off_pitch:.1f} + 받침틀 {off_guide:.1f} + 덧판 {off_liner:.1f} (흐름 방향은 스토퍼가 정함)"),
    ]
    live = {sc: [r for r in nets[sc] if r[1] in t.NETS] for sc in SCS}
    pm = min(r[2] for r in nets["c"] if {r[0], r[1]} == {"P+ (C 위 · 측정 접점)", "P− (B 위 · 측정 접점)"})
    cyl_d = min(r[2] for r in nets["c"] if r[1] == "실린더 · 너트 · 가이드 봉")
    pm3 = min(r[2] for r in nets["c3"] if {r[0], r[1]} == {"P+ (C 위 · 측정 접점)", "P− (B 위 · 측정 접점)"})
    nut_d = min(r[2] for r in nets["c3"] if r[1] == "C3 철 너트 M5")
    checks = [
        ("출력 부품 · 지그와 다른 부품이 겹치는 곳", "없음" if not hits else f"{len(hits)}곳", f"C · C2 · C3 각각, 전선 포함 {pairs}쌍"),
        ("C3 엇갈림 가이드: 90° · 180° · 270° 돌려 덮으면", "모두 걸림" if g_ok else "확인 필요",
         f"돌기끼리 {grej[90][0]} · {grej[180][0]} · {grej[270][0]}곳 부딪혀 {t.LG_H} mm 뜸. 비켜 가려면 옆으로 {t.LG_D:.0f} mm 밀려야 하는데 셀이 뚜껑 홈 안이라 ±{play_cell:.1f}까지만"),
        ("C3 가이드 구멍 ↔ 셀 홈 깔때기 (뚜껑 / 본체)", f"{gw_lid:.1f} / {gw_body:.1f} mm", f"면에서 가장 얇은 곳, 안으로 갈수록 두꺼워짐. 바깥 면까지 {gw_out:.1f}"),
        ("C3 너트 자리 벽 (바깥 면 / 셀 깔때기)", f"{nw_out:.1f} / {nw_cell:.1f} mm", "평평한 면이 셀 쪽을 보게 돌려 둠"),
        ("C3 기존 스프링이 윗면 구멍에 들어가는 여유", f"{fit_c3:.2f} mm" + (" ≥ " if fit_c3 >= off_l else " < ") + f"{off_l:.1f}",
         f"덧판이 없으면 어긋남 {off_n:.1f} → 구멍을 벗어남. 입구가 C2처럼 0.6이면 여유 {fit_c2:.2f}"),
        ("C3 기존 머리 (스프링 고리) ↔ 팩 윗면", f"{ring_gap:.1f} mm", "스프링 말고는 팩에 닿지 않음 (사진 어림 형상)"),
        ("C3 P+ ↔ P−", f"{pm3:.1f} mm", "기존 스프링 · 나사 포함"),
        ("C3 철 너트 ↔ 전기 부품", f"{nut_d:.1f} mm", "너트는 어느 접점과도 안 닿음"),
        ("C3 덧판 ↔ 지그 (한쪽)", f"{off_liner:.1f} mm", "덧판 두께 " + f"{t.LINER_T:.1f}"),
        ("측정 스프링 ↔ 윗면 구멍 (한쪽)", f"{gap_hole:.1f} mm", "윗면 높이에서"),
        ("측정 머리 천장 ↔ 팩 윗면", f"{t.HEAD_GAP} mm", "실린더 끝까지 내려왔을 때"),
        ("측정 머리 컵 ↔ 팩 옆면 (한쪽)", f"{(t.HEAD_IN - b.BODY) / 2:.1f} mm", f"컵 곧은 구간 {t.HEAD_STRAIGHT - t.HEAD_GAP:.1f} mm가 팩을 잡음"),
        ("P+ ↔ P− 가장 가까운 곳", f"{pm:.1f} mm", "측정 접점 · 전선 포함"),
        ("전기가 다른 묶음끼리 가장 가까운 곳 (C)", f"{live['c'][0][2]:.1f} mm", f"{live['c'][0][0]} ↔ {live['c'][0][1]}"),
        ("측정 접점 ↔ 실린더 로드 너트", f"{cyl_d:.1f} mm", "머리의 플라스틱 벽을 사이에 둠"),
        ("아래 잇는 선 ↔ 아래 접점판", f"{gap_wbot:.1f} mm", "잇는 선 자리 안"),
        ("뚜껑 잇는 선 ↔ 위 접점판", f"{gap_wtop:.1f} mm", "잇는 선 자리 안"),
        ("셀 어깨 ↔ 뚜껑 턱", f"{gap_ledge:.1f} mm", "+ 위 셀 (A · C)"),
        ("키 핀: 돌려 덮었을 때 구멍과 어긋남", f"{kd:.1f} mm", f"{kneed:.1f} mm보다 크면 걸림 → 90° · 180° · 270° 모두 걸림"),
        ("키 구멍 ↔ 뚜껑 셀 홈 깔때기 (밑면)", f"{kw:.1f} mm", "가장 얇은 곳, 안으로 갈수록 두꺼워짐"),
        ("C2 정렬 핀: 판을 돌려 끼울 수 있나", "막힘" if rej_bot and rej_lid else "확인 필요", "바닥 · 뚜껑 모두 90° · 180° · 270°"),
    ]
    dims = [
        ("팩 외곽 (네 부품이 같은 폭)", f"{b.BODY:.0f} × {b.BODY:.0f}, R{b.EDGE_R:.0f}"),
        ("높이: 아래 접점판 / 본체", f"{t.BOT_T:.0f} / {t.BODY_H:.2f}"),
        ("높이: 뚜껑 몸통 + 위 접점판", f"{b.LID_CAP} + {b.TOP_T}"),
        ("팩 높이 / 지그 위에 올렸을 때", f"{t.TOTAL_H:.2f} / {t.TOTAL_H + b.JIG_T:.2f}"),
        ("윗면 측정 구멍 (P+ = C, P− = B)", f"Ø{t.TOP_PROBE_D}, 접점 뒷면까지 {t.BACK_DEPTH:.1f}"),
        ("키 핀 / 뚜껑 키 구멍", f"Ø{t.KEY_D} × {t.KEY_H} / Ø{t.KEY_HOLE} 깊이 {t.KEY_HOLE_D}"),
        ("C2 정렬 핀 / 구멍", f"Ø{t.PIN_D:.0f} × {t.PIN_H:.0f} / Ø{t.PIN_HOLE}"),
        ("측정 머리 (출력)", f"{t.HEAD_OUT:.0f} × {t.HEAD_OUT:.0f} × {t.HEAD_H:.0f} + 귀, 안쪽 {t.HEAD_IN:.1f}"),
        ("측정 머리 입구 / 곧은 구간", f"45° {t.HEAD_LEAD:.0f} mm / {t.HEAD_STRAIGHT:.0f} mm"),
        ("측정 스프링 (5201)", f"자유 {b.SPRING_FREE} → 눌림 {t.PROBE_LEN:.0f} ({b.SPRING_FREE - t.PROBE_LEN:.1f} 눌림)"),
        ("실린더 행정 (최소)", f"{t.STROKE_MIN:.1f} (올렸을 때 머리 밑이 팩 위 10 mm)"),
        ("고정 나사 (C / C2)", "M3×10 접시머리 4 + M3×10 4 + 자석 나사 8 / M3×10 접시머리 2 + M3×10 2"),
        ("C2 납땜 지그 (출력)", f"{2 * h + 20:.0f} × 24 × {t.SJ_T:.0f}"),
        ("출력 어림: C 팩 한 벌 (4개 따로)", f"약 {est['c'][0]:.0f} g · {hm(est['c'][1])}"),
        ("출력 어림: C2 팩 한 벌 (4개 따로)", f"약 {est['c2'][0]:.0f} g · {hm(est['c2'][1])}"),
        ("출력 어림: 팩 한 벌 (납작한 판 2장을 한 번에)", f"C 약 {hm(est['c'][2])} · C2 약 {hm(est['c2'][2])}"),
        ("출력 어림: 측정 머리", f"약 {hd_g:.0f} g · {hm(hd_m)}"),
        ("출력 어림: 받침틀 · 납땜 지그", f"약 {hm(guide_m)} · {hm(sj_m)}"),
        ("C3 엇갈림 가이드 돌기 / 구멍", f"Ø{t.LG_D:.0f} × {t.LG_H} (끝 모따기 {t.LG_TIP}) / Ø{t.LG_HOLE} 깊이 {t.LG_HOLE_D:.0f}, 입구 {t.LG_FUN}"),
        ("C3 가이드 자리", f"변 가운데 ±{b.MAG_POS}: 본체 돌기 동 · 남, 뚜껑 돌기 서 · 북"),
        ("C3 철 조각 / 자리", f"M5 육각너트 맞변 {t.NUT5_AF:.0f}, 높이 {t.NUT5_H}~4.7 / 맞변 {t.NUT_POCKET_AF} 깊이 {t.NUT_POCKET_D:.0f}"),
        ("C3 뚜껑 자석 고정", f"접시 구멍 자석 Ø8×3 4개 + M3×{t.MAGSCREW_L:.0f} 접시머리 4개"),
        ("C3 측정 구멍", f"Ø{t.TOP_PROBE_D}, 입구 Ø{t.TOP_PROBE_D + 2 * t.PROBE_FUN['c3']:.0f}"),
        ("C3 기존 스프링 (사진 어림)", f"간격 {t.SPRING_PITCH:.0f}, 원뿔 Ø{2 * t.OLD_SPRING_R[0]:.1f} → Ø{2 * t.OLD_SPRING_R[1]:.0f}, 눌렸을 때 {t.OLD_SPRING_LEN:.0f}"),
        ("C3 폭 맞춤 덧판 (출력 2장)", f"{t.LINER_X1 - t.LINER_X0:.0f} × {t.LINER_T:.1f} × {t.LINER_Z[1] - t.LINER_Z[0]:.0f}, 안쪽 간격 {t.LINER_IN:.1f}"),
        ("고정 나사 (C3)", f"M3×10 접시머리 2 + M3×10 1 + M3×{t.MAGSCREW_L:.0f} 접시머리 4"),
        ("출력 어림: C3 팩 한 벌 (4개 따로)", f"약 {est['c3'][0]:.0f} g · {hm(est['c3'][1])}"),
        ("출력 어림: C3 덧판 2장", f"약 {2 * ln_g:.0f} g · {hm(2 * ln_m)}"),
    ]

    sec_x = {"axis": "x", "val": h, "flip": False}
    points = [
        {"id": 1, "cat": "design", "label": "1", "scene": "c", "title": "측정 자리: 지그에 올린 채 위에서 찍음",
         "pos": [0, -t.HEAD_OUT / 2, ZC + 6], "ex": E["head"], "hi": ["head"],
         "desc": f"팩은 지그에 올린 채 컨베이어를 타고 스토퍼에서 멈춥니다. 실린더가 측정 머리를 내리면 머리 안 스프링 접점 2개가 팩 윗면 구멍으로 들어가 직렬 양 끝(P+ = C 위, P− = B 위)에 닿습니다. R3가 팩을 다른 곳으로 옮겼다 다시 집을 필요가 없습니다. 측정이 끝나면 머리를 올리고 R3가 바로 분류합니다. 컨베이어 · 실린더는 크기를 모르는 참고 형상입니다. (조건 R3 · R4)",
         "show": None, "cam": {"yaw": -36, "pitch": 16, "dist": 640, "target": [0, 0, 95]}},
        {"id": 2, "cat": "design", "label": "2", "scene": "c", "title": "단면: 스프링이 윗면 구멍으로 내려감",
         "pos": [h, h, TH], "ex": E["top"], "hi": ["probes", "top"],
         "desc": f"셀 B · C를 지나는 단면입니다. 머리 천장은 팩 윗면에서 {t.HEAD_GAP} mm 떠서 멈추고, 천장에 붙인 5201 스프링이 Ø{t.TOP_PROBE_D} 구멍으로 {t.BACK_DEPTH:.1f} mm 내려가 B · C 위 접점의 뒷면을 {b.SPRING_FREE - t.PROBE_LEN:.1f} mm 누릅니다. 팩 높이가 {press_lo:.1f} mm 낮거나 {t.HEAD_GAP} mm 높아도 닿습니다. 실린더 힘은 팩에 실리지 않습니다. (조건 R4 · R8 · R13)",
         "show": ["head", "probes", "w_probe", "top", "lid", "ct_top", "cells", "body", "bottom", "ct_bot", "magnets"] + jig_set,
         "clip": sec_x, "cam": {"yaw": -90, "pitch": 4, "dist": 165, "target": [h, 0, TH - 2]}},
        {"id": 3, "cat": "design", "label": "3", "scene": "c", "title": "위 접점판: 측정 구멍 2개",
         "pos": [h, -h, TH], "ex": E["top"], "hi": ["top"],
         "desc": f"윗면에 B · C 접점 위로 Ø{t.TOP_PROBE_D} 구멍 2개만 있습니다. 구멍보다 접점 판(11.2 × 12)이 넓어서 셀이 밀어 올려도 접점은 판에 받쳐집니다. 그 밖의 겉면은 평면 그대로입니다. A–D 짝은 v10의 왼쪽 짝과 같은 자리입니다. (조건 R4 · R6 · R12)",
         "show": pack + ["ct_top", "w_pack", "magnets", "cells"], "cam": {"yaw": -24, "pitch": 58, "dist": 290, "target": [0, 0, TH - 12]}},
        {"id": 4, "cat": "design", "label": "4", "scene": "c", "title": "측정 머리 아래: 네모 컵 + 45° 입구",
         "pos": [-t.HEAD_IN / 2, -t.HEAD_IN / 2, ZC - 11], "ex": E["head"], "hi": ["head"],
         "desc": f"머리 아래쪽은 팩 윗부분을 감싸는 네모 컵입니다. 입구가 45°로 {t.HEAD_LEAD:.0f} mm 벌어져 있어 컨베이어가 ±{t.HEAD_LEAD:.0f} mm 어긋나게 멈춰도 내려오면서 팩을(지그째) 가운데로 밀어 줍니다. 그 뒤 곧은 구간이 팩을 한쪽 {(t.HEAD_IN - b.BODY) / 2:.1f} mm로 잡아 스프링이 구멍에 들어갑니다. 천장에 접점 자리 2개, 전선 구멍 2개, 가운데 너트 자리가 있습니다. (조건 R8)",
         "show": ["head", "probes", "w_probe"], "cam": {"yaw": -30, "pitch": -52, "dist": 300, "target": [0, 0, ZC]}},
        {"id": 5, "cat": "design", "label": "5", "scene": "c", "title": "높이 조절 · 돌림 막기",
         "pos": [t.EAR_X, 0, ZC + t.HEAD_TOP], "ex": E["head"], "hi": ["head", "cylinder"],
         "desc": f"머리는 실린더 로드 끝 나사(M8 가정)에 너트 두 개로 물립니다. 너트를 돌려 실린더가 끝까지 내려왔을 때 천장이 팩 위 {t.HEAD_GAP} mm가 되게 맞춥니다. 로드 하나로는 머리가 돌 수 있어서 옆 귀가 가이드 봉(Ø8)을 탑니다. 실린더가 가이드 붙은 형식이면 귀는 빼도 됩니다. 실린더 · 봉 · 너트는 참고 형상입니다. (조건 R8, 가정 A8)",
         "show": ["head", "cylinder", "probes", "w_probe"] + pack, "cam": {"yaw": -56, "pitch": 14, "dist": 420, "target": [0, 0, ZC + 40]}},
        {"id": 6, "cat": "design", "label": "6", "scene": "c", "title": "뚜껑 방향 키 핀",
         "pos": [t.KEY[0], t.KEY[1], ZL + t.KEY_H], "ex": E["body"], "hi": ["body"],
         "desc": f"이 배치에서는 뚜껑을 180° 돌려 덮으면 A–D 짝이 C–B 자리로 가서 P+와 P−가 바로 이어집니다(팩 전체 단락). 90° · 270°도 셀 두 개가 단락됩니다. 자석 극으로는 세 방향을 모두 막을 수 없어서, 본체 윗면 가운데에서 {t.KEY[1]:.1f} mm 비킨 자리에 키 핀(Ø{t.KEY_D} × {t.KEY_H})을 두었습니다. 다른 방향으로 덮으면 핀이 뚜껑 밑면에 걸려 {t.KEY_H} mm 뜹니다. 자석 극은 모두 같게 둡니다. (안전)",
         "show": ["body", "magnets", "bottom"] + jig_set, "cam": {"yaw": -24, "pitch": 56, "dist": 210, "target": [0, 0, ZL - 6]}},
        {"id": 7, "cat": "design", "label": "7", "scene": "c", "title": "팩 바닥 = 아래 접점판 한 장",
         "pos": [-24, -24, t.BOT_T], "ex": E["bottom"], "hi": ["bottom"],
         "desc": f"측정을 위에서 하니 바닥에 배선 공간이 필요 없어 바닥 접시를 없앴습니다. 두께 {t.BOT_T:.0f} mm 판 한 장 윗면에 A–B, D–C 짝 자리가 있고, 잇는 선은 짝 자리 가운데 홈에 들어갑니다. 탭을 꺾지 않습니다. 밑면은 평면이고 접시머리 나사 머리만 1 mm 묻힙니다. 판을 반투명으로 보여 줍니다. (조건 R2 · R9 · R12)",
         "show": ["bottom", "ct_bot", "w_pack", "screws"], "xray": True, "cam": {"yaw": -28, "pitch": 40, "dist": 210, "target": [0, 0, 3]}},
        {"id": 8, "cat": "design", "label": "8", "scene": "c", "title": "셀 방향은 v10 그대로, 잇는 짝만 바뀜",
         "pos": [0, 0, 48], "ex": E["cell"], "hi": ["ct_top", "ct_bot"],
         "desc": "셀 방향(A · C가 + 위, B · D가 − 위)은 v10과 같아서 R1 셀 넣기 프로그램을 바꾸지 않습니다. 바뀐 것은 짝입니다. 위: A–D 짝(v10 그대로) + B · C 단독, 아래: A–B, D–C 짝. 직렬 순서는 C → D → A → B이고 양 끝이 모두 위로 옵니다.",
         "show": ["cells", "ct_top", "ct_bot", "w_pack", "probes", "w_probe"], "cam": {"yaw": -36, "pitch": 18, "dist": 330, "target": [0, 0, 52]}},
        {"id": 9, "cat": "design", "label": "9", "scene": "c2", "title": "C2: 비대칭 정렬 핀",
         "pos": [t.C2_BOT_PINS[0][0], t.C2_BOT_PINS[0][1], t.BOT_T + t.PIN_H], "ex": E["bottom"], "hi": ["bottom", "body", "lid", "top"],
         "desc": f"아래 접점판 윗면과 위 접점판 아랫면에 Ø{t.PIN_D:.0f} 핀이 2개씩 있고, 본체 밑면 · 뚜껑 몸통 윗면에 맞는 구멍이 있습니다(핀은 모두 출력할 때 위를 향함). 핀 자리를 일부러 비대칭으로 둬서 판이 한 방향으로만 끼워집니다. C에서는 위 접점판을 뚜껑 몸통에 90° 돌려 조이면 셀 두 개가 단락되는데(v10도 같음), C2에서는 핀이 막습니다. 핀이 자리를 잡아 주니 나사 구멍을 맞추느라 돌려 볼 필요도 없습니다. (조건 R14 · 안전)",
         "show": pack + ["screws", "screws_lid", "magnets"], "explode": 55, "cam": {"yaw": -32, "pitch": 18, "dist": 460, "target": [0, 0, 70]}},
        {"id": 10, "cat": "design", "label": "10", "scene": "c2", "title": f"C2: 나사 {c_scr} → {c2_scr}개",
         "pos": [b.MAG_POS, 0, ZL + 5], "ex": E["lid"], "hi": ["screws", "screws_lid"],
         "desc": f"바닥은 대각선 2개, 뚜껑 두 장은 2개만 조입니다(핀이 나머지를 잡음). 자석은 나사 없이 Ø{t.MAG_PRESS_D} 자리에 눌러 넣고 순간접착제로 고정합니다. 본체 자석 4개를 같은 면이 위로 오게 넣은 뒤, 뚜껑 자석을 본체 자석 위에 하나씩 붙여 두고 뚜껑을 눌러 끼우면 극이 저절로 맞습니다. 자석은 다시 빼기 어렵습니다. (조건 R14, 가정 A10)",
         "show": pack + ["screws", "screws_lid", "magnets"], "xray": True, "cam": {"yaw": -36, "pitch": 20, "dist": 300, "target": [0, 0, 44]}},
        {"id": 11, "cat": "design", "label": "11", "scene": "c2", "title": "C2 공구: 접점 짝 납땜 지그",
         "pos": [sj[0], sj[1], t.SJ_T], "ex": 0, "hi": ["tool"],
         "desc": f"팩 안 세 짝(A–D, A–B, D–C)은 모두 스프링 하나 + 버튼 하나를 간격 {b.PITCH:.0f}로 잇는 같은 모양입니다. 지그에 두 접점을 앞면이 아래로 가게 놓으면 탭 끝 구멍이 맞춰지고, 잇는 선을 얹어 납땜하면 됩니다. 가운데 창으로 선 다리가 빠지고 인두 열이 덜 전해집니다. 출력 30분 남짓. (조건 R14 · R9)",
         "show": ["tool"], "cam": {"yaw": -28, "pitch": 48, "dist": 150, "target": [sj[0], sj[1], t.SJ_T - 3]}},
        {"id": 12, "cat": "design", "label": "12", "scene": "c3", "title": "C3: 엇갈림 가이드 (위 2 · 아래 2)",
         "pos": [b.MAG_POS, 0, ZL + t.LG_H], "ex": E["body"], "hi": ["body", "lid"],
         "desc": f"본체 윗면에 돌기 2개(동 · 남), 뚜껑 몸통 밑면에 돌기 2개(서 · 북)가 있고 각자 상대 쪽 구멍에 들어갑니다. 돌기를 이웃한 두 변에 둔 이유: 마주 보는 변에 두면 180° 돌려도 돌기가 구멍에 그대로 들어가서, 팩 전체가 단락되는 180°를 막지 못합니다. 이웃한 변에 두면 90° · 180° · 270° 어느 쪽으로 돌려도 뚜껑 돌기가 본체 돌기 위에 얹혀 {t.LG_H} mm 뜹니다. 자석은 어느 방향이든 붙으려 하지만 돌기끼리 부딪혀 붙지 못하고, 셀이 뚜껑 홈 안에 있어 옆으로 ±{play_cell:.1f} mm밖에 못 움직이니 돌기가 비켜 가지 못합니다. 돌기 Ø{t.LG_D:.0f}은 키 핀(Ø{t.KEY_D})보다 굵어 R2가 덮을 때 먼저 자리를 잡아 줍니다. 그림은 뚜껑을 들어 올려 보여 줍니다. (조건 R15 · 안전)",
         "show": ["body", "lid", "steel", "magnets", "screws_lid", "cells"], "explode": 45,
         "cam": {"yaw": -38, "pitch": 14, "dist": 260, "target": [0, 0, ZL + 12]}},
        {"id": 13, "cat": "design", "label": "13", "scene": "c3", "title": "C3: 본체는 철 너트, 자석은 뚜껑에만",
         "pos": [b.MAG_POS, b.MAG_POS, ZL], "ex": E["mag_body"], "hi": ["steel", "magnets"],
         "desc": f"R1이 셀을 넣을 때 본체 자석이 셀(철 캔)을 끌어당기던 문제를 없애려고, 본체 모서리 4곳에 자석 대신 M5 육각너트(강 · 아연도금)를 넣습니다. 너트 맞변 8이 자석 Ø8과 같은 크기입니다. 자리는 깊이 {t.NUT_POCKET_D:.0f}으로 파 두고, 너트를 넣은 뒤 자 같은 평평한 판으로 눌러 윗면과 맞추고 틈에 순간접착제를 흘립니다. 너트 높이가 4.0이든 4.7이든 들어갑니다. 뚜껑에는 접시 구멍 자석 4개를 M3×{t.MAGSCREW_L:.0f} 접시머리로 고정하고, 극은 맞출 필요가 없습니다. 스테인리스(SUS) 너트는 자석에 거의 붙지 않으니 쓰면 안 됩니다. 자석–철은 자석–자석보다 붙는 힘이 약할 수 있어서 셀 스프링 4개를 이기는지 시험해야 합니다. (조건 R16, 가정 A12 · A13)",
         "show": ["body", "steel", "magnets", "screws_lid", "lid"], "xray": True, "explode": 30,
         "cam": {"yaw": -30, "pitch": 30, "dist": 230, "target": [16, 16, ZL + 6]}},
        {"id": 14, "cat": "design", "label": "14", "scene": "c3", "title": "C3 단면: 기존 스프링이 윗면 구멍으로",
         "pos": [h, t.SPRING_PITCH / 2, TH], "ex": E["top"], "hi": ["oldprobe", "top"],
         "desc": f"셀 B · C를 지나는 단면입니다. 기존 브래킷의 원뿔 스프링 두 개(간격 약 {t.SPRING_PITCH:.0f}, 사진 어림)가 윗면 구멍으로 {t.BACK_DEPTH:.1f} mm 내려가 B · C 위 접점 뒷면에 닿습니다. 팩 구멍 간격은 셀 간격 {b.PITCH:.0f}이라 스프링 간격이 {t.SPRING_PITCH:.0f}이면 한쪽 {off_pitch:.1f}씩 어긋납니다. 구멍 입구를 {t.PROBE_FUN['c3']} mm 넓혀(Ø{t.TOP_PROBE_D + 2 * t.PROBE_FUN['c3']:.0f}) 원뿔이 들어가는 여유를 {fit_c3:.2f} mm로 늘렸고, 어긋남 합(간격 차 · 받침틀 · 덧판)은 {off_l:.1f} mm입니다. 스프링 높이는 브래킷 나사의 너트로 맞춥니다. 머리의 다른 부분은 팩 위 {ring_gap:.1f} mm에서 멈춥니다. 브래킷 · 실린더 · 전압계는 사진으로 어림한 참고 형상입니다. (조건 R17, 가정 A11)",
         "show": ["oldprobe", "oldhead", "top", "lid", "ct_top", "cells", "body", "steel", "magnets"],
         "clip": sec_x, "cam": {"yaw": -90, "pitch": 4, "dist": 170, "target": [h, 0, TH - 2]}},
        {"id": 15, "cat": "design", "label": "15", "scene": "c3", "title": "C3: 측정 자리 폭 맞춤 덧판",
         "pos": [t.LINER_X0 + t.LINER_LEAD, t.LINER_IN / 2, t.LINER_Z[1]], "ex": E["liner"], "hi": ["liner"],
         "desc": f"지그(98)는 컨베이어 가이드 안쪽(105) 사이에서 좌우로 ±{off_rail:.1f} mm 움직입니다. 이대로면 스프링이 구멍을 벗어납니다(허용 {fit_c3:.2f} mm). 측정 자리 {t.LINER_X1 - t.LINER_X0:.0f} mm 구간에만 두께 {t.LINER_T:.1f} 덧판을 가이드 안쪽에 붙여 지그를 ±{off_liner:.1f}로 잡습니다. 들어오는 쪽 {t.LINER_LEAD:.0f} mm는 비스듬해서 지그가 걸리지 않습니다. 흐름 방향 위치는 스토퍼가 정합니다: 스토퍼 면에서 스프링 줄까지 {b.JIG / 2 - h:.0f} mm여야 하고, 다르면 스토퍼에 덧대는 출력 조각으로 맞춥니다. 붙이는 방법(양면테이프 · 가이드 홈 볼트)은 가이드 모양을 보고 정합니다. 컨베이어는 참고 형상입니다. (조건 R8 · R17)",
         "show": ["liner", "conveyor"] + jig_set + pack, "cam": {"yaw": 0, "pitch": 72, "dist": 520, "target": [-10, 0, 0]}},
        {"id": 16, "cat": "design", "label": "16", "scene": "c3", "title": "C3: 뚜껑 두 장 = 가운데 나사 1 + 핀 2",
         "pos": [0, 0, ZL], "ex": E["lid"], "hi": ["lid", "screws_lid"],
         "desc": f"변 가운데 네 곳이 가이드 자리가 되어, 뚜껑 몸통과 위 접점판은 가운데 M3×10 하나와 C2의 비대칭 핀 2개로 붙입니다. 핀이 방향을 잡고 나사가 조입니다. 아래에서 보면 뚜껑 밑면에 돌기 2개(서 · 북), 구멍 2개(동 · 남), 자석 4개, 가운데 나사 머리가 보입니다. 셀 스프링이 위 접점판을 밀어 올리는 힘은 가운데 나사 하나가 받으므로, 판 가장자리가 들뜨는지 시험 조각에서 확인합니다. (조건 R14 · R15)",
         "show": ["top", "lid", "screws_lid", "magnets", "ct_top"], "cam": {"yaw": -30, "pitch": -50, "dist": 300, "target": [0, 0, ZL + 10]}},

        {"id": 21, "cat": "wire", "label": "가", "scene": "c", "title": "아래: A–B, D–C 짝 2개",
         "pos": [0, h, t.Z_BOT_BACK], "ex": E["bottom"], "hi": [],
         "desc": "접점 두 개를 앞면이 아래로 가게 놓고 탭 끝 구멍을 녹색 선으로 이어 납땜합니다(짝마다 2곳). 짝을 뒤집어 아래 접점판 짝 자리에 놓으면 잇는 선이 가운데 홈에 들어갑니다. A · C 자리에는 스프링, B · D 자리에는 버튼이 옵니다. 그림은 아래 접점판을 반투명으로 보여 줍니다.",
         "show": ["bottom", "ct_bot", "w_pack"], "xray": True, "cam": {"yaw": -10, "pitch": 34, "dist": 130, "target": [0, 6, 4]}},
        {"id": 22, "cat": "wire", "label": "나", "scene": "c", "title": "뚜껑: A–D 짝 + B · C 단독",
         "pos": [-h, 0, t.Z_LID_TAB], "ex": E["ct_top"], "hi": [],
         "desc": "A–D 짝은 가와 같은 방법으로 만듭니다(납땜 2곳). 위 접점판을 뒤집어 놓고 A–D 짝과 B · C 단독 접점을 자리에 놓습니다. B · C는 납땜이 없고 탭을 오른쪽 탭 자리에 맞춰 놓기만 합니다. 그 위에 뚜껑 몸통을 덮고 나사로 조입니다. 팩 하나에 납땜은 6곳입니다.",
         "show": ["top", "ct_top", "w_pack"], "cam": {"yaw": -24, "pitch": -54, "dist": 170, "target": [0, 0, t.Z_TP + 2]}},
        {"id": 23, "cat": "wire", "label": "다", "scene": "c", "title": "측정 머리 → INA226",
         "pos": [h + b.TAB_HOLE, 0, ZC + t.HEAD_TOP], "ex": E["head"], "hi": [],
         "desc": "5201 두 개의 탭 끝에 22AWG 전선을 먼저 납땜하고 열수축 튜브를 씌운 뒤(2곳), 전선을 천장 구멍으로 위로 빼고 접점을 천장 자리에 순간접착제 한 방울이나 양면테이프로 붙입니다. 바꿀 때는 떼어 내면 됩니다. C 위(빨강, P+)는 INA226 입력 쪽 나사 단자(IN+)에, B 위(흰색, P−)는 모듈 GND 핀(ESP32 GND와 같은 선)에 연결합니다. 출력 쪽 나사 단자는 비워 둡니다. 머리가 오르내리니 전선은 여유 있게 늘어뜨립니다.",
         "show": ["head", "probes", "w_probe"], "cam": {"yaw": -30, "pitch": 50, "dist": 260, "target": [10, 0, ZC + 10]}},
    ]
    steps = [
        "접점 짝 3개를 납땜합니다(A–D, A–B, D–C). 하우징 밖에서 합니다(PLA는 약 60 ℃에서 물러짐). (C: 지그 없이 손으로)",
        "아래 접점판 짝 자리에 A–B, D–C 짝을 놓습니다. 잇는 선이 가운데 홈으로 가게 뒤집어 놓습니다.",
        "본체를 핀에 맞춰 얹고 밑에서 M3×10 접시머리 2개로 조입니다. (C: 4개, 방향 표시를 맞춤)",
        "본체 윗면 모서리 자리 4곳에 M5 너트를 넣고, 자 같은 평평한 판으로 눌러 윗면과 맞춘 뒤 틈에 순간접착제를 흘립니다. (C · C2: 본체에 자석)",
        "위 접점판을 뒤집어 놓고 A–D 짝과 B · C 단독 접점을 놓습니다. B · C 탭은 오른쪽 탭 자리로.",
        "뚜껑 몸통을 핀에 맞춰 덮고 밑에서 가운데 M3×10 1개로 조입니다. (C2: 2개, C: 4개)",
        f"뚜껑 밑면 모서리 4곳에 접시 구멍 자석을 놓고 M3×{t.MAGSCREW_L:.0f} 접시머리로 고정합니다. 극은 상관없습니다. (C2: 압입 + 극 맞추기, C: 자석 나사 8개)",
        "측정 자리: 덧판 2장을 컨베이어 가이드 안쪽에 붙이고, 기존 스프링 나사의 너트를 돌려 실린더 끝에서 스프링이 3 mm쯤 눌리게 맞춥니다. (C · C2: 출력 측정 머리)",
        "셀을 넣고 뚜껑을 덮은 뒤 윗면 두 구멍 사이 전압을 멀티미터로 확인합니다 (약 14~16 V).",
    ]
    tools = [
        "주문한 것: 22AWG 전선(3색), 열수축 튜브, Keystone 5201 · 5223, 자석 8×3, INA226 모듈",
        f"C3에 새로 살 것: M5 육각너트 — 강 · 아연도금(백색) 또는 유니크롬, 보통 높이(4 mm). 팩마다 4개. 스테인리스(SUS)와 얇은 너트(DIN 439)는 안 됨. M3×{t.MAGSCREW_L:.0f} 접시머리 팩마다 4개, 접시 구멍 자석 Ø8×3",
        "실습실 공구: 인두 · 실납 · 플럭스 · 멀티미터 · 니퍼 · 스트리퍼, 너트를 눌러 맞출 자 · 유리판",
        "주문 목록에 없는 것: 고정용 M3×10 (C 팩마다 8개 · C2 4개 · C3 3개), 순간접착제 (C · C2는 M8 너트 2개)",
        "필요 없어진 것: 포고핀, 판스프링 클립(측정용), 안착대용 양면테이프 (C3는 출력 측정 머리 · 측정용 5201도 필요 없음)",
    ]
    tests = [
        "아래 짝: A ↔ B = 0 Ω, D ↔ C = 0 Ω, 두 짝 사이 = 끊김",
        "뚜껑: A ↔ D = 0 Ω, B · C 접점은 어디에도 안 이어짐",
        "셀을 넣고 뚜껑을 덮으면 윗면 두 구멍(C → B) 사이 = 약 14~16 V, 뚜껑을 떼면 0 V",
        f"C3: 뚜껑을 90° · 180° · 270° 돌려 대면 가이드 돌기끼리 걸려 {t.LG_H} mm 뜨는지 (붙으면 안 됨). C · C2는 키 핀",
        "C3: 셀 4개를 넣고 뚜껑을 덮은 채 팩을 기울이고 흔들어도 뚜껑이 들뜨지 않는지 (뚜껑 붙는 힘 > 셀 스프링 4개). 들뜨면 자석 Ø10×3 + M6 너트(맞변 10)로 한 치수 키움",
        "C3: R1이 셀을 넣을 때 셀이 모서리 쪽으로 끌리지 않는지 (본체에 자석 없음)",
        "C3: 측정 자리에서 머리를 10번 내려 10번 모두 전압이 나오는지. 지그를 덧판 안에서 한쪽으로 밀어 둔 채로도",
        "측정 머리를 내렸을 때 머리(C3는 스프링 고리)와 팩 사이가 떠 있는지 (팩을 누르지 않음)",
    ]
    data = {"title": "팩 하우징 C · C2 · C3 목업 — 위에서 실린더로 측정",
            "subtitle": "측정을 위로 옮긴 안(C), 조립을 쉽게 한 안(C2), 팀 요청(엇갈림 가이드 · 본체 철 너트 · 기존 측정 스테이션)을 넣은 안(C3) · 디자인 확정 전 · CAD 파일은 아직 만들지 않음",
            "meshes": meshes, "instances": insts, "groups": groups, "points": points,
            "reqs": [list(c) for c in reqs], "vs": [list(c) for c in vs], "asm": [list(c) for c in asm], "trace": [list(c) for c in trace],
            "stages": stages, "removed": removed, "comp": [list(c) for c in comp], "dims": [list(d) for d in dims],
            "checks": [list(c) for c in checks], "steps": steps, "tools": tools, "tests": tests,
            "worknote": "배선 길은 정해져 있지 않고 그림의 전선은 한 가지 예입니다. 팩 하나에 납땜 6곳(짝 3개 × 2)입니다. 측정 머리 배선은 한 번만 합니다."}
    html = (HERE / "viewer_top_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    VIEWER.write_text(html, encoding="utf-8")
    tri = sum(m["n"] for m in meshes.values())
    print(f"뷰어: 형상 {len(meshes)}종, 부품 {len(insts)}개, 삼각형 {tri}, 파일 {len(html.encode('utf-8')) / 1e6:.2f} MB → {VIEWER}")
