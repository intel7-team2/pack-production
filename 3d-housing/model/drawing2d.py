"""부품별 2D 치수 도면 (현재 battery_pack.py 기준)
출력: out/2D도면/
  배터리팩_2D도면.pdf   : 1 하단 판 · 2 본체 · 3 뚜껑 · 4 조립 (A3 가로)
  각 시트 PNG
  DXF (CAD 용 외곽선): 판·본체·뚜껑 평면, 단면
실행: py -3.12 drawing2d.py
"""
from pathlib import Path
import datetime
import math
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import cadquery as cq
import battery_pack as b

plt.rcParams["font.family"] = "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False
OUT = Path(__file__).with_name("out") / "2D도면"
OUT.mkdir(parents=True, exist_ok=True)
DIM = "#1f3b57"
FS = 8
TODAY = datetime.date.today().isoformat()


# ───────────────────────── 형상 → 선 ─────────────────────────
def slab(kind, v):
    if kind == "z":
        return cq.Workplane("XY").workplane(offset=v).rect(400, 400).extrude(0.01), "<Z", ("x", "y")
    return cq.Workplane("XZ", origin=(0, v, 0)).rect(400, 400).extrude(0.01), "<Y", ("x", "z")


def draw_cut(ax, solid, kind, v, hatch=False, color="#e9edf1", flip_x=False):
    s, sel, (a, c) = slab(kind, v)
    sgn = -1 if flip_x else 1
    for f in solid.intersect(s).faces(sel).vals():
        outer = f.outerWire()
        for w in f.Wires():
            pts = w.positions([i / 500 for i in range(501)])
            xs = [sgn * getattr(p, a) for p in pts]
            ys = [getattr(p, c) for p in pts]
            if w.isSame(outer):
                if hatch:
                    ax.fill(xs, ys, facecolor="#f4f4f4", edgecolor="#8a8a8a", hatch="////", lw=0)
                else:
                    ax.fill(xs, ys, color=color)
            else:
                ax.fill(xs, ys, color="white")
            ax.plot(xs, ys, color="k", lw=0.9)


def export_dxf(solid, kind, v, name):
    s, sel, _ = slab(kind, v)
    faces = solid.intersect(s).faces(sel)
    if kind == "y":   # XZ 단면을 XY 로 눕혀 저장
        faces = cq.Workplane("XY").add([f.rotate((0, 0, 0), (1, 0, 0), 90) for f in faces.vals()])
    try:
        cq.exporters.export(faces, str(OUT / f"{name}.dxf"))
    except Exception:                       # 챔퍼 원뿔 단면 등 변환 실패 → 호(arc) 근사로 저장
        cq.exporters.export(faces, str(OUT / f"{name}.dxf"), opt={"approx": "arc", "tolerance": 0.01})


# ───────────────────────── 치수 ─────────────────────────
def hdim(ax, x1, x2, y_feat, y_dim, text, fs=FS):
    for x in (x1, x2):
        ax.plot([x, x], [y_feat, y_dim + (0.8 if y_dim > y_feat else -0.8)], color=DIM, lw=0.5)
    ax.annotate("", (x1, y_dim), (x2, y_dim), arrowprops=dict(arrowstyle="<|-|>", lw=0.7, color=DIM,
                                                             mutation_scale=7, shrinkA=0, shrinkB=0))
    ax.text((x1 + x2) / 2, y_dim + 0.5, text, ha="center", va="bottom", fontsize=fs, color=DIM,
            bbox=dict(fc="white", ec="none", pad=0.4))


def vdim(ax, y1, y2, x_feat, x_dim, text, fs=FS, side="right"):
    for y in (y1, y2):
        ax.plot([x_feat, x_dim + (0.8 if x_dim > x_feat else -0.8)], [y, y], color=DIM, lw=0.5)
    ax.annotate("", (x_dim, y1), (x_dim, y2), arrowprops=dict(arrowstyle="<|-|>", lw=0.7, color=DIM,
                                                             mutation_scale=7, shrinkA=0, shrinkB=0))
    ha = "left" if side == "right" else "right"
    ax.text(x_dim + (0.6 if side == "right" else -0.6), (y1 + y2) / 2, text, ha=ha, va="center",
            fontsize=fs, color=DIM, bbox=dict(fc="white", ec="none", pad=0.4))


