# 긴 손가락(3안) ↔ 버전1: 팩을 잡는 길이 · 넓이 · 벌렸을 때 틈 비교 그림 (2026-12-14)
#   python -X utf8 render_grip_len_cmp_1214.py <출력 png>
# 모든 치수는 모델(grip_v1 · grip_up · grip_v4)에서 바로 읽음. 같은 좌표: 팩 옆면 x = −33, 팩 바닥 z = 0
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
import grip_v1 as v1
import grip_v4 as g4

OUT = sys.argv[1]
plt.rcParams["font.family"] = "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False
NAVY, YEL = "#1f2a44", "#f2c230"
C_FIN, C_PLATE, C_PAD, C_STRIP, C_JAW = "#f08c2e", "#e9edf2", "#7a5230", "#2f6f4f", "#9aa1ab"
C_BODY, C_LID, C_V1 = "#3b4049", "#c9ced6", "#2f5fa7"

PACK, JOINT, TOP = 33.0, v1.JOINT, v1.PACK_TOP          # 33 · 62.31 · 86.81
OPEN_OUT, PLATE_REAL = 105.3, 3.2                       # 사진: 벌림 105.3, 흰 판 실제 두께 3.2


def bbz(w):
    b = w.val().BoundingBox()
    return b.xmin, b.xmax, b.ymin, b.ymax, b.zmin, b.zmax


def section_xz(wp, y=0.0):
    """y 평면에서 자른 외곽 (x, z) 다각형들."""
    slab = cq.Solid.makeBox(400, 0.02, 400, pnt=cq.Vector(-200, y - 0.01, -200))
    thin = wp.val().intersect(slab)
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


def fill(ax, wp, color, ec="#333", lw=0.8, z=2, alpha=1.0, hatch=None):
    for P in section_xz(wp):
        ax.add_patch(Polygon(P, closed=True, fc=color, ec=ec, lw=lw, zorder=z, alpha=alpha, hatch=hatch))


def vdim(ax, x, z0, z1, text, color=NAVY, side=1, fs=12, bold=True):
    ax.add_patch(FancyArrowPatch((x, z0), (x, z1), arrowstyle="<|-|>", mutation_scale=10, color=color, lw=1.4, zorder=9))
    ax.text(x + side * 0.8, (z0 + z1) / 2, text, ha="left" if side > 0 else "right", va="center", fontsize=fs,
            color=color, weight="bold" if bold else "normal", zorder=10,
            bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.85))


def hdim(ax, z, x0, x1, text, color=NAVY, dz=1.2, fs=12):
    ax.add_patch(FancyArrowPatch((x0, z), (x1, z), arrowstyle="<|-|>", mutation_scale=10, color=color, lw=1.4, zorder=9))
    ax.text((x0 + x1) / 2, z + dz, text, ha="center", va="bottom", fontsize=fs, color=color, weight="bold", zorder=10,
            bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.85))


# ── 치수 (모델에서) ──
V = dict(f=bbz(v1.finger_left()), p=bbz(v1.pad_left()))
L = dict(f=bbz(u.f3(True)), p=bbz(u.pad3(True)))
v_bot, l_bot = V["p"][4], L["p"][4]                                  # 잡는 면 아래 끝
v_h, l_h = min(V["p"][5], TOP) - v_bot, min(L["p"][5], TOP) - l_bot  # 팩에 닿는 높이
v_w, l_w = V["p"][3] - V["p"][2], L["p"][3] - L["p"][2]              # 잡는 면 폭
v_body, l_body = JOINT - v_bot, JOINT - l_bot                        # 본체(이음 아래)를 잡는 길이
v_hang, l_hang = v1.PLATE_BOT - V["f"][4], u.PB - L["f"][4]          # 판 아래로 내려온 길이
shelf_gap = u.SHELF_Z0 - TOP
v_thk = v1.FT + v1.PAD_T                                             # 흰 판 → 잡는 면 (패드 포함)
l_thk = -g4.plate_real().val().BoundingBox().xmax - PACK             # 38.3 − 33 = 5.3
v_open = (OPEN_OUT - 2 * (PLATE_REAL + v_thk) - 2 * PACK) / 2
l_open = (OPEN_OUT - 2 * (PLATE_REAL + l_thk) - 2 * PACK) / 2
print(f"잡는 높이 {v_h:.2f} → {l_h:.2f} | 폭 {v_w:.1f} → {l_w:.1f} | 본체 {v_body:.2f} → {l_body:.2f} | "
      f"판 아래 {v_hang:.1f} → {l_hang:.1f} | 선반 틈 {shelf_gap:.2f} | 두께 {v_thk:.1f} → {l_thk:.1f} | 벌림 틈 {v_open:.2f} → {l_open:.2f}")

