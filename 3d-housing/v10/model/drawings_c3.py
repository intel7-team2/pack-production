"""치수 도면 (SVG, 뷰어 안에 넣음). 모델을 평면으로 잘라 윤곽을 뽑고 그 위에 치수선을 얹는다.
CAD 파일이 아니라 목업 확인용 그림이다. 숫자는 모두 pack_model.py · pack_top.py 값에서 계산한다.

    import drawings_c3 as dw
    sheets = dw.build(locs)        # locs = {부품 이름: 제자리에 놓인 형상}
"""
import math

import cadquery as cq

import pack_model as b
import pack_top as t

h = b.h


# ───────── 단면 → 다각형 ─────────
def _edge_pts(e):
    if e.geomType() == "LINE":
        us = (0.0, 1.0)
    else:
        n = max(8, min(72, int(e.Length() / 0.3)))
        us = [i / n for i in range(n + 1)]
    return [e.positionAt(u) for u in us]


def _wire_poly(w):
    segs = [_edge_pts(e) for e in w.Edges()]
    out = segs.pop(0)
    while segs:
        end = out[-1]
        for i, sg in enumerate(segs):
            if (sg[0] - end).Length < 1e-3:
                out += sg[1:]
                break
            if (sg[-1] - end).Length < 1e-3:
                out += sg[-2::-1]
                break
        else:
            break
        segs.pop(i)
    return out


def section(shape, origin, normal):
    """shape을 평면으로 자른 면들 → [(바깥 윤곽, [안쪽 윤곽…])] (3D 점)."""
    plane = cq.Face.makePlane(None, None, cq.Vector(*origin), cq.Vector(*normal))
    try:
        faces = shape.intersect(plane).Faces()
    except Exception:
        return []
    return [(_wire_poly(f.outerWire()), [_wire_poly(w) for w in f.innerWires()]) for f in faces]


