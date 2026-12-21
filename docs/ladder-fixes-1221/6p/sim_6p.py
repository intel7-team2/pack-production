"""Checks for the 6P rungs (make.py). Run in this folder: py -3 -X utf8 sim_6p.py 300
1. .150 alone: no 4P/6P select = no start + M614; select only while stopped; M141 clears M614.
2. Random streams of ../sim/stream.py (removals, a PLC stopped alone) with 4 or 6 cells per pack (D405 at R1),
   on the 12/21 ladders and on the 6P ladders: every pack R3 gets must have the same verdict, +10 if it has 6 cells."""
import collections, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__)); SIM = os.path.join(HERE, "..", "sim"); CELLS = os.path.join(HERE, "..", "cells")
sys.path.insert(0, SIM); sys.path.insert(0, CELLS)
from multiprocessing import Pool
import plcsim, stream, line_sim, sim_cells

K = ("150", "140", "130", "120", "110")
FILES = {"base": {k: os.path.join(CELLS, f"cells_{k}.csv") for k in K},
         "6p": {k: os.path.join(HERE if k in ("150", "120", "110") else CELLS, f"{'6p' if k in ('150', '120', '110') else 'cells'}_{k}.csv") for k in K}}


def check_150():
    p = plcsim.P(plcsim.load(FILES["6p"]["150"])); bad = []
    def press(d, n=3):
        p.m[d] = 1
        for _ in range(n): p.scan()
        p.m[d] = 0
        for _ in range(n): p.scan()
    def want(what, **kv):
        got = {d: p.g(d) for d in kv}
        if got != kv: bad.append((what, got, kv))
    for _ in range(3): p.scan()
    want("power on", M101=0, M612=0, M613=0, M614=0)
    press("X103"); want("start without select", M101=0, M614=1)
    press("B150"); want("line start (.110) without select", M101=0, M614=1)
    press("M141"); want("alarm reset", M614=0)
    press("M610"); want("4P", M612=1, M613=0)
    press("X103"); want("start 4P", M101=1, M614=0)
    press("M611"); want("6P while running: no change", M612=1, M613=0, M101=1)
    press("X104"); want("stop", M101=0)
    press("M611"); want("6P while stopped", M612=0, M613=1)
    press("B150"); want("line start 6P", M101=1, M614=0)
    press("M610"); want("4P while running: no change", M612=0, M613=1)
    press("B151"); press("M610"); press("X103"); want("back to 4P", M101=1, M612=1, M613=0)
    return bad


class Plant(sim_cells.Plant):
    pass


def one(which, seed):
    os.chdir(SIM); Plant.files = FILES[which]; stream.Plant = Plant
    s, plan, want, gone, stop, par = stream.build("B", seed)
    r = random.Random(seed * 7 + 1); s.cellmap = {n: r.choice((4, 6)) for _, n, _ in plan}
    for _ in stream.steps(s, plan, stop, plan[-1][0] + 600): pass
    return which, seed, dict(s.r3), s.cellmap, gone, stop


if __name__ == "__main__":
    bad = check_150()
    print(".150 select / start:", "OK" if not bad else bad)
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    with Pool() as p: res = p.starmap(one, [(w, i) for w in FILES for i in range(n)], chunksize=2)
    by = {(w, i): (got, cm, gone, stop) for w, i, got, cm, gone, stop in res}
    c = collections.Counter()
    for i in range(n):
        got0, cm, _, _ = by["base", i]; got, _, gone, stop = by["6p", i]
        exp = {k: v + 10 if cm[k] == 6 and v in (101, 102, 103) else v for k, v in got0.items()}
        c["packs sorted"] += len(got); c["6-cell packs sorted"] += sum(1 for k in got if cm[k] == 6)
        for v in got.values(): c[f"D312 = {v}"] += 1
        c["streams with a removal"] += bool(gone); c["streams with a PLC stopped"] += bool(stop)
        c["streams not matching 12/21 verdict (+10 for 6 cells)"] += got != exp
        if got != exp: print(i, "got", got, "want", exp, "cells", cm, "gone", gone, "stop", stop)
    for k, v in sorted(c.items()): print(k, v, sep=" | ")
