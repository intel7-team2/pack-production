"""HMI run stop (M107, all-stop button) stops .120 too, 12/22. New rung: LD M107 / ORF B12C / RST M101.
The HMI button does not send M107 to .120 (seen 12/23), so .120 follows .150: B12C is .150 running (B20D -> .110 B22C), its fall stops .120.
.110 follows through B20E -> B30E (its ladder is not changed). Unlike X103 / M300 it keeps the pack records.
Run in this folder: py -3 -X utf8 make.py  ->  linestop_120.csv (then checks it)"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "sim"))
import patch
from plcsim import P, load
os.chdir(HERE)
SRC, DST, F110 = "../estop/estop_120.csv", "linestop_120.csv", "../estop/estop_110.csv"
OLD = ["LD X102", "SET M101", "RST M300"]
KEEP = ["M130", "M131", "M132", "M133", "M134", "M135", "M136", "M138", "M145", "M146"]


def run(p, n=20, **m):
    p.m.update(m)
    for _ in range(n): p.m["D804"] = p.m.get("D804", 0) + 1; p.scan()      # D804: ESP32 heartbeat


def line(a, b, n=20, **m):
    a.m.update(m)
    for _ in range(n): run(a, 1); run(b, 1, B30E=int(bool(a.g("B20E"))))


def check(f, stops):
    a, b = P(load(f)), P(load(F110)); line(a, b); line(a, b, X102=1); line(a, b, X102=0)
    assert a.g("M101") and b.g("M101")
    line(a, b, 3, B120=1, B122=1); line(a, b, 3, B120=0, B122=0); line(a, b, 3, X101=1)     # a pack comes and waits at the stopper
    before = {k: bool(a.g(k)) for k in KEEP}; assert before["M130"], before
    line(a, b, 3, M107=1)
    assert bool(a.g("M101")) != stops and bool(b.g("M101")) != stops, f
    if not stops: return
    assert {k: bool(a.g(k)) for k in KEEP} == before, "pack records must stay"
    line(a, b, 3, B12C=1); assert not a.g("M101"), "a start link must not beat a held stop"
    line(a, b, M107=0); assert not a.g("M101") and not b.g("M101") and not a.g("M300"), "no restart by itself, no emergency stop"
    line(a, b, 3, X102=1); line(a, b, 3, X102=0); assert a.g("M101") and b.g("M101"), "X102 starts both again"
    line(a, b, B12C=0); assert not a.g("M101") and not b.g("M101"), ".150 stops: both stop"
    line(a, b, B12C=1); assert a.g("M101") and b.g("M101"), ".150 starts: both start"
    line(a, b, 3, M107=0, B12C=0); line(a, b, 3, X102=1); line(a, b, X102=0); assert a.g("M101") and b.g("M101"), "X102 runs .120 alone while .150 is off"
    line(a, b, M300=1); assert not a.g("M101") and not b.g("M101"), "emergency stop as before"


if __name__ == "__main__":
    t = patch.build(SRC, [(OLD, "replace", OLD + ["LD M107", "ORF B12C", "RST M101"])])
    open(DST, "wb").write(b"\xff\xfe" + t.encode("utf-16-le"))
    check(SRC, False); check(DST, True)
    print("OK: before keeps running, after both stop, records stay, no restart by itself")