# ───────── 그림 한 장 ─────────
class Sheet:
    """u = 오른쪽, v = 위 (mm). fs = 글자 크기(mm)."""

    def __init__(self, title, note, fs=3.0):
        self.title, self.note, self.fs = title, note, fs
        self.el, self.box = [], [1e9, 1e9, -1e9, -1e9]

    def _grow(self, u, v, pad=0.0):
        bx = self.box
        bx[0], bx[1], bx[2], bx[3] = min(bx[0], u - pad), min(bx[1], v - pad), max(bx[2], u + pad), max(bx[3], v + pad)

    @staticmethod
    def _f(x):
        return f"{x:.2f}".rstrip("0").rstrip(".")

    def _path(self, pts):
        return "M" + " L".join(f"{self._f(u)} {self._f(-v)}" for u, v in pts) + " Z"

    def faces(self, faces, proj, color, opacity=0.55, clip=None):
        """단면 면들을 채워 그린다. proj: 3D 점 → (u, v). clip = (u0, v0, u1, v1) 안에 걸친 것만."""
        col = "rgb(" + ",".join(str(int(c * 255)) for c in color) + ")"
        for outer, inners in faces:
            loops = [[proj(p) for p in outer]] + [[proj(p) for p in w] for w in inners]
            if clip and not any(clip[0] <= u <= clip[2] and clip[1] <= v <= clip[3] for u, v in loops[0]):
                continue
            if not clip:
                for u, v in loops[0]:
                    self._grow(u, v)
            d = " ".join(self._path(lp) for lp in loops)
            self.el.append(f'<path d="{d}" fill="{col}" fill-opacity="{opacity}" fill-rule="evenodd" class="ol"/>')

    def poly(self, pts, cls="ol", fill="none", dash=False, close=True):
        d = self._path(pts) if close else self._path(pts)[:-2]
        for u, v in pts:
            self._grow(u, v)
        da = f' stroke-dasharray="{self._f(self.fs * 0.5)} {self._f(self.fs * 0.35)}"' if dash else ""
        self.el.append(f'<path d="{d}" fill="{fill}" class="{cls}"{da}/>')

    def circle(self, c, d, cls="ol", dash=False, fill="none"):
        self._grow(c[0], c[1], d / 2)
        da = f' stroke-dasharray="{self._f(self.fs * 0.5)} {self._f(self.fs * 0.35)}"' if dash else ""
        self.el.append(f'<circle cx="{self._f(c[0])}" cy="{self._f(-c[1])}" r="{self._f(d / 2)}" fill="{fill}" class="{cls}"{da}/>')

    def cross(self, c, r=1.6):
        r *= self.fs / 3.0
        self.el.append(f'<path d="M{self._f(c[0] - r)} {self._f(-c[1])}H{self._f(c[0] + r)}M{self._f(c[0])} {self._f(-c[1] - r)}V{self._f(-c[1] + r)}" class="cl"/>')

    def line(self, p1, p2, cls="cl"):
        self._grow(*p1)
        self._grow(*p2)
        self.el.append(f'<path d="M{self._f(p1[0])} {self._f(-p1[1])}L{self._f(p2[0])} {self._f(-p2[1])}" class="{cls}"/>')

    def text(self, p, s, cls="lb", anchor="middle", size=1.0, rot=0):
        fs = self.fs * size
        w = _tw(s, fs)
        self._grow(p[0] - (w if anchor == "end" else w / 2 if anchor == "middle" else 0), p[1] - fs * 0.4)
        self._grow(p[0] + (w if anchor == "start" else w / 2 if anchor == "middle" else 0), p[1] + fs)
        tr = f' transform="rotate({self._f(rot)} {self._f(p[0])} {self._f(-p[1])})"' if rot else ""
        self.el.append(f'<text x="{self._f(p[0])}" y="{self._f(-p[1])}" font-size="{self._f(fs)}" text-anchor="{anchor}" class="{cls}" '
                       f'stroke-width="{self._f(fs * 0.28)}"{tr}>{s}</text>')

    def _arrow(self, tip, d):
        s = self.fs * 0.62
        nx, ny = -d[1], d[0]
        p = [(tip[0], tip[1]), (tip[0] - d[0] * s + nx * s * 0.28, tip[1] - d[1] * s + ny * s * 0.28),
             (tip[0] - d[0] * s - nx * s * 0.28, tip[1] - d[1] * s - ny * s * 0.28)]
        self.el.append(f'<path d="{self._path(p)}" class="da"/>')

    def dim(self, p1, p2, off, text, out=None):
        """p1 · p2 사이 치수. off = 치수선을 띄우는 방향과 거리. out = True면 글자를 치수선 밖(p2 쪽)에 둠."""
        fs = self.fs
        a, c = (p1[0] + off[0], p1[1] + off[1]), (p2[0] + off[0], p2[1] + off[1])
        L = math.dist(a, c)
        d = ((c[0] - a[0]) / L, (c[1] - a[1]) / L)
        ol = math.hypot(*off)
        if ol > 1e-6:
            e = (off[0] / ol, off[1] / ol)
            for q, q2 in ((p1, a), (p2, c)):
                self.line((q[0] + e[0] * fs * 0.25, q[1] + e[1] * fs * 0.25), (q2[0] + e[0] * fs * 0.4, q2[1] + e[1] * fs * 0.4), "dl")
        else:
            e = (-d[1], d[0])
        tw = _tw(text, fs)
        if out is None:
            out = L < tw + fs * 1.6
        vertical = abs(d[1]) > abs(d[0])
        if out:                                             # 짧은 치수: 화살표를 바깥에서 안으로, 글자는 p2 바깥
            for tip, s_ in ((a, 1), (c, -1)):
                self._arrow(tip, (d[0] * s_, d[1] * s_))
            self.line((a[0] - d[0] * fs * 1.5, a[1] - d[1] * fs * 1.5), (c[0] + d[0] * fs * 1.5, c[1] + d[1] * fs * 1.5), "dl")
            tp = (c[0] + d[0] * fs * 1.9, c[1] + d[1] * fs * 1.9)
            if vertical:
                up = d[1] > 0
                self.text((tp[0], tp[1] - (0 if up else fs * 0.75)), text, "dt", "middle")
            else:
                self.text((tp[0], tp[1] - fs * 0.36), text, "dt", "start" if d[0] > 0 else "end")
        else:
            self.line(a, c, "dl")
            self._arrow(a, (-d[0], -d[1]))
            self._arrow(c, d)
            m = ((a[0] + c[0]) / 2, (a[1] + c[1]) / 2)
            if vertical:
                side = -1 if e[0] < 0 else 1                # 글자는 치수선 바깥쪽(띄운 방향)에 세로로
                self.text((m[0] + side * fs * 0.45 + (fs * 0.72 if side > 0 else 0), m[1]), text, "dt", "middle", rot=-90)
            else:
                side = -1 if e[1] < 0 else 1
                self.text((m[0], m[1] + (fs * 0.42 if side > 0 else -fs * 1.12)), text, "dt", "middle")

    def dia(self, c, d, ang, text, ext=None):
        """지름 치수: 원을 가로지르는 선 + 한쪽 끝 바깥에 글자."""
        fs = self.fs
        r, a = d / 2, math.radians(ang)
        dx, dy = math.cos(a), math.sin(a)
        p1, p2 = (c[0] - dx * r, c[1] - dy * r), (c[0] + dx * r, c[1] + dy * r)
        ext = fs * 1.6 if ext is None else ext
        end = (p2[0] + dx * ext, p2[1] + dy * ext)
        self.line(p1, end, "dl")
        self._arrow(p1, (-dx, -dy))
        self._arrow(p2, (dx, dy))
        self.text((end[0] + (fs * 0.3 if dx >= 0 else -fs * 0.3), end[1] - fs * 0.36), text, "dt", "start" if dx >= 0 else "end")

    def svg(self, window=None, margin=None):
        m = self.fs * 1.2 if margin is None else margin
        u0, v0, u1, v1 = window or self.box
        u0, v0, u1, v1 = u0 - m, v0 - m, u1 + m, v1 + m
        vb = f"{self._f(u0)} {self._f(-v1)} {self._f(u1 - u0)} {self._f(v1 - v0)}"
        return (f'<svg viewBox="{vb}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{self.title}">'
                + "".join(self.el) + "</svg>")

    def data(self, window=None):
        return {"title": self.title, "note": self.note, "svg": self.svg(window)}


