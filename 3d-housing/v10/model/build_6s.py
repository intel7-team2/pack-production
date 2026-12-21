"""
6S 팩 하우징 가상 설계 보기 만들기 (2026-12-11, 목업 · 출력 파일 없음)

  python build_6s.py            → ../팩_6셀_목업_뷰어.html
  python build_6s.py --check    → 겹침 · 직렬 · 벽 두께 점검만

좌표: 팔레트 알루미늄 판 윗면 가운데 = 원점 (팩 밑면 z 0). 측정 스테이션 브래킷은 station_1210 좌표(끝판 앞면 x = 0)에서
x − 29 만큼 옮겨 놓는다 (지금 브래킷이 4셀 팩 가운데를 끝판 앞면에서 29 에 둔다).
"""
import base64
import gzip
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "station_1210"))

import cadquery as cq                        # noqa: E402
import pack_model as b                       # noqa: E402
import pack_top as t                         # noqa: E402
import pack_v7 as v                          # noqa: E402
import pack_6s as s6                         # noqa: E402
import station_bracket as sb                 # noqa: E402
from pack_model import block, cyl            # noqa: E402
from build_viewer import estimate, hm        # noqa: E402

OUT = HERE.parent / "팩_6셀_목업_뷰어.html"
TPL = HERE / "viewer_6s_template.html"
CMP_DY = -118.0                              # 4셀 비교 팔레트 자리 (앞쪽)
ST_DX = -sb.PACK_CX                          # 브래킷 좌표 → 팔레트 좌표
H = v.H7
TOP_Z = H["TOTAL"]


def hexrgb(c):
    return "#%02x%02x%02x" % tuple(int(round(q * 255)) for q in c)


def mesh_blob(shape, tol=0.05, ang=0.3):
    verts, tris = shape.tessellate(tol, ang)
    vv = np.array([(q.x, q.y, q.z) for q in verts], dtype=np.float64)
    tt = np.array(tris, dtype=np.int64)
    fn = np.cross(vv[tt[:, 1]] - vv[tt[:, 0]], vv[tt[:, 2]] - vv[tt[:, 0]])
    vn = np.zeros_like(vv)
    for k in range(3):
        np.add.at(vn, tt[:, k], fn)
    ln = np.linalg.norm(vn, axis=1, keepdims=True)
    vn = vn / np.where(ln == 0, 1, ln)
    pos = vv[tt].reshape(-1, 3).astype("<f4")
    nrm = np.round(vn[tt].reshape(-1, 3) * 127).astype(np.int8)
    return {"n": int(len(tt)), "b64": base64.b64encode(gzip.compress(pos.tobytes() + nrm.tobytes(), 9)).decode()}


def located(it):
    return it["shape"].val().located(b.loc(*it["pos"], it["rx"], it["rz"]))


