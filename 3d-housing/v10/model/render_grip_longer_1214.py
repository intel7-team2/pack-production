# 긴 손가락 3안을 아래로 늘린 목업 비교 그림 (2026-12-14)
#   python -X utf8 render_grip_longer_1214.py <출력 png>
# 같은 팩 · 같은 받침틀 · 같은 로봇 높이(판 아래 끝 70.31)에 판 아래 길이 20 / 30 / 40 / 57.3을 나란히, 모델 치수 그대로
import sys
import numpy as np
import cadquery as cq
from OCP.BRepTools import BRepTools_WireExplorer
from OCP.TopAbs import TopAbs_REVERSED
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle, FancyArrowPatch
import grip_up as u
import grip_v4 as g4
import jig_v7 as j
import grip_up_longer_1214 as gl

OUT = sys.argv[1]
plt.rcParams["font.family"] = "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False
NAVY, YEL = "#1f2a44", "#f2c230"
C_FIN, C_PLATE, C_PAD, C_STRIP, C_JAW, C_JIG = "#f08c2e", "#e9edf2", "#7a5230", "#2f6f4f", "#9aa1ab", "#8fb3d9"
C_BODY, C_LID, RED = "#3b4049", "#c9ced6", "#c0392b"
PACK, JOINT, TOP = 33.0, u.e.JOINT, u.PACK_TOP


def section_xz(shape, y=0.0):
    slab = cq.Solid.makeBox(400, 0.02, 400, pnt=cq.Vector(-200, y - 0.01, -200))
    thin = shape.intersect(slab)
    out = []
    for f in thin.Faces():
        if abs(f.normalAt().y) < 0.99 or f.Center().y > y:
            continue
        for w in [f.outerWire()] + f.innerWires():
            pts, ex = [], BRepTools_WireExplorer(w.wrapped)
            while ex.More():
                e = cq.Edge(ex.Current())
                n = 2 if e.geomType() == "LINE" else 12
                p = [e.positionAt(t) for t in np.linspace(0, 1, n)]
                if ex.Current().Orientation() == TopAbs_REVERSED:
                    p = p[::-1]
                pts += [(q.x, q.z) for q in p[:-1]]
                ex.Next()
            out.append(np.array(pts))
    return out


def fill(ax, shape, color, ec="#333", lw=0.7, z=2, alpha=1.0, hatch=None):
    for P in section_xz(shape):
        ax.add_patch(Polygon(P, closed=True, fc=color, ec=ec, lw=lw, zorder=z, alpha=alpha, hatch=hatch))


def vdim(ax, x, z0, z1, text, color=NAVY, fs=11.5):
    ax.add_patch(FancyArrowPatch((x, z0), (x, z1), arrowstyle="<|-|>", mutation_scale=9, color=color, lw=1.3, zorder=9))
    ax.text(x + 0.8, (z0 + z1) / 2, text, ha="left", va="center", fontsize=fs, color=color, weight="bold", zorder=10,
            bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.9))


JIG = [s for s in section_xz(j.make_guide_v7().val())]
JAW = u.jaw_block().val()
PLATE = g4.plate_real().val()
STRIP = u.strip3().val()

CASES = [(20.0, "지금 3안", "판 아래 20"), (30.0, "+10 늘림", "판 아래 30"), (40.0, "+20 늘림", "판 아래 40"),
         (gl.HANG_MAX, "끝까지", f"판 아래 {gl.HANG_MAX:.0f}")]

fig = plt.figure(figsize=(17, 10.2), dpi=125)
fig.patch.set_facecolor("white")
fig.patches.append(Rectangle((0, 0.905), 1, 0.095, transform=fig.transFigure, fc=NAVY, ec="none"))
fig.text(0.015, 0.955, "긴 손가락 3안 — 아래로 더 늘리면 (목업)", fontsize=23, weight="bold", color="white", va="center")
fig.text(0.015, 0.92, "위 끝은 그대로(조 밑 틈 유지). 늘리는 건 판 아래 길이만, 나머지 · 로봇 높이는 지금과 같음.  "
         "같은 팩 · 같은 받침틀 위에 모델 치수 그대로.", fontsize=12.5, color=YEL, va="center")

