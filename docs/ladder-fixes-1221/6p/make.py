"""6P (docs/6p-sequence.md) on top of the 12/21 set that is in the PLCs (../cells/cells_*.csv = Desktop PLC쓰기_1221/*_최종.csv).
- .150: HMI 1 4P/6P select (M610/M611 -> M612/M613), no select = no line start + alarm M614
- .120: the 6-cell mark of the pack (M146, from the 12/21 cell-count chain) goes to .110 with the verdict: B206 -> .110 B306
- .110: a 6-cell pack's verdict is 111 / 112 / 113 instead of 101 / 102 / 103 (201 re-feed unchanged)
.140 and .130 do not change (their 12/21 rungs already carry the 6-cell mark: .140 M531, .130 M529).
Run in this folder: py -3 -X utf8 make.py  ->  6p_150.csv ... and 6p_150_comment.csv ..."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "sim")); sys.path.insert(0, os.path.join(HERE, "..", "cells"))
from patch import build
from make import comments            # ../cells/make.py

BASE = {k: f"../cells/cells_{k}.csv" for k in ("150", "120", "110")}
COMMENT = {k: f"../cells/cells_{k}_comment.csv" for k in BASE}

EDITS = {
"150": [
    # select only while the line is stopped; not latched (power on = choose again)
    (["LD X103", "OR B150", "SET M101"], 'replace',
     ["LD M610", "ANI M101", "SET M612", "RST M613",
      "LD M611", "ANI M101", "SET M613", "RST M612",
      "LD X103", "OR B150", "LD M612", "OR M613", "ANB", "SET M101",
      "LD X103", "OR B150", "ANI M612", "ANI M613", "SET M614",
      "LD M612", "OR M613", "OR M141", "RST M614"]),
],
"120": [
    # like the RETRY-NG mark (M145 -> B20F): a level, read by .110 when B200 comes up
    (["LD M145", "OUT B20F"], 'after', ["LD M146", "OUT B206"]),
],
"110": [
    # after 101 / 102 / 103, same order, so the same verdict wins
    (["LDP B300", "AND B30F", "MOVP K103", "D724"], 'after',
     ["LDP B300", "AND B30C", "AND B306", "MOVP K111", "D724",
      "LDP B300", "AND B30D", "AND B306", "MOVP K112", "D724",
      "LDP B300", "AND B30F", "AND B306", "MOVP K113", "D724"]),
],
}

NEW_COMMENTS = {
"150": {"M610": "HMI 4P 선택 버튼", "M611": "HMI 6P 선택 버튼", "M612": "4P 선택됨",
        "M613": "6P 선택됨", "M614": "A-R1-614 팩 종류 미선택"},
"120": {"B206": "메인B306 6셀 팩 보냄"},
"110": {"B306": "120 6셀 팩 (B206)"},
}

if __name__ == "__main__":
    os.chdir(HERE)
    for k, e in EDITS.items():
        t = build(BASE[k], e)
        open(f"6p_{k}.csv", "wb").write(b"\xff\xfe" + t.encode("utf-16-le"))
        open(f"6p_{k}_comment.csv", "wb").write(b"\xff\xfe" + comments(COMMENT[k], NEW_COMMENTS[k]).encode("utf-16-le"))
        print(k, BASE[k], "->", f"6p_{k}.csv", t.count("\r\n"), "rows")
