"""Random streams of ../sim/stream.py with some packs whose lid vision 2 rejects (lid = 0).
With rng_130 (R2 NG -> RETRY-NG) they must go to 103, every other pack to its own box as before.
The same streams on the .130 without the change send them to 102 (check that the sim sees the difference)."""
import collections, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__)); SIM = os.path.join(HERE, "..", "sim"); sys.path.insert(0, SIM)
from multiprocessing import Pool
import stream, line_sim
FILES = {"150": "../B_150.csv", "140": "../B_140.csv", "120": "../B_120.csv", "110": "auto_110.csv"}
SETS = {"before": "../cells/base/130_B_reverse_noX104.csv", "rng": "rng_130.csv"}
class Plant(line_sim.Plant):
    f130 = None
    def __init__(self, _f): super().__init__({**{k: os.path.join(HERE, v) for k, v in FILES.items()}, "130": os.path.join(HERE, self.f130)})
def one(which, seed):
    os.chdir(SIM); Plant.f130 = SETS[which]; stream.Plant = Plant
    s, plan, want, gone, stop, par = stream.build("B", seed); r = random.Random(seed * 13 + 5); lidng = []
    for _, n, kw in plan:
        if kw["v1"] and not kw["miss"] and r.random() < .35:
            kw["lid"] = 0; lidng.append(n); want[n] = 103 if which == "rng" else 102
    for _ in stream.steps(s, plan, stop, plan[-1][0] + 600): pass
    got = dict(s.r3); wrong = {n: (want[n], got[n]) for n in got if got[n] != want[n]}
    lost = [n for n in want if n not in got and n not in gone and n not in s.cleared]
    return which, seed, len(got), lidng, wrong, lost, bool(gone), bool(stop)
if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    with Pool() as p: res = p.starmap(one, [(w, i) for w in SETS for i in range(n)], chunksize=2)
    c = collections.Counter()
    for w, i, k, lidng, wrong, lost, g, st in res:
        c[w, "packs sorted"] += k; c[w, "lid-NG packs"] += len(lidng); c[w, "sorted to the wrong box"] += len(wrong); c[w, "never reached R3"] += len(lost)
        if wrong or lost: print(w, i, "lid NG", lidng, "wrong (want, got)", wrong, "lost", lost, "removal" if g else "", "stop" if st else "")
    for k, v in sorted(c.items()): print(*k, v, sep=" | ")
