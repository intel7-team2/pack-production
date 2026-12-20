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
# R1 -> V1: R1 keeps a finished pack (M207) until .140 says it is empty (B21E, relayed by .110 as B25E -> B15E)
"150":A["150"]+[
       (["AND T1","AND M400","ANI M403","ANI M404","OUT M401"],'replace',["AND T1","AND M400","ANI M403","ANI M404","ANI M207","OUT M401"]),
       (["LD M101","ANDP M403","ANI M404","RST M202","RST T1","SET M204","RST M304"],'replace',
        ["LD M101","ANDP M403","ANI M404","SET M207","RST M304","LD M101","AND M207","ANI M403","AND B15E","RST M202","RST T1","SET M204","RST M304","RST M207"]),
       # manual release waits for V1 too; with the robot READY it does nothing (it used to tell .140 a pack was coming)
       (["LDP X107","ORP B152","ANB","MPS","ANI M400","RST M202","MPP","RST T1","SET M204"],'replace',["LDP X107","ORP B152","ANB","ANI M400","AND M202","SET M207"]),
       # stopped while holding a finished pack: keep it, or the robot could START on a full housing
       (["LD X104","OR B151","RST M101","RST M202","RST T1"],'replace',["LD X104","OR B151","RST M101","ANI M207","RST M202","RST T1"])],
"140":[# stopped with a pack on the way from R1: remember it, else this station would say it is empty
       (["LD M530","OR M107","OR M300","RST M101","RST M520"],'replace',["LD M530","OR M107","OR M300","RST M101"]),
       (["RST M520","RST M526","MOV K1","D700"],'after',
        ["LD M520","AND M101","ANI M102","AND= D700","K0","ANI M505","OUT T13","K200","LD T13","SET M518","RST M520",
         "LD= D700","K0","AND M101","ANI M102","ANI M518","ANI M306","ANI M520","ANI M521","ANI B14D","OUT B21E"])],
"130":A["130"]+[(["LD T5","OR T13"],'before',["LD= D710","K8","AND M101","ANI M102","ANI M505","ANI M300","OUT T17","K200","LD T17","SET M517","MOV K0","D710"])],
"110":A["110"]+[
       (["LDP B300","MOVP K0","D312","LDP B300","AND B30C","MOVP K101","D312","LDP B300","AND B30D","MOVP K102","D312","LD M101","ANDP X100","SET M102"],'replace',
        ["LDP B300","MOVP K0","D724","LDP B300","AND B30C","MOVP K101","D724","LDP B300","AND B30D","MOVP K102","D724",
         "LD M101","AND X100","ANI M102","SET M102","MOVP D724","D312","MOVP K0","D724"]),
       # started again with a pack still on the way here: run the belt for it
       (["LDI M101","AND M730","RST M730"],'after',["LDP M101","AND> D724","K0","SET M730"]),
       # an empty carrier at the end must not stop the belt under the next pack
       (["LD T20","RST M730","INCP D720"],'replace',["LD T20","AND= D724","K0","ANI M102","RST M730","LD T20","INCP D720"]),
       (["LD M470","OUT B22D"],'before',["LD M102","ORI M101","OR X101","OUT B22E","LD M101","AND X101","ANI M102","OUT T7","K50","LD T7","SET M450","LD B51E","OUT B25E"])],
# .120 sends one pack at a time: not while the last one is on its way (M136), R3 is busy or stopped (B12E), or M316 is open
"120":[(["LD M101","ANI M130","OUT B208"],'replace',["LD M101","ANI M130","ANI M136","OUT B208"]),
       (["LD T3","BKRST M130","K5","SET M136"],'replace',["LDI M136","ANI B200","ANI B123","OUT T8","K5","LD T3","AND T8","ANI B12E","ANI M316","BKRST M130","K5","SET M136"]),
       (["LD M101","ANDP B120","SET M135"],'replace',["LD M101","ANDP B120","SET M135","ANI M130","RST M138"]),
       (["ANI M135","RST M139","MPP","OUT B200"],'replace',["ANI M135","ANI M130","RST M139","MPP","OUT B200",   # M130: the next pack is already here
        "LD M136","ANI B123","ANI B12E","AND M101","OUT T6","K300","LD T6","SET M316","RST M136","LD T6","AND M138","AND M127","BKRST M130","K5","RST M135","RST M139","RST M138","RST M127"]),
       (["LD M139","ANI M132","ANI B12D","OUT Y123"],'replace',["LD M139","ANI M132","ANI B12D","LDI M138","ORI M130","OR M127","ANB","OUT Y123"]),
       (["LD M138","ANDP M130","SET M136"],'replace',["LD M138","ANDP M130","SET M126","LD M126","AND T8","ANI B12E","ANI M316","SET M136","SET M127","RST M126"]),
       (["RST M138","SET M300"],'replace',["RST M138","RST M126","RST M127","SET M300"]),
       (["LD M138","AND B123","INCP D103"],'replace',["LD M138","AND M127","AND B123","RST M127","INCP D103"]),
       (["OR M141","RST M313"],'after',["RST M316"]),
       (["OR M313","OR M314"],'after',["OR M316"])],
}

import sys,os
OUT={"A_110":("110",A),"A_130":("130",A),"A_150":("150",A),"B_150":("150",Bx),"B_110":("110",Bx),"B_120":("120",Bx),"B_130":("130",Bx),"B_140":("140",Bx)}
if __name__=="__main__":
    # the renumbering must reproduce every original file exactly
    for k in F: assert build(F[k],[])==open(F[k],'rb').read().decode('utf-16'),k
    for n,(k,e) in OUT.items():
        t=build(F[k],e[k]); open(f"../{n}.csv","wb").write(b"\xff\xfe"+t.encode("utf-16-le")); print(n,t.count("\r\n"))
