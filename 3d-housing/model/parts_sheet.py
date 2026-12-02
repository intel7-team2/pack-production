"""부품 한눈에 보기 그림 → out/parts/부품_한눈에.png (분해 조립 + 부품별 3D)"""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import cadquery as cq
import battery_pack as b
import parts as P

plt.rcParams["font.family"] = "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False


def tris(shape, tol=0.2):
    verts, faces = [], []
    for s in (shape.vals() if hasattr(shape, "vals") else [shape]):
        v, f = s.tessellate(tol, 0.5)
        base = len(verts)
        verts += [(p.x, p.y, p.z) for p in v]
        faces += [(i + base, j + base, k + base) for i, j, k in f]
    return [[verts[i], verts[j], verts[k]] for i, j, k in faces], verts


def draw(ax, items, title, elev=24, azim=-58):
    allv = []
    for shape, color, alpha in items:
        t, v = tris(shape)
        allv += v
        ax.add_collection3d(Poly3DCollection(t, facecolors=color, edgecolors=color, linewidths=0, alpha=alpha, shade=True,
                                             lightsource=matplotlib.colors.LightSource(azdeg=315, altdeg=45)))
    xs, ys, zs = zip(*allv)
    c = [(max(a) + min(a)) / 2 for a in (xs, ys, zs)]
    r = max(max(a) - min(a) for a in (xs, ys, zs)) / 2
    ax.set_xlim(c[0] - r, c[0] + r); ax.set_ylim(c[1] - r, c[1] + r); ax.set_zlim(c[2] - r, c[2] + r)
    ax.set_box_aspect((1, 1, 1)); ax.view_init(elev, azim); ax.set_axis_off()
    ax.set_title(title, fontsize=10)


def moved(shape, x=0, y=0, z=0, rx=0, rz=0):
    s = shape
    if rx:
        s = s.rotate((0, 0, 0), (1, 0, 0), rx)
    if rz:
        s = s.rotate((0, 0, 0), (0, 0, 1), rz)
    return s.translate((x, y, z))


NI, GOLD, ST = "#c8c8c4", "#d9ad33", "#5a5c60"
fig = plt.figure(figsize=(18, 10))
gs = fig.add_gridspec(2, 6, width_ratios=[2.2, 1, 1, 1, 1, 1])

# 분해 조립
ax = fig.add_subplot(gs[:, 0], projection="3d")
GAP = 28
plate, body, lid = b.make_plate(), b.make_body(), b.make_lid()
w5201, s5223, mag, scr, cell, pad = (P.keystone_5201(b.SPRING_WORK), P.keystone_5223(), P.magnet_8x3(),
                                     P.screw_m3x10(), P.cell_18650(), P.gold_pad())
items = [(plate, "#6f7a85", 1), (moved(body, z=b.PLATE_T + GAP), "#ddd5c6", 0.35),
         (moved(lid, z=b.PLATE_T + b.BODY_H + 3 * GAP), "#a9bccd", 0.55)]
for s, (x, y) in b.SLOTS.items():
    up = b.UP_PLUS[s]
    zc = b.PLATE_T + 2 + GAP * 1.6
    items.append((moved(cell, x, y, zc) if up else moved(cell, x, y, zc + b.CELL_L, rx=180),
                  "#d2463a" if up else "#2f66c9", 0.9))
    items.append((moved(w5201 if up else s5223, x, y, b.PLATE_T - b.SQ_DEPTH + GAP * 0.45, rz=P.TAB_DIR[s]), NI, 1))
for x, y in b.CORNERS:
    items.append((moved(mag, x, y, b.PLATE_T + b.BODY_H + GAP * 1.6), NI, 1))
draw(ax, items, f"분해 조립도 ({b.VERSION})", elev=16, azim=-60)

cards = [
    (lid.rotate((0, 0, 0), (1, 0, 0), 180), "#a9bccd", "01 뚜껑 (밑면)"), (lid, "#a9bccd", "01 뚜껑 (윗면)"),
    (body, "#ddd5c6", "02 본체"), (plate, "#6f7a85", "03 하단 판"),
    (P.keystone_5201(10.5), NI, "11 Keystone 5201\n(스프링 자유 10.5)"), (s5223, NI, "12 Keystone 5223\n(버튼)"),
    (mag, NI, "13 사라홀 자석 Ø8×3"), (scr.rotate((0, 0, 0), (1, 0, 0), 180), ST, "14 M3×10 접시머리"),
    (cell, "#d2463a", "15 18650 셀"), (pad, GOLD, "16 금도금 패드 Ø5"),
]
for i, (shape, col, title) in enumerate(cards):
    ax = fig.add_subplot(gs[i // 5, 1 + i % 5], projection="3d")
    draw(ax, [(shape, col, 1)], title, elev=28 if i not in (8,) else 15)

fig.suptitle("배터리 카트리지 4S 하우징 — 부품별 모델 (out/parts)", fontsize=14, weight="bold")
fig.tight_layout()
out = P.OUT / "부품_한눈에.png"
fig.savefig(out, dpi=100)
print(out)