fig = plt.figure(figsize=(16, 9.6), dpi=130)
fig.patch.set_facecolor("white")
fig.patches.append(Rectangle((0, 0.9), 1, 0.1, transform=fig.transFigure, fc=NAVY, ec="none"))
fig.text(0.02, 0.945, "긴 손가락(최신 3안) ↔ 버전1 — 팩을 잡는 길이 비교", fontsize=23, weight="bold", color="white", va="center")
fig.text(0.02, 0.912, f"잡는 면이 {l_bot - v_bot:+.1f} → 아래로 {v_bot - l_bot:.1f} mm 더 내려가고, 옆으로 {l_w - v_w:.0f} mm 더 넓습니다.  "
         f"뚜껑을 잡는 길이는 같고, 늘어난 만큼 본체를 더 잡습니다.".replace(f"{l_bot - v_bot:+.1f} → ", ""),
         fontsize=13, color=YEL, va="center")


def side_panel(ax, title, which):
    ax.set_xlim(-52, -14); ax.set_ylim(44, 104); ax.set_aspect("equal"); ax.set_axis_off()
    ax.add_patch(Rectangle((-PACK, 0), 40, JOINT, fc=C_BODY, ec="#222", lw=0.8, zorder=1))
    ax.add_patch(Rectangle((-PACK, JOINT), 40, TOP - JOINT, fc=C_LID, ec="#222", lw=0.8, zorder=1))
    ax.text(-15, 47, "본체", color="white", fontsize=12, ha="right", zorder=3)
    ax.text(-15, 83, "뚜껑", color="#333", fontsize=12, ha="right", zorder=3)
    if which == "v1":
        fill(ax, v1.jaw_left(), C_JAW, hatch="///", alpha=0.6, z=1.5)
        fill(ax, v1.plate_left(), C_PLATE, z=2)
        fill(ax, v1.finger_left(), C_FIN, z=3)
        fill(ax, v1.pad_left(), C_PAD, z=4)
        bot, h, body = v_bot, v_h, v_body
    else:
        fill(ax, u.jaw_block(), C_JAW, hatch="///", alpha=0.6, z=1.5)
        fill(ax, g4.plate_real(), C_PLATE, z=2)
        fill(ax, u.f3(True), C_FIN, z=3)
        fill(ax, u.pad3(True), C_PAD, z=4)
        fill(ax, u.strip3(), C_STRIP, z=4)
        bot, h, body = l_bot, l_h, l_body
        ax.annotate(f"선반: 뚜껑 위 {shelf_gap:.1f} 띄움\n더 내려가면 여기서 멈춤", xy=(-26, u.SHELF_Z0), xytext=(-31.5, 98.5),
                    fontsize=10.5, color=NAVY, arrowprops=dict(arrowstyle="->", color=NAVY), zorder=10,
                    bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="none", alpha=0.95))
    ax.plot([-52, -14], [v_bot, v_bot], ls=(0, (5, 3)), color=C_V1, lw=1.2, zorder=6)
    if which == "v1":
        ax.text(-51.5, v_bot - 0.6, "버전1 아래 끝", color=C_V1, fontsize=10, va="top", zorder=10)
    else:
        ax.add_patch(Rectangle((-PACK - 1, bot), 1, v_bot - bot, fc=YEL, ec="none", zorder=7))
        ax.annotate(f"{v_bot - bot:.1f} mm 더 아래", xy=(-PACK - 1, (bot + v_bot) / 2), xytext=(-51.5, bot - 4.5),
                    fontsize=12, weight="bold", color=NAVY, arrowprops=dict(arrowstyle="->", color=NAVY), zorder=10,
                    bbox=dict(boxstyle="round,pad=0.25", fc=YEL, ec="none"))
    ax.plot([-52, -14], [JOINT, JOINT], ls=":", color="#555", lw=0.9, zorder=6)
    ax.text(-14.5, JOINT + 0.5, "이음", fontsize=9.5, color="#555", ha="right", va="bottom", zorder=10)
    vdim(ax, -30.5, bot, TOP, f"팩에 닿는 높이 {h:.1f}", fs=12.5)
    vdim(ax, -26.2, bot, JOINT, f"본체 {body:.1f}", color="#b04a0a", fs=12)
    ax.set_title(title, fontsize=15, weight="bold", color=NAVY, loc="left", pad=6)


ax1 = fig.add_axes([0.01, 0.10, 0.25, 0.75]); side_panel(ax1, "버전1 (옆에서 자른 모습)", "v1")
ax2 = fig.add_axes([0.255, 0.10, 0.25, 0.75]); side_panel(ax2, "긴 손가락 3안", "3L")

