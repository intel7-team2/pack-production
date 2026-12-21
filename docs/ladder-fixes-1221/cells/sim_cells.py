"""Random streams of ../sim/stream.py on the 12/21 ladders, with and without the cell-count rungs.
Every pack gets 4 or 6 cells at R1 (D405); when the tester is triggered (.120 D800 = 1) D807 must be that pack's count.
Also checks that the sorting result is the same as on the ladders without the rungs.
Run in this folder: py -3 -X utf8 sim_cells.py 300"""
import collections, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__)); SIM = os.path.join(HERE, "..", "sim")
sys.path.insert(0, SIM); sys.path.insert(0, HERE)
from multiprocessing import Pool
import stream, line_sim, make

FILES = {"base": {k: os.path.join(HERE, v) for k, v in make.BASE.items()},
         "cells": {k: os.path.join(HERE, f"cells_{k}.csv") for k in make.BASE}}


class Plant(line_sim.Plant):
    files = None

    def __init__(self, _files):
        super().__init__(self.files); self.cellmap = {}; self.seen = {}

    def scan(self):
        for n, w in self.where.items():
            if w == "R1": self.ps["150"].m["D405"] = self.cellmap.get(n, 0)   # the robot writes it before DONE
        super().scan()
        if self.ps["120"].g("D800") == 1:
            for n, w in self.where.items():
                if w == "VT": self.seen.setdefault(n, self.ps["120"].g("D807"))


def one(which, seed):
    os.chdir(SIM); Plant.files = FILES[which]; stream.Plant = Plant
    s, plan, want, gone, stop, par = stream.build("B", seed)
    r = random.Random(seed * 7 + 1); s.cellmap = {n: r.choice((4, 6)) for _, n, _ in plan}
    for _ in stream.steps(s, plan, stop, plan[-1][0] + 600): pass
    got = dict(s.r3)
    bad_cells = {n: (s.cellmap[n], v) for n, v in s.seen.items() if v != s.cellmap[n]}
    return which, seed, got, s.seen, bad_cells, gone, stop


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    with Pool() as p: res = p.starmap(one, [(w, i) for w in FILES for i in range(n)], chunksize=2)
    by = {(w, i): (got, seen, bad, gone, stop) for w, i, got, seen, bad, gone, stop in res}
    c = collections.Counter()
    for i in range(n):
        got0 = by["base", i][0]; got, seen, bad, gone, stop = by["cells", i]
        c["packs measured"] += len(seen); c["4-cell packs measured"] += sum(1 for v in seen.values() if v == 4)
        c["6-cell packs measured"] += sum(1 for v in seen.values() if v == 6)
        c["measured with the wrong cell count"] += len(bad); c["streams with a removal"] += bool(gone); c["streams with a PLC stopped"] += bool(stop)
        c["streams sorted differently from the base ladders"] += got != got0
        if bad or got != got0: print(i, "bad", bad, "got", got, "base", got0, "gone", gone, "stop", stop)
    for k, v in sorted(c.items()): print(k, v, sep=" | ")