def leader(ax, x, y, tx, ty, text, fs=FS):
    ax.annotate(text, (x, y), (tx, ty), fontsize=fs, color=DIM, ha="left" if tx >= x else "right", va="center",
                arrowprops=dict(arrowstyle="-|>", lw=0.6, color=DIM, mutation_scale=7),
                bbox=dict(fc="white", ec="none", pad=0.3))


def centerlines(ax, pts, r=12):
    for x, y in pts:
        ax.plot([x - r, x + r], [y, y], color="#b0413e", lw=0.4, ls=(0, (8, 2, 1, 2)))
        ax.plot([x, x], [y - r, y + r], color="#b0413e", lw=0.4, ls=(0, (8, 2, 1, 2)))


PLAN_DEPTH = b.HOLE_CHAMFER + 0.5      # 평면도 자르는 깊이: 셀 구멍 입구 모따기보다 깊게 (구멍이 실제 지름으로 보이게)


def chamfer_edges(ax, pts):
    """셀 구멍 입구 모따기 바깥선 (Ø HOLE_D + 2C) 을 가는 선으로."""
    for x, y in pts:
        ax.add_patch(plt.Circle((x, y), b.HOLE_D / 2 + b.HOLE_CHAMFER, fill=False, lw=0.5, color="#555"))


def cut_mark(ax, y, x0, x1, label):
    ax.plot([x0, x0 + 3], [y, y], color="k", lw=1.6); ax.plot([x1 - 3, x1], [y, y], color="k", lw=1.6)
    ax.plot([x0 + 3, x1 - 3], [y, y], color="k", lw=0.4, ls=(0, (8, 2, 1, 2)))
    ax.text(x0 - 1, y, label, ha="right", va="center", fontsize=9, weight="bold")
    ax.text(x1 + 1, y, label, ha="left", va="center", fontsize=9, weight="bold")


def view(ax, title, xlim, ylim):
    ax.set_title(title, fontsize=10, weight="bold", loc="left")
    ax.set_xlim(*xlim); ax.set_ylim(*ylim)
    ax.set_aspect("equal"); ax.axis("off")


# ───────────────────────── 시트 틀 ─────────────────────────
def sheet(no, name, part, notes):
    fig = plt.figure(figsize=(16.54, 11.69))                       # A3 가로
    fig.add_artist(plt.Rectangle((0.01, 0.01), 0.98, 0.98, fill=False, lw=1.5, transform=fig.transFigure))
    tb = fig.add_axes([0.70, 0.015, 0.285, 0.115]); tb.axis("off")
    tb.add_patch(plt.Rectangle((0, 0), 1, 1, fill=False, lw=1.2))
    rows = [("도면명", f"배터리 카트리지 4S 하우징 — {name}"), ("부품", part),
            ("재질 / 출력", "PLA / 신도리코 3DWOX DP200 (노즐 0.4)"),
            ("단위 · 척도", "mm · 임의 척도 (치수 기준, 1:1 아님)"),
            ("버전 · 일자", f"{b.VERSION} · {TODAY}   시트 {no}/4")]
    for i, (k, v) in enumerate(rows):
        y = 1 - (i + 0.5) / len(rows)
        tb.plot([0, 1], [1 - (i + 1) / len(rows)] * 2, color="k", lw=0.5)
        tb.text(0.02, y, k, va="center", fontsize=8, color="#555")
        tb.text(0.25, y, v, va="center", fontsize=8.5, weight="bold" if i == 0 else None)
    tb.plot([0.23, 0.23], [0, 1], color="k", lw=0.5)
    nt = fig.add_axes([0.70, 0.14, 0.285, 0.30]); nt.axis("off")
    nt.text(0, 1, "\n".join(notes), va="top", fontsize=8.5, linespacing=1.6)
    return fig