# ── 팩 쪽에서 본 잡는 면 (겹쳐 그림) ──
ax3 = fig.add_axes([0.52, 0.10, 0.25, 0.75])
ax3.set_xlim(-36, 36); ax3.set_ylim(44, 104); ax3.set_aspect("equal"); ax3.set_axis_off()
ax3.add_patch(Rectangle((-PACK, 0), 2 * PACK, JOINT, fc=C_BODY, ec="#222", lw=0.8))
ax3.add_patch(Rectangle((-PACK, JOINT), 2 * PACK, TOP - JOINT, fc=C_LID, ec="#222", lw=0.8))
ax3.add_patch(Rectangle((L["p"][2], l_bot), l_w, l_h, fc=YEL, ec="#8a6d00", lw=1.2, alpha=0.9, zorder=3))
ax3.add_patch(Rectangle((V["p"][2], v_bot), v_w, v_h, fc="none", ec=C_V1, lw=2.2, ls=(0, (5, 3)), zorder=4))
hdim(ax3, TOP + 4.5, V["p"][2], V["p"][3], f"버전1 폭 {v_w:.0f}", color=C_V1)
hdim(ax3, TOP + 10.5, L["p"][2], L["p"][3], f"3안 폭 {l_w:.0f}")
ax3.text(0, 75, "노랑 = 3안이 닿는 면\n파란 점선 = 버전1이 닿는 면", fontsize=11, ha="center", va="center", color=NAVY, zorder=6,
         bbox=dict(boxstyle="round,pad=0.35", fc="white", ec="none", alpha=0.9))
ax3.set_title("팩 쪽에서 본 잡는 면", fontsize=15, weight="bold", color=NAVY, loc="left", pad=6)

# ── 벌렸을 때 팩까지 틈 (위에서) ──
ax4 = fig.add_axes([0.785, 0.10, 0.205, 0.75])
ax4.set_xlim(-2, 58); ax4.set_ylim(-4, 104); ax4.set_aspect("equal"); ax4.set_axis_off()
ax4.set_title("벌렸을 때 팩까지 틈 (위에서)", fontsize=15, weight="bold", color=NAVY, loc="left", pad=6)
for k, (name, thk, gap, y0, col) in enumerate([("버전1", v_thk, v_open, 60, C_V1), ("3안", l_thk, l_open, 10, NAVY)]):
    ax4.add_patch(Rectangle((0, y0), PACK, 30, fc=C_LID, ec="#222", lw=0.8))
    ax4.text(PACK / 2, y0 + 15, "팩 반쪽", ha="center", va="center", fontsize=10.5, color="#333")
    xf = PACK + gap
    ax4.add_patch(Rectangle((xf, y0 + 2), thk, 26, fc=C_FIN, ec="#333", lw=0.8))
    ax4.add_patch(Rectangle((xf + thk, y0), PLATE_REAL, 30, fc=C_PLATE, ec="#333", lw=0.8))
    ax4.add_patch(Rectangle((PACK, y0 + 13), gap, 4, fc=YEL, ec="none"))
    hdim(ax4, y0 - 1.5, PACK, xf, f"{gap:.1f}", color=col, dz=-5.2, fs=13)
    ax4.text(0, y0 + 32, f"{name}  두께 {thk:.1f}", fontsize=12, weight="bold", color=col, va="bottom")
ax4.text(0, -3.5, f"벌림 {OPEN_OUT} (사진) 기준 한쪽 틈.\n얇아진 만큼 내려갈 때 덜 부딪힘.", fontsize=10, color="#333", va="top")

# ── 아래 요약 ──
fig.text(0.02, 0.055, f"판 아래로 내려오는 길이  {v_hang:.0f} → {l_hang:.0f}     ·     팩에 닿는 높이  {v_h:.1f} → {l_h:.1f}     ·     "
         f"본체를 잡는 길이  {v_body:.1f} → {l_body:.1f}     ·     잡는 면 폭  {v_w:.0f} → {l_w:.0f}     ·     벌렸을 때 틈  {v_open:.1f} → {l_open:.1f}",
         fontsize=12.5, color=NAVY, weight="bold")
fig.text(0.02, 0.022, "같은 팩 · 같은 로봇 높이(흰 판 아래 끝 = 팩 바닥에서 70.31)에 놓고 모델 치수 그대로 그림.  조 모양은 사진 어림.  "
         "버전1 그림의 흰 판은 예전 어림(3.6), 틈 계산은 실측 3.2로 함.", fontsize=10, color="#555")
fig.savefig(OUT, facecolor="white")
print("저장", OUT)