def _tw(s, fs):
    return sum(1.0 if ord(ch) > 0x2E80 else 0.58 for ch in s) * fs


def _col(group):
    return t.GROUPS[group][1]


# ───────── 도면 ─────────
def sheet_section(L, v):
    """① 셀 B · C를 지나는 세로 단면 (x = 13). 화면 오른쪽 = −Y (3D의 '단면: 기존 스프링' 장면과 같은 방향)."""
    s = Sheet("① 세로 단면 (셀 B · C를 지나는 면): 높이와 측정 구멍",
              "왼쪽이 B(P−), 오른쪽이 C(P+). 스프링은 셀 가운데에서 2 mm 바깥에 닿습니다.")
    pr = lambda p: (-p.y, p.z)
    org, nrm = (h, 0, 0), (1, 0, 0)
    for name, grp, op in ((f"bottom_{v}", "bottom", 0.6), (f"body_{v}", "body", 0.6), (f"lid_{v}", "lid", 0.6), (f"top_{v}", "top", 0.6),
                          ("cell_B", "cells", 0.3), ("cell_C", "cells", 0.3), ("ct_top_B", "ct_top", 0.95), ("ct_top_C", "ct_top", 0.95),
                          ("ct_bot_B", "ct_bot", 0.95), ("ct_bot_C", "ct_bot", 0.95), ("oldprobe_P+", "oldprobe", 0.8), ("oldprobe_P-", "oldprobe", 0.8)):
        col = (0.18, 0.40, 0.79) if name == "cell_B" else _col(grp)
        s.faces(section(L[name], org, nrm), pr, col, op)
    H, ZL, ZT, half = t.TOTAL_H, t.Z_LID, t.Z_TP, b.BODY / 2
    for u in (-h, h):
        s.line((u, -2.0), (u, H + 2.0), "cl")
    for u in (-t.SPRING_PITCH / 2, t.SPRING_PITCH / 2):
        s.line((u, H - 6.0), (u, H + 24.0), "cl")
    # 아래: 폭 · 셀 간격
    s.dim((-h, 0), (h, 0), (0, -6), f"{b.PITCH:.0f}")
    s.dim((-half, 0), (half, 0), (0, -12), f"{b.BODY:.0f}")
    # 위: 스프링 간격
    zt = H + 19.0
    s.dim((-t.SPRING_PITCH / 2, zt), (t.SPRING_PITCH / 2, zt), (0, 6), f"스프링 간격 {t.SPRING_PITCH:.0f}")
    # 왼쪽: 층 높이
    for z0, z1, tx in ((0, t.BOT_T, f"{t.BOT_T:.0f}"), (t.BOT_T, ZL, f"{t.BODY_H:.2f}"), (ZL, ZT, f"{b.LID_CAP}"), (ZT, H, f"{b.TOP_T:.0f}")):
        s.dim((-half, z0), (-half, z1), (-7, 0), tx)
    s.dim((-half, 0), (-half, H), (-16, 0), f"팩 높이 {H:.2f}")
    # 오른쪽: 셀 · 스프링 · 측정 깊이
    zc = t.FACE_BOT + b.SPRING_WORK
    s.dim((half, t.FACE_BOT), (half, zc), (7, 0), f"{b.SPRING_WORK}")
    s.dim((half, zc), (half, zc + b.CELL_L), (7, 0), f"셀 {b.CELL_L}")
    s.dim((half, H - t.BACK_DEPTH), (half, H), (7, 0), f"{t.BACK_DEPTH:.1f}")
    # 안쪽 지름
    s.dim((-h - b.HOLE_D / 2, 30.0), (-h + b.HOLE_D / 2, 30.0), (0, 0), f"Ø{b.HOLE_D}")
    s.dim((h - b.LID_HOLE_D / 2, ZL + 9.0), (h + b.LID_HOLE_D / 2, ZL + 9.0), (0, 0), f"Ø{b.LID_HOLE_D}")
    fd = b.HOLE_D + 2 * b.FUN_R
    s.dim((h - fd / 2, ZL), (h + fd / 2, ZL), (0, -7.5), f"입구 Ø{fd:.1f}")
    s.text((-h, 12.0), "B", "lb", size=1.5)
    s.text((h, 16.0), "C", "lb", size=1.5)
    s.text((half + 8.5, t.FACE_BOT - 4.5), "스프링", "lb", "middle", 0.8)
    s.text((half + 8.5, H + 2.0), "접점까지", "lb", "middle", 0.8)
    return s.data()


