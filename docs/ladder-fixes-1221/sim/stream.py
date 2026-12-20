"""Random streams: 6 packs, random verdicts, spacing, belt and robot times; some are taken off between .120 and R3.
Every pack that R3 sorts must get its own verdict."""
import collections, random, sys
from multiprocessing import Pool
from line_sim import Plant
SETS={"NOW":{}, "B":{"150":"A","110":"B","120":"B","130":"B","140":"B"}}
def one(nm,seed):
    r=random.Random(seed); s=Plant({k:f"../{v}_{k}.csv" for k,v in SETS[nm].items()}); s.where={}; s.on={}; s.held={}; s.at_r3=None
    want={}; gone=set(); travel,reach,r3=r.choice((2,4,6)),r.choice((.5,1.5,3)),r.choice((5,15,25))
    for i in range(6):
        q=r.choice(("ok","ok","volt","vis")); rm=4 if r.random()<.2 else None; n=f"P{i}"
        want[n]=101 if q=="ok" else 102; gone|={n} if rm else set()
        s.tasks.append(s.pack(n,v1=int(q!="vis"),volt=2 if q=="volt" else 1,remove=rm,travel=travel,reach=reach,r3=r3)); s.run(r.uniform(16,45))
    s.run(260)
    got=dict(s.r3); wrong=[n for n in got if got[n]!=want[n]]; lost=[n for n in want if n not in got and n not in gone]
    return nm,seed,len(got),wrong,lost,bool(gone),[a[1:] for a in s.log],s.where,s.skipped
if __name__=="__main__":
    n=int(sys.argv[1]) if len(sys.argv)>1 else 60
    with Pool() as p: res=p.starmap(one,[(nm,i) for nm in SETS for i in range(n)])
    c=collections.Counter()
    for nm,seed,k,wrong,lost,gone,al,where,skip in res:
        c[nm,"packs sorted"]+=k; c[nm,"passed vision 1 uninspected"]+=len(skip); c[nm,"sorted with another pack's verdict"]+=len(wrong); c[nm,"never reached R3"]+=len(lost)
        c[nm,"streams with a removal"]+=gone; c[nm,"streams that stopped without an alarm"]+=bool(lost and not al)
        if nm=="B" and (wrong or lost or skip or (al and not gone)): print(seed,wrong,lost,al,where)
    for k,v in sorted(c.items()): print(*k,v,sep=" | ")
