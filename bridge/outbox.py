"""Look at and resend events the DB refused (outbox `sent = -1`).

    py -3 -m bridge.outbox list     # what was refused and why (the API's answer)
    py -3 -m bridge.outbox retry    # after fixing the cause (schema applied, station code added): send again

Works with the bridge running or stopped (SQLite, WAL). A retried event keeps its seq and event_id,
so the DB ignores any that did get in. Refused events of an ended run are in bridge/logs/dead_run*.jsonl.
"""
from __future__ import annotations

import argparse
import sys
import tomllib
from datetime import datetime

from .collect import Outbox


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=["list", "retry"])
    ap.add_argument("--config", default="bridge/config/pack_line.toml")
    ap.add_argument("--outbox", help="outbox file (default: [collector] outbox_path in the config)")
    a = ap.parse_args()
    path = a.outbox
    if path is None:
        with open(a.config, "rb") as f:
            path = tomllib.load(f).get("collector", {}).get("outbox_path", "bridge/logs/outbox.sqlite3")
    box = Outbox(path)
    if a.command == "retry":
        n = box.retry_dead()
        print(f"{n} refused events back to pending: the bridge sends them on its next pass")
        return 0
    dead = box.dead()
    for e in dead:
        at = datetime.fromtimestamp(e["created_at"]).strftime("%m-%d %H:%M:%S")
        print(f"{e['seq']:>6} {at} {e['event_type']:<22} {e.get('entity') or '':<10} {e['error']}")
    print(f"{len(dead)} refused" + (" (showing the first 1000)" if len(dead) == 1000 else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
