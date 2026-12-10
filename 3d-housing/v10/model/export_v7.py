"""v7 개선안 출력용 STL 내보내기 (2026-12-10).

PRINT_v6 와 같은 방식: 위 접점판(D) · 뚜껑 몸통(C)은 뒤집어(팩 윗면 쪽이 베드), 본체(A) · 아래 접점판(B)은 그대로.
두 개 묶음(DB · CA)은 v6 처럼 왼쪽 · 오른쪽 사이 10 mm. 검사판(G1 · G2, 제안)은 밑면 홈이 위로 오게 뒤집음.

실행 (3d-housing/v10/model 에서):
    python export_v7.py [출력 폴더]      출력 폴더를 안 주면 model/out_print/v7 (git 에 올리지 않는 폴더)
"""
import json
import struct
import sys
from pathlib import Path

import numpy as np

import pack_model as b
import pack_top as t
import pack_v7 as v
from build_viewer import estimate, hm

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "out_print" / "v7"
V6 = OUT.parent / "v6"                    # v6 STL 의 models.json 이 여기 있으면 부피 비율로 시간을 어림한다 (없으면 건너뜀)
BED = (200.0, 200.0, 185.0)
GAP = 10.0
V6_MIN = {"A_body": 457, "B_bottom": 162, "C_lid": 271, "D_top": 149}    # PRINT_v6 슬라이싱 시간 (분)


def flip(wp):
    return wp.rotate((0, 0, 0), (1, 0, 0), 180)


def bounds(shape):
    vv, _ = shape.tessellate(0.05)
    xs, ys, zs = [q.x for q in vv], [q.y for q in vv], [q.z for q in vv]
    return min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)


def to_bed(wp, cx=0.0):
    x0, y0, z0, x1, y1, z1 = bounds(wp.val())
    return wp.translate((cx - (x0 + x1) / 2, -(y0 + y1) / 2, -z0))


def read_stl(path):
    """이진 · 글자 STL 모두. 반환: 삼각형 (n, 3, 3)."""
    raw = Path(path).read_bytes()
    n = struct.unpack("<I", raw[80:84])[0] if len(raw) >= 84 else 0
    if len(raw) == 84 + 50 * n:
        rec = np.frombuffer(raw[84:], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), count=n)
        return rec["v"].astype(np.float64)
    pts = [list(map(float, ln.split()[1:4])) for ln in raw.decode("ascii", "ignore").splitlines() if ln.strip().startswith("vertex")]
    return np.array(pts, dtype=np.float64).reshape(-1, 3, 3)


def check_stl(path):
    """닫힌 면인지(모서리마다 삼각형 2개 · 방향 맞음), 부피, 크기."""
    tri = read_stl(path)
    key = np.round(tri.reshape(-1, 3), 4)
    _, idx = np.unique(key, axis=0, return_inverse=True)
    f = idx.reshape(-1, 3)
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    und = np.sort(e, axis=1)
    _, cnt = np.unique(und, axis=0, return_counts=True)
    _, dcnt = np.unique(e, axis=0, return_counts=True)                # 방향 있는 모서리가 두 번 나오면 뒤집힌 면
    vol = np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum() / 6
    mn, mx = tri.reshape(-1, 3).min(0), tri.reshape(-1, 3).max(0)
    return dict(tris=int(len(tri)), open_edges=int((cnt == 1).sum()), over_edges=int((cnt > 2).sum()),
                flipped=int((dcnt > 1).sum()), volume=round(float(vol), 1), size=[round(float(a), 2) for a in mx - mn],
                zmin=round(float(mn[2]), 3))


