# 자석 2장 겹침(s2) G-code 확인: 머리말(프린터 · 시간 · 무게 · 프로파일) + 모서리 자석 자리 · 밑구멍 깊이를 층 수로 되읽기
#   python -I -X utf8 check_s2.py <gcode> <종류:중심x:중심y> [<종류:중심x:중심y> ...]
#   종류 = body(본체, 그대로) / lid(뚜껑 몸통, 뒤집음) / plate(판, 자석 자리 없음 → 건너뜀). 중심 = 베드 좌표(mm)
#   모서리 중심에서 가장 가까운 압출 선까지 거리로 층을 나눈다:
#     > 3.6  → 자석 자리(Ø8.5, 벽 선은 반지름 약 4.45)   1.0 ~ 3.6 → 밑구멍(Ø2.4, 벽 선 약 1.4)   그 밖 → 살
import io
import json
import math
import re
import sys

NUM = re.compile(r"([XYZEF])(-?\d+\.?\d*)")
CORNER = 26.5            # pack_model.CORNERS = (±26.5, ±26.5)
KEYS = ("PRINTER_MODEL", "ESTIMATION_TIME", "MASS", "DIMENSION", "TOTAL_LAYER", "TOTAL_RAFTLAYER", "profile_name(string)",
        "wall_thickness(mm)", "infill_density(%)", "layer_height(mm)", "raft_airgap_all(mm)", "raft_line_spacing(mm)", "support_enable(-)")


def header(p):
    d = {}
    with io.open(p, encoding="utf-8", errors="replace") as f:
        for i, line in enumerate(f):
            if i > 3000:
                break
            if line.startswith(";") and ": " in line and not line.startswith(";IMAGE"):
                k, v = line[1:].rstrip("\r\n").split(": ", 1)
                d.setdefault(k, v.strip())
    return d


def scan(path, pts, reach=6.0):
    """층마다 각 모서리 중심에서 가장 가까운 압출 선까지 거리."""
    x = y = e = 0.0
    lay = None
    out = {}                       # 층 번호 → [거리, ...]
    with io.open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith(";LAYER:"):
                s = line.strip()[7:]
                lay = int(s) if s.lstrip("-").isdigit() else None
                continue
            c = line.split(";")[0].strip()
            if not c:
                continue
            h = c.split()[0]
            if h == "G92":
                m = dict(NUM.findall(c))
                if "E" in m:
                    e = float(m["E"])
                continue
            if h not in ("G0", "G1"):
                continue
            m = dict(NUM.findall(c))
            nx, ny, ne = float(m.get("X", x)), float(m.get("Y", y)), float(m.get("E", e))
            if ne - e > 1e-6 and lay is not None and lay >= 0:
                row = out.setdefault(lay, [99.0] * len(pts))
                for i, (px, py) in enumerate(pts):
                    if min(abs(nx - px), abs(x - px)) > reach + 80 or min(abs(ny - py), abs(y - py)) > reach + 80:
                        continue
                    dx, dy = nx - x, ny - y
                    L2 = dx * dx + dy * dy
                    t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((px - x) * dx + (py - y) * dy) / L2))
                    d = math.hypot(x + t * dx - px, y + t * dy - py)
                    if d < row[i]:
                        row[i] = d
            x, y, e = nx, ny, ne
    return out


def runs(vals):
    """위에서부터: 자리 층 수, 그 아래 밑구멍 층 수."""
    seat = pilot = 0
    it = iter(vals)
    for d in it:
        if d > 3.6:
            seat += 1
        else:
            if 1.0 < d <= 3.6:
                pilot += 1
            for d2 in it:
                if 1.0 < d2 <= 3.6:
                    pilot += 1
                else:
                    break
            break
    return seat, pilot


path = sys.argv[1]
H = header(path)
res = dict(file=path.replace("\\", "/").split("/")[-1], **{k: H.get(k) for k in KEYS})
parts = []
for spec in sys.argv[2:]:
    kind, cx, cy = spec.split(":")
    parts.append((kind, float(cx), float(cy)))
pts, owner = [], []
for i, (kind, cx, cy) in enumerate(parts):
    if kind == "plate":
        continue
    for sx in (-1, 1):
        for sy in (-1, 1):
            pts.append((cx + sx * CORNER, cy + sy * CORNER))
            owner.append(i)
if pts:
    L = scan(path, pts)
    for i, (kind, cx, cy) in enumerate(parts):
        idx = [j for j, o in enumerate(owner) if o == i]
        if not idx:
            continue
        # 본체: 윗면 = 몸통 높이 56.31 (그 위 층은 산등성이뿐) → 층 0 ~ 281. 뚜껑(뒤집음): 몸통 20.5 → 층 0 ~ 102
        top = 281 if kind == "body" else 102
        layers = [n for n in sorted(L) if n <= top]
        per = []
        for j in idx:
            vals = [L[n][j] for n in reversed(layers)]
            s, p = runs(vals)
            per.append((s, p))
        top_d = [[round(L[n][j], 2) for j in idx] for n in list(reversed(layers))[:3]]            # 맨 위 3층: 자리 둘레 벽(약 4.45)이 있어야 그 층에 몸통이 찍힌 것
        res[f"{kind}@{cx:.0f},{cy:.0f}"] = dict(seat_layers=[s for s, _ in per], pilot_layers=[p for _, p in per],
                                               seat_mm=[round(s * 0.2, 1) for s, _ in per], pilot_mm=[round(p * 0.2, 1) for _, p in per], top3_nearest=top_d)
print(json.dumps(res, ensure_ascii=False))