# ───────────────────────── 1. 하단 판 ─────────────────────────
def sheet_plate(pdf):
    p = b.make_plate()
    T, O, h, SQ, CH = b.PLATE_T, b.OUTER, b.h, b.SQ, b.CH_W
    notes = ["주기",
             f"1. 접점 홈 □{SQ} 깊이 {b.SQ_DEPTH} ×4 : Keystone 5201/5223 판 {b.CT_W}×{b.CT_H}×{b.CT_T}",
             f"   A·C 자리 5201(스프링), B·D 자리 5223(버튼)",
             f"2. 통로 폭 {CH} 깊이 {b.CH_DEPTH} : 납땜 탭(폭 {b.TAB_W}) · 점퍼선",
             f"   점퍼 사용: A–B, D–C (B–C, A–D 통로는 비워 둠)",
             f"3. 4-Ø{b.SCREW_CLEAR} 관통, 밑면 접시 Ø{b.SCREW_HEAD}×90° : M3 접시머리 → 본체",
             f"4. 외곽 모서리 R{b.EDGE_R} (방향 키 없음)",
             "5. 출력 자세: 밑면이 베드, 서포트 없음"]
    fig = sheet(1, "③ 하단 판", f"하단 판 (plate) {O}×{O}×{T}", notes)
    gs = fig.add_gridspec(2, 2, left=0.03, right=0.68, top=0.95, bottom=0.05, height_ratios=[1.55, 1], hspace=0.12)

    ax = fig.add_subplot(gs[0, 0])
    draw_cut(ax, p, "z", T - 0.3)
    centerlines(ax, b.SLOTS.values(), 8); centerlines(ax, [(0, 0)], 30)
    hdim(ax, -O / 2, O / 2, -O / 2, -O / 2 - 7, f"{O}")
    vdim(ax, -O / 2, O / 2, O / 2, O / 2 + 7, f"{O}")
    hdim(ax, -h, h, h + SQ / 2, O / 2 + 3, f"{b.PITCH}")
    vdim(ax, -h, h, -h - SQ / 2, -O / 2 - 3, f"{b.PITCH}", side="left")
    hdim(ax, -b.MAG_POS, b.MAG_POS, -b.MAG_POS, -O / 2 - 13, f"{2 * b.MAG_POS:.1f}")
    vdim(ax, -b.MAG_POS, b.MAG_POS, b.MAG_POS, O / 2 + 16, f"{2 * b.MAG_POS:.1f}")
    hdim(ax, h - SQ / 2, h + SQ / 2, -h - SQ / 2, -h - SQ / 2 - 2.5, f"□{SQ}", fs=7.5)
    xc = 0
    vdim(ax, -h - CH / 2, -h + CH / 2, xc + 2, xc + 4, f"{CH}", fs=7.5)
    leader(ax, b.MAG_POS, -b.MAG_POS, 31, -38, f"4-Ø{b.SCREW_CLEAR} 관통\n밑면 접시 Ø{b.SCREW_HEAD}×90°")
    leader(ax, -h - 4, h + 4, -33, 36, f"□{SQ} 깊이 {b.SQ_DEPTH} ×4")
    leader(ax, 0, h, 8, 36, f"통로 {CH} 깊이 {b.CH_DEPTH}")
    for k, (x, y) in b.SLOTS.items():
        ax.text(x + 3.2, y + 3.2, k, fontsize=9, weight="bold", color="#b2382f" if b.UP_PLUS[k] else "#1f5f8b")
    cut_mark(ax, h, -O / 2 - 2, O / 2 + 2, "A")
    cut_mark(ax, -b.MAG_POS, -O / 2 - 2, O / 2 + 2, "B")
    view(ax, "평면도 (윗면)", (-48, 48), (-46, 44))

    ax = fig.add_subplot(gs[1, 0])
    draw_cut(ax, p, "y", h, hatch=True)
    vdim(ax, 0, T, O / 2, O / 2 + 4, f"{T}")
    vdim(ax, T - b.SQ_DEPTH, T, -h + SQ / 2, -O / 2 - 4, f"{b.SQ_DEPTH}", side="left")
    vdim(ax, T - b.CH_DEPTH, T, 0, 6, f"{b.CH_DEPTH}")
    hdim(ax, -h - SQ / 2, -h + SQ / 2, T, T + 4, f"{SQ}")
    view(ax, "단면 A–A (A·B 셀 중심선)", (-36, 36), (-4, 12))

    ax = fig.add_subplot(gs[1, 1])
    draw_cut(ax, p, "y", -b.MAG_POS, hatch=True)
    x = b.MAG_POS
    hdim(ax, x - b.SCREW_HEAD / 2, x + b.SCREW_HEAD / 2, 0, -4, f"Ø{b.SCREW_HEAD}")
    hdim(ax, x - b.SCREW_CLEAR / 2, x + b.SCREW_CLEAR / 2, T, T + 3.5, f"Ø{b.SCREW_CLEAR}")
    ax.text(x - 5, 1.0, "90°", fontsize=7.5, color=DIM, ha="right")
    view(ax, "단면 B–B (나사 구멍)", (-36, 36), (-8, 12))

    ax = fig.add_subplot(gs[0, 1])
    draw_cut(ax, p, "z", 0.2)
    hdim(ax, -O / 2, O / 2, -O / 2, -O / 2 - 6, f"{O}")
    for x, y in b.CORNERS:
        ax.add_patch(plt.Circle((x, y), b.SCREW_HEAD / 2, fill=False, lw=0.6, ls="--"))
    view(ax, "저면도 (위에서 투시) · 접시 자리 Ø%.1f" % b.SCREW_HEAD, (-40, 40), (-40, 36))

    export_dxf(p, "z", T - 0.3, "판_평면_윗면")
    export_dxf(p, "y", h, "판_단면A-A")
    pdf.savefig(fig); fig.savefig(OUT / "1_하단판.png", dpi=110); plt.close(fig)


