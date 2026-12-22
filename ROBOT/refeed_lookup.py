"""R1이 재투입(201) 하우징의 빈 칸을 허브에서 조회한다 (GET <허브>:8771/retry-box, bridge/retry_box.py).

비전1이 본 빈 칸 -> R3가 넣은 RETRY-NG 박스 칸 -> R3가 201로 꺼낸 칸. 허브가 이 셋을 이어 둔 기록의 마지막 것을 읽는다.
읽기만 하고, 따로 도는 스레드라 로봇 루프는 네트워크를 기다리지 않는다. 허브가 꺼져 있으면 기록이 없는 것과 같다 (R1은 사람에게 묻는다).
"""
import json
import os
import threading
import time
import urllib.request

EVERY_S = 2.0


class RefeedLookup:
    def __init__(self, url, token=None, timeout_s=2.0):
        self.url = url.rstrip("/") + "/retry-box"
        self.token = token if token is not None else os.environ.get("PACK_HUB_TOKEN", "")
        self.timeout_s, self.error = timeout_s, "아직 못 읽음"
        self._last, self._stop = None, threading.Event()

    def start(self):
        threading.Thread(target=self._run, name="refeed-lookup", daemon=True).start()
        return self

    def stop(self):
        self._stop.set()

    def _run(self):
        while not self._stop.is_set():
            self.poll()
            self._stop.wait(EVERY_S)

    def poll(self):
        """한 번 읽는다. 실패해도 예외를 내지 않는다"""
        try:
            req = urllib.request.Request(self.url, headers={"Authorization": f"Bearer {self.token}"} if self.token else {})
            with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
                last = json.loads(r.read()).get("last_refeed")
            self._last = (last, time.monotonic()) if last else None
            self.error = ""
        except Exception as e:  # noqa: BLE001 - 허브 문제는 로봇에 닿지 않는다
            self.error = f"{type(e).__name__}: {e}"

    def last(self):
        """마지막 201 기록과 지금까지 지난 시간 age_s (허브 시계로 잰 값 + 읽은 뒤 지난 시간). 없으면 None"""
        got = self._last
        if not got or not isinstance(got[0].get("age_s"), (int, float)):
            return None
        return {**got[0], "age_s": got[0]["age_s"] + time.monotonic() - got[1]}
