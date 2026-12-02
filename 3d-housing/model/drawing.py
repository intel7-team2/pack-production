"""치수 도면 PNG 생성
  out/배터리팩_도면.png     : 세로 단면 + 위에서 본 판·뚜껑 패턴, 주요 치수
  ../docs/자석_사라홀_8x3_도면.png : Ø8×3 사라홀 자석 (판매처 사양 + 추정값 표시)
"""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Polygon
import cadquery as cq
import battery_pack as b

plt.rcParams["font.family"] = "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False
HERE = Path(__file__).parent


def section(ax, solid, plane, offset, xy, face_sel, color):
    slab = cq.Workplane(plane, origin=offset).rect(400, 400).extrude(0.01)
    for f in solid.intersect(slab).faces(face_sel).vals():
        for w in f.Wires():
            pts = w.positions([i / 400 for i in range(401)])
            xs, ys = [getattr(p, xy[0]) for p in pts], [getattr(p, xy[1]) for p in pts]
            ax.fill(xs, ys, color=color if w.isSame(f.outerWire()) else "white", alpha=1 if not w.isSame(f.outerWire()) else 0.45)
            ax.plot(xs, ys, color="k", lw=0.7)


def dim(ax, p1, p2, text, off=0.0, vertical=False, fs=8.5, color="#1f3b57"):
    """p1~p2 치수선. vertical 이면 x=off 위치에 세로로."""
    if vertical:
        x = off
        ax.annotate("", (x, p1), (x, p2), arrowprops=dict(arrowstyle="<->", lw=0.8, color=color))
        ax.text(x + 0.6, (p1 + p2) / 2, text, fontsize=fs, va="center", color=color)
    else:
        y = off
        ax.annotate("", (p1, y), (p2, y), arrowprops=dict(arrowstyle="<->", lw=0.8, color=color))
        ax.text((p1 + p2) / 2, y + 0.6, text, fontsize=fs, ha="center", color=color)


