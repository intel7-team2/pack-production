"""
Indy7 CAD mesh for the watch pages: static/indy7_cad.bin from the studio HTML's embedded link STLs.

  python tools/make_indy7_cad.py "C:/.../Neuromeka_Indy7_1stGen_Studio.html"

The output is git-ignored: the license of the CAD parts is not confirmed. Without the file the
pages draw a plain arm. Format (little endian), 7 links in order 0..6:
  u32 vertices, u32 indices, u32 edge points | f32 pos[v*3] (mm) | f32 normal[v*3] | u32 index[i] | f32 edge[e*3]
"""
import base64
import gzip
import re
import sys
from pathlib import Path

import numpy as np

CREASE = np.cos(np.radians(32))        # smooth shading below this angle between faces
EDGE = np.cos(np.radians(38))          # outline drawn above it
MIN_LOOP = 25.0                        # mm: connected outlines shorter than this (screws, text) are left out
OUT = Path(__file__).resolve().parent.parent / "static" / "indy7_cad.bin"


def stl(raw):
    n = int(np.frombuffer(raw, "<u4", 1, 80)[0])
    d = np.frombuffer(raw, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), n, 84)
    return d["v"].astype(float) * 1000.0


def link(raw):
    tri = stl(raw)
    key, inv = np.unique(np.round(tri.reshape(-1, 3), 2), axis=0, return_inverse=True)
    f = inv.reshape(-1, 3)
    f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])]
    fn = np.cross(key[f[:, 1]] - key[f[:, 0]], key[f[:, 2]] - key[f[:, 0]])
    area = np.linalg.norm(fn, axis=1)
    f, fn, area = f[area > 1e-6], fn[area > 1e-6], area[area > 1e-6]
    un = fn / area[:, None]
    # shading normals: average the neighbouring faces within the crease angle
    at = [[] for _ in range(len(key))]
    for i, t in enumerate(f):
        for v in t:
            at[v].append(i)
    normals = np.empty((len(f), 3, 3))
    for i, t in enumerate(f):
        for c, v in enumerate(t):
            nb = np.array(at[v])
            nb = nb[un[nb] @ un[i] >= CREASE]
            s = fn[nb].sum(0)
            normals[i, c] = s / (np.linalg.norm(s) or 1)
    pn = np.hstack([key[f].reshape(-1, 3), np.round(normals.reshape(-1, 3), 2)])
    uv, idx = np.unique(pn, axis=0, return_inverse=True)
    # outlines: edges between two faces that meet at an angle
    ed = {}
    for i, t in enumerate(f):
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            ed.setdefault((min(a, b), max(a, b)), []).append(i)
    sharp = [e for e, fs in ed.items() if len(fs) == 2 and un[fs[0]] @ un[fs[1]] < EDGE]
    parent = {}

    def root(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for a, b in sharp:
        parent[root(a)] = root(b)
    box = {}
    for a, b in sharp:
        box.setdefault(root(a), []).extend((a, b))
    keep = {r for r, vs in box.items() if np.ptp(key[vs], axis=0).max() >= MIN_LOOP}
    sharp = [e for e in sharp if root(e[0]) in keep]
    ep = key[np.array(sharp, int).reshape(-1)] if sharp else np.empty((0, 3))
    return uv[:, :3], uv[:, 3:], idx.reshape(-1), ep


def main():
    s = Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace")
    blobs = dict(re.findall(r'"(link\d)":\s*"([A-Za-z0-9+/=]{400,})"', s))
    out = b""
    for i in range(7):
        p, n, idx, e = link(gzip.decompress(base64.b64decode(blobs[f"link{i}"])))
        print(f"link{i}: {len(p)} vertices, {len(idx) // 3} triangles, {len(e) // 2} outline edges")
        out += np.array([len(p), len(idx), len(e)], "<u4").tobytes() + p.astype("<f4").tobytes()
        out += n.astype("<f4").tobytes() + idx.astype("<u4").tobytes() + e.astype("<f4").tobytes()
    OUT.write_bytes(out)
    print(f"{OUT} {len(out) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
