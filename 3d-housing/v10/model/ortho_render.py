"""정면도 · 측면도용 간단 렌더러 (2026-12-12)
CadQuery 형상을 정투상으로 그려 PIL 그림으로 돌려준다: 면은 음영으로 칠하고(z 버퍼), 보이는 모서리만 선으로.
view: 'xm' = −X 쪽에서 +X를 봄(왼쪽 손가락 바깥), 'xp' = +X 쪽에서 −X를 봄(팩 쪽에서), 'ym' = −Y 쪽에서(옆), 'zp' = 위에서
"""
import numpy as np
from PIL import Image, ImageDraw

VIEWS = {  # (화면 x 축, 화면 y 축(위), 보는 방향 = 깊이 증가 방향)
    "xm": (np.array([0, -1, 0]), np.array([0, 0, 1]), np.array([1, 0, 0])),
    "xp": (np.array([0, 1, 0]), np.array([0, 0, 1]), np.array([-1, 0, 0])),
    "ym": (np.array([1, 0, 0]), np.array([0, 0, 1]), np.array([0, 1, 0])),
    "yp": (np.array([-1, 0, 0]), np.array([0, 0, 1]), np.array([0, -1, 0])),
    "zp": (np.array([1, 0, 0]), np.array([0, 1, 0]), np.array([0, 0, -1])),
}


def iso(yaw, pitch):
    """yaw: 위에서 본 각(0 = −Y 쪽에서 봄, 90 = +X 쪽에서), pitch: 내려다보는 각."""
    y, pch = np.radians(yaw), np.radians(pitch)
    eye = np.array([np.sin(y) * np.cos(pch), -np.cos(y) * np.cos(pch), np.sin(pch)])
    ed = -eye
    ex = np.cross(ed, [0, 0, 1.0]); ex /= np.linalg.norm(ex)
    ey = np.cross(ex, ed)
    return ex, ey, ed


def render(items, view, box, k, light=(-0.35, -0.55, 0.75), edge=(40, 44, 52), bg=(255, 255, 255), ss=2):
    """items: [(cq.Shape, (r,g,b)), ...]  box: (sx0, sy0, sx1, sy1) 화면 좌표(mm)  k: px/mm."""
    ex, ey, ed = VIEWS[view] if isinstance(view, str) else view
    sx0, sy0, sx1, sy1 = box
    K = k * ss
    Wp, Hp = int((sx1 - sx0) * K) + 1, int((sy1 - sy0) * K) + 1
    img = np.zeros((Hp, Wp, 3), np.float32)
    img[:] = bg
    zb = np.full((Hp, Wp), np.inf, np.float32)
    L = np.array(light, float)
    L /= np.linalg.norm(L)

    def proj(P):
        P = np.asarray(P, float)
        return (P @ ex - sx0) * K, (sy1 - P @ ey) * K, P @ ed

    for shp, col in items:
        vs, tris = shp.tessellate(0.03, 0.2)
        V = np.array([(q.x, q.y, q.z) for q in vs], float)
        if not len(tris):
            continue
        T = np.array(tris)
        X, Y, Z = proj(V)
        c = np.array(col, float)
        for t in T:
            a, b2, c2 = V[t[0]], V[t[1]], V[t[2]]
            n = np.cross(b2 - a, c2 - a)
            nn = np.linalg.norm(n)
            if nn < 1e-12:
                continue
            n /= nn
            if n @ ed > 0:            # 뒤를 보는 면도 그림(닫힌 형상이라 z 버퍼가 정리), 음영만 뒤집음
                n = -n
            sh = 0.55 + 0.3 * max(0.0, n @ -ed) + 0.15 * max(0.0, n @ L)
            xs, ys, zs = X[t], Y[t], Z[t]
            x0, x1 = max(int(np.floor(xs.min())), 0), min(int(np.ceil(xs.max())), Wp - 1)
            y0, y1 = max(int(np.floor(ys.min())), 0), min(int(np.ceil(ys.max())), Hp - 1)
            if x1 < x0 or y1 < y0:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            d = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
            if abs(d) < 1e-12:
                continue
            w0 = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / d
            w1 = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / d
            w2 = 1 - w0 - w1
            m = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
            if not m.any():
                continue
            zz = w0 * zs[0] + w1 * zs[1] + w2 * zs[2]
            sub = zb[y0:y1 + 1, x0:x1 + 1]
            m &= zz < sub
            sub[m] = zz[m]
            img[y0:y1 + 1, x0:x1 + 1][m] = c * sh
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    dr = ImageDraw.Draw(im)
    for shp, col in items:                       # 보이는 모서리
        for e in shp.Edges():
            n = max(2, int(e.Length() * K / 3))
            P = np.array([tuple(e.positionAt(i / n)) for i in range(n + 1)])
            X, Y, Z = proj(P)
            seg = []
            for x, y, z in zip(X, Y, Z):
                xi, yi = int(x), int(y)
                vis = 0 <= xi < Wp and 0 <= yi < Hp and z <= _zmin(zb, xi, yi) + 0.25
                if vis:
                    seg.append((x, y))
                else:
                    if len(seg) > 1:
                        dr.line(seg, fill=edge, width=max(1, ss))
                    seg = []
            if len(seg) > 1:
                dr.line(seg, fill=edge, width=max(1, ss))
    return im.resize((Wp // ss, Hp // ss), Image.LANCZOS)


def _zmin(zb, x, y):
    H, W = zb.shape
    return zb[max(y - 1, 0):min(y + 2, H), max(x - 1, 0):min(x + 2, W)].min()


def to_px(view, box, k, P):
    """모형 좌표 → 그림 px (렌더 결과 크기 기준)."""
    ex, ey, _ = VIEWS[view] if isinstance(view, str) else view
    P = np.asarray(P, float)
    return (P @ ex - box[0]) * k, (box[3] - P @ ey) * k
