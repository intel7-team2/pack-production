"""v7 자석 보강 목업 시뮬레이터 (2026-12-10).

12-10 받침 3.6 실측에서 자석이 계산보다 약해(약 0.6배) 뚜껑이 불안하게 붙어, 같은 자석만으로 힘을 올리는 두 방법을 가상으로 만든다.
  s2 = 옵션 1 · 겹침        : 모서리 4곳, 뚜껑 2장 + 본체 2장
  c1 = 옵션 2 · 안 겹침     : 모서리 1장 그대로 + 가운데 1곳
  v7 = 지금 v7 (모서리 1장) : 비교용
체결 순서를 움직임으로 보여 준다(부품이 들어오고, 나사가 돌고, 뚜껑이 내려와 닫힘).
확정 전이라 뷰어(HTML) 하나만 만든다. 출력용 파일(STL · G-code)은 만들지 않는다.

실행 (3d-housing/v10/model 에서, CadQuery 2.8 이 있는 파이썬):
    python build_v7mag.py
결과: ../팩_v7_자석보강_시뮬레이터.html
"""
import json
import math
from pathlib import Path

import pack_model as b
import pack_top as t
import pack_v7 as v
from build_v7 import located
from build_viewer import mesh_blob

HERE = Path(__file__).resolve().parent
VIEWER = HERE.parent / "팩_v7_자석보강_시뮬레이터.html"
KINDS = ("s2", "c1", "v7")
OFFS = {"v7": -84.0, "s2": 0.0, "c1": 84.0}               # 나란히 장면
NAME = {"s2": "옵션 1 · 겹침", "c1": "옵션 2 · 안 겹침 + 가운데", "v7": "지금 v7 (1장)"}
h, m = b.h, b.MAG_POS
L_SCREW, TIP, HEAD_DOWN = 10.0, 2.65, 0.4                # 구매한 3 × 10: 길이 · 뾰족한 끝(실측 약 2.7, 모델 2.65) · 머리 윗면이 자석 면보다 들어간 양
LIFT = 40.0                                              # 체결 순서에서 뚜껑 묶음을 띄워 두는 높이
R_FORCE = {"v7": 1.0, "s2": 1.5, "c1": 1.25}             # 자석 힘 비율 (12-10 원판 자하 계산: 자석 사이 0.2, 3 + 3 = 1.00 · 6 + 6 = 1.50 / 자리 5곳 = 5 ÷ 4)
AMBER = (0.95, 0.62, 0.15)

GROUPS = {}
for _g, _val in v.GROUPS7.items():
    if _g in ("steel", "gauge"):
        continue
    GROUPS[_g] = _val
    if _g == "magnets":
        GROUPS[_g] = ("지금 쓰는 자석 Ø7.7 × 3 (빨강 = 본체 · 파랑 = 뚜껑)", _val[1], False, "있는 것")
        GROUPS["mag_add"] = ("더 넣는 자석 (같은 Ø7.7 × 3)", AMBER, False, "있는 것")

# 이름 앞머리 → 구실. 긴 것부터 본다.
ROLES = [("bottom_", "bottom"), ("body_", "body"), ("lid_", "lid"), ("top_", "top"), ("smb_", "smb"), ("sml_", "sml"), ("sb_", "sb"), ("st_", "st"),
         ("mb", "mb"), ("ml", "ml"), ("cell_", "cell"), ("ct_bot_", "ct_bot"), ("ct_top_", "ct_top"), ("w_bc", "w_top"), ("w_", "w_bot")]
STEP = {"bottom": 1, "ct_bot": 1, "w_bot": 1, "body": 1, "sb": 1, "mb": 2, "smb": 3, "cell": 4,
        "lid": 5, "top": 5, "ct_top": 5, "w_top": 5, "st": 5, "ml": 6, "sml": 7}
LIFTED = {"lid", "top", "ct_top", "w_top", "st", "ml", "sml"}                     # 뚜껑 묶음: 마지막 단계에서 내려옴
DROP = {"mb": 24, "smb": 30, "cell": 46, "lid": 40, "top": 40, "ct_top": 40, "w_top": 40, "st": 40, "ml": -24, "sml": -30}   # 들어오는 방향 · 거리 (+ 위에서)
SPIN = {"smb", "sml"}
EXPECT = [("body", "sb"), ("body", "smb"), ("lid", "sml"), ("lid", "st"), ("top", "st"), ("bottom", "sb")]   # 나사가 밑구멍 · 머리 자리에 물리는 곳 (겹쳐야 정상)
FAST = {"mb", "ml", "smb", "sml"}


def role(name):
    return next(r for p, r in ROLES if name.startswith(p))


def delay(d):
    """같은 단계의 부품이 차례로 들어오게 하는 늦춤 (ms)."""
    x, y, _ = d["pos"]
    if d["role"] in FAST:
        if abs(x) < 1 and abs(y) < 1:
            return 600
        return 150 * [(-1, -1), (1, -1), (1, 1), (-1, 1)].index((int(math.copysign(1, x)), int(math.copysign(1, y))))
    if d["role"] == "cell":
        pts = list(b.SLOTS.values())
        return 130 * pts.index(min(pts, key=lambda p: math.hypot(p[0] - x, p[1] - y)))
    return 0


def kind_items(base, kind):
    """v7 부품 목록에서 한 판(kind)의 목록을 만든다. 본체 · 뚜껑 몸통만 바뀌고 자석 · 나사가 더해진다."""
    ZL = v.H7["Z_LID"]
    zb, zl = ZL - (v.MAG_BODY_SEAT7 - b.MAG_H), ZL + b.MAG_SEAT - b.MAG_H            # 바깥 자석 면 (본체 · 뚜껑)
    out = []
    for it in base:
        d = dict(it, name=it["name"].replace("_v7", "_" + kind), role=role(it["name"]))
        if kind != "v7" and d["role"] in ("body", "lid"):
            d["key"] = f"{d['role']}_{kind}"
            d["shape"] = (v.body7 if d["role"] == "body" else v.lid7)(kind)
        out.append(d)
    mc = next(it["shape"] for it in base if it["key"] == "magnet_csk")
    sc = next(it["shape"] for it in base if it["key"] == "screw310")
    E = v.EX

    def add(name, key, shape, group, pos, rx, rl, ex):
        out.append(dict(name=name, key=key, shape=shape, pos=tuple(pos), rx=rx, rz=0, group=group, color=GROUPS[group][1], ex=ex, kind="ref", role=rl))

    if kind == "s2":
        for i, (x, y) in enumerate(b.CORNERS):
            add(f"mb2_s2_{i}", "magnet_csk", mc, "mag_add", (x, y, zb - b.MAG_H), 180, "mb", E["mag_body"] - 4)
            add(f"ml2_s2_{i}", "magnet_csk", mc, "mag_add", (x, y, zl + b.MAG_H), 0, "ml", E["mag_lid"] + 4)
    if kind == "c1":
        add("mb_c1_c", "magnet_csk", mc, "mag_add", (0, 0, zb), 180, "mb", E["mag_body"])
        add("smb_c1_c", "screw310", sc, "screws", (0, 0, zb - HEAD_DOWN), 180, "smb", E["screw_body"])
        add("ml_c1_c", "magnet_csk", mc, "mag_add", (0, 0, zl), 0, "ml", E["mag_lid"])
        add("sml_c1_c", "screw310", sc, "screws", (0, 0, zl + HEAD_DOWN), 0, "sml", E["screw_lid"])
    for d in out:
        r = d["role"]
        d.update(st=STEP[r], lf=r in LIFTED, dr=DROP.get(r, 0), sp=r in SPIN, dl=delay(d))
    return out


