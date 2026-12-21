# 그리퍼 손가락 세트 그림 (최신 3안 긴 · 버전1) + 한 장 설명 (2026-12-14)
#   python -X utf8 render_grip_sets_1214.py <출력 폴더>
# 그림마다 세 방향: 바깥(나사 머리) · 팩 쪽(잡는 면) · 나사 줄 단면(나사가 어디에 물리는지)
import sys, os
import numpy as np
import cadquery as cq
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import grip_up as u
import grip_v1 as v1
import grip_v4 as g4

OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
plt.rcParams["font.family"] = "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False
NAVY, YEL = "#1f2a44", "#f2c230"
C_FIN, C_PLATE, C_SCREW, C_PAD, C_STRIP = "#f08c2e", "#e9edf2", "#4a4f57", "#7a5230", "#2f6f4f"


def tris(shape, tol=0.05):
    v, t = shape.tessellate(tol, 0.2)
    P = np.array([(p.x, p.y, p.z) for p in v])
    return P[np.array(t)] if t else np.zeros((0, 3, 3))


def shade(T, color, light=np.array([-0.5, -0.6, 0.65])):
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    k = 0.45 + 0.55 * np.abs(n @ (light / np.linalg.norm(light)))
    base = np.array(matplotlib.colors.to_rgb(color))
    return np.clip(base[None, :] * k[:, None], 0, 1)


def zrender(parts, elev, azim, lim, px=900, bg="#ffffff"):
    """간단한 깊이 버퍼 렌더 (정사영). 반환: RGBA 이미지."""
    el, az = np.radians(elev), np.radians(azim)
    d = np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)])      # 카메라 쪽
    r = np.array([-np.sin(az), np.cos(az), 0.0])
    up = np.cross(d, r)
    corners = np.array([[x, y, z] for x in lim[0] for y in lim[1] for z in lim[2]])
    sx, sy = corners @ r, corners @ up
    s = (px - 20) / max(sx.max() - sx.min(), sy.max() - sy.min())
    W = H = px
    ox = (W - (sx.max() - sx.min()) * s) / 2 - sx.min() * s
    oy = (H - (sy.max() - sy.min()) * s) / 2 - sy.min() * s
    zb = np.full((H, W), -1e9)
    img = np.ones((H, W, 3)) * np.array(matplotlib.colors.to_rgb(bg))
    ids = np.full((H, W), -1)
    light = np.array([0.35, -0.45, 0.8]) + d * 0.6
    light /= np.linalg.norm(light)
    pid = 0
    for shape, col in parts:
        T = tris(shape, 0.03)
        base = np.array(matplotlib.colors.to_rgb(col))
        for t in T:
            n = np.cross(t[1] - t[0], t[2] - t[0])
            nn = np.linalg.norm(n)
            if nn < 1e-9:
                continue
            n /= nn
            if n @ d < 0:
                n = -n
            k = 0.5 + 0.5 * max(0.0, n @ light)
            X = t @ r * s + ox
            Y = H - (t @ up * s + oy)
            Z = t @ d
            x0, x1 = int(max(0, np.floor(X.min()))), int(min(W - 1, np.ceil(X.max())))
            y0, y1 = int(max(0, np.floor(Y.min()))), int(min(H - 1, np.ceil(Y.max())))
            if x1 < x0 or y1 < y0:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            den = (Y[1] - Y[2]) * (X[0] - X[2]) + (X[2] - X[1]) * (Y[0] - Y[2])
            if abs(den) < 1e-12:
                continue
            a = ((Y[1] - Y[2]) * (gx - X[2]) + (X[2] - X[1]) * (gy - Y[2])) / den
            b = ((Y[2] - Y[0]) * (gx - X[2]) + (X[0] - X[2]) * (gy - Y[2])) / den
            c = 1 - a - b
            m = (a >= -1e-3) & (b >= -1e-3) & (c >= -1e-3)
            if not m.any():
                continue
            z = a * Z[0] + b * Z[1] + c * Z[2]
            sub = zb[y0:y1 + 1, x0:x1 + 1]
            w = m & (z > sub)
            sub[w] = z[w]
            img[y0:y1 + 1, x0:x1 + 1][w] = base * k
            ids[y0:y1 + 1, x0:x1 + 1][w] = pid
        pid += 1
    # 외곽선: 부품이 바뀌거나 깊이가 크게 뛰는 곳
    edge = np.zeros((H, W), bool)
    for dy, dx in ((0, 1), (1, 0)):
        a1, a2 = ids[:H - dy, :W - dx], ids[dy:, dx:]
        z1, z2 = zb[:H - dy, :W - dx], zb[dy:, dx:]
        e = (a1 != a2) | (np.abs(z1 - z2) > 1.5)
        edge[:H - dy, :W - dx] |= e
    img[edge] = img[edge] * 0.35
    return img


def draw(ax, parts, elev, azim, lim):
    ax.imshow(zrender(parts, elev, azim, lim))
    ax.set_axis_off()


