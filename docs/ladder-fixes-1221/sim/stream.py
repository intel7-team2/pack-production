"""Random streams: 6 packs, random verdicts, spacing and robot times, a different time on every belt, some packs taken
off by hand anywhere, .110 or .140 stopped alone for a while in some. An operator resets an alarm after 10 s.
Every pack that R3 sorts must get its own verdict; a pack nobody took must reach R3."""
import collections, random, sys
from multiprocessing import Pool
from line_sim import Plant
SETS={"NOW":{}, "B":{"150":"B","110":"B","120":"B","130":"B","140":"B"}}
def build(nm,seed):
    r=random.Random(seed); s=Plant({k:f"../{v}_{k}.csv" for k,v in SETS[nm].items()}); s.where={}; s.on={}; s.held={}; s.op={}; s.at_r3=None; s.operator=True
    s.gap=r.choice((0,2,5)); legs=[r.choice((2,4,6,8)) for _ in range(4)]; reach,r3,end=r.choice((.5,1.5,3)),r.choice((5,15,25,60)),r.choice((2,3,5,8))
    stop=(r.choice(("110","140")),r.uniform(40,200)) if r.random()<.35 else None; want={}; gone={}; plan=[]; t=0
    for i in range(6):
        q=r.choice(("ok","ok","volt","vis","miss")); rm=r.choice((1,2,3,4)) if r.random()<.15 else None; n=f"P{i}"
        want[n]=101 if q=="ok" else 103 if q=="miss" and nm=="B" else 102   # today .140 and .130 do not pass "missing cell" on
        if rm: gone[n]=rm
        plan.append((t,n,dict(v1=int(q not in("vis","miss")),miss=int(q=="miss"),volt=2 if q=="volt" else 1,remove=rm,legs=legs,reach=reach,r3=r3,end=end))); t+=r.uniform(16,45)
    return s,plan,want,gone,stop,(s.gap,legs,reach,r3,end)
def steps(s,plan,stop,end):
    plan=list(plan)
    while s.t<end*10:
        while plan and s.t>=plan[0][0]*10: _,n,kw=plan.pop(0); s.tasks.append(s.pack(n,**kw))
        if stop:                                  # one PLC alone: stop button, 45 s later start
            k,at=stop[0],stop[1]*10; off,on={"110":("X104","X103"),"140":("X101","X100")}[k]
            s.ps[k].m[off]=int(at<=s.t<at+5); s.ps[k].m[on]=int(at+450<=s.t<at+455)
        s.scan(); yield
def one(nm,seed):
    s,plan,want,gone,stop,par=build(nm,seed)
    for _ in steps(s,plan,stop,plan[-1][0]+600): pass
    got=dict(s.r3); wrong=[n for n in got if got[n]!=want[n]]; lost=[n for n in want if n not in got and n not in gone and n not in s.cleared]
    return nm,seed,len(got),wrong,lost,gone,stop,s.log,s.where,s.skipped,par
if __name__=="__main__":
    n=int(sys.argv[1]) if len(sys.argv)>1 else 60; names=sys.argv[2:] or list(SETS)
    c=collections.Counter()
    with Pool() as p:
        for nm,seed,k,wrong,lost,gone,stop,log,where,skip,par in p.starmap(one,[(nm,i) for nm in names for i in range(n)],chunksize=2):
            c[nm,"packs sorted"]+=k; c[nm,"sorted with another pack's verdict"]+=len(wrong); c[nm,"never reached R3"]+=len(lost)
            c[nm,"passed vision 1 uninspected"]+=len(skip); c[nm,"streams with a removal"]+=bool(gone); c[nm,"streams with a PLC stopped"]+=bool(stop)
            c[nm,"streams that stopped without an alarm"]+=bool(lost and not log)
            c[nm,"alarm with nothing removed or stopped"]+=bool(log and not gone and not stop)
            if nm=="B" and (wrong or lost or skip or (log and not gone and not stop)): print(seed,par,"wrong",wrong,"lost",lost,"gone",gone,"stop",stop,log,where,"skipped",skip)
    for k,v in sorted(c.items()): print(*k,v,sep=" | ")
