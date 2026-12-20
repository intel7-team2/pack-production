from line_sim import *
def go(files,q):
    s=Plant(files); s.where={}; s.tasks.append(s.pack("A",remove=4)); 
    while s.where.get("A")!="VT>R3": s.scan()
    s.run(3); m=s.ps["120"].m
    before=m["B200"]; m["X103"]=1; s.run(.5); m["X103"]=0; s.run(2); m["X102"]=1; s.run(.5); m["X102"]=0; s.run(1)
    s.tasks.append(s.pack("B",**q)); s.run(90); return before,m["M101"],s.r3,s.log
if __name__=="__main__":
    b={k:f"../{n}.csv" for k,n in(("150","B_150"),("110","B_110"),("120","B_120"),("130","B_130"),("140","B_140"))}
    for nm,f in(("NOW",{}),("A+B",b)):
        for q in({},dict(volt=2),dict(v1=0),dict(v1=0,miss=1)): print(nm,q,go(f,q))
