"""Tiny Q-series list interpreter: enough for the five pack-line ladders. One scan = 0.1 s."""
import re
R="../../../PLC(R1~R3)/"
F={"150":R+"R1/192.168.3.150/2026-12-20/PLC_150_1220.csv","140":R+"R2/192.168.3.140/2026-12-18/PLC_140_1218.csv",
"130":R+"R2/192.168.3.130/2026-12-18/PLC_130_1218.csv","120":R+"R3/192.168.3.120/2026-12-20/PLC_120_1220.csv",
"110":R+"R3/192.168.3.110/2026-12-20/PLC_110_1220.csv"}
OPS=set("LD LDI LDP LDF AND ANI ANDP ANDF OR ORI ORP ORF ANB ORB INV MPS MRD MPP OUT SET RST BKRST MOV MOVP DMOV INC INCP + - END".split())
def load(path):
    t=open(path,'rb').read().decode('utf-16'); prog=[]
    for l in t.splitlines()[3:]:
        c=[x.strip('"') for x in l.split('\t')]+['']*4
        op,arg=c[2],c[3]
        if op: prog.append([op]+([arg] if arg else []))
        elif arg: prog[-1].append(arg)
    for p in prog:
        assert p[0] in OPS or re.match(r'(LD|AND|OR)(=|<>|>=|<=|>|<)$',p[0]),p
    return prog
class P:
    def __init__(s,prog): s.prog=prog; s.m={}; s.t={}; s.edge={}
    def g(s,d):
        if d[0]=='K': return int(d[1:])
        return s.m.get(d,0)
    def scan(s):
        st=[]; mp=[]; acc=None
        for i,p in enumerate(s.prog):
            o=p[0]
            def con(n,d):
                v=bool(s.g(d))
                if n.endswith('I') : return not v
                if n[-1] in 'PF' and n not in('P','F'):
                    old=s.edge.get(i,v); s.edge[i]=v
                    return (v and not old) if n[-1]=='P' else (old and not v)
                return v
            c=re.match(r'(LD|AND|OR)(=|<>|>=|<=|>|<)$',o)
            if c:
                a,b=s.g(p[1]),s.g(p[2]); v={'=':a==b,'<>':a!=b,'>=':a>=b,'<=':a<=b,'>':a>b,'<':a<b}[c[2]]
                if c[1]=='LD': st.append(v)
                elif c[1]=='AND': st[-1]=st[-1] and v
                else: st[-1]=st[-1] or v
            elif o in('LD','LDI','LDP','LDF'):
                if s.prog[i-1][0] in('OUT','SET','RST','MOV','MOVP','DMOV','INC','INCP','+','-','BKRST','LD') and s.prog[i-1][0]!='LD': st=[]
                st.append(con(o,p[1]))
            elif o in('AND','ANI','ANDP','ANDF'): v=con({'ANI':'xI','AND':'x'}.get(o,o),p[1]); st[-1]=st[-1] and v
            elif o in('OR','ORI','ORP','ORF'): v=con({'OR':'x'}.get(o,o),p[1]); st[-1]=st[-1] or v
            elif o=='ANB': b=st.pop(); st[-1]=st[-1] and b
            elif o=='ORB': b=st.pop(); st[-1]=st[-1] or b
            elif o=='INV': st[-1]=not st[-1]
            elif o=='MPS': mp.append(st[-1])
            elif o=='MRD': st=[mp[-1]]
            elif o=='MPP': st=[mp.pop()]
            elif o=='END': pass
            else:
                x=st[-1]; n=len(p)>1 and p[1]
                if o=='OUT' and n[0]=='T' :
                    s.t[n]=s.t.get(n,0)+1 if x else 0; s.m[n]=int(s.t[n]>int(p[2][1:]))
                elif o=='OUT': s.m[n]=int(x)
                elif o=='SET':
                    if x: s.m[n]=1
                elif o=='RST':
                    if x: s.m[n]=0; s.t[n]=0
                elif o=='BKRST':
                    if x:
                        for k in range(int(p[2][1:])): s.m[n[0]+str(int(n[1:])+k)]=0
                else:
                    if o.endswith('P') : old=s.edge.get(i,False); s.edge[i]=x; x=x and not old
                    if x:
                        if 'MOV' in o: s.m[p[2]]=s.g(p[1])
                        elif 'INC' in o: s.m[n]=s.g(n)+1
                        elif o=='+': s.m[p[3]]=s.g(p[1])+s.g(p[2])
                        elif o=='-': s.m[p[3]]=s.g(p[2])-s.g(p[1]) if False else s.g(p[1])-s.g(p[2])
# link: every PLC's B relays are seen by all; .1x0 own outputs B2xx appear in .110 as B3xx..B7xx, and .110's B22x..B26x as B1xx
HUBN={"120":"3","130":"4","140":"5","150":"6"}
def link(ps):
    m=ps["110"].m
    for k,p in ps.items():
        if k=="110": continue
        for d,v in list(p.m.items()):
            if re.match(r'B2[01][0-9A-F]$',d): m['B'+HUBN[k]+d[2:]]=v
        z=hex(int(HUBN[k])-1)[2:].upper()     # .120 reads B22x, .130 B23x, .140 B24x, .150 B25x as B12x..? see table
        for d,v in list(m.items()):
            if re.match('B2'+z+'[0-9A-F]$',d): p.m['B1'+{'2':'2','3':'3','4':'4','5':'5'}[z]+d[3]]=v
