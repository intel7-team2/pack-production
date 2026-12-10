"""C3 계열 목업 뷰어 만들기 (2026-12-04 저녁). C · C2는 빼고 C3(둥근 돌기 가이드)와 C3-R(산맥형 선 가이드)만 보여 준다.
디자인 확정 전이라 뷰어(HTML) 하나만 만든다.

실행 (3d-housing/v10/model 에서, CadQuery 2.8 이 있는 파이썬):
    python build_c3.py
결과: ../팩_C3_뷰어.html
"""
import json
import math
from pathlib import Path

import cadquery as cq

import pack_model as b
import pack_top as t
import build_top as bt
import review_c3 as rv
import drawings_c3 as dw
from build_top import located, scenes, interference, net_clearance, guide_reject, guide_walls, nut_walls, old_hole_fit
from build_viewer import estimate, hm, mesh_blob, T_M, T0, T_H

HERE = Path(__file__).resolve().parent
VIEWER = HERE.parent / "팩_C3_뷰어.html"
h = b.h
SCS = ("v5m", "v5", "c3r", "c3")          # v5 · v5m = 12-09 다른 컴퓨터 출력 묶음 PRINT_v5 치수로 맞춘 판 / 거기에 자석 위아래
NAME = {"c3": "C3 (둥근 돌기)", "c3r": "C3-R (산맥형)", "v5": "v5 그대로 (철 너트)", "v5m": "v5 + 자석 위아래"}
bt.EXPECTED += [("body_c3r", "m3_c3r_"), ("top_c3r", "m3lid_c3r_"), ("lid_c3r", "magscrew_c3r_")]
for _v in t.V5:                                          # 나사가 밑구멍에 물리는 곳
    bt.EXPECTED += [(f"body_{_v}", f"m3_{_v}_"), (f"top_{_v}", f"m3lid_{_v}_"), (f"lid_{_v}", f"magscrew_{_v}_"),
                    (f"lid_{_v}", f"m3top_{_v}_"), (f"body_{_v}", f"magscrew_body_{_v}_")]

FDM_HOLE = 0.25          # ★ 출력하면 구멍이 이만큼 작아진다고 봄 (DP200 · PLA, 시험 조각으로 확인)
CELL_D_LO = 18.0         # 실제 셀이 흔히 18.0~18.3 (가정 A1은 최대 18.6)


def ridge_reject():
    """C3-R: 뚜껑을 돌려 덮을 때 뚜껑 등성이가 본체 등성이에 겹치는 곳 수. 0°는 모두 골에 들어가야 함."""
    out = {}
    for a in (0, 90, 180, 270):
        lid_r = {(x + a) % 360 for x in t.LID_RIDGES}
        lid_g = {(x + a) % 360 for x in t.BODY_RIDGES}
        clash = len(lid_r & set(t.BODY_RIDGES))
        fit = lid_r == set(t.LID_RIDGES) and lid_g == set(t.BODY_RIDGES)
        out[a] = (clash, fit)
    return out


def wire_pts(core, extra, ang, n=480):
    w = t.d_wire(core, extra, 0)
    r = math.radians(ang)
    pts = []
    for i in range(n):
        p = w.positionAt(i / n, mode="length")
        pts.append((p.x * math.cos(r) - p.y * math.sin(r), p.x * math.sin(r) + p.y * math.cos(r)))
    return pts


def ridge_walls():
    """C3-R 골 입구(면) 둘레에서 셀 깔때기 · 바깥 면 · 너트 자리(본체) / 자석 자리(뚜껑)까지 가장 얇은 곳."""
    res = {}
    for part, angs, fun_r, corner_r in (("body", t.LID_RIDGES, b.HOLE_D / 2 + b.FUN_R, t.NUT_POCKET_AF / math.sqrt(3)),
                                        ("lid", t.BODY_RIDGES, b.LID_HOLE_D / 2 + b.LID_FUN_R, t.MAG_SEAT_D3 / 2)):
        pts = [p for a in angs for p in wire_pts(t.RG_BASE, t.RG_MOUTH, a)]
        cell = min(math.dist(p, s) for p in pts for s in b.SLOTS.values()) - fun_r
        outer = min(b.BODY / 2 - max(abs(p[0]), abs(p[1])) for p in pts)
        corner = min(math.dist(p, c) for p in pts for c in b.CORNERS) - corner_r
        res[part] = (cell, outer, corner)
    return res


def ridge_wall_at(d):
    """C3-R 골 ↔ 셀 깔때기 벽을 면에서 d mm 아래에서 (골 · 깔때기 둘 다 아래로 갈수록 좁아짐)."""
    f = d / t.RG_DEPTH
    core = tuple(x + (y - x) * f for x, y in zip(t.RG_BASE[:3], t.RG_TOP[:3])) + (0.0,)
    extra = (t.RG_BASE[3] + t.RG_MOUTH) * (1 - f) + (t.RG_TOP[3] + t.RG_CLR) * f
    res = []
    for angs, r0, fr, fz in ((t.LID_RIDGES, b.HOLE_D / 2 + b.FUN_R, b.FUN_R, b.FUN_Z),
                             (t.BODY_RIDGES, b.LID_HOLE_D / 2 + b.LID_FUN_R, b.LID_FUN_R, b.LID_FUN_Z)):
        r = r0 - fr * min(d, fz) / fz
        res.append(min(math.dist(p, s) - r for a in angs for p in wire_pts(core, extra, a, 240) for s in b.SLOTS.values()))
    return min(res)


def rot_hold(v, items_by):
    """뚜껑을 제자리에서 조금씩 돌려 본체와 처음 겹치는 각도 (가이드가 돌림을 잡는 정도)."""
    body = located(items_by[f"body_{v}"])
    lid = located(items_by[f"lid_{v}"])
    for k in range(1, 41):
        a = 0.1 * k
        if body.intersect(lid.rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), a)).Volume() > 0.05:
            return a
    return None