def draw_old(ax, parts, elev, azim, lim):
    TT, CC = [], []                                     # 한 묶음으로 넣어야 면마다 앞뒤가 맞게 그려짐
    for shape, col in parts:
        T = tris(shape)
        if len(T):
            TT.append(T); CC.append(shade(T, col))
    T, C = np.concatenate(TT), np.concatenate(CC)
    ax.add_collection3d(Poly3DCollection(T, facecolors=C, edgecolors=C, linewidths=0.2))
    (x0, x1), (y0, y1), (z0, z1) = lim
    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.set_zlim(z0, z1)
    ax.set_box_aspect((x1 - x0, y1 - y0, z1 - z0))
    ax.view_init(elev=elev, azim=azim)
    ax.set_axis_off()


def cut_half(shape, y):
    """y 보다 큰 쪽을 잘라 단면을 보여 줌."""
    return shape.cut(cq.Workplane("XY").box(400, 400, 400, centered=(True, False, True)).translate((0, y, 0)).val())


def latest_parts():
    f = u.f3(True).val()
    plate = g4.plate_real().val()
    sc = [u.screw3(1).val(), u.screw3(-1).val()]
    pad = u.pad3(True).val()
    st = u.strip3().val()
    return [(plate, C_PLATE), (f, C_FIN), (pad, C_PAD), (st, C_STRIP)] + [(s, C_SCREW) for s in sc]


def v1_parts():
    f = v1.finger_left().val()
    plate = v1.plate_left().val()
    sc = [v1.screw_left(-v1.HOLE_PITCH / 2).val(), v1.screw_left(v1.HOLE_PITCH / 2).val()]
    pad = v1.pad_left().val()
    return [(plate, C_PLATE), (f, C_FIN), (pad, C_PAD)] + [(s, C_SCREW) for s in sc]


def lim_of(parts, pad=2):
    bb = cq.Compound.makeCompound([p for p, _ in parts]).BoundingBox()
    return ((bb.xmin - pad, bb.xmax + pad), (bb.ymin - pad, bb.ymax + pad), (bb.zmin - pad, bb.zmax + pad))


def sheet(name, title, sub, parts, y_screw, notes, path):
    lim = lim_of(parts)
    cut = [(cut_half(p, y_screw - 0.01), c) for p, c in parts]
    fig = plt.figure(figsize=(15, 6.6), dpi=130)
    fig.patch.set_facecolor("white")
    fig.text(0.02, 0.94, title, fontsize=22, weight="bold", color=NAVY)
    fig.text(0.02, 0.895, sub, fontsize=12.5, color="#444")
    views = [("① 바깥에서 (나사 머리 쪽)", parts, 18, 200),
             ("② 팩 쪽에서 (잡는 면 · 고무 패드)", parts, 18, 20),
             ("③ 나사 줄에서 자른 모습", cut, 0, 90)]
    for i, (cap, ps, el, az) in enumerate(views):
        ax = fig.add_axes([0.01 + i * 0.33, 0.13, 0.32, 0.72], )
        draw(ax, ps, el, az, lim)
        fig.text(0.03 + i * 0.33, 0.83, cap, fontsize=13, weight="bold", color=NAVY,
                 bbox=dict(boxstyle="round,pad=0.3", fc=YEL, ec="none"))
    fig.text(0.02, 0.04, notes, fontsize=12, color="#222")
    leg = [("손가락(출력)", C_FIN), ("흰 판(그리퍼)", C_PLATE), ("나사 3 × 10", C_SCREW), ("고무 패드", C_PAD)]
    if any(c == C_STRIP for _, c in parts):
        leg.append(("고무 띠", C_STRIP))
    for j, (t, c) in enumerate(leg):
        fig.patches.append(matplotlib.patches.Rectangle((0.56 + j * 0.088, 0.935), 0.012, 0.025, transform=fig.transFigure,
                                                        fc=c, ec="#888", lw=0.5))
        fig.text(0.575 + j * 0.088, 0.94, t, fontsize=10.5, color="#333")
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    print("저장", path)


A = os.path.join(OUT, "그림_최신_3안_긴손가락.png")
B = os.path.join(OUT, "그림_버전1_손가락.png")
sheet("latest", "최신 3안 — 긴 손가락 (2개 한 세트)",
      "흰 판을 아래 홈에 끼워 밀어 올리고, 바깥에서 나사 2개.  위 선반이 조 밑을 받쳐 잡을 때 판이 덜 휩니다.",
      latest_parts(), u.PITCH / 2,
      "나사는 바깥 벽 → 흰 판을 지나 안쪽 몸에 물립니다(머리는 접시 자리에 묻힘).  선반 위 초록 = 붙이는 고무 띠 2 ~ 3 mm.",
      A)
sheet("v1", "버전1 — 단순 블록 손가락 (2개 한 세트)",
      "처음 쓰던 가장 단순한 모양.  흰 판 바깥에서 나사 2개를 판 구멍으로 넣어 손가락 밑구멍에 박습니다.",
      v1_parts(), v1.HOLE_PITCH / 2,
      "나사는 흰 판 → 손가락 몸에 물립니다.  위로 받치는 부분이 없어 잡을 때 판이 조금 휠 수 있습니다.",
      B)