# ═════════════════════ 장면 ═════════════════════
def scene():
    """반환: 부품 목록. 각 dict: name, key, shape, pos, rx, rz, group, color, ex, kind, set('6' · '4' · 'probe'), see."""
    out = []
    for it in s6.pack_items6():
        it["set"], it["see"] = "6", it["kind"] == "print"
        out.append(it)

    def add(name, key, shape, group, pos=(0, 0, 0), rx=0, rz=0, color=None, ex=0, kind="ref", st="6", see=False):
        out.append(dict(name=name, key=key, shape=shape, pos=tuple(pos), rx=rx, rz=rz, group=group,
                        color=color or s6.GROUPS6[group][1], ex=ex, kind=kind, set=st, see=see))

    jig = b.make_jig()
    add("pallet6", "pallet", jig, "pallet")
    add("frame6", "frame6", s6.frame6(), "frame", kind="print", see=True)
    for i, (x, y) in enumerate(b.JIG_OUTERS):                         # M4 접시머리 (밑에서) + 너트 (받침틀 윗면 자리)
        add(f"m4s_{i}", "m4s", m4_screw(), "m4", (x, y, -b.JIG_T))
        add(f"m4n_{i}", "m4n", b.hexcut(7.0, 3.2, 0, 0, 0), "m4", (x, y, s6.FR_H - 3.4))

    # ── 비교: 지금 4셀 팩 (v7 · 자석 2장 겹침) + 팔레트 + 흰 틀 ──
    d4 = CMP_DY
    add("pallet4", "pallet", jig, "pallet", (0, d4, 0), st="4")
    add("frame4", "frame4", block(78, 78, 5).cut(block(70, 70, 7, 0, 0, -1)), "pallet", (0, d4, 0), color=(0.97, 0.96, 0.92), st="4")
    gcol = s6.GROUPS6
    add("bottom4", "bottom4", v.bottom7(), "bottom", (0, d4, 0), ex=v.EX["bottom"], st="4", see=True)
    add("body4", "body4", v.body7("s2"), "body", (0, d4, t.BOT_T), ex=v.EX["body"], st="4", see=True)
    add("lid4", "lid4", v.lid7("s2"), "lid", (0, d4, H["Z_LID"]), ex=v.EX["lid"], st="4", see=True)
    add("top4", "top4", v.top7(), "top", (0, d4, H["Z_TP"]), ex=v.EX["top"], st="4", see=True)
    cel = v.cell7()
    for s, (x, y) in b.SLOTS.items():
        if v.UP7[s]:
            add(f"cell4_{s}", "cell7", cel, "cells", (x, y + d4, v.FACE_BOT + v.SPRING7), color=v.RED_CELL, ex=v.EX["cell"], st="4")
        else:
            add(f"cell4_{s}", "cell7", cel, "cells", (x, y + d4, v.FACE_BOT + v.BTN_UP + v.CELL_L7), rx=180, color=v.BLUE_CELL, ex=v.EX["cell"], st="4")

    # ── 측정 스테이션: 지금 브래킷 (실린더 끝까지 내려간 상태) ──
    parts = [("st_bracket", sb.bracket(), (0.95, 0.72, 0.02)), ("st_endplate", sb.end_plate(), (0.76, 0.79, 0.84)),
             ("st_rods", sb.rods(), (0.68, 0.71, 0.76)), ("st_bolts", sb.bolts(), (0.49, 0.52, 0.57))]
    for sy, col, pc in ((-1, (0.82, 0.23, 0.23), (0.48, 0.14, 0.14)), (1, (0.18, 0.44, 0.82), (0.12, 0.25, 0.47))):
        p = sb.probe(sy)
        k = "p" if sy < 0 else "m"
        parts += [(f"st_cap_{k}", p["cap"], col), (f"st_metal_{k}", p["metal"], (0.79, 0.80, 0.82)),
                  (f"st_nut_{k}", p["nut"], (0.60, 0.63, 0.67)), (f"st_spring_{k}", p["spring"], (0.85, 0.87, 0.90)),
                  (f"st_plug_{k}", p["plug"], pc)]
    for nm, shp, col in parts:
        add(nm, nm, cq.Workplane("XY").add(shp.val() if hasattr(shp, "val") else shp), "probe", (ST_DX, 0, 0), color=col, st="probe")
    return out


def m4_screw():
    """M4 × 12 접시머리 (알루미늄 판 밑 접시 자리에서 위로)."""
    head = cq.Workplane("XY").add(cq.Solid.makeCone(4.0, 2.0, 2.2, cq.Vector(0, 0, 0)))
    return head.union(cyl(4.0, 12.0, 0, 0, 2.1))


# ═════════════════════ 점검 ═════════════════════
EXPECT = {("body6", "sb_"), ("body6", "smb_"), ("lid6", "sml_"), ("lid6", "st_"), ("top6", "st_"), ("bottom6", "sb_"),
          ("frame6", "m4"), ("pallet6", "m4")}


def interference(items):
    """출력 부품 · 팔레트 ↔ 나머지 겹침 부피 (6셀 장면만). 나사가 밑구멍에 물리는 곳은 뺀다."""
    its = [it for it in items if it["set"] == "6"]
    locs = [(it, located(it)) for it in its]
    hits, pairs = [], 0
    for i, (a, sa) in enumerate(locs):
        for c, sc_ in locs[i + 1:]:
            solid = lambda it: it["kind"] == "print" or it["name"] == "pallet6"
            if not (solid(a) or solid(c)):
                continue
            if any((a["name"] == p and c["name"].startswith(q)) or (c["name"] == p and a["name"].startswith(q)) for p, q in EXPECT):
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