# ───────────────────────── 2. 본체 ─────────────────────────
def sheet_body(pdf):
    bd = b.make_body()
    H, O, h, Dh = b.BODY_H, b.OUTER, b.h, b.HOLE_D
    Dm, Hm = b.MAG_D + b.MAG_CLR, b.MAG_H + 0.1
    notes = ["주기",
             f"1. 셀 관통 구멍 4-Ø{Dh:.1f} = 18650 최대 Ø{b.CELL_D} + 끼움 여유 {b.FIT_CLR} + 출력 보정 {b.PRINT_COMP}",
             f"   (공칭 셀 Ø{b.CELL_D_NOM} 과 틈 {Dh - b.CELL_D_NOM:.1f}), 윗면 입구 모따기 C{b.HOLE_CHAMFER}, 셀 사이 벽 {b.WALL:.1f}",
             f"2. 윗면 자석 자리 4-Ø{Dm:.1f} 깊이 {Hm:.1f} : 사라홀 자석 Ø{b.MAG_D:.0f}×{b.MAG_H:.0f}",
             f"   그 아래 M3 밑구멍 Ø{b.SCREW_PILOT} 깊이 {b.SCREW_DEPTH} (M3 접시머리 ×10)",
             f"3. 밑면 M3 밑구멍 4-Ø{b.SCREW_PILOT} 깊이 {b.SCREW_DEPTH} : 하단 판 고정",
             f"4. 자석 둘레 벽: 외곽 쪽 {b.OUTER / 2 - b.MAG_POS - Dm / 2:.2f}, "
             f"셀 구멍 쪽 {math.hypot(b.MAG_POS - h, b.MAG_POS - h) - Dh / 2 - Dm / 2:.2f}",
             "5. 자석 극성: 뚜껑 자석과 붙는 방향 확인 후 고정",
             "6. 출력 자세: 밑면이 베드, 서포트 없음"]
    fig = sheet(2, "② 2×2 하우징 본체", f"본체 (body) {O}×{O}×{H:.2f}", notes)
    gs = fig.add_gridspec(2, 2, left=0.03, right=0.68, top=0.95, bottom=0.05, width_ratios=[1.1, 1], hspace=0.1)

    ax = fig.add_subplot(gs[0, 0])
    draw_cut(ax, bd, "z", H - PLAN_DEPTH)                          # 모따기 아래에서 잘라 실제 구멍 지름
    chamfer_edges(ax, b.SLOTS.values())
    centerlines(ax, b.SLOTS.values(), 12)
    hdim(ax, -O / 2, O / 2, -O / 2, -O / 2 - 7, f"{O}")
    vdim(ax, -O / 2, O / 2, O / 2, O / 2 + 7, f"{O}")
    hdim(ax, -h, h, h + Dh / 2, O / 2 + 3, f"{b.PITCH}")
    vdim(ax, -h, h, -h - Dh / 2, -O / 2 - 3, f"{b.PITCH}", side="left")
    hdim(ax, -b.MAG_POS, b.MAG_POS, -b.MAG_POS, -O / 2 - 13, f"{2 * b.MAG_POS:.1f}")
    vdim(ax, -b.MAG_POS, b.MAG_POS, b.MAG_POS, O / 2 + 16, f"{2 * b.MAG_POS:.1f}")
    leader(ax, h + Dh / 2 * 0.7, -h - Dh / 2 * 0.7, 33, -36,
           f"4-Ø{Dh:.1f} 관통\n입구 C{b.HOLE_CHAMFER} (가는 선 Ø{Dh + 2 * b.HOLE_CHAMFER:.1f})")
    leader(ax, -b.MAG_POS, b.MAG_POS, -8, 40, f"4-Ø{Dm:.1f} 깊이 {Hm:.1f} (자석)\nM3 밑구멍 Ø{b.SCREW_PILOT} 깊이 {b.SCREW_DEPTH}")
    for k, (x, y) in b.SLOTS.items():
        ax.text(x, y, k, ha="center", va="center", fontsize=11, weight="bold",
                color="#b2382f" if b.UP_PLUS[k] else "#1f5f8b")
    cut_mark(ax, h, -O / 2 - 2, O / 2 + 2, "A")
    cut_mark(ax, b.MAG_POS, -O / 2 - 2, O / 2 + 2, "B")
    view(ax, "평면도 (윗면)", (-48, 48), (-46, 46))

    ax = fig.add_subplot(gs[:, 1])
    draw_cut(ax, bd, "y", h, hatch=True)
    vdim(ax, 0, H, O / 2, O / 2 + 5, f"{H:.2f}")
    hdim(ax, -h - Dh / 2, -h + Dh / 2, H, H + 4, f"Ø{Dh:.1f}")
    leader(ax, h + Dh / 2 + 0.25, H - 0.25, O / 2 + 3, H + 5, f"입구 C{b.HOLE_CHAMFER}", fs=7.5)
    hdim(ax, -O / 2, O / 2, 0, -5, f"{O}")
    hdim(ax, h - Dh / 2 - b.WALL, h - Dh / 2, H * 0.5, H * 0.5 + 3, f"{b.WALL:.1f}", fs=7)
    view(ax, "단면 A–A (A·B 셀 중심선)", (-38, 40), (-9, H + 9))

    ax = fig.add_subplot(gs[1, 0])
    draw_cut(ax, bd, "y", b.MAG_POS, hatch=True)
    x = b.MAG_POS
    vdim(ax, 0, H, O / 2, O / 2 + 5, f"{H:.2f}")
    vdim(ax, H - Hm, H, x + Dm / 2, x + Dm / 2 + 2.2, f"{Hm:.1f}", fs=7)
    vdim(ax, H - Hm - b.SCREW_DEPTH + 0.1, H - Hm, x, x - Dm / 2 - 6, f"{b.SCREW_DEPTH}", fs=7, side="left")
    vdim(ax, 0, b.SCREW_DEPTH, x, x - Dm / 2 - 6, f"{b.SCREW_DEPTH}", fs=7, side="left")
    hdim(ax, x - Dm / 2, x + Dm / 2, H, H + 3.5, f"Ø{Dm:.1f}", fs=7)
    view(ax, "단면 B–B (자석·나사 구멍)", (-38, 40), (-6, H + 7))

    export_dxf(bd, "z", H - PLAN_DEPTH, "본체_평면_윗면")
    export_dxf(bd, "y", h, "본체_단면A-A")
    pdf.savefig(fig); fig.savefig(OUT / "2_본체.png", dpi=110); plt.close(fig)


