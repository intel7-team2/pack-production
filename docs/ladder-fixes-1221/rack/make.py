"""Servo pallet rack: shelves 1 and 2 by button while the line is stopped (.110), on top of ../6p/6p_110.csv.
M605 (back to shelf 3) was the only one. New M606 = shelf 1, M607 = shelf 2, same conditions (line stopped, origin set).
Used by ROBOT/r3_rack.py (R3 pendant). Nothing changes while the line runs.
Run in this folder: py -3 -X utf8 make.py  ->  rack_110.csv, rack_110_comment.csv"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "sim")); sys.path.insert(0, os.path.join(HERE, "..", "cells"))
import patch
from make import comments            # ../cells/make.py

G = "U8\\G1500"                      # positioning start number (buffer memory); patch.build only knows D operands
EDITS = [
    (["LD M605", "ANI M101", "AND M700", "MOV K3", G], 'after',
     ["LD M606", "ANI M101", "AND M700", "MOV K1", "D99991",
      "LD M607", "ANI M101", "AND M700", "MOV K2", "D99992"]),
    (["LD M604", "LD M605", "AND M700", "ORB", "ANI M101", "OR M720", "OR M721", "OUT Y90"], 'replace',
     ["LD M604", "LD M605", "OR M606", "OR M607", "AND M700", "ORB", "ANI M101", "OR M720", "OR M721", "OUT Y90"]),
]
NEW_COMMENTS = {"M606": "1층 이동 버튼 (정지 중)", "M607": "2층 이동 버튼 (정지 중)"}

if __name__ == "__main__":
    os.chdir(HERE)
    size = patch.size
    patch.size = lambda op, arg: 4 if op == "MOV" else size(op, arg)      # MOV K U\G = 4 steps, as step 329 -> 333
    t = patch.build("../6p/6p_110.csv", EDITS)
    for d in ("D99991", "D99992"):
        assert t.count(d) == 1; t = t.replace(d, G)
    open("rack_110.csv", "wb").write(b"\xff\xfe" + t.encode("utf-16-le"))
    open("rack_110_comment.csv", "wb").write(b"\xff\xfe" + comments("../6p/6p_110_comment.csv", NEW_COMMENTS).encode("utf-16-le"))
    print("6p_110.csv -> rack_110.csv", t.count("\r\n"), "rows")
