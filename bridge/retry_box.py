"""RETRY-NG box map: which pack sits in which slot, and which cells it still needs when 201 re-feeds it.

V1 sends, for a pack that is NG only because cells are missing (M467), which slots are empty and which cell
each one needs (payload `fill`, V1's own slot names A-D). R3 puts that pack in the RETRY-NG box and says
which slot (`pack.sorted` box = retry_ng, slot = k, 1 = bottom). Job 201 takes the top housing back to the
line and says the slot it took (`r3.refeed` slot = k). This map joins the three:

    pack.inspected (V1)   #n  fill [{"slot": "B", "want": "pos"}]   -> kept with the pack (Collector.book)
    pack.sorted           #n  box retry_ng, slot 2                  -> slot 2 = #n + its fill
    r3.refeed             slot 2                                    -> #n, put "pos" in V1's slot B
    r3.box_count          retry_ng, count c (by hand)               -> slots above c dropped, the rest marked by_hand

The refeed event carries the answer (refeed_of, fill, refeed_check) to battery-db, and GET /retry-box on the
hub page shows it. Nothing here touches the PLC or R1: the line runs the same with the hub off (line
independence). R1 or the operator may use it as a hint; V1 checks the pack again after the refill anyway.

Slot names: V1's A-D are as its camera sees them. They are not known to be R1's 1-4 (V1 expects - + - +,
R1's recipe is + - + -), so the R1 slot number is added only once `v1_to_r1` is set in the config.
"""
from __future__ import annotations

import threading
import time

ORIENTATION = {"pos": 1, "neg": 2}         # battery-db: 1 = + up, 2 = - up
WANT_LABEL = {"pos": "+", "neg": "−"}
V1_SLOT_LABEL = {"A": "A(왼쪽 위)", "B": "B(오른쪽 위)", "C": "C(오른쪽 아래)", "D": "D(왼쪽 아래)"}
LAST_KEEP = 10


def _slot(v) -> int | None:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


class RetryBox:
    def __init__(self, cfg: dict | None = None, state: dict | None = None, pack_id_format: str = "R{run:04d}-PK{no:04d}"):
        cfg = cfg or {}
        self.pack_id_format = pack_id_format
        self.box = str(cfg.get("box", "retry_ng"))
        self.v1_to_r1 = {str(k): int(v) for k, v in (cfg.get("v1_to_r1") or {}).items()}
        self.lock = threading.Lock()
        state = state or {}
        self.slots: dict[str, dict] = dict(state.get("slots") or {})
        self.last: list[dict] = list(state.get("last") or [])
        self.changed = False

    def state(self) -> dict:
        with self.lock:
            return {"slots": dict(self.slots), "last": list(self.last)}

    # ---- events -------------------------------------------------------------------
    def sorted_in(self, slot, entity: str | None, v1: dict | None, at: float, run: int | None = None) -> None:
        """pack.sorted into this box: remember who went into the slot and what V1 said it needs.
        run: the hub's DB run. Pallet numbers start again with each run, and the box outlives runs."""
        k = _slot(slot)
        if k is None:
            return
        v1 = v1 or {}
        with self.lock:
            self.slots[str(k)] = {"entity": entity, "fill": v1.get("fill"), "cells": v1.get("cells"),
                                  "v1": v1.get("result"), "at": at, "by_hand": False, "run": run}
            self.changed = True

    def counted(self, count, by: str | None, at: float) -> None:
        """r3.box_count (emptied or count set by hand). Slots above the count are gone; the rest may have
        been moved, so they stay but are marked by_hand."""
        c = _slot(count) or 0
        with self.lock:
            for k in list(self.slots):
                if int(k) > c:
                    del self.slots[k]
                else:
                    self.slots[k]["by_hand"] = True
            self.changed = True

    def pin_run(self, run: int | None) -> None:
        """The run is ending: packs sorted before the hub knew its run number belong to this one."""
        if run is None:
            return
        with self.lock:
            for e in self.slots.values():
                if e.get("run") is None:
                    e["run"] = run
                    self.changed = True

    def _pack_id(self, entity, run):
        if isinstance(entity, str) and entity.startswith("#") and entity[1:].isdigit() and run is not None:
            return self.pack_id_format.format(run=int(run), no=int(entity[1:]))
        return entity

    def refeed(self, slot, at: float, run: int | None = None) -> dict:
        """r3.refeed: the pack 201 took from the slot and what to put back. Keys for the event payload.
        refeed_of is the pack id (R<run>-PK<n>) when the run is known, else the pallet number #n."""
        k = _slot(slot)
        with self.lock:
            entry = self.slots.pop(str(k), None) if k is not None else None
            self.changed = True
        out: dict = {"refeed_slot": k}
        if entry is None:
            out["refeed_check"] = "no_record"
            out["refeed_what"] = (f"RETRY-NG {k}번 칸에 들어간 팩 기록 없음" if k is not None
                                  else "R3가 꺼낸 칸을 모름 (박스 수량 미설정)")
        else:
            run_of = entry.get("run") if entry.get("run") is not None else run
            out["refeed_of"] = self._pack_id(entry.get("entity"), run_of)
            out["refeed_pallet"] = entry.get("entity")
            fill = entry.get("fill")
            if fill is None:
                out["refeed_check"] = "no_v1_slots"
                out["refeed_what"] = f"{out['refeed_of'] or '팩 번호 없음'} 재투입: 비전1 칸 정보 없음"
            else:
                out["fill"] = [self._fill(f) for f in fill]
                out["refeed_check"] = "by_hand" if entry.get("by_hand") else "ok"
                what = ", ".join(f"{V1_SLOT_LABEL.get(f.get('slot'), f.get('slot'))}에 {WANT_LABEL.get(f.get('want'), f.get('want'))} 셀"
                                 + (f" (R1 {self.v1_to_r1[f['slot']]}번)" if f.get("slot") in self.v1_to_r1 else "")
                                 for f in fill)
                out["refeed_what"] = f"{out['refeed_of'] or '팩 번호 없음'} 재투입: 비전1 {what or '빈 칸 없음'}"
                if entry.get("by_hand"):
                    out["refeed_what"] += " · 박스를 손으로 고친 뒤라 확인 필요"
            if entry.get("cells"):
                out["cells"] = entry["cells"]
        with self.lock:
            self.last.append({**out, "at": at})
            del self.last[:-LAST_KEEP]
        return out

    def _fill(self, f: dict) -> dict:
        out = {"slot": f.get("slot"), "want": f.get("want")}
        if f.get("want") in ORIENTATION:
            out["orientation"] = ORIENTATION[f["want"]]
        if f.get("slot") in self.v1_to_r1:
            out["r1_slot"] = self.v1_to_r1[f["slot"]]
        return out

    # ---- page -----------------------------------------------------------------------
    def status(self) -> dict:
        with self.lock:
            slots = [{"slot": int(k), **{x: v for x, v in e.items()}} for k, e in sorted(self.slots.items(), key=lambda kv: int(kv[0]))]
            return {"box": self.box, "v1_to_r1": self.v1_to_r1 or None, "slots": slots,
                    "last_refeed": self.last[-1] if self.last else None, "recent_refeeds": list(reversed(self.last)),
                    "at": time.time()}
