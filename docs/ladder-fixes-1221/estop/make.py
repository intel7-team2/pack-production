"""HMI emergency stop (M300) stops .120 and .110 too, 12/22. One OR contact in each stop rung.
Before: .120 only refused to start with M300 on, .110 did not read it, so both kept running (green lamp).
Restart after M300 is off: .120 X102 -> B20E -> .110. Same clearing as the panel stops X103 / X104.
Run in this folder: py -3 -X utf8 make.py  ->  estop_120.csv, estop_110.csv (then checks them)"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "sim"))
import patch
from plcsim import P, load
os.chdir(HERE)
JOBS = [("../6p/6p_120.csv", "estop_120.csv", ["LD X103", "RST M101", "BKRST M130"], ["LD X103", "OR M300", "RST M101", "BKRST M130"]),
        ("../rack/rack_110.csv", "estop_110.csv", ["LD X104", "ORF B30E", "RST M101"], ["LD X104", "OR M300", "ORF B30E", "RST M101"])]


def run(p, n=20, **m):
    p.m.update(m)
    for _ in range(n): p.m["D804"] = p.m.get("D804", 0) + 1; p.scan()      # D804: ESP32 heartbeat


def check(f120, f110, stops):
    a = P(load(f120)); run(a); run(a, X102=1); run(a, X102=0); assert a.g("M101")
    run(a, M300=1); assert bool(a.g("M101")) != stops and bool(a.g("Y125")) == stops, f120
    if stops:
        run(a, X102=0, B12C=1); assert not a.g("M101"), "a start link must not beat M300"
        run(a, M300=0); assert not a.g("M101") and not a.g("M300"), "must not restart by itself, must not latch"
        run(a, X102=1); run(a, X102=0); assert a.g("M101"), "X102 starts again"
        run(a, X103=1); run(a, X103=0); assert not a.g("M101") and a.g("M300"), "panel stop as before"
        run(a, X102=1); run(a, X102=0); assert a.g("M101") and not a.g("M300"), "X102 after the panel stop"
    b = P(load(f110)); run(b); run(b, X103=1); run(b, X103=0); assert b.g("M101")
    run(b, M300=1); assert bool(b.g("M101")) != stops and bool(b.g("Y125")) == stops, f110
    if stops:
        run(b, X103=1); assert not b.g("M101"); run(b, X103=0, M300=0); assert not b.g("M101"), "must not restart by itself"
        run(b, B30E=1); assert b.g("M101"), "starts with .120"
        run(b, B30E=0); assert not b.g("M101"), "stops with .120"


if __name__ == "__main__":
    for src, dst, old, new in JOBS:
        t = patch.build(src, [(old, "replace", new)])
        open(dst, "wb").write(b"\xff\xfe" + t.encode("utf-16-le"))
    check(JOBS[0][0], JOBS[1][0], False); check(JOBS[0][1], JOBS[1][1], True)
    print("OK: before keeps running, after stops and does not restart by itself")