def pack_drawing():
    plate, body, lid = b.make_plate(), b.make_body(), b.make_lid()
    asm = plate.union(body.translate((0, 0, b.PLATE_T))).union(lid.translate((0, 0, b.PLATE_T + b.BODY_H)))
    H = b.PLATE_T + b.BODY_H + b.LID_H
    fig = plt.figure(figsize=(17, 10.5))
    gs = fig.add_gridspec(2, 3, width_ratios=[1.35, 1, 1])

    # ── 세로 단면 (A–B 줄)
    ax = fig.add_subplot(gs[:, 0])
    y = b.SLOTS["A"][1]
    section(ax, asm, "XZ", (0, y, 0), ("x", "z"), "<Y", "#cfc8b8")
    for k in "AB":
        x = b.SLOTS[k][0]
        spring_bot = b.UP_PLUS[k]
        z0 = b.FACE_BOT + (b.SPRING_WORK if spring_bot else b.BUTTON_H - b.CT_T)
        ax.add_patch(Rectangle((x - b.CELL_D / 2, z0), b.CELL_D, b.CELL_L,
                               color="#d2463a" if b.UP_PLUS[k] else "#2f66c9", alpha=0.22))
        ax.text(x, z0 + b.CELL_L / 2, f"셀 {k}\n18650\n{'+ 위' if b.UP_PLUS[k] else '- 위'}",
                ha="center", va="center", fontsize=9)
        # 접점: 아래·위
        for fz, up, spring in ((b.FACE_BOT, True, spring_bot), (b.FACE_TOP, False, not spring_bot)):
            s = 1 if up else -1
            ax.add_patch(Rectangle((x - b.CT_W / 2, fz - (b.CT_T if up else 0)), b.CT_W, b.CT_T, color="#b8962e"))
            if spring:
                n, L = 5, b.SPRING_WORK
                xs = [x + (3.5 if i % 2 else -3.5) * (1 - 0.4 * i / (2 * n)) for i in range(2 * n + 1)]
                zs = [fz + s * L * i / (2 * n) for i in range(2 * n + 1)]
                ax.plot(xs, zs, color="#8a6d1f", lw=1.1)
                ax.text(x + 6, fz + s * L / 2, "5201", fontsize=7, va="center", color="#8a6d1f")
            else:
                ax.add_patch(Rectangle((x - 3, fz if up else fz - (b.BUTTON_H - b.CT_T)), 6, b.BUTTON_H - b.CT_T, color="#8a6d1f"))
                ax.text(x + 6, fz + s * 1.2, "5223", fontsize=7, va="center", color="#8a6d1f")
    X0 = -b.OUTER / 2
    dim(ax, 0, H, f"전체 {H:.1f}", off=X0 - 9, vertical=True, fs=10)
    dim(ax, 0, b.PLATE_T, f"판 {b.PLATE_T:.0f}", off=X0 - 4.5, vertical=True)
    dim(ax, b.PLATE_T, b.PLATE_T + b.BODY_H, f"본체 {b.BODY_H:.1f}", off=X0 - 4.5, vertical=True)
    dim(ax, b.PLATE_T + b.BODY_H, H, f"뚜껑 {b.LID_H:.0f}", off=X0 - 4.5, vertical=True)
    XR = b.OUTER / 2 + 2
    dim(ax, b.FACE_BOT, b.FACE_TOP, f"셀 칸 {b.CELL_SPAN:.2f}\n(접점 면 사이)", off=XR + 6, vertical=True)
    xa = b.SLOTS["A"][0]
    zA = b.FACE_BOT + b.SPRING_WORK
    dim(ax, b.FACE_BOT, zA, f"스프링 {b.SPRING_WORK:.1f}\n(자유 {b.SPRING_FREE})", off=XR, vertical=True, fs=7.5)
    dim(ax, zA, zA + b.CELL_L, f"셀 {b.CELL_L}", off=xa - b.CELL_D / 2 - 1.5, vertical=True, fs=7.5)
    dim(ax, -b.OUTER / 2, b.OUTER / 2, f"{b.OUTER:.0f}", off=-5)
    dim(ax, b.SLOTS["A"][0], b.SLOTS["B"][0], f"피치 {b.PITCH:.0f}", off=H + 3)
    ax.set_title(f"세로 단면 (A–B 줄)  ·  스프링 {b.SPRING_FREE}→{b.SPRING_WORK} mm 눌림 기준", fontsize=11)
    ax.set_xlim(X0 - 14, XR + 22)
    ax.set_ylim(-9, H + 8)
    ax.set_aspect("equal")
    ax.axis("off")

    # ── 하단 판 위에서
    ax = fig.add_subplot(gs[0, 1])
    section(ax, plate, "XY", (0, 0, b.PLATE_T - 0.5), ("x", "y"), "<Z", "#6f7a85")
    dim(ax, b.SLOTS["D"][0] - b.SQ / 2, b.SLOTS["D"][0] + b.SQ / 2, f"{b.SQ}", off=-b.OUTER / 2 + 2)
    xc = (b.SLOTS["D"][0] + b.SLOTS["C"][0]) / 2
    dim(ax, b.SLOTS["C"][1] - b.CH_W / 2, b.SLOTS["C"][1] + b.CH_W / 2, f"{b.CH_W}", off=xc, vertical=True, fs=8)
    for k, (x, y) in b.SLOTS.items():
        ax.text(x, y, f"{k}\n{'5201' if b.UP_PLUS[k] else '5223'}", ha="center", va="center", fontsize=8)
    ax.text(b.MAG_POS, b.MAG_POS + 4.5, "M3 접시\n×4", ha="center", fontsize=7)
    ax.set_title(f"③ 하단 판 윗면  ·  접점 홈 {b.SQ}□ 깊이 {b.SQ_DEPTH} / 통로 {b.CH_W} 깊이 {b.CH_DEPTH}", fontsize=10)
    ax.set_aspect("equal"); ax.axis("off")

    # ── 뚜껑 천장
    ax = fig.add_subplot(gs[0, 2])
    section(ax, lid, "XY", (0, 0, b.LID_CAP + 0.5), ("x", "y"), "<Z", "#7f9bb3")
    for k, (x, y) in b.SLOTS.items():
        ax.text(x, y, f"{k}\n{'5223' if b.UP_PLUS[k] else '5201'}", ha="center", va="center", fontsize=8)
    ax.set_title("① 뚜껑 천장 (위에서 투시)  ·  같은 패턴", fontsize=10)
    ax.set_aspect("equal"); ax.axis("off")

    # ── 본체 윗면 (자석)
    ax = fig.add_subplot(gs[1, 1])
    section(ax, body, "XY", (0, 0, b.BODY_H - b.HOLE_CHAMFER - 0.5), ("x", "y"), "<Z", "#d8d2c4")  # 모따기 아래
    dim(ax, -b.MAG_POS, b.MAG_POS, f"자석 중심 {2 * b.MAG_POS:.1f}", off=-b.OUTER / 2 - 4)
    ax.text(0, -b.OUTER / 2 - 9.5, f"사라홀 자석 Ø{b.MAG_D:.0f}×{b.MAG_H:.0f} → 홈 Ø{b.MAG_D + b.MAG_CLR:.1f} 깊이 {b.MAG_H + 0.1:.1f}, M3 밑구멍 Ø{b.SCREW_PILOT}",
            ha="center", fontsize=8)
    ax.set_title("② 본체 윗면  ·  셀 구멍 Ø%.1f, 코너 자석 ×4" % b.HOLE_D, fontsize=10)
    ax.set_xlim(-32, 32); ax.set_ylim(-40, 30)
    ax.set_aspect("equal"); ax.axis("off")

    # ── 메모
    ax = fig.add_subplot(gs[1, 2]); ax.axis("off")
    notes = [
        "주요 치수 (mm)",
        f"· 외곽 {b.OUTER}×{b.OUTER}, 전체 높이 {H:.2f}",
        f"· 하단 판 {b.PLATE_T} / 본체 {b.BODY_H:.2f} / 뚜껑 {b.LID_H}",
        f"· 셀 18650: 최대 Ø{b.CELL_D} (공칭 {b.CELL_D_NOM}) × {b.CELL_L}",
        f"   셀 구멍 Ø{b.HOLE_D:.1f} = {b.CELL_D} + 여유 {b.FIT_CLR} + 출력 보정 {b.PRINT_COMP}, 입구 C{b.HOLE_CHAMFER}",
        f"· 셀 칸(접점 면 사이) {b.CELL_SPAN:.2f}",
        f"   = 셀 {b.CELL_L} + 버튼 {b.BUTTON_H - b.CT_T:.2f} + 스프링 {b.SPRING_WORK}",
        f"· 스프링 5201: 자유 {b.SPRING_FREE} → 작동 {b.SPRING_WORK}",
        f"   ({b.SPRING_FREE - b.SPRING_WORK:.1f} 눌림, {100 * (b.SPRING_FREE - b.SPRING_WORK) / b.SPRING_FREE:.0f}%)",
        f"· 접점 판 {b.CT_W}×{b.CT_H}×{b.CT_T} → 홈 {b.SQ}□",
        f"· 자석 Ø{b.MAG_D:.0f}×{b.MAG_H:.0f} 사라홀 → 본체 윗면·뚜껑 밑면 코너",
        "   M3 접시머리 ×10 로 고정, 극성은 끼우기 전 확인",
        f"· 하단 판 ↔ 본체: M3 접시머리 ×4 (밑에서)",
        f"· 뚜껑 포켓 A+/D-: Ø{b.POCKET_D} 깊이 {b.POCKET_DEPTH}, C{b.POCKET_CHAMFER}",
        "",
        "★ 실물로 확인할 값: 셀 길이, 스프링 작동 길이,",
        "   자석 접시 구멍 윗지름",
    ]
    ax.text(0, 1, "\n".join(notes), va="top", fontsize=9.5, family="Malgun Gothic", linespacing=1.55)

    fig.suptitle(f"배터리 카트리지 4S 하우징 {b.VERSION} — Keystone 5201/5223 · 사라홀 자석 Ø8×3 · 셀 구멍 Ø{b.HOLE_D:.1f}", fontsize=13, weight="bold")
    fig.tight_layout()
    out = HERE / "out" / "배터리팩_도면.png"
    fig.savefig(out, dpi=120)
    return out


