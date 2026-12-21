import sys; from plcsim import *
class Plant:
    def __init__(s,files):
        s.ps={k:P(load(files.get(k,F[k]))) for k in F}; p=s.ps; s.t=0; s.log=[]; s.tasks=[]; s.r3=[]
        for q in p.values(): q.scan()
        for k in p: p[k].m["M101"]=1
        p["150"].m.update(X0=1,M400=1); p["130"].m.update(M420=1); p["110"].m.update(M440=1); p["120"].m.update(X0=1)
        s.lat={}; s.skipped=[]; s.cleared=[]
    def scan(s):
        s.t+=1; p=s.ps; p["130"].m["M465"]=p["140"].m["M465"]=s.t//10%2; p["120"].m["D804"]=s.t//5; p["120"].m["X106"]=p["120"].g("Y120")
        for q in p.values(): q.scan()
        link(p)
        for k,q in p.items():
            for d in ("M301","M304","M306","M309","M313","M314","M315","M316","M450","M517","M518","M519"):
                if q.g(d) and not s.lat.get((k,d)): s.lat[k,d]=1; s.log.append((s.t/10,k,d))
        if s.operator:                            # 10 s after an alarm somebody looks, then presses alarm reset
            for k,q in p.items():
                on=any(q.g(d) for d in ("M306","M309","M316","M450","M517","M518")); c=s.op[k]=s.op.get(k,0)+1 if on else 0
                q.m["M141"]=int(c>100)
                if not on: 
                    for d in("M306","M309","M316","M450","M517","M518"): s.lat.pop((k,d),None)
        s.tasks=[x for x in s.tasks if next(x,1) is None]
    def run(s,sec):
        for _ in range(int(sec*10)): s.scan()
    def sensor(s,k,d,by):
        """A sensor two packs can be near: on while any pack is on it."""
        n=s.on[k,d]=s.on.get((k,d),0)+by; s.ps[k].m[d]=int(n>0)
    on={}; operator=False; op={}
    def free(s,st,name):
        wait=False
        while s.held.get(st): wait=True; yield
        s.held[st]=name
        if wait:
            for _ in range(s.gap): yield          # sensor off between two queued packs, in 0.1 s; 0 = they touch
    held={}; gap=5
    def pack(s,name,v1=1,miss=0,volt=1,remove=None,travel=4,reach=0.5,r3=5,legs=None,end=3,lid=1):
        """v1 = 0 NG, miss = 1 NG only because a cell is missing; reach = s from .110 X100 to the R3 stopper (X101), r3 = s of one R3 cycle"""
        m={k:q.m for k,q in s.ps.items()}; g=lambda k,d:m[k].get(d,0)
        def w(sec):
            for _ in range(int(sec*10)): yield
        def until(k,d,v=1):
            while g(k,d)!=v: yield
        t1,t2,t3,t4=legs or (travel,)*4           # s on the belt R1>V1, V1>R2, V2>VT, VT>R3
        s.where[name]="wait"; yield from s.free("R1",name); s.where[name]="R1"
        m["150"]["X100"]=1; yield from w(.5); m["150"]["X100"]=0; yield from w(2); m["150"]["X101"]=1
        yield from until("150","M401"); m["150"]["M402"]=1; yield from w(5); m["150"]["M403"]=1; yield from until("150","M401",0); m["150"].update(M402=0,M403=0)
        for _ in range(10):                       # out of R1: stopper down and belt on
            yield
            while g("150","Y20") or not g("150","Y120"): yield
        m["150"]["X101"]=0; s.held["R1"]=None; s.where[name]="R1>V1"
        if remove==1: return
        for _ in range(int(t1*10)):           # rides the .140 belt: stands still while that belt is off
            yield
            while not g("140","Y120"): yield
        yield from s.free("V1",name); m["140"]["X102"]=1; s.where[name]="V1"; through=0
        while not g("140","M460") and through<10:   # stopper down and belt on: it runs through without a picture
            through=through+1 if g("140","Y120") and not g("140","Y20") else 0; yield
        if through<10:
            out=0; let=False
            while out<10:                         # .140 stopped and started, also while the pack leaves: it asks again
                if g("140","M460"): m["140"]["M121"]=v1; yield from w(1); m["140"]["M467"]=miss; yield; m["140"]["M461"]=1; yield from until("140","M460",0); m["140"].update(M461=0,M467=0)
                let=let or g("140","M501"); yield
                if let and not g("140","Y20") and g("140","Y120"): out+=1
        else: s.skipped.append(name)
        m["140"]["X102"]=0; s.held["V1"]=None; s.where[name]="V1>R2"
        if remove==2: return
        yield from w(t2); yield from s.free("R2",name); m["130"]["X100"]=1; s.where[name]="R2"
        while not g("130","M421") and not g("130","M501"): yield
        v1=g("130","M421")                        # from here the ladder decides: lid, or straight through as NG
        if v1:
            m["130"]["M422"]=1; yield from w(4); m["130"]["M422"]=0; m["130"]["M423"]=1; yield from until("130","M421",0); m["130"]["M423"]=0
            yield from until("130","M503"); yield from w(.5); m["130"]["X100"]=0; yield from w(2); m["130"]["X101"]=1; s.where[name]="V2"
            yield from until("130","M462"); m["130"]["M122"]=lid; yield from w(1); m["130"]["M463"]=1; yield from w(.5); m["130"]["M463"]=0
            yield from until("130","M501"); yield from w(.6); m["130"]["X101"]=0
        else:
            yield from until("130","M501"); yield from w(.6); m["130"]["X100"]=0
        s.held["R2"]=None; s.where[name]="R2>VT"
        if remove==3: return
        yield from w(t3); yield from s.free("VT",name); m["120"]["X101"]=1; s.where[name]="VT"
        if v1 and lid:
            yield from until("120","D800"); yield from w(1); m["120"].update(D803=volt,D802=15000); m["120"]["D801"]=g("120","D801")+1
            yield from until("120","M134"); yield from until("120","M132",0)
        else: yield from w(2)                     # sensor X101 to the end stopper
        for _ in range(10):                       # past X101: only with the belt on (Y123) and the end stopper down (Y28)
            yield
            while g("120","Y28") or not g("120","Y123"): yield
        m["120"]["X101"]=0; s.held["VT"]=None; s.where[name]="VT>R3"
        if remove==4: return
        def belt(sec):                            # rides the .110 belt: stands still while it is off
            for _ in range(int(sec*10)):
                yield
                while not g("110","Y123"): yield
        yield from belt(t4); s.sensor("110","X100",1); s.where[name]="R3 in"
        while s.at_r3: yield                      # the pack in front is still at the stopper: wait on the belt
        s.at_r3=name
        def sort():
            yield from until("110","M102"); yield from belt(reach); s.sensor("110","X100",-1); s.left=1; yield from until("110","M103"); m["110"]["X101"]=1; s.where[name]="R3"
            yield from until("110","M441"); s.r3.append((name,g("110","D312"))); m["110"]["M442"]=1; yield from w(r3); m["110"]["M443"]=1; yield from until("110","M441",0); m["110"].update(M442=0,M443=0); s.where[name]="sorted"
            yield from until("110","M104"); yield from w(1)
        s.left=0; began=0; x=sort()
        while next(x,1) is None:
            began|=g("110","M102")
            if began and not g("110","M101"):     # .110 stopped with a pack at R3: it stays there until the alarm, then somebody takes it off
                m["110"].update(M442=0,M443=0)
                if s.left: m["110"]["X101"]=1; yield from until("110","M450"); yield from w(5)
                s.cleared.append(name); m["110"].update(M442=0,M443=0); s.where[name]="cleared"
                if not s.left: s.sensor("110","X100",-1)
                break
            yield
        m["110"]["X101"]=0; s.at_r3=None
        if s.where[name]=="cleared": return
        s.where[name]="done"; yield from belt(end); s.sensor("110","X102",1); yield from w(1); s.sensor("110","X102",-1)   # empty carrier
    at_r3=None
    where={}
