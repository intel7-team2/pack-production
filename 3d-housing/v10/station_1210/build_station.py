"""측정 스테이션 브래킷 3D 보기 만들기.
python build_station.py  →  측정스테이션_브래킷_보기.html (이 폴더)
"""
import base64
import gzip
import json
import re
from pathlib import Path

import numpy as np
import station_bracket as sb

HERE = Path(__file__).resolve().parent


def mesh_blob(wp, tol=0.05, ang=0.3):
    shape = wp.val() if hasattr(wp, "val") else wp
    verts, tris = shape.tessellate(tol, ang)
    v = np.array([(q.x, q.y, q.z) for q in verts], dtype=np.float64)
    t = np.array(tris, dtype=np.int64)
    fn = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    fn = fn / np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    pos = v[t].reshape(-1, 3).astype("<f4")
    nrm = np.round(np.repeat(fn, 3, axis=0) * 127).astype(np.int8)
    return {"n": int(len(t)), "b64": base64.b64encode(gzip.compress(pos.tobytes() + nrm.tobytes(), 9)).decode()}


CAL = [  # (이름, 부피 cm³, 겉넓이 cm², 바닥 넓이 cm², 3DWOX Desktop 이 낸 출력 시간 분) — 12-09 · 12-10 에 슬라이싱한 9건
    ("v6 본체", 166.6284, 348.393, 43.56, 457),
    ("v6 아래 접점판", 25.1376, 105.5994, 43.56, 162),
    ("v6 뚜껑 몸통", 59.307, 196.8283, 43.56, 271),
    ("v6 위 접점판", 16.1237, 98.1397, 43.56, 149),
    ("v6 시험 조각", 4.3957, 28.574, 8.64, 40),
    ("T7 P", 1.6815, 17.4627, 6.0372, 25),
    ("T7 Q", 0.2641, 6.1578, 3.7496, 11),
    ("T7 P + 받침", 2.4412, 30.6895, 15.3261, 45),
    ("T7 P + Q", 1.9455, 23.6205, 10.8188, 36)]


