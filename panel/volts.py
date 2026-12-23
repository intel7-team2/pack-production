"""측정한 전압을 팩마다 하나씩 적는다 (V4.3, 12/22). 읽기만 한다.

왜 따로 있나 (12/22 현장: PLC 전압과 화면 전압이 다름)
  서버는 PLC 한 대를 한 바퀴 읽을 때 D(전압 D158 · 판정 D306)를 먼저, M(측정 완료 M134)을 나중에 읽는다. 그 사이에 측정이 끝나면
  '완료' 는 이번 팩, 전압 · 판정은 앞 팩 것이 한 쌍이 된다. 화면은 완료가 켜지는 순간의 값을 적었으므로 앞 팩의 전압이 이번 팩 것으로 남았다.
지금
  ESP32 가 .120 에 쓰는 네 값 D801 완료 횟수 · D802 mV · D803 판정 · D807 셀 수만 본다. 나란히 있어 한 번에 읽히고(PLC 가 스캔 끝에 한꺼번에 답한다),
  ESP32 는 mV · 판정을 먼저 쓰고 횟수를 마지막에 올린다 → 횟수가 바뀐 것을 봤으면 mV · 판정은 반드시 그 팩 것이다. 허브(pack.voltage)도 같은 방법으로 적는다.
  재지 않은 팩(뚜껑 NG 로 지나감 · 측정 우회)은 횟수가 안 바뀌니 적지 않는다. 화면마다 따로 세지 않고 서버가 한 번만 적어 네 화면이 같다.
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime
from pathlib import Path

from .keep import add, has, load, save

log = logging.getLogger("panel.volts")
READ = ("D801", "D802", "D803", "D807")
KEEP = 12


class Volts:
    def __init__(self, read, log_dir: Path | None = None, clock=time.time):
        """read() → 한 번에 읽은 (횟수, mV, 판정, 셀 수). 연결이 없으면 None"""
        self.read, self.dir, self.clock = read, log_dir, clock
        self.rows: list[dict] = []
        self.count = None
        try:
            f = log_dir / "volts.json" if log_dir else None
            if f and has(f):
                d = json.loads(load(f))
                self.rows, self.count = d["rows"][-KEEP:], d["count"]
        except Exception as e:  # noqa: BLE001 — 기록이 깨졌으면 빈 채로
            log.warning("전압 기록 읽기 실패: %s", e)
        self.first = True

    def step(self) -> None:
        got = self.read()
        if not got or got[0] is None:
            return
        n, mv, j, cells = got
        first, self.first = self.first, False
        if n == self.count:
            return
        self.count = n
        if not n:                                              # PLC 를 지웠거나 새로 켬: 잰 것이 아니다
            return self._save(None)
        # 서버가 꺼진 사이에 잰 것: 값은 맞지만 언제인지는 모른다 → 시각 없이
        row = {"id": n, "t": None if first else round(self.clock(), 1), "mv": mv, "j": j, "cells": 6 if cells == 6 else 4}
        self.rows = (self.rows + [row])[-KEEP:]
        self._save(row)

    def _save(self, row: dict | None) -> None:
        if not self.dir:
            return
        try:
            save(self.dir / "volts.json", json.dumps({"count": self.count, "rows": self.rows}))
            if row and row["t"]:
                add(self.dir / f"volts-{datetime.now():%Y%m%d}.jsonl", json.dumps({**row, "t": datetime.fromtimestamp(row["t"]).isoformat(timespec="milliseconds")}))
        except OSError as e:
            log.warning("전압 기록 저장 실패: %s", e)