W = 0.245
for i, (hang, name, sub) in enumerate(CASES):
    bot = u.PB - hang
    pad_bot = bot + u.CH
    contact = TOP - pad_bot
    body = JOINT - pad_bot
    floor_gap = bot - gl.JIG_TOP
    below_lid = JOINT - bot
    ax = fig.add_axes([0.005 + i * W, 0.17, W - 0.01, 0.69])
    ax.set_xlim(-56, -6); ax.set_ylim(-3, 106); ax.set_aspect("equal"); ax.set_axis_off()
    ax.add_patch(Rectangle((-56, -3), 50, 3, fc="#d9dde3", ec="none", zorder=0))
    ax.text(-55, -1.5, "팔레트", fontsize=9, color="#555", va="center", zorder=1)
    for P in JIG:
        ax.add_patch(Polygon(P, closed=True, fc=C_JIG, ec="#2f5f8f", lw=0.7, zorder=1))
    ax.add_patch(Rectangle((-PACK, 0), 40, JOINT, fc=C_BODY, ec="#222", lw=0.7, zorder=1))
    ax.add_patch(Rectangle((-PACK, JOINT), 40, TOP - JOINT, fc=C_LID, ec="#222", lw=0.7, zorder=1))
    ax.text(-7, 25, "본체", color="white", fontsize=11, ha="right", zorder=3)
    ax.text(-7, 80, "뚜껑", color="#333", fontsize=11, ha="right", zorder=3)
    fill(ax, JAW, C_JAW, hatch="///", alpha=0.6, z=1.5)
    fill(ax, PLATE, C_PLATE, z=2)
    fill(ax, gl.f_longer(hang).val(), C_FIN, z=3)
    fill(ax, gl.pad_longer(hang).val(), C_PAD, z=4)
    fill(ax, STRIP, C_STRIP, z=4)
    ax.plot([-56, -6], [JOINT, JOINT], ls=":", color="#555", lw=0.8, zorder=6)
    ax.plot([-56, -6], [gl.JIG_TOP + gl.FLOOR_MARGIN] * 2, ls=(0, (6, 3)), color=RED, lw=1.1, zorder=6)
    if i == 0:
        ax.text(-55.5, gl.JIG_TOP + gl.FLOOR_MARGIN + 0.8, "이 아래로는 안 됨\n(받침틀 위 5)", fontsize=9, color=RED, va="bottom", zorder=10)
        ax.text(-40, 3, "받침틀", fontsize=9.5, color="#2f5f8f", ha="right", va="center", zorder=10)
    vdim(ax, -30.2, pad_bot, TOP, f"잡는 높이 {contact:.1f}")
    vdim(ax, -21.5, pad_bot, JOINT, f"본체 {body:.1f}", color="#b04a0a")
    ax.set_title(f"{name}  ({sub})", fontsize=15, weight="bold", color=NAVY, loc="left", pad=4)
    y0 = 0.135
    fig.text(0.012 + i * W, y0, f"받침틀까지 남는 틈  {floor_gap:.0f}", fontsize=11.5, color=RED if floor_gap < 10 else "#222")
    fig.text(0.012 + i * W, y0 - 0.026, f"뚜껑만 집을 때 뚜껑 아래로  {below_lid:.0f}", fontsize=11.5, color="#222")
    fig.text(0.012 + i * W, y0 - 0.052, f"손가락 하나 부피  {gl.f_longer(hang).val().Volume() / 1000:.1f} cm³", fontsize=11.5, color="#222")

fig.text(0.012, 0.035, "길게 할수록: 본체를 더 넓게 잡음 · 대신 아래쪽을 누르는 힘이 판을 더 휘게 함(선반 + 고무 띠가 같이 있어야 효과) · "
         "뚜껑 매거진에서 뚜껑만 집을 때 그만큼 아래가 비어 있어야 함", fontsize=11.5, color=NAVY, weight="bold")
fig.text(0.012, 0.01, "위로는 조(폭 약 43)가 손가락 폭 전체 위를 덮어 더 못 올림.  받침틀 높이 8 · 팩 옆면은 바닥까지 평평(모델).  조 모양은 사진 어림.",
         fontsize=10, color="#555")
fig.savefig(OUT, facecolor="white")
print("저장", OUT)
