"""The .110 auto rework on its own: starts after 20 s empty, not while any condition is missing; manual M285 too."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "sim"))
from plcsim import P, load
F = os.path.join(HERE, "auto_110.csv")
OK = dict(M440=1, B308=1, B409=1, B51E=1, D165=1, M286=1)
def plc(**kw):
    p = P(load(F)); p.scan(); p.m["X103"] = 1; p.scan(); p.m["X103"] = 0; p.scan(); assert p.g("M101"), "not running"
    p.m.update({**OK, **kw}); return p
def run(p, sec, **kw):
    p.m.update(kw)
    for _ in range(int(sec * 10)): p.scan()
def starts(**kw):
    p = plc(**kw); run(p, 25); return p.g("M471") and p.g("D312") == 201
p = plc(); run(p, 15); assert not p.g("M471"), "started before 20 s"; run(p, 6); assert p.g("M471") and p.g("D312") == 201; print("auto: starts after 20 s empty, D312 = 201: ok")
for k, v in dict(M286=0, D165=0, B409=0, B51E=0, B308=0, B60C=1, M102=1, M440=0, M444=1, M451=1).items():
    assert not starts(**{k: v}), k
print("auto: not with M286 off, box empty, .130/.140/.120 busy, housing at R1, pack at R3, robot not ready / error, M451: ok")
p = plc(M286=0); run(p, 1); run(p, .3, M285=1); assert p.g("M471"), "manual"; print("manual M285 starts at once: ok")
p = plc(M286=0, D165=0); run(p, 1); run(p, .3, M285=1); assert not p.g("M471"); print("manual M285 with the box empty: nothing (no robot error 6): ok")
p = plc(); run(p, 21); run(p, 2, M442=1); run(p, .3, M443=1); run(p, 1, M442=0, M443=0)
assert p.g("M470") and not p.g("M471") and p.g("D312") == 0 and p.g("B22D") and p.g("B25D"); print("after DONE: reverse M470, D312 = 0: ok")
run(p, 25, D165=0, B51E=0, B409=0); assert not p.g("M471"); run(p, .5, B606=1); assert not p.g("M470"); print("R1 reached (B606): reverse off, no new start: ok")
