"""Cell count (4 / 6) from R1 to the voltage tester: adds the rungs to the ladders that are in the PLCs on 12/21.
R1 PC D405 -> .150 M410 -> B200 -> .110 B600/B242 -> .140 B142 -> M531 -> B214 -> .110 B514/B234 -> .130 B134 -> M529
-> B213 -> .110 B413/B225 -> .120 B125 -> M146 -> D807 = 4 or 6 (the ESP32 reads it with D800).
Run in this folder: py -3 make.py  ->  cells_150.csv ... and cells_150_comment.csv ..."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sim"))
from patch import build

BASE = {"150": "../B_150.csv", "140": "../B_140.csv", "130": "../refeed/rng_130.csv",
        "120": "../B_120.csv", "110": "../refeed/auto_110.csv"}
COMMENT = {"150": "base/150_comment_B.csv", "140": "base/140_comment_B.csv", "130": "../refeed/rng_130_comment.csv",
           "120": "base/120_comment_B.csv", "110": "../refeed/auto_110_comment.csv"}

EDITS = {
# DONE from the robot: D405 = cells it put in (0 = robot does not say -> 4). Manual release (no robot): 4. Sent with B203
"150": [(["LD M101", "ANDP M403", "ANI M404", "SET M207", "RST M304"], 'after',
         ["LD M101", "ANDP M403", "ANI M404", "RST M410",
          "LD M101", "ANDP M403", "ANI M404", "AND= D405", "K6", "SET M410",
          "LD M410", "AND B203", "OUT B200"]),
        (["ANI M400", "AND M202", "SET M207"], 'replace', ["ANI M400", "AND M202", "SET M207", "RST M410"]),
        # 12/21 refeed: the housing comes back by the reverse belt and never passes X100, so M205 (belt request) can be
        # off; after DONE the stopper went down but the forward belt stayed off. The arrival now asks for the belt too
        (["LD B15D", "ANDP X101", "SET M206"], 'replace', ["LD B15D", "ANDP X101", "SET M206", "SET M205"])],
# copied while .150 sends the pack (B140) and this station is empty; kept until the next pack
"140": [(["LD= D700", "K0", "AND B140", "ANI M521", "ANI B14D", "SET M520"], 'before',
         ["LD= D700", "K0", "AND B140", "ANI B142", "RST M531",
          "LD= D700", "K0", "AND B140", "AND B142", "SET M531"]),
        # sent like B212: only while the pack leaves (D700 = 3, 4)
        (["LD B212", "AND M529", "OUT B213"], 'after', ["LD= D700", "K3", "OR= D700", "K4", "AND M531", "AND M101", "ANI M102", "OUT B214"])],
# like the RETRY-NG bit M528: cleared when a pack starts to come in, set from .140 at D710 = 1
"130": [(["RST M528", "RST M530", "MOV K1", "D710"], 'replace',
         ["RST M528", "RST M530", "RST M529", "MOV K1", "D710"]),
        (["LD= D710", "K1", "AND B133", "ANI M505", "SET M528"], 'after', ["LD= D710", "K1", "AND B134", "SET M529"]),
        # sent like B211: only while the pack leaves (D710 = 8); .120 copies it while that pack comes in
        (["LD B211", "LD M528", "OR M530", "ANB", "OUT B212"], 'before', ["LD= D710", "K8", "AND M529", "AND M101", "ANI M300", "ANI M102", "OUT B213"])],
# like the RETRY-NG mark M145: cleared when a pack comes (B120), set from .130 while it comes in (M135);
# D807 is written every scan, so it is there before the trigger D800 = 1
"120": [(["LD M101", "ANDP B120", "SET M135", "ANI M130", "RST M138", "RST M145"], 'replace',
         ["LD M101", "ANDP B120", "SET M135", "ANI M130", "RST M138", "RST M145", "RST M146"]),
        (["LD M132", "RST M135", "LD M135", "AND B122", "SET M138"], 'after', ["LD M135", "AND B125", "SET M146"]),
        (["LDP T2", "MOV K1", "D800"], 'before', ["LD M146", "MOV K6", "D807", "LDI M146", "MOV K4", "D807"])],
"110": [(["LD B412", "OUT B224"], 'after', ["LD B600", "OUT B242", "LD B514", "OUT B234", "LD B413", "OUT B225"])],
}

# GX Works2 comments: at most 32 bytes in cp949
NEW_COMMENTS = {
"150": {"D405": "로봇 셀수 4/6 (DONE 전)", "M410": "6셀 팩 (DONE 때 래치)", "B200": "6셀 팩 → 110 B600"},
"140": {"B142": "수신 150 6셀 팩 (110 B242)", "M531": "6셀 팩 래치", "B214": "송신 130 6셀 팩"},
"130": {"B134": "수신 140 6셀 팩 (110 B234)", "M529": "6셀 팩 래치", "B213": "송신 120 6셀 팩"},
"120": {"B125": "6셀 팩 메인B225", "M146": "6셀 팩 (B125 래치)", "D807": "셀수 4/6 → ESP32"},
"110": {"B600": "150 B200 6셀 팩", "B242": "→140 B142 6셀 팩 중계", "B514": "140 B214 6셀 팩",
        "B234": "→130 B134 6셀 팩 중계", "B413": "130 B213 6셀 팩", "B225": "→120 B125 6셀 팩 중계"},
}


def comments(src, new):
    rows = open(src, 'rb').read().decode('utf-16').split('\r\n')
    have = {r.split('\t')[0].strip('"') for r in rows[2:] if r}
    clash = have & set(new)
    assert not clash, (src, clash)
    for d, c in new.items():
        assert len(c.encode('cp949')) <= 32, (d, c, len(c.encode('cp949')))
    body = [r for r in rows if r] + [f'"{d}"\t"{c}"' for d, c in new.items()]
    return '\r\n'.join(body) + '\r\n'


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    for k, e in EDITS.items():
        t = build(BASE[k], e)
        open(f"cells_{k}.csv", "wb").write(b"\xff\xfe" + t.encode("utf-16-le"))
        open(f"cells_{k}_comment.csv", "wb").write(b"\xff\xfe" + comments(COMMENT[k], NEW_COMMENTS[k]).encode("utf-16-le"))
        print(k, BASE[k], "->", f"cells_{k}.csv", t.count("\r\n"), "rows")
