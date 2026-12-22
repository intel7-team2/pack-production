"""Check bridge/config/pack_line.toml against the latest ladder snapshots in PLC(R1~R3)/.

    py -3 -m bridge.check_tags [--config bridge/config/pack_line.toml] [--root "PLC(R1~R3)"]

For each [[plc]], the newest dated folder under PLC(R1~R3)/*/<host>/ is read:
  - comment exports (GX Works "디바이스명 / 코멘트", UTF-8 or UTF-16): does each tag and alarm bit have a comment?
  - program exports (instruction list with "Step No."; only some PLCs have one): is the device used,
    and does the ladder write a device that the config says a robot or PC writes (AGENTS.md: one writer)?
A moved address doesn't fail loudly in the bridge (it reads 0 and records nothing), so run this after
every ladder change. Exit code 1 when something needs a look. Reads files only, never a PLC.

Limits: write detection knows coil instructions (OUT/SET/RST/PLS/PLF/INC/DEC/ALT, ZRST for its whole range),
digit-specified bits (K4M400 = M400..M415) and the destination of MOV-like ones. Block moves (BMOV/FMOV)
count only their first destination device, and BSET/BRST are not seen. PLCs whose snapshot has no program
export (only .gxw) are checked against comments only: export the instruction list (Step No.) too.
"""
from __future__ import annotations

import argparse
import csv
import io
import re
import sys
import tomllib
from pathlib import Path

from .devices import Device

DATE_DIR = re.compile(r"\d{4}-\d{2}-\d{2}$")
COIL = {"OUT", "SET", "RST", "PLS", "PLF", "INC", "INCP", "DEC", "DECP", "ALT", "ALTP"}
RANGE = {"ZRST", "ZRSTP"}
# GX Works2 writes the header in its own language: English on some PCs, Korean on others
HEADERS = (("Step No.", "Instruction", "I/O(Device)"), ("스텝 번호", "명령", "I/O(디바이스)"))
DIGITS = re.compile(r"^K([1-8])([MXYBL])([0-9A-F]+)$")
TO_LAST = re.compile(r"^(D?MOVP?|BMOVP?|FMOVP?|[+\-*/]P?|D[+\-*/]P?|BCDP?|BINP?|WANDP?|WORP?)$")


def read_csv(path: Path) -> list[list[str]]:
    raw = path.read_bytes()
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig", "replace")
    return [[c.strip() for c in row] for row in csv.reader(io.StringIO(text), delimiter="\t")]


def device(text: str) -> Device | None:
    try:
        return Device.parse(text)
    except (ValueError, KeyError):
        return None


def devices(text: str) -> list[Device]:
    """One operand as devices: K4M400 is the 16 bits M400..M415."""
    m = DIGITS.match(text.strip().upper())
    if m:
        first = device(m.group(2) + m.group(3))
        return [first.offset(i) for i in range(4 * int(m.group(1)))] if first else []
    d = device(text)
    return [d] if d else []


def latest_snapshot(root: Path, host: str) -> Path | None:
    dirs = [d for d in root.glob(f"*/{host}/*") if d.is_dir() and DATE_DIR.match(d.name)]
    return max(dirs, key=lambda d: d.name) if dirs else None


def read_snapshot(folder: Path):
    """(comments, used, ladder_writes, program_files) from every CSV in the folder."""
    comments: dict[Device, str] = {}
    used: set[Device] = set()
    writes: dict[Device, str] = {}
    programs: list[str] = []
    for f in sorted(folder.glob("*.csv")):
        rows = read_csv(f)
        header, names = next(((r, h) for r in rows[:5] for h in HEADERS if r and r[0] == h[0]), (None, None))
        if header is None:
            for r in rows:
                if len(r) >= 2 and (d := device(r[0])) and r[1]:
                    comments.setdefault(d, r[1])
            continue
        programs.append(f.name)
        ins, io_col = header.index(names[1]), header.index(names[2])
        op, args = None, []

        def close():
            if not (op and args):
                return
            if op in RANGE and len(args) >= 2 and args[0][0].bank == args[-1][0].bank:
                lo, hi = args[0][0], args[-1][0]
                targets = [Device(lo.bank, i) for i in range(lo.index, hi.index + 1)]
            else:
                targets = args[0] if op in COIL else args[-1] if TO_LAST.match(op) else []
            for t in targets:
                writes.setdefault(t, op)

        for r in rows:
            if len(r) <= io_col:
                continue
            if r[ins]:
                close()
                op, args = r[ins].upper(), []
            if ds := devices(r[io_col]):
                used.update(ds)
                args.append(ds)
        close()
    return comments, used, writes, programs


def check(cfg: dict, root: Path, out=sys.stdout) -> int:
    tags: dict[str, list[dict]] = {}
    for t in cfg.get("tag", []):
        tags.setdefault(t["plc"], []).append(t)
    for g in cfg.get("collector", {}).get("alarms", []):
        for dev, spec in g.get("bits", {}).items():
            code = spec if isinstance(spec, str) else spec.get("code", "")
            tags.setdefault(g["plc"], []).append({"name": f"alarm {code}", "device": dev, "writer": "plc"})
    problems = 0
    for p in cfg.get("plc", []):
        folder = latest_snapshot(root, p["host"])
        print(f"\n== {p['name']} {p['host']} {p.get('label', '')}", file=out)
        if folder is None:
            print("   ! no ladder snapshot folder", file=out)
            problems += 1
            continue
        comments, used, writes, programs = read_snapshot(folder)
        print(f"   snapshot {folder.relative_to(root)}: {len(comments)} comments, "
              f"program {', '.join(programs) or 'none (only .gxw): use comments'}", file=out)
        seen: set[tuple[str, Device]] = set()
        for t in tags.get(p["name"], []):
            d = device(t["device"])
            if d is None or (t["name"], d) in seen:
                continue
            seen.add((t["name"], d))
            writer = t.get("writer", "plc")
            if writer != "plc" and d in writes:
                problems += 1
                print(f"   ! {t['name']:<22} {t['device']:<6} ladder writes it ({writes[d]}), "
                      f"but the config says {writer} writes it", file=out)
            elif writer != "plc" and programs and d not in used:
                # written by a robot or PC and read only by the bridge: fine for records, but the ladder
                # can't react to it (a heartbeat nobody watches, a result nobody checks)
                print(f"   · {t['name']:<22} {t['device']:<6} {writer} writes it, the ladder doesn't read it", file=out)
            elif d not in comments and (not programs or d not in used):
                problems += 1
                where = "not in the program, no comment" if programs else "no comment (moved or removed?)"
                print(f"   ! {t['name']:<22} {t['device']:<6} {where}", file=out)
    print(f"\n! {problems} to look at" if problems else "\nall tags found in the latest snapshots (· = information)",
          file=out)
    return 1 if problems else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default="bridge/config/pack_line.toml")
    ap.add_argument("--root", default="PLC(R1~R3)")
    a = ap.parse_args()
    with open(a.config, "rb") as f:
        cfg = tomllib.load(f)
    return check(cfg, Path(a.root))


if __name__ == "__main__":
    sys.exit(main())
