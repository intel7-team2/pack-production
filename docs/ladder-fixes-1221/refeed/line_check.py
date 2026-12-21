"""Random streams of ../sim/stream.py with the auto rework on (M286 = 1, D165 = 1). Where are the packs when it starts?
It must start only when no pack is anywhere between R1 and R3. Also: with it off, the sorting is the same as the final C."""
import collections, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); SIM = os.path.join(HERE, "..", "sim"); sys.path.insert(0, SIM)
from multiprocessing import Pool
import stream, line_sim
BASE = {"150": "../B_150.csv", "140": "../B_140.csv", "130": "../cells/base/130_B_reverse_noX104.csv", "120": "../B_120.csv"}
class Plant(line_sim.Plant):
    f110 = None; auto = 0
    def __init__(self, _f):
        super().__init__({**{k: os.path.join(HERE, v) for k, v in BASE.items()}, "110": os.path.join(HERE, self.f110)})
        self.fired = None
    def scan(self):
        m = self.ps["110"].m
        if self.auto: m.update(M286=1, D165=1)
        super().scan()
        if self.auto and m.get("M471") and self.fired is None:
            self.fired = (self.t / 10, {n: w for n, w in self.where.items() if w not in ("sorted", "done", "cleared")})
            m["M471"] = 0; m["D312"] = 0; m["M286"] = 0; self.auto = 0      # note it, then let the stream go on as normal
def one(f110, auto, seed):
    os.chdir(SIM); Plant.f110, Plant.auto = f110, auto; stream.Plant = Plant
    s, plan, want, gone, stop, par = stream.build("B", seed)
    for _ in stream.steps(s, plan, stop, plan[-1][0] + 600): pass
    return dict(s.r3), s.fired, gone, stop
if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    jobs = [(f, a, i) for f, a in (("../cells/base/C_110.csv", 0), ("auto_110.csv", 0), ("auto_110.csv", 1)) for i in range(n)]
    with Pool() as p: res = p.starmap(one, jobs, chunksize=2)
    R = {(j[0], j[1], j[2]): r for j, r in zip(jobs, res)}; c = collections.Counter()
    for i in range(n):
        c["sorted differently with auto off"] += R["../cells/base/C_110.csv", 0, i][0] != R["auto_110.csv", 0, i][0]
        fired = R["auto_110.csv", 1, i][1]
        if fired:
            busy = {k: v for k, v in fired[1].items() if v not in ("wait",)}
            c["auto started"] += 1; c["auto started with a pack on the line"] += bool(busy)
            if busy: print(i, "at", fired[0], "s:", busy, "gone", R["auto_110.csv", 1, i][2], "stop", R["auto_110.csv", 1, i][3])
        else: c["auto never started"] += 1
    for k, v in sorted(c.items()): print(k, v, sep=" | ")
