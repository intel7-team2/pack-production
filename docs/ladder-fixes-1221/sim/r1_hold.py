"""B_150 on its own: R1 holding a finished pack, then stop/start, a flickering sensor and the manual release."""
from plcsim import P, load
def r1(ready=1):
    p=P(load("../B_150.csv")); p.scan(); p.m["X103"]=1; p.scan(); p.m.update(X103=0,X0=1,M400=ready); return p
def run(p,sec,**kw):
    p.m.update(kw); seen=set()
    for _ in range(int(sec*10)): p.scan(); seen|={d for d in("M401","B203") if p.g(d)}
    return seen
def held():
    p=r1(); run(p,1,X101=1); run(p,1); assert p.g("M401"); run(p,.2,M402=1); run(p,.3,M403=1); assert not p.g("M401"); run(p,1,M402=0,M403=0); assert p.g("M207") and p.g("Y20"); return p
p=held(); assert not run(p,20); assert run(p,2,B15E=1)=={"B203"} and not p.g("Y20"); print("held until V1 is empty, then released once: ok")
p=held(); run(p,.3,X104=1); run(p,5,X104=0); a=run(p,.3,X103=1); a|=run(p,3,X103=0)|run(p,.3,X101=0)|run(p,3,X101=1); assert not a and p.g("M207"); assert run(p,2,B15E=1)=={"B203"}; print("stop, start, sensor flicker: no START on the full housing, still released: ok")
p=r1(0); run(p,2,X101=1); run(p,.3,X107=1); assert not run(p,5,X107=0); assert run(p,2,B15E=1)=={"B203"}; print("manual release waits for V1: ok")
p=r1(1); run(p,2,X101=1); assert "B203" not in run(p,1,X107=1,B15E=1) and p.g("M202"); print("manual release with the robot READY does nothing: ok")