# ───────────────────────── 3. 뚜껑 ─────────────────────────
def sheet_lid(pdf):
    ld = b.make_lid()
    H, O, h, C = b.LID_H, b.OUTER, b.h, b.LID_CAP
    Dm, Hm = b.MAG_D + b.MAG_CLR, b.MAG_H + 0.1
    top_d = b.POCKET_D + 2 * b.POCKET_CHAMFER
    notes = ["주기",
             f"1. 함몰 포켓 A+ / D- : Ø{b.POCKET_D} 깊이 {b.POCKET_DEPTH}, 입구 C{b.POCKET_CHAMFER}×45° (Ø{top_d:.1f})",
             f"   금도금 패드 Ø{b.PAD_D} 를 포켓 바닥에, 포고핀 간격 {b.PITCH} (A·D 셀 바로 위)",
             f"   배선 구멍 Ø{b.WIRE_HOLE_D} (패드 중심에서 {b.WIRE_HOLE_OFF} 옆) → 천장 접점 홈",
             f"2. 셀 캡 4-Ø{b.HOLE_D:.1f} 깊이 {C:.1f} (밑면에서), 입구 모따기 C{b.HOLE_CHAMFER}",
             f"3. 천장 접점 홈 □{b.SQ} 깊이 {b.SQ_DEPTH} + 통로 {b.CH_W} 깊이 {b.CH_DEPTH} (하단 판과 같은 패턴)",
             f"   A·C 자리 5223(버튼), B·D 자리 5201(스프링), 점퍼 B–C",
             f"4. 밑면 자석 자리 4-Ø{Dm:.1f} 깊이 {Hm:.1f} + M3 밑구멍 Ø{b.SCREW_PILOT} 깊이 {b.SCREW_DEPTH}",
             f"5. 포켓 바닥 ↔ 통로 천장 {b.LID_FLOOR:.1f}",
             "6. 출력 자세: 윗면(포켓)을 베드에 두고 뒤집어서, 서포트 없음"]
    fig = sheet(3, "① 뚜껑", f"뚜껑 (lid) {O}×{O}×{H}", notes)
    gs = fig.add_gridspec(2, 3, left=0.03, right=0.68, top=0.95, bottom=0.05, hspace=0.12, wspace=0.05,
                          height_ratios=[1, 1.05])

    ax = fig.add_subplot(gs[0, 0])
    draw_cut(ax, ld, "z", H - 0.2)
    centerlines(ax, b.POCKETS.values(), 6)
    hdim(ax, -O / 2, O / 2, -O / 2, -O / 2 - 6, f"{O}")
    vdim(ax, -O / 2, O / 2, O / 2, O / 2 + 6, f"{O}")
    vdim(ax, -h, h, -h - 4, -O / 2 - 3, f"{b.PITCH}", side="left")
    hdim(ax, -O / 2, -h, h, O / 2 + 3, f"{O / 2 - h:.1f}", fs=7)
    leader(ax, -h + top_d / 2 * 0.7, h + top_d / 2 * 0.7, 6, 20, f"Ø{b.POCKET_D} 깊이 {b.POCKET_DEPTH}\n입구 C{b.POCKET_CHAMFER} (Ø{top_d:.1f})")
    for k, (x, y) in b.POCKETS.items():
        ax.text(x + 5, y - 5, k, fontsize=10, weight="bold")
    view(ax, "평면도 (윗면)", (-44, 44), (-40, 38))

    ax = fig.add_subplot(gs[0, 1])
    draw_cut(ax, ld, "z", C + 0.5)
    hdim(ax, b.h - b.SQ / 2, b.h + b.SQ / 2, -b.h - b.SQ / 2, -b.h - b.SQ / 2 - 3, f"□{b.SQ}", fs=7.5)
    for k, (x, y) in b.SLOTS.items():
        ax.text(x, y, f"{k}\n{'5223' if b.UP_PLUS[k] else '5201'}", ha="center", va="center", fontsize=7.5)
    view(ax, f"천장 (밑에서 {C + 0.5:.1f}, 위에서 투시)", (-34, 34), (-34, 32))

    ax = fig.add_subplot(gs[0, 2])
    draw_cut(ax, ld, "z", PLAN_DEPTH)
    chamfer_edges(ax, b.SLOTS.values())
    hdim(ax, -b.MAG_POS, b.MAG_POS, -b.MAG_POS, -O / 2 - 5, f"{2 * b.MAG_POS:.1f}", fs=7.5)
    leader(ax, b.MAG_POS, b.MAG_POS, 18, 36, f"4-Ø{Dm:.1f} 깊이 {Hm:.1f}", fs=7.5)
    leader(ax, h, -h + 4, 18, -38, f"4-Ø{b.HOLE_D:.1f} 깊이 {C:.1f}\n입구 C{b.HOLE_CHAMFER} (Ø{b.HOLE_D + 2 * b.HOLE_CHAMFER:.1f})", fs=7.5)
    view(ax, "밑면 (위에서 투시)", (-36, 36), (-42, 40))

    ax = fig.add_subplot(gs[1, :2])
    draw_cut(ax, ld, "y", h, hatch=True)
    vdim(ax, 0, H, O / 2, O / 2 + 5, f"{H}")
    vdim(ax, 0, C, h + b.HOLE_D / 2, h + b.HOLE_D / 2 + 2.5, f"{C:.1f}", fs=7.5)
    vdim(ax, C, C + b.SQ_DEPTH, h + b.SQ / 2, h + b.SQ / 2 + 9, f"{b.SQ_DEPTH}", fs=7)
    vdim(ax, H - b.POCKET_DEPTH, H, -h - b.POCKET_D / 2, -O / 2 - 4, f"{b.POCKET_DEPTH}", side="left", fs=7.5)
    vdim(ax, C + b.CH_DEPTH, H - b.POCKET_DEPTH, -h - b.POCKET_D / 2, -O / 2 - 11, f"{b.LID_FLOOR:.1f}", side="left", fs=7)
    vdim(ax, C, C + b.CH_DEPTH, 0, -4, f"{b.CH_DEPTH}", side="left", fs=7)
    hdim(ax, -h - b.HOLE_D / 2, -h + b.HOLE_D / 2, 0, -4, f"Ø{b.HOLE_D:.1f}")
    leader(ax, h + b.HOLE_D / 2 + 0.25, 0.25, O / 2 + 3, -4, f"입구 C{b.HOLE_CHAMFER}", fs=7)
    hdim(ax, -h - top_d / 2, -h + top_d / 2, H, H + 3.5, f"Ø{top_d:.1f}", fs=7)
    view(ax, "단면 A–A (A·B 셀 중심선, 조립 방향)", (-48, 44), (-8, H + 7))

    ax = fig.add_subplot(gs[1, 2])
    draw_cut(ax, ld, "y", b.MAG_POS, hatch=True)
    x = b.MAG_POS
    vdim(ax, 0, Hm, x + Dm / 2, x + Dm / 2 + 2.5, f"{Hm:.1f}", fs=7)
    vdim(ax, Hm - 0.1, Hm + b.SCREW_DEPTH - 0.1, x, x - 9, f"{b.SCREW_DEPTH}", side="left", fs=7)
    hdim(ax, x - Dm / 2, x + Dm / 2, 0, -3.5, f"Ø{Dm:.1f}", fs=7)
    view(ax, "단면 B–B (자석)", (-6, 36), (-7, H + 4))

    export_dxf(ld, "z", H - 0.2, "뚜껑_평면_윗면")
    export_dxf(ld, "z", C + 0.5, "뚜껑_천장_패턴")
    export_dxf(ld, "y", h, "뚜껑_단면A-A")
    pdf.savefig(fig); fig.savefig(OUT / "3_뚜껑.png", dpi=110); plt.close(fig)