def magnet_drawing():
    D, T, d, top = 8.0, 3.0, 3.0, 6.0      # top: 접시 윗지름 추정 (90°, M3 접시머리 머리 Ø5.5~6)
    cs = (top - d) / 2                      # 90° → 접시 깊이 = 반지름 차
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 4.6))
    # 위에서
    for r, ls in ((D / 2, "-"), (top / 2, "-"), (d / 2, "-")):
        a1.add_patch(plt.Circle((0, 0), r, fill=False, lw=1.2, ls=ls))
    a1.plot([-5, 5], [0, 0], "k-.", lw=0.5); a1.plot([0, 0], [-5, 5], "k-.", lw=0.5)
    dim(a1, -D / 2, D / 2, "Ø8 ±0.05", off=-5.5)
    dim(a1, -top / 2, top / 2, "Ø6 (추정)", off=4.6)
    a1.text(0, -0.2, "Ø3", ha="center", va="top", fontsize=8)
    a1.set_title("위 (접시면)", fontsize=10); a1.set_xlim(-7, 7); a1.set_ylim(-7, 7); a1.set_aspect("equal"); a1.axis("off")
    # 단면
    L = [(-D / 2, 0), (-d / 2, 0), (-d / 2, T - cs), (-top / 2, T), (-D / 2, T)]
    R = [(x * -1, y) for x, y in L]
    for poly in (L, R):
        a2.add_patch(Polygon(poly, closed=True, facecolor="#c8ccd2", edgecolor="k", hatch="///", lw=1))
    a2.plot([0, 0], [-1, T + 1], "k-.", lw=0.5)
    dim(a2, 0, T, "3 ±0.05", off=-D / 2 - 1.6, vertical=True)
    dim(a2, T - cs, T, f"{cs:.1f}", off=D / 2 + 0.6, vertical=True, fs=8)
    dim(a2, -D / 2, D / 2, "Ø8", off=-1.4)
    dim(a2, -d / 2, d / 2, "Ø3 (3~3.5)", off=1.2, fs=8)
    a2.text(-top / 2 + 0.2, T + 0.4, "90°", fontsize=8)
    a2.set_title("단면 (두께 방향 자화, N/S 는 접시면 기준 제품마다 다름)", fontsize=9)
    a2.set_xlim(-7, 7); a2.set_ylim(-2.5, 4.8); a2.set_aspect("equal"); a2.axis("off")
    fig.suptitle("네오디뮴 사라홀(접시홀) 자석 Ø8 × 3 mm — M3(또는 M2.5) 접시머리 나사용", fontsize=11, weight="bold")
    fig.text(0.5, 0.02, "판매처 공개 사양: Ø8, 두께 3, 구멍 Ø3(3~3.5), 공차 ±0.05, NdFeB N35~N52, 니켈 도금, 80℃.  "
             "접시 윗지름 Ø6·깊이 1.5 는 90° 기준 추정 — 실물 확인", ha="center", fontsize=8, color="#7a4a00")
    out = HERE.parent / "docs" / "자석_사라홀_8x3_도면.png"
    fig.savefig(out, dpi=130)
    return out


if __name__ == "__main__":
    print(pack_drawing())
    print(magnet_drawing())