def one(nm,gap,q,r,fs,kw): return case(fs,r,gap=gap[1],travel=gap[0],reach=gap[2],r3=gap[3],**kw)
def case(files,remove,gap=40,**kw):
    s=Plant(files); s.where={}; s.on={}; s.held={}; s.tasks.append(s.pack("A",remove=remove,**{k:kw[k] for k in("travel","reach","r3") if k in kw})); s.run(gap)
    s.tasks.append(s.pack("B",**kw)); s.run(140); return dict(R3=s.r3,alarms=s.log,where=s.where,skipped=s.skipped)
if __name__=="__main__":
    from multiprocessing import Pool
    T=lambda **k:{n:f"../{v}_{n}.csv" for n,v in k.items()} 
    f=lambda t:{k:f"../{v}_{k}.csv" for k,v in t.items()}
    sets={"NOW":{}, "B":f({"150":"B","110":"B","120":"B","130":"B","140":"B"})}
    import os; sets={k:v for k,v in sets.items() if all(os.path.exists(p) for p in v.values())}
    if len(sys.argv)>1: sets={k:v for k,v in sets.items() if k==sys.argv[1]}
    jobs=[]
    for nm,fs in sets.items():
        for tr in(2,5):
          for reach in(0.5,3):
            for r3 in(5,25):
              for gap in(16,22,30,45):
                for q,kw in(("OK",{}),("voltNG",dict(volt=2)),("visNG",dict(v1=0))):
                    for r in (0,4): jobs.append((nm,(tr,gap,reach,r3),q,r,fs,kw))
          for r in(1,2,3): jobs.append((nm,(tr,40,0.5,5),"OK",r,fs,{}))
    with Pool() as p: res=p.starmap(one,jobs)
    import collections; n=collections.Counter();
    for j,x in zip(jobs,res):
        nm,gap,q,r=j[:4]; R=dict(x["R3"]); code=R.get("B"); al=[a[1:] for a in x["alarms"]]; want=101 if q=="OK" else 102
        wrong=(code not in(None,want)) or (not r and R.get("A") not in(None,101)); lost=code is None or (not r and "A" not in R)
        if x["skipped"]: n[nm,"removed" if r else "normal","a pack passed vision 1 uninspected"]+=1
        v="WRONG BOX" if wrong else ("stopped with alarm" if al else "STUCK, no alarm") if lost else "right"
        if r and not al: v+=" (removal not noticed)"
        n[nm,"removed" if r else "normal",v]+=1
        if nm=="B" and v!="right" and r in(0,4): print(*j[:4],x["R3"],al,x["where"])
    for k,v in sorted(n.items()): print(*k,v,sep=" | ")
