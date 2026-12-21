"""Keeps the V1 camera alive: notices a pulled USB cable and opens the camera again when it is back.

An OpenCV capture never recovers from a USB drop, even after the cable is plugged in again, so every pack
after it became NG 999 until someone restarted V1 (12/21). Everything slow (release, open, colour settling)
runs on this class's own thread: the bridge loop keeps its 1 Hz heartbeat and PLC handshake.
A trigger that comes while the camera is gone still fails at once, so the pack is NG as before.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Callable

from src.judges import flush_and_capture


class CameraGuard:
    """state: "ok" | "lost" (not found yet, trying) | "opening" (found, waiting for the picture to settle)"""

    def __init__(self, cap: Any, reopen: Callable[[], Any], flush_grabs: int = 5,
                 check_s: float = 1.0, retry_s: float = 2.0, lock_s: float = 1.0):
        self.cap, self.reopen, self.flush_grabs = cap, reopen, flush_grabs
        self.check_s, self.retry_s, self.lock_s = check_s, retry_s, lock_s
        self.lock = threading.Lock()       # held only for a grab, never while opening
        self.wake, self.stopping = threading.Event(), False
        self.state, self.error = "ok", ""
        self.thread = threading.Thread(target=self._run, name="v1-camera-guard", daemon=True)

    def start(self) -> "CameraGuard":
        self.thread.start()
        return self

    def stop(self) -> None:
        self.stopping = True
        self.wake.set()

    def info(self) -> dict[str, str]:
        return {"state": self.state, "error": self.error}

    def capture(self) -> Any:
        """One fresh frame for a trigger, or RuntimeError. Never waits for a reconnect."""
        if not self.lock.acquire(timeout=self.lock_s):
            raise RuntimeError("카메라 응답 없음")
        try:
            if self.cap is None:
                raise RuntimeError("카메라 끊김 (다시 연결하는 중)")
            try:
                return flush_and_capture(self.cap, self.flush_grabs)
            except Exception as exc:
                self.state, self.error = "lost", str(exc)
                self.wake.set()                          # reopen now, not at the next check
                raise RuntimeError(f"카메라 끊김 ({exc})") from exc
        finally:
            self.lock.release()

    def _alive(self) -> bool:
        for last in (False, True):                       # one bad grab alone is not a pulled cable
            with self.lock:
                if self.state == "lost":
                    return False
                try:
                    if self.cap.grab():
                        return True
                except Exception:  # noqa: BLE001
                    pass
            if not last:
                time.sleep(0.2)
        return False

    def _run(self) -> None:
        while not self.stopping:
            self.wake.wait(self.check_s if self.cap is not None else self.retry_s)
            self.wake.clear()
            if self.stopping:
                return
            try:
                if self.cap is not None:
                    if self._alive():
                        continue
                    print("[CAM] V1 카메라 끊김 -> 다시 연결 시도", flush=True)
                    with self.lock:
                        old, self.cap, self.state = self.cap, None, "lost"
                    try:
                        old.release()
                    except Exception:  # noqa: BLE001
                        pass
                self._connect()
            except Exception as exc:  # noqa: BLE001 - the guard must keep trying
                if str(exc) != self.error:
                    print(f"[CAM] {exc}", flush=True)
                self.state, self.error = "lost", str(exc)

    def _connect(self) -> None:
        def opening() -> None:
            self.state = "opening"

        cap = self.reopen(opening)
        try:
            flush_and_capture(cap, self.flush_grabs)     # opened but no picture = not back yet
        except Exception:
            cap.release()
            raise
        with self.lock:
            self.cap, self.state, self.error = cap, "ok", ""
        print("[CAM] V1 카메라 다시 연결됨", flush=True)