def sheet_body(L, v):
    """② 본체 윗면 (위에서 봄)."""
    s = Sheet("② 본체 윗면 (위에서 봄): 셀 구멍 · 너트 · 가이드", "위가 +Y(A · B 쪽). 진한 부분이 위로 솟은 가이드, 맞은편 홈은 뚜껑 가이드가 들어오는 자리입니다.")
    pr = lambda p: (p.x, p.y)
    ZL, half = t.Z_LID, b.BODY / 2
    s.faces(section(L[f"body_{v}"], (0, 0, ZL - 0.02), (0, 0, 1)), pr, _col("body"), 0.6)
    s.faces(section(L[f"body_{v}"], (0, 0, ZL + 0.25), (0, 0, 1)), pr, (0.55, 0.42, 0.20), 0.85)
    for i in range(4):
        s.faces(section(L[f"nut5_{v}_{i}"], (0, 0, ZL - 1.0), (0, 0, 1)), pr, _col("steel"), 0.95)
    fd = b.HOLE_D + 2 * b.FUN_R
    for k, (x, y) in b.SLOTS.items():
        s.circle((x, y), b.HOLE_D, "ol")
        s.cross((x, y))
        s.text((x, y - 6.5), k + (" (+ 위)" if b.UP_PLUS[k] else " (− 위)"), "lb", size=0.85)
    s.dim((-half, -half), (half, -half), (0, -13), f"{b.BODY:.0f}")
    s.dim((-half, -half), (-half, half), (-13, 0), f"{b.BODY:.0f}")
    s.dim((-h, half), (h, half), (0, 6), f"셀 간격 {b.PITCH:.0f}")
    s.dim((half, -h), (half, h), (6, 0), f"{b.PITCH:.0f}")
    s.dim((-b.MAG_POS, half), (b.MAG_POS, half), (0, 12), f"너트 · 자석 중심 {2 * b.MAG_POS:.0f}")
    s.dia(b.SLOTS["A"], fd, 145, f"입구 Ø{fd:.1f}", ext=5.5)
    s.dia(b.SLOTS["D"], b.HOLE_D, 205, f"구멍 Ø{b.HOLE_D}", ext=9.0)
    s.text((0, -half - 21.5), f"모서리 4곳 너트 자리: 맞변 {t.NUT_POCKET_AF} · 깊이 {t.NUT_POCKET_D:.1f}", "dt", "middle", 0.9)
    if v == "c3r":
        ub, vob, vmb, rb = t.RG_BASE
        ln, vo, vi = ub + rb, vob + rb, vmb - rb
        s.dim((-ln, -vo), (ln, -vo), (0, -5.5), f"가이드 길이 {2 * ln:.0f}")
        s.dim((vi, 0), (vo, 0), (0, -23), f"폭 {vo - vi:.1f}", out=True)
        s.dim((vo, 0), (half, 0), (0, 23), f"{half - vo:.1f}", out=True)
    else:
        s.dia((b.MAG_POS, 0), t.LG_D, 90, f"돌기 Ø{t.LG_D:.0f} × {t.LG_H}", ext=14)
        s.dia((-b.MAG_POS, 0), t.LG_HOLE, 90, f"구멍 Ø{t.LG_HOLE}", ext=14)
    return s.data()