def _stl_tris(path):
    import struct
    data = Path(path).read_bytes()
    n = struct.unpack("<I", data[80:84])[0]
    a = np.frombuffer(data[84:84 + n * 50], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    return a["v"].astype(float)


def _feat(tri):
    v0, v1, v2 = tri[:, 0], tri[:, 1], tri[:, 2]
    vol = abs(np.einsum("ij,ij->i", v0, np.cross(v1, v2)).sum() / 6) / 1000
    area = (np.linalg.norm(np.cross(v1 - v0, v2 - v0), axis=1) / 2).sum() / 100
    mn, mx = tri.reshape(-1, 3).min(0), tri.reshape(-1, 3).max(0)
    return [vol, area, (mx[0] - mn[0]) * (mx[1] - mn[1]) / 100, 1.0]


def print_minutes(wp):
    """부피 · 겉넓이 · 바닥 넓이로 예전 출력 시간에 맞춘 식 (9건, 맞춤 오차 3분 안)."""
    import tempfile
    import cadquery as cq
    X = np.array([[vol, area, bed, 1.0] for _, vol, area, bed, _ in CAL]); y = np.array([c[-1] for c in CAL], float)
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    tmp = Path(tempfile.gettempdir()) / "_station_est.stl"
    cq.exporters.export(wp, str(tmp), tolerance=0.02, angularTolerance=0.1)
    m = float(np.array(_feat(_stl_tris(tmp))) @ coef)
    tmp.unlink()
    return m


def items():
    al, fr = sb.pallet()
    out = [
        ("브래킷", sb.bracket(), "#f2b705", "mov"),
        ("볼트", sb.bolts(), "#7d8592", "mov"),
        ("끝판", sb.end_plate(), "#c3cad6", "mov"),
        ("실린더 봉", sb.rods(), "#aeb5c1", "mov"),
        ("실린더 본체", sb.cyl_body(), "#dfe3ea", "fix"),
        ("팩", sb.pack(), "#eef1f6", "fix"),
        ("접점판", sb.contacts(), "#b9bec7", "fix"),
        ("팔레트", al, "#c9ced8", "fix"),
        ("흰 틀", fr, "#fbfaf3", "fix"),
    ]
    for sy, nm, col in ((-1, "+", "#d23b3b"), (1, "−", "#2f6fd0")):
        p = sb.probe(sy)
        out += [(f"캡{nm}", p["cap"], col, "mov"), (f"나사{nm}", p["metal"], "#c9ccd2", "mov"),
                (f"너트{nm}", p["nut"], "#9aa1ab", "mov"), (f"스프링{nm}", p["spring"], "#d8dde5", "mov"),
                (f"플러그{nm}", p["plug"], "#7a2424" if nm == "+" else "#1f3f78", "mov")]
    return out


def main():
    global TIME
    chk = sb.check()
    mins = print_minutes(sb.bracket().translate((0, 0, -sb.Z_PB)))
    TIME = f"{int(mins // 60)}시간 {int(round(mins % 60 / 5) * 5)}분" if mins >= 60 else f"{int(round(mins / 5) * 5)}분"
    print("출력 어림", round(mins), "분 →", TIME)
    gram = "?"
    gc = sorted((HERE / "gcode").glob("ST_*.gcode"))
    if gc:   # 슬라이싱한 G-code가 있으면 그 시간 · 무게를 씀
        head = gc[-1].read_text(encoding="utf-8", errors="replace")[:60000]
        h, m, _ = re.search(r";ESTIMATION_TIME: \[(\d+):(\d+):(\d+)\]", head).groups()
        TIME = f"{int(h)}시간 {int(m)}분" if int(h) else f"{int(m)}분"
        gram = re.search(r";TOTAL_MASS: \[([\d.]+)\]", head).group(1)
        print("G-code 값", TIME, gram, "g")
    data = {
        "items": [dict(name=n, color=c, group=g, **mesh_blob(s)) for n, s, c, g in items()],
        "stroke": sb.STROKE,
        "labels": [
            {"t": "+ 빨강 (셀 D 위)", "p": [sb.PROBE_X + 4, -sb.b.h - 14, sb.Z_PT + 8], "g": "mov"},
            {"t": "− 파랑 (셀 A 위)", "p": [sb.PROBE_X + 4, sb.b.h + 14, sb.Z_PT + 8], "g": "mov"},
            {"t": "끝판 (실린더 끝)", "p": [-sb.EP_D / 2, 0, sb.Z_EP_DOWN + sb.EP_H + 4], "g": "mov"},
            {"t": "브래킷 (출력)", "p": [sb.PLATE_X1, sb.EP_W / 2, sb.Z_PB + 2], "g": "mov"},
            {"t": "우리 팩 v7", "p": [sb.PACK_CX + 33, 33, 45], "g": "fix"},
            {"t": "실린더 CXSM15-50", "p": [-12, 27, sb.Z_EP_DOWN + sb.STROKE + sb.EP_H + 60], "g": "fix"},
        ],
        "chk": chk,
    }
    tpl = (HERE / "station_template.html").read_text(encoding="utf-8")
    html = tpl.replace("__DATA__", json.dumps(data, ensure_ascii=False))
    for k, val in {
        "__GAP__": f"{chk['바닥판 밑 ↔ 팩 윗면']:.1f}", "__TIPGAP__": f"{sb.TIP_GAP:.1f}",
        "__EPGAP__": f"{chk['끝판 아랫면 ↔ 팩 윗면']:.1f}", "__WALLH__": f"{sb.WALL_H:.0f}",
        "__PX__": f"{sb.PROBE_X:.0f}", "__PM__": f"{chk['+ ↔ − 금속']:.1f}",
        "__EPM__": f"{min(chk['접점+ 금속 ↔ 끝판'], chk['접점− 금속 ↔ 끝판']):.1f}",
        "__BM__": f"{min(chk['접점+ 금속 ↔ 볼트'], chk['접점− 금속 ↔ 볼트']):.1f}",
        "__VOL__": f"{chk['브래킷 부피 cm3']:.1f}", "__TIME__": TIME, "__GRAM__": gram, "__ADJ__": chk["나사 끝 ↔ 접점 뒷면 (조절 범위)"],
        "__PLUGGAP__": f"{chk['올라감: 플러그 ↔ 실린더 본체']:.1f}", "__UPGAP__": f"{chk['올라감: 스프링 끝 ↔ 팩 윗면']:.0f}",
    }.items():
        html = html.replace(k, val)
    out = HERE / "측정스테이션_브래킷_보기.html"
    out.write_text(html, encoding="utf-8")
    print(out, round(out.stat().st_size / 1024), "KB")


if __name__ == "__main__":
    main()