# ───────────────────────── 4. 조립 ─────────────────────────
def sheet_asm(pdf):
    plate, body, lid = b.make_plate(), b.make_body(), b.make_lid()
    zl = b.PLATE_T + b.BODY_H
    asm = plate.union(body.translate((0, 0, b.PLATE_T))).union(lid.translate((0, 0, zl)))
    H, O, h = zl + b.LID_H, b.OUTER, b.h
    notes = ["주기",
             f"1. 높이 기준: 스프링 5201 자유 {b.SPRING_FREE} → 작동 {b.SPRING_WORK}",
             f"   ({b.SPRING_FREE - b.SPRING_WORK:.1f} 눌림, {100 * (b.SPRING_FREE - b.SPRING_WORK) / b.SPRING_FREE:.0f}%), 18650 길이 {b.CELL_L}",
             f"2. 셀 칸(접점 면 사이) {b.CELL_SPAN:.2f} = 셀 {b.CELL_L} + 버튼 {b.BUTTON_H - b.CT_T:.2f} + 스프링 {b.SPRING_WORK}",
             "3. 셀 방향: A+ B- / D- C+ (위에서 볼 때 A B / D C)",
             "4. 직렬: 바닥 점퍼 A–B, D–C · 뚜껑 점퍼 B–C → 4S1P",
             "5. 측정: 뚜껑 포켓 A+ / D- (포고핀 간격 21)",
             "",
             "부품 목록 (팩 1개)",
             "· 하단 판 1, 본체 1, 뚜껑 1 (PLA)",
             "· Keystone 5201 ×4, 5223 ×4",
             f"· 사라홀 자석 Ø{b.MAG_D:.0f}×{b.MAG_H:.0f} ×8, M3 접시머리 ×10 ×12",
             "· 18650 ×4, 금도금 패드 Ø5 ×2",
             "",
             "★ 실물 확인: 셀 길이, 스프링 작동 길이, 자석 극성"]
    fig = sheet(4, "조립도", f"조립 {O}×{O}×{H:.2f}", notes)
    gs = fig.add_gridspec(1, 2, left=0.03, right=0.68, top=0.95, bottom=0.05, width_ratios=[1.25, 1])

    ax = fig.add_subplot(gs[0, 0])
    draw_cut(ax, asm, "y", h, hatch=True)
    for k in "AB":
        x = b.SLOTS[k][0]
        spring_bot = b.UP_PLUS[k]
        z0 = b.FACE_BOT + (b.SPRING_WORK if spring_bot else b.BUTTON_H - b.CT_T)
        ax.add_patch(plt.Rectangle((x - b.CELL_D / 2, z0), b.CELL_D, b.CELL_L, fc="#d2463a" if spring_bot else "#2f66c9",
                                   alpha=0.18, ec="k", lw=0.6))
        ax.text(x + 1.5, z0 + b.CELL_L * 0.3, f"{k}\n18650\n{'+ 위' if spring_bot else '- 위'}", ha="center", va="center", fontsize=9)
        for fz, up, spring in ((b.FACE_BOT, True, spring_bot), (b.FACE_TOP, False, not spring_bot)):
            s = 1 if up else -1
            ax.add_patch(plt.Rectangle((x - b.CT_W / 2, fz - (b.CT_T if up else 0)), b.CT_W, b.CT_T, color="#b8962e"))
            if spring:
                n = 5
                xs = [x + (3.5 if i % 2 else -3.5) * (1 - 0.4 * i / (2 * n)) for i in range(2 * n + 1)]
                ax.plot(xs, [fz + s * b.SPRING_WORK * i / (2 * n) for i in range(2 * n + 1)], color="#8a6d1f", lw=1)
            else:
                ax.add_patch(plt.Rectangle((x - 3, fz if up else fz - (b.BUTTON_H - b.CT_T)), 6, b.BUTTON_H - b.CT_T, color="#8a6d1f"))
    X0, X1 = -O / 2, O / 2
    vdim(ax, 0, H, X0, X0 - 14, f"{H:.2f}", side="left", fs=9)
    vdim(ax, 0, b.PLATE_T, X0, X0 - 6, f"{b.PLATE_T}", side="left")
    vdim(ax, b.PLATE_T, zl, X0, X0 - 6, f"{b.BODY_H:.2f}", side="left")
    vdim(ax, zl, H, X0, X0 - 6, f"{b.LID_H}", side="left")
    vdim(ax, b.FACE_BOT, b.FACE_TOP, X1, X1 + 12, f"{b.CELL_SPAN:.2f}\n셀 칸")
    vdim(ax, b.FACE_BOT, b.FACE_BOT + b.SPRING_WORK, X1, X1 + 4, f"{b.SPRING_WORK}", fs=7)
    zA = b.FACE_BOT + b.SPRING_WORK
    vdim(ax, zA, zA + b.CELL_L, -h - b.CELL_D / 2, -h - b.CELL_D / 2 + 2.2, f"셀 {b.CELL_L}", fs=7)
    hdim(ax, X0, X1, 0, -6, f"{O}")
    hdim(ax, -h, h, H, H + 4, f"{b.PITCH}")
    view(ax, "조립 단면 A–A (A·B 줄) · 스프링 작동 상태", (-56, 54), (-10, H + 9))

    ax = fig.add_subplot(gs[0, 1])
    draw_cut(ax, lid, "z", b.LID_H - 0.2)
    for k, (x, y) in b.SLOTS.items():
        ax.text(x, y, f"{k}\n{'+' if b.UP_PLUS[k] else '-'}", ha="center", va="center", fontsize=11, weight="bold",
                color="#b2382f" if b.UP_PLUS[k] else "#1f5f8b")
    hdim(ax, -O / 2, O / 2, -O / 2, -O / 2 - 6, f"{O}")
    vdim(ax, -O / 2, O / 2, O / 2, O / 2 + 6, f"{O}")
    view(ax, "평면도 (뚜껑 윗면) · 셀 극성", (-40, 42), (-40, 36))
    pdf.savefig(fig); fig.savefig(OUT / "4_조립.png", dpi=110); plt.close(fig)


if __name__ == "__main__":
    with PdfPages(OUT / "배터리팩_2D도면.pdf") as pdf:
        sheet_plate(pdf)
        sheet_body(pdf)
        sheet_lid(pdf)
        sheet_asm(pdf)
    for f in sorted(OUT.iterdir()):
        print(f"{f.name:30s} {f.stat().st_size / 1024:7.1f} KB")