def interference(items):
    """출력 부품 ↔ 나머지, 자석 · 나사끼리의 겹침 부피. 나사가 물리는 곳(EXPECT)은 뺀다."""
    locs = [(it, located(it)) for it in items]
    hits, pairs = [], 0
    for i, (a, sa) in enumerate(locs):
        for c, sc_ in locs[i + 1:]:
            ra, rc = a["role"], c["role"]
            if not (a["kind"] == "print" or c["kind"] == "print" or (ra in FAST and rc in FAST)):
                continue
            if (ra, rc) in EXPECT or (rc, ra) in EXPECT:
                continue
            pairs += 1
            b1, b2 = sa.BoundingBox(), sc_.BoundingBox()
            if (b1.xmax < b2.xmin or b2.xmax < b1.xmin or b1.ymax < b2.ymin or b2.ymax < b1.ymin
                    or b1.zmax < b2.zmin or b2.zmax < b1.zmin):
                continue
            vol = sa.intersect(sc_).Volume()
            if vol > 0.3:
                hits.append((a["name"], c["name"], round(vol, 2)))
    return hits, pairs


if __name__ == "__main__":
    base = v.pack_items("v7")
    items = {k: kind_items(base, k) for k in KINDS}

    # ───────── 검사 ─────────
    res = {}
    for k in KINDS:
        res[k] = interference(items[k])
        print(f"간섭 {k}: {res[k][1]}쌍 →", "겹침 없음" if not res[k][0] else res[k][0])

    H = v.H7
    ZL, TP, TH, BT = H["Z_LID"], H["Z_TP"], H["TOTAL"], t.BOT_T
    fb, fl = ZL - (v.MAG_BODY_SEAT7 - b.MAG_H), ZL + b.MAG_SEAT - b.MAG_H          # 바깥 자석 면: 본체 · 뚜껑
    mag_gap = round(fl - fb, 2)
    SEAT_B = {"v7": v.MAG_BODY_SEAT7, "s2": v.MAG_BODY_SEAT_S2, "c1": v.MAG_BODY_SEAT7}
    SEAT_L = {"v7": b.MAG_SEAT, "s2": v.MAG_LID_SEAT_S2, "c1": b.MAG_SEAT}
    PIL_B = {k: b.SCREW_DEPTH for k in KINDS}
    PIL_L = {"v7": b.SCREW_DEPTH, "s2": v.MAG_PILOT_S2, "c1": b.SCREW_DEPTH}
    NMAG = {"v7": 1, "s2": 2, "c1": 1}
    plastic = {k: round(HEAD_DOWN + L_SCREW - NMAG[k] * b.MAG_H, 2) for k in KINDS}   # 나사가 플라스틱에 들어간 길이
    full = {k: round(plastic[k] - TIP, 2) for k in KINDS}                              # 그 가운데 굵기가 온전한 나사산
    tip_b, tip_l = fb - HEAD_DOWN - L_SCREW, fl + HEAD_DOWN + L_SCREW                  # 자석 나사 끝 (본체 · 뚜껑)
    margin_b = {k: round(tip_b - (ZL - SEAT_B[k] - PIL_B[k]), 2) for k in KINDS}
    margin_l = {k: round((ZL + SEAT_L[k] + PIL_L[k]) - tip_l, 2) for k in KINDS}
    top_eng = round(t.TOP_CSK_SINK5 + 0.45 + L_SCREW - b.TOP_T, 2)                     # 위 나사가 뚜껑 몸통에 들어간 길이
    pilot_gap = {k: round(b.LID_CAP - v.TOP_PILOT7 - (SEAT_L[k] + PIL_L[k]), 2) for k in KINDS}
    tips_gap = round((TP - top_eng) - tip_l, 2)
    seat_r = t.MAG_SEAT_D5 / 2
    dcell = math.hypot(h, h)
    mwall = round(b.BODY / 2 - m - seat_r, 2)
    mcell = round(math.hypot(m - h, m - h) - (b.HOLE_D / 2 + t.FUN5[0]) - seat_r, 2)
    cwall_top = round(dcell - (b.HOLE_D / 2 + t.FUN5[0]) - seat_r, 2)
    cwall_deep = round(dcell - b.HOLE_D / 2 - seat_r, 2)
    cwall_lid = round(dcell - (b.LID_HOLE_D / 2 + t.LID_FUN5[0]) - seat_r, 2)
    mark_groove = round(v.SIDE_MARK7_Z - v.MARK7["plus"][1] / 2 - t.RG_DEPTH, 2)
    mark_cell = round(b.BODY / 2 - v.MARK7["d"] - (h + b.HOLE_D / 2), 2)
    pair_wall = round(b.BODY / 2 - (m + 2.0) - seat_r, 2)                              # 모서리에 두 개를 나란히 놓으면 남는 바깥 살 (어림)
    press = round(v.PRESS7, 1)
    print(f"자석 사이 {mag_gap} | 플라스틱 속 {plastic} 온전한 나사산 {full} | 끝 여유 본체 {margin_b} 뚜껑 {margin_l}")
    print(f"위 나사 물림 {top_eng} 밑구멍 사이 {pilot_gap} 나사 끝 사이 {tips_gap} | 모서리 살 {mwall} · {mcell} | 가운데 살 본체 {cwall_top} · {cwall_deep} 뚜껑 {cwall_lid} | 옆면 표시 {mark_groove} · {mark_cell}")

    # ───────── 뷰어 데이터 ─────────
    allits = [(it, 0.0, [k]) for k in KINDS for it in items[k]] + [(it, OFFS[k], ["cmp"]) for k in KINDS for it in items[k]]
    meshes, insts, counts, gsc = {}, [], {}, {}
    for it, dx, sc in allits:
        if it["key"] not in meshes:
            small = it["group"] in ("w_bot", "w_top", "screws", "ct_top", "ct_bot", "magnets", "mag_add")
            meshes[it["key"]] = mesh_blob(it["shape"].val(), 0.03 if small else 0.06, 0.5 if small else 0.35)
        bb = located(it, dx).BoundingBox()
        x, y, z = it["pos"]
        d = {"m": it["key"], "g": it["group"], "n": it["name"] + ("_cmp" if sc == ["cmp"] else ""), "p": [round(x + dx, 3), round(y, 3), round(z, 3)],
             "rx": it["rx"], "rz": it["rz"], "c": [round(c, 3) for c in it["color"]], "ex": it["ex"], "sc": sc, "st": it["st"],
             "bb": [round(q, 2) for q in (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)]}
        if it["lf"]:
            d["lf"] = 1
        if it["dr"]:
            d["dr"] = it["dr"]
        if it["dl"]:
            d["dl"] = it["dl"]
        if it["sp"]:
            d["sp"] = 1
        insts.append(d)
        counts[it["group"]] = counts.get(it["group"], 0) + 1
        gsc.setdefault(it["group"], set()).update(sc)
    groups = [{"id": g, "label": lab, "color": list(col), "shell": shell, "kind": kind, "sc": sorted(gsc[g]),
               "elec": g in ("cells", "ct_top", "ct_bot", "w_bot", "w_top")}
              for g, (lab, col, shell, kind) in GROUPS.items() if g in counts]

    # ───────── 치수선 · 글씨표 ─────────
    D3, TAGS = [], []

    def dm(a, b_, o, text, pt, sc, out=False, lf=False, stp=None):
        d = {"a": [round(q, 2) for q in a], "b": [round(q, 2) for q in b_], "o": list(o), "t": text, "pt": list(pt), "ex": 0,
             "sc": [sc] if isinstance(sc, str) else list(sc)}
        if out:
            d["out"] = 1
        if lf:
            d["lf"] = 1
        if stp:
            d["stp"] = list(stp)
        D3.append(d)

    def tag(p, text, pt, sc, ex=0, lf=False, stp=None):
        d = {"p": [round(q, 2) for q in p], "t": text, "pt": list(pt), "sc": [sc] if isinstance(sc, str) else list(sc), "ex": ex}
        if lf:
            d["lf"] = 1
        if stp:
            d["stp"] = list(stp)
        TAGS.append(d)

    E = v.EX
    # 전체 보기
    for k in KINDS:
        tag((0, 0, TH + 9), NAME[k], [0], k, E["top"])
        tag((OFFS[k], 0, TH + 9), NAME[k], [0, 1], "cmp", E["top"])
    # 1 모서리 단면 비교 (나란히, y = 26.5)
    for k in KINDS:
        X = OFFS[k]
        dm((X + m - 5.2, m, ZL), (X + m - 5.2, m, ZL - SEAT_B[k]), (-1.4, 0, 0), f"본체 자리 {SEAT_B[k]:.2f}", [1], "cmp", out=True)
        dm((X + m - 5.2, m, ZL), (X + m - 5.2, m, ZL + SEAT_L[k]), (-1.4, 0, 0), f"뚜껑 자리 {SEAT_L[k]:.2f}", [1], "cmp", out=True)
        tag((X, m, ZL - 34), f"자석 {NMAG[k]}장씩 · 나사산 {full[k]:.2f}", [1], "cmp")
    tag((OFFS["c1"], m, ZL - 44), "모서리는 지금과 같음", [1], "cmp")
    # 2 모서리 자석 자리 (y = 26.5 단면, 판마다)
    for k in KINDS:
        sb, sl = SEAT_B[k], SEAT_L[k]
        dm((m - 5.2, m, ZL), (m - 5.2, m, ZL - sb), (-1.4, 0, 0), f"본체 자리 {sb:.2f}", [2], k, out=True)
        dm((m - 5.2, m, ZL), (m - 5.2, m, ZL + sl), (-1.4, 0, 0), f"뚜껑 자리 {sl:.2f}", [2], k, out=True)
        dm((m + 5.1, m, fb), (m + 5.1, m, fl), (1.6, 0, 0), f"자석 사이 {mag_gap}", [2], k, out=True)
        dm((m + 1.9, m, tip_b + TIP), (m + 1.9, m, ZL - sb), (2.4, 0, 0), f"제대로 무는 나사산 {full[k]:.2f}", [2], k)
        dm((m + 1.9, m, ZL + sl), (m + 1.9, m, tip_l - TIP), (2.4, 0, 0), f"제대로 무는 나사산 {full[k]:.2f}", [2], k)
        tag((m - 7.5, m, tip_b + TIP / 2), f"끝 {TIP}는 뾰족함", [2], k)
        tag((m - 7.5, m, tip_l - TIP / 2), f"끝 {TIP}는 뾰족함", [2], k)
    # 3 뚜껑 대각 모서리: 위에서 오는 나사 (y = −26.5 단면)
    cx_, cy_ = t.TOP_CSK5[1]
    for k in KINDS:
        dm((cx_ + 3.5, cy_, ZL + SEAT_L[k] + PIL_L[k]), (cx_ + 3.5, cy_, TP - v.TOP_PILOT7), (1.6, 0, 0), f"밑구멍 사이 {pilot_gap[k]:.2f}", [3], k, out=True)
        dm((cx_ - 3.5, cy_, tip_l), (cx_ - 3.5, cy_, TP - top_eng), (-1.6, 0, 0), f"나사 끝 사이 {tips_gap:.2f}", [3], k)
    tag((cx_ - 13, cy_, TP - 2), "위 접점판 나사 (위에서)", [3], KINDS)
    tag((cx_ - 13, cy_, ZL + 4), "뚜껑 자석 나사 (밑에서)", [3], KINDS)
    # 4 가운데 (y = 0 단면)
    dm((-5.2, 0, ZL), (-5.2, 0, ZL - SEAT_B["c1"]), (-1.4, 0, 0), f"본체 자리 {SEAT_B['c1']:.2f}", [4], "c1", out=True)
    dm((-5.2, 0, ZL), (-5.2, 0, ZL + SEAT_L["c1"]), (-1.4, 0, 0), f"뚜껑 자리 {SEAT_L['c1']:.2f}", [4], "c1", out=True)
    dm((3.5, 0, ZL + SEAT_L["c1"] + PIL_L["c1"]), (3.5, 0, TP - v.TOP_PILOT7), (1.6, 0, 0), f"밑구멍 사이 {pilot_gap['c1']:.2f}", [4], "c1", out=True)
    dm((-3.5, 0, tip_l), (-3.5, 0, TP - top_eng), (-1.6, 0, 0), f"나사 끝 사이 {tips_gap:.2f}", [4], "c1")
    dm((1.9, 0, tip_b + TIP), (1.9, 0, ZL - SEAT_B["c1"]), (2.4, 0, 0), f"제대로 무는 나사산 {full['c1']:.2f}", [4], "c1")
    tag((0, 0, ZL - 7), "가운데에는 자석이 없음", [4], ["v7", "s2"])
    tag((-14, 0, TP - 2), "위 접점판 가운데 나사", [4], KINDS)
    # 5 본체 윗면: 가운데 자리 · 표시
    r1, r2 = seat_r / math.sqrt(2), (dcell - (b.HOLE_D / 2 + t.FUN5[0])) / math.sqrt(2)
    dm((r1, r1, ZL), (r2, r2, ZL), (0, 0, 0), f"살 {cwall_top:.2f}", [5], "c1", out=True)
    for s, (x, y) in b.SLOTS.items():
        if y < 0:
            tag((x, -b.BODY / 2 - 1, ZL - v.SIDE_MARK7_Z - 5.5), f"{s}: {'+ 위' if v.UP7[s] else '− 위'} (옆면 표시)", [5], "c1")
    tag((0, 0, ZL + 7), "가운데: 자석 자리 (표시는 옆면으로)", [5], "c1")
    tag((0, 0, ZL + 7), "가운데: + · − 표시 (지금 그대로)", [5], ["v7", "s2"])
    # 6 변 가운데 = 가이드 자리
    tag((b.BODY / 2 + 9, 0, ZL), "가이드 (산) 길이 34", [6], KINDS)
    tag((0, -b.BODY / 2 - 6, ZL), "가이드 (산)", [6], KINDS)
    tag((-b.BODY / 2 - 8, 0, ZL), "가이드 받는 골", [6], KINDS)
    tag((0, b.BODY / 2 + 6, ZL), "가이드 받는 골", [6], KINDS)
    tag((m, m + 9.5, ZL), f"모서리: 자석 한 곳 (바깥 살 {mwall})", [6], KINDS)
    # 체결 순서에서만 보이는 글씨표 (카메라 쪽 모서리 = −X, −Y)
    tag((-m, -m, ZL + 15), "주황 = 더 넣는 자석 (안쪽) · 빨강 = 지금 쓰는 자석 (바깥)", [], "s2", stp=[2])
    tag((-m, -m, ZL + 15), f"자석 두 장을 지나 본체에 {plastic['s2']} mm", [], "s2", stp=[3])
    tag((-m, -m, ZL - 13), "주황 = 더 넣는 자석 (안쪽) · 파랑 = 뚜껑 바깥 자석", [], "s2", lf=True, stp=[6])
    tag((-m, -m, ZL - 13), f"제대로 무는 나사산 {full['s2']} mm", [], "s2", lf=True, stp=[7])
    tag((0, 0, ZL + 15), "가운데 자석 (새로 생기는 자리)", [], "c1", stp=[2, 3])
    tag((0, 0, ZL - 13), "가운데 자석 (새로 생기는 자리)", [], "c1", lf=True, stp=[6, 7])
    tag((0, -b.BODY / 2 - 4, ZL + 12), f"얹으면 약 {press:.0f} mm 뜸 → 눌러 닫기", [], KINDS, stp=[8])

    # ───────── 설계 포인트 ─────────
    P = []

    def pt(i, scene, title, pos, desc, cam, show=None, clip=None, hi=None, nolid=False):
        P.append({"id": i, "cat": "design", "label": str(i), "scene": scene, "title": title, "pos": [round(q, 2) for q in pos], "ex": 0,
                  "hi": hi or [], "desc": desc, "show": show, "clip": clip, "explode": 0, "xray": False, "cam": cam, "nolid": nolid})

    FAS = ["body", "lid", "magnets", "mag_add", "screws"]
    pt(1, "cmp", "모서리 단면 세 판 비교", (0, m, ZL + 14),
       f"모서리 자석을 지나게 자른 단면입니다. 왼쪽부터 지금 v7 · 옵션 1(겹침) · 옵션 2(안 겹침 + 가운데). 옵션 1은 본체 자리 {SEAT_B['v7']} → {SEAT_B['s2']}, "
       f"뚜껑 자리 {SEAT_L['v7']} → {SEAT_L['s2']}로 3 mm씩 깊어지고 주황 자석이 안쪽에 한 장씩 더 들어갑니다. 지름(Ø{t.MAG_SEAT_D5})과 자석 면 높이는 그대로라 자석 사이 {mag_gap}도 같습니다. "
       "옵션 2는 모서리가 지금과 똑같고 가운데에 한 쌍이 더 생깁니다(포인트 4).",
       {"yaw": 0, "pitch": 4, "dist": 440, "target": [0, m, ZL + 4]}, show=FAS, clip={"axis": "y", "val": m, "flip": False}, hi=["mag_add"])
    pt(2, "s2", "모서리 자석 자리 · 나사가 무는 길이", (m, m, ZL - 15),
       f"한 모서리를 가까이 본 단면입니다. 구매한 3 × 10 나사는 머리가 자석 면보다 {HEAD_DOWN} 들어가 앉고, 끝 {TIP} mm는 뾰족합니다. "
       f"지금 v7은 자석 한 장(3 mm)을 지나 플라스틱에 {plastic['v7']} mm 들어가고 그중 굵기가 온전한 나사산이 {full['v7']} mm입니다. "
       f"옵션 1은 자석 두 장(6 mm)을 지나므로 플라스틱 속 {plastic['s2']} mm, 온전한 나사산 {full['s2']} mm입니다. 자석이 당기는 힘은 버티지만(어림) 나사산이 두 바퀴가 안 되어 조일 때 뭉개지기 쉽습니다. "
       f"본체는 밑구멍을 새 자리 바닥에서 {PIL_B['s2']:.0f} 그대로 두어(끝 여유 {margin_b['s2']}) 3 × 12를 구하면 바로 쓸 수 있습니다(온전한 나사산 {full['s2'] + 2:.2f}). 위의 판 버튼으로 같은 자리를 바꿔 볼 수 있습니다.",
       {"yaw": 0, "pitch": 3, "dist": 66, "target": [m, m, ZL + 3]}, show=FAS, clip={"axis": "y", "val": m, "flip": False}, hi=["mag_add"])
    pt(3, "s2", "뚜껑 대각 모서리: 위에서 오는 나사와의 거리", (cx_, cy_, TH + 4),
       f"위 접점판을 위에서 조이는 나사가 있는 모서리(대각 두 곳)의 단면입니다. 뚜껑 자석 나사는 밑에서 올라옵니다. 옵션 1에서 뚜껑 밑구멍은 새 자리 바닥에서 {PIL_L['s2']:.0f}으로 줄여 "
       f"밑구멍 바닥 높이를 지금과 같게 했습니다. 그래서 위 나사 밑구멍과의 거리 {pilot_gap['s2']:.2f}, 나사 끝 사이 {tips_gap:.2f}가 세 판 모두 같습니다. "
       "뚜껑 쪽에 3 × 12를 쓰면 이 두 모서리에서 나사 끝 사이가 0.6밖에 안 남아 뚜껑은 3 × 10 그대로 둡니다.",
       {"yaw": 0, "pitch": 3, "dist": 84, "target": [cx_, cy_, ZL + 11]}, show=["body", "lid", "top", "magnets", "mag_add", "screws"], clip={"axis": "y", "val": cy_, "flip": False})
    pt(4, "c1", "옵션 2: 가운데 자석 한 쌍", (0, 0, ZL - 15),
       f"팩 가운데를 자른 단면입니다. 본체 윗면 가운데에 자리 Ø{t.MAG_SEAT_D5} × {SEAT_B['c1']} + 밑구멍 Ø{v.PILOT7} × {PIL_B['c1']:.0f}, 뚜껑 밑면 가운데에 자리 Ø{t.MAG_SEAT_D5} × {SEAT_L['c1']} + 밑구멍을 새로 냈습니다. "
       f"뚜껑 가운데는 위 접점판 가운데 나사와 같은 줄이라 밑구멍 사이 {pilot_gap['c1']:.2f}, 나사 끝 사이 {tips_gap:.2f}가 남습니다(모서리와 같은 값). "
       f"가운데 자리 둘레 살은 셀 입구 쪽 {cwall_top:.2f}, 그 아래 {cwall_deep:.2f}입니다. 가운데 자석은 당기는 힘을 5 ÷ 4배로 올리지만, 팩 한가운데라 한쪽 모서리가 들리는 것을 막는 데는 거의 도움이 안 됩니다.",
       {"yaw": 0, "pitch": 3, "dist": 88, "target": [0, 0, ZL + 5]}, show=["body", "lid", "top", "magnets", "mag_add", "screws"], clip={"axis": "y", "val": 0, "flip": False}, hi=["mag_add"])
    pt(5, "c1", "옵션 2: 본체 윗면 표시를 옆면으로 (제안)", (0, -b.BODY / 2, ZL - v.SIDE_MARK7_Z),
       f"본체 윗면 가운데에 있던 + · − 표시 자리에 자석이 들어갑니다. 윗면에는 옮길 자리가 없어(셀 입구 · 가이드 · 모서리 자석) 표시를 본체 앞뒤 옆면에 같은 크기(+ {v.MARK7['plus'][1]:.0f} · − {v.MARK7['minus'][1]:.0f}, 깊이 {v.MARK7['d']})로 새겼습니다. "
       f"윗면에서 {v.SIDE_MARK7_Z:.0f} 아래로, 가이드 받는 골 바닥보다 {mark_groove} 아래이고 셀 구멍까지 살이 {mark_cell} 남습니다. 이 위치와 방식은 제안입니다. 옵션 1에서는 표시가 지금 그대로입니다.",
       {"yaw": -20, "pitch": 34, "dist": 190, "target": [0, 0, ZL - 8]}, show=["body", "magnets", "mag_add", "screws"], hi=["mag_add"], nolid=True)
    pt(6, "c1", "자리를 더 늘릴 수 없는 이유", (-b.BODY / 2 - 7, -b.BODY / 2 - 7, ZL),
       f"위에서 본 본체입니다. 변 가운데 네 곳은 뚜껑을 맞춰 주는 가이드(산 2곳 · 받는 골 2곳, 길이 34)가 차지합니다. 모서리는 자석 한 곳이 들어가면 바깥 살 {mwall}, 셀 입구 쪽 살 {mcell}이 남아 "
       f"두 개를 나란히 놓을 수 없습니다(2 mm만 옮겨도 바깥 살 {pair_wall}). 그래서 안 겹치고 늘릴 수 있는 자리는 가운데 한 곳뿐입니다.",
       {"yaw": 0, "pitch": 89, "dist": 210, "target": [0, 0, ZL]}, show=["body", "magnets", "mag_add"], nolid=True)

    # ───────── 바뀌는 곳 · 표 ─────────
    changes = [
        dict(item="본체 모서리 자석 자리 깊이 (4곳)", before=f"{SEAT_B['v7']:.2f}", after=f"{SEAT_B['s2']:.2f}", tag="o1", badge="옵션 1", pt=2,
             why=f"지름 Ø{t.MAG_SEAT_D5}와 바깥 자석 면 높이(윗면보다 0.15 아래)는 그대로입니다. 자석 사이 {mag_gap}도 같습니다."),
        dict(item="본체 자석 나사 밑구멍 바닥", before=f"윗면에서 {SEAT_B['v7'] + PIL_B['v7']:.2f}", after=f"{SEAT_B['s2'] + PIL_B['s2']:.2f} (3 mm 더 깊게)", tag="o1", badge="옵션 1", pt=2,
             why=f"3 × 10이면 끝 여유 {margin_b['s2']}. 3 × 12를 구하면 그대로 쓸 수 있게 한 것입니다. 본체는 높이가 넉넉해 걸리는 것이 없습니다."),
        dict(item="뚜껑 모서리 자석 자리 깊이 (4곳)", before=f"{SEAT_L['v7']:.2f}", after=f"{SEAT_L['s2']:.2f}", tag="o1", badge="옵션 1", pt=3,
             why=f"밑구멍 바닥 높이는 지금과 같습니다(자리 바닥에서 {PIL_B['v7']:.0f} → {PIL_L['s2']:.0f}). 위에서 오는 나사 밑구멍과 {pilot_gap['s2']:.2f} 그대로."),
        dict(item="자석 수 · 나사", before="자석 8 · 나사 13", after="자석 16 · 나사 13", tag="o1", badge="옵션 1", pt=1,
             why=f"나사는 3 × 10 그대로이지만 제대로 무는 나사산이 {full['v7']} → {full['s2']} mm로 줍니다."),
        dict(item="본체 윗면 가운데", before="+ · − 표시", after=f"자석 자리 Ø{t.MAG_SEAT_D5} × {SEAT_B['c1']:.2f} + 밑구멍", tag="o2", badge="옵션 2", pt=4,
             why=f"둘레 살: 셀 입구 쪽 {cwall_top:.2f}, 그 아래 {cwall_deep:.2f}."),
        dict(item="뚜껑 밑면 가운데", before="없음", after=f"자석 자리 Ø{t.MAG_SEAT_D5} × {SEAT_L['c1']:.2f} + 밑구멍", tag="o2", badge="옵션 2", pt=4,
             why=f"위 접점판 가운데 나사와 같은 줄: 밑구멍 사이 {pilot_gap['c1']:.2f}, 나사 끝 사이 {tips_gap:.2f}."),
        dict(item="본체 + · − 표시", before="윗면 가운데", after=f"앞뒤 옆면, 윗면에서 {v.SIDE_MARK7_Z:.0f} 아래", tag="o2", badge="옵션 2", pr=True, pt=5,
             why="윗면에 옮길 자리가 없어 옆면으로 냈습니다. 위치 · 방식은 제안입니다."),
        dict(item="자석 수 · 나사", before="자석 8 · 나사 13", after="자석 10 · 나사 15", tag="o2", badge="옵션 2", pt=4,
             why=f"모서리는 지금과 같아 제대로 무는 나사산 {full['c1']} mm 그대로입니다."),
    ]
    fmt = lambda hits: "겹침 없음" if not hits else ", ".join(f"{a}↔{c} {q}" for a, c, q in hits)
    cmp_rows = [
        ["항목", "지금 v7", "옵션 1 겹침", "옵션 2 가운데"],
        ["자석 자리 (본체 · 뚜껑 각각)", "모서리 4", "모서리 4", "모서리 4 + 가운데 1"],
        ["자석 수 (팩 1개)", "8", "16", "10"],
        ["본체 자리 깊이", f"{SEAT_B['v7']:.2f}", f"{SEAT_B['s2']:.2f}", f"{SEAT_B['c1']:.2f}"],
        ["뚜껑 자리 깊이", f"{SEAT_L['v7']:.2f}", f"{SEAT_L['s2']:.2f}", f"{SEAT_L['c1']:.2f}"],
        ["자석 사이", f"{mag_gap}", f"{mag_gap}", f"{mag_gap}"],
        ["자석 힘 (지금 = 1, 계산)", "1", f"약 {R_FORCE['s2']}", f"약 {R_FORCE['c1']}"],
        ["나사 (모두 3 × 10)", "13", "13", "15"],
        ["나사가 플라스틱에 들어간 길이", f"{plastic['v7']}", f"{plastic['s2']}", f"{plastic['c1']}"],
        ["그중 제대로 무는 나사산", f"{full['v7']}", f"{full['s2']}", f"{full['c1']}"],
        ["본체 + · − 표시", "윗면 가운데", "윗면 가운데", "옆면 (제안)"],
        ["다시 뽑는 부품", "—", "② 뚜껑 몸통 · ③ 본체", "② 뚜껑 몸통 · ③ 본체"],
        ["팩 크기 · 높이 · 접점", "—", "그대로", "그대로"],
    ]
    checks = [
        ["항목", "값", "판단"],
        ["간섭: 옵션 1 겹침", fmt(res["s2"][0]), f"{res['s2'][1]}쌍 계산. 자석 · 나사끼리도 포함, 나사가 밑구멍에 물리는 곳은 뺌"],
        ["간섭: 옵션 2 가운데", fmt(res["c1"][0]), f"{res['c1'][1]}쌍"],
        ["간섭: 지금 v7", fmt(res["v7"][0]), f"{res['v7'][1]}쌍"],
        ["자석 사이", f"{mag_gap}", "세 판 같음 (자석 두께가 3.0일 때)"],
        ["본체 자석 나사 끝 ↔ 밑구멍 바닥", f"{margin_b['v7']} / {margin_b['s2']} / {margin_b['c1']}", "지금 / 옵션 1 / 옵션 2"],
        ["뚜껑 자석 나사 끝 ↔ 밑구멍 바닥", f"{margin_l['v7']} / {margin_l['s2']} / {margin_l['c1']}", "지금 / 옵션 1 / 옵션 2"],
        ["뚜껑: 자석 나사 밑구멍 ↔ 위 나사 밑구멍", f"{pilot_gap['s2']:.2f}", "세 판 같음 (대각 모서리 2곳, 옵션 2는 가운데도)"],
        ["뚜껑: 자석 나사 끝 ↔ 위 나사 끝", f"{tips_gap:.2f}", "세 판 같음. 3 × 12면 0.6"],
        ["모서리 자리 살 (바깥 · 셀 입구 쪽)", f"{mwall} · {mcell}", "지름이 그대로라 세 판 같음"],
        ["가운데 자리 살 (본체 입구 쪽 · 그 아래 · 뚜껑)", f"{cwall_top} · {cwall_deep} · {cwall_lid}", "옵션 2"],
        ["옆면 표시 ↔ 가이드 골 바닥 · 셀 구멍", f"{mark_groove} · {mark_cell}", "옵션 2 (제안)"],
        ["제대로 무는 나사산", f"{full['v7']} / {full['s2']} / {full['c1']}", "지금 / 옵션 1 / 옵션 2. 끝 2.65는 뾰족해서 뺀 값"],
    ]
    tests = [
        "자석 1장끼리와 2장씩 겹친 것끼리를 각각 붙였다 떼어 힘 차이를 손으로 비교합니다. 계산은 약 1.5배입니다.",
        "자석 2장을 붙여 두께를 캘리퍼스로 잽니다. 6.0 ~ 6.1이면 자리 깊이 그대로, 그보다 두꺼우면 그만큼 더 깊게 합니다(자석끼리 먼저 닿으면 뚜껑이 뜹니다).",
        f"나사 3 × 10의 뾰족한 끝 길이와 나사산 간격을 잽니다. 모델은 끝 {TIP}로 보았고, 제대로 무는 길이 {full['s2']} mm가 여기서 나옵니다.",
        f"정한 뒤 본체(약 8시간)를 뽑기 전에, 모서리 기둥 시험 조각(자리 {SEAT_B['s2']} + 밑구멍)을 15분쯤 뽑아 자석 2장 + 나사가 헛돌지 않는지 먼저 봅니다.",
        "셀을 넣었을 때 자석 쪽으로 끌려 기울지 않는지 봅니다(지금 1장에서는 끌림 없음).",
    ]
    tools = [
        "옵션 1 겹침: 같은 접시 자석 16개(지금 8 + 8), 나사 3 × 10 13개(그대로). 3 × 12가 있으면 본체 자석 4곳에 씁니다.",
        "옵션 2 안 겹침 + 가운데: 같은 접시 자석 10개(지금 8 + 2), 나사 3 × 10 15개.",
        "둘 다 다시 뽑는 부품은 ② 뚜껑 몸통 · ③ 본체입니다. ① 위 접점판 · ④ 아래 접점판은 그대로 씁니다.",
    ]
    notdone = [
        "출력용 파일(STL · G-code): 방향을 정한 뒤 만듭니다.",
        "변 가운데 자석: 뚜껑을 맞춰 주는 가이드 자리라 넣지 못합니다(포인트 6).",
        "본체만 2장(뚜껑은 1장): 힘이 약 1.2배뿐이라 뺐습니다.",
        "뚜껑 쪽 긴 나사: 위에서 오는 나사와 같은 줄이라 3 × 10 그대로 둡니다(포인트 3).",
        f"스프링 눌림 · 본체 높임(+{v.RAISE7}): 그대로입니다.",
        "두 옵션을 같이 쓰는 판(모서리 겹침 + 가운데, 약 1.9배): 만들지 않았습니다. 필요하면 추가합니다.",
    ]

    # ───────── 체결 순서 ─────────
    CAM = {
        1: {"yaw": -36, "pitch": 22, "dist": 330, "target": [0, 0, 34]},
        2: {"yaw": -36, "pitch": 40, "dist": 235, "target": [0, 0, ZL - 2]},
        4: {"yaw": -36, "pitch": 28, "dist": 360, "target": [0, 0, ZL - 4]},
        5: {"yaw": -36, "pitch": 14, "dist": 430, "target": [0, 0, ZL + 12]},
        6: {"yaw": -36, "pitch": -34, "dist": 190, "target": [0, 0, ZL + LIFT + 9]},
        8: {"yaw": -36, "pitch": 8, "dist": 330, "target": [0, 0, ZL - 6]},
    }
    CAM[3], CAM[7] = CAM[2], CAM[6]
    XRAY = {2, 3, 4, 6, 7, 8}
    CHECK = ("뚜껑용 자석(파랑)을 본체 자석 위에 올려 봅니다. 당겨 붙고, 위에서 좁은 구멍(평평한 면)이 보이면 맞는 자석입니다. "
             "넓은 접시 구멍이 위로 보이면 다른 종류 자석으로 바꿉니다.")
    TXT = {
        "s2": [
            ("시작: 본체까지 조립된 상태", "아래 접점판 · 아래 접점 · 본체 · 바닥 나사 2개까지는 지금 v7과 똑같이 조립합니다.",
             "바뀌는 곳은 본체와 뚜껑의 모서리 자석 자리 8곳뿐입니다."),
            ("본체: 자석 두 장을 붙인 채 모서리 4곳에 넣기",
             "지금 쓰는 본체 자석(빨강)의 평평한 뒷면에 새 자석(주황)을 갖다 대면 저절로 붙습니다. 붙은 그대로가 맞는 방향입니다(밀어내면 새 자석을 뒤집습니다). 붙인 채로 새 자석이 아래로 가게 넣습니다.",
             f"넣은 뒤 넓은 접시 구멍이 위로 보여야 합니다. 자리 깊이 {SEAT_B['s2']} → 바깥 자석 면은 지금처럼 윗면보다 0.15 낮습니다."),
            ("본체: 3 × 10 나사로 조이기",
             f"나사가 자석 구멍 두 개를 지나 본체에 {plastic['s2']} mm 들어갑니다. 끝 {TIP} mm는 뾰족해서 제대로 무는 나사산은 약 {full['s2']} mm입니다(지금은 {full['v7']}). 머리가 자석에 앉으면 바로 멈춥니다.",
             f"더 돌리면 나사산이 뭉개집니다. 한 번 조인 뒤에는 풀지 않는 편이 좋습니다. 3 × 12를 구하면 본체에는 그것을 씁니다(제대로 무는 나사산 {full['s2'] + 2:.2f}, 밑구멍은 그대로 맞음)."),
            ("셀 4개 넣기", "B · D는 + 가 위, A · C는 − 가 위입니다. 지금과 같습니다.", "셀 통이 철이라 자석 쪽으로 끌려 기울지 않는지 이때 한 번 봅니다."),
            ("뚜껑 묶음 준비", "뚜껑 몸통 + 위 접점판 + 위 접점 + 위 나사 3개까지 지금과 같이 조립합니다.",
             "실제로는 뚜껑을 뒤집어 책상에 놓고 자석을 넣습니다. 화면에서는 다음 두 단계 동안 뚜껑만 남기고 아래에서 올려다봅니다."),
            ("뚜껑: 맞는 자석 고르기 → 두 장을 붙인 채 넣기",
             CHECK + " 맞는 자석의 평평한 면에 새 자석(주황)을 붙여, 새 자석이 안쪽으로 가게 뚜껑 밑면 자리에 넣습니다.",
             f"자리 깊이 {SEAT_L['s2']} → 바깥 자석 면이 뚜껑 밑면보다 0.05 들어갑니다(지금과 같음)."),
            ("뚜껑: 3 × 10 나사로 조이기", f"본체와 같습니다. 제대로 무는 나사산 약 {full['s2']} mm, 머리가 자석에 앉으면 멈춥니다.",
             f"뚜껑 쪽은 3 × 10만 씁니다. 대각 두 모서리는 위에서 내려오는 나사와 같은 줄이라(나사 끝 사이 {tips_gap:.2f}) 더 긴 나사는 맞지 않습니다."),
            ("덮기: 얹기 → 눌러 닫기", f"뚜껑을 얹으면 스프링이 받쳐 약 {press:.0f} mm 떠 있습니다. 눌러 닫으면 모서리 네 곳의 자석이 잡습니다.",
             f"자석 힘은 지금 v7의 약 {R_FORCE['s2']}배입니다(자석 모양으로 계산, 실물 확인 전). 12-10 실측에서 자석 힘은 계산의 약 0.6배였습니다."),
        ],
        "c1": [
            ("시작: 본체까지 조립된 상태", "아래 접점판 · 아래 접점 · 본체 · 바닥 나사 2개까지는 지금 v7과 똑같이 조립합니다.",
             "모서리는 지금과 같고, 본체 윗면과 뚜껑 밑면 가운데에 자석 자리가 하나씩 더 있습니다."),
            ("본체: 자석 5개 넣기 (모서리 4 + 가운데 1)", "모서리 4곳은 지금과 같이 한 장씩 넣고, 가운데 자리에 한 개(주황)를 더 넣습니다. 모두 넓은 접시 구멍이 위로 보이게 넣습니다.",
             f"가운데 자리도 깊이 {SEAT_B['c1']}로 모서리와 같습니다."),
            ("본체: 3 × 10 나사 5개", f"나사가 자석 한 장을 지나 본체에 {plastic['c1']} mm 들어가고 제대로 무는 나사산은 {full['c1']} mm입니다(지금과 같음).", "긴 나사가 필요 없습니다."),
            ("셀 4개 넣기", "B · D는 + 가 위, A · C는 − 가 위입니다.",
             "윗면 가운데 + · − 표시 자리에 자석이 들어가서, 표시는 본체 옆면에 있습니다(제안). 옆면 표시를 보고 넣습니다."),
            ("뚜껑 묶음 준비", "뚜껑 몸통 + 위 접점판 + 위 접점 + 위 나사 3개까지 지금과 같이 조립합니다.",
             "실제로는 뚜껑을 뒤집어 책상에 놓고 자석을 넣습니다. 화면에서는 다음 단계부터 아래에서 올려다봅니다."),
            ("뚜껑: 맞는 자석 고르기 → 5개 넣기", CHECK + " 가운데 것(주황)도 같은 방법으로 고릅니다.", f"자리 깊이 {SEAT_L['c1']} (지금과 같음)."),
            ("뚜껑: 3 × 10 나사 5개", f"제대로 무는 나사산 {full['c1']} mm (지금과 같음).",
             f"가운데 나사는 위 접점판 가운데 나사와 같은 줄입니다(밑구멍 사이 {pilot_gap['c1']:.2f}, 나사 끝 사이 {tips_gap:.2f})."),
            ("덮기: 얹기 → 눌러 닫기", f"뚜껑을 얹으면 스프링이 받쳐 약 {press:.0f} mm 떠 있습니다. 눌러 닫으면 자석 다섯 곳이 잡습니다.",
             f"자석 힘은 지금 v7의 약 {R_FORCE['c1']}배입니다(계산). 가운데 자석은 팩 한가운데라 한쪽 모서리가 들리는 것을 막는 데는 거의 도움이 안 됩니다."),
        ],
        "v7": [
            ("시작: 본체까지 조립된 상태", "아래 접점판 · 아래 접점 · 본체 · 바닥 나사 2개를 조립합니다.", "비교용: 12-10 오전 기준 v7 개선안입니다."),
            ("본체: 자석 4개 넣기", "모서리 자리에 본체용 자석을 한 장씩, 넓은 접시 구멍이 위로 보이게 넣습니다.", f"자리 깊이 {SEAT_B['v7']} → 자석 면이 윗면보다 0.15 낮습니다."),
            ("본체: 3 × 10 나사 4개", f"나사가 자석 한 장을 지나 본체에 {plastic['v7']} mm 들어가고 제대로 무는 나사산은 {full['v7']} mm입니다.", "머리가 자석에 앉으면 멈춥니다."),
            ("셀 4개 넣기", "B · D는 + 가 위, A · C는 − 가 위입니다.", "본체 윗면 가운데의 + · − 표시를 보고 넣습니다."),
            ("뚜껑 묶음 준비", "뚜껑 몸통 + 위 접점판 + 위 접점 + 위 나사 3개를 조립합니다.", "실제로는 뚜껑을 뒤집어 책상에 놓고 자석을 넣습니다."),
            ("뚜껑: 맞는 자석 고르기 → 4개 넣기", CHECK, f"자리 깊이 {SEAT_L['v7']}."),
            ("뚜껑: 3 × 10 나사 4개", f"제대로 무는 나사산 {full['v7']} mm.", f"대각 두 모서리는 위에서 내려오는 나사와 같은 줄입니다(나사 끝 사이 {tips_gap:.2f})."),
            ("덮기: 얹기 → 눌러 닫기", f"뚜껑을 얹으면 스프링이 받쳐 약 {press:.0f} mm 떠 있습니다. 눌러 닫으면 모서리 네 곳의 자석이 잡습니다.",
             "12-10 받침 3.6 시험(이 판과 비슷한 조건)에서는 붙긴 해도 살짝 누르면 한쪽이 뜨는 느낌이 있었습니다. 그래서 자석 힘을 올리는 두 옵션을 만들었습니다."),
        ],
    }
    ONLY_LID = {6, 7}                                    # 이 단계에는 뚜껑 묶음만 보여 줌 (본체 · 셀이 가림)
    asm = {k: [{"t": a, "d": d_, "n": n, "cam": CAM[i + 1], "xray": (i + 1) in XRAY, "only": (i + 1) in ONLY_LID}
               for i, (a, d_, n) in enumerate(TXT[k])] for k in KINDS}

    data = {"title": "팩 하우징 v7 자석 보강 (목업) — 겹침 · 안 겹침 체결 시뮬레이터",
            "subtitle": "12-10. 받침 3.6 실측에서 자석이 계산보다 약해 뚜껑이 불안하게 붙었습니다. 새 자석을 구하기 어려워, 지금 있는 같은 자석만으로 힘을 올리는 두 방법을 가상으로 만든 것입니다. "
                        "출력용 파일은 만들지 않았습니다. 자석 힘 비율은 자석 모양으로 계산한 값이고 실물 확인 전입니다.",
            "meshes": meshes, "instances": insts, "groups": groups, "points": P, "dims3d": D3, "tags": TAGS,
            "changes": changes, "cmp": cmp_rows, "checks": checks, "notdone": notdone, "tests": tests, "tools": tools,
            "asm": asm, "lift": LIFT, "float": press, "stepMs": 5200}
    html = (HERE / "viewer_v7mag_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    VIEWER.write_text(html, encoding="utf-8")
    tri = sum(mm["n"] for mm in meshes.values())
    print(f"시뮬레이터: 형상 {len(meshes)}종, 부품 {len(insts)}개, 삼각형 {tri}, 파일 {len(html.encode('utf-8')) / 1e6:.2f} MB → {VIEWER}")
