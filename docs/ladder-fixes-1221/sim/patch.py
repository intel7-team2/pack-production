"""Insert rungs into GX Works2 ladder CSV exports. Keeps the format, renumbers steps."""
from plcsim import F
def size(op,arg):
    if op in('LDP','ANDP','ORP','LDF','ORF','ANDF'): return 2
    if op=='OUT' and arg[0]=='T': return 4
    if op=='RST' and arg[0]=='T': return 4
    if op[-1] in '=<>' : return 3
    return {'MOV':2,'MOVP':2,'DMOV':3}.get(op,1)
def row(step,stmt='',op='',arg=''): return '\t'.join(f'"{x}"' for x in(step,stmt,op,arg,'','',''))
def cells(l): return [x.strip('"') for x in l.split('\t')]
def build(src,edits):
    """edits: (anchor lines 'OP ARG' list that must match once, 'after'|'replace', new lines)"""
    L=open(src,'rb').read().decode('utf-16').split('\r\n'); H,B=L[:3],L[3:]; SRC=list(B)
    def key(l):
        c=cells(l)+['']*7; return (c[2]+' '+c[3]).strip()
    for anchor,how,new in edits:
        n=len(anchor); hits=[i for i in range(len(B)) if [key(x) for x in B[i:i+n]]==anchor]
        assert len(hits)==1,(anchor,hits); i=hits[0]
        rows=[]
        for s in new:
            if s.startswith('K') : rows.append(('', '', '', s))
            elif s.startswith('D') and rows and rows[-1][2] in('MOV','MOVP'): rows.append(('','','',s))
            else:
                p=s.split(); rows.append(('x','',p[0],p[1] if len(p)>1 else ''))
        rows=[row(*r) for r in rows]
        B[i:i+n]={'after':B[i:i+n]+rows,'before':rows+B[i:i+n],'replace':rows}[how]
    orig=[l for l in SRC if cells(l)[0]!='']
    delta={l:int(cells(m)[0])-int(cells(l)[0]) for l,m in zip(orig,orig[1:])}   # step numbers make every row unique
    out=[]; step=0
    for l in B:
        c=cells(l)
        if len(c)<7 or c[0]=='': out.append(l); continue
        d=delta.get(l) if c[0]!='x' else size(c[2],c[3])
        c[0]=str(step); out.append('\t'.join(f'"{x}"' for x in c)); step+=d or 0
    return '\r\n'.join(H+out)
A={
"150":[(["OUT Y125"],'after',["LDI M101","OR M404","ANI M402","OUT M203"]),
       (["LD X104","RST M304","RST M301"],'replace',["LD X104","OR M141","RST M304","RST M301"])],
"110":[(["OUT Y125"],'after',["LDI M101","OR M444","ANI M442","OUT M266"])],
"130":[(["LDI M101","ANI M422","ANI M300","OUT M244"],'replace',["LDI M101","OR M424","ANI M422","ANI M300","OUT M244"])],
}
Bx={
"140":[(["RST M520","RST M526","MOV K1","D700"],'after',
        ["LD M520","AND M101","AND= D700","K0","ANI M505","OUT T13","K200","LD T13","SET M518","RST M520"]),
       # M527: R1 sent a pack while this station was busy. M528: the pack in step 4 is past X102, so X102 on again = the next pack
       (["LD= D700","K0","AND M101","AND B140","ANI M521","ANI M102","ANI B14D","SET M520"],'replace',
        ["LDP M521","ORI M101","RST M527","LD<> D700","K0","AND M101","AND B140","SET M527",
         "LD= D700","K4","AND M101","ANI M521","OUT T14","K5","LD T14","SET M528","LD<> D700","K4","ORI M101","RST M528",
         "LD= D700","K0","AND M101","LD B140","OR M527","ANB","ANI M521","ANI M102","ANI B14D","SET M520","RST M527"]),
       (["AND= D700","K4","AND M101","AND T3","ANI M521","OUT T4","K5"],'replace',
        ["AND= D700","K4","AND M101","AND T3","LDI M521","OR M528","ANB","OUT T4","K5"]),
       (["ANI M505","AND M521","MOV K3","D700"],'replace',["ANI M505","AND M521","ANI M528","MOV K3","D700"]),
       (["LD= D700","K0","ANI B141","ANI M505","ORB"],'after',["LD M528","AND M521","ORB"])],
"130":A["130"]+[(["LD T5","OR T13"],'before',["LD= D710","K8","AND M101","ANI M505","ANI M300","OUT T17","K200","LD T17","SET M517","MOV K0","D710"])],
"110":A["110"]+[
       (["LDP B300","MOVP K0","D312","LDP B300","AND B30C","MOVP K101","D312","LDP B300","AND B30D","MOVP K102","D312","LD M101","ANDP X100","SET M102"],'replace',
        ["LDP B300","MOVP K0","D724","LDP B300","AND B30C","MOVP K101","D724","LDP B300","AND B30D","MOVP K102","D724",
         "LD M101","AND X100","ANI M102","SET M102","MOVP D724","D312","MOVP K0","D724"]),
       (["LD M470","OUT B22D"],'before',["LD M102","OUT B22E"])],
"120":[(["LD T3","BKRST M130","K5","SET M136"],'replace',["LDI M136","ANI B200","ANI B123","OUT T8","K5","LD T3","AND T8","ANI B12E","BKRST M130","K5","SET M136"]),
       (["RST M139","MPP","OUT B200"],'after',["LD M136","ANI B123","ANI B12E","AND M101","OUT T6","K300","LD T6","SET M316","RST M136","LD T6","AND M138","AND M127","BKRST M130","K5","RST M135","RST M139","RST M138","RST M127"]),
       (["LD M138","ANDP M130","SET M136"],'replace',["LD M138","ANDP M130","AND M136","SET M316","LD M138","ANDP M130","RST M136","SET M126","LD M126","AND T8","ANI B12E","SET M136","SET M127","RST M126"]),
       (["LD M130","AND Y123","ANI M138","OUT Y122"],'replace',["LD M130","AND Y123","LDI M138","OR B12E","ANB","OUT Y122"]),
       (["RST M138","SET M300"],'replace',["RST M138","RST M126","RST M127","SET M300"]),
       (["LD M138","AND B123","INCP D103"],'replace',["LD M138","AND M127","AND B123","RST M127","INCP D103"]),
       (["OR M141","RST M313"],'after',["RST M316"]),
       (["OR M313","OR M314"],'after',["OR M316"])],
}

import sys,os
OUT={"A_110":("110",A),"A_130":("130",A),"A_150":("150",A),"B_110":("110",Bx),"B_120":("120",Bx),"B_130":("130",Bx),"B_140":("140",Bx)}
if __name__=="__main__":
    # the renumbering must reproduce every original file exactly
    for k in F: assert build(F[k],[])==open(F[k],'rb').read().decode('utf-16'),k
    for n,(k,e) in OUT.items():
        t=build(F[k],e[k]); open(f"../{n}.csv","wb").write(b"\xff\xfe"+t.encode("utf-16-le")); print(n,t.count("\r\n"))
