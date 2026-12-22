"""Checks for make.py. Run in this folder: py -3 -X utf8 sim_rack.py
1. Only the intended instructions differ from 6p_110.csv.
2. With a small servo model: M605/M606/M607 move to 3/1/2 while stopped and origin set, never while running or without
   origin; the running cycle (D720 + M720, start -> shelf 3, first pack -> shelf 1, pallet in -> next) is as before.
3. Random inputs without M606/M607: old and new ladder give the same devices every scan."""
import difflib, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE); sys.path.insert(0, os.path.join(HERE, "..", "sim"))
import plcsim
G = "U8\\G1500"
OLD, NEW = plcsim.load("../6p/6p_110.csv"), plcsim.load("rack_110.csv")
a, b = [" ".join(p) for p in OLD], [" ".join(p) for p in NEW]
diff = [x for x in difflib.ndiff(a, b) if x[0] in "+-"]
print("\n".join(diff)); assert not [x for x in diff if x[0] == "-"] and len(diff) == 10, len(diff)


class Rack:
    def __init__(s, prog, **m):
        s.p = plcsim.P(prog); s.p.m.update({"X80": 1, "M700": 1, **m}); s.at, s.left, s.y, s.starts = 3, 0, 0, []
        s.run(3)
    def run(s, n):
        for _ in range(n):
            m = s.p.m; m["X94"] = 0
            if s.left:
                s.left -= 1; m["X8C"] = int(s.left > 0); m["X94"] = int(s.left == 0)
                if not s.left: s.at = s.to
            s.p.scan()
            y = m.get("Y90", 0)
            if y and not s.y and not s.left: s.to, s.left = m[G], 20; s.starts.append(s.to)
            s.y = y
    def press(s, d, n=5):
        s.p.m[d] = 1; s.run(n); s.p.m[d] = 0; s.run(40)


r = Rack(NEW)
for d, want in (("M606", 1), ("M607", 2), ("M605", 3), ("M607", 2), ("M606", 1)):
    r.press(d); assert r.at == want and r.starts[-1] == want, (d, r.at)
r = Rack(NEW, M700=0)
for d in ("M605", "M606", "M607"): r.press(d)
assert r.starts == []
for prog in (OLD, NEW):
    r = Rack(prog); r.p.m["M606"] = 1; r.run(30); r.p.m["M606"] = 0; r.run(30)
    assert r.at == (3 if prog is OLD else 1)
    r.press("X103"); assert r.p.g("M101") and r.at == 3, "start -> shelf 3"
    n = len(r.starts)
    for d in ("M605", "M606", "M607"): r.press(d)
    assert len(r.starts) == n, "buttons while running"
    r.p.m["D720"] = 1; r.p.m["M722"] = 0; r.p.m["M720"] = 1; r.run(40); assert r.at == 2 and not r.p.g("M720"), "pendant while running"
    r.press("X102", 30); assert r.at == 3 and r.p.g("D720") == 2, "pallet in -> next shelf"
    r.press("X102", 30); assert r.at == 1 and r.p.g("D720") == 0
scans = 0
for seed in range(40):
    q = random.Random(seed); ps = [Rack(OLD), Rack(NEW)]
    ins = ["X100", "X101", "X102", "X103", "X104", "X88", "B300", "B30C", "B30D", "B30F", "M440", "M442", "M443", "M444", "M601", "M602", "M604", "M605", "M141", "M285", "B12D", "B308", "B409", "B51E", "B606"]
    for _ in range(400):
        d, v = q.choice(ins), q.randrange(2)
        for x in ps: x.p.m[d] = v; x.run(2)
        scans += 2
        A, B = ps[0].p.m, ps[1].p.m
        assert {k: v for k, v in A.items() if v} == {k: v for k, v in B.items() if v}, (seed, d)
print("rack_110: OK,", scans, "random scans equal")
