"""Rework (201) on the whole line, final write set (../cells/cells_*.csv), empty line.
The R3 robot is modelled the way r3_gripper.py answers: START M441 with D312 = 201 -> BUSY M442 -> DONE M443 -> both off once START drops.
Checks: auto (M286) and manual (M285) start, robot START reaches the robot, after DONE all four belts .120~.150 reverse (Y124),
the pallet at .150 X101 -> B206 -> .110 B606 stops all of them; no pallet in 90 s -> M451; robot ERROR -> no reverse."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); SIM = os.path.join(HERE, "..", "sim"); sys.path.insert(0, SIM); os.chdir(SIM)
import line_sim
FILES = {k: os.path.join(HERE, "..", "cells", f"cells_{k}.csv") for k in ("150", "140", "130", "120", "110")}
REV = ("120", "130", "140", "150")
def line():
    s = line_sim.Plant(FILES); s.run(2); return s, s.ps
def rev(p): return {k: p[k].g("Y124") for k in REV}
def robot(s, p, error=False, sec=5):
    """Wait for START, answer like the robot. Returns D312 seen at START."""
    m = p["110"].m
    for _ in range(600):
        if p["110"].g("M441"): break
        s.scan()
    else: return None
    job = p["110"].g("D312"); m["M442"] = 1; s.run(sec)
    if error: m["M444"] = 1; m["M442"] = 0; s.run(2); return job
    m["M443"] = 1
    for _ in range(50):
        s.scan()
        if not p["110"].g("M441"): break
    m["M442"] = m["M443"] = 0; s.run(.5); return job
ok = lambda c, t: print(("ok   " if c else "FAIL ") + t) or c
res = []
# 1. auto: box has 1, M286 on, empty line -> starts after 20 s
s, p = line(); p["110"].m.update(D165=1, M286=1); s.run(15)
res += [ok(not p["110"].g("M471"), "auto: nothing before 20 s")]
job = robot(s, p)
res += [ok(job == 201, f"auto: robot gets START with D312 = 201 (got {job})")]
r = rev(p); res += [ok(all(r.values()), f"after DONE: reverse Y124 on .120 .130 .140 .150 {r}")]
res += [ok(p["110"].g("D312") == 0 and not p["110"].g("M471"), "after DONE: D312 = 0, job cleared")]
s.run(20); r = rev(p); res += [ok(all(r.values()), f"20 s later still reversing {r}")]
p["150"].m["X101"] = 1; s.run(1); p["150"].m["X101"] = 0; s.run(2)
r = rev(p); res += [ok(not any(r.values()) and not p["110"].g("M470"), f"pallet at .150 X101: reverse off everywhere {r}, M470 off")]
res += [ok(not p["110"].g("M451"), "no M451 alarm")]
p["110"].m.update(D165=0); s.run(30); res += [ok(not p["110"].g("M471"), "box now empty: no new start")]
# 2. manual M285, M286 off
s, p = line(); p["110"].m.update(D165=1, M286=0); s.run(25)
res += [ok(not p["110"].g("M471"), "M286 off: no auto start")]
p["110"].m["M285"] = 1; s.run(.3); p["110"].m["M285"] = 0
job = robot(s, p); res += [ok(job == 201 and all(rev(p).values()), f"manual M285: START 201 -> DONE -> reverse {rev(p)}")]
# 3. no pallet reaches R1 in 90 s -> M451, reverse off
s.run(92); res += [ok(p["110"].g("M451") and not any(rev(p).values()), f"no pallet 90 s: M451 on, reverse off {rev(p)}")]
# 4. robot ERROR during 201 -> no reverse
s, p = line(); p["110"].m.update(D165=1, M286=1); job = robot(s, p, error=True)
res += [ok(job == 201 and not any(rev(p).values()) and not p["110"].g("M470"), f"robot ERROR: no reverse {rev(p)}")]
print("all ok" if all(res) else "SOME FAILED")
