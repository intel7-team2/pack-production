# 그리퍼 손가락 세 가지 비교 그림: 버전1 · 기존 3안(판 아래 20) · 지금 +10(판 아래 30) (2026-12-14)
#   python -X utf8 render_grip_3way_1214.py <출력 png>
# 같은 팩 · 같은 로봇 높이(판 아래 끝 70.31) · 같은 축척, 치수는 모두 모델에서 읽음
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
import grip_up_longer_1214 as gl

OUT = sys.argv[1]
plt.rcParams["font.family"] = "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False
NAVY, YEL = "#1f2a44", "#f2c230"
C_FIN, C_PLATE, C_PAD, C_STRIP, C_JAW = "#f08c2e", "#e9edf2", "#7a5230", "#2f6f4f", "#9aa1ab"
C_BODY, C_LID = "#3b4049", "#c9ced6"
K_V1, K_OLD, K_NEW = "#2f5fa7", "#7a7f88", "#d4380d"       # 버전 구분 선 색
PACK, JOINT, TOP = 33.0, v1.JOINT, v1.PACK_TOP
OPEN_OUT, PLATE_REAL = 105.3, 3.2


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


def vdim(ax, x, z0, z1, text, color=NAVY, fs=12):
    ax.add_patch(FancyArrowPatch((x, z0), (x, z1), arrowstyle="<|-|>", mutation_scale=9, color=color, lw=1.3, zorder=9))
    ax.text(x + 0.8, (z0 + z1) / 2, text, ha="left", va="center", fontsize=fs, color=color, weight="bold", zorder=10,
            bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.9))


def bbox(shape):
    b = shape.BoundingBox()
    return b.xmin, b.xmax, b.ymin, b.ymax, b.zmin, b.zmax


# ── 세 가지 (모양 · 치수) ──
V = [dict(key="v1", name="버전1", sub="단순 블록 · 판 아래 18", col=K_V1, time="2시간 14분 · 15.1 g",
          parts=[(v1.jaw_left().val(), "jaw"), (v1.plate_left().val(), "plate"), (v1.finger_left().val(), "fin"), (v1.pad_left().val(), "pad")],
          thk=v1.FT + v1.PAD_T, f=v1.finger_left().val(), p=v1.pad_left().val(), plate_bot=v1.PLATE_BOT),
     dict(key="old", name="기존 3안", sub="판 아래 20", col=K_OLD, time="2시간 59분 · 34.2 g",
          parts=[(u.jaw_block().val(), "jaw"), (g4.plate_real().val(), "plate"), (gl.f_longer(20).val(), "fin"),
                 (gl.pad_longer(20).val(), "pad"), (u.strip3().val(), "strip")],
          thk=None, f=gl.f_longer(20).val(), p=gl.pad_longer(20).val(), plate_bot=u.PB),
     dict(key="new", name="지금 +10", sub="판 아래 30", col=K_NEW, time="3시간 26분 · 39.4 g",
          parts=[(u.jaw_block().val(), "jaw"), (g4.plate_real().val(), "plate"), (gl.f_longer(30).val(), "fin"),
                 (gl.pad_longer(30).val(), "pad"), (u.strip3().val(), "strip")],
          thk=None, f=gl.f_longer(30).val(), p=gl.pad_longer(30).val(), plate_bot=u.PB)]
l_thk = -g4.plate_real().val().BoundingBox().xmax - PACK            # 5.3
for d in V:
    fb, pb = bbox(d["f"]), bbox(d["p"])
    d["thk"] = d["thk"] or l_thk
    d["pad_bot"] = pb[4]
    d["contact"] = min(pb[5], TOP) - pb[4]
    d["body"] = JOINT - pb[4]
    d["width"] = pb[3] - pb[2]
    d["f_bot"] = fb[4]
    d["hang"] = d["plate_bot"] - fb[4]
    d["below_lid"] = JOINT - fb[4]
    d["open_gap"] = (OPEN_OUT - 2 * (PLATE_REAL + d["thk"]) - 2 * PACK) / 2
    d["shelf"] = d["key"] != "v1"
    print(d["name"], {k: round(d[k], 2) for k in ("contact", "body", "width", "hang", "below_lid", "open_gap", "thk")})

COL = dict(jaw=(C_JAW, dict(hatch="///", alpha=0.6, z=1.5)), plate=(C_PLATE, dict(z=2)), fin=(C_FIN, dict(z=3)),
           pad=(C_PAD, dict(z=4)), strip=(C_STRIP, dict(z=4)))

