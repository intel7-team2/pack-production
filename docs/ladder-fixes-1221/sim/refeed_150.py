""".150 on its own: a refeed housing comes back by the reverse belt, R1 fills it, then it has to leave forward.
Run: py -3 refeed_150.py [ladder csv]   (default ../cells/cells_150.csv)"""
import sys
from plcsim import P, load
SRC = sys.argv[1] if len(sys.argv) > 1 else "../cells/cells_150.csv"
def run(p, sec, **kw):
    p.m.update(kw); on = 0
    for _ in range(int(sec * 10)): p.scan(); on += p.g("Y120")
    return on / 10                                   # s the forward belt ran
def refeed(next_housing=False):
    p = P(load(SRC)); p.scan(); p.m.update(M612=1); run(p, .3, X103=1); run(p, .3, X103=0)
    p.m.update(X0=0, M400=1)
    run(p, 1, X100=1); run(p, 15, X100=0)            # an earlier housing went by; then the belt is empty > 10 s
    assert not p.g("M205"), "M205 should be off on an empty belt"
    run(p, 1, B15D=1); assert p.g("Y124"), "reverse belt"
    run(p, .5, X101=1); run(p, .2, B15D=0)           # it arrives; .110 stops the reverse (B206 -> B606)
    assert p.g("M202") and p.g("Y20") and not p.g("Y124")
    run(p, 1, X0=1); assert p.g("M401"), "R1 START"
    run(p, .3, M402=1); run(p, 5); run(p, .3, M403=1); run(p, .5, M402=0, M403=0)   # R1 fills the empty slots, DONE
    if next_housing: run(p, .5, X100=1); run(p, .5, X100=0)                          # somebody put the next housing on the entry
    run(p, .5, B15E=1)                               # vision 1 is empty
    assert not p.g("Y20"), "stopper down"
    belt = run(p, 3, X0=0, X101=0)                   # the pack leaves the stopper
    return belt
for nh in (True, False):
    b = refeed(nh)
    print(f"{'다음 하우징 있음' if nh else '다음 하우징 없음'}: DONE 뒤 정방향 벨트 {b:.1f}초 / 3초", "-> 나감" if b > 2 else "-> 스토퍼 앞에 멈춤")