def sheet_top(L, v):
    """③ 위 접점판 (위에서 봄): 측정 구멍."""
    s = Sheet("③ 팩 윗면 (위에서 봄): 측정 구멍과 스프링 간격",
              "점선 원 = 아래에 있는 셀, 점선 네모 = 접점 판과 탭. 구멍은 스프링 간격 30에 맞추고 접점은 셀 가운데에 둡니다.")
    pr = lambda p: (p.x, p.y)
    H, half = t.TOTAL_H, b.BODY / 2
    s.faces(section(L[f"top_{v}"], (0, 0, H - 0.02), (0, 0, 1)), pr, _col("top"), 0.5)
    for k, (x, y) in b.SLOTS.items():
        s.circle((x, y), b.CELL_D_NOM, "cl", dash=True)
        s.cross((x, y))
    fd = t.TOP_PROBE_D + 2 * t.PROBE_FUN[v]
    for k, slot in t.PROBE_SLOT.items():
        cx, cy = b.SLOTS[slot]
        sg = 1 if cy > 0 else -1
        hw, hl = b.CT_W / 2, b.CT_H / 2                                  # 접점 판: 탭 방향(±Y)으로 12, 가로 11.2
        s.poly([(cx - hw, cy - hl), (cx + hw, cy - hl), (cx + hw, cy + hl), (cx - hw, cy + hl)], "cl", dash=True)
        y0, y1 = cy + sg * hl, cy + sg * b.TAB_END
        s.poly([(cx - b.TAB_W / 2, y0), (cx + b.TAB_W / 2, y0), (cx + b.TAB_W / 2, y1), (cx - b.TAB_W / 2, y1)], "cl", dash=True)
        px, py = t.OLD_PROBES[k]
        s.circle((px, py), t.TOP_PROBE_D, "ol")
        s.cross((px, py), 2.2)
        s.text((px + 7.5, py + sg * 11.5 - 1.0), f"{k.replace('-', '−')} ({slot})", "lb", "start", 1.0)
    pp, pm = t.OLD_PROBES["P+"], t.OLD_PROBES["P-"]
    s.dim((h, -h), (h, h), (26, 0), f"셀 간격 {b.PITCH:.0f}")
    s.dim((pp[0], pp[1]), (pm[0], pm[1]), (33, 0), f"스프링 간격 {t.SPRING_PITCH:.0f}")
    s.dim((h, h), (pm[0], pm[1]), (-9.5, 0), f"{pm[1] - h:.1f}", out=True)
    s.dia(pm, fd, 103, f"입구 Ø{fd:.1f}", ext=7.0)
    s.dia(pp, t.TOP_PROBE_D, 222, f"구멍 Ø{t.TOP_PROBE_D}", ext=9.5)
    s.dim((0, -half), (h, -half), (0, -6), f"{h:.0f}")
    s.dim((h, -half), (half, -half), (0, -6), f"{half - h:.0f}")
    s.dim((-half, -half), (half, -half), (0, -13), f"{b.BODY:.0f}")
    s.dim((-half, -half), (-half, half), (-7, 0), f"{b.BODY:.0f}")
    s.line((0, -half - 2), (0, half + 2), "cl")
    s.line((-half - 2, 0), (half + 2, 0), "cl")
    s.text((-h, h - 7.0), "A", "lb", size=1.2)
    s.text((-h, -h - 7.0), "D", "lb", size=1.2)
    s.text((-half, half + 3.0), "컨베이어 흐름 →  (스토퍼는 오른쪽)", "lb", "start", 0.9)
    return s.data()


