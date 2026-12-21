"""그리퍼 손가락 v3 출력판 — 설명 HTML (2026-12-11 밤)
    python -X utf8 build_grip_v3_guide_1211.py            → ../그리퍼손가락_v3_설명_1211.html
그림은 모두 모델(grip_v3.n_f · plate_left · jaw_left)의 단면을 그대로 SVG로 옮긴 것. 움직임은 브라우저에서 JS로.
출력용 파일은 만들지 않음.
"""
import json
import re
from pathlib import Path

import cadquery as cq
from cadquery.occ_impl.exporters.svg import getSVG
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.gp import gp_Trsf

import grip_v3 as g
import jig_v7 as j
from build_grip5_1211 import faces_at

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "그리퍼손가락_v3_설명_1211.html"
VIEWER = "그리퍼손가락_v3_목업_1211.html"          # 같은 폴더의 3D 보기 (묶음에서는 이름을 바꿔 씀)

PB = g.PB_B
D = g.n_f(PB)
ZB, TOP = D["z_bot"], D["top"]
LID_TOP_PLATE = 82.81                              # 뚜껑 위 윗판 아랫면 (build_grip_v3_1211 과 같음)
YS = g.HOLE_PITCH / 2                              # 나사 줄 단면 y
XP = -g.PACK_HALF                                  # 팩 옆면 x (왼쪽)
X_PAD, X_GRIP = XP - g.PAD, XP - g.U_IN            # 패드 붙는 면 · 흰 판 안쪽면
X_POUT, X_EDGE = XP - g.U_OUT, XP - g.U_EDGE       # 흰 판 바깥면 · 손가락 바깥면
X_SLOT = XP - g.U_IN - g.SLOT                      # 홈 바깥쪽 끝 (바깥 벽 안쪽면)


# ───────────── 단면 → SVG path ─────────────
def _edge_pts(e):
    if e.geomType() == "LINE":
        return [e.startPoint().toTuple(), e.endPoint().toTuple()]
    n = max(10, int(e.Length() / 0.3))
    return [e.positionAt(i / n).toTuple() for i in range(n + 1)]


def _chain(w):
    segs = [_edge_pts(e) for e in w.Edges()]
    out = segs.pop(0)
    near = lambda p, q: sum((a - b) ** 2 for a, b in zip(p, q)) < 1e-6
    while segs:
        for i, s in enumerate(segs):
            if near(s[0], out[-1]):
                out += s[1:]
                break
            if near(s[-1], out[-1]):
                out += s[::-1][1:]
                break
        else:
            raise RuntimeError("단면 선이 이어지지 않음")
        segs.pop(i)
    return out


XZ = lambda p: (p[0], -p[2])          # 앞에서 본 단면: x 오른쪽, z 위
XY = lambda p: (p[0], -p[1])          # 위에서 본 단면: x 오른쪽, y 위


