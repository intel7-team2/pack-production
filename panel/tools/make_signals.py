"""래더 CSV 다섯 개 + 주석 → panel/signals.json (래더가 쓰는 신호 전부의 목록).   py -3 -m panel.tools.make_signals [--check]

HMI 서버는 이 목록을 읽지 않는다(화면에 필요한 것만 직접 읽는다). 신호를 전부 모으는 일은 허브(bridge/)의 몫이라, 허브에 넣을 목록 겸 래더가 바뀌었을 때 대조하는 목록이다.
래더가 바뀌면: sim_ladder.py 의 CSV 경로를 새 날짜로 고치고 이것을 돌린다 → 무엇이 생기고 없어지고 이름이 바뀌었는지, 화면이 쓰는 번지가 사라졌는지 알려 준다.
"""
from __future__ import annotations

import csv
import io
import json
import re
import subprocess
import sys
from pathlib import Path

from ..sim_ladder import CSV, KEY, ROOT, _file

OUT = ROOT / "panel" / "signals.json"
COIL = {"OUT", "SET", "RST", "BKRST", "PLS", "PLF"}
DEV = re.compile(r"^(?:SM|SD|[MXYBDTC])[0-9A-F]+$")


def rows(b: bytes) -> list:
    for e in ("utf-16", "utf-8-sig", "cp949"):
        try:
            t = b.decode(e)
            break
        except UnicodeError:
            continue
    return list(csv.reader(io.StringIO(t), delimiter="\t" if t.count("\t") > t.count(",") else ","))


def comment_file(path: str) -> str:
    folder = path.rsplit("/", 1)[0]
    p = ROOT / folder
    names = [f"{folder}/{x.name}" for x in p.iterdir()] if p.is_dir() else subprocess.run(
        ["git", "-C", str(ROOT), "-c", "core.quotepath=false", "ls-tree", "--name-only", "origin/main", folder + "/"], capture_output=True, check=True).stdout.decode("utf-8").splitlines()
    c = sorted((n for n in names if "comment" in n.lower() and n.lower().endswith(".csv")), key=lambda n: ("ALL" not in n, n))
    return c[0]


def build() -> dict:
    out = {}
    for plc, k in KEY.items():
        path = CSV[k]
        name = {r[0].strip(): r[1].strip() for r in rows(_file(comment_file(path))) if len(r) >= 2 and DEV.match(r[0].strip())}
        seen, last = {}, ""
        for r in rows(_file(path))[2:]:
            r = [x.strip() for x in r] + [""] * 4
            last = r[2] or last
            if DEV.match(r[3]) and r[3][:2] not in ("SM", "SD") and r[3][0] not in "TC":
                seen[r[3]] = seen.get(r[3], False) or last in COIL
        order = "XYBMD"
        items = sorted(seen, key=lambda d: (order.index(d[0]), int(d[1:], 16 if d[0] in "XYB" else 10)))
        out[plc] = {"ladder": path, "items": [[d, name.get(d, ""), int(seen[d])] for d in items]}
    return out


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    new = build()
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    from ..line_ctl import READ, WRITE
    for plc, v in new.items():
        a, b = {d: n for d, n, _ in old.get(plc, {}).get("items", [])}, {d: n for d, n, _ in v["items"]}
        print(f"{plc}: {len(b)}개  ({v['ladder'].rsplit('/', 1)[1]})")
        if a:
            for t, x in (("생김", sorted(set(b) - set(a))), ("없어짐", sorted(set(a) - set(b))), ("이름 바뀜", [f"{d}: {a[d]} → {b[d]}" for d in b if d in a and a[d] != b[d]])):
                if x:
                    print("   ", t, x)
        lost = sorted({d for d in (*READ.get(plc, ()), *WRITE.get(plc, ())) if d not in b and d[0] in "MXYBD"})
        if lost:
            print("    정지 · 처음 상태로가 쓰는데 래더에는 없는 번지 (로봇 · 비전이 쓰는 것이면 정상):", lost)
    if "--check" not in sys.argv:
        OUT.write_text(json.dumps(new, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print("적음:", OUT, sum(len(v["items"]) for v in new.values()), "개")


if __name__ == "__main__":
    main()
