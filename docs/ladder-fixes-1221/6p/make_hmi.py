"""6P + HMI 1 start/stop for .150 (12/21), on top of 6p_150.csv.
- HMI 1 START (M106, momentary) starts the line like X103 / B150: needs 4P or 6P chosen, else alarm M614
- HMI 1 STOP  (M107, momentary) stops it like X104 / B151
Run in this folder: py -3 -X utf8 make_hmi.py  ->  6p_hmi_150.csv, 6p_hmi_150_comment.csv"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "sim")); sys.path.insert(0, os.path.join(HERE, "..", "cells"))
from patch import build
from make import comments            # ../cells/make.py

EDITS = [
    (["LD X103", "OR B150", "LD M612", "OR M613", "ANB", "SET M101"], 'replace',
     ["LD X103", "OR B150", "OR M106", "LD M612", "OR M613", "ANB", "SET M101"]),
    (["LD X103", "OR B150", "ANI M612", "ANI M613", "SET M614"], 'replace',
     ["LD X103", "OR B150", "OR M106", "ANI M612", "ANI M613", "SET M614"]),
    (["LD X104", "OR B151", "RST M101"], 'replace',
     ["LD X104", "OR B151", "OR M107", "RST M101"]),
]
NEW_COMMENTS = {}   # M106 / M107 already commented (HMI 운전 시작·정지 버튼)

if __name__ == "__main__":
    os.chdir(HERE)
    t = build("6p_150.csv", EDITS)
    open("6p_hmi_150.csv", "wb").write(b"\xff\xfe" + t.encode("utf-16-le"))
    open("6p_hmi_150_comment.csv", "wb").write(b"\xff\xfe" + comments("6p_150_comment.csv", NEW_COMMENTS).encode("utf-16-le"))
    print("6p_150.csv -> 6p_hmi_150.csv", t.count("\r\n"), "rows")