def sec(shape, kind, c, proj):
    parts = []
    for f in faces_at(shape, kind, c):
        for w in [f.outerWire()] + f.innerWires():
            pts = [proj(q) for q in _chain(w)]
            parts.append("M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in pts) + "Z")
    return "".join(parts)


def path(d, cls):
    return f'<path class="{cls}" d="{d}"/>'


def rect(x0, x1, z0, z1, cls, extra=""):
    """모델 좌표 (x, z) 네모 → 앞 단면 SVG."""
    return f'<rect class="{cls}" x="{min(x0, x1):.2f}" y="{-max(z0, z1):.2f}" width="{abs(x1 - x0):.2f}" height="{abs(z1 - z0):.2f}" {extra}/>'


def lab(at, to, lines, anchor="start", size=2.6, cls="lb"):
    """at · to 는 SVG 좌표. lines: 문자열 또는 (첫 줄, 둘째 줄)."""
    if isinstance(lines, str):
        lines = (lines,)
    s = (f'<g class="{cls}"><line x1="{at[0]:.2f}" y1="{at[1]:.2f}" x2="{to[0]:.2f}" y2="{to[1]:.2f}" stroke-width="{size * 0.07:.3f}"/>'
         f'<circle cx="{at[0]:.2f}" cy="{at[1]:.2f}" r="{size * 0.2:.2f}"/>')
    dx = {"start": size * 0.4, "end": -size * 0.4, "middle": 0}[anchor]
    dy = -size * 0.55 * (len(lines) - 1) if anchor != "middle" else -size * 1.1 * (len(lines) - 1)
    s += f'<text x="{to[0] + dx:.2f}" y="{to[1] + dy:.2f}" font-size="{size}" text-anchor="{anchor}" dominant-baseline="middle">'
    for i, t in enumerate(lines):
        if i == 0:
            s += f'<tspan>{t}</tspan>'
        else:
            s += f'<tspan class="t2" x="{to[0] + dx:.2f}" dy="{size * 1.2:.2f}" font-size="{size * 0.86:.2f}">{t}</tspan>'
    return s + "</text></g>"


def P(x, z):
    return (x, -z)


# ───────────── 모양 ─────────────
FIN = D["finger"].val()
PADS = D["pads"][0].val()
PLATE = g.plate_left(PB).val()
JAW = g.jaw_left(PB).val()
GB = g.body(PB).val().BoundingBox()


def small_screw(y=YS):
    head = cq.Workplane("YZ").circle(2.5).extrude(2.0).translate((XP - g.U_OUT - 2.0, y, PB + g.HOLE_UP))
    shank = cq.Workplane("YZ").circle(1.3).extrude(6.0).translate((XP - g.U_OUT, y, PB + g.HOLE_UP))
    return head.union(shank).val()


SEC0 = dict(fin=sec(FIN, "y", 0, XZ), pad=sec(PADS, "y", 0, XZ), plate=sec(PLATE, "y", 0, XZ), jaw=sec(JAW, "y", 0, XZ))
SEC1 = dict(fin=sec(FIN, "y", YS, XZ), pad=sec(PADS, "y", YS, XZ), plate=sec(PLATE, "y", YS, XZ), jaw=sec(JAW, "y", YS, XZ),
            screw=sec(small_screw(), "y", YS, XZ))
ZT = PB + 14.0
SECT = dict(fin=sec(FIN, "z", ZT, XY), pad=sec(PADS, "z", ZT, XY), plate=sec(PLATE, "z", ZT, XY))


# ───────────── 1. 앞에서 본 그리퍼 (움직임) ─────────────
def svg_front():
    f = []
    f.append('<defs><g id="fing">')
    f.append(path(SEC0["jaw"], "jaw") + path(SEC0["plate"], "plate") + path(SEC0["fin"], "fin") + path(SEC0["pad"], "pad"))
    th = 8.0 - g.T_GRIP                                                    # 지난 5안 두께 8 → 2.7 더 두꺼움
    f.append(rect(XP, XP + th, ZB, TOP, "thick", 'id="thick" opacity="0"'))
    f.append('</g></defs>')
    # 그리퍼 몸통 + 센서
    f.append(rect(GB.xmin, GB.xmax, GB.zmin, GB.zmax, "gbody", 'rx="2"'))
    f.append(f'<text class="tbody" x="0" y="{-(GB.zmin + GB.zmax) / 2 - 3:.1f}" font-size="3.6" text-anchor="middle">그리퍼 몸통</text>')
    lz = (GB.zmin + GB.zmax) / 2 + 4
    f.append(f'<circle id="lamp" cx="22" cy="{-lz:.1f}" r="3.2" class="lampoff"/>')
    f.append(f'<text id="lamptx" x="27.5" y="{-lz:.1f}" font-size="3.3" dominant-baseline="middle" class="lamptx">닫힘 신호 꺼짐</text>')
    # 팩
    f.append('<g id="pack">')
    f.append(rect(-33, 33, 36, g.JOINT, "pbody") + rect(-33, 33, g.JOINT, LID_TOP_PLATE, "plid") + rect(-33, 33, LID_TOP_PLATE, g.PACK_TOP, "ptop"))
    f.append(f'<text class="ptx" x="0" y="{-(g.JOINT + LID_TOP_PLATE) / 2:.1f}" font-size="3.6" text-anchor="middle" dominant-baseline="middle">뚜껑</text>')
    f.append(f'<text class="ptx" x="0" y="{-49:.1f}" font-size="3.6" text-anchor="middle" dominant-baseline="middle">본체</text>')
    f.append(f'<text class="ptx2" x="0" y="{-39.5:.1f}" font-size="2.6" text-anchor="middle" dominant-baseline="middle">(아래쪽 생략)</text>')
    f.append('</g>')
    labs = (lab(P(X_POUT + 1.6, 104), P(-62, 108), ("흰 판", "그리퍼에 원래 붙은 판"), "end", 3.4)
            + lab(P(-29, 112), P(-62, 121), ("알루미늄 조", "흰 판을 잡고 움직임"), "end", 3.4)
            + lab(P(X_EDGE + 1.5, 62), P(-62, 70), ("새 손가락", "흰 판 아래 끝에 끼움"), "end", 3.4, "lb hi"))
    f.append(f'<g id="gl"><use href="#fing"/>{labs}</g><g id="gr"><use href="#fing"/></g>')
    # 흰 판 바깥 폭 (캘리퍼)
    cz = 124.0
    f.append(f'<g id="cal" class="cal"><line id="calx" x1="-41.5" y1="{-cz}" x2="41.5" y2="{-cz}" stroke-width="0.45"/>'
             f'<line id="call" x1="-41.5" y1="{-(PB + g.PH)}" x2="-41.5" y2="{-(cz + 2)}" stroke-width="0.3" stroke-dasharray="1.2 0.9"/>'
             f'<line id="calr" x1="41.5" y1="{-(PB + g.PH)}" x2="41.5" y2="{-(cz + 2)}" stroke-width="0.3" stroke-dasharray="1.2 0.9"/>'
             f'<text id="caltx" x="0" y="{-(cz + 2.2)}" font-size="3.5" text-anchor="middle" class="caltx">흰 판 바깥 83.0</text></g>')
    # 다 열었을 때: 손가락 바깥끼리 · 이음 아래
    wo = g.W_OPEN + 2 * (g.U_EDGE - g.U_OUT)
    f.append(f'<g id="opennote" class="onote" opacity="0">'
             f'<line x1="{-wo / 2:.2f}" y1="-33" x2="{wo / 2:.2f}" y2="-33" stroke-width="0.4"/>'
             f'<line x1="{-wo / 2:.2f}" y1="-30.5" x2="{-wo / 2:.2f}" y2="-35.5" stroke-width="0.4"/>'
             f'<line x1="{wo / 2:.2f}" y1="-30.5" x2="{wo / 2:.2f}" y2="-35.5" stroke-width="0.4"/>'
             f'<text x="0" y="-28.4" font-size="3.3" text-anchor="middle">손가락 바깥끼리 {wo:.1f}</text>'
             f'<line x1="{wo / 2 + 4:.2f}" y1="{-g.JOINT:.2f}" x2="{wo / 2 + 4:.2f}" y2="{-ZB:.2f}" stroke-width="0.4"/>'
             f'<line x1="{wo / 2 + 2:.2f}" y1="{-g.JOINT:.2f}" x2="{wo / 2 + 6:.2f}" y2="{-g.JOINT:.2f}" stroke-width="0.4"/>'
             f'<line x1="{wo / 2 + 2:.2f}" y1="{-ZB:.2f}" x2="{wo / 2 + 6:.2f}" y2="{-ZB:.2f}" stroke-width="0.4"/>'
             f'<text x="{wo / 2 + 5.5:.2f}" y="{-(g.JOINT + ZB) / 2 - 2.2:.2f}" font-size="3" text-anchor="start">뚜껑 아랫면</text>'
             f'<text x="{wo / 2 + 5.5:.2f}" y="{-(g.JOINT + ZB) / 2 + 1.6:.2f}" font-size="3" text-anchor="start">보다 12 아래</text></g>')
    return f'<svg id="sv_front" viewBox="-112 -172 200 146" xmlns="http://www.w3.org/2000/svg">{"".join(f)}</svg>'


def svg_ruler():
    lo, hi = 70.0, 110.0
    X = lambda w: (w - lo) / (hi - lo) * 200 + 10
    s = [f'<line x1="{X(lo)}" y1="20" x2="{X(hi)}" y2="20" class="rl" stroke-width="0.8"/>']
    for t in range(70, 111, 5):
        s.append(f'<line x1="{X(t)}" y1="17.5" x2="{X(t)}" y2="22.5" class="rl" stroke-width="0.5"/>'
                 f'<text x="{X(t)}" y="28" font-size="3.6" text-anchor="middle" class="rlt">{t}</text>')
    marks = [(g.W_CLOSE, "빈손 닫힘", "rk", 35), (g.W_SIG, "신호 켜진 폭", "rg", 35), (88.4, "두께 8이면", "rr", 41), (g.W_OPEN, "다 열림", "rk", 35)]
    for w, t, c, ty in marks:
        s.append(f'<circle cx="{X(w):.2f}" cy="20" r="1.7" class="{c}"/>'
                 f'<text x="{X(w):.2f}" y="{ty}" font-size="3.5" text-anchor="middle" class="{c}t">{t} {w}</text>')
    s.append(f'<g id="rptr"><path d="M0 0 L-3 -6 L3 -6 Z" class="rptr" transform="translate({X(g.W_SIG):.2f},16.5)"/></g>')
    s.append('<text x="10" y="8" font-size="3.6" class="rlt">흰 판 바깥 폭 (mm) — ▼ 지금 그림의 폭</text>')
    return f'<svg id="sv_ruler" viewBox="0 0 220 44" xmlns="http://www.w3.org/2000/svg">{"".join(s)}</svg>'


# ───────────── 2. 생김새 (옆 단면 · 위 단면) ─────────────
def svg_shape_side():
    s = [path(SEC1["fin"], "fin") + path(SEC1["pad"], "pad")]
    zh = PB + g.HOLE_UP
    s.append(lab(P((X_GRIP + X_SLOT) / 2, TOP - 1.2), P((X_GRIP + X_SLOT) / 2, TOP + 6), ("홈", "흰 판이 들어감"), "middle", 2.6))
    s.append(lab(P(X_EDGE + 1.3, TOP - 3), P(X_EDGE - 6, TOP - 1), "바깥 벽", "end", 2.6))
    s.append(lab(P(X_EDGE + 1.3, zh), P(X_EDGE - 6, zh), ("나사 창", "나사 머리가 들어감"), "end", 2.6))
    s.append(lab(P(X_SLOT + 1.6, PB - 3), P(X_EDGE - 6, PB - 6), ("발", "흰 판 아래 끝이 얹힘"), "end", 2.6))
    s.append(lab(P(X_PAD + 0.5, TOP - 6), P(XP + 6, TOP - 4), ("고무 패드", "두께 1, 아래 끝까지"), "start", 2.6))
    s.append(lab(P(X_GRIP + 1.6, zh), P(XP + 6, zh), ("나사 밑구멍", "잡는 면 쪽 1.0은 막힘"), "start", 2.6))
    s.append(lab(P((X_GRIP + X_PAD) / 2, 60), P(XP + 6, 60), ("잡는 벽", "뚜껑과 본체를 같이 누름"), "start", 2.6))
    s.append(lab(P(X_PAD + 0.4, ZB + 0.6), P(XP + 6, ZB - 2), ("아래 안쪽 깎음", "본체로 내려갈 때 입구"), "start", 2.6))
    x0, x1, z0, z1 = X_EDGE - 30, XP + 32, ZB - 9, TOP + 12
    return f'<svg viewBox="{x0} {-z1} {x1 - x0} {z1 - z0}" xmlns="http://www.w3.org/2000/svg">{"".join(s)}</svg>'


def svg_shape_top():
    hw = g.W_WIDE / 2
    s = [f'<rect class="plid" x="{XP}" y="-34" width="18" height="68"/>',
         f'<text class="ptx" x="{XP + 9}" y="0" font-size="2.8" text-anchor="middle" dominant-baseline="middle" transform="rotate(90 {XP + 9} 0)">팩 (뚜껑 쪽)</text>',
         path(SECT["fin"], "fin"), path(SECT["pad"], "pad"), path(SECT["plate"], "plate")]
    s.append(lab((X_GRIP - g.PT / 2, -6), (X_EDGE - 6, -10), ("흰 판", "홈 3.5에 판 3.2"), "end", 2.6))
    s.append(lab((X_GRIP - 1.6, -(hw - 1.1)), (X_EDGE - 6, -(hw + 5)), ("옆 벽", "판 양 끝을 막아 옆으로 안 밀림"), "end", 2.6))
    s.append(lab((X_EDGE + 1.3, 8), (X_EDGE - 6, 10), "바깥 벽", "end", 2.6))
    s.append(lab(((X_GRIP + X_PAD) / 2, hw - 3), (X_EDGE - 6, hw + 4), "잡는 벽", "end", 2.6))
    s.append(lab((X_PAD + 0.5, 12), (XP + 22, 18), ("고무 패드", "팩 옆면에 닿음"), "start", 2.6))
    x0, x1, y0, y1 = X_EDGE - 34, XP + 46, -hw - 9, hw + 9
    return f'<svg viewBox="{x0} {y0} {x1 - x0} {y1 - y0}" xmlns="http://www.w3.org/2000/svg">{"".join(s)}</svg>'


# ───────────── 3. 다는 순서 (움직임) ─────────────
def svg_install():
    s = [path(SEC1["jaw"], "jaw"), path(SEC1["plate"], "plate")]
    s.append(f'<g id="i_fin"><g>{path(SEC1["fin"], "fin")}</g><g id="i_pad">{path(SEC1["pad"], "pad")}</g></g>')
    s.append(f'<g id="i_scr" opacity="0">{path(SEC1["screw"], "screw")}</g>')
    s.append(lab(P(X_POUT + 1.6, PB + 30), P(X_EDGE - 10, PB + 36), "흰 판", "end", 3.2))
    s.append(lab(P(X_GRIP + 5, PB + 34), P(XP + 6, PB + 40), "알루미늄 조", "start", 3.2))
    s.append(f'<g id="i_lbf" opacity="0">{lab(P(X_EDGE + 1.3, PB + 14), P(X_EDGE - 10, PB + 20), "새 손가락", "end", 3.2, "lb hi")}</g>')
    s.append(f'<g id="i_note" class="lb hi" opacity="0">{lab(P(X_SLOT + 1.6, PB - 0.4), P(X_EDGE - 10, PB - 4), ("발에 닿을 때까지", "밀어 올림"), "end", 3.0, "lb hi")}</g>')
    x0, x1, z0, z1 = X_EDGE - 30, XP + 30, ZB - 30, PB + 46
    return f'<svg id="sv_inst" viewBox="{x0} {-z1} {x1 - x0} {z1 - z0}" xmlns="http://www.w3.org/2000/svg">{"".join(s)}</svg>'


# ───────────── 4. 어디를 잡나 · 뚜껑만 내릴 때 (움직임) ─────────────
def svg_cover():
    s = [rect(XP, XP + 30, 30, g.JOINT, "pbody")]
    s.append(f'<text class="ptx" x="{XP + 15}" y="{-45}" font-size="3" text-anchor="middle">본체</text>')
    s.append('<g id="c_mv">')
    s.append(rect(XP, XP + 30, g.JOINT, LID_TOP_PLATE, "plid") + rect(XP, XP + 30, LID_TOP_PLATE, g.PACK_TOP, "ptop"))
    s.append(f'<text class="ptx" x="{XP + 15}" y="{-(g.JOINT + LID_TOP_PLATE) / 2:.1f}" font-size="3" text-anchor="middle" dominant-baseline="middle">뚜껑</text>')
    s.append(path(SEC0["jaw"], "jaw") + path(SEC0["plate"], "plate") + path(SEC0["fin"], "fin") + path(SEC0["pad"], "pad"))
    s.append('</g>')
    # 팩을 잡았을 때 이름표
    bx = X_EDGE - 5
    br = lambda z0, z1, t, t2: (f'<line x1="{bx}" y1="{-z1:.2f}" x2="{bx}" y2="{-z0:.2f}" stroke-width="0.35"/>'
                                f'<line x1="{bx - 1.5}" y1="{-z1:.2f}" x2="{bx + 1.5}" y2="{-z1:.2f}" stroke-width="0.35"/>'
                                f'<line x1="{bx - 1.5}" y1="{-z0:.2f}" x2="{bx + 1.5}" y2="{-z0:.2f}" stroke-width="0.35"/>'
                                f'<text x="{bx - 2.5}" y="{-(z0 + z1) / 2 - 1.6:.2f}" font-size="2.7" text-anchor="end">{t}</text>'
                                f'<text x="{bx - 2.5}" y="{-(z0 + z1) / 2 + 2.0:.2f}" font-size="2.3" text-anchor="end" class="t2">{t2}</text>')
    s.append('<g id="c_br" class="brk">')
    s.append(br(ZB, g.JOINT, "본체 12", "이음 아래"))
    s.append(br(g.JOINT, g.PACK_TOP, "뚜껑 + 윗판 24.5", "패드로 누름"))
    s.append(lab(P(X_PAD + 0.5, TOP - 0.3), P(X_EDGE - 7, TOP + 6), ("팩 윗면보다 2 위", "손가락 위 끝"), "end", 2.4, "lb"))
    s.append('</g>')
    # 스치는 곳
    s.append(f'<g id="c_hit" opacity="0"><circle cx="{XP}" cy="{-g.JOINT}" r="3.2" class="hit"/>'
             f'{lab(P(XP - 2.6, g.JOINT - 1.5), P(X_EDGE - 6, g.JOINT - 9), ("여기를 스치며 내려감", "패드 아래쪽 ↔ 본체 윗모서리"), "end", 2.8, "lb red")}</g>')
    x0, x1, z0, z1 = X_EDGE - 46, XP + 34, 40, PB + 52
    return f'<svg id="sv_cov" viewBox="{x0} {-z1} {x1 - x0} {z1 - z0}" xmlns="http://www.w3.org/2000/svg"><defs><clipPath id="cclip"><rect x="{x0}" y="{-z1}" width="{x1 - x0}" height="{z1 - z0}"/></clipPath></defs><g clip-path="url(#cclip)">{"".join(s)}</g></svg>'


# ───────────── 5. 출력 자세 (선 그림) ─────────────
def to_bed(wp):
    bb = wp.val().BoundingBox()
    return wp.translate((-(bb.xmin + bb.xmax) / 2, -(bb.ymin + bb.ymax) / 2, -bb.zmin))


def view_svg(shape, V, w, h, sw=0.4, bed=8.0):
    """V: 보는 사람 쪽 방향(세계 좌표). 화면 위 = 세계 z를 V에 수직으로 내린 방향. 베드 판(두께 1)을 밑에 깔아 그림."""
    import math
    nv = lambda a: tuple(c / math.sqrt(sum(q * q for q in a)) for c in a)
    cross = lambda a, b: (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
    V = nv(V)
    dz = V[2]
    U = nv((-dz * V[0], -dz * V[1], 1 - dz * V[2]))
    R = cross(U, V)
    bb = shape.BoundingBox()
    plate = (cq.Workplane("XY").box(bb.xlen + 2 * bed, bb.ylen + 2 * bed, 1.0, centered=(True, True, False))
             .translate(((bb.xmin + bb.xmax) / 2, (bb.ymin + bb.ymax) / 2, bb.zmin - 1.0)).val())
    comp = cq.Compound.makeCompound([shape, plate])
    # gp_Ax2(0, +Z)의 화면 x = 세계 +X, 화면 위 = 세계 +Y → R → +X, U → +Y, V → +Z 로 돌려 놓고 위에서 봄
    tr = gp_Trsf()
    tr.SetValues(R[0], R[1], R[2], 0, U[0], U[1], U[2], 0, V[0], V[1], V[2], 0)
    turned = cq.Shape.cast(BRepBuilderAPI_Transform(comp.wrapped, tr, True).Shape())
    t = getSVG(turned, dict(width=w, height=h, marginLeft=12, marginTop=12, showAxes=False, projectionDir=(0, 0, 1),
                            strokeWidth=sw, strokeColor=(52, 58, 70), hiddenColor=(180, 180, 180), showHidden=False))
    t = re.sub(r"<\?xml[^>]*>", "", t)
    t = re.sub(r'<svg([^>]*)\swidth="[^"]*"\s+height="[^"]*"', rf'<svg\1 viewBox="0 0 {w} {h}" class="line3d"', t, count=1)
    return t


def print_pics():
    fin = to_bed(cq.Workplane("XY").add(FIN).rotate((0, 0, 0), (1, 0, 0), 90))
    a = view_svg(fin.val(), (-0.9, -1.5, 1.0), 340, 300, 0.5, 10)
    jig = to_bed(j.make_guide_v7())
    jb, fb = jig.val().BoundingBox(), fin.val().BoundingBox()
    x1 = jb.xmax + 10 + fb.xlen / 2
    x2 = x1 + fb.xlen + 10
    allp = cq.Compound.makeCompound([jig.val(), fin.translate((x1, 0, 0)).val(), fin.translate((x2, 0, 0)).val()])
    b = view_svg(allp, (-0.55, -1.5, 1.25), 520, 300, 0.45, 6)
    return a, b


# ───────────── HTML ─────────────
CSS = r"""
:root{--ink:#222834;--sub:#5c6472;--line:#d9dde4;--bg:#f3f4f6;--navy:#1d2b4a;--yel:#f3c13a;--fin:#f29a3a;--green:#22994a;--red:#c62f2f}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font-family:"Malgun Gothic","맑은 고딕",sans-serif;line-height:1.6}
header{background:var(--navy);color:#fff;padding:28px 32px 24px}header h1{margin:0;font-size:28px;letter-spacing:-.5px}
header h1 span{color:var(--yel)}header p{margin:8px 0 0;color:#c9d2e3;font-size:16px}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:14px}.chip{background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.22);border-radius:999px;padding:4px 12px;font-size:14px}
.chip a{color:var(--yel)}
main{max-width:1300px;margin:0 auto;padding:18px 20px 60px}
section{background:#fff;border:1px solid var(--line);border-radius:10px;margin:18px 0;padding:20px 24px}
h2{margin:0 0 4px;font-size:21px}h2 b{display:inline-block;background:var(--navy);color:var(--yel);border-radius:6px;padding:0 9px;margin-right:8px;font-size:18px}
.lead{color:var(--sub);margin:0 0 14px}
.row{display:flex;gap:22px;align-items:flex-start;flex-wrap:wrap}.row>.pic{flex:1 1 460px;min-width:320px}.row>.side{flex:0 1 360px}
svg{width:100%;height:auto;display:block}
.btns{display:flex;flex-wrap:wrap;gap:8px;margin:4px 0 10px}
button{font:inherit;font-size:15px;border:1px solid #b9c0cc;background:#fff;border-radius:7px;padding:6px 13px;cursor:pointer}
button.on{background:var(--navy);color:#fff;border-color:var(--navy)}button:hover{border-color:var(--navy)}
.cap{background:#f6f7f9;border-left:4px solid var(--fin);padding:10px 14px;border-radius:4px;min-height:74px;font-size:15.5px}
.cap b{display:block;font-size:16.5px;margin-bottom:2px}
.steps{list-style:none;margin:0;padding:0}.steps li{padding:9px 12px;border-radius:7px;margin-bottom:6px;border:1px solid var(--line);color:var(--sub);cursor:pointer;font-size:15px}
.steps li b{color:var(--ink)}.steps li.on{border-color:var(--fin);background:#fff6ec;color:var(--ink)}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:12px}.card{border:1px solid var(--line);border-radius:8px;padding:12px 14px;font-size:15px}
.card h3{margin:0 0 4px;font-size:16.5px}.card .n{display:inline-block;width:24px;height:24px;border-radius:50%;background:var(--fin);color:#fff;text-align:center;line-height:24px;font-size:14px;margin-right:6px}
.small{font-size:13.5px;color:var(--sub)}.two{display:grid;grid-template-columns:1fr 1fr;gap:18px}@media(max-width:820px){.two{grid-template-columns:1fr}}
.fig{border:1px solid var(--line);border-radius:8px;padding:8px;background:#fbfbfc}.fig .t{font-weight:bold;margin:2px 4px 6px;font-size:15px}
.fin{fill:#f29a3a;stroke:#96540e;stroke-width:.3;fill-rule:evenodd}.pad{fill:#2a2a2e;stroke:#2a2a2e;stroke-width:.1}
.plate{fill:#fafafa;stroke:#787c84;stroke-width:.3;fill-rule:evenodd}.jaw{fill:#ced2d8;stroke:#8c9098;stroke-width:.3}
.screw{fill:#9a9ea6;stroke:#54575e;stroke-width:.25}.gbody{fill:#b9bec7;stroke:#868b95;stroke-width:.35}
.thick{fill:#c62f2f;fill-opacity:.55;stroke:#c62f2f;stroke-width:.25;stroke-dasharray:1 .6}
.pbody{fill:#e8e0ca;stroke:#96886a;stroke-width:.3}.plid{fill:#dbcdaa;stroke:#96886a;stroke-width:.3}.ptop{fill:#cbba92;stroke:#96886a;stroke-width:.3}
.ptx{fill:#6d6249}.ptx2{fill:#9a8f76}.tbody{fill:#4b505a}
.lampoff{fill:#9aa0aa;stroke:#555;stroke-width:.35}.lampon{fill:#2bd35c;stroke:#14692e;stroke-width:.35;filter:drop-shadow(0 0 1.6px #2bd35c)}
.lamptx{fill:#3d424c;font-weight:bold}.lamptx.on{fill:#11813a}
.cal line{stroke:#222834}.caltx{fill:#222834;font-weight:bold;paint-order:stroke;stroke:#fff;stroke-width:1.1}
.onote line{stroke:#c62f2f}.onote text{fill:#c62f2f;font-weight:bold;paint-order:stroke;stroke:#fff;stroke-width:.9}
.lb line{stroke:#30394a}.lb circle{fill:#30394a}.lb text{fill:#222834;paint-order:stroke;stroke:#fff;stroke-width:.75;stroke-linejoin:round}
.lb .t2{fill:#5c6472}.lb.hi line,.lb.hi circle{stroke:#b85f00;fill:#b85f00}.lb.hi text{fill:#9a4f00;font-weight:bold}
.lb.sub line,.lb.sub circle{stroke:#8a92a0;fill:#8a92a0}.lb.sub text{fill:#6b7280}
.lb.red line,.lb.red circle{stroke:#c62f2f;fill:#c62f2f}.lb.red text{fill:#b42020;font-weight:bold}
.brk line{stroke:#30394a}.brk text{fill:#222834;paint-order:stroke;stroke:#fff;stroke-width:.7}.brk .t2{fill:#5c6472}
.hit{fill:none;stroke:#c62f2f;stroke-width:.8}
.rl{stroke:#8a92a0}.rlt{fill:#5c6472}.rk{fill:#30394a}.rkt{fill:#30394a}.rg{fill:#22994a}.rgt{fill:#1b7c3b;font-weight:bold}.rr{fill:#c62f2f}.rrt{fill:#b42020}
.rptr{fill:#f29a3a;stroke:#96540e;stroke-width:.4}
.line3d{max-height:340px}
#sv_inst,#sv_cov{max-height:580px}
.note{font-size:14px;color:var(--sub);margin-top:8px}
a.btn3d{display:inline-block;background:var(--yel);color:#1d2b4a;font-weight:bold;border-radius:7px;padding:6px 14px;text-decoration:none}
"""

JS = r"""
const ease=k=>k<.5?2*k*k:1-Math.pow(-2*k+2,2)/2;
function tw(a,b,ms,fn,tok,box){return new Promise(r=>{const t0=performance.now();(function f(t){if(box.tok!==tok)return r(false);let k=Math.min(1,(t-t0)/ms);fn(a+(b-a)*ease(k));k<1?requestAnimationFrame(f):r(true)})(performance.now())})}
const wait=(ms,tok,box)=>new Promise(r=>setTimeout(()=>r(box.tok===tok),ms));
const $=id=>document.getElementById(id);

/* 1. 앞에서 본 그리퍼 */
const FR={tok:0,w:WOPEN,pack:1,thick:0};
const ST={
 open:{w:WOPEN,pack:1,thick:0,lamp:0,cap:'<b>다 열림</b>흰 판 바깥 105.3. 손가락 바깥끼리는 111.1이고, 손가락은 뚜껑 아랫면보다 12 아래까지 내려옵니다. 매거진에서 뚜껑을 집을 때 빨간 선 안쪽에 옆 뚜껑이나 칸막이가 없어야 합니다.'},
 grip:{w:WSIG,pack:1,thick:0,lamp:1,cap:'<b>팩을 잡고 멈춤 → 신호 켜짐</b>손가락 두께(패드 포함) 5.3이면 66 팩을 잡았을 때 흰 판 바깥이 83.0에서 멈춥니다. 사진에서 닫힘 신호가 켜진 폭과 같아서, 로봇은 \'잡았다\'로 보고 다음 동작으로 갑니다.'},
 empty:{w:WCLOSE,pack:0,thick:0,lamp:0,cap:'<b>빈손으로 끝까지 닫힘 → 신호 꺼짐</b>74.3까지 닫히면 센서 불이 꺼집니다. 로봇 프로그램(r2.py)은 닫고 0.4초 뒤 신호가 꺼져 있으면 한 번 더 잡아 보고, 그래도 꺼져 있으면 에러로 멈춥니다.'},
 thick:{w:88.4,pack:1,thick:1,lamp:2,cap:'<b>지난 안처럼 두께 8이면</b>빨간 부분만큼 두꺼워서 88.4에서 멈춥니다. 신호가 켜진 자리(83.0)보다 5.4 넓어 신호가 안 켜질 가능성이 큽니다. 그래서 이번 손가락은 두께를 5.3으로 줄였습니다.'}};
function setW(w){const dx=(w-WSIG)/2;$('gl').setAttribute('transform',`translate(${-dx},0)`);$('gr').setAttribute('transform',`translate(${dx},0) scale(-1,1)`);
 $('calx').setAttribute('x1',-w/2);$('calx').setAttribute('x2',w/2);$('call').setAttribute('x1',-w/2);$('call').setAttribute('x2',-w/2);$('calr').setAttribute('x1',w/2);$('calr').setAttribute('x2',w/2);
 $('caltx').textContent='흰 판 바깥 '+w.toFixed(1);const X=(w-70)/40*200+10;$('rptr').setAttribute('transform',`translate(${X-RX0},0)`);FR.w=w}
function lamp(v){const l=$('lamp'),t=$('lamptx');l.setAttribute('class',v===1?'lampon':'lampoff');t.setAttribute('class','lamptx'+(v===1?' on':''));t.textContent=v===1?'닫힘 신호 켜짐':(v===2?'닫힘 신호 — 안 켜질 가능성 큼':'닫힘 신호 꺼짐')}
async function go(name){const s=ST[name],tok=++FR.tok;document.querySelectorAll('#fbtn button').forEach(b=>b.classList.toggle('on',b.dataset.s===name));
 $('fcap').innerHTML=s.cap;lamp(0);$('opennote').setAttribute('opacity',0);
 if(FR.pack!==s.pack||FR.thick!==s.thick){ if(FR.w<WOPEN-0.05&&!(await tw(FR.w,WOPEN,700,setW,tok,FR)))return;
   const p0=FR.pack,t0=FR.thick; if(!(await tw(0,1,450,k=>{$('pack').setAttribute('opacity',p0+(s.pack-p0)*k);$('thick').setAttribute('opacity',t0+(s.thick-t0)*k)},tok,FR)))return; FR.pack=s.pack;FR.thick=s.thick;}
 if(!(await tw(FR.w,s.w,Math.max(350,Math.abs(FR.w-s.w)*55),setW,tok,FR)))return;
 lamp(s.lamp); if(name==='open')$('opennote').setAttribute('opacity',1)}
document.querySelectorAll('#fbtn button').forEach(b=>b.onclick=()=>go(b.dataset.s));

/* 3. 다는 순서 */
const IN={tok:0,i:0,fy:-28,px:14,sx:-14,so:0};
const IS=[{fy:-28,px:14,sx:-14,so:0},{fy:-28,px:0,sx:-14,so:0},{fy:0,px:0,sx:-14,so:0},{fy:0,px:0,sx:0,so:1},{fy:0,px:0,sx:0,so:1}];
function iapply(){$('i_fin').setAttribute('transform',`translate(0,${-IN.fy})`);$('i_pad').setAttribute('transform',`translate(${IN.px},0)`);$('i_scr').setAttribute('transform',`translate(${IN.sx},0)`);$('i_scr').setAttribute('opacity',IN.so)}
async function istep(i){const tok=++IN.tok,t=IS[i];IN.i=i;document.querySelectorAll('#isteps li').forEach((li,k)=>li.classList.toggle('on',k===i));$('i_note').setAttribute('opacity',i===2?1:0);$('i_lbf').setAttribute('opacity',i>=3?1:0);
 if(i===0){Object.assign(IN,IS[0]);iapply();return}
 const a={...IN};await tw(0,1,i===2?1400:1000,k=>{IN.fy=a.fy+(t.fy-a.fy)*k;IN.px=a.px+(t.px-a.px)*k;IN.sx=a.sx+(t.sx-a.sx)*k;IN.so=t.so>a.so?Math.min(1,k*3):t.so;iapply()},tok,IN)}
document.querySelectorAll('#isteps li').forEach((li,k)=>li.onclick=()=>istep(k));
$('iprev').onclick=()=>istep(Math.max(0,IN.i-1));$('inext').onclick=()=>istep(Math.min(IS.length-1,IN.i+1));
$('iall').onclick=async()=>{const tok0=IN.tok+1;await istep(0);for(let k=1;k<IS.length;k++){if(!(await wait(500,IN.tok,IN)))return;await istep(k)}};

/* 4. 어디를 잡나 */
const CV={tok:0};
function cset(o){$('c_mv').setAttribute('transform',`translate(0,${-o})`);$('c_hit').setAttribute('opacity',(CV.mode==='lower'&&o<12)?1:0)}
async function cgo(n){const tok=++CV.tok;CV.mode=n;document.querySelectorAll('#cbtn button').forEach(b=>b.classList.toggle('on',b.dataset.s===n));
 if(n==='grip'){$('c_br').setAttribute('opacity',1);cset(0);$('ccap').innerHTML=CCAP.grip;return}
 $('c_br').setAttribute('opacity',0);$('ccap').innerHTML=CCAP.lower;cset(26);if(!(await wait(400,tok,CV)))return;
 if(!(await tw(26,13,900,cset,tok,CV)))return; if(!(await tw(13,0,2600,cset,tok,CV)))return;}
const CCAP={grip:'<b>팩을 잡았을 때</b>손가락 위 끝을 팩 윗면보다 2 위에 맞추면, 아래 끝은 본체 · 뚜껑 이음보다 12 아래로 내려옵니다. 뚜껑 · 윗판 24.5와 본체 12를 고무 패드 한 면으로 같이 잡습니다.',
 lower:'<b>뚜껑만 집어 본체에 내릴 때</b>손가락 아래쪽 12 mm가 본체 옆면을 따라 내려가면서 본체 윗모서리를 스칩니다. 아래 안쪽 모서리를 깎아 두어 걸리지는 않게 했지만, 처음에는 낮은 속도로 내려 보세요.'};
document.querySelectorAll('#cbtn button').forEach(b=>b.onclick=()=>cgo(b.dataset.s));

/* 처음 */
setW(WOPEN);$('thick').setAttribute('opacity',0);go('open').then(()=>setTimeout(()=>{if(FR.tok===1)go('grip')},1300));
istep(0);cgo('grip');
"""


def html():
    pa, pb = print_pics()
    rx0 = (g.W_SIG - 70) / 40 * 200 + 10
    js = (JS.replace("WOPEN", str(g.W_OPEN)).replace("WSIG", str(g.W_SIG)).replace("WCLOSE", str(g.W_CLOSE))
          .replace("RX0", f"{rx0:.2f}"))
    body = f"""
<header><h1>그리퍼 손가락 <span>v3</span> — 어떻게 생겼고 어떻게 다는지</h1>
<p>그리퍼 흰 판 아래 끝에 끼워 다는 새 손가락입니다. 팩 v7(66 × 66)의 뚜껑과 본체를 고무 패드 한 면으로 같이 잡습니다.</p>
<div class="chips"><span class="chip">같은 부품 2개 (하나는 돌려서 닮)</span><span class="chip">나사 6 mm 4개 + 고무 패드 2장</span>
<span class="chip">3DWOX 1 · 2개 1시간 51분</span><span class="chip"><a href="{VIEWER}">3D로 돌려 보기 →</a></span></div></header>
<main>

<section><h2><b>1</b>잡을 때 무슨 일이 일어나나</h2>
<p class="lead">앞에서 본 그리퍼입니다(손가락 가운데를 자른 면). 버튼을 누르면 그 상태로 움직입니다.</p>
<div class="btns" id="fbtn"><button data-s="open">다 열림</button><button data-s="grip">팩 잡음</button><button data-s="empty">빈손으로 닫힘</button><button data-s="thick">두께 8이었다면</button></div>
<div class="row"><div class="pic">{svg_front()}{svg_ruler()}</div>
<div class="side"><div class="cap" id="fcap"></div>
<p class="note">두께 5.3은 사진 3장(다 열림 105.3 · 신호 켜짐 83.0 · 끝까지 닫힘 74.3)에서 정했습니다. 신호가 켜지는 범위의 양 끝은 아직 재지 않았습니다(6번 참고).</p></div></div>
</section>

<section><h2><b>2</b>생김새</h2>
<p class="lead">왼쪽은 나사 자리를 지나게 자른 옆모습, 오른쪽은 위에서 자른 모습입니다. 주황이 새로 뽑는 손가락, 검은 띠가 고무 패드입니다.</p>
<div class="two"><div class="fig"><div class="t">옆에서 자른 모습</div>{svg_shape_side()}</div>
<div class="fig"><div class="t">위에서 자른 모습 (흰 판이 들어간 상태)</div>{svg_shape_top()}</div></div>
<p class="note">힘은 홈이 흰 판을 감싸서 받습니다. 나사는 손가락이 아래로 빠지지 않게 붙잡아 두는 역할입니다. 어깨 턱 · 단은 없앴고(12-11 밤 결정), 잡는 면은 위에서 아래 끝까지 한 면입니다.</p>
</section>

<section><h2><b>3</b>다는 순서</h2>
<p class="lead">나사 줄을 지나게 자른 옆모습입니다. 단계를 누르거나 '처음부터 보기'를 누르세요.</p>
<div class="row"><div class="pic">{svg_install()}</div>
<div class="side"><div class="btns"><button id="iall" class="on">처음부터 보기</button><button id="iprev">◀ 이전</button><button id="inext">다음 ▶</button></div>
<ol class="steps" id="isteps">
<li><b>0. 기존 손가락 떼기</b><br>나사를 풀어 지금 손가락을 뗍니다. 흰 판 아래 끝이 비어 있게 됩니다.</li>
<li><b>1. 고무 패드 붙이기</b><br>새 손가락 잡는 면에 패드를 위에서 아래 끝까지 붙입니다. 아래 깎인 모서리는 비워 둡니다.</li>
<li><b>2. 홈에 끼워 올리기</b><br>흰 판 아래 끝을 홈에 넣고 발에 닿을 때까지 밀어 올립니다.</li>
<li><b>3. 나사 조이기</b><br>바깥 벽 나사 창으로 6 mm 나사를 넣어 조입니다(한 손가락에 2개). 플라스틱이라 세게 조이지 않습니다.</li>
<li><b>4. 반대쪽</b><br>같은 부품을 돌려서 반대쪽 흰 판에 똑같이 답니다.</li></ol></div></div>
<div class="cards" style="margin-top:12px">
<div class="card"><h3>나사 4개</h3>기존 손가락 나사와 같은 굵기, <b>길이 6 mm</b>. 흰 판 3.2를 지나 손가락에 2.8 물립니다. 8 mm를 쓰면 잡는 면으로 뚫고 나옵니다.</div>
<div class="card"><h3>고무 패드 2장</h3>접착식, 42 × 35쯤, 두께 1 mm. 두께가 다르면 알려 주세요(0.2 다르면 잡는 폭이 0.4 바뀝니다).</div></div>
</section>

<section><h2><b>4</b>어디를 잡나 · 뚜껑만 내릴 때</h2>
<p class="lead">손가락 가운데를 자른 옆모습입니다(왼쪽 손가락만).</p>
<div class="btns" id="cbtn"><button data-s="grip">팩을 잡았을 때</button><button data-s="lower">뚜껑만 집어 본체에 내릴 때 ▶</button></div>
<div class="row"><div class="pic">{svg_cover()}</div><div class="side"><div class="cap" id="ccap"></div></div></div>
</section>

<section><h2><b>5</b>출력</h2>
<div class="two"><div class="fig"><div class="t">손가락은 끝면을 바닥에 세워서 뽑습니다</div>{pa}
<p class="small">옆모습이 층마다 그대로 쌓여 받침이 필요 없습니다. 손가락 위아래 방향이 한 층 안에 들어가서, 잡는 힘에 층 사이가 벌어지지 않습니다.</p></div>
<div class="fig"><div class="t">받침틀 v7과 한 판으로 뽑을 때</div>{pb}
<p class="small">왼쪽 받침틀(높이 8), 오른쪽 손가락 2개(높이 44.7)를 10씩 띄워 세웠습니다.</p></div></div>
<div class="cards" style="margin-top:12px">
<div class="card"><h3>손가락만 2개</h3><code>PRINT_grip_v3_1211</code><br>3DWOX 1 · <b>1시간 51분</b> · 20.9 g<br><span class="small">층 0.3 · 벽 1.2 · 채움 20% · 라프트. 하나만 다시 뽑는 파일(55분)도 들어 있음</span></div>
<div class="card"><h3>받침틀 v7 + 손가락 2개 한 판</h3><code>PRINT_jig_grip_1211</code><br>3DWOX 1 · <b>4시간 44분</b> · 44.3 g<br><span class="small">층 0.3 · 벽 1.6 · 채움 25% (받침틀 설정에서 층만 바꿈). 따로 뽑으면 합쳐 5시간 6분</span></div>
<div class="card"><h3>슬라이서 경고</h3>'역구배 형상' 경고가 뜹니다. 가로로 난 나사 밑구멍 · 나사 창 · 홈 끝 때문이고, 받침 없이 그대로 나옵니다. 처음 뽑을 때 1/3쯤에서 손가락이 라프트에 잘 붙어 있는지 한 번 봐 주세요.</div></div>
<p class="note">G-code를 다시 읽어 모델과 비교했습니다: 홈 3.5 · 잡는 벽 4.3 · 바깥 벽 2.6 · 판 아래 발 10.4 · 나사 자리 남은 벽 1.0 모두 같음(차이 0.02 이내).</p>
</section>

<section><h2><b>6</b>달고 나서 확인할 것</h2>
<div class="cards">
<div class="card"><h3><span class="n">1</span>닫힘 신호</h3>팩이나 뚜껑을 잡게 해 보고 그리퍼 위 센서 불이 켜지는지 봅니다.</div>
<div class="card"><h3><span class="n">2</span>신호 범위 양 끝</h3>공기를 빼고 손으로 천천히 닫으면서, 불이 켜질 때와 꺼질 때 흰 판 바깥 폭을 캘리퍼로 잽니다. 83.0이 그 가운데쯤이면 그대로 쓰고, 끝 쪽이면 센서를 레일에서 밀어 맞춥니다.</div>
<div class="card"><h3><span class="n">3</span>처음 내릴 때는 천천히</h3>뚜껑만 집어 본체에 내릴 때 패드 아래쪽이 본체 윗모서리를 스칩니다(4번 그림).</div>
<div class="card"><h3><span class="n">4</span>매거진 옆 공간</h3>다 열면 손가락 바깥끼리 111.1, 뚜껑 아랫면보다 12 아래까지 내려옵니다. 그 안에 옆 뚜껑 · 칸막이가 없어야 합니다(1번 '다 열림').</div></div>
<p class="note">아직 재지 않은 것: 신호가 켜지는 범위의 양 끝, 그리퍼 쪽 모양(알루미늄 조 · 몸통 위치는 사진으로 어림한 값이라 그림의 회색 부분은 대략입니다).<br>
근거: 12-11 저녁 사진 3장(흰 판 바깥 폭 105.3 · 83.0 · 74.3), ROBOT/r2.py 뚜껑 파지 확인(닫고 0.4초 뒤 M240), 그리퍼 TPC NFW2-16A(같은 형식 SMC MHL2-16D 기준 한쪽 45 N).</p>
</section>
</main>"""
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>그리퍼 손가락 v3 — 설명</title><style>{CSS}</style></head><body>{body}<script>{js}</script></body></html>"""


if __name__ == "__main__":
    t = html()
    OUT.write_text(t, encoding="utf-8")
    print(OUT, len(t))
