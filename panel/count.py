"""오늘 생산: R3 가 상자에 넣은 팩을 하루 단위로 센다 (V4.4, 12/22). 읽기만 한다.

전에는 화면마다 켜진 뒤로 센 것이라, 화면이 새로고침되면(30분마다 · 새 판을 넣을 때) 0 으로 돌아갔다.
R3 가 일을 마친 순간(M442 가 꺼지고 에러가 아님)에 로봇이 적은 결과 D441 을 본다. D312 는 래더가 DONE 을 받고 바로 지우므로 쓰지 않는다. 201(리워크 꺼내기)은 세지 않는다.
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from .keep import has, load, save

log = logging.getLogger("panel.count")
READ = ["D441"]
BOX = {101: "ok", 111: "ok", 102: "fng", 112: "fng", 103: "rng", 113: "rng"}


class Count:
    def __init__(self, io, store: Path | None = None, day=lambda: time.strftime("%Y-%m-%d")):
        self.io, self.store, self.day = io, store, day
        self.d = {"day": day(), "ok": 0, "fng": 0, "rng": 0, "last": 0}      # last: 마지막으로 놓은 팩의 결과 (101 ~ 113)
        self.was = None
        try:
            if store and has(store):
                d = json.loads(load(store))
                if d.get("day") == self.d["day"]:
                    self.d = {**{k: d[k] for k in ("day", "ok", "fng", "rng")}, "last": d.get("last", 0)}
        except Exception as e:  # noqa: BLE001
            log.warning("생산 수 읽기 실패: %s", e)

    def step(self) -> None:
        busy = self.io.get("main", "M442")
        if busy is None:
            self.was = None                                 # 연결이 끊긴 사이는 모른다
            return
        was, self.was = self.was, busy
        if self.d["day"] != self.day():
            self.d = {"day": self.day(), "ok": 0, "fng": 0, "rng": 0, "last": 0}
        if was and not busy and not self.io.get("main", "M444"):
            c = self.io.get("main", "D441")
            k = BOX.get(c)
            if k:
                self.d[k] += 1
                self.d["last"] = c
                self._save()

    def _save(self) -> None:
        if self.store:
            try:
                save(self.store, json.dumps(self.d))
            except OSError as e:
                log.warning("생산 수 저장 실패: %s", e)
