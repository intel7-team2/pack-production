"""Rework (201) starts by itself: RETRY-NG box not empty (D165 > 0, written by R3) and the line empty for 20 s.
On top of the final .110 C (../cells/base/C_110.csv). Run here: py -3 -X utf8 make.py -> auto_110.csv, auto_110_comment.csv
.110 cannot see a pack on the .130 -> .120 belt, so "empty" is: .140 empty (B51E), .130 idle (B409 = .130 B209),
.120 end free (B308), no pack at the R3 stopper (/M102 /M103), no housing at R1 (/B60C), all for 20 s (T9)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "sim"))
from patch import build

START = ["LDP M285", "AND M101", "ANI M102", "ANI M103", "AND B308", "AND M440", "ANI M444", "AND B51E", "ANI B60C", "SET M471"]
EMPTY = ["AND> D165", "K0", "ANI M102", "ANI M103", "AND B308", "AND B409", "AND B51E", "ANI B60C", "AND M440", "ANI M444"]
EDITS = [(START, 'replace',
          ["LD M286", "AND M101", *EMPTY, "ANI M471", "ANI M470", "ANI M451", "OUT T9", "K200",   # auto: 20 s empty
           "LDP M285", "ORP T9", "AND M101", *EMPTY, "SET M471"])]                                 # manual M285 or auto
COMMENTS = {"M286": "자동 재투입 켬", "T9": "자동 재투입 라인 빔 20초", "B409": "130 B209 투입 허가(빔)"}

if __name__ == "__main__":
    os.chdir(HERE)
    t = build("../cells/base/C_110.csv", EDITS)
    open("auto_110.csv", "wb").write(b"\xff\xfe" + t.encode("utf-16-le"))
    rows = [r for r in open("../cells/base/C_110_comment.csv", "rb").read().decode("utf-16").split("\r\n") if r]
    have = {r.split("\t")[0].strip('"'): i for i, r in enumerate(rows)}
    for d, c in COMMENTS.items():
        assert len(c.encode("cp949")) <= 32, c
        line = f'"{d}"\t"{c}"'
        if d in have: rows[have[d]] = line
        else: rows.append(line)
    open("auto_110_comment.csv", "wb").write(b"\xff\xfe" + ("\r\n".join(rows) + "\r\n").encode("utf-16-le"))
    print("auto_110.csv", t.count("\r\n"), "rows")

# R2 NG -> RETRY-NG (12/21): vision 2 lid NG (D710 = 6, ↑M463 · /M122) is latched in M530 and sent like a missing cell:
# B212 = B211 · (M528 + M530) -> .110 B412 -> B224 -> .120 B124 -> M145 -> B20F -> .110 B30F -> D312 = 103
EDITS_130 = [
    (["ANDP M463", "ANI M122", "ANI M505", "ANI M508", "ANI M102", "MOV K3", "D155", "SET M527"], 'replace',
     ["ANDP M463", "ANI M122", "ANI M505", "ANI M508", "ANI M102", "MOV K3", "D155", "SET M527", "SET M530"]),
    (["RST M526", "RST M527", "RST M528", "MOV K1", "D710"], 'replace', ["RST M526", "RST M527", "RST M528", "RST M530", "MOV K1", "D710"]),
    (["LD B211", "AND M528", "OUT B212"], 'replace', ["LD B211", "LD M528", "OR M530", "ANB", "OUT B212"])]
COMMENTS_130 = {"M530": "비전2 뚜껑NG 래치 (RETRY-NG)", "B212": "송신 120 RETRY-NG(빈자리·뚜껑)"}

if __name__ == "__main__":
    t = build("../cells/base/130_B_reverse_noX104.csv", EDITS_130)
    open("rng_130.csv", "wb").write(b"\xff\xfe" + t.encode("utf-16-le"))
    rows = [r for r in open("../cells/base/130_comment_B.csv", "rb").read().decode("utf-16").split("\r\n") if r]
    have = {r.split("\t")[0].strip('"'): i for i, r in enumerate(rows)}
    for d, c in COMMENTS_130.items():
        assert len(c.encode("cp949")) <= 32, (c, len(c.encode("cp949")))
        line = f'"{d}"\t"{c}"'
        if d in have: rows[have[d]] = line
        else: rows.append(line)
    open("rng_130_comment.csv", "wb").write(b"\xff\xfe" + ("\r\n".join(rows) + "\r\n").encode("utf-16-le"))
    print("rng_130.csv", t.count("\r\n"), "rows")