def walls():
    """얇은 곳: 자석 자리 ↔ 셀 구멍 입구 · 바깥면, 받침틀 벽."""
    fr, fz = t.FUN5
    r_in = b.HOLE_D / 2 + fr                                            # 본체 셀 구멍 입구 반지름
    rm = t.MAG_SEAT_D5 / 2
    out = {}
    for nm, (mx, my) in (("모서리", s6.CORNERS[0]), ("긴 변 가운데", s6.MAG_MID[0])):
        dmin = min(math.hypot(mx - x, my - y) for x, y in s6.CELLS.values())
        out[nm] = round(dmin - r_in - rm, 2)
    c4 = b.CORNERS[0]
    out["4셀 모서리"] = round(min(math.hypot(c4[0] - x, c4[1] - y) for x, y in b.SLOTS.values()) - r_in - rm, 2)
    out["받침틀 짧은 변 · 긴 변"] = s6.frame_walls()
    return out


def probe_spots():
    """지금 브래킷 단자 자리(팔레트 좌표) ↔ 6셀 측정 패드 · 4셀 측정 구멍 사이 거리 (모두 0이어야 함)."""
    px = sb.PROBE_X + ST_DX
    spots = [(px, -b.h), (px, b.h)]
    pads = [s6.PAD_XY[k] for k in ("P+", "P-")]
    four = [b.SLOTS["D"], b.SLOTS["A"]]
    d = lambda a, c: round(math.hypot(a[0] - c[0], a[1] - c[1]), 2)
    return {"단자": spots, "6셀 패드": pads, "거리 6셀": [d(a, c) for a, c in zip(spots, pads)],
            "거리 4셀": [d(a, c) for a, c in zip(spots, four)]}


def net_gaps(items):
    """측정 패드 묶음(패드 + 선 + 셀 1 · 6 위 접점)과 다른 금속 사이의 가장 가까운 거리. 같은 셀(1 · 6)은 뺀다."""
    its = {it["name"]: it for it in items if it["set"] == "6"}
    metal = [n for n, it in its.items() if it["group"] in ("cells", "ct", "wire", "pad", "padwire", "screws", "magnets")]
    out = {}
    for k, s, nm in (("P+", 1, "p"), ("P-", 6, "m")):
        net = [f"pad_{nm}", f"wpad_{nm}", f"ctt_{s}"]
        comp = cq.Compound.makeCompound([located(its[n]) for n in net])
        best = (1e9, "")
        for n in metal:
            if n in net or n == f"cell_{s}":
                continue
            dd = comp.distance(located(its[n]))
            if dd < best[0]:
                best = (dd, n)
        out[k] = (round(best[0], 2), best[1])
    return out


