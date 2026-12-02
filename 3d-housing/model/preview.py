"""모델 확인용 단면 그림 → out/preview.png"""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import cadquery as cq
import battery_pack as b

plt.rcParams["font.family"] = "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False


def draw_section(ax, solid, plane, offset, xy, title, color):
    """solid 을 plane 단면으로 잘라 외곽선을 그린다."""
    slab = cq.Workplane(plane, origin=offset).rect(400, 400).extrude(0.01)
    sec = solid.intersect(slab).faces(f"<{'Z' if plane == 'XY' else 'Y'}")
    for f in sec.vals():
        for w in f.Wires():
            pts = w.positions([i / 300 for i in range(301)])
            xs = [getattr(p, xy[0]) for p in pts]
            ys = [getattr(p, xy[1]) for p in pts]
            ax.fill(xs, ys, color=color, alpha=0.35) if w.isSame(f.outerWire()) else ax.fill(xs, ys, color="white")
            ax.plot(xs, ys, color="k", lw=0.8)
    ax.set_title(title, fontsize=10)
    ax.set_aspect("equal")
    ax.grid(alpha=0.2)


def label_slots(ax):
    for k, (x, y) in b.SLOTS.items():
        ax.text(x, y, k, ha="center", va="center", fontsize=12, weight="bold", color="#b2382f" if b.UP_PLUS[k] else "#1f5f8b")


plate, body, lid = b.make_plate(), b.make_body(), b.make_lid()
fig, axs = plt.subplots(1, 3, figsize=(15, 5.6))

z = b.PLATE_T - 0.5
draw_section(axs[0], plate, "XY", (0, 0, z), ("x", "y"),
             f"③ 하단 판 윗면 (z={z}) — 위에서 봄\n사각 {b.SQ} mm × 4 · 통로 {b.CH_W} mm", "#6f7a85")
label_slots(axs[0])

z = b.LID_CAP + 0.5
draw_section(axs[1], lid, "XY", (0, 0, z), ("x", "y"),
             f"① 뚜껑 천장 (밑에서 {z:.1f} mm) — 위에서 투시\n셀 홈 천장 위 사각 홈 · 통로", "#7f9bb3")
label_slots(axs[1])

asm = plate.union(body.translate((0, 0, b.PLATE_T))).union(lid.translate((0, 0, b.PLATE_T + b.BODY_H)))
y = b.SLOTS["A"][1]
draw_section(axs[2], asm, "XZ", (0, y, 0), ("x", "z"),
             f"세로 단면 (A–B 줄, y={y})\n전체 {b.PLATE_T + b.BODY_H + b.LID_H:.1f} mm, 셀 칸 {b.CELL_SPAN:.1f} mm", "#d8d2c4")
for k in "AB":
    x = b.SLOTS[k][0]
    spring_bot = b.UP_PLUS[k]
    z0 = b.FACE_BOT + (b.SPRING_WORK if spring_bot else b.BUTTON_H - b.CT_T)
    axs[2].add_patch(plt.Rectangle((x - b.CELL_D / 2, z0), b.CELL_D, b.CELL_L,
                                   color="#d2463a" if b.UP_PLUS[k] else "#2f66c9", alpha=0.25))
    axs[2].text(x, z0 + b.CELL_L / 2, f"{k}\n{'+ 위' if b.UP_PLUS[k] else '- 위'}", ha="center", fontsize=10)
    for fz, top in ((b.FACE_BOT, False), (b.FACE_TOP, True)):
        axs[2].plot([x - b.CT_W / 2, x + b.CT_W / 2], [fz, fz], color="#c9a227", lw=2.5)
axs[2].set_ylim(-3, b.PLATE_T + b.BODY_H + b.LID_H + 3)

out = Path(__file__).with_name("out") / "preview.png"
fig.tight_layout()
fig.savefig(out, dpi=110)
print(out)