def sheet_guide(L, v):
    """④ 가이드 단면 (서쪽 변 가운데, 뚜껑을 덮은 상태) — 크게."""
    ZL, half = t.Z_LID, b.BODY / 2
    pr = lambda p: (p.x, p.z)
    if v == "c3r":
        s = Sheet("④ 가이드 단면 (서쪽 변 가운데, 뚜껑을 덮은 상태)", "위 = 뚜껑 몸통(등성이가 아래로), 아래 = 본체(골). 5배로 키운 그림입니다.", fs=0.62)
        win = (-half - 4.6, ZL - 7.4, -19.5, ZL + 4.6)
        org, nrm = (0, 0.0, 0), (0, 1, 0)
        s.faces(section(L[f"body_{v}"], org, nrm), pr, _col("body"), 0.6, clip=win)
        s.faces(section(L[f"lid_{v}"], org, nrm), pr, _col("lid"), 0.6, clip=win)
        ub, vob, vmb, rb = t.RG_BASE
        ut, vot, vmt, rt = t.RG_TOP
        bo, bi, to, ti = vob + rb, vmb - rb, vot + rt, vmt - rt
        s.dim((-half, ZL), (-bo, ZL), (0, 2.4), f"{half - bo:.1f}", out=False)
        s.dim((-bo, ZL), (-bi, ZL), (0, 2.4), f"밑 폭 {bo - bi:.1f}")
        s.dim((-to, ZL - t.RG_H), (-ti, ZL - t.RG_H), (0, -2.2), f"등성이 {to - ti:.1f}", out=True)
        s.dim((-half, ZL), (-half, ZL - t.RG_H), (-1.3, 0), f"높이 {t.RG_H:.0f}")
        s.dim((-half, ZL), (-half, ZL - t.RG_DEPTH), (-3.0, 0), f"골 깊이 {t.RG_DEPTH:.1f}")
        s.text((-22.6, ZL + 1.6), "뚜껑 몸통", "lb", size=1.0)
        s.text((-22.6, ZL - 2.6), "본체", "lb", size=1.0)
        s.text((-bi + 0.5, ZL - 0.9), f"입구 틈 {t.RG_MOUTH}", "dt", "start", 0.9)
        s.text((-bi + 0.2, ZL - 4.0), f"바닥 쪽 틈 {t.RG_CLR}", "dt", "start", 0.9)
        return s.data(win)
    s = Sheet("④ 가이드 단면 (서쪽 변 가운데, 뚜껑을 덮은 상태)", "위 = 뚜껑 몸통(돌기가 아래로), 아래 = 본체(구멍). 5배로 키운 그림입니다.", fs=0.62)
    win = (-half - 4.6, ZL - 7.4, -19.5, ZL + 4.6)
    org, nrm = (0, 0.0, 0), (0, 1, 0)
    s.faces(section(L[f"body_{v}"], org, nrm), pr, _col("body"), 0.6, clip=win)
    s.faces(section(L[f"lid_{v}"], org, nrm), pr, _col("lid"), 0.6, clip=win)
    x0 = -b.MAG_POS
    s.dim((x0 - t.LG_D / 2, ZL), (x0 + t.LG_D / 2, ZL), (0, 2.4), f"돌기 Ø{t.LG_D:.0f}")
    s.dim((-half, ZL), (-half, ZL - t.LG_H), (-1.3, 0), f"높이 {t.LG_H}")
    s.dim((-half, ZL), (-half, ZL - t.LG_HOLE_D), (-3.0, 0), f"구멍 깊이 {t.LG_HOLE_D:.0f}")
    s.dim((x0 - t.LG_HOLE / 2, ZL - t.LG_HOLE_D), (x0 + t.LG_HOLE / 2, ZL - t.LG_HOLE_D), (0, -1.6), f"구멍 Ø{t.LG_HOLE}")
    s.text((-22.6, ZL + 1.6), "뚜껑 몸통", "lb", size=1.0)
    s.text((-22.6, ZL - 2.6), "본체", "lb", size=1.0)
    return s.data(win)


