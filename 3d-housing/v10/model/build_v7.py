"""v7 개선안 목업 뷰어 (2026-12-09 밤). v5(팀이 뽑은 판)와 나란히 · 같은 자리 비교, 조립 순서, 치수선.
확정 전이라 뷰어(HTML) 하나만 만든다. 출력용 파일은 만들지 않는다.

실행 (3d-housing/v10/model 에서, CadQuery 2.8 이 있는 파이썬):
    python build_v7.py
결과: ../팩_v7_개선안_뷰어.html
"""
import json
import math
from pathlib import Path

import cadquery as cq

import pack_model as b
import pack_top as t
import pack_v7 as v
from build_viewer import estimate, hm, mesh_blob

HERE = Path(__file__).resolve().parent
VIEWER = HERE.parent / "팩_v7_개선안_뷰어.html"
OFF = 42.0                                   # 나란히: v5 는 −42, v7 은 +42
h = b.h


def located(it, dx=0.0):
    x, y, z = it["pos"]
    return it["shape"].val().located(b.loc(x + dx, y, z, it["rx"], it["rz"]))


EXPECT = [("body_", "sb_"), ("body_", "smb_"), ("lid_", "sml_"), ("lid_", "st_"), ("top_", "st_"), ("bottom_", "sb_"),
          ("top_v5", "sc_v5"), ("lid_v5", "sc_v5")]      # 나사가 밑구멍 · 머리 자리에 물리는 곳 (겹쳐야 정상)


def expected(n1, n2):
    return any((n1.startswith(a) and n2.startswith(c)) or (n2.startswith(a) and n1.startswith(c)) for a, c in EXPECT)


def interference(items):
    locs = [(it["name"], located(it), it["kind"] == "print") for it in items]
    hits, pairs = [], 0
    for i, (n1, s1, p1) in enumerate(locs):
        for n2, s2, p2 in locs[i + 1:]:
            if not (p1 or p2) or expected(n1, n2):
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


def net_clearance(items):
    locs = {it["name"]: located(it) for it in items}
    nets = {k: cq.Compound.makeCompound([locs[n] for n in names]) for k, names in v.NETS7.items()}
    flo = {k: cq.Compound.makeCompound([s for n, s in locs.items() if any(n.startswith(p) for p in pres)]) for k, pres in v.FLOAT7.items()}
    rows, keys = [], list(nets)
    for i, a in enumerate(keys):
        for c in keys[i + 1:]:
            rows.append((a, c, nets[a].distance(nets[c])))
        for f, comp in flo.items():
            rows.append((a, f, nets[a].distance(comp)))
    return sorted(rows, key=lambda r: r[2])