fig = plt.figure(figsize=(17, 10.4), dpi=125)
fig.patch.set_facecolor("white")
fig.patches.append(Rectangle((0, 0.905), 1, 0.095, transform=fig.transFigure, fc=NAVY, ec="none"))
fig.text(0.015, 0.955, "그리퍼 손가락 세 가지 비교 — 버전1 · 기존 3안 · 지금 +10", fontsize=23, weight="bold", color="white", va="center")
fig.text(0.015, 0.918, "같은 팩 · 같은 로봇 높이 · 같은 축척.  지금 +10은 기존 3안에서 판 아래 길이만 10 늘린 것(위쪽 · 나사 · 선반은 같음).",
         fontsize=12.5, color=YEL, va="center")

ZLO, ZHI = 34, 104
PW = 0.205
for i, d in enumerate(V):
    ax = fig.add_axes([0.005 + i * PW, 0.26, PW - 0.008, 0.62])
    ax.set_xlim(-52, -12); ax.set_ylim(ZLO, ZHI); ax.set_aspect("equal"); ax.set_axis_off()
    ax.add_patch(Rectangle((-PACK, 0), 40, JOINT, fc=C_BODY, ec="#222", lw=0.7, zorder=1))
    ax.add_patch(Rectangle((-PACK, JOINT), 40, TOP - JOINT, fc=C_LID, ec="#222", lw=0.7, zorder=1))
    ax.text(-13, 37, "본체", color="white", fontsize=11, ha="right", zorder=3)
    ax.text(-13, 82, "뚜껑", color="#333", fontsize=11, ha="right", zorder=3)
    for shp, kind in d["parts"]:
        c, kw = COL[kind]
        fill(ax, shp, c, **kw)
    ax.plot([-52, -12], [JOINT, JOINT], ls=":", color="#555", lw=0.8, zorder=6)
    for e in V:                                                           # 세 가지 아래 끝 기준선
        if e is d:
            continue
        ax.plot([-52, -34.2], [e["pad_bot"]] * 2, ls=(0, (4, 3)), color=e["col"], lw=1.0, alpha=0.8, zorder=6)
    if i == 0:
        ax.text(-51.5, V[1]["pad_bot"] + 0.5, "기존 3안 끝", fontsize=9, color=K_OLD, va="bottom", zorder=10)
        ax.text(-51.5, V[2]["pad_bot"] + 0.5, "지금 +10 끝", fontsize=9, color=K_NEW, va="bottom", zorder=10)
    vdim(ax, -30.0, d["pad_bot"], TOP, f"잡는 높이 {d['contact']:.1f}")
    vdim(ax, -22.0, d["pad_bot"], JOINT, f"본체 {d['body']:.1f}", color="#b04a0a")
    ax.add_patch(Rectangle((-52, ZHI - 7.2), 40, 7.2, fc=d["col"], ec="none", zorder=11))
    ax.text(-51, ZHI - 3.6, f"{d['name']}", fontsize=15, weight="bold", color="white", va="center", zorder=12)
    ax.text(-13, ZHI - 3.6, d["sub"], fontsize=11, color="white", va="center", ha="right", zorder=12)
    if d["shelf"]:
        ax.text(-24.5, 96.5, "선반이 조 밑을 받침", fontsize=9.5, color=NAVY, ha="center", zorder=12,
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.9))
    else:
        ax.text(-24.5, 96.5, "조 밑 받침 없음", fontsize=9.5, color=NAVY, ha="center", zorder=12,
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.9))

# ── 팩 쪽에서 본 잡는 면 (세 가지 겹침) ──
ax = fig.add_axes([0.625, 0.26, 0.2, 0.62])
ax.set_xlim(-36, 36); ax.set_ylim(ZLO, ZHI); ax.set_aspect("equal"); ax.set_axis_off()
ax.add_patch(Rectangle((-PACK, 0), 2 * PACK, JOINT, fc=C_BODY, ec="#222", lw=0.7))
ax.add_patch(Rectangle((-PACK, JOINT), 2 * PACK, TOP - JOINT, fc=C_LID, ec="#222", lw=0.7))
nb, ob, vb = (bbox(d["p"]) for d in (V[2], V[1], V[0]))
ax.add_patch(Rectangle((nb[2], nb[4]), nb[3] - nb[2], min(nb[5], TOP) - nb[4], fc=YEL, ec=K_NEW, lw=2.2, alpha=0.95, zorder=3))
ax.add_patch(Rectangle((ob[2], ob[4]), ob[3] - ob[2], min(ob[5], TOP) - ob[4], fc="none", ec=K_OLD, lw=2.0, ls=(0, (6, 3)), zorder=4))
ax.add_patch(Rectangle((vb[2], vb[4]), vb[3] - vb[2], min(vb[5], TOP) - vb[4], fc="none", ec=K_V1, lw=2.2, ls=(0, (2, 2)), zorder=5))
ax.add_patch(Rectangle((-36, ZHI - 7.2), 72, 7.2, fc=NAVY, ec="none", zorder=11))
ax.text(-35, ZHI - 3.6, "팩 쪽에서 본 잡는 면", fontsize=15, weight="bold", color="white", va="center", zorder=12)
for k, (t, c) in enumerate([("노랑 칠 = 지금 +10", K_NEW), ("회색 점선 = 기존 3안", K_OLD), ("파랑 점선 = 버전1", K_V1)]):
    fig.text(0.632, 0.243 - k * 0.022, t, fontsize=10.5, color=c, weight="bold")