def sheet_station():
    """⑤ 측정 자리 (위에서 봄): 컨베이어 · 덧판 · 지그 · 팩 · 스프링."""
    s = Sheet("⑤ 측정 자리 (위에서 봄): 컨베이어 가이드 · 덧판 · 지그 · 팩",
              "컨베이어 가이드 안쪽 105와 스토퍼 위치는 들은 값 · 사진 어림입니다. 스프링 간격 30은 실측입니다.", fs=4.4)
    ri, li, jg, half = t.RAIL_IN / 2, t.LINER_IN / 2, b.JIG / 2, b.BODY / 2
    x0, x1 = -104.0, 84.0
    for sy in (-1, 1):
        s.poly([(x0, sy * ri), (x1, sy * ri), (x1, sy * (ri + 12)), (x0, sy * (ri + 12))], "ol", "rgba(120,125,135,.35)")
        s.poly([(t.LINER_X0, sy * ri), (t.LINER_X0 + t.LINER_LEAD, sy * li), (t.LINER_X1, sy * li), (t.LINER_X1, sy * ri)], "ol", "rgba(92,168,133,.8)")
    s.poly([(-jg, -jg), (jg, -jg), (jg, jg), (-jg, jg)], "ol", "rgba(199,204,212,.5)")
    gi = (b.BODY + b.GUIDE_CLR) / 2 + b.GUIDE_WALL
    s.poly([(-gi, -gi), (gi, -gi), (gi, gi), (-gi, gi)], "ol", "rgba(237,158,64,.55)")
    s.poly([(-half, -half), (half, -half), (half, half), (-half, half)], "ol", "rgba(89,163,168,.6)")
    s.poly([(jg + 0.2, -8), (jg + 8.2, -8), (jg + 8.2, 8), (jg + 0.2, 8)], "ol", "rgba(60,62,68,.8)")
    for k, (px, py) in t.OLD_PROBES.items():
        s.circle((px, py), t.TOP_PROBE_D + 2 * t.PROBE_FUN["c3r"], "ol", fill="rgba(255,255,255,.5)")
        s.circle((px, py), 2 * t.OLD_SPRING_R[1], "ol", fill="rgba(219,194,92,.95)")
    s.dim((x0 + 10, -ri), (x0 + 10, ri), (-8, 0), f"가이드 안쪽 {t.RAIL_IN:.0f}")
    s.dim((-55.5, -li), (-55.5, li), (0, 0), f"덧판 안쪽 {t.LINER_IN:.1f}")
    s.dim((-jg, -jg), (jg, -jg), (0, -24), f"지그 {b.JIG:.0f}")
    s.dim((-half, -half), (half, -half), (0, 11), f"팩 {b.BODY:.0f}")
    s.dim((h, t.SPRING_PITCH / 2), (h, -t.SPRING_PITCH / 2), (57, 0), f"스프링 간격 {t.SPRING_PITCH:.0f}")
    s.dim((h, jg), (jg, jg), (0, 34), f"스토퍼까지 {jg - h:.0f}")
    s.dim((t.LINER_X0, ri), (t.LINER_X1, ri), (0, 20), f"덧판 길이 {t.LINER_X1 - t.LINER_X0:.0f}")
    s.text((t.LINER_X0 + 30, li - 6.5), f"덧판 두께 {t.LINER_T:.1f}", "dt", "start", 0.85)
    s.text((x0 + 3, 12), "흐름 →", "lb", "start", 1.0)
    s.text((jg + 4.2, -14.5), "스토퍼", "lb", "middle", 0.9)
    s.text((-18, -3), "팩", "lb", size=1.0)
    s.text((0, gi - 4.6), "받침틀", "lb", size=0.8)
    s.text((0, jg - 4.4), "지그 (알루미늄 판)", "lb", size=0.8)
    return s.data()


def build(L):
    """{안: [도면…]}"""
    out = {}
    for v in ("c3r", "c3"):
        out[v] = [sheet_section(L, v), sheet_body(L, v), sheet_top(L, v), sheet_guide(L, v), sheet_station()]
    return out