if __name__ == "__main__":
    it5, it7, itg = v.pack_items("v5"), v.pack_items("v7"), v.gauge_items()
    for it in it5:
        it["sc"] = ["v5"]
    for it in it7:
        it["sc"] = ["v7"]
    for it in itg:
        it["sc"] = ["gauge"]

    # ───────── 검사 ─────────
    res = {}
    for nm, its in (("v7", it7), ("v5", it5), ("gauge", itg)):
        res[nm] = interference(its)
        print(f"간섭 {nm}: {res[nm][1]}쌍 →", "겹침 없음" if not res[nm][0] else res[nm][0])
    nets = net_clearance(it7)
    live = [r for r in nets if r[1] in v.NETS7]
    print("전기 거리 (묶음끼리):", [(a, c, round(d, 2)) for a, c, d in live[:4]])
    flo_min = min((r for r in nets if r[1] in v.FLOAT7), key=lambda r: r[2])
    print("묶음 ↔ 나사 · 자석 최소:", flo_min)

    H5, H7, ZL5, ZL7, TP5, TP7, TH5, TH7 = v.H5, v.H7, v.H5["Z_LID"], v.H7["Z_LID"], v.H5["Z_TP"], v.H7["Z_TP"], v.H5["TOTAL"], v.H7["TOTAL"]
    BT, FB = t.BOT_T, v.FACE_BOT
    press = {k: [round(v.SPRING_FREE7 - v.spring_len(H, L), 2) for L in (68.0, 68.3, 68.6)] for k, H in (("v5", H5), ("v7", H7))}
    mag_gap = round((ZL7 + b.MAG_SEAT - b.MAG_H) - (ZL7 - (v.MAG_BODY_SEAT7 - b.MAG_H)), 2)
    btn_top = FB + v.BTN_UP
    ledge_top = BT + v.LEDGE7_T
    btn_recess = round(ledge_top - btn_top, 2)
    shoulder = round(btn_top + v.NUB_H7 - ledge_top, 2)
    spring_off = round(t.BTN_OFF - v.SHIFT7, 2)
    spring_clear = round(v.LEDGE7_D / 2 - (b.SPRING_R0 + spring_off), 2)
    probe_rim = round((b.CT_H / 2 - v.SHIFT7) - t.TOP_PROBE_D / 2, 2)
    # 나사 (구매한 3 × 10, 머리 윗면 기준)
    bot5_eng, bot7_eng = round(t.BOT_SINK + 0.35 + 10 - BT, 2), round(v.BOT_HEAD7 + 10 - BT, 2)
    bot7_margin = round(BT + b.SCREW_DEPTH - (v.BOT_HEAD7 + 10), 2)
    bot7_web = round(BT - (v.BOT_HEAD7 + 1.4), 2)
    top_eng = round(t.TOP_CSK_SINK5 + 0.45 + 10 - b.TOP_T, 2)                 # 머리 윗면이 윗면보다 1.45 아래 → 뚜껑 몸통에 7.45
    top5_margin, top7_margin = round(t.TOP_CSK_DEPTH5 - top_eng, 2), round(v.TOP_PILOT7 - top_eng, 2)
    pilot_gap = round(b.LID_CAP - v.TOP_PILOT7 - (b.MAG_SEAT + b.SCREW_DEPTH), 2)
    zh5 = b.LID_CAP - (b.LID_SCREW_L - b.LID_SCREW_ENGAGE)                     # v5 가운데 머리 구멍 깊이 13.5
    ctr5 = round(zh5 - 1.15 + 10 - b.LID_CAP, 2)                                 # 접시머리가 구멍 테두리에 걸림 → 위 판에 1.85
    mag_margin = round(b.MAG_SEAT + b.SCREW_DEPTH - (b.MAG_SEAT - b.MAG_H + 0.4 + 10), 2)
    mwall = round(b.BODY / 2 - b.MAG_POS - t.MAG_SEAT_D5 / 2, 2)
    mcell = round(math.hypot(b.MAG_POS - h, b.MAG_POS - h) - (b.HOLE_D / 2 + t.FUN5[0]) - t.MAG_SEAT_D5 / 2, 2)
    print(f"눌림 {press} 자석 틈 {mag_gap} 버튼 안쪽 {btn_recess} 어깨 {shoulder} 스프링↔턱 {spring_clear} 측정 구멍 받침 {probe_rim}")
    print(f"바닥 나사 물림 {bot5_eng} → {bot7_eng} 여유 {bot7_margin} 판 살 {bot7_web} / 위 물림 {top_eng} 여유 {top5_margin} → {top7_margin} 밑구멍 사이 {pilot_gap} / 가운데 v5 {ctr5} / 자석 나사 여유 {mag_margin} / 벽 {mwall} {mcell}")

    # 출력 시간: PRINT_v6(=v5 치수) 실제 슬라이싱 시간 × (v7 어림 / v5 어림)
    ACT = {"top": 149, "bottom": 162, "lid": 271, "body": 457}
    est = {}
    for nm, its in (("v5", it5), ("v7", it7)):
        for it in its:
            if it["kind"] == "print":
                est[(nm, it["group"])] = estimate(located(it))
    tim = {g: round(ACT[g] * est[("v7", g)][1] / est[("v5", g)][1]) for g in ACT}
    print("출력 시간 어림 v7:", {g: hm(m) for g, m in tim.items()}, "합", hm(sum(tim.values())))

    # ───────── 뷰어 데이터 ─────────
    allits = [(it, 0.0, it["sc"]) for it in it5 + it7 + itg]
    allits += [(it, -OFF, ["cmp"]) for it in it5] + [(it, OFF, ["cmp"]) for it in it7]
    meshes, insts, counts, gsc = {}, [], {}, {}
    for it, dx, sc in allits:
        if it["key"] not in meshes:
            small = it["group"] in ("w_bot", "w_top", "screws", "ct_top", "ct_bot", "magnets")
            meshes[it["key"]] = mesh_blob(it["shape"].val(), 0.03 if small else 0.06, 0.5 if small else 0.35)
        bb = located(it, dx).BoundingBox()
        x, y, z = it["pos"]
        insts.append({"m": it["key"], "g": it["group"], "n": it["name"] + ("_cmp" if sc == ["cmp"] else ""), "p": [round(x + dx, 3), round(y, 3), round(z, 3)],
                      "rx": it["rx"], "rz": it["rz"], "c": [round(c, 3) for c in it["color"]], "ex": it["ex"], "sc": sc, "st": it["st"],
                      "bb": [round(q, 2) for q in (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)]})
        counts[it["group"]] = counts.get(it["group"], 0) + 1
        gsc.setdefault(it["group"], set()).update(sc)
    groups = [{"id": g, "label": lab, "color": list(col), "shell": shell, "kind": kind, "sc": sorted(gsc[g]),
               "elec": g in ("cells", "ct_top", "ct_bot", "w_bot", "w_top")}
              for g, (lab, col, shell, kind) in v.GROUPS7.items() if g in counts]

    # ───────── 치수선 · 글씨표 ─────────
    D3, TAGS = [], []
    X5, X7 = (lambda q: q - OFF), (lambda q: q + OFF)

    def dm(a, b_, o, text, pt, sc, ex=0, g=None, out=False, x0=False):
        d = {"a": [round(q, 2) for q in a], "b": [round(q, 2) for q in b_], "o": list(o), "t": text, "pt": list(pt), "ex": ex,
             "sc": [sc] if isinstance(sc, str) else list(sc)}
        if g:
            d["g"] = g
        if out:
            d["out"] = 1
        if x0:
            d["x0"] = 1
        D3.append(d)

    def tag(p, text, pt, sc, ex=0, g=None):
        d = {"p": [round(q, 2) for q in p], "t": text, "pt": list(pt), "sc": [sc] if isinstance(sc, str) else list(sc), "ex": ex}
        if g:
            d["g"] = g
        TAGS.append(d)

    E = v.EX
    half = b.BODY / 2
    # 전체 보기
    for sc, TH in (("v7", TH7), ("v5", TH5)):
        dm((-half, -half, TH), (half, -half, TH), (0, -12, 0), f"{b.BODY:.0f}", [0], sc, E["top"], ["top"])
        dm((half, -half, 0), (half, -half, TH), (12, 0, 0), f"팩 높이 {TH:.2f}", [0], sc, 0, ["top", "bottom"], x0=True)
    dm((X5(-half), -half, 0), (X5(-half), -half, TH5), (-12, 0, 0), f"{TH5:.2f}", [0], "cmp", 0, ["top", "bottom"], x0=True)
    dm((X7(half), -half, 0), (X7(half), -half, TH7), (12, 0, 0), f"{TH7:.2f}", [0], "cmp", 0, ["top", "bottom"], x0=True)
    for pt in (0, 1, 2, 3, 4):
        z5, z7 = (TP5 - 12, TP7 - 12) if pt == 3 else (TH5 + 9, TH7 + 9)
        tag((X5(0), 0, z5), "v5 (팀이 뽑은 판)", [pt], "cmp", E["top"] if pt == 0 else 0)
        tag((X7(0), 0, z7), "v7 개선안", [pt], "cmp", E["top"] if pt == 0 else 0)
    tag((-45, 0, 30), "아래 접점판 + 아래용 검사판 (구멍 1개)", [0, 13], "gauge", 40)
    tag((45, 0, 30), "위 접점판(뒤집음) + 위용 검사판 (구멍 2개)", [0, 13], "gauge", 40)

    # 1 높이 (나란히, y = 13 단면)
    dm((X5(-half), 13, BT), (X5(-half), 13, ZL5), (-8, 0, 0), f"본체 {H5['BODY_H']:.2f}", [1], "cmp")
    dm((X7(half), 13, BT), (X7(half), 13, ZL7), (8, 0, 0), f"본체 {H7['BODY_H']:.2f} (+{v.RAISE7})", [1], "cmp")
    dm((X5(-half), 13, 0), (X5(-half), 13, TH5), (-24, 0, 0), f"팩 {TH5:.2f}", [1], "cmp")
    dm((X7(half), 13, 0), (X7(half), 13, TH7), (24, 0, 0), f"팩 {TH7:.2f}", [1], "cmp")
    dm((X5(-h), 13, FB), (X5(-h), 13, FB + v.SPRING5), (13, 0, 0), f"스프링 {v.SPRING5:.1f} · 눌림 {v.PRESS5:.1f}", [1], "cmp", out=True)
    dm((X7(h), 13, FB), (X7(h), 13, FB + v.SPRING7), (-13, 0, 0), f"스프링 {v.SPRING7:.1f} · 눌림 {v.PRESS7:.1f}", [1], "cmp", out=True)
    # 2 배치
    for X, ver, H in ((X5, "v5", H5), (X7, "v7", H7)):
        for k, s in (t.PROBE_SLOT if ver == "v5" else v.PROBE7).items():
            x, y = b.SLOTS[s]
            tag((X(x), y, H["TOTAL"] + 2), f"{'P+' if k == 'P+' else 'P−'} ({s})", [2], "cmp")
        for s, (x, y) in b.SLOTS.items():
            up = (t.UP_PLUS if ver == "v5" else v.UP7)[s]
            tag((X(x), y, 2), f"{s} {'+ 위' if up else '− 위'}", [2], "cmp")
    # 3 위 접점판 아랫면
    tag((X5(-h), 0, TP5 - 3), "짝 A–D", [3], "cmp")
    tag((X5(h), 0, TP5 - 3), "측정 구멍 B · C", [3], "cmp")
    tag((X7(h), 0, TP7 - 3), "짝 B–C", [3], "cmp")
    tag((X7(-h), 0, TP7 - 3), "측정 구멍 A · D", [3], "cmp")
    for X, TP in ((X5, TP5), (X7, TP7)):
        for x, y in t.C2_LID_PINS:
            tag((X(x), y, TP - 5), "핀", [3], "cmp")
    # 4 아래 접점판 위에서
    sa, sw = v.SEAT7
    ax = -h + v.SHIFT7
    dm((X7(ax - sa / 2), h + sw / 2, BT), (X7(ax + sa / 2), h + sw / 2, BT), (0, 5, 0), f"{sa}", [4], "cmp")
    dm((X7(ax - sa / 2), h - sw / 2, BT), (X7(ax - sa / 2), h + sw / 2, BT), (-5, 0, 0), f"{sw}", [4], "cmp")
    dm((X5(-h - b.SQ / 2), h + b.SQ / 2, BT), (X5(-h + b.SQ / 2), h + b.SQ / 2, BT), (0, 5, 0), f"{b.SQ}", [4], "cmp")
    dm((X5(-h - b.SQ / 2), h - b.SQ / 2, BT), (X5(-h - b.SQ / 2), h + b.SQ / 2, BT), (-5, 0, 0), f"{b.SQ}", [4], "cmp")
    gap5 = round(b.PITCH - 2 * b.TAB_END, 2)
    dm((X5(-gap5 / 2), h, BT), (X5(gap5 / 2), h, BT), (0, -7, 0), f"탭 끝 틈 {gap5}", [4], "cmp", out=True)
    tag((X7(0), -h - 8.5, BT), "탭 끝 맞닿음", [4], "cmp")
    tag((X7(0), -38, BT), "◎ 스프링 자리 · ● 버튼 자리", [4], "cmp")
    tag((X5(0), -38, BT), "자리 표시 없음", [4], "cmp")
    # 5 납땜 홈 (y = 13 단면)
    gl_, gw_, gd_ = v.GROOVE7
    zf = BT - v.SQ_DEPTH_BOT7
    dm((-gl_ / 2, h, zf - gd_), (gl_ / 2, h, zf - gd_), (0, 0, -2.2), f"홈 {gl_}", [5], "v7")
    dm((2.6, h, zf), (2.6, h, zf - gd_), (2.2, 0, 0), f"깊이 {gd_}", [5], "v7", out=True)
    tag((0, h, BT + 2.2), "탭 끝 맞닿음 · 선 다리는 구멍 안쪽", [5], "v7")
    zj = t.BOT_T - t.SQ_DEPTH_BOT - b.JUMP_D
    dm((-b.JUMP_Y / 2, h, zj), (b.JUMP_Y / 2, h, zj), (0, 0, -2.2), f"홈 {b.JUMP_Y}", [5], "v5")
    dm((4.9, h, zf), (4.9, h, zj), (2.2, 0, 0), f"깊이 {zf - zj:.1f}", [5], "v5", out=True)
    dm((-gap5 / 2, h, FB), (gap5 / 2, h, FB), (0, 0, 2.0), f"탭 끝 틈 {gap5}", [5], "v5", out=True)
    # 6 바닥 턱 (y = 13 단면)
    lx = -h - v.LEDGE7_D / 2
    dm((lx - 2.2, h, BT), (lx - 2.2, h, ledge_top), (-2.5, 0, 0), f"턱 {v.LEDGE7_T}", [6], "v7", out=True)
    dm((h - v.LEDGE7_D / 2, h, ledge_top), (h + v.LEDGE7_D / 2, h, ledge_top), (0, 0, 2.8), f"구멍 Ø{v.LEDGE7_D}", [6], "v7")
    dm((-9.0, h, ledge_top), (-9.0, h, btn_top), (0, 0, 0), f"버튼이 턱보다 {btn_recess} 아래", [6], "v7", out=True)
    dm((-h + 6.6, h, ledge_top), (-h + 6.6, h, ledge_top + shoulder), (0, 0, 0), f"셀 어깨까지 {shoulder}", [6], "v7", out=True)
    tag((0, h, 3.0), "턱 없음 — 셀 구멍 Ø19.8이 바닥까지", [6], "v5")
    # 7 자석 (y = 26.5 단면)
    m = b.MAG_POS
    zb7 = ZL7 - (v.MAG_BODY_SEAT7 - b.MAG_H)
    dm((m + 5.1, m, zb7), (m + 5.1, m, ZL7 + b.MAG_SEAT - b.MAG_H), (1.6, 0, 0), f"자석 사이 {mag_gap}", [7], "v7", out=True)
    dm((m - 5.2, m, ZL7), (m - 5.2, m, ZL7 - v.MAG_BODY_SEAT7), (-1.4, 0, 0), f"본체 자리 {v.MAG_BODY_SEAT7}", [7], "v7", out=True)
    dm((m - 5.2, m, ZL7), (m - 5.2, m, ZL7 + b.MAG_SEAT), (-1.4, 0, 0), f"뚜껑 자리 {b.MAG_SEAT}", [7], "v7", out=True)
    dm((m - t.MAG_SEAT_D5 / 2, m, ZL7 - v.MAG_BODY_SEAT7), (m + t.MAG_SEAT_D5 / 2, m, ZL7 - v.MAG_BODY_SEAT7), (0, 0, -1.8), f"Ø{t.MAG_SEAT_D5}", [7], "v7")
    zt7 = zb7 - 0.4 - 10
    dm((m + 1.9, m, ZL7 - v.MAG_BODY_SEAT7 - b.SCREW_DEPTH), (m + 1.9, m, zt7), (1.6, 0, 0), f"나사 끝 여유 {mag_margin}", [7], "v7", out=True)
    tag((m, m, ZL7 - 15), "자석끼리 0.2: 잡는 힘 약 34 N", [7], "v7")
    dm((m - 5.2, m, ZL5), (m - 5.2, m, ZL5 - t.NUT_D5), (-1.4, 0, 0), f"너트 자리 {t.NUT_D5:.1f}", [7], "v5", out=True)
    tag((m, m, ZL5 - 13.2), "M5 너트 + 뚜껑 자석: 약 8 N", [7], "v5")
    # 8 바닥 나사 (y = 26 단면)
    sx = b.BASE_SCREW
    dm((sx - 4.0, sx, 0), (sx - 4.0, sx, v.BOT_HEAD7), (-1.5, 0, 0), f"머리 자리 {v.BOT_HEAD7}", [8], "v7", out=True)
    dm((sx + 4.2, sx, BT), (sx + 4.2, sx, v.BOT_HEAD7 + 10), (1.6, 0, 0), f"본체 물림 {bot7_eng}", [8], "v7")
    dm((sx - 4.5, sx, BT), (sx - 4.5, sx, BT + b.SCREW_DEPTH), (-2.6, 0, 0), f"밑구멍 Ø{v.PILOT7} · {b.SCREW_DEPTH:.0f}", [8], "v7")
    dm((sx + 2.0, sx, v.BOT_HEAD7 + 10), (sx + 2.0, sx, BT + b.SCREW_DEPTH), (0, 0, 0), f"여유 {bot7_margin}", [8], "v7", out=True)
    dm((sx - 2.6, sx, v.BOT_HEAD7 + 1.4), (sx - 2.6, sx, BT), (0, 0, 0), f"판 살 {bot7_web}", [8], "v7", out=True)
    dm((sx - 4.0, sx, 0), (sx - 4.0, sx, t.BOT_SINK + 0.35), (-1.5, 0, 0), f"머리 {t.BOT_SINK + 0.35:.2f}", [8], "v5", out=True)
    dm((sx + 4.2, sx, BT), (sx + 4.2, sx, t.BOT_SINK + 0.35 + 10), (1.6, 0, 0), f"본체 물림 {bot5_eng}", [8], "v5")
    dm((sx - 4.5, sx, BT), (sx - 4.5, sx, BT + b.SCREW_DEPTH), (-2.6, 0, 0), f"밑구멍 Ø{t.PILOT5} · {b.SCREW_DEPTH:.0f}", [8], "v5")
    # 9 위 모서리 나사 (y = −26.5 단면)
    cx_, cy_ = t.TOP_CSK5[1]
    dm((cx_ - 3.5, cy_, TP7 - v.TOP_PILOT7), (cx_ - 3.5, cy_, TP7), (-2, 0, 0), f"밑구멍 {v.TOP_PILOT7}", [9], "v7")
    dm((cx_ + 3.5, cy_, TP7 - v.TOP_PILOT7), (cx_ + 3.5, cy_, TP7 - top_eng), (1.6, 0, 0), f"여유 {top7_margin}", [9], "v7", out=True)
    dm((cx_ + 3.5, cy_, TP7 - v.TOP_PILOT7), (cx_ + 3.5, cy_, ZL7 + b.MAG_SEAT + b.SCREW_DEPTH), (1.6, 0, 0), f"밑구멍 사이 {pilot_gap}", [9], "v7", out=True)
    dm((cx_ - 3.5, cy_, TP5 - t.TOP_CSK_DEPTH5), (cx_ - 3.5, cy_, TP5), (-2, 0, 0), f"밑구멍 {t.TOP_CSK_DEPTH5:.1f}", [9], "v5")
    dm((cx_ + 3.5, cy_, TP5 - t.TOP_CSK_DEPTH5), (cx_ + 3.5, cy_, TP5 - top_eng), (1.6, 0, 0), f"나사가 {-top5_margin} 더 들어감", [9], "v5", out=True)
    # 10 가운데 나사 (y = 0 단면)
    dm((-3.6, 0, TP7 - top_eng), (-3.6, 0, TP7), (-2, 0, 0), f"뚜껑 물림 {top_eng}", [10], "v7")
    dm((3.6, 0, TP7 - v.TOP_PILOT7), (3.6, 0, TP7), (2, 0, 0), f"밑구멍 Ø{v.PILOT7} · {v.TOP_PILOT7}", [10], "v7")
    zh5 = b.LID_CAP - (b.LID_SCREW_L - b.LID_SCREW_ENGAGE)
    dm((-b.LID_SCREW_CB / 2, 0, ZL5), (-b.LID_SCREW_CB / 2, 0, ZL5 + zh5), (-2.5, 0, 0), f"머리 구멍 Ø{b.LID_SCREW_CB} · {zh5:.1f}", [10], "v5")
    dm((3.6, 0, TP5), (3.6, 0, TP5 + ctr5), (2, 0, 0), f"위 판 물림 {ctr5}", [10], "v5", out=True)
    # 11 본체 윗면 표시
    c_p, L_p = v.MARK7["plus"]
    c_m, L_m = v.MARK7["minus"]
    dm((c_p - L_p / 2, c_p, ZL7), (c_p + L_p / 2, c_p, ZL7), (0, 3.0, 0), f"+ {L_p:.0f}", [11], "v7", out=True)
    dm((-c_m - L_m / 2, c_m, ZL7), (-c_m + L_m / 2, c_m, ZL7), (0, 3.0, 0), f"− {L_m:.0f}", [11], "v7", out=True)
    for s, (x, y) in b.SLOTS.items():
        tag((x, y, ZL7), f"{s}: {'+ 위' if v.UP7[s] else '− 위'}", [11], "v7")
        tag((x, y, ZL5), f"{s}: {'+ 위' if t.UP_PLUS[s] else '− 위'}", [11], "v5")
    dm((-t.MARK5[0] - t.MARK5[1] / 2, t.MARK5[0], ZL5), (-t.MARK5[0] + t.MARK5[1] / 2, t.MARK5[0], ZL5), (0, 3.0, 0), f"{t.MARK5[1]}", [11], "v5", out=True)
    # 12 윗면 측정 구멍
    for X, ver, TH, probes in ((None, "v7", TH7, v.PROBE7), (None, "v5", TH5, t.PROBE_SLOT)):
        for k, s in probes.items():
            x, y = b.SLOTS[s]
            tag((x, y + math.copysign(9.5, y), TH), f"{'P+' if k == 'P+' else 'P−'} ({s})", [12], ver)
    dm((-h, -h, TH7), (-h, h, TH7), (-11, 0, 0), f"측정 구멍 간격 {b.PITCH:.0f}", [12], "v7")
    dm((h, -h, TH5), (h, h, TH5), (11, 0, 0), f"측정 구멍 간격 {b.PITCH:.0f}", [12], "v5")
    # 13 검사판
    tag((-45, -24, BT + 3), "스프링만 구멍으로 나옴", [13], "gauge", 40)
    tag((45, -24, b.TOP_T + 3), "버튼 자리는 밑면 홈", [13], "gauge", 40)

    # ───────── 설계 포인트 ─────────
    ALLP = None
    P = []

    def pt(i, scene, title, pos, desc, cam, show=None, clip=None, explode=0, xray=False, hi=None, ex=0):
        P.append({"id": i, "cat": "design", "label": str(i), "scene": scene, "title": title, "pos": [round(q, 2) for q in pos], "ex": ex,
                  "hi": hi or [], "desc": desc, "show": show, "clip": clip, "explode": explode, "xray": xray, "cam": cam})

    pt(1, "cmp", f"높이: 본체 +{v.RAISE7} → 스프링 눌림 {v.PRESS5:.1f} → {v.PRESS7:.1f}", (0, h, 40),
       f"셀 A · B를 지나게 자른 단면입니다(왼쪽 v5, 오른쪽 v7). v5는 셀 68.3 기준으로 닫았을 때 스프링이 {v.SPRING5:.1f} mm(눌림 {v.PRESS5:.1f})라 "
       f"스프링 네 개가 뚜껑을 약 23 N으로 밀고, 너트 + 뚜껑 자석(약 8 N)으로는 잡지 못해 나사로 눌러 두었습니다(12-10 실측: 셀을 넣고 뚜껑을 얹으면 4.3 ~ 4.6 mm 뜸, 두 번 잼). v7은 본체만 {v.RAISE7} 높여 "
       f"스프링 {v.SPRING7:.1f}(눌림 {v.PRESS7:.1f}, 힘 약 15.5 N)입니다. 뚜껑을 얹기만 하면 이만큼 떠 있고, 눌러 닫으면 자석이 잡습니다. 셀 68.0 · 68.6이면 눌림 {press['v7'][0]} · {press['v7'][2]}. 가장 약한 접점도 약 1.5 N(1 N 이상)을 누릅니다. "
       "뚜껑 몸통 · 위 · 아래 접점판 두께는 그대로입니다.",
       {"yaw": 0, "pitch": 6, "dist": 300, "target": [0, 13, 44]}, clip={"axis": "y", "val": 13, "flip": False})
    pt(2, "cmp", "셀 방향 · 접점 배치: 팀 배치를 정식으로", (0, 0, 60),
       "빨강 = + 가 위, 파랑 = − 가 위. 팀이 조립한 배치(B · D가 + 위)는 설계(A · C가 + 위)를 좌우로 뒤집은 것이라 회로는 같은 4직렬입니다. "
       "직렬 순서: P+ (D 위) → D → 아래 짝 D–C → C → 위 짝 C–B → B → 아래 짝 B–A → A → P− (A 위). "
       "아래 짝(A–B, D–C)은 그대로이고 스프링 · 버튼 자리만 바뀝니다. 측정 끝이 B · C 위에서 A · D 위로 옮겨 갑니다.",
       {"yaw": -24, "pitch": 30, "dist": 320, "target": [0, 0, 44]}, show=["cells", "ct_top", "ct_bot", "w_bot", "w_top"])
    pt(3, "cmp", "위 접점판: 자리만 180° 돌림, 핀은 그대로", (X7(h), 0, TP7 - 6),
       "아래에서 올려다본 위 접점판입니다. v7은 접점 자리 · 납땜 홈 · 측정 구멍을 판 가운데를 축으로 180° 돌려 짝이 B–C(오른쪽), 측정 구멍이 A · D(왼쪽)로 갑니다. "
       "핀 두 개(0, 26.5 · 0, −22.0)와 모서리 나사 자리는 v5와 같은 자리라 뚜껑 몸통 핀 구멍에 그대로 맞고, 판을 돌려 끼울 수 없습니다. "
       "핀을 깎지 않아도 됩니다.",
       {"yaw": 0, "pitch": -62, "dist": 260, "target": [0, 0, 82]}, show=["top", "ct_top", "w_top"])
    pt(4, "cmp", "아래 접점판: 자리 12.3 × 11.5 · 짝 0.7 안쪽 · 자리 표시", (X7(-h - 9), h + 10, BT),
       f"위에서 본 아래 접점판입니다. 자리를 판 크기(12.0 × 11.2)에 맞춰 {v.SEAT7[0]} × {v.SEAT7[1]}로 줄이고 옆벽에 돌기 4곳(0.25 나옴)을 두어 판이 자리 안에서 놀지 않게 했습니다. "
       f"짝은 0.7씩 안쪽으로 옮겨 탭 끝이 맞닿고(v5는 {gap5} 떨어짐), 버튼 · 스프링이 셀 가운데에서 비켜난 양이 1.0 → {spring_off}로 줄었습니다. "
       "판 가운데 쪽에 스프링 자리는 겹동그라미, 버튼 자리는 점을 새겼습니다(접점을 넣은 뒤에도 보임). 탭 자리 폭 4.0 → 3.3.",
       {"yaw": 0, "pitch": 89, "dist": 235, "target": [0, 0, 6]}, show=["bottom", "ct_bot", "w_bot"])
    pt(5, "v7", "납땜 홈 3.4 × 4.0 × 1.0 (A–B 짝 단면)", (0, h, BT),
       f"짝 가운데를 자른 단면을 가까이 본 것입니다. v5는 홈이 {b.JUMP_Y:.0f} × {b.JUMP_X:.0f} × 깊이 {zf - zj:.1f}이고 탭 끝 사이가 {gap5} 떠 있어 납으로 메워야 했습니다. "
       f"v7은 탭 끝이 맞닿고 홈이 {gl_} × {gw_} × 깊이 {gd_}라 탭이 끝에서 1.7 mm 앞까지 바닥에 받쳐집니다. 탭 끝 구멍(간격 3.0)에 Ø0.8 주석 도금 선을 ㄷ자로 걸고 홈 쪽에서 납땜합니다. "
       "납땜은 판 밖(받침 위)에서 하고 식은 뒤 넣습니다. 위 접점판 B–C 짝도 같은 홈입니다. 위의 'v5' 버튼으로 같은 단면을 비교할 수 있습니다.",
       {"yaw": 0, "pitch": 12, "dist": 40, "target": [0, 13, 5]}, show=["bottom", "ct_bot", "w_bot"], clip={"axis": "y", "val": 13, "flip": False})
    pt(6, "v7", "본체 바닥 턱 Ø10.4 (제안)", (-h - 5, h, 16),
       f"셀 A(− 위, 아래가 버튼) · B(+ 위, 아래가 스프링)를 지나는 단면입니다. 본체 밑에 두께 {v.LEDGE7_T} · 구멍 Ø{v.LEDGE7_D} 턱을 두었습니다(뚜껑 위 턱과 같은 값). "
       f"버튼 꼭대기가 턱 윗면보다 {btn_recess} 아래라 셀을 거꾸로 넣어도 − 평면이 턱에 걸려 버튼에 닿지 않습니다(끊김, 단락 아님). 바르게 넣으면 + 꼭지(Ø{v.NUB_D7} × {v.NUB_H7})가 구멍으로 들어가 버튼에 닿고 셀 어깨와 턱 사이가 {shoulder} 남습니다. "
       f"스프링(밑 Ø7.5)은 구멍 벽과 {spring_clear} 떨어집니다. 턱이 아래 접점 판 모서리를 0.09 위에서 눌러 줘 셀을 뺄 때 접점이 따라 올라오지 않습니다.",
       {"yaw": 0, "pitch": 6, "dist": 100, "target": [-3, 13, 9]}, show=["bottom", "body", "ct_bot", "cells", "w_bot"], clip={"axis": "y", "val": 13, "flip": False})
    pt(7, "v7", "자석 위아래 · 자석 사이 0.2", (m, m, ZL7),
       f"모서리 단면입니다. 본체 너트 자리(맞변 {t.NUT_AF5} · 깊이 {t.NUT_D5:.0f})를 뚜껑과 같은 자석 자리 Ø{t.MAG_SEAT_D5}로 바꾸고 깊이를 {v.MAG_BODY_SEAT7}로 해 "
       f"본체 자석 면이 윗면보다 0.15 낮습니다. 뚜껑 자석은 v5 그대로(자리 {b.MAG_SEAT}, 실물로 딱 맞음 확인) → 자석 사이 {mag_gap}. 네 곳 합 약 34 N으로 스프링 약 15.5 N의 2.2배입니다. "
       f"자석끼리 부딪히지 않고, 나사 머리가 자석 면보다 0.4 안에 앉습니다. 본체 자석은 뚜껑 자석과 다른 종류(N형/S형)를 씁니다. 나사 끝은 밑구멍 바닥에서 {mag_margin} 남습니다.",
       {"yaw": 0, "pitch": 3, "dist": 46, "target": [m, m, ZL7 - 3]}, show=["body", "lid", "magnets", "screws", "steel"], clip={"axis": "y", "val": m, "flip": False})
    pt(8, "v7", "바닥 나사: 머리 자리 3.0 · 밑구멍 Ø2.4", (sx, sx, 2),
       f"바닥 나사 단면입니다. 구매한 나사는 3 × 10 접시머리(머리 Ø5.7)라 v5에서는 판 안에 4.65가 묻혀 본체에 {bot5_eng}만 들어갔습니다. "
       f"머리 자리를 밑면에서 {v.BOT_HEAD7}까지 파서(Ø{v.BOT_CB7}) 본체 물림이 {bot7_eng}, 밑구멍 끝까지 {bot7_margin} 남고, 머리 밑 판 살은 {bot7_web}입니다. "
       f"밑구멍은 Ø{t.PILOT5} → Ø{v.PILOT7}(나사산이 살에 파고드는 정도 12% → 59%, 구멍 시험 조각으로 확정).",
       {"yaw": 0, "pitch": 3, "dist": 44, "target": [sx, sx, 7]}, show=["bottom", "body", "screws"], clip={"axis": "y", "val": sx, "flip": False})
    pt(9, "v7", "위 모서리 나사: 밑구멍 6.0 → 8.5", (cx_, cy_, TP7),
       f"위 접점판을 위에서 조이는 모서리 나사와, 같은 축에서 아래로부터 올라오는 뚜껑 자석 나사의 단면입니다. 길이 10 나사가 뚜껑 몸통에 {top_eng} 들어가는데 v5 밑구멍은 {t.TOP_CSK_DEPTH5:.1f}라 "
       f"{-top5_margin} 모자랐습니다. v7은 {v.TOP_PILOT7}(여유 {top7_margin})이고, 자석 나사 밑구멍과 {pilot_gap} 떨어집니다.",
       {"yaw": 0, "pitch": 3, "dist": 75, "target": [cx_, cy_, ZL7 + 14]}, show=["lid", "top", "magnets", "screws"], clip={"axis": "y", "val": cy_, "flip": False})
    pt(10, "v7", "가운데 나사: 밑에서 → 위에서 접시머리", (0, 0, TP7),
       f"v5의 가운데 나사는 뚜껑 몸통 밑에서 둥근머리용 구멍(Ø{b.LID_SCREW_CB} × {zh5:.1f})으로 넣는 자리라, 구매한 접시머리를 넣으면 위 접점판에 {ctr5}만 물립니다. "
       f"v7은 모서리 두 개와 같이 위에서 접시머리로 조여 뚜껑 몸통에 {top_eng} 물립니다(밑구멍 Ø{v.PILOT7} × {v.TOP_PILOT7}). 위 접점판 나사 3개가 모두 같은 방향 · 같은 나사입니다.",
       {"yaw": 0, "pitch": 3, "dist": 80, "target": [0, 0, ZL7 + 16]}, show=["lid", "top", "screws"], clip={"axis": "y", "val": 0, "flip": False})
    pt(11, "v7", "본체 윗면 + · − 표시 (제안: 크기)", (0, 0, ZL7),
       f"본체 윗면 가운데 표시를 v5의 {t.MARK5[1]} mm에서 + {L_p:.0f} mm(B · D) · − {L_m:.0f} mm(A · C)로 키웠습니다. 6 mm로 하면 네 표시가 서로 붙거나 셀 입구 깔때기를 침범해서 이 크기로 했습니다. "
       "셀을 넣을 때 + 표시 구멍에는 + 가 위로 갑니다. (v5는 A · C 쪽에 + 표시)",
       {"yaw": -18, "pitch": 58, "dist": 62, "target": [0, 0, ZL7]}, show=["body"])
    pt(12, "v7", "윗면 측정 구멍: P+ D · P− A, + · − 표시", (-h, -h, TH7),
       "측정 구멍은 v5와 같이 셀 가운데(간격 26)이고, 자리만 A · D 위로 옮겼습니다. 구멍 옆에 + (D) · − (A)를 새겼습니다. "
       "기존 측정 스테이션은 스프링이 팩의 한쪽(B · C 쪽)에 있으므로, 팩을 180° 돌려 놓아 구멍이 스프링 밑에 오게 하고 스테이션의 + · − 선 두 가닥을 바꿉니다(12-09 정함). "
       "팩이 1.5 높아졌으니 스테이션 스프링 높이(너트)도 다시 맞춥니다.",
       {"yaw": 0, "pitch": 89, "dist": 120, "target": [0, 0, TH7]}, show=["top"])
    pt(13, "gauge", "검사판 (제안): 스프링 · 버튼 자리 확인", (-45, 0, BT + 3),
       f"접점을 넣은 판 위에 핀으로 맞춰 얹는 {v.GAUGE_T7:.0f} mm 판입니다. 스프링 자리에만 구멍(Ø{v.GAUGE_HOLE7})이 있고 버튼 자리는 밑면 홈(Ø{v.GAUGE_POCKET7[0]} × {v.GAUGE_POCKET7[1]})입니다. "
       "스프링이 버튼 자리에 들어가 있으면 판이 스프링에 얹혀 뜨고, 버튼이 스프링 자리에 있으면 구멍으로 버튼이 보입니다. 아래용(구멍 1개)과 위용(구멍 2개)이 따로이고 위 접점판은 뒤집은 상태에서 씁니다. "
       "출력 약 1시간씩(어림).",
       {"yaw": -28, "pitch": 40, "dist": 270, "target": [0, 0, 12]}, explode=45, ex=40)

    # ───────── 표 · 목록 ─────────
    changes = [
        dict(item="셀 방향 · 측정 끝", before="A · C + 위, P+ C · P− B", after="B · D + 위, P+ D · P− A", tag="ok", pt=2,
             why="팀이 조립한 배치를 정식으로 씁니다. 설계의 좌우 거울이라 같은 4직렬입니다. 스테이션은 팩을 180° 돌려 놓고 + · − 선을 바꿉니다."),
        dict(item="위 접점판 자리", before="짝 A–D, 측정 구멍 B · C", after="짝 B–C, 측정 구멍 A · D", tag="ok", pt=3,
             why="자리만 180° 돌렸고 핀 · 나사 자리는 그대로라 뚜껑 몸통과 맞습니다. 핀을 깎을 필요가 없습니다."),
        dict(item="본체 높이", before=f"{H5['BODY_H']:.2f} (팩 {TH5:.2f})", after=f"{H7['BODY_H']:.2f} (팩 {TH7:.2f})", tag="ok", pt=1,
             why=f"스프링 눌림 {v.PRESS5:.1f} → {v.PRESS7:.1f}, 미는 힘 약 23 → 15.5 N. 시험대에서 나사 없이 덮어 뜨지 않는지 보고, 뜨면 +1.8(접점 한계 2.2)."),
        dict(item="본체 모서리", before=f"M5 너트 자리 (맞변 {t.NUT_AF5} · 깊이 {t.NUT_D5:.0f})", after=f"자석 자리 Ø{t.MAG_SEAT_D5} × {v.MAG_BODY_SEAT7}", tag="ok", pt=7,
             why=f"자석끼리 {mag_gap}: 잡는 힘 약 8 N → 34 N(스프링의 2.3배). 너트 · 순간접착제가 필요 없고 풀 수 있습니다."),
        dict(item="나사 밑구멍", before=f"Ø{t.PILOT5}", after=f"Ø{v.PILOT7}", tag="ok", pt=8,
             why="구매한 나사(바깥 약 2.9)의 나사산이 살에 파고드는 정도 12% → 59%. 구멍 시험 조각(Ø2.4~2.8)으로 확정합니다."),
        dict(item="바닥 나사 머리 자리", before=f"밑면에서 {t.BOT_SINK + 0.35:.2f}", after=f"{v.BOT_HEAD7} (Ø{v.BOT_CB7})", tag="ok", pt=8,
             why=f"구매한 3 × 10 그대로 본체 물림 {bot5_eng} → {bot7_eng}. 밑구멍 끝 여유 {bot7_margin}, 머리 밑 판 살 {bot7_web}."),
        dict(item="위 모서리 나사 밑구멍", before=f"깊이 {t.TOP_CSK_DEPTH5:.1f} ({-top5_margin} 모자람)", after=f"{v.TOP_PILOT7} (여유 {top7_margin})", tag="ok", pt=9,
             why=f"아래에서 올라오는 뚜껑 자석 나사 밑구멍과 {pilot_gap} 떨어집니다."),
        dict(item="가운데 나사", before=f"밑에서 · 위 판 물림 {ctr5}", after=f"위에서 접시머리 · 물림 {top_eng}", tag="ok", pt=10,
             why="둥근머리용 자리에 접시머리를 넣던 것을 없앴습니다. 위 접점판 나사 3개가 같은 방향 · 같은 나사입니다."),
        dict(item="접점 자리", before=f"{b.SQ} × {b.SQ} · 탭 자리 4.0", after=f"{v.SEAT7[0]} × {v.SEAT7[1]} + 돌기 4 · 탭 자리 {v.TABW7}", tag="ok", pt=4,
             why="판(12.0 × 11.2)이 노는 양 한쪽 0.6 → 0.15, 돌기(0.25)가 눌러 잡아 뒤집어도 안 빠집니다. 돌기가 너무 빡빡하면 0.15로."),
        dict(item="짝 자리 위치", before=f"셀 가운데 · 탭 끝 틈 {gap5}", after="0.7씩 안쪽 · 탭 끝 맞닿음", tag="ok", pt=4,
             why=f"버튼 · 스프링이 셀 가운데에서 비켜난 양 1.0 → {spring_off}. 1.0을 다 옮기면 탭 끝이 0.6 겹칩니다."),
        dict(item="위 단독 접점 (A · D)", before="셀 가운데", after="탭 쪽 0.7", tag="pr", pt=3,
             why=f"자료에는 1.0이었으나 1.0이면 측정 구멍 둘레 받침이 0.2만 남아 0.7로 했습니다(받침 {probe_rim}, 비켜난 양 {spring_off})."),
        dict(item="납땜 홈", before=f"{b.JUMP_Y:.0f} × {b.JUMP_X:.0f} × 깊이 {zf - zj:.1f}", after=f"{gl_} × {gw_} × {gd_}", tag="ok", pt=5,
             why="탭이 끝 1.7 앞까지 받쳐지고 선 다리 · 납이 홈 안에 들어갑니다. 위 접점판 짝도 같습니다."),
        dict(item="본체 바닥 턱", before="없음", after=f"두께 {v.LEDGE7_T} · 구멍 Ø{v.LEDGE7_D}", tag="pr", pt=6,
             why=f"버튼이 턱보다 {btn_recess} 안쪽 → 셀을 거꾸로 넣어도 닿지 않음(위와 같은 원리). 아래 접점 판도 눌러 줍니다. 셀 어깨와 {shoulder} 여유."),
        dict(item="표시", before=f"본체 + · − {t.MARK5[1]} mm", after=f"본체 + {L_p:.0f} · − {L_m:.0f}, 접점판 ◎ · ●, 윗면 + · −", tag="pr", pt=11,
             why="6 mm는 본체 가운데 자리가 모자라 이 크기로 했습니다. 접점판 표시는 접점을 넣은 뒤에도 보이는 자리입니다."),
        dict(item="검사판 (새 공구)", before="없음", after="아래용 · 위용 2장", tag="pr", pt=13,
             why="스프링 자리만 구멍. 판이 뜨거나 구멍에 버튼이 보이면 잘못 넣은 것입니다."),
        dict(item="나사 · 너트", before="3 × 10 접시 9 + M5 너트 4 + 접착제", after="3 × 10 접시 13 (바닥 2 · 위 3 · 자석 8)", tag="ok", pt=None,
             why="한 종류로 통일합니다. 구매 요구서의 자석용 나사(3 × 10 철판피스)와 같은 것입니다."),
    ]
    cmp_rows = [
        ["항목", "v5", "v7", "비고"],
        ["팩 크기", f"66 × 66 × {TH5:.2f}", f"66 × 66 × {TH7:.2f}", f"높이만 +{v.RAISE7}"],
        ["본체 높이", f"{H5['BODY_H']:.2f}", f"{H7['BODY_H']:.2f}", ""],
        ["스프링 길이 (닫힘, 셀 68.3)", f"{v.SPRING5:.2f}", f"{v.SPRING7:.2f}", "누르지 않은 길이 11.1"],
        ["스프링 눌림 (셀 68.0 / 68.3 / 68.6)", " / ".join(f"{q:.1f}" for q in press["v5"]), " / ".join(f"{q:.1f}" for q in press["v7"]), ""],
        ["스프링 미는 힘 (4개 합, 어림)", "약 23 N", "약 15.5 N", "눌림은 12-10 실측, 스프링 상수는 어림"],
        ["뚜껑 잡는 힘 (4곳, 어림)", "약 8 N (너트 + 자석)", "약 34 N (자석끼리 0.2)", "v7 = 스프링의 2.3배"],
        ["자석 자리 본체 / 뚜껑", f"너트 자리 / Ø8.5 × {b.MAG_SEAT}", f"Ø8.5 × {v.MAG_BODY_SEAT7} / Ø8.5 × {b.MAG_SEAT}", "뚜껑은 그대로"],
        ["나사 밑구멍", f"Ø{t.PILOT5}", f"Ø{v.PILOT7}", "시험 조각으로 확정"],
        ["바닥 나사 머리 깊이 · 본체 물림", f"{t.BOT_SINK + 0.35:.2f} · {bot5_eng}", f"{v.BOT_HEAD7} · {bot7_eng}", "3 × 10 기준"],
        ["위 모서리 밑구멍 · 끝 여유", f"{t.TOP_CSK_DEPTH5:.1f} · {-top5_margin} 모자람", f"{v.TOP_PILOT7} · {top7_margin}", ""],
        ["가운데 나사", f"밑에서 · 물림 {ctr5}", f"위에서 · 물림 {top_eng}", ""],
        ["접점 자리 · 탭 자리", f"{b.SQ} × {b.SQ} · 4.0", f"{v.SEAT7[0]} × {v.SEAT7[1]} · {v.TABW7}", "돌기 4곳"],
        ["버튼 · 스프링이 셀 가운데에서 비켜난 양", "1.0", f"{spring_off}", ""],
        ["짝 탭 끝 사이", f"{gap5}", "0", ""],
        ["납땜 홈 (아래)", f"{b.JUMP_Y:.0f} × {b.JUMP_X:.0f} × {zf - zj:.1f}", f"{gl_} × {gw_} × {gd_}", "깊이는 판 뒷면에서"],
        ["본체 바닥 턱", "없음", f"{v.LEDGE7_T} · Ø{v.LEDGE7_D}", ""],
        ["나사 · 너트 (팩 1개)", "나사 9 · 너트 4", "나사 13", "모두 3 × 10"],
        ["출력 시간 (판 설정 기준)", "위 2:29 · 아래 2:42 · 뚜껑 4:31 · 본체 7:37", " · ".join(f"{k} {hm(tim[g])[:-1].replace('시간 ', ':')}" for k, g in (("위", "top"), ("아래", "bottom"), ("뚜껑", "lid"), ("본체", "body"))),
         "v5는 PRINT_v6 실제 값, v7은 부피 비율로 어림"],
    ]
    fmt = lambda hits: "겹침 없음" if not hits else ", ".join(f"{a}↔{c} {q}" for a, c, q in hits)
    pm = min(r[2] for r in live)
    checks = [
        ["항목", "값", "판단"],
        ["간섭: v7 팩 부품끼리", fmt(res["v7"][0]), f"{res['v7'][1]}쌍 계산. 나사가 밑구멍에 물리는 곳은 뺌(겹쳐야 정상)"],
        ["간섭: v5 (비교용)", fmt(res["v5"][0]), f"{res['v5'][1]}쌍"],
        ["간섭: 검사판을 얹은 상태", fmt(res["gauge"][0]), f"{res['gauge'][1]}쌍. 스프링은 누르지 않은 길이 {b.SPRING_FREE}"],
        ["전기: 서로 다른 묶음 사이 가장 가까운 곳", f"{pm:.2f} mm", "P+ · P− · 위 짝 · 아래 짝 2개 (셀은 뺌)"],
        ["전기: 묶음 ↔ 나사 · 자석", f"{flo_min[2]:.2f} mm", f"{flo_min[0]} ↔ {flo_min[1]}"],
        ["자석 사이", f"{mag_gap}", "닿지 않음 · 목표 0.1~0.2"],
        ["아래 버튼 꼭대기 ↔ 턱 윗면", f"{btn_recess} 아래", "거꾸로 넣은 셀의 − 평면이 닿지 않음"],
        ["셀 + 꼭지 어깨 ↔ 턱", f"{shoulder}", "꼭지 실측 Ø5.75 × 1.0"],
        ["아래 스프링 ↔ 턱 구멍 벽", f"{spring_clear}", "스프링 밑 Ø7.5, 비켜난 양 0.3"],
        ["위 단독 접점 ↔ 측정 구멍 둘레 받침", f"{probe_rim}", "판이 구멍 가장자리에 걸치는 폭"],
        ["바닥 나사 끝 ↔ 밑구멍 바닥", f"{bot7_margin}", f"머리 밑 판 살 {bot7_web}"],
        ["위 나사 끝 ↔ 밑구멍 바닥", f"{top7_margin}", f"자석 나사 밑구멍과 {pilot_gap}"],
        ["자석 나사 끝 ↔ 밑구멍 바닥", f"{mag_margin}", "본체 · 뚜껑 같음"],
        ["본체 자석 자리 벽 (바깥 · 셀 입구)", f"{mwall} · {mcell}", "v5 너트 자리(2.15 · 2.49)와 비슷"],
        ["납땜 홈: 선 다리 · 납", "홈 안", "다리는 구멍 안쪽 끝, 납 Ø1.1까지 홈 깊이 1.0 안"],
    ]
    notdone = [
        "셀 방향 열쇠(버튼 칸 턱 구멍 Ø7.0, 자료 K2 · K3): 셀 + 꼭지 Ø5.75에 셀이 구멍 안에서 움직이는 양을 더하면 여유가 0~0.25라 뺐습니다. 대신 턱 Ø10.4 · 표시 · 검사판으로 막습니다. 셀 구멍 끝을 Ø19.0으로 좁히는 것도 같이 뺐습니다.",
        "한 판에 같은 종류 접점만 모으기: 판을 돌려 끼우면 두 셀이 단락될 수 있어 하지 않습니다.",
        "나사 구멍 둘레 벽 3겹(자료 N3): 모델이 아니라 슬라이서 설정입니다. 출력 파일을 만들 때 넣습니다.",
        "뚜껑 몸통 틈(C3): 지금 조립은 나사로 억지로 눌러 둔 것이라 참고하지 않았습니다.",
        "출력용 파일(STL · G-code): 내일 팀 의논에서 정한 뒤 만듭니다.",
    ]
    follow = [
        "측정 스테이션: 팩을 180° 돌려 놓고 + · − 선 두 가닥을 바꿉니다. 팩이 1.5 높아져 스프링 높이(너트)를 다시 맞춥니다.",
        f"로봇: 팩 높이 {TH5:.2f} → {TH7:.2f}. 잡는 높이 · 놓는 높이를 티칭할 때 이 값으로 합니다(아직 티칭 전).",
        "R1 셀 넣기: + 위 셀이 B · D(본체 + 표시 쪽)입니다.",
        "납땜 받침(지그): 두 접점 가운데 사이가 26 → 24.6입니다(짝 0.7씩 안쪽).",
    ]
    tests = [
        "구멍 시험 조각(Ø2.4~2.8, 이미 드린 G-code)에 실제 나사를 넣어, 손으로 끝까지 돌고 헛돌지 않는 가장 작은 구멍을 고릅니다 → 밑구멍 값 확정.",
        "접점 자리: 판을 눌러 넣으면 돌기가 잡고 뒤집어도 빠지지 않는지. 너무 빡빡하면 돌기 0.25 → 0.15.",
        "시험대: 셀 4개를 넣고 나사 없이 뚜껑을 덮어 손을 놓았을 때 뜨지 않는지, 누르고 흔들어도 전압(약 14~16 V)이 끊기지 않는지. 뜨면 본체 +1.8(접점 한계 2.2).",
        "셀을 하나씩 거꾸로 넣어 보기(위 · 아래): 전압이 안 나와야 하고 열이 나지 않아야 합니다.",
        "검사판: 일부러 스프링과 버튼을 바꿔 넣고, 판이 뜨는지 · 구멍에 버튼이 보이는지 확인합니다.",
        "납땜한 짝 양 끝 저항 0 Ω, 서로 다른 짝 사이는 끊김.",
        "측정 자리: 팩을 180° 돌려 놓고 선을 바꾼 뒤 멀티미터 · 스테이션 모두 양수 전압.",
    ]
    tools = [
        "3 × 10 접시머리 철판피스 13개: 바닥 2 · 위 접점판 3 · 자석 8 (구매 요구서의 자석용 나사와 같은 것)",
        "접시 자석 8개: 뚜껑 4개는 한 종류, 본체 4개는 다른 종류(N형 · S형). 조이기 전에 한 쌍씩 대 보아 당기는지 확인",
        "Ø0.8 주석 도금 선(또는 저항 다리) 짝 3개분, 실납 · 플럭스",
        "검사판 2장(출력, 제안)",
        "이제 필요 없는 것: M5 육각너트 · 순간접착제",
    ]
    asm7 = [
        {"t": "④ 아래 접점판", "d": "판을 놓습니다. 자리 옆 표시: ◎ = 스프링(B · D), ● = 버튼(A · C)."},
        {"t": "아래 접점 짝 2개", "d": "A–B, D–C 짝을 판 밖에서 납땜(탭 끝 구멍에 Ø0.8 선 ㄷ자)한 뒤, 선이 홈으로 가게 뒤집어 자리에 눌러 넣습니다. 아래용 검사판을 얹어 확인합니다."},
        {"t": "③ 본체 + 바닥 나사 2개", "d": "본체를 핀에 맞춰 얹고 밑에서 3 × 10 접시머리 2개를 조입니다(머리가 밑면에서 3.0 들어감)."},
        {"t": "본체 자석 4개", "d": "모서리 자리에 본체용 자석을 접시 쪽이 위로 넣고 3 × 10으로 고정합니다. 자석 면이 윗면보다 0.15 낮습니다."},
        {"t": "셀 4개", "d": "본체 + 표시가 있는 B · D 구멍은 + 가 위, A · C는 − 가 위로 넣습니다."},
        {"t": "② 뚜껑 몸통 + 자석 4개", "d": "뚜껑 몸통 밑면 자석 자리에 뚜껑용 자석(본체와 다른 종류)을 접시 쪽이 밖으로 고정합니다. 본체 자석에 대 보아 네 곳 모두 당기는지 먼저 확인."},
        {"t": "① 위 접점판 + 위 접점", "d": "위 접점판을 뒤집어 놓고 B–C 짝(납땜한 것)과 단독 A(스프링) · D(버튼)를 눌러 넣고 위용 검사판으로 확인합니다. 뚜껑 몸통을 거꾸로 핀에 맞춰 얹고 함께 뒤집습니다."},
        {"t": "위에서 나사 3개 → 덮기", "d": "위 접점판 윗면에서 3 × 10 접시머리 3개(모서리 2 · 가운데 1)를 조인 뒤, 뚜껑 묶음을 본체에 덮습니다(자석이 잡음). 윗면 D(+) · A(−) 구멍 사이 약 14~16 V."},
    ]
    asm5 = [
        {"t": "④ 아래 접점판", "d": "자리 표시가 없어 스프링 · 버튼 자리를 도면으로 확인해야 합니다."},
        {"t": "아래 접점 짝 2개", "d": "탭 끝 사이 1.4를 납으로 메웁니다(홈 깊이 2.6, 탭 끝이 떠 있음)."},
        {"t": "③ 본체 + 바닥 나사 2개", "d": "머리가 밑면에서 1.35만 들어가 본체 물림 5.35."},
        {"t": "본체 M5 너트 4개", "d": "너트 자리에 순간접착제로 붙입니다."},
        {"t": "셀 4개", "d": "설계는 A · C가 + 위(팀은 B · D를 + 위로 조립)."},
        {"t": "② 뚜껑 몸통 + 자석 4개", "d": "자석 자리 3.05 (실물로 딱 맞음)."},
        {"t": "① 위 접점판 + 위 접점", "d": "짝 A–D · 단독 B · C (설계 배치)."},
        {"t": "나사: 위에서 2 · 밑에서 1", "d": "모서리 2개는 밑구멍 6.0이라 1.45 모자라고, 가운데는 둥근머리 자리라 접시머리가 1.85만 물립니다."},
    ]
    data = {"title": "팩 하우징 v7 개선안 (목업) — v5와 비교",
            "subtitle": f"12-09 밤. v5(다른 컴퓨터에서 뽑아 팀이 조립한 판)를 바탕으로 12-09 확인 · 실측 결과를 넣은 판입니다. 셀 68.3 · 스프링 11.1 · 나사 3 × 10 · 꼭지 Ø5.75 × 1.0은 실측값, 힘은 어림입니다. "
                        "디자인 확정 전이라 출력 파일은 만들지 않았습니다. 내일 팀 의논에서 주황(제안) 항목을 정해 주세요.",
            "meshes": meshes, "instances": insts, "groups": groups, "points": P, "dims3d": D3, "tags": TAGS,
            "changes": changes, "cmp": cmp_rows, "checks": checks, "notdone": notdone, "follow": follow, "tests": tests, "tools": tools,
            "asm": {"v7": asm7, "v5": asm5}}
    html = (HERE / "viewer_v7_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    VIEWER.write_text(html, encoding="utf-8")
    tri = sum(mm["n"] for mm in meshes.values())
    print(f"뷰어: 형상 {len(meshes)}종, 부품 {len(insts)}개, 삼각형 {tri}, 파일 {len(html.encode('utf-8')) / 1e6:.2f} MB → {VIEWER}")
