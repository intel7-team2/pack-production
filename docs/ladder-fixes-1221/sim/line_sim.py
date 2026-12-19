import sys; from plcsim import *
class Plant:
    def __init__(s,files):
        s.ps={k:P(load(files.get(k,F[k]))) for k in F}; p=s.ps; s.t=0; s.log=[]; s.tasks=[]; s.r3=[]
        for q in p.values(): q.scan()
        for k in p: p[k].m["M101"]=1
        p["150"].m.update(X0=1,M400=1); p["130"].m.update(M420=1); p["110"].m.update(M440=1); p["120"].m.update(X0=1)
        s.lat={}
    def scan(s):
        s.t+=1; p=s.ps; p["130"].m["M465"]=s.t//10%2; p["120"].m["D804"]=s.t//5; p["120"].m["X106"]=p["120"].g("Y120")
        for q in p.values(): q.scan()
        link(p)
        for k,q in p.items():
            for d in ("M301","M304","M306","M309","M313","M314","M315","M316","M450","M517","M518","M519"):
                if q.g(d) and not s.lat.get((k,d)): s.lat[k,d]=1; s.log.append((s.t/10,k,d))
        s.tasks=[x for x in s.tasks if next(x,1) is None]
    def run(s,sec):
        for _ in range(int(sec*10)): s.scan()
    def pack(s,name,v1=1,volt=1,remove=None,travel=4):
        m={k:q.m for k,q in s.ps.items()}; g=lambda k,d:m[k].get(d,0)
        def w(sec):
            for _ in range(int(sec*10)): yield
        def until(k,d,v=1):
            while g(k,d)!=v: yield
        s.where[name]="R1"
        m["150"]["X100"]=1; yield from w(.5); m["150"]["X100"]=0; yield from w(2); m["150"]["X101"]=1
        yield from until("150","M401"); m["150"]["M402"]=1; yield from w(5); m["150"]["M403"]=1; yield from until("150","M401",0); m["150"].update(M402=0,M403=0)
        yield from w(1); m["150"]["X101"]=0; s.where[name]="R1>V1"
        if remove==1: return
        yield from w(travel); m["140"]["X102"]=1; s.where[name]="V1"; yield from until("140","M460"); m["140"]["M121"]=v1; yield from w(1); m["140"]["M461"]=1; yield from until("140","M460",0); m["140"]["M461"]=0
        yield from until("140","M501"); yield from w(1); m["140"]["X102"]=0; s.where[name]="V1>R2"
        if remove==2: return
        yield from w(travel); m["130"]["X100"]=1; s.where[name]="R2"
        if v1:
            yield from until("130","M421"); m["130"]["M422"]=1; yield from w(4); m["130"]["M422"]=0; m["130"]["M423"]=1; yield from until("130","M421",0); m["130"]["M423"]=0
            yield from until("130","M503"); yield from w(.5); m["130"]["X100"]=0; yield from w(2); m["130"]["X101"]=1; s.where[name]="V2"
            yield from until("130","M462"); m["130"]["M122"]=1; yield from w(1); m["130"]["M463"]=1; yield from w(.5); m["130"]["M463"]=0
            yield from until("130","M501"); yield from w(.6); m["130"]["X101"]=0
        else:
            yield from until("130","M501"); yield from w(.6); m["130"]["X100"]=0
        s.where[name]="R2>VT"
        if remove==3: return
        yield from w(travel); m["120"]["X101"]=1; s.where[name]="VT"
        if v1:
            yield from until("120","D800"); yield from w(1); m["120"].update(D803=volt,D802=15000); m["120"]["D801"]=g("120","D801")+1
            yield from until("120","M134"); yield from until("120","M132",0)
        while g("120","Y122") or not g("120","Y123"): yield
        yield from w(1); m["120"]["X101"]=0; s.where[name]="VT>R3"
        if remove==4: return
        yield from w(travel); m["110"]["X100"]=1; yield from until("110","M103"); m["110"]["X101"]=1; s.where[name]="R3"
        yield from until("110","M441"); s.r3.append((name,g("110","D312"))); m["110"]["M442"]=1; yield from w(5); m["110"].update(X100=0,X101=0); m["110"]["M443"]=1; yield from until("110","M441",0); m["110"].update(M442=0,M443=0); s.where[name]="done"
    where={}
def one(nm,gap,q,r,fs,kw): return case(fs,r,gap=gap[1],travel=gap[0],**kw)
def case(files,remove,gap=40,**kw):
    s=Plant(files); s.where={}; s.tasks.append(s.pack("A",remove=remove,travel=kw.get("travel",4))); s.run(gap)
    s.tasks.append(s.pack("B",**kw)); s.run(110); return dict(R3=s.r3,alarms=s.log,where=s.where)
if __name__=="__main__":
    from multiprocessing import Pool
    a={k:f"../A_{k}.csv" for k in("150","110","130")}; b={**a,**{k:f"../B_{k}.csv" for k in("120","130","140")}}
    jobs=[]
    for nm,fs in(("NOW",{}),("A+B",b)):
        for tr in(2,4,7):
            for gap in(16,20,25,30,40):
                for q,kw in(("OK",{}),("voltNG",dict(volt=2)),("visNG",dict(v1=0))):
                    for r in (0,4): jobs.append((nm,(tr,gap),q,r,fs,kw))
            for r in(1,2,3): jobs.append((nm,(tr,40),"OK",r,fs,{}))
    with Pool() as p: res=p.starmap(one,jobs)
    import collections; n=collections.Counter()
    for j,x in zip(jobs,res):
        nm,gap,q,r=j[:4]; code=dict(x["R3"]).get("B"); al=[a[1:] for a in x["alarms"]]
        a_ok=r or dict(x["R3"]).get("A")==101
        v="NG->GOOD" if q!="OK" and code==101 else "stuck, no alarm" if code is None and not al else "stuck/alarm" if code is None else "OK->NG" if (q=="OK" and code!=101) or not a_ok else "right"
        if r and not al: v+=" (removal not noticed)"
        n[nm,"removed" if r else "normal",v]+=1
        if nm=="A+B" and (v!="right") : print(*j[:4],x["R3"],al,x["where"])
    for k,v in sorted(n.items()): print(k,v)