if __name__ == "__main__":
    items = t.placements(SCS)
    by = {it["name"]: it for it in items}
    locs = {it["name"]: located(it) for it in items}

    hits, pairs = interference(items)
    print(f"간섭 검사: {pairs}쌍 →", "겹침 없음" if not hits else hits)
    nets = {sc: net_clearance({n: s for n, s in locs.items() if sc in scenes(by[n]["sc"])}) for sc in SCS}
    for sc in SCS:
        print(f"[{sc}] 전기 거리:", [(a, c, round(d, 2)) for a, c, d in nets[sc][:4]])

    grej, rrej = guide_reject(), ridge_reject()
    g_ok = grej[0] == (0, True) and all(grej[a][0] > 0 for a in (90, 180, 270))
    r_ok = rrej[0] == (0, True) and all(rrej[a][0] > 0 for a in (90, 180, 270))
    gw_lid, gw_body, gw_out = guide_walls()
    rw = ridge_walls()
    rw_min = min(min(v) for v in rw.values())
    rw_1 = ridge_wall_at(1.0)
    nw_out, nw_cell = nut_walls()
    hold = {v: rot_hold(v, by) for v in SCS}
    print(f"돌기 {grej} {g_ok} / 산맥 {rrej} {r_ok}")
    print(f"벽: 돌기 구멍 뚜껑 {gw_lid:.2f} 본체 {gw_body:.2f} 바깥 {gw_out:.2f} / 산맥 골 {rw} / 너트 {nw_out:.2f} {nw_cell:.2f}")
    print(f"돌림 잡는 각: {hold}")

    # 받아 주는 어긋남
    ub, vob, vmb, rb = t.RG_BASE
    ut, vot, vmt, rt = t.RG_TOP
    base_out, base_in, base_len = vob + rb, vmb - rb, ub + rb
    top_out, top_in, top_len = vot + rt, vmt - rt, ut + rt
    cap_out = base_out + t.RG_MOUTH - top_out
    cap_in = top_in - (base_in - t.RG_MOUTH)
    cap_len = base_len + t.RG_MOUTH - top_len
    cap_boss = t.LG_HOLE / 2 + t.LG_FUN - (t.LG_D / 2 - t.LG_TIP)
    ang_in = math.degrees(math.atan((top_in - base_in) / t.RG_H))
    ang_out = math.degrees(math.atan((base_out - top_out) / t.RG_H))
    ang_end = math.degrees(math.atan((base_len - top_len) / t.RG_H))
    play_cell = (b.LID_HOLE_D - b.CELL_D_NOM) / 2

    # 기존 스프링 ↔ 윗면 구멍
    hole_pitch = abs(t.OLD_PROBES["P+"][1] - t.OLD_PROBES["P-"][1])     # 팩 윗면 측정 구멍 간격 = 스프링 간격 (12-04 밤 실측 30)
    probe_off = hole_pitch / 2 - h                                      # 스프링이 셀 가운데에서 바깥으로 비켜 닿는 거리
    off_pitch, off_guide = 0.5, b.GUIDE_CLR / 2                         # 간격을 자로 잰 오차 ±1 mm → 한쪽 0.5
    off_liner, off_rail = (t.LINER_IN - b.JIG) / 2, (t.RAIL_IN - b.JIG) / 2
    off_l, off_n = off_pitch + off_guide + off_liner, off_pitch + off_guide + off_rail
    off_stop = 1.0                                                      # ★ 스토퍼에서 멈추는 위치가 흔들리는 양 (어림, 실측 필요)
    off_x = off_guide + off_stop
    off_all = math.hypot(off_l, off_x)
    tip_margin = b.CT_H / 2 - (probe_off + t.OLD_SPRING_R[1])           # 스프링 끝 가장자리 ↔ 접점 판 끝 (그 너머는 탭)
    fun_d = t.TOP_PROBE_D + 2 * t.PROBE_FUN["c3r"]
    rim_t = b.TOP_T - t.PROBE_FUN["c3r"] - b.SQ_DEPTH_TOP
    skin = b.TOP_T - (t.LID_ENGAGE3 + 0.5) + 0.1
    mag_out = b.BODY / 2 - b.MAG_POS - t.MAG_SEAT_D3 / 2
    mag_cell = min(math.dist(c, s_) for c in b.CORNERS for s_ in b.SLOTS.values()) - (b.LID_HOLE_D / 2 + b.LID_FUN_R) - t.MAG_SEAT_D3 / 2
    gb = locs["gauge"].BoundingBox()
    fit = old_hole_fit(t.PROBE_FUN["c3"])
    ring_gap = t.Z_OLD_TIP + t.OLD_SPRING_LEN - t.TOTAL_H

    # 셀 구멍 판단
    bore_l = t.BODY_H - b.FUN_Z - 0.5
    c_nom = (b.HOLE_D - FDM_HOLE - b.CELL_D_NOM) / 2
    c_max = (b.HOLE_D - FDM_HOLE - b.CELL_D) / 2
    c_lo = (b.HOLE_D - FDM_HOLE - CELL_D_LO) / 2
    tilt_max = math.degrees(math.atan(2 * c_max / bore_l))
    tilt_nom = math.degrees(math.atan(2 * c_nom / bore_l))
    cell_top = t.FACE_BOT + b.SPRING_WORK + b.CELL_L
    stick = cell_top - t.Z_LID
    web = b.PITCH - b.HOLE_D
    press = b.SPRING_FREE - b.SPRING_WORK
    l_lost = b.CELL_L - press
    press_650 = press - (b.CELL_L - 65.0)
    shoulder = t.FACE_TOP - (b.BUTTON_H - b.CT_T) - b.CELL_NUB_H
    gap_ledge = (t.Z_TP - b.LEDGE_T) - shoulder
    w_bot = cq.Compound.makeCompound([locs["w_ab"], locs["w_dc"]])
    gap_wbot = w_bot.distance(locs["bottom_c3r"])
    gap_ptc = min(locs[n].distance(locs["top_c3r"]) for n in ("ptc_ad", "ptc_ad_end"))
    relief_floor = (t.Z_LID_TAB - b.CT_T) - (t.Z_TP - t.RELIEF_D)
    relief = cq.Solid.makeBox(t.RELIEF_X, t.RELIEF_Y, t.RELIEF_D, cq.Vector(-h - t.RELIEF_X / 2, -t.RELIEF_Y / 2, t.Z_TP - t.RELIEF_D))
    relief_bore = min(relief.distance(cq.Solid.makeCylinder(b.LID_HOLE_D / 2, b.LID_CAP - b.LEDGE_T, cq.Vector(x, y, t.Z_LID)))
                      for x, y in (b.SLOTS["A"], b.SLOTS["D"]))
    print(f"PTC ↔ 위 접점판 {gap_ptc:.2f} / 탭 밑 ↔ 여유 홈 바닥 {relief_floor:.2f} / 홈 ↔ 셀 구멍 {relief_bore:.2f}")
    rej_bot, rej_lid = bt.pin_reject(t.C2_BOT_PINS, []), bt.pin_reject(t.C2_LID_PINS, [])

    est = {}
    for sc in SCS:
        g = m = 0.0
        for n in ("bottom", "body", "lid", "top"):
            gg, mm = estimate(by[f"{n}_{sc}"]["shape"].val())
            g += gg
            m += mm
        est[sc] = (g, m)
    ln_g, ln_m = estimate(by["liner_L"]["shape"].val())
    ga_g, ga_m = estimate(by["gauge"]["shape"].val())
    sj_g, sj_m = estimate(by["solder_jig"]["shape"].val())
    guide_g, guide_m = estimate(by["guide"]["shape"].val())
    for sc in SCS:
        print(f"출력 어림 {sc}: 팩 한 벌 {est[sc][0]:.0f} g, {hm(est[sc][1])}")
    print(f"덧판 1장 {hm(ln_m)} / 시험 조각 {ga_g:.0f} g {hm(ga_m)} / 납땜 지그 {hm(sj_m)}")

    live = {sc: [r for r in nets[sc] if r[1] in t.NETS] for sc in SCS}
    pm = min(r[2] for r in nets["c3r"] if {r[0], r[1]} == {"P+ (C 위 · 측정 접점)", "P− (B 위 · 측정 접점)"})
    nut_d = min(r[2] for r in nets["c3r"] if r[1] == "C3 철 너트 M5")

    # ───────── 뷰어 데이터 ─────────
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
    groups = [{"id": g, "label": lab.replace("C3 ", "").replace(" (C2 · C3)", ""), "color": list(col), "shell": shell, "kind": kind, "count": counts[g],
               "station": g in t.STATION, "off": False, "sc": sorted(group_sc[g]),
               "elec": g in ("cells", "ct_top", "ct_bot", "w_pack", "oldprobe")}
              for g, (lab, col, shell, kind) in t.GROUPS.items() if g in counts]

    E, ZL, TH = t.EXPLODE, t.Z_LID, t.TOTAL_H
    pack = ["top", "lid", "body", "bottom"]
    jig_set = ["jig", "guide", "jigpins"]
    sj, gp = t.SJ_POS, t.GAUGE_POS
    scr = 2 + 1 + 4
    reqs = [
        ("R1", "18650 4셀 직렬 팩. R1이 셀을 넣고, R2가 뚜껑을 덮고, R3가 집어 분류한다", "확정"),
        ("R2", "3D 프린터(DP200 1대)로 뽑을 수 있는 것만 설계한다. 알루미늄 판은 있는 그대로 쓴다", "확정"),
        ("R3", "팩은 지그에 올린 채 컨베이어를 탄다. 측정 자리(스토퍼)에서 멈추면 실린더가 위에서 찍는다", "확정"),
        ("R4", "전압 측정 단자는 팩 윗면에 두고, 측정 접점이 구멍으로 바로 닿게 한다", "확정"),
        ("R5", "뚜껑은 자석으로 붙이고, 구조는 같은 폭으로 쌓는 상자를 따른다", "확정"),
        ("R6", "겉에 쓸데없이 들어간 부분을 두지 않는다", "확정"),
        ("R7", "셀 입구를 넓게 해서 로봇이 정확하지 않아도 들어가게 한다. 팩은 66 × 66 (그리퍼가 잡는 폭)", "확정"),
        ("R8", "측정 설비는 대충 와도 측정된다. 로봇 · 컨베이어 오차는 설비 쪽 기구로 받아 준다", "확정"),
        ("R9", "배선 길을 홈으로 정하지 않는다. 우리가 할 수 있는 배선이어야 한다", "확정"),
        ("R10", "마감 12-22, 프린터 1대. 디자인 확정 전에는 목업만 만든다", "확정"),
        ("R12", "접점은 넓은 판에 얹어 층 사이에 끼워 고정한다", "확정"),
        ("R13", "포고핀은 없다. 측정 접점이 팩 안 접점에 바로 닿게 한다", "확정"),
        ("R14", "조립이 쉬워야 한다 (비대칭 핀 · 나사 줄이기 · 납땜 지그)", "확정"),
        ("R15", "자석이나 다른 힘에 뚜껑 방향이 틀어지지 않게, 위 2개 · 아래 2개가 엇갈려 끼워지는 가이드", "확정"),
        ("R16", "셀을 넣을 때 셀이 끌려가지 않게 본체는 철 조각, 자석은 뚜껑에만. 12-09: 실물로 넣어 보니 셀 끌림 문제 없음 → 본체에도 자석을 넣는 안(자석 위아래)을 검토 중", "재검토"),
        ("R17", "기존 측정 스테이션(2축 실린더 · 검은 브래킷 · 원뿔 스프링 2개 · 전압계)을 그대로 쓰고 팩을 맞춘다", "확정"),
        ("R18", "로봇이 흔들려도 뚜껑이 부드럽게 들어가게, 곡선과 비스듬한 면이 있는 선 형태 가이드(산맥 느낌)를 더 만든다. 둥근 돌기 판도 남긴다 (12-04 저녁)", "이번 안"),
        ("R19", "셀 구멍이 너무 빡빡하면 조금 키운다. 팩 크기는 그리퍼 한도 안에서 (12-04 저녁)", "이번 안"),
        ("R20", f"기존 측정 스프링 두 개의 간격은 {t.SPRING_PITCH:.0f} mm (12-04 밤 사용자 실측). 팩 윗면 구멍을 여기에 맞춘다", "확정"),
        ("R21", "치수를 그림 위에 적어 크기를 바로 알 수 있게 한다. 모델 전체를 점검해 고칠 곳은 고친다 (12-04 밤)", "이번 안"),
        ("A1", f"셀 길이 {b.CELL_L} · 지름 보통 {b.CELL_D_NOM} / 최대 {b.CELL_D} (12-04 셀 1개 캘리퍼스 사진, 여러 개는 실측 전)", "가정"),
        ("A9", "컨베이어: 벨트 2줄(40 · 틈 15) · 가이드 안쪽 105는 들은 값", "미확인"),
        ("A11", f"기존 스프링 원뿔 크기(끝 Ø{2 * t.OLD_SPRING_R[1]:.0f} · 위 Ø{2 * t.OLD_SPRING_R[0]:.1f}) · 길이 · 높이, 스프링 줄이 흐름을 가로지르는지, 스토퍼에서 스프링 줄까지 거리는 사진 어림", "미확인"),
        ("A12", f"M5 너트 높이 {t.NUT5_H} (자리 깊이 = 높이 + 0.2 = {t.NUT_POCKET_D:.1f}. 4.7짜리를 사면 4.9로 바꿈)", "미확인"),
        ("A13", "뚜껑 자석 4개가 철 너트에 붙는 힘 > 셀 스프링 4개가 뚜껑을 밀어 올리는 힘", "미확인"),
        ("A14", "지그 위 팩 방향을 무엇이 잡는지 (받침틀은 네모라 네 방향 모두 들어감)", "미확인"),
        ("A15", f"출력하면 구멍이 {FDM_HOLE} mm쯤 작아짐 (시험 조각으로 확인)", "가정"),
    ]
    trace = [
        ("측정 단자를 윗면으로: 셀 방향은 v10 그대로, 잇는 짝만 바꿈 (위 A–D, 아래 A–B · D–C)", "R3 · R4", "기본"),
        (f"위 접점판: 측정 구멍 Ø{t.TOP_PROBE_D} 2개를 스프링 간격 {hole_pitch:.0f}에 맞춤 (셀 가운데에서 {probe_off:.0f} mm 바깥), 입구 Ø{fun_d:.0f}. B · C 접점 탭은 바깥으로", "R4 · R13 · R17 · R20", "기본"),
        (f"팩 바닥 = 아래 접점판 한 장 (두께 {t.BOT_T:.0f})", "R2 · R9", "기본"),
        (f"셀 구멍 Ø{b.HOLE_D} · 입구 깔때기 Ø{b.HOLE_D + 2 * b.FUN_R:.1f}는 그대로 (빡빡하지 않음, 시험 조각으로 확인)", "R7 · R19", "기본"),
        ("비대칭 정렬 핀 (바닥 ↔ 본체, 뚜껑 몸통 ↔ 위 접점판)", "R14 · 판을 돌려 끼우면 단락", "기본"),
        (f"나사: 바닥 2 · 뚜껑 가운데 1 · 뚜껑 자석 4 = {scr}개", "R14", "기본"),
        ("본체 = M5 철 너트 4개, 뚜껑 = 접시 자석 4개 + M3×8", "R16", "기본"),
        ("측정 자리 폭 맞춤 덧판 2장, 컨베이어 흐름은 B · C 줄과 직각", "R8 · R17", "설비"),
        (f"C3-R: 산맥형 등성이 — 길이 {2 * base_len:.0f} · 가운데 폭 {base_out - base_in:.1f} · 높이 {t.RG_H:.0f}, 안쪽 비탈 {ang_in:.0f}° · 바깥 {ang_out:.0f}° · 끝 {ang_end:.0f}°",
         "R15 · R18", "C3-R"),
        ("C3-R: 평면 모양은 바깥 변을 따라 곧고 안쪽은 셀 깔때기 사이 빈 곳을 따라 활처럼 볼록 (벽 두께를 지키는 가장 긴 선)", "R18 · R6", "C3-R"),
        (f"C3: 둥근 돌기 Ø{t.LG_D:.0f} × {t.LG_H}, 구멍 Ø{t.LG_HOLE}", "R15", "C3"),
        (f"시험 조각: 셀 구멍 Ø{' · '.join(f'{d}' for d in t.GAUGE_D)} + 너트 · 자석 · 핀 자리", "R19 · A1 · A12 · A15", "시험"),
        (f"뚜껑 몸통 윗면 납땜 여유 홈 {t.RELIEF_X:.0f} × {t.RELIEF_Y} × {t.RELIEF_D} (A–D 탭 끝 아래)", "12-04 밤 검수 · 탭 밑 땜납이 위 접점판을 띄움", "C3 공통"),
        (f"A–D 사이 잇는 선 대신 PTC 퓨즈 (1812, {t.PTC_L} × {t.PTC_W})", "12-04 밤 검수 · 단락 보호", "C3 공통"),
        (f"너트 자리 맞변 {t.NUT_POCKET_AF} · 깊이 {t.NUT_POCKET_D:.1f} (너트 높이 + 0.2)", "검수 5 · 너트가 내려앉지 않게", "C3 공통"),
        (f"핀 구멍: 둥근 구멍 Ø{t.PIN_HOLE3} 1 + 긴 구멍 1, 베드 쪽 입구 모따기 {t.PIN_CHAMFER}", "검수 7 · 첫 층 퍼짐", "C3 공통"),
        (f"뚜껑 자석 자리 Ø{t.MAG_SEAT_D3}", "검수 18 · 자석이 끼어 깨짐", "C3 공통"),
        (f"가운데 나사 물림 {t.LID_ENGAGE3} → 윗면에 남는 살 {skin:.1f}", "검수 25", "C3 공통"),
    ]
    removed = [
        "C · C2 안(출력 측정 머리 · 실린더 · 가이드 봉, 본체 자석, 키 핀): 뷰어에서 뺌. 형상 코드는 pack_top.py에 남김",
        "셀 간격(26)을 늘리는 것: 하지 않음. 구멍 사이 벽이 이미 6.2이고, 팩이 커지면 그리퍼 · 받침틀 · 측정 위치가 다 바뀜",
        "셀 구멍을 미리 키우는 것: 하지 않음. 지금도 셀 홀더 보통값보다 1 mm쯤 헐거움 → 시험 조각으로 정함",
        "본체 철 조각을 판에서 잘라 쓰는 것: 하지 않음 (아래 '배선 준비물'과 답변 참고) → M5 너트 그대로",
        "바닥 접시(배선 공간), 측정 안착대, R3가 팩을 옮겼다 다시 집는 동작 (C 단계에서 뺌)",
        f"측정 구멍을 셀 가운데(간격 {b.PITCH:.0f})에 두는 것: 스프링 간격이 {t.SPRING_PITCH:.0f}이라 한쪽 {probe_off:.0f} mm씩 벗어나 허용(1.58)을 넘음 → 구멍을 {hole_pitch:.0f}에 맞추고 접점은 셀 가운데 그대로",
        "A–D 사이 가는 퓨즈 선: 4.4 mm 짧은 선은 열이 양쪽 탭으로 빠져 20 A에서도 가운데가 약 16 ℃밖에 안 오름 → 안 끊어지고 스프링이 먼저 달궈짐. 같은 자리에 PTC 퓨즈로 바꿈",
    ]
    stages = [
        "조건표 확인 (끝)",
        "가이드: 산맥형으로 출력함 (PRINT_v5, 끝)",
        "자석 위아래 + 성긴 라프트로 한 번 뽑아 보기 — 출력 파일 PRINT_v6_1209 만듦 (지금 여기)",
        "시험 조각 1개(40분): 라프트 떼기 · 자석 자리 · 자석용 나사",
        "한 벌 출력: 판 두 장(5시간 20분) → 뚜껑 몸통 + 본체(12시간 24분), 지그 받침틀(2시간 46분)",
        "라인에서 한 바퀴 → 수량 출력",
    ]
    vs = [
        ("", "C3-R: 산맥형 (선)", "C3: 둥근 돌기"),
        ("모양", f"길이 {2 * base_len:.0f} · 가운데 폭 {base_out - base_in:.1f} · 높이 {t.RG_H:.0f} 등성이, 등성이 폭 {top_out - top_in:.0f}, 양 끝은 완만하게 낮아짐",
         f"Ø{t.LG_D:.0f} × {t.LG_H} 돌기, 끝 모따기 {t.LG_TIP}"),
        ("자리", "변 가운데를 따라 4줄 (본체 동 · 남은 위로, 뚜껑 서 · 북은 아래로)", "변 가운데 점 4곳 (같은 배치)"),
        ("받아 주는 어긋남", f"안쪽 {cap_in:.1f} · 바깥쪽 {cap_out:.1f} · 변 방향 {cap_len:.1f} mm", f"±{cap_boss:.1f} mm"),
        ("들어가는 느낌", "비탈면에 길게 닿아 미끄러져 들어감. 걸릴 테두리가 없음", "둥근 테두리에 점으로 닿음. 기울어져 오면 테두리에 걸릴 수 있음"),
        ("돌림을 잡는 각 (제자리에서)", f"±{hold['c3r']:.1f}°" if hold["c3r"] else "확인 필요", f"±{hold['c3']:.1f}°" if hold["c3"] else "확인 필요"),
        ("잘못 돌려 덮으면", f"등성이끼리 길게 맞닿아 뜸 (180°면 {2 * t.RG_H:.0f} mm) → 0 V NG, 단락 아님", f"돌기 끝끼리 맞닿아 뜸 (180°면 {2 * t.LG_H:.0f} mm) → 0 V NG, 단락 아님"),
        ("가장 얇은 벽 (셀 깔때기 쪽)", f"면에서 {rw_min:.1f}, 1 mm 아래 {rw_1:.1f} mm", f"{min(gw_lid, gw_body):.1f} mm"),
        ("팩 한 벌 출력 어림", f"약 {hm(est['c3r'][1])}", f"약 {hm(est['c3'][1])}"),
        ("출력", "비탈면에 층 계단이 보이지만 기능에는 문제 없음", "쉬움"),
        ("판단", "로봇이 흔들릴 때 더 부드러움. 돌림은 조금 덜 잡지만 셀이 뚜껑 홈 안이라 충분", "단단하고 단순함. 끼울 때 걸림이 생기면 C3-R로"),
    ]
    asm = [
        ("", "지금 설계", "판단"),
        ("간섭 검사", "셀 ↔ 본체 · 뚜껑 · 접점 겹침 없음", "문제 없음"),
        ("본체 셀 구멍", f"Ø{b.HOLE_D}, 깊이 약 {bore_l:.0f} + 입구 깔때기 Ø{b.HOLE_D + 2 * b.FUN_R:.1f}", "그대로"),
        ("셀 지름", f"보통 {b.CELL_D_NOM} · 최대 {b.CELL_D}로 잡음", f"받은 셀 1개는 약 {b.CELL_D_NOM}(피복 포함, 캘리퍼스 사진). 여러 개를 재서 최대값 확인"),
        ("한쪽 틈 (출력 오차 반영)", f"최대 셀 {c_max:.2f} · 보통 {c_nom:.2f} · 가는 셀 {c_lo:.2f}", "빡빡하지 않음"),
        ("3D 프린트 셀 홀더와 비교", "홀더는 보통 Ø18.5~18.8로 꼭 끼움", "이 팩은 1 mm쯤 더 헐거움 (로봇이 넣으니 일부러)"),
        ("기울어도 들어가는 각", f"{tilt_max:.1f}° (최대 셀) ~ {tilt_nom:.1f}° (보통)",
         f"셀이 본체 위로 {stick:.1f} mm 나와 있음. 그리퍼는 자리 약 3 mm 위에서 놓음(끝까지 밀지 않음), 손가락은 대각선 → 이웃 셀 · 가이드에 안 닿음"),
        ("구멍 사이 벽 · 팩 크기", f"{web:.1f} · 66 × 66", "간격을 늘릴 이유 없음. 그리퍼 · 받침틀 · 측정 위치가 이 크기에 맞춰져 있음"),
        ("셀 길이 (위아래)", f"받은 셀 1개 약 {b.CELL_L}. 본체는 {t.CELL_L_DESIGN} 기준 그대로 → 스프링 {press:.1f} mm 눌림(설계 3.0)", f"본체를 높여 눌림을 되돌릴지 결정 필요. 셀 10개쯤 더 재서 길이 차이도 확인"),
        ("바꾸는 방법", "시험 조각 Ø19.4 · 19.8 · 20.2", "고른 지름을 본체에, 뚜껑은 +0.8. 깔때기 바깥 지름은 그대로 두어 가이드 · 너트 벽은 안 바뀜"),
    ]
    comp = [
        ("지그 위에 팩 올리기", f"±{b.GUIDE_LEAD:.0f} mm", "받침틀 벽의 비스듬한 안쪽 면 (v10과 같음)"),
        ("R1 셀 넣기", f"약 ±{(b.HOLE_D + 2 * b.FUN_R - b.CELL_D) / 2:.1f} mm", f"본체 입구 깔때기 Ø{b.HOLE_D + 2 * b.FUN_R:.1f} → Ø{b.HOLE_D}"),
        ("R2 뚜껑 덮기 ① 셀", f"약 ±{b.LID_FUN_R + (b.LID_HOLE_D - b.CELL_D) / 2:.1f} mm", "셀 윗부분이 뚜껑 홈 깔때기에 먼저 들어감 (가이드보다 약 15 mm 먼저)"),
        ("R2 뚜껑 덮기 ② 가이드", f"C3-R 안쪽 {cap_in:.1f} · 바깥 {cap_out:.1f} / C3 ±{cap_boss:.1f}", "마지막 4~4.5 mm에서 방향과 자리를 맞춤"),
        ("컨베이어 좌우", f"±{off_rail:.1f} → ±{off_liner:.1f} mm", "측정 자리 덧판 (들어오는 쪽 20 mm는 비스듬)"),
        ("컨베이어 앞뒤", "스토퍼", f"스토퍼 면에서 스프링 줄까지 {b.JIG / 2 - h:.0f} mm여야 함. 다르면 스토퍼에 덧대는 조각"),
        ("기존 스프링 ↔ 윗면 구멍", f"허용 {fit:.2f} mm", f"좌우 어긋남 {off_l:.1f} = 간격 실측 오차 {off_pitch:.1f} + 받침틀 {off_guide:.1f} + 덧판 {off_liner:.1f} / 앞뒤 {off_x:.1f} = 받침틀 {off_guide:.1f} + 스토퍼 {off_stop:.1f}(어림) / 둘 다 최대여도 {off_all:.2f}"),
        ("높이", "기존 스프링 나사의 너트", "실린더 끝에서 스프링이 3 mm쯤 눌리게"),
    ]
    checks = [
        ("출력 부품 · 지그와 다른 부품이 겹치는 곳", "없음" if not hits else f"{len(hits)}곳", f"장면 4개 각각, 셀 · 전선 포함 {pairs}쌍" + ("" if not hits else " · " + ", ".join(f"{a} ↔ {c}" for a, c, _ in hits[:6]))),
        ("C3-R 산맥형: 90° · 180° · 270° 돌려 덮으면", "모두 걸림" if r_ok else "확인 필요",
         f"등성이끼리 {rrej[90][0]} · {rrej[180][0]} · {rrej[270][0]}줄 맞닿음. 비켜 가려면 옆으로 {base_out - base_in:.1f} mm 밀려야 하는데 셀이 뚜껑 홈 안이라 ±{play_cell:.1f}까지만"),
        ("C3 둥근 돌기: 90° · 180° · 270° 돌려 덮으면", "모두 걸림" if g_ok else "확인 필요",
         f"돌기끼리 {grej[90][0]} · {grej[180][0]} · {grej[270][0]}곳 맞닿음, 비켜 가려면 {t.LG_D:.0f} mm"),
        ("C3-R 골 벽: 셀 깔때기 / 바깥 면 / 너트 · 자석 자리",
         " · ".join(f"{v:.1f}" for v in rw["body"]) + " mm (본체)", " · ".join(f"{v:.1f}" for v in rw["lid"]) + f" mm (뚜껑), 면에서 가장 얇은 곳. 1 mm 아래 셀 깔때기 쪽은 {rw_1:.1f}"),
        ("C3 돌기 구멍 ↔ 셀 깔때기 (뚜껑 / 본체)", f"{gw_lid:.1f} / {gw_body:.1f} mm", f"바깥 면까지 {gw_out:.1f}"),
        ("돌림을 잡는 각 (C3-R / C3)", f"±{hold['c3r']:.1f}° / ±{hold['c3']:.1f}°" if hold["c3r"] and hold["c3"] else str(hold),
         "뚜껑을 제자리에서 돌려 본체와 처음 닿는 각. 위 접점이 셀 위에 오는 데는 둘 다 충분"),
        ("너트 자리 벽 (바깥 면 / 셀 깔때기)", f"{nw_out:.1f} / {nw_cell:.1f} mm", "평평한 면이 셀 쪽을 보게 돌려 둠"),
        ("셀 ↔ 본체 구멍 한쪽 틈", f"{c_max:.2f} ~ {c_nom:.2f} mm", f"출력 오차 {FDM_HOLE} 반영, 최대 셀 ~ 보통 셀"),
        ("셀 길이: 스프링이 닿는 가장 짧은 셀", f"{l_lost:.1f} mm", f"받은 셀 {b.CELL_L}에서 {press:.1f} mm 눌림. 65.0 셀이면 {press_650:.1f} mm"),
        ("셀 어깨 ↔ 뚜껑 턱", f"{gap_ledge:.1f} mm", "+ 위 셀 (A · C)"),
        ("기존 스프링이 윗면 구멍에 들어가는 여유", f"{fit:.2f} mm" + (" ≥ " if fit >= off_all else " < ") + f"{off_all:.2f}",
         f"구멍 간격 {hole_pitch:.0f} = 스프링 간격. 좌우 {off_l:.1f} · 앞뒤 {off_x:.1f}가 함께 최대일 때 {off_all:.2f}. 덧판이 없으면 좌우만 {off_n:.1f} → 벗어남. (전: 구멍 간격 {b.PITCH:.0f} · 허용 1.58에 한쪽 {probe_off:.1f}씩 어긋남)"),
        ("스프링 끝이 닿는 자리", f"셀 가운데에서 {probe_off:.1f} mm 바깥", f"스프링 끝 가장자리에서 접점 판 끝까지 {tip_margin:.1f} mm, 그 너머는 탭(폭 {b.TAB_W:.0f}) → 늘 금속 위"),
        ("측정 구멍 둘레 턱 두께 (접점 판을 위에서 누름)", f"{rim_t:.1f} mm", f"입구 깊이 {t.PROBE_FUN['c3r']} · 입구 Ø{fun_d:.0f}"),
        ("위 접점판 가운데 나사 위에 남는 살", f"{skin:.1f} mm", "전 0.6"),
        ("뚜껑 자석 자리 벽 (바깥 면 / 셀 깔때기)", f"{mag_out:.1f} / {mag_cell:.1f} mm", f"자리 Ø{t.MAG_SEAT_D3}"),
        ("기존 머리 (스프링 고리) ↔ 팩 윗면", f"{ring_gap:.1f} mm", "스프링 말고는 팩에 닿지 않음 (사진 어림)"),
        ("P+ ↔ P−", f"{pm:.1f} mm", "기존 스프링 · 나사 포함"),
        ("전기가 다른 묶음끼리 가장 가까운 곳", f"{live['c3r'][0][2]:.1f} mm", f"{live['c3r'][0][0]} ↔ {live['c3r'][0][1]}"),
        ("철 너트 ↔ 전기 부품", f"{nut_d:.1f} mm", "너트는 어느 접점과도 안 닿음"),
        ("아래 잇는 선 ↔ 아래 접점판 / PTC ↔ 위 접점판", f"{gap_wbot:.1f} / {gap_ptc:.1f} mm", "잇는 선 자리 안 (PTC도 같은 자리에 들어감)"),
        ("납땜 여유 홈: 탭 밑 ↔ 홈 바닥 / 홈 ↔ A · D 셀 구멍", f"{relief_floor:.2f} / {relief_bore:.2f} mm",
         f"홈 {t.RELIEF_X:.0f} × {t.RELIEF_Y} × 깊이 {t.RELIEF_D}. 폭을 ±{t.RELIEF_Y / 2:.1f}로 줄여 A 셀 구멍 위 턱을 남김 (전에는 탭 밑 틈 0.09)"),
        ("뚜껑을 잘못 돌려 덮었을 때 전기", "단락 없음",
         "180°: 직렬은 되지만 측정 구멍이 A · D 위로 가서 0 V / 90° · 270°: B · D 셀 위아래가 모두 버튼이라 회로 끊김 → 0 V"),
        ("비대칭 핀: 판을 돌려 끼울 수 있나", "막힘" if rej_bot and rej_lid else "확인 필요", "바닥 · 뚜껑 모두 90° · 180° · 270°"),
        ("덧판 ↔ 지그 (한쪽)", f"{off_liner:.1f} mm", f"덧판 두께 {t.LINER_T:.1f}"),
    ]
    dims = [
        ("팩 외곽 (네 부품이 같은 폭)", f"{b.BODY:.0f} × {b.BODY:.0f}, R{b.EDGE_R:.0f}"),
        ("높이: 아래 접점판 / 본체 / 뚜껑 몸통 + 위 접점판", f"{t.BOT_T:.0f} / {t.BODY_H:.2f} / {b.LID_CAP} + {b.TOP_T}"),
        ("팩 높이 / 지그 위에 올렸을 때", f"{t.TOTAL_H:.2f} / {t.TOTAL_H + b.JIG_T:.2f}"),
        ("셀 구멍: 본체 / 뚜껑 / 간격", f"Ø{b.HOLE_D} (입구 Ø{b.HOLE_D + 2 * b.FUN_R:.1f}) / Ø{b.LID_HOLE_D} / {b.PITCH:.0f}"),
        ("C3-R 등성이 (밑 → 꼭대기)", f"길이 {2 * base_len:.0f} → {2 * top_len:.0f}, 가운데 폭 {base_out - base_in:.1f} → {top_out - top_in:.1f}, 높이 {t.RG_H:.0f}"),
        ("C3-R 등성이 자리 (변 가운데)", f"바깥 변 {base_out:.1f}, 가운데 안쪽 {base_in:.1f} (팩 가운데에서)"),
        ("C3-R 받는 골", f"입구 +{t.RG_MOUTH}, 바닥 쪽 +{t.RG_CLR}, 깊이 {t.RG_DEPTH:.1f}"),
        ("C3 둥근 돌기 / 구멍", f"Ø{t.LG_D:.0f} × {t.LG_H} (끝 {t.LG_TIP}) / Ø{t.LG_HOLE} 깊이 {t.LG_HOLE_D:.0f}, 입구 {t.LG_FUN}"),
        ("철 조각 / 자리", f"M5 육각너트 맞변 {t.NUT5_AF:.0f}, 높이 {t.NUT5_H} / 맞변 {t.NUT_POCKET_AF} 깊이 {t.NUT_POCKET_D:.1f}"),
        ("뚜껑 자석 / 자리", f"접시 구멍 자석 Ø{b.MAG_D}×3(실측) 4개 + 자석용 접시머리 나사(모델은 M3×{t.MAGSCREW_L:.0f}) / Ø{t.MAG_SEAT_D3}, 중심 ±{b.MAG_POS}"),
        ("윗면 측정 구멍 (P+ = C, P− = B)", f"Ø{t.TOP_PROBE_D}, 입구 Ø{fun_d:.0f}, 간격 {hole_pitch:.0f} (셀 간격 {b.PITCH:.0f}보다 한쪽 {probe_off:.0f} 바깥), 접점 뒷면까지 {t.BACK_DEPTH:.1f}"),
        ("정렬 핀 / 구멍", f"Ø{t.PIN_D:.0f} × {t.PIN_H:.0f} / 둥근 구멍 Ø{t.PIN_HOLE3} 1 + 긴 구멍 {t.PIN_HOLE3} × {t.PIN_HOLE3 + t.PIN_SLOT:.1f} 1, 입구 모따기 {t.PIN_CHAMFER}"),
        ("기존 스프링", f"간격 {t.SPRING_PITCH:.0f} (실측) / 원뿔 Ø{2 * t.OLD_SPRING_R[0]:.1f} → Ø{2 * t.OLD_SPRING_R[1]:.0f}, 눌렸을 때 {t.OLD_SPRING_LEN:.0f} (사진 어림)"),
        ("폭 맞춤 덧판 (출력 2장)", f"{t.LINER_X1 - t.LINER_X0:.0f} × {t.LINER_T:.1f} × {t.LINER_Z[1] - t.LINER_Z[0]:.0f}, 안쪽 간격 {t.LINER_IN:.1f}"),
        ("시험 조각", f"{gb.xlen:.0f} × {gb.ylen:.0f} × {gb.zlen:.0f} (끝 자리는 높이 {t.PAD_H:.0f}), 구멍 간격 {b.PITCH:.0f}"),
        ("고정 나사", f"M3×10 접시머리 2 (바닥) + M3×10 1 (뚜껑) + M3×{t.MAGSCREW_L:.0f} 접시머리 4 (자석)"),
        ("출력 어림: 팩 한 벌 (4개 따로)", f"C3-R 약 {est['c3r'][0]:.0f} g · {hm(est['c3r'][1])} / C3 약 {est['c3'][0]:.0f} g · {hm(est['c3'][1])}"),
        ("출력 어림: 덧판 2장 · 시험 조각 · 납땜 지그", f"약 {hm(2 * ln_m)} · {hm(ga_m)} · {hm(sj_m)}"),
        ("슬라이싱 값 (PRINT_v6, 12-09 · 자석 위아래)", "D 2시간 29분 · B 2시간 42분 · C 4시간 31분 · A 7시간 37분 = 17시간 19분 · 116.9 g / 지그 받침틀 2시간 46분 · 16.6 g / 시험 조각 40분"),
        ("라프트 값 (PRINT_v6)", "판 · 받침틀: 틈 0.30 · 바닥 줄 간격 3.0 / 본체 · 뚜껑 몸통: 틈 0.25 · 줄 간격 2.0 (v5는 0.20 · 1.0), 나머지 설정은 v5 그대로"),
    ]

    sec_x = {"axis": "x", "val": h, "flip": False}
    pd = [r for r in (("P+", "C"), ("P-", "B"))]
    points = [
        {"id": 1, "cat": "design", "label": "1", "scene": "c3r", "title": "측정 자리: 지그에 올린 채 기존 머리로 측정",
         "pos": [h, 0, t.Z_BRK + 14], "ex": E["oldhead"], "hi": ["oldhead", "oldprobe"],
         "desc": "팩은 지그에 올린 채 컨베이어를 타고 스토퍼에서 멈춥니다. 기존 2축 실린더가 검은 브래킷을 내리면 원뿔 스프링 두 개가 팩 윗면 구멍으로 들어가 직렬 양 끝(P+ = C 위, P− = B 위)에 닿습니다. 스프링 간격은 실측 30 mm이고 팩 윗면 구멍도 30에 맞췄습니다(셀 간격은 26). R3가 팩을 옮겼다 다시 집지 않습니다. 측정 자리 컨베이어 가이드 안쪽에 덧판 2장을 붙여 좌우를 잡습니다. 브래킷 · 실린더 · 전압계 · 컨베이어는 사진으로 어림한 참고 형상입니다. (조건 R3 · R4 · R17)",
         "show": None, "cam": {"yaw": -36, "pitch": 16, "dist": 640, "target": [0, 0, 95]}},
        {"id": 2, "cat": "design", "label": "2", "scene": "c3r", "title": "C3-R 산맥형 가이드 (선 형태)",
         "pos": [base_out - 2, 0, ZL + t.RG_H], "ex": E["body"], "hi": ["body", "lid"],
         "desc": f"본체 윗면 동 · 남 변과 뚜껑 밑면 서 · 북 변에 산등성이가 하나씩 있고, 각자 상대 쪽 골에 들어갑니다(엇갈림은 둥근 돌기 판과 같음). 평면 모양은 바깥 변을 따라 곧고, 안쪽은 셀 깔때기 사이 빈 곳을 따라 활처럼 볼록합니다. 벽 두께를 지키면서 넣을 수 있는 가장 긴 선입니다(길이 {2 * base_len:.0f}, 가운데 폭 {base_out - base_in:.1f}, 높이 {t.RG_H:.0f}). 단면은 안쪽 비탈 {ang_in:.0f}°, 바깥 {ang_out:.0f}°, 양 끝은 {ang_end:.0f}°로 완만하게 낮아지고, 등성이는 폭 {top_out - top_in:.0f}로 둥급니다. 받는 골은 입구에서 {t.RG_MOUTH}, 바닥 쪽에서 {t.RG_CLR} 틈이라 내려올수록 좁아지며 뚜껑을 가운데로 모읍니다. 그림은 뚜껑을 들어 올려 보여 줍니다. (조건 R15 · R18)",
         "show": ["body", "lid"], "explode": 70,
         "cam": {"yaw": -38, "pitch": 30, "dist": 250, "target": [0, 0, ZL + 15]}},
        {"id": 3, "cat": "design", "label": "3", "scene": "c3r", "title": "C3-R 단면: 등성이가 골에 들어간 모습",
         "pos": [-(base_out - 2), 0, ZL + 2], "ex": E["body"], "hi": ["body", "lid"],
         "desc": f"서쪽 변 가운데를 지나는 단면이고, 뚜껑을 6 mm 들어 보여 줍니다. 위의 뾰족한 산이 뚜껑 등성이, 아래 V자 홈이 본체 골입니다(동쪽 변은 반대로 본체 등성이가 뚜껑 골에 들어감). 뚜껑이 안쪽으로 {cap_in:.1f} mm, 바깥쪽으로 {cap_out:.1f} mm 어긋나 와도 비탈을 타고 미끄러져 들어갑니다(둥근 돌기는 ±{cap_boss:.1f}). 그 전에 셀 윗부분이 뚜껑 홈 깔때기에 먼저 들어가 큰 어긋남을 잡아 줍니다. 골 벽은 면에서 가장 얇은 곳이 {rw_min:.1f} mm(셀 깔때기 모서리 쪽)이고, 골과 깔때기가 둘 다 아래로 좁아져 1 mm만 내려가도 {rw_1:.1f} mm가 됩니다. (조건 R18 · R8)",
         "show": ["body", "lid", "top", "cells", "steel", "magnets", "ct_top", "ptc"], "clip": {"axis": "y", "val": 0.0, "flip": False}, "explode": 10,
         "cam": {"yaw": 0, "pitch": 2, "dist": 72, "target": [-22, 0, ZL + 2]}},
        {"id": 4, "cat": "design", "label": "4", "scene": "c3", "title": "C3 둥근 돌기 가이드 (먼저 만든 판)",
         "pos": [b.MAG_POS, 0, ZL + t.LG_H], "ex": E["body"], "hi": ["body", "lid"],
         "desc": f"본체 윗면에 돌기 2개(동 · 남), 뚜껑 밑면에 돌기 2개(서 · 북)가 있고 각자 상대 쪽 구멍에 들어갑니다. 돌기를 이웃한 두 변에 둔 이유: 마주 보는 변에 두면 180° 돌려도 돌기가 구멍에 그대로 들어갑니다. 180°로 덮이면 단락은 아니지만 측정 구멍이 A · D 위로 옮겨 가 0 V NG가 나고, 90° · 270°는 회로가 끊깁니다. 그래서 가이드는 단락이 아니라 안착과 측정 위치를 지키는 장치입니다. 이웃한 변이면 90° · 180° · 270° 어느 쪽으로 돌려도 돌기 끝끼리 맞닿아 뚜껑이 뜹니다(180°면 {2 * t.LG_H:.0f} mm). 셀이 뚜껑 홈 안에 있어 옆으로 ±{play_cell:.1f} mm밖에 못 움직이니 돌기가 비켜 가지 못합니다. 산맥형보다 단순하고 돌림을 더 단단히 잡지만, 둥근 테두리에 점으로 닿아 기울어져 오면 걸릴 수 있습니다. (조건 R15)",
         "show": ["body", "lid"], "explode": 70,
         "cam": {"yaw": -38, "pitch": 30, "dist": 250, "target": [0, 0, ZL + 15]}},
        {"id": 5, "cat": "design", "label": "5", "scene": "c3r", "title": "본체는 철 너트, 자석은 뚜껑에만",
         "pos": [b.MAG_POS, b.MAG_POS, ZL], "ex": E["mag_body"], "hi": ["steel", "magnets"],
         "desc": f"R1이 셀을 넣을 때 본체 자석이 셀(철 캔)을 끌던 문제를 없애려고, 본체 모서리 4곳에는 M5 육각너트(강 · 아연도금)를 넣습니다. 실물 자석은 바깥 Ø{b.MAG_D} · 구멍 Ø{t.MAG_HOLE} · 접시 자리 Ø{t.MAG_CSK}이고, 나사로 고정하면 접시 쪽이 너트를 봅니다. 그래서 너트와 바로 맞닿는 평평한 면은 폭 {(b.MAG_D - t.MAG_CSK) / 2:.1f} mm 고리뿐이고 나머지는 나사 머리(철)를 거칩니다. 붙는 힘은 계산으로 믿기 어려워 실물로 재야 합니다. 자리는 맞변 {t.NUT_POCKET_AF} · 깊이 {t.NUT_POCKET_D:.1f}(너트 높이 + 0.2)입니다. 바닥에 순간접착제를 조금 바르고 너트를 넣은 뒤 평평한 판으로 눌러 윗면과 맞춥니다. 접착제가 떨어져도 너트는 0.2 mm 넘게 내려가지 못합니다. 뚜껑에는 접시 구멍 자석 4개를 자리 Ø{t.MAG_SEAT_D3}에 놓고 자석용 접시머리 나사(발주품, 모델은 M3×{t.MAGSCREW_L:.0f}로 그림)로 고정하고 극은 맞추지 않아도 됩니다. 스테인리스(SUS)와 얇은 너트(DIN 439)는 쓰지 않습니다. (조건 R16, 가정 A12 · A13)",
         "show": ["body", "steel", "magnets", "screws_lid", "lid"], "xray": True, "explode": 30,
         "cam": {"yaw": -30, "pitch": 30, "dist": 230, "target": [16, 16, ZL + 6]}},
        {"id": 6, "cat": "design", "label": "6", "scene": "c3r", "title": "셀 구멍: 간섭 없음, 빡빡하지 않음",
         "pos": [-h, h, ZL - 20], "ex": E["body"], "hi": ["body", "cells"],
         "desc": f"셀 A · D를 지나는 단면입니다. 구멍 Ø{b.HOLE_D}에 셀 {CELL_D_LO}~{b.CELL_D}이면 한쪽 틈이 {c_max:.2f}~{c_lo:.2f} mm입니다(출력 오차 {FDM_HOLE} 뺀 값). 3D 프린트 셀 홀더는 보통 Ø18.5~18.8로 꼭 끼우는데, 이 팩은 로봇이 넣으니 1 mm쯤 더 헐겁게 되어 있습니다. 셀이 본체 위로 {stick:.1f} mm 나와 있습니다. 그리퍼는 셀 밑이 자리 약 3 mm 위에 오면 놓고(끝까지 밀지 않음), 손가락은 대각선으로 달아 이웃 셀 · 가이드를 피합니다. 간격 {b.PITCH:.0f} mm를 늘려도 얻는 것이 없고(구멍 사이 벽 {web:.1f}) 팩이 커지면 그리퍼 · 받침틀 · 측정 위치가 다 바뀌어서 그대로 둡니다. 지름은 시험 조각으로 정합니다. 셀 길이는 받은 셀 1개가 약 {b.CELL_L}(캘리퍼스 사진)입니다. 본체 높이는 {t.CELL_L_DESIGN} 기준 그대로라 스프링이 {press:.1f} mm 눌립니다(설계 3.0). (조건 R7 · R19, 가정 A1)",
         "show": ["body", "bottom", "cells", "ct_bot", "lid", "top", "ct_top", "steel", "magnets"], "clip": {"axis": "x", "val": -h, "flip": False},
         "cam": {"yaw": -90, "pitch": 4, "dist": 230, "target": [-h, 0, 44]}},
        {"id": 7, "cat": "design", "label": "7", "scene": "c3r", "title": "시험 조각: 셀 구멍 + 너트 · 자석 · 핀 자리",
         "pos": [gp[0], gp[1] - (b.PITCH + 4) / 2, t.GAUGE_H], "ex": E["tool"], "hi": ["gauge"],
         "desc": f"지름만 다른 구멍 3개(Ø{' · '.join(f'{d}' for d in t.GAUGE_D)}, 앞면 눈금 1 · 2 · 3개)입니다. 입구 깔때기의 바깥 지름은 본체와 같습니다. 실제 셀을 손으로 넣고 빼 보고, R1으로 몇 번 넣어 본 뒤 걸리지 않는 가장 작은 지름을 고릅니다. 고른 값을 본체에, 뚜껑은 그보다 0.8 크게 넣습니다. 깔때기 바깥 지름은 그대로라 가이드 · 너트 자리 벽은 바뀌지 않습니다. 끝의 낮은 자리에는 너트 자리(맞변 {t.NUT_POCKET_AF} · 깊이 {t.NUT_POCKET_D:.1f}), 자석 자리(Ø{t.MAG_SEAT_D3} + 나사 밑구멍), 핀(Ø{t.PIN_D:.0f})과 핀 구멍(Ø{t.PIN_HOLE3})이 하나씩 있어, 본체 한 벌(약 18시간)을 뽑기 전에 산 너트 · 자석이 맞는지 봅니다. 출력 약 {hm(ga_m)}. (조건 R19, 가정 A12 · A15)",
         "show": ["gauge"], "cam": {"yaw": -24, "pitch": 46, "dist": 235, "target": [gp[0] + 10, gp[1], t.GAUGE_H / 2]}},
        {"id": 8, "cat": "design", "label": "8", "scene": "c3r", "title": "단면: 기존 스프링이 윗면 구멍으로",
         "pos": [h, t.SPRING_PITCH / 2, TH], "ex": E["top"], "hi": ["oldprobe", "top"],
         "desc": f"셀 B · C를 지나는 단면입니다. 기존 브래킷의 원뿔 스프링 두 개는 간격이 {t.SPRING_PITCH:.0f} mm(실측)이고 셀 간격은 {b.PITCH:.0f}이라, 팩 윗면 구멍을 스프링 자리에 맞춰 셀 가운데에서 {probe_off:.0f} mm씩 바깥에 냈습니다. 접점은 셀 가운데 그대로 두고, B · C 접점의 탭을 바깥으로 돌려 스프링이 판 끝 쪽에 닿아도 금속 위에 있게 했습니다(스프링 끝에서 판 끝까지 {tip_margin:.1f} mm, 그 너머는 탭). 스프링은 구멍으로 {t.BACK_DEPTH:.1f} mm 내려가 접점 뒷면에 닿습니다. 입구를 Ø{fun_d:.0f}로 넓혀 들어가는 여유가 {fit:.2f} mm이고, 어긋남은 좌우 {off_l:.1f} · 앞뒤 {off_x:.1f}(스토퍼는 어림), 둘 다 최대여도 {off_all:.2f} mm입니다. 스프링 높이는 브래킷 나사의 너트로 맞춥니다. 머리의 다른 부분은 팩 위 {ring_gap:.1f} mm에서 멈춥니다. 원뿔 크기와 높이는 아직 사진 어림입니다. (조건 R17 · R20, 가정 A11)",
         "show": ["oldprobe", "oldhead", "top", "lid", "ct_top", "cells", "body", "steel", "magnets"],
         "clip": sec_x, "cam": {"yaw": -90, "pitch": 4, "dist": 170, "target": [h, 0, TH - 2]}},
        {"id": 9, "cat": "design", "label": "9", "scene": "c3r", "title": "측정 자리 폭 맞춤 덧판",
         "pos": [t.LINER_X0 + t.LINER_LEAD, t.LINER_IN / 2, t.LINER_Z[1]], "ex": E["liner"], "hi": ["liner"],
         "desc": f"지그(98)는 컨베이어 가이드 안쪽(105) 사이에서 좌우로 ±{off_rail:.1f} mm 움직입니다. 이대로면 스프링이 구멍을 벗어납니다(허용 {fit:.2f} mm). 측정 자리 {t.LINER_X1 - t.LINER_X0:.0f} mm 구간에만 두께 {t.LINER_T:.1f} 덧판을 붙여 지그를 ±{off_liner:.1f}로 잡습니다. 들어오는 쪽 {t.LINER_LEAD:.0f} mm는 비스듬합니다. 흐름 방향 위치는 스토퍼가 정합니다: 스토퍼 면에서 스프링 줄까지 {b.JIG / 2 - h:.0f} mm여야 하고, 다르면 스토퍼에 덧대는 조각으로 맞춥니다. (조건 R8 · R17)",
         "show": ["liner", "conveyor"] + jig_set + pack, "cam": {"yaw": 0, "pitch": 72, "dist": 520, "target": [-10, 0, 0]}},
        {"id": 10, "cat": "design", "label": "10", "scene": "c3r", "title": "뚜껑 두 장 = 가운데 나사 1 + 핀 2",
         "pos": [0, 0, ZL], "ex": E["lid"], "hi": ["lid", "screws_lid"],
         "desc": f"변 가운데가 가이드 자리라서, 뚜껑 몸통과 위 접점판은 가운데 M3×10 하나와 비대칭 핀 2개로 붙입니다. 핀이 방향을 잡고 나사가 조입니다. 아래에서 보면 뚜껑 밑면에 등성이 2줄(서 · 북), 골 2줄(동 · 남), 자석 4개, 가운데 나사 머리가 보입니다. 셀 스프링이 위 접점판을 밀어 올리는 힘은 가운데 나사 하나가 받으므로, 판 가장자리가 들뜨는지 첫 한 벌에서 확인합니다. 핀 구멍은 하나는 둥근 구멍 Ø{t.PIN_HOLE3}, 하나는 긴 구멍이라 출력 오차가 있어도 끼워지고, 나사 위에 남는 살은 {skin:.1f} mm입니다. (조건 R14 · R15)",
         "show": ["top", "lid", "screws_lid", "magnets", "ct_top"], "cam": {"yaw": -30, "pitch": -50, "dist": 300, "target": [0, 0, ZL + 10]}},
        {"id": 11, "cat": "design", "label": "11", "scene": "c3r", "title": "팩 바닥 = 아래 접점판 + 비대칭 핀",
         "pos": [t.C2_BOT_PINS[0][0], t.C2_BOT_PINS[0][1], t.BOT_T + t.PIN_H], "ex": E["bottom"], "hi": ["bottom"],
         "desc": f"측정을 위에서 하니 바닥에 배선 공간이 필요 없어, 팩 바닥은 두께 {t.BOT_T:.0f} 판 한 장입니다. 윗면에 A–B, D–C 짝 자리가 있고 잇는 선은 가운데 홈에 들어갑니다. 판 윗면의 Ø{t.PIN_D:.0f} 핀 2개를 일부러 비대칭으로 둬서 본체가 한 방향으로만 앉고, 위 접점판도 같은 방식이라 판을 90° 돌려 끼워 셀 두 개가 단락되는 일을 막습니다. 판을 반투명으로 보여 줍니다. (조건 R2 · R9 · R12 · R14)",
         "show": ["bottom", "ct_bot", "w_pack", "screws"], "xray": True, "cam": {"yaw": -28, "pitch": 40, "dist": 210, "target": [0, 0, 3]}},
        {"id": 12, "cat": "design", "label": "12", "scene": "c3r", "title": "셀 방향은 v10 그대로, 잇는 짝만 바뀜",
         "pos": [0, 0, 48], "ex": E["cell"], "hi": ["ct_top", "ct_bot"],
         "desc": "셀 방향(A · C가 + 위, B · D가 − 위)은 v10과 같아서 R1 셀 넣기 프로그램을 바꾸지 않습니다. 위: A–D 짝 + B · C 단독, 아래: A–B, D–C 짝. 직렬 순서는 C → D → A → B이고 양 끝이 모두 윗면으로 옵니다.",
         "show": ["cells", "ct_top", "ct_bot", "w_pack", "ptc", "oldprobe"], "cam": {"yaw": -36, "pitch": 18, "dist": 330, "target": [0, 0, 52]}},
        {"id": 13, "cat": "design", "label": "13", "scene": "c3r", "title": "공구: 접점 짝 납땜 지그",
         "pos": [sj[0], sj[1], t.SJ_T], "ex": 0, "hi": ["tool"],
         "desc": f"팩 안 세 짝(A–D, A–B, D–C)은 모두 스프링 하나 + 버튼 하나를 간격 {b.PITCH:.0f} mm로 잇는 같은 모양입니다. 지그에 두 접점을 앞면이 아래로 가게 놓으면 탭 끝 구멍이 맞춰지고, 잇는 선을 얹어 납땜하면 됩니다. 출력 약 {hm(sj_m)}. (조건 R14 · R9)",
         "show": ["tool"], "cam": {"yaw": -28, "pitch": 48, "dist": 150, "target": [sj[0], sj[1], t.SJ_T - 3]}},
        {"id": 14, "cat": "design", "label": "14", "scene": "c3r", "title": "검수 반영: 납땜 여유 홈 + PTC 퓨즈",
         "pos": [-h, 6, t.Z_TP + 4], "ex": E["ct_top"], "hi": ["ptc", "lid"],
         "desc": f"셀 A · D를 지나는 단면을 A–D 사이에서 가까이 본 것입니다(셀은 숨김). ① 탭 끝 구멍에 납을 넣으면 탭 밑으로 땜납이 볼록하게 맺히는데, 전에는 탭 밑과 뚜껑 몸통 사이 틈이 0.09 mm뿐이라 위 접점판이 떠서 셀 위 접촉이 약해질 수 있었습니다. 뚜껑 몸통 윗면 그 자리에 {t.RELIEF_X:.0f} × {t.RELIEF_Y} × 깊이 {t.RELIEF_D} 홈을 내 틈이 {relief_floor:.2f} mm가 됐습니다. 폭을 ±{t.RELIEF_Y / 2:.1f}로 줄여 A 셀 구멍 위 턱과의 살 {relief_bore:.2f} mm를 남깁니다. ② A–D 사이를 PTC 퓨즈로 이어, 팩 두 단자가 금속에 닿아 단락되면 PTC가 저항이 커지며 전류를 막습니다(식으면 돌아옴). 직렬 가운데라 팩 밖 단락은 모두 이 PTC를 지납니다. PTC 위로 위 접점판까지 {gap_ptc:.2f} mm 남습니다. 두 탭 끝 사이(1.4 mm)에 내열 테이프를 붙이고 전극에만 납을 조금 써서 땜납이 PTC 밑으로 이어지지 않게 합니다. (12-04 밤 검수)",
         "show": ["lid", "top", "ct_top", "ptc"], "clip": {"axis": "x", "val": -h, "flip": False},
         "cam": {"yaw": -70, "pitch": 22, "dist": 36, "target": [-h, 0, t.Z_TP + 0.3]}},
        {"id": 21, "cat": "wire", "label": "가", "scene": "c3r", "title": "아래: A–B, D–C 짝 2개",
         "pos": [0, h, t.Z_BOT_BACK], "ex": E["bottom"], "hi": [],
         "desc": "접점 두 개를 납땜 지그에 앞면이 아래로 가게 놓고 탭 끝 구멍을 녹색 선으로 이어 납땜합니다(짝마다 2곳). 짝을 뒤집어 아래 접점판 짝 자리에 놓으면 잇는 선이 가운데 홈에 들어갑니다. A · C 자리에는 스프링, B · D 자리에는 버튼이 옵니다.",
         "show": ["bottom", "ct_bot", "w_pack"], "xray": True, "cam": {"yaw": -10, "pitch": 34, "dist": 130, "target": [0, 6, 4]}},
        {"id": 22, "cat": "wire", "label": "나", "scene": "c3r", "title": "뚜껑: A–D 짝 + B · C 단독",
         "pos": [-h, 0, t.Z_LID_TAB], "ex": E["ct_top"], "hi": [],
         "desc": "A–D 짝은 잇는 선 대신 PTC 퓨즈(1812)를 두 탭 끝에 얹어 양 끝 전극을 납땜합니다(2곳). 위 접점판을 뒤집어 놓고 A–D 짝과 B · C 단독 접점을 자리에 놓으면 PTC는 잇는 선 자리 안에 들어갑니다. B · C는 납땜이 없고 탭을 바깥쪽(팩 가장자리 쪽) 탭 자리에 맞춰 놓기만 합니다. 측정 스프링은 셀 가운데에서 2 mm 바깥, 이 탭 쪽에 닿습니다. 측정은 기존 스테이션의 스프링이 B · C 접점 뒷면에 바로 닿으니 팩에서 따로 뽑는 선이 없습니다. 팩 하나에 납땜은 6곳입니다.",
         "show": ["top", "ct_top", "w_pack", "ptc"], "cam": {"yaw": -24, "pitch": -54, "dist": 170, "target": [0, 0, t.Z_TP + 2]}},
    ]
    # ───────── 12-09: PRINT_v5 치수판 + 자석 위아래 (v5m) ─────────
    mrec, mgap = t.MAG_BODY_REC5, t.MAG_BODY_REC5 + (b.MAG_SEAT - b.MAG_H)
    mwall = b.BODY / 2 - b.MAG_POS - t.MAG_SEAT_D5 / 2
    mcell = math.hypot(b.MAG_POS - h, b.MAG_POS - h) - (b.HOLE_D / 2 + t.FUN5[0]) - t.MAG_SEAT_D5 / 2
    mcan = math.hypot(b.MAG_POS - h, b.MAG_POS - h) - b.CELL_D_NOM / 2 - b.MAG_D / 2
    press5 = b.SPRING_FREE - (b.SPRING_WORK - t.BOT_LIFT5)
    v5pts = [
        {"id": 31, "cat": "design", "label": "31", "scene": "v5m", "title": "자석 위아래: 모서리 단면",
         "pos": [b.MAG_POS, b.MAG_POS, ZL], "ex": E["body"], "hi": ["magnets"],
         "desc": f"모서리 네 곳 모두 뚜껑 자석 바로 아래에 본체 자석이 옵니다. 본체의 육각 너트 자리(맞변 {t.NUT_AF5} · 깊이 {t.NUT_D5:.0f})를 뚜껑과 같은 자석 자리(Ø{t.MAG_SEAT_D5} + 나사 밑구멍 Ø{t.PILOT5} · 깊이 {b.SCREW_DEPTH:.0f})로 바꾼 것이 전부입니다. 뚜껑 몸통 · 위 접점판 · 아래 접점판은 v5 그대로라 이미 뽑은 것을 그대로 씁니다. 본체 자석은 윗면보다 {mrec} mm 낮게 앉혀서(자리 깊이 {b.MAG_H + mrec:.2f}) 자석끼리 {mgap:.1f} mm 떨어져 있습니다. 자석끼리 부딪혀 깨지지 않고, 나사 머리가 조금 튀어나와도 뚜껑이 뜨지 않게 하려는 값입니다(제안값, 시험 조각으로 확인). 발주한 접시 자석은 N극형 100 · S극형 100이라 뚜껑에 한 종류, 본체에 다른 종류를 쓰면 접시 면끼리 마주 보고 붙습니다. 같은 종류끼리는 밀어냅니다.",
         "show": ["body", "lid", "top", "magnets", "screws_lid"], "clip": {"axis": "y", "val": b.MAG_POS, "flip": False}, "explode": 0,
         "cam": {"yaw": 0, "pitch": 3, "dist": 52, "target": [b.MAG_POS - 3, b.MAG_POS, ZL]}},
        {"id": 32, "cat": "design", "label": "32", "scene": "v5m", "title": "본체 윗면: 너트 자리 → 자석 자리",
         "pos": [-b.MAG_POS, -b.MAG_POS, ZL], "ex": E["body"], "hi": ["body", "magnets"],
         "desc": f"본체 윗면에서 바뀌는 곳은 모서리 네 자리뿐입니다. 자석 자리 둘레 벽은 바깥 면까지 {mwall:.2f} mm, 셀 입구 깔때기까지 {mcell:.2f} mm로 너트 자리 때(2.15 · 2.49)와 거의 같습니다. 자석 가장자리에서 셀 캔까지는 {mcan:.1f} mm입니다. 위로 뚫린 막힌 구멍이라 서포트 없이 뽑힙니다. 너트 + 순간접착제 대신 나사로 고정하므로 다시 풀 수 있습니다. 가운데 극성 표시(+ −), 산맥형 등성이 · 골, 셀 구멍은 v5와 같습니다.",
         "show": ["body", "lid", "magnets", "screws_lid"], "explode": 70,
         "cam": {"yaw": -38, "pitch": 32, "dist": 250, "target": [0, 0, ZL + 15]}},
        {"id": 33, "cat": "design", "label": "33", "scene": "v5m", "title": "PRINT_v5 치수로 맞춘 곳 (G-code에서 되읽음)",
         "pos": [-b.BODY / 2, -b.BODY / 2, TH], "ex": E["top"], "hi": [],
         "desc": f"받은 출력 묶음에는 G-code만 있어서 층별 외벽 경로에서 치수를 되읽어 모델을 맞췄고, 맞춘 모델을 다시 같은 높이로 잘라 G-code와 층마다 비교했습니다(네 부품 모두 층 경계 1층짜리 차이만 남음). 내 12-04 모델과 달랐던 곳: 측정 구멍이 셀 가운데(간격 {b.PITCH:.0f}) · 입구 Ø12, B · C 위 접점 탭이 +X, 나사 밑구멍 Ø{t.PILOT5}, 위 접점판을 위에서 조이는 접시머리 2개, 아래 접점 자리 깊이 {t.SQ_DEPTH_BOT5}, 너트 자리 맞변 {t.NUT_AF5} · 깊이 {t.NUT_D5:.0f}, 자석 자리 Ø{t.MAG_SEAT_D5}, 핀 구멍 Ø{t.PIN_HOLE} 둥근 것 2개, 셀 입구 Ø{b.HOLE_D + 2 * t.FUN5[0]:.1f}, 본체 윗면 극성 표시, 베드 쪽 모서리 모따기, 납땜 여유 홈 없음. 아래 접점 자리가 {t.BOT_LIFT5} 얕아서 실물 셀({b.CELL_L}) · 스프링({b.SPRING_FREE}) 기준 스프링 눌림은 {press5:.1f} mm입니다(내 모델 {b.SPRING_FREE - b.SPRING_WORK:.1f}).",
         "show": None, "cam": {"yaw": -36, "pitch": 24, "dist": 330, "target": [0, 0, 45]}},
        {"id": 34, "cat": "design", "label": "34", "scene": "v5m", "title": "측정 구멍 간격 26 ↔ 기존 스프링 간격 30",
         "pos": [h, 0, TH - 7], "ex": E["top"], "hi": ["oldprobe"],
         "desc": f"v5의 윗면 측정 구멍은 셀 가운데(간격 {b.PITCH:.0f})에 있고, 기존 측정 스테이션의 스프링은 간격 {t.SPRING_PITCH:.0f}(12-04 실측)입니다. 스프링이 구멍 가운데에서 한쪽 {(t.SPRING_PITCH - b.PITCH) / 2:.0f} mm씩 바깥으로 비켜 내려옵니다. 그림의 원뿔 스프링 크기는 사진 어림이라, 실제로 구멍 벽에 닿는지는 실물로 내려 보아야 압니다. 이 부분은 v5 그대로 두었고 바꾸지 않았습니다.",
         "show": ["top", "lid", "ct_top", "oldprobe", "oldhead", "cells"], "clip": {"axis": "x", "val": h, "flip": True}, "explode": 0,
         "cam": {"yaw": 90, "pitch": 4, "dist": 95, "target": [h, 0, TH + 2]}},
    ]
    v5pts += [
        {"id": 35, "cat": "design", "label": "35", "scene": "v5m", "title": "출력 파일 PRINT_v6: 라프트 값만 바꿈",
         "pos": [0, -b.BODY / 2, 2.0], "ex": E["bottom"], "hi": ["bottom", "body", "lid", "top"],
         "desc": "네 부품을 3DWOX Desktop 1.6(DP200 · PLA)으로 다시 슬라이싱했습니다. v5 G-code에서 읽은 설정을 그대로 넣고 라프트 값 두 개만 바꿨습니다. 판 종류(위 · 아래 접점판, 지그 받침틀, 시험 조각)는 틈 0.20 → 0.30 · 바닥 줄 간격 1.0 → 3.0, 본체 · 뚜껑 몸통은 틈 0.25 · 줄 간격 2.0입니다. G-code에서 잰 바닥 줄이 베드에 닿는 넓이는 판이 약 40%(아래 접점판 4,786 → 1,854 mm²), 본체 · 뚜껑 몸통이 약 55%(본체 3,982 → 2,292 mm²)로 줄었습니다. 줄 사이가 비어 라프트가 휘면서 벗겨지게 하려는 것입니다(다른 팀 라프트와 같은 방식). 라프트를 까는 시간은 부품당 3~5분만 줄어듭니다. 새 G-code를 다시 읽어 머리말 값, 바닥 줄 간격, 부품 첫 층 높이를 확인했고, v5 G-code와 층마다 대조해 아래 접점판 · 위 접점판은 전 층이 같고 뚜껑 몸통은 0.1 mm 이내, 본체는 모서리 자석 자리만 다릅니다. 따로 뽑으면 D 2시간 29분 · B 2시간 42분 · C 4시간 31분 · A 7시간 37분(합 17시간 19분 · 116.9 g)입니다. 새 라프트 값은 아직 실물로 뽑아 보지 않았습니다. 파일: 팩하우징\\PRINT_v6_1209 (출력순서.txt)",
         "show": ["bottom", "body", "lid", "top"], "explode": 60,
         "cam": {"yaw": -36, "pitch": 20, "dist": 300, "target": [0, 0, 45]}},
        {"id": 36, "cat": "design", "label": "36", "scene": "v5m", "title": "지그 받침틀 (출력 파일에 넣음)",
         "pos": [b.JIG_OUTER, -b.JIG_OUTER, b.GUIDE_H], "ex": E["guide"], "hi": ["guide"],
         "desc": f"알루미늄 판({b.JIG:.0f} × {b.JIG:.0f}) 위에 올리는 틀입니다. 안쪽 {b.GUIDE_IN:.1f}(팩 {b.BODY:.0f} + 한쪽 {b.GUIDE_CLR / 2:.1f}), 벽 {b.GUIDE_WALL:.0f}, 높이 {b.GUIDE_H:.0f}(곧은 구간 {b.GUIDE_STRAIGHT:.0f} + 위쪽 45° 입구 {b.GUIDE_LEAD:.0f}). 모서리 귀 4곳에 구멍 Ø5.2와 M4 너트 자리(맞변 {b.NUT4_AF + 0.6:.1f} · 깊이 {b.GUIDE_NUT_DEPTH + 0.1:.1f})가 있고, 나사는 판 밑에서 위로 올라옵니다. 구멍 간격 {2 * b.JIG_OUTER:.0f} × {2 * b.JIG_OUTER:.0f}(판 모서리에서 {b.JIG / 2 - b.JIG_OUTER:.1f})는 판 사진에서 읽은 값이라 뽑기 전에 실제 판을 자로 재 보아야 합니다. 양면테이프로 붙일 때는 상관없습니다. 판 설정(틈 0.30 · 줄 간격 3.0)으로 2시간 46분 · 16.6 g, 기존 라프트 값 예비 파일도 같이 있습니다.",
         "show": ["jig", "guide", "jigpins", "bottom", "body"], "explode": 0,
         "cam": {"yaw": -36, "pitch": 34, "dist": 260, "target": [0, 0, 6]}},
    ]
    points = v5pts + points
    steps = [
        "접점 짝 3개를 납땜 지그에 놓고 납땜합니다. A–B · D–C는 잇는 선, A–D는 두 탭 끝 사이에 내열 테이프를 붙이고 PTC 퓨즈를 얹어 전극만 납땜. 하우징 밖에서, 한 곳 3초 안에 합니다(PLA는 약 60 ℃에서 물러짐).",
        "아래 접점판 짝 자리에 A–B, D–C 짝을 놓습니다. 잇는 선이 가운데 홈으로 가게 뒤집어 놓습니다.",
        "본체를 핀에 맞춰 얹고 밑에서 M3×10 접시머리 2개로 조입니다.",
        f"본체 윗면 모서리 자리 4곳에 접시 구멍 자석(본체용 종류)을 접시 쪽이 위를 보게 넣고 자석용 접시머리 나사로 고정합니다. 자석 면이 윗면보다 {t.MAG_BODY_REC5} mm 낮게 앉습니다. 자를 윗면에 대고 밀었을 때 자석이나 나사 머리에 걸리지 않아야 합니다. (전에는 M5 너트 + 순간접착제)",
        "위 접점판을 뒤집어 놓고 A–D 짝(PTC가 잇는 선 자리 안으로)과 B · C 단독 접점을 놓습니다. B · C 탭은 판에 파인 탭 자리 방향으로 놓습니다.",
        f"뚜껑 몸통을 핀에 맞춰 덮고 밑에서 가운데 M3×10 1개, 위에서 모서리 접시머리 M3×{t.TOPSCREW5_L:.0f} 2개로 조입니다.",
        "뚜껑 밑면 모서리 4곳에 접시 구멍 자석(뚜껑용 종류)을 접시 쪽이 밖(본체 쪽)을 보게 놓습니다. 나사로 조이기 전에 본체에 대 보아 네 곳 모두 서로 당기는지 확인합니다. 밀어내는 곳이 있으면 그 자석이 다른 종류입니다. 확인한 뒤 자석용 접시머리 나사로 고정합니다.",
        "측정 자리: 덧판 2장을 컨베이어 가이드 안쪽에 붙이고, 기존 스프링 나사의 너트를 돌려 실린더 끝에서 스프링이 3 mm쯤 눌리게 맞춥니다.",
        "셀을 넣고 뚜껑을 덮은 뒤 윗면 두 구멍 사이 전압을 멀티미터로 확인합니다 (약 14~16 V).",
        "C3-R · C3 장면(본체에 철 너트)은 4번만 다릅니다: 모서리 자리 바닥에 순간접착제를 조금 바르고 M5 너트를 넣은 뒤 평평한 판으로 눌러 윗면과 맞춥니다. 그때는 뚜껑 자석의 종류를 가리지 않습니다.",
    ]
    tools = [
        "주문한 것: 22AWG 전선(3색), 열수축 튜브, Keystone 5201 · 5223, INA226 모듈",
        f"접시 구멍 자석 8×3(실측 Ø{b.MAG_D}): 팩마다 8개 — 뚜껑 4개는 한 종류, 본체 4개는 다른 종류(발주 N극형 100 · S극형 100 → 25팩분). 자석용 접시머리 나사: 팩마다 8개(발주 200개 → 25팩분, 굵기 · 길이 확인 전)",
        f"고정 나사: M3×10 접시머리 3개(바닥 2 · 뚜껑 가운데 1) + M3×{t.TOPSCREW5_L:.0f} 접시머리 2개(위 접점판 모서리), 주문 목록에 없음",
        "실습실 공구: 인두 · 실납 · 플럭스 · 멀티미터 · 니퍼 · 스트리퍼, 자석 면 높이를 볼 자, 자석 붙는 힘을 잴 저울",
        "검수 반영 — 새로 살 것: PTC 퓨즈 1812 크기, 유지 전류 0.75 A 이상(부하 시험 약 0.5 A를 견딤) · 최대 전압 24 V 이상, 팩마다 1개 + 예비. 품번은 자료표로 확인 뒤 정함. 내열 테이프(캡톤)",
        "검수 권장: 자석 고정 나사는 철(흑색 · 아연) — 스테인리스는 자석 면 빈 곳을 못 메움. 측정 스테이션 P+ 선에 1 A 속단 퓨즈 + 홀더, 팩 확인용 멀티미터는 전압 단자만",
        "이제 필요 없는 것: M5 육각너트 · 순간접착제 (C3-R · C3 장면처럼 본체에 철 너트를 쓸 때만)",
        "떼는 도구: 스크레이퍼(프린터 부속), 얇은 헤라, 베드에 붙일 테이프(라프트가 여전히 안 떨어질 때) — 자세한 것은 '출력떼기_자석위아래_검토_1209.html'",
    ]
    tests = [
        f"시험 조각(PRINT_v6의 1_TEST, 40분): 라프트가 베드에서, 부품이 라프트에서 손으로 떨어지는지. 자석이 자리에 들어가고 면이 윗면보다 약 {t.MAG_BODY_REC5} 낮은지, 자석용 나사가 밑구멍(Ø{t.PILOT5})에 물리고 머리가 자석 면 위로 나오지 않는지",
        "아래 짝: A ↔ B = 0 Ω, D ↔ C = 0 Ω, 두 짝 사이 = 끊김 / 뚜껑: A ↔ D = PTC 저항(약 0.1~0.3 Ω, 자료표 값), B · C 접점은 어디에도 안 이어짐",
        "셀을 넣고 뚜껑을 덮으면 윗면 두 구멍(C → B) 사이 = 약 14~16 V, 뚜껑을 떼면 0 V",
        "가이드: 뚜껑을 90° · 180° · 270° 돌려 대면 걸려서 뜨는지 (붙으면 안 됨). 바르게 댈 때는 손을 놓아도 스스로 내려가 앉는지",
        f"자석: 바르게 댔을 때 네 모서리 모두 당기는지. 자석 한 쌍(사이 {mgap:.1f} mm)이 떨어지는 힘과 스프링 접점 1개를 {press5:.1f} mm 누르는 힘을 저울로 재서 비교 (자석 4쌍 > 스프링 4개여야 함, 2배 넘으면 안심). 그다음 셀 4개를 넣고 뚜껑을 덮은 채 기울이고 흔들어 들뜨지 않는지. 모자라면 본체 자석 자리를 얕게 해서 사이를 줄이고, 너무 세서 R2나 손으로 떼기 힘들면 사이를 늘립니다(본체만 다시 출력)",
        "R1이 셀을 넣을 때 셀이 모서리 자석 쪽으로 끌리지 않는지(12-09 손으로 확인함 — 로봇으로 한 번 더), 그리퍼 손가락이 가이드(본체 윗면 위 4~4.5 mm)에 닿지 않는지",
        "측정 자리에서 머리를 10번 내려 10번 모두 전압이 나오는지. 지그를 덧판 안에서 한쪽으로 밀어 둔 채로도",
    ]

    # ───────── 3D 그림 위 치수선 (pt = 어느 장면에서 보일지, 0 = 전체 보기) ─────────
    half, ZT, BT = b.BODY / 2, t.Z_TP, t.BOT_T
    ub_, vob_, vmb_, rb_ = t.RG_BASE
    r_ln, r_out, r_in = ub_ + rb_, vob_ + rb_, vmb_ - rb_
    zc0 = t.FACE_BOT + b.SPRING_WORK
    ri, li, jg = t.RAIL_IN / 2, t.LINER_IN / 2, b.JIG / 2
    gx, gy = gp[0], gp[1]
    ge = (len(t.GAUGE_D) * b.PITCH + 6.0) / 2
    zsp = t.Z_OLD_TIP + t.OLD_SPRING_LEN
    D3 = []

    def dm(a, bb_, o, text, pt, ex=0, g=None, sc=None, out=False, x0=False):
        d = {"a": [round(v, 2) for v in a], "b": [round(v, 2) for v in bb_], "o": list(o), "t": text, "pt": list(pt), "ex": ex}
        if g:
            d["g"] = g
        if sc:
            d["sc"] = sc
        if out:
            d["out"] = 1
        if x0:
            d["x0"] = 1
        D3.append(d)

    # 전체 보기 · 1 측정 자리
    dm((-half, -half, TH), (half, -half, TH), (0, -12, 0), f"{b.BODY:.0f}", [0, 1], E["top"], ["top"])
    dm((-half, -half, TH), (-half, half, TH), (-12, 0, 0), f"{b.BODY:.0f}", [0, 1], E["top"], ["top"])
    dm((half, -half, 0), (half, -half, TH), (12, 0, 0), f"팩 높이 {TH:.2f}", [0, 1], 0, ["top", "bottom"], x0=True)
    dm((h, -hole_pitch / 2, zsp), (h, hole_pitch / 2, zsp), (-27, 0, 0), f"스프링 간격 {t.SPRING_PITCH:.0f}", [0, 1], E["oldprobe"], ["oldprobe"])
    dm((-100, -ri, 3), (-100, ri, 3), (-8, 0, 0), f"가이드 안쪽 {t.RAIL_IN:.0f}", [0, 1, 9], E["conveyor"], ["conveyor"])
    dm((-45, -li, 3), (-45, li, 3), (0, 0, 0), f"덧판 안쪽 {t.LINER_IN:.1f}", [0, 1, 9], E["liner"], ["liner"])
    # 2 산맥형 가이드 (본체 남쪽 등성이)
    dm((-r_ln, -r_out, ZL), (r_ln, -r_out, ZL), (0, -9, 0), f"길이 {2 * r_ln:.0f}", [2], E["body"])
    dm((0, -r_out, ZL), (0, -r_in, ZL), (24, 0, 0), f"밑 폭 {r_out - r_in:.1f}", [2], E["body"], out=True)
    dm((0, -(r_out + r_in) / 2, ZL), (0, -(r_out + r_in) / 2, ZL + t.RG_H), (-24, 0, 0), f"높이 {t.RG_H:.0f}", [2], E["body"])
    dm((-half, -half, ZL), (half, -half, ZL), (0, -19, 0), f"{b.BODY:.0f}", [2, 4], E["body"])
    # 3 가이드 단면 (서쪽: 뚜껑 등성이 ↔ 본체 골)
    dm((-r_out, 0, ZL), (-r_in, 0, ZL), (0, 0, 7), f"밑 폭 {r_out - r_in:.1f}", [3], E["lid"])
    dm((-half, 0, ZL), (-r_out, 0, ZL), (0, 0, 7), f"{half - r_out:.1f}", [3], E["lid"])
    dm((-r_out, 0, ZL), (-r_out, 0, ZL - t.RG_H), (-6, 0, 0), f"높이 {t.RG_H:.0f}", [3], E["lid"])
    dm((-(r_in - t.RG_MOUTH), 0, ZL), (-(r_in - t.RG_MOUTH), 0, ZL - t.RG_DEPTH), (6, 0, 0), f"골 깊이 {t.RG_DEPTH:.1f}", [3], E["body"])
    dm((-(r_out + t.RG_MOUTH), 0, ZL), (-(r_in - t.RG_MOUTH), 0, ZL), (0, 0, -9), f"골 입구 {r_out - r_in + 2 * t.RG_MOUTH:.1f}", [3], E["body"])
    # 4 둥근 돌기
    dm((-t.LG_D / 2, -b.MAG_POS, ZL), (t.LG_D / 2, -b.MAG_POS, ZL), (0, -11, 0), f"돌기 Ø{t.LG_D:.0f}", [4], E["body"], sc="c3")
    dm((0, -b.MAG_POS, ZL), (0, -b.MAG_POS, ZL + t.LG_H), (-15, 0, 0), f"높이 {t.LG_H}", [4], E["body"], sc="c3")
    dm((0, -half, ZL), (0, -b.MAG_POS, ZL), (17, 0, 0), f"변에서 {half - b.MAG_POS:.1f}", [4], E["body"], sc="c3", out=True)
    # 5 너트 · 자석 (앞 오른쪽 모서리)
    mx, my = b.MAG_POS, -b.MAG_POS
    dm((-mx, my, ZL), (mx, my, ZL), (0, -15, 0), f"너트 · 자석 중심 {2 * mx:.0f}", [5], E["body"])
    dm((mx - 4, my, ZL), (mx + 4, my, ZL), (0, -8, 0), f"너트 맞변 {t.NUT5_AF:.0f}", [5], E["mag_body"], out=True)
    dm((mx + 4.8, my, ZL), (mx + 4.8, my, ZL - t.NUT_POCKET_D), (9, 0, 0), f"자리 깊이 {t.NUT_POCKET_D:.1f}", [5], E["body"], out=True)
    dm((mx - b.MAG_D / 2, my, ZL + 3.05), (mx + b.MAG_D / 2, my, ZL + 3.05), (0, -8, 0), f"자석 Ø{b.MAG_D} × 3", [5], E["mag_lid"], out=True)
    # 6 셀 구멍 단면 (x = −13, 화면 왼쪽이 +Y)
    dm((-h, h - b.HOLE_D / 2, 30), (-h, h + b.HOLE_D / 2, 30), (0, 0, 0), f"구멍 Ø{b.HOLE_D}", [6])
    dm((-h, -h - b.HOLE_D / 2 - b.FUN_R, ZL), (-h, -h + b.HOLE_D / 2 + b.FUN_R, ZL), (0, 0, 0), f"입구 Ø{b.HOLE_D + 2 * b.FUN_R:.1f}", [6])
    dm((-h, -h, 0), (-h, h, 0), (0, 0, -9), f"셀 간격 {b.PITCH:.0f}", [6])
    dm((-h, half, zc0), (-h, half, zc0 + b.CELL_L), (0, 10, 0), f"셀 {b.CELL_L}", [6])
    dm((-h, half, t.FACE_BOT), (-h, half, zc0), (0, 10, 0), f"스프링 {b.SPRING_WORK}", [6], out=True)
    dm((-h, -half, BT), (-h, -half, ZL), (0, -9, 0), f"본체 {t.BODY_H:.2f}", [6])
    dm((-h, -half, ZL), (-h, -half, ZT), (0, -9, 0), f"뚜껑 {b.LID_CAP}", [6])
    dm((-h, -half, 0), (-h, -half, TH), (0, -22, 0), f"팩 높이 {TH:.2f}", [6])
    # 7 시험 조각
    dm((gx - ge, gy - 15, t.GAUGE_H), (gx + ge, gy - 15, t.GAUGE_H), (0, -9, 0), f"{2 * ge:.0f}", [7])
    dm((gx + ge, gy - 15, t.PAD_H), (gx + ge + t.PAD_L - 4, gy - 15, t.PAD_H), (0, -9, 0), f"{t.PAD_L - 4:.0f}", [7])
    dm((gx - ge, gy - 15, t.GAUGE_H), (gx - ge, gy + 15, t.GAUGE_H), (-9, 0, 0), f"{b.PITCH + 4:.0f}", [7])
    dm((gx - ge, gy - 15, 0), (gx - ge, gy - 15, t.GAUGE_H), (-7, -5, 0), f"{t.GAUGE_H:.0f}", [7])
    for i, d_ in enumerate(t.GAUGE_D):
        cx = gx + (i - 1) * b.PITCH
        dm((cx - d_ / 2, gy, t.GAUGE_H), (cx + d_ / 2, gy, t.GAUGE_H), (0, 0, 0), f"Ø{d_}", [7])
    # 8 단면: 기존 스프링 (x = 13, 화면 왼쪽이 +Y)
    zb = t.Z_BRK + t.BRK_T + t.OLD_NUT_H + 2.0
    dm((h, hole_pitch / 2, zb), (h, -hole_pitch / 2, zb), (0, 0, 7), f"스프링 간격 {t.SPRING_PITCH:.0f}", [8])
    dm((h, h, ZL + 3), (h, -h, ZL + 3), (0, 0, 0), f"셀 간격 {b.PITCH:.0f}", [8])
    dm((h, hole_pitch / 2 - fun_d / 2, TH), (h, hole_pitch / 2 + fun_d / 2, TH), (0, 0, 0), f"입구 Ø{fun_d:.0f}", [8], out=True)
    dm((h, -hole_pitch / 2 + t.TOP_PROBE_D / 2, TH - 2.6), (h, -hole_pitch / 2 - t.TOP_PROBE_D / 2, TH - 2.6), (0, 0, 0), f"구멍 Ø{t.TOP_PROBE_D}", [8], out=True)
    dm((h, -half, TH - t.BACK_DEPTH), (h, -half, TH), (0, -9, 0), f"접점까지 {t.BACK_DEPTH:.1f}", [8], out=True)
    dm((h, half, ZT), (h, half, TH), (0, 9, 0), f"위 판 {b.TOP_T:.0f}", [8], out=True)
    # 9 측정 자리 덧판
    dm((-jg, jg, 0), (jg, jg, 0), (0, 24, 0), f"지그 {b.JIG:.0f}", [9], E["jig"])
    dm((t.LINER_X0, -ri, 3), (t.LINER_X1, -ri, 3), (0, -22, 0), f"덧판 길이 {t.LINER_X1 - t.LINER_X0:.0f}", [9], E["liner"])
    dm((h, -half, TH), (jg, -half, TH), (0, -8, 0), f"스토퍼까지 {jg - h:.0f}", [9])
    dm((20, li, 3), (20, ri, 3), (0, 0, 0), f"덧판 두께 {t.LINER_T:.1f}", [9], E["liner"], out=True)
    # 10 뚜껑 (아래에서 봄)
    dm((-b.MAG_POS, -b.MAG_POS, ZL), (b.MAG_POS, -b.MAG_POS, ZL), (0, -13, 0), f"자석 중심 {2 * b.MAG_POS:.0f}", [10], E["lid"])
    dm((half, -half, ZL), (half, -half, ZT), (9, -4, 0), f"뚜껑 몸통 {b.LID_CAP}", [10], E["lid"])
    dm((half, half, ZT), (half, half, TH), (9, 4, 0), f"위 판 {b.TOP_T:.0f}", [10], E["top"], out=True)
    # 11 팩 바닥
    dm((-half, -half, BT), (half, -half, BT), (0, -10, 0), f"{b.BODY:.0f}", [11])
    dm((half, -half, 0), (half, -half, BT), (9, -4, 0), f"두께 {BT:.0f}", [11], out=True)
    (p0x, p0y), (p1x, p1y) = t.C2_BOT_PINS
    dm((p1x, -half, BT), (p1x, p1y, BT), (9, 0, 0), f"핀까지 {half + p1y:.0f}", [11])
    dm((p0x, half, BT), (p0x, p0y, BT), (-9, 0, 0), f"핀까지 {half - p0y:.0f}", [11], out=True)
    dm((p1x - 2, p1y, BT + t.PIN_H), (p1x + 2, p1y, BT + t.PIN_H), (0, 0, 6), f"핀 Ø{t.PIN_D:.0f} × {t.PIN_H:.0f}", [11], out=True)
    # 12 셀
    dm((-h, -h, 84), (h, -h, 84), (0, 0, 9), f"셀 간격 {b.PITCH:.0f}", [12])
    dm((h + b.CELL_D_NOM / 2, -h, zc0), (h + b.CELL_D_NOM / 2, -h, zc0 + b.CELL_L), (10, 0, 0), f"셀 {b.CELL_L}", [12])
    dm((h - b.CELL_D_NOM / 2, -h - b.CELL_D_NOM / 2, 40), (h + b.CELL_D_NOM / 2, -h - b.CELL_D_NOM / 2, 40), (0, -8, 0), f"Ø{b.CELL_D_NOM}", [12])
    # 13 납땜 지그
    jx, jy = sj[0], sj[1]
    jl = h + 10.0
    dm((jx - jl, jy - 12, t.SJ_T), (jx + jl, jy - 12, t.SJ_T), (0, -7, 0), f"{2 * jl:.0f}", [13])
    dm((jx - jl, jy - 12, t.SJ_T), (jx - jl, jy + 12, t.SJ_T), (-7, 0, 0), "24", [13])
    dm((jx + jl, jy - 12, 0), (jx + jl, jy - 12, t.SJ_T), (6, -3, 0), f"{t.SJ_T:.0f}", [13])
    dm((jx - h, jy, t.SJ_T), (jx + h, jy, t.SJ_T), (0, 0, 9), f"접점 간격 {b.PITCH:.0f}", [13])
    # 14 납땜 여유 홈 + PTC (x = −13)
    dm((-h, -t.RELIEF_Y / 2, ZT - t.RELIEF_D), (-h, t.RELIEF_Y / 2, ZT - t.RELIEF_D), (0, 0, -1.7), f"홈 폭 {t.RELIEF_Y}", [14])
    dm((-h, -t.RELIEF_Y / 2, ZT), (-h, -t.RELIEF_Y / 2, ZT - t.RELIEF_D), (0, -2.2, 0), f"깊이 {t.RELIEF_D}", [14], out=True)
    dm((-h, -t.PTC_L / 2, t.Z_LID_TAB + t.PTC_T), (-h, t.PTC_L / 2, t.Z_LID_TAB + t.PTC_T), (0, 0, 1.1), f"PTC {t.PTC_L}", [14])
    # 가 · 나 배선
    dm((-h, h, BT), (h, h, BT), (0, 0, 9), f"접점 간격 {b.PITCH:.0f}", [21])
    dm((-h, -h, ZT), (-h, h, ZT), (-11, 0, 0), f"A–D {b.PITCH:.0f}", [22], E["ct_top"])
    dm((h, -hole_pitch / 2, ZT), (h, hole_pitch / 2, ZT), (12, 0, 0), f"측정 구멍 {hole_pitch:.0f}", [22], E["top"])

    # ───────── 이번 점검에서 바꾼 것 ─────────
    opt = [
        ("항목", "전", "후", "이유"),
        ("윗면 측정 구멍 간격", f"{b.PITCH:.0f}", f"{hole_pitch:.0f}", f"스프링 간격 실측 {t.SPRING_PITCH:.0f}. 전 그대로면 한쪽 {probe_off:.0f} mm씩 벗어나 허용 1.58을 넘음"),
        ("B · C 접점 탭 방향", "오른쪽(+X)", "바깥(±Y)", f"스프링이 셀 가운데에서 {probe_off:.0f} mm 바깥에 닿아도 판 + 탭 위"),
        ("측정 구멍 입구", "Ø12 (깊이 1.2)", f"Ø{fun_d:.0f} (깊이 {t.PROBE_FUN['c3r']})", f"받아 주는 어긋남 1.58 → {fit:.2f}. 둘레 턱 {rim_t:.1f} mm 남음"),
        ("너트 자리", "맞변 8.15 · 깊이 5", f"맞변 {t.NUT_POCKET_AF} · 깊이 {t.NUT_POCKET_D:.1f}", "출력하면 약 0.25 작아져 8.15는 너트가 낌. 깊이를 너트 높이 + 0.2로 해 너트가 내려앉지 못함"),
        ("뚜껑 자석 자리", "Ø8.2", f"Ø{t.MAG_SEAT_D3}", "출력하면 구멍이 작아져 자석이 끼거나 깨짐"),
        ("정렬 핀 구멍", f"Ø{t.PIN_HOLE} 2개", f"Ø{t.PIN_HOLE3} 1 + 긴 구멍 1, 입구 모따기 {t.PIN_CHAMFER}", "첫 층이 퍼져도 들어가고, 핀 사이 거리 오차를 긴 구멍이 받음. 방향은 그대로 한쪽으로만"),
        ("가운데 나사 위 살", "0.6", f"{skin:.1f}", f"나사 물림 3.0 → {t.LID_ENGAGE3}. 윗면이 솟거나 뚫리는 일 줄임"),
        ("시험 조각", "셀 구멍 3개", "+ 너트 · 자석 · 핀 자리", f"한 번 출력({hm(ga_m)})으로 미확인 치수를 함께 확인"),
        ("그대로 둔 것", "", "", f"팩 {b.BODY:.0f} × {b.BODY:.0f} × {TH:.2f}, 셀 간격 {b.PITCH:.0f}, 셀 구멍 Ø{b.HOLE_D}, 가이드 두 가지, 접점 위치(셀 가운데). 셀 길이 · 스프링 원뿔 크기 · 스토퍼 위치는 실측 뒤 값만 바꿈"),
    ]
    parts = [
        ("부품", "모델 (전)", "실물", "영향"),
        ("스프링 접점 5201 — 누르지 않은 높이", "판 위 10.5", f"판 위 {b.SPRING_FREE} (눈금 11.6 − 판 0.51)",
         f"스프링만 보면 뚜껑을 닫았을 때 눌림 3.0 → {b.SPRING_FREE - t.SPRING_WORK_DESIGN:.1f} mm. 아래 셀 길이까지 넣으면 {press:.1f} mm"),
        ("셀 길이 (UBILIFE 18650, 1개)", f"{t.CELL_L_DESIGN} (사진 눈금 67~67.5)", f"약 {b.CELL_L} (캘리퍼스 눈금 68.05 안팎, 사진 각도 보정 67.9~68.1)",
         f"본체 높이는 그대로 두었습니다. 닫았을 때 스프링 길이 {t.SPRING_WORK_DESIGN} → {b.SPRING_WORK:.1f}, 눌림 {press:.1f} mm(설계 3.0). 뚜껑을 미는 힘이 설계보다 {(press / 3.0 - 1) * 100:.0f}%쯤 커져 자석 시험이 더 중요해짐. 본체를 {b.CELL_L - t.CELL_L_DESIGN:.1f} 높이면 눌림 {b.SPRING_FREE - t.SPRING_WORK_DESIGN:.1f}, {press - 3.0:.1f} 높이면 3.0 (제안, 적용 전)"),
        ("셀 지름 (피복 포함, 1개)", f"보통 18.4 · 최대 {b.CELL_D}", f"약 {b.CELL_D_NOM} (눈금 18.50~18.55)",
         f"가정한 최대값 안입니다. 구멍 Ø{b.HOLE_D}에서 한쪽 틈 약 {c_nom:.2f} mm(출력 오차 {FDM_HOLE} 뺀 값). 바꾸지 않음"),
        ("버튼 접점 5223 — 버튼 높이 (판 밑면 → 버튼 꼭대기)", f"{b.BUTTON_H}", "사진 두 장이 약 1.3과 약 1.55로 갈림",
         "두 값 사이인 모델 값을 그대로 둠. 차이 0.15는 스프링이 받음. 턱을 꼭 닫고 한 번 더 재면 확정"),
        ("스프링 접점 5201 — 스프링 밑 지름", "Ø9.2 (추정)", f"Ø약 {2 * b.SPRING_R0:.1f} (사진 비율)", "뚜껑 구멍 · 납땜 지그 구멍과의 여유가 늘어남"),
        ("버튼 · 스프링 위치 (5223 · 5201)", "판 한가운데", f"탭 반대쪽으로 약 {t.BTN_OFF:.1f} (사진 비율)",
         f"판 자리는 그대로 두었습니다. 버튼 · 스프링이 셀 가운데에서 {t.BTN_OFF:.0f} mm 비켜 닿지만 접촉에는 문제 없음. 자리를 옮기면 A · D 탭 끝이 서로 겹침. 캘리퍼스로 확인 필요"),
        ("탭 뿌리 구멍 (5223 · 5201)", "없음", f"Ø약 {t.ROOT_HOLE_D}~1.5 (턱을 구멍에 맞춘 눈금 약 1.7), 판 가운데에서 약 {t.ROOT_HOLE}",
         "옆 사진에서 테두리는 버튼(셀) 쪽으로 솟아 있음 → 판 뒷면은 평평해서 자리에서 뜨지 않음. 솟은 높이는 버튼보다 조금 낮아 보임(어림 0.5~0.7). 셀 + 극 볼록이 낮으면 셀 어깨가 이 테두리에 먼저 닿을 수 있어 볼록 높이 확인 필요"),
        ("판 · 탭 크기 (5223 · 5201)", f"{b.CT_H} × {b.CT_W}, 전체 {b.CT_TOTAL}, 탭 폭 {b.TAB_W}", "눈금 판 폭 11.3 · 탭 폭 3.0~3.3, 비율 판 길이 12.0 · 전체 18.2", "맞음. 바꾸지 않음"),
        ("접시 구멍 자석 8×3", "Ø8.0, 구멍 Ø3.2, 접시 Ø6.3", f"Ø{b.MAG_D}, 구멍 Ø약 {t.MAG_HOLE}, 접시 Ø약 {t.MAG_CSK}",
         f"자리 Ø{t.MAG_SEAT_D3} 안에서 0.4쯤 놀지만 나사가 가운데를 잡음. 너트와 맞닿는 평평한 면이 폭 {(b.MAG_D - t.MAG_CSK) / 2:.1f} mm 고리라 붙는 힘은 실물로 재야 함"),
        ("자석용 나사", f"M3×{t.MAGSCREW_L:.0f} 접시머리로 그림", "발주서: 접시머리 / 6파이 자석용, 200개 (굵기 · 길이 적혀 있지 않음)",
         f"밑구멍 Ø{b.SCREW_PILOT} · 깊이 {b.SCREW_DEPTH:.0f}이 맞는지 실물 나사로 확인. 뾰족한 나사못이면 길이에 맞춰 깊이를 바꿈"),
        ("납땜 지그 두께 (출력 공구)", "13.0", f"{t.SJ_T:.1f}", "스프링이 길어져 지그 바닥에 0.2 닿던 것을 0.8 띄움. 실물 값 때문에 바꾼 형상은 이것 하나"),
        ("발주서에 없는 것", "", "", "M5 육각너트(본체 철 조각) · M3×10 나사 · PTC는 구매 요구서에 없습니다. 따로 사거나 있는 것으로 바꿔야 합니다. 정렬 핀은 판과 한 몸으로 출력하므로 살 것이 없습니다"),
    ]
    done = {
        "5": f"자리 맞변 {t.NUT_POCKET_AF} · 깊이 {t.NUT_POCKET_D:.1f}(너트 높이 + 0.2). 시험 조각에 같은 자리를 넣어 산 너트로 먼저 확인",
        "7": f"핀 구멍 Ø{t.PIN_HOLE3} 1 + 긴 구멍 1, 베드 쪽 입구 모따기 {t.PIN_CHAMFER}",
        "15": f"구멍을 스프링 간격 {hole_pitch:.0f}(실측)에 맞추고 입구를 Ø{fun_d:.0f}로 넓힘 → 허용 {fit:.2f}. 스토퍼 반복 위치 · 원뿔 크기는 아직 실측 필요",
        "18": f"자석 자리 Ø{t.MAG_SEAT_D3}. 나사 밑구멍은 시험 조각에서 확인",
        "23": f"스프링이 접점 가운데에서 {probe_off:.0f} mm 비켜 닿아 오목한 가운데를 덜 탐. 땜납으로 메우는 것은 그대로 권장",
        "2": f"12-04 셀 1개 실측: 길이 약 {b.CELL_L} · 지름 약 {b.CELL_D_NOM}(보호회로 셀 길이). 본체는 {t.CELL_L_DESIGN} 기준 그대로 → 눌림 {press:.1f}. 본체를 높일지 결정 · 셀 여러 개 실측 · 스프링 힘 재기는 남음",
        "25": f"남는 살 0.6 → {skin:.1f}",
    }
    for d_ in D3:                                                       # 지금까지의 치수선은 C3 계열 장면 것
        d_.setdefault("sc", ["c3r", "c3"])
    V5S = list(t.V5)
    dm((-half, -half, TH), (half, -half, TH), (0, -12, 0), f"{b.BODY:.0f}", [0, 33], E["top"], ["top"], sc=V5S)
    dm((-half, -half, TH), (-half, half, TH), (-12, 0, 0), f"{b.BODY:.0f}", [0, 33], E["top"], ["top"], sc=V5S)
    dm((half, -half, 0), (half, -half, TH), (12, 0, 0), f"팩 높이 {TH:.2f}", [0, 33], 0, ["top", "bottom"], sc=V5S, x0=True)
    dm((h, -h, TH), (h, h, TH), (9, 0, 0), f"측정 구멍 간격 {b.PITCH:.0f}", [0, 33, 34], E["top"], ["top"], sc=V5S)
    dm((h, -t.SPRING_PITCH / 2, zsp), (h, t.SPRING_PITCH / 2, zsp), (-27, 0, 0), f"스프링 간격 {t.SPRING_PITCH:.0f}", [0, 34], E["oldprobe"], ["oldprobe"], sc=V5S)
    mx, my, sd = b.MAG_POS, b.MAG_POS, b.MAG_H + t.MAG_BODY_REC5
    dm((mx - t.MAG_SEAT_D5 / 2, my, ZL - sd), (mx + t.MAG_SEAT_D5 / 2, my, ZL - sd), (0, 0, -15), f"자석 자리 Ø{t.MAG_SEAT_D5}", [31], E["body"], sc="v5m")
    dm((mx - 9, my, ZL - sd), (mx - 9, my, ZL), (-6, 0, 0), f"본체 자리 깊이 {sd:.2f}", [31], E["body"], sc="v5m", out=True)
    dm((mx - 9, my, ZL), (mx - 9, my, ZL + b.MAG_SEAT), (-6, 0, 0), f"뚜껑 자리 깊이 {b.MAG_SEAT}", [31], E["lid"], sc="v5m", out=True)
    dm((mx + 5.2, my, ZL - t.MAG_BODY_REC5), (mx + 5.2, my, ZL + b.MAG_SEAT - b.MAG_H), (0, 0, 0), f"자석 사이 {mgap:.1f}", [31], E["body"], sc="v5m", out=True)
    dm((-mx, -my, ZL), (mx, -my, ZL), (0, -13, 0), f"자석 중심 {2 * b.MAG_POS:.0f}", [32], E["body"], sc="v5m")
    review = [dict(r, done=done[r["no"]]) if r["no"] in done else r for r in rv.REVIEW]
    drawings = dw.build(locs)
    data = {"title": "팩 하우징 목업 — v5 + 자석 위아래(제안) · v5 그대로 · C3-R · C3",
            "subtitle": "12-09: 다른 컴퓨터 출력 묶음 PRINT_v5 치수로 맞춘 판(v5)과 본체에도 자석을 넣는 판(자석 위아래) 추가. 아래 설명 카드 · 검수 · 치수 도면은 12-04 C3-R 기준 · 위에서 기존 스테이션으로 측정(스프링 간격 30 mm에 맞춤) · 접점 · 자석 · 셀은 실물 실측값 · 치수는 3D 위와 치수 도면에 표시 · 본체 철 너트 · 뚜껑 자석 · 디자인 확정 전 · CAD 파일은 아직 만들지 않음",
            "meshes": meshes, "instances": insts, "groups": groups, "points": points,
            "reqs": [list(c) for c in reqs], "vs": [list(c) for c in vs], "asm": [list(c) for c in asm], "trace": [list(c) for c in trace],
            "stages": stages, "removed": removed, "comp": [list(c) for c in comp], "dims": [list(d) for d in dims],
            "checks": [list(c) for c in checks], "steps": steps, "tools": tools, "tests": tests,
            "review": review, "dims3d": D3, "opt": [list(c) for c in opt], "parts": [list(c) for c in parts], "drawings": drawings,
            "dwnote": "모델을 잘라 뽑은 그림에 치수를 얹은 것입니다(단위 mm). 3D 화면에서도 '치수' 버튼으로 장면마다 치수선을 켜고 끌 수 있습니다.",
            "notlikely": rv.NOT_LIKELY, "blind": rv.BLIND, "reviewnote": rv.REVIEW_NOTE,
            "worknote": "배선 길은 정해져 있지 않고 그림의 전선은 한 가지 예입니다. 팩 하나에 납땜 6곳(짝 3개 × 2)입니다. 측정 배선은 기존 스테이션 것을 그대로 씁니다."}
    html = (HERE / "viewer_c3_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    VIEWER.write_text(html, encoding="utf-8")
    tri = sum(m["n"] for m in meshes.values())
    print(f"뷰어: 형상 {len(meshes)}종, 부품 {len(insts)}개, 삼각형 {tri}, 파일 {len(html.encode('utf-8')) / 1e6:.2f} MB → {VIEWER}")