# ═════════════════════ 그림 (위에서 본 간단한 판) ═════════════════════
def svg_top(mode):
    """mode: 'chain' · 'four' · 'six'. 팔레트 위에서 본 모습. 왼쪽 = 실린더 쪽."""
    S, M = 1.7, 16
    W = 98 * S + 2 * M
    X = lambda x: M + (x + 49) * S
    Y = lambda y: M + (49 - y) * S
    o = [f'<svg viewBox="0 0 {W:.0f} {W + 18:.0f}" width="100%" style="max-width:{340 if mode != "chain" else 300}px;display:block;margin:0 auto">']
    o.append(f'<rect x="{X(-49):.1f}" y="{Y(49):.1f}" width="{98 * S:.1f}" height="{98 * S:.1f}" rx="{8 * S:.1f}" fill="#e3e6ec" stroke="#b4bac6"/>')
    if mode != "chain":
        o.append(f'<rect x="2" y="{Y(30):.1f}" width="{M - 5}" height="{60 * S:.1f}" fill="#9aa3b2"/>')
        o.append(f'<text x="{M - 1}" y="{Y(-40):.1f}" font-size="10" fill="#5a6475" text-anchor="start">← 실린더 쪽</text>')
    if mode == "four":
        cells = {k: (b.SLOTS[k], v.UP7[k]) for k in "ABCD"}
        hx = 33
    else:
        cells = {k: (xy, s6.UP[k]) for k, xy in s6.CELLS.items()}
        hx = 46
    o.append(f'<rect x="{X(-hx):.1f}" y="{Y(33):.1f}" width="{2 * hx * S:.1f}" height="{66 * S:.1f}" rx="{5 * S:.1f}" fill="#f7f4ec" stroke="#1c2a4a" stroke-width="1.2"/>')
    if mode == "chain":
        def link(p, q, dash):
            (x1, y1), (x2, y2) = cells[p][0], cells[q][0]
            da = ' stroke-dasharray="2 5"' if dash else ""
            return (f'<line x1="{X(x1):.1f}" y1="{Y(y1):.1f}" x2="{X(x2):.1f}" y2="{Y(y2):.1f}" stroke="#2e9e55" stroke-width="5" '
                    f'stroke-linecap="round"{da}/>')
        o += [link(p, q, True) for p, q in s6.BOT_PAIRS] + [link(p, q, False) for p, q in s6.TOP_PAIRS]
    if mode in ("chain", "six"):                                        # 패드 선: 셀 위 접점 → 바깥으로 → 패드
        for k, s in s6.PROBE.items():
            (cx, cy), (px, py) = s6.CELLS[s], s6.PAD_XY[k]
            ty = v.tab_hole7(*s6.TOP[s])[1]
            o.append(f'<polyline points="{X(cx):.1f},{Y(cy):.1f} {X(cx):.1f},{Y(ty):.1f} {X(px):.1f},{Y(ty):.1f} {X(px):.1f},{Y(py):.1f}" '
                     f'fill="none" stroke="#e07a10" stroke-width="3.5" stroke-linejoin="round"/>')
    for k, ((x, y), up) in cells.items():
        o.append(f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="{9.25 * S:.1f}" fill="{"#e8a29a" if up else "#9ab8e6"}" stroke="{"#c0453a" if up else "#2f66c0"}" stroke-width="1.2"/>')
        dy = (11 if y < 0 else -5) if (mode == "four" and k in "AD") else 4                  # 단자 점과 안 겹치게
        o.append(f'<text x="{X(x):.1f}" y="{Y(y) + dy:.1f}" font-size="12" font-weight="700" text-anchor="middle" fill="#1d2330">{k}{"+" if up else "−"}</text>')
    if mode in ("chain", "six"):
        for k in s6.PROBE:
            px, py = s6.PAD_XY[k]
            o.append(f'<rect x="{X(px - 5.6):.1f}" y="{Y(py + 6):.1f}" width="{11.2 * S:.1f}" height="{12 * S:.1f}" rx="2" fill="#ecd27a" stroke="#a07a10" stroke-width="1"/>')
    if mode in ("four", "six"):
        for (x, y), col in (((-13, -13), "#c0392b"), ((-13, 13), "#2f66c0")):     # 측정 구멍 + 단자 (4셀 · 6셀 같은 자리)
            o.append(f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="{4.8 * S:.1f}" fill="none" stroke="#1c2a4a" stroke-width="1.2" stroke-dasharray="2 2"/>')
            o.append(f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="4.2" fill="{col}" stroke="#fff" stroke-width="1.5"/>')
        o.append(f'<line x1="{X(-13):.1f}" y1="{Y(13) + 5:.1f}" x2="{X(-13):.1f}" y2="{Y(-13) - 5:.1f}" stroke="#1c2a4a" stroke-width="1"/>')
        o.append(f'<text x="{X(-13) - 3:.1f}" y="{Y(0) + 4:.1f}" font-size="11" text-anchor="end" fill="#1c2a4a">26</text>')
    if mode == "chain":
        (x1, y1), (x6, y6) = s6.PAD_XY["P+"], s6.PAD_XY["P-"]
        o.append(f'<text x="{X(x1) + 22:.1f}" y="{Y(y1) + 4:.1f}" font-size="11" fill="#c0392b" font-weight="700">P+</text>')
        o.append(f'<text x="{X(x6) + 22:.1f}" y="{Y(y6) + 4:.1f}" font-size="11" fill="#2f66c0" font-weight="700">P−</text>')
        o.append(f'<text x="{W / 2:.1f}" y="{W + 12:.1f}" font-size="10.5" text-anchor="middle" fill="#5a6475">초록 실선 = 위 · 점선 = 아래 · 주황 = 측정 패드 선</text>')
    else:
        cap = {"four": "4셀 (지금): 셀 D · A 위를 잼", "six": "6셀: 같은 자리에 패드, 셀 1 · 6과 선으로"}[mode]
        o.append(f'<text x="{W / 2:.1f}" y="{W + 12:.1f}" font-size="11" text-anchor="middle" fill="#1d2330">{cap}</text>')
    o.append("</svg>")
    return "".join(o)


# ═════════════════════ 보기 파일 ═════════════════════
def cam(yaw, pitch, dist, target):
    return {"yaw": math.radians(yaw), "pitch": math.radians(pitch), "dist": dist, "target": list(target)}


def build(items, chk):
    meshes, inst = {}, []
    t0 = time.time()
    for it in items:
        if it["key"] not in meshes:
            meshes[it["key"]] = mesh_blob(it["shape"].val())
        inst.append({"n": it["name"], "k": it["key"], "g": it["group"], "c": list(it["color"]), "p": list(it["pos"]),
                     "rx": it["rx"], "rz": it["rz"], "ex": it["ex"], "set": it["set"], "see": it["see"]})
    print(f"메시 {len(meshes)}개 · 배치 {len(inst)}개 · {time.time() - t0:.1f}s")

    Z = TOP_Z
    V = {"iso": cam(-58, 26, 330, (0, 0, 38)), "top": cam(-90, 89.5, 300, (0, 0, 40)), "front": cam(-90, 4, 330, (0, 0, 40)),
         "side": cam(0, 4, 330, (0, 0, 40)), "cmp": cam(-28, 24, 520, (0, CMP_DY / 2, 40))}

    lab = []

    def L(text, p, cards, cls="", ex=0, st="6"):
        lab.append({"t": text, "p": list(p), "c": cards, "cls": cls, "ex": ex, "set": st})

    L("6셀 팩 92 × 66 · 높이 86.8", (0, -40, Z + 10), [0, 1, 2])
    L("6셀용 받침틀 (출력, 제안)", (40, -44, 12), [0, 7])
    L("팔레트 알루미늄 판 98 × 98 (기존)", (-30, -52, -6), [0, 7])
    L("지금 4셀 팩 66 × 66", (0, CMP_DY - 40, Z + 10), [0, 2], st="4")
    for k, (x, y) in s6.CELLS.items():
        L(f"셀 {k} ({'+' if s6.UP[k] else '−'} 위)", (x, y, Z + 8), [4])
    L("P+ 측정 패드", (s6.PAD_XY["P+"][0], s6.PAD_XY["P+"][1] - 4, Z - 2), [4], "ok")
    L("P− 측정 패드", (s6.PAD_XY["P-"][0], s6.PAD_XY["P-"][1] + 4, Z - 2), [4], "ok")
    for i, (x, y) in enumerate(s6.MAGS):
        L("모서리 자석 2장" if i < 4 else "더한 자석 2장", (x, y, H["Z_LID"] + 4), [5], "" if i < 4 else "ok")
    L("가이드(본체 위)", (s6.BX / 2, 0, H["Z_LID"] + 8), [6], ex=v.EX["body"])
    L("가이드(본체 위)", (b.h, -s6.BY / 2, H["Z_LID"] + 8), [6], ex=v.EX["body"])
    L("가이드(뚜껑 밑)", (-s6.BX / 2, 0, H["Z_LID"] + 2), [6], ex=v.EX["lid"])
    L("가이드(뚜껑 밑)", (-b.h, s6.BY / 2, H["Z_LID"] + 2), [6], ex=v.EX["lid"])
    for x, y in s6.TOP_SCREWS:
        L("위 나사", (x, y, Z + 6), [6], ex=v.EX["top"])
    L("짧은 변 벽 2.6", (-48, 0, 12), [7])
    L("긴 변: 기존 구멍에 M4", (b.JIG_OUTER, b.JIG_OUTER, 14), [7])
    L("+ 패드 = 4셀 셀 D 자리", (-6, -30, Z - 1), [8], "ok")
    L("− 패드 = 4셀 셀 A 자리", (-6, 30, Z - 1), [8], "ok")
    L("셀 1 위 접점", (-36, -13, Z - 1), [8])
    L("셀 6 위 접점", (-36, 13, Z - 1), [8])
    L("지금 브래킷 그대로 (비춰 보기)", (ST_DX + 58, 26, sb.Z_PT + 4), [8])

    pack6, pack4 = ["bottom6", "body6", "lid6", "top6"], ["bottom4", "body4", "lid4", "top4"]
    w = chk["walls"]
    hrs = chk["hours"]
    cards = [
        dict(t="6셀 팩 전체 모습", cam=V["iso"],
             h="<p>4셀 팩과 같은 네 부품(아래 접점판 · 본체 · 뚜껑 몸통 · 위 접점판)에 셀을 한 줄 더 붙였습니다. "
               "셀 사이 간격 26, 높이, 접점 · 자석 · 나사 종류는 지금 뽑고 있는 4셀 v7과 같습니다.</p>"
               "<p>가로만 66 → 92로 늘어서 팔레트 판(98 × 98) 위에 올라갑니다. 양쪽 여유는 3 mm씩입니다. "
               "측정 단자가 닿는 자리는 4셀과 똑같습니다(카드 8).</p>"),
        dict(t="4셀 팩과 나란히", cam=V["cmp"], cmp=True,
             h="<p>앞쪽이 지금 4셀 팩입니다. 높이와 세로(66)는 같고 가로만 26 늘었습니다. "
               "그래서 그리퍼가 66 쪽을 잡으면 4셀과 같은 폭이고, 측정 브래킷 높이 · 자리도 그대로입니다.</p>"),
        dict(t="조립 순서는 4셀과 같다", cam=cam(-58, 18, 430, (0, 0, 80)), explode=True,
             h="<ol><li>아래 접점판에 접점 6개 · 짝 3개 납땜</li><li>본체를 나사 2개로</li><li>본체 · 뚜껑에 자석</li>"
               "<li>셀 6개</li><li>뚜껑 몸통</li><li>위 접점판(접점 6개 · 짝 2개) 나사 4개</li></ol>"
               "<p>짝 사이 거리가 모두 26이라 4셀 때 쓰던 납땜 방법 그대로입니다.</p>"),
        dict(t="전기 흐름: 셀 6개 직렬", cam=cam(-62, 38, 250, (0, 0, 42)), solo=True,
             hl=["cells", "ct", "wire", "pad", "padwire"],
             h="<p>빨강 = + 가 위, 파랑 = − 가 위. 두 가지를 번갈아 꽂아서 1 → 6으로 한 줄로 이어집니다.</p>"
               + svg_top("chain")
               + "<p>팩의 + 끝은 셀 1 위, − 끝은 셀 6 위입니다. 여기서 짧은 선(주황)으로 측정 패드까지 끌어옵니다.</p>"),
        dict(t="자석: 4곳 → 6곳", cam=cam(-60, 52, 240, (0, 0, H["Z_LID"])), solo=True, hl=["magnets", "body"],
             h="<p>셀을 밑에서 밀어 올리는 스프링이 4개 → 6개라 뚜껑을 들어 올리는 힘도 1.5배입니다. "
               "그래서 자석 자리도 4곳 → 6곳으로 늘렸습니다(자리마다 2장 겹침, 4셀 v7과 같은 방식).</p>"
               "<p>더한 두 곳은 긴 변의 셀 사이입니다. 남는 두 칸에는 가이드가 들어갑니다.</p>"),
        dict(t="가이드 · 나사 자리", cam=cam(-58, 32, 330, (0, 0, 70)), explode=True, hl=["body", "lid", "top", "screws"],
             h="<p>본체 위 가이드 2개, 뚜껑 밑 가이드 2개는 4셀과 같은 모양이고 자리만 옮겼습니다(짧은 변 하나 + 긴 변 하나씩).</p>"
               "<p>위 접점판 나사는 4셀의 가운데 나사 자리가 셀에 너무 가까워져서, 모서리 2개 + 셀 넷 사이 2개 = 4개로 바꿨습니다.</p>"),
        dict(t="팔레트 위: 받침틀 (제안)", cam=cam(-50, 42, 300, (0, 0, 0)), hl=["frame", "pallet", "m4"], see=False,
             hide=["top", "lid", "cells", "ct", "wire", "magnets", "screws", "pad", "padwire"],
             h="<p>4셀 팔레트의 흰 틀(안쪽 70)에는 92 팩이 안 들어갑니다. 6셀 팔레트에는 흰 틀 대신 이 받침틀을 놓는 것을 제안합니다. "
               "알루미늄 판은 가공하지 않고, 기존 바깥 구멍 4개에 M4로 고정합니다.</p>"
               f"<p>팩은 판 위에 바로 앉아서 높이가 4셀과 같습니다. 짧은 변 쪽 벽은 {w['받침틀 짧은 변 · 긴 변'][0]} mm로 얇습니다.</p>"),
        dict(t="측정 자리: 4셀과 똑같이 (브래킷 · 스토퍼 그대로)", cam=cam(-90, 60, 130, (-16, 0, 86)), probe=True, see=True,
             seeList=["st_bracket", "st_endplate", "st_rods", "st_bolts", "st_nut", "st_plug", "top"],
             hl=["probe", "pad", "padwire", "ct"],
             h="<p>6셀은 셀이 26 간격으로 놓여서, 4셀 측정 자리(팩 가운데에서 13)에 셀이 오지 않습니다. "
               "그래서 그 자리에 <b>4셀 위 접점과 같은 접점(5223)을 하나씩 더 놓고</b>, 셀 1 · 6 위 접점과 짧은 선으로 납땜합니다.</p>"
               "<p>단자가 닿는 자리 · 간격 26 · 구멍 크기 · + / − 방향이 4셀과 같아서, 지금 브래킷과 스토퍼를 그대로 씁니다. "
               "아래 그림에서 4셀과 나란히 비교했습니다.</p>"
               "<p>다른 점 하나: 패드 밑에는 셀이 없어서 접점 버튼이 뚜껑에 닿으므로 패드를 0.9 올려 앉혔습니다. "
               "그래서 접점까지 깊이가 4셀 3.4 → 2.5입니다. 브래킷 높이를 그대로 두면 단자 스프링이 0.9 더 눌리는데, "
               "브래킷 조절 범위(나사 끝 ↔ 접점 0.5 ~ 3.5, 지금 2) 안이라 높이를 다시 맞출 필요는 없습니다. "
               "깊이까지 똑같이 하려면 버튼 없는 평평한 니켈 판(두께 0.5)을 패드로 쓰면 됩니다.</p>"),
    ]
    conds = [
        ("C1", "팔레트 = 기존 알루미늄 판 98 × 98, 구멍 8개. 가공하지 않음", "12-03 사진 · 4셀 받침틀 설계 때 정함", False),
        ("C2", "팩은 4셀 또는 6셀, 셀은 직렬, 팔레트 QR로 구분", "docs/process.md", False),
        ("C3", "팩 · 뚜껑은 그리퍼(벌림 100), 셀만 흡착 → 잡는 폭은 66 그대로", "12-11 사용자 · 12-03 그리퍼 기록", False),
        ("C4", "높이 · 접점 · 자석 · 나사는 4셀 v7(자석 2장 겹침)과 같게", "같은 부품을 사서 같은 방법으로 조립하려고", True),
        ("C5", "측정 단자가 닿는 자리 · 간격 26 · 깊이를 4셀과 똑같이 (브래킷 · 스토퍼 그대로)", "12-11 사용자 · station_1210 브래킷", False),
        ("C6", "프린터 3DWOX 1 (판 210 × 200)", "12-10 출력 기록", False),
        ("C7", "후보안 — 우리 공정에 대략 맞추되 확정 전까지 출력 파일은 만들지 않음", "12-11 사용자", False),
    ]
    asks = [
        "측정 패드 방식: 접점 2개 · 짧은 선 2개를 더 납땜하는 것이 괜찮은지 (카드 8)",
        "6셀 팔레트에 흰 틀 대신 받침틀을 놓아도 되는지 (흰 틀이 어떻게 붙어 있는지 모름)",
        "C4 가정(4셀 v7과 같은 부품 · 높이)이 맞는지",
    ]
    follow = [
        "R1: 셀 6칸 놓는 순서 · 티칭 추가 (4셀 칸 자리와 다름)",
        "R2 · R3 그리퍼: 92 × 66이라 66 쪽을 잡게 방향을 맞춰야 함 (92 쪽은 벌림 100에서 한쪽 4 mm뿐). 팩은 약 1.4배 무거움",
        "HMI · 로봇 코드: 지금 4셀만 받음 (docs/robot-control.md에 '6셀 팩을 이번에 할지' 열린 질문)",
        "측정 회로: 6셀 최대 약 25 V(4셀 16.8 V) — 전압 나누는 회로 범위 확인",
    ]
    ok_txt = "겹침 없음" if not chk["hits"] else f"겹침 {len(chk['hits'])}곳: " + ", ".join(f"{a}↔{c}" for a, c, _ in chk["hits"][:6])
    checks = [
        f"직렬: {chk['chain']}",
        f"부품끼리 겹침(나사가 물리는 곳 제외, {chk['pairs']}쌍): {ok_txt}",
        f"측정 자리: 브래킷 단자 ↔ 6셀 패드 가운데 {chk['spots']['거리 6셀']} mm, ↔ 4셀 측정 구멍 {chk['spots']['거리 4셀']} mm (둘 다 0 = 같은 자리)",
        f"패드 묶음 ↔ 가장 가까운 다른 금속: + 쪽 {chk['gaps']['P+'][0]} mm({chk['gaps']['P+'][1]}), − 쪽 {chk['gaps']['P-'][0]} mm({chk['gaps']['P-'][1]}). "
        "사이는 위 접점판 플라스틱 칸막이 · 뚜껑 윗면이 막음",
        f"자석 자리 ↔ 셀 구멍 입구 벽: 모서리 {w['모서리']} · 더한 자리 {w['긴 변 가운데']} (지금 4셀 모서리 {w['4셀 모서리']})",
        f"출력 시간 어림(네 부품 합): 6셀 {hrs[0]} · 4셀 {hrs[1]}. 네 부품을 판 하나에 같이 올릴 수 있음",
        "아직 모름: 실물 4셀 v7 자석 겹침 결과(오늘 출력분). 그 결과에 따라 6셀 자석 자리도 같이 바뀜",
        "아직 안 한 것: 출력 파일(STL · G-code) — 확정 뒤에 만듦",
    ]
    legend = [(v_[0], hexrgb(v_[1])) for k, v_ in s6.GROUPS6.items() if k not in ("probe",)]
    figs = [svg_top("four"), svg_top("six")]
    figtxt = ("빨강 · 파랑 점 = 지금 브래킷 단자. 4셀과 6셀에서 같은 자리 · 같은 간격 26 · 빨강(+)이 같은 쪽입니다. "
              "6셀은 그 자리에 접점(노랑)을 두고 셀 1 · 6 위 접점과 선(주황)으로 이었습니다. "
              "선은 팩 긴 변 쪽으로 돌려서 + 선과 − 선이 서로 멀리 떨어집니다.<br>"
              "남는 확인: 6셀은 전압이 최대 약 25 V(4셀 16.8 V)라 측정 회로가 받는 범위를 봐야 합니다.")
    data = {"figs": figs, "figtxt": figtxt, "meshes": meshes, "inst": inst, "labels": lab, "views": V, "cards": cards, "conds": conds, "asks": asks,
            "follow": follow, "checks": checks, "legend": legend}
    html = TPL.read_text(encoding="utf-8")
    html = html.replace("__TITLE__", "6셀 팩 하우징 — 가상 설계 (목업, 12-11)")
    html = html.replace("__SUBTITLE__", "우리 팔레트(알루미늄 판 98 × 98)에 맞춘 셀 6개 직렬 팩. 4셀 v7과 같은 부품 · 높이로 셀만 한 줄 더. 확정 전이라 출력 파일은 없습니다.")
    html = html.replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    OUT.write_text(html, encoding="utf-8")
    print("보기 파일:", OUT, f"{OUT.stat().st_size / 1e6:.1f} MB")


def main():
    items = scene()
    hits, pairs = interference(items)
    ok, chain = s6.chain_check()
    g6 = [estimate(it["shape"].val()) for it in items if it["name"] in ("bottom6", "body6", "lid6", "top6")]
    g4 = [estimate(it["shape"].val()) for it in items if it["name"] in ("bottom4", "body4", "lid4", "top4")]
    chk = {"hits": hits, "pairs": pairs, "chain": chain if ok else "틀림 — " + chain, "walls": walls(),
           "hours": (hm(sum(m for _, m in g6)), hm(sum(m for _, m in g4))), "grams": (sum(g for g, _ in g6), sum(g for g, _ in g4)),
           "spots": probe_spots(), "gaps": net_gaps(items)}
    print("겹침:", pairs, "쌍 →", hits or "없음")
    print("직렬:", ok, chain)
    print("벽:", chk["walls"])
    print("측정 자리:", chk["spots"])
    print("패드 묶음 ↔ 다른 금속:", chk["gaps"])
    print("출력 어림:", chk["hours"], "무게 어림(라프트 포함):", [round(q) for q in chk["grams"]])
    if "--check" in sys.argv:
        return
    build(items, chk)


if __name__ == "__main__":
    main()