# ── 한 장 설명 (A4 세로) ──
def onepage(path_png, path_pdf):
    LP, VP = latest_parts(), v1_parts()
    LL, VL = lim_of(LP), lim_of(VP)
    LC = [(cut_half(p, u.PITCH / 2 - 0.01), c) for p, c in LP]
    VC = [(cut_half(p, v1.HOLE_PITCH / 2 - 0.01), c) for p, c in VP]
    fig = plt.figure(figsize=(8.27, 11.69), dpi=160)
    fig.patch.set_facecolor("white")
    fig.patches.append(matplotlib.patches.Rectangle((0, 0.925), 1, 0.075, transform=fig.transFigure, fc=NAVY, ec="none"))
    fig.text(0.05, 0.952, "그리퍼 손가락 — 한 세트씩 출력 (3DWOX 1)", fontsize=19, weight="bold", color="white")
    fig.text(0.05, 0.933, "1214 그리퍼 개별 · 파일 하나 = 그리퍼 양쪽에 달 손가락 2개", fontsize=10.5, color=YEL)
    cols = [("최신 3안 · 긴 손가락", LP, LC, LL, 
             "최신_3안_긴손가락_2개한세트_3DWOX1.gcode", "약 3시간 · 34 g",
             ["① 잡는 면에 고무 패드, 선반 홈에 고무 띠(2 ~ 3 mm)",
              "② 흰 판 아래 끝을 손가락 홈에 넣고 턱까지 밀어 올림",
              "③ 바깥 벽 구멍으로 하우징 나사 3 × 10 두 개",
              "④ 반대쪽은 같은 부품을 돌려서"],
             "위 선반이 조 밑을 받쳐 잡을 때 판이 덜 휨"),
            ("버전1 · 단순 블록", VP, VC, VL,
             "버전1_손가락_2개한세트_3DWOX1.gcode", "약 2시간 15분 · 15 g",
             ["① 잡는 면에 고무 패드",
              "② 손가락을 흰 판 안쪽에 대고 구멍을 맞춤",
              "③ 판 바깥에서 하우징 나사 3 × 10 두 개",
              "④ 반대쪽은 같은 부품을 돌려서"],
             "가볍고 빨리 뽑힘 · 받치는 부분은 없음")]
    for i, (name, P, C, L, fn, tw, steps, point) in enumerate(cols):
        x = 0.05 + i * 0.47
        fig.patches.append(matplotlib.patches.FancyBboxPatch((x - 0.01, 0.06), 0.44, 0.845, transform=fig.transFigure,
                           boxstyle="round,pad=0.005,rounding_size=0.01", fc="#f6f7f9", ec="#d5d9e0", lw=0.8, zorder=-5))
        fig.text(x + 0.01, 0.875, name, fontsize=15, weight="bold", color=NAVY)
        ax = fig.add_axes([x, 0.615, 0.42, 0.245]); ax.imshow(zrender(P, 18, 200, L, 700, "#f6f7f9")); ax.set_axis_off()
        fig.text(x + 0.01, 0.598, "바깥에서 본 모습", fontsize=9, color="#555")
        ax = fig.add_axes([x + 0.06, 0.40, 0.30, 0.19]); ax.imshow(zrender(C, 0, 90, L, 700, "#f6f7f9")); ax.set_axis_off()
        fig.text(x + 0.01, 0.380, "나사 자리에서 자른 모습 (검정 = 나사)", fontsize=9, color="#555")
        fig.text(x + 0.01, 0.345, "파일", fontsize=10, weight="bold", color=NAVY)
        fig.text(x + 0.01, 0.325, fn, fontsize=7.6, color="#222")
        fig.text(x + 0.01, 0.300, "출력  " + tw, fontsize=10, color="#222")
        fig.text(x + 0.01, 0.265, "다는 순서 (두 손 + 십자 드라이버)", fontsize=10, weight="bold", color=NAVY)
        for j, st in enumerate(steps):
            fig.text(x + 0.01, 0.240 - j * 0.024, st, fontsize=8.6, color="#222")
        fig.text(x + 0.01, 0.120, point, fontsize=9.5, weight="bold", color=NAVY,
                 bbox=dict(boxstyle="round,pad=0.35", fc=YEL, ec="none"))
    fig.text(0.05, 0.030, "나사가 헛돌면: 거꾸로 돌려 '딸깍' 걸린 뒤 조이고, 머리가 닿으면 멈춤.  그래도 헛돌면 3 × 12.",
             fontsize=8.8, color="#333")
    fig.savefig(path_png, facecolor="white")
    fig.savefig(path_pdf, facecolor="white")
    plt.close(fig)
    print("저장", path_png)


onepage(os.path.join(OUT, "한장설명_그리퍼손가락_1214.png"), os.path.join(OUT, "한장설명_그리퍼손가락_1214.pdf"))