def export(wp, name):
    path = OUT / f"{name}.stl"
    wp.val().exportStl(str(path), tolerance=0.02, angularTolerance=0.1)
    return path


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    sp_b = [(x, y) for s, (x, y) in b.SLOTS.items() if v.BOT_TYPE7[s] == "spring"]
    bt_b = [(x, y) for s, (x, y) in b.SLOTS.items() if v.BOT_TYPE7[s] == "button"]
    sp_t = [(x, -y) for s, (x, y) in b.SLOTS.items() if v.TOP_TYPE7[s] == "spring"]
    bt_t = [(x, -y) for s, (x, y) in b.SLOTS.items() if v.TOP_TYPE7[s] == "button"]

    shapes = {
        "D_top_v7": (v.top7(), True, "① 위 접점판 · 뒤집어 출력 (겉면이 베드)"),
        "C_lid_v7": (v.lid7(), True, "② 뚜껑 몸통 · 뒤집어 출력 (윗면이 베드)"),
        "A_body_v7": (v.body7(), False, "③ 본체 · 그대로 (밑면이 베드)"),
        "B_bottom_v7": (v.bottom7(), False, "④ 아래 접점판 · 그대로 (밑면이 베드)"),
        "G1_gauge_bottom_v7": (v.gauge7(sp_b, bt_b, t.C2_BOT_PINS, 1), True, "검사판 (아래 접점판용, 제안) · 홈이 위로"),
        "G2_gauge_top_v7": (v.gauge7(sp_t, bt_t, [(x, -y) for x, y in t.C2_LID_PINS], 2), True,
                            "검사판 (위 접점판용, 제안) · 홈이 위로"),
    }
    bed = {}
    report = {}
    for name, (wp, fl, note) in shapes.items():
        pw = to_bed(flip(wp) if fl else wp)
        bed[name] = pw
        path = export(pw, name)
        s = pw.val()
        g, m = estimate(s)
        r = check_stl(path)
        r.update(valid=bool(s.isValid()), brep_volume=round(s.Volume(), 1), est_g=round(g, 1), est_time=hm(m), note=note)
        report[name] = r
        print(name, r)

    # 두 개 묶음 (v6 과 같은 배치: 왼쪽 · 오른쪽, 사이 10 mm)
    for name, (left, right), note in (("DB_plates_v7", ("D_top_v7", "B_bottom_v7"), "D_top_v7 (왼쪽) + B_bottom_v7 (오른쪽), 사이 10 mm"),
                                      ("CA_lid_body_v7", ("C_lid_v7", "A_body_v7"), "C_lid_v7 (왼쪽) + A_body_v7 (오른쪽), 사이 10 mm"),
                                      ("G_gauges_v7", ("G1_gauge_bottom_v7", "G2_gauge_top_v7"), "G1 (왼쪽) + G2 (오른쪽), 사이 10 mm")):
        wl, wr = bed[left], bed[right]
        lx0, _, _, lx1, _, _ = bounds(wl.val())
        rx0, _, _, rx1, _, _ = bounds(wr.val())
        wl2 = wl.translate((-(lx1 - lx0) / 2 - GAP / 2 - (lx0 + lx1) / 2, 0, 0))
        wr2 = wr.translate(((rx1 - rx0) / 2 + GAP / 2 - (rx0 + rx1) / 2, 0, 0))
        both = wl2.union(wr2)
        path = export(both, name)
        r = check_stl(path)
        r.update(valid=bool(both.val().isValid()), note=note)
        report[name] = r
        print(name, r)

    # v6 과 부피 비교 · 시간 어림
    v6 = json.loads((V6 / "models.json").read_text(encoding="utf-8")) if (V6 / "models.json").exists() else {}
    for k6, mins in V6_MIN.items():
        k7 = k6 + "_v7"
        if k6 in v6:
            ratio = report[k7]["volume"] / v6[k6]["volume"]
            report[k7].update(v6_volume=v6[k6]["volume"], v6_size=v6[k6]["size"], ratio=round(ratio, 3),
                              time_from_v6=hm(mins * ratio), v6_time=hm(mins))
    for k in report:
        sz = report[k]["size"]
        report[k]["fits_bed"] = all(a <= c for a, c in zip(sz, BED))
    (OUT / "models.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("done", OUT)