ax.text(0, (nb[4] + ob[4]) / 2, "+10으로 늘어난 곳", fontsize=10.5, ha="center", va="center", color=NAVY, weight="bold", zorder=6,
        bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="none", alpha=0.9))

# ── 벌렸을 때 팩까지 틈 (위에서) ──
ax = fig.add_axes([0.835, 0.26, 0.16, 0.62])
ax.set_xlim(-1, 58); ax.set_ylim(ZLO, ZHI); ax.set_aspect("equal"); ax.set_axis_off()
ax.add_patch(Rectangle((-1, ZHI - 7.2), 59, 7.2, fc=NAVY, ec="none", zorder=11))
ax.text(0, ZHI - 3.6, "벌렸을 때 팩까지 틈", fontsize=14, weight="bold", color="white", va="center", zorder=12)
for k, d in enumerate(V):
    y0 = 78 - k * 19
    ax.add_patch(Rectangle((0, y0), 22, 12, fc=C_LID, ec="#222", lw=0.7))
    ax.text(11, y0 + 6, "팩", ha="center", va="center", fontsize=10, color="#333")
    xf = 22 + d["open_gap"]
    ax.add_patch(Rectangle((xf, y0 + 1), d["thk"], 10, fc=C_FIN, ec="#333", lw=0.7))
    ax.add_patch(Rectangle((xf + d["thk"], y0), PLATE_REAL, 12, fc=C_PLATE, ec="#333", lw=0.7))
    ax.add_patch(Rectangle((22, y0 + 4.5), d["open_gap"], 3, fc=YEL, ec="none"))
    ax.text(xf + d["thk"] + PLATE_REAL + 1.2, y0 + 6, f"틈 {d['open_gap']:.1f}", ha="left", va="center", fontsize=12, weight="bold", color=d["col"])
    ax.text(0, y0 + 13, d["name"], fontsize=11, weight="bold", color=d["col"], va="bottom")

# ── 아래: 한 줄씩 ──
rows = [("잡는 높이", "contact", "{:.1f}"), ("본체를 잡는 길이", "body", "{:.1f}"), ("잡는 면 폭", "width", "{:.0f}"),
        ("벌렸을 때 틈", "open_gap", "{:.1f}"), ("뚜껑만 집을 때 뚜껑 아래로", "below_lid", "{:.0f}")]
y = 0.155
for name, key, fmt in rows:
    fig.text(0.015, y, name, fontsize=12, color="#333")
    for i, d in enumerate(V):
        fig.text(0.2 + i * 0.1, y, fmt.format(d[key]), fontsize=12.5, weight="bold", color=d["col"])
    y -= 0.026
fig.text(0.2, 0.181, "버전1", fontsize=11, color=K_V1, weight="bold")
fig.text(0.3, 0.181, "기존 3안", fontsize=11, color=K_OLD, weight="bold")
fig.text(0.4, 0.181, "지금 +10", fontsize=11, color=K_NEW, weight="bold")
fig.text(0.52, 0.155, "출력 (2개 한 세트 · 3DWOX 1)", fontsize=12, color="#333")
for i, d in enumerate(V):
    fig.text(0.52, 0.129 - i * 0.026, f"{d['name']}  {d['time']}", fontsize=12, weight="bold", color=d["col"])
fig.text(0.75, 0.155, "달기", fontsize=12, color="#333")
fig.text(0.75, 0.129, "버전1: 흰 판 구멍 → 손가락에 나사 2개", fontsize=11.5, color=K_V1)
fig.text(0.75, 0.103, "3안 · +10: 홈에 끼우고 바깥 벽에서 나사 2개", fontsize=11.5, color=K_NEW)
fig.text(0.75, 0.077, "+10은 뚜껑 매거진 아래 22 비어 있어야 함", fontsize=11.5, color="#333")
fig.text(0.015, 0.012, "단위 mm.  벌렸을 때 틈은 사진 벌림 105.3 · 흰 판 실측 3.2 기준.  조 모양은 사진 어림.  버전1 그림의 흰 판은 예전 어림 두께(3.6).",
         fontsize=10, color="#666")
fig.savefig(OUT, facecolor="white")
print("저장", OUT)
