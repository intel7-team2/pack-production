"""Shared live USB camera sessions for the web station (live preview + still capture).

Each camera (v1/v2) is opened with the same locked DirectShow settings used on the
line (`open_camera`), read continuously by one background thread, and released
automatically after `idle_timeout` seconds without any viewer or capture so the
PLC bridge or `capture_dataset.py` can take the device.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Callable

from src.camera_utils import ColorSettle, cv2, open_camera


class LiveCamera:
    def __init__(self, name: str, cfg_loader: Callable[[], dict[str, Any]], idle_timeout: float = 180.0):
        self.name = name
        self.cfg_loader = cfg_loader
        self.idle_timeout = idle_timeout
        self.lock = threading.Lock()
        self.cap: Any = None
        self.thread: threading.Thread | None = None
        self.frame: Any = None
        self.frame_seq = 0
        self.last_access = 0.0
        self.error: str | None = None
        self.stop_flag = threading.Event()
        self.settle = ColorSettle()

    # ----- lifecycle -----
    def _ensure_running(self) -> None:
        with self.lock:
            self.last_access = time.monotonic()
            if self.thread is not None and self.thread.is_alive():
                return
            cam_cfg = self.cfg_loader()["cameras"][self.name]
            self.error = None
            self.frame = None
            self.settle = ColorSettle()
            self.cap = open_camera(cam_cfg)  # raises RuntimeError if the device cannot be opened
            self.stop_flag.clear()
            self.thread = threading.Thread(target=self._reader, name=f"cam-{self.name}", daemon=True)
            self.thread.start()

    def _reader(self) -> None:
        cap = self.cap
        fails = 0
        try:
            while not self.stop_flag.is_set():
                if time.monotonic() - self.last_access > self.idle_timeout:
                    break
                ok, frame = cap.read()
                if not ok or frame is None:
                    fails += 1
                    if fails > 50:
                        self.error = "카메라 프레임을 읽을 수 없습니다 (연결 해제 또는 다른 프로그램이 사용 중)."
                        break
                    time.sleep(0.02)
                    continue
                fails = 0
                self.settle.update(frame, time.monotonic())
                with self.lock:
                    self.frame = frame
                    self.frame_seq += 1
        finally:
            try:
                cap.release()
            except Exception:
                pass
            with self.lock:
                self.cap = None
                self.frame = None

    def release(self) -> None:
        self.stop_flag.set()
        t = self.thread
        if t is not None and t.is_alive():
            t.join(timeout=3)

    # ----- access -----
    def latest(self, wait_new: bool = False, timeout: float = 3.0) -> Any:
        """Return the newest frame; with wait_new, wait for a frame grabbed after this call.

        wait_new is for stills that get judged or saved: it also waits until the colours of a
        just-opened camera have settled (see ColorSettle), so the still is not blue-tinted.
        """
        self._ensure_running()
        if wait_new:
            timeout = max(timeout, self.settle.max_s + 3.0)
        with self.lock:
            start_seq = self.frame_seq
        deadline = time.monotonic() + timeout
        # Skip a few frames for a fresh still (drop stale driver buffers, like flush_and_capture).
        need = start_seq + (3 if wait_new else 0)
        while time.monotonic() < deadline:
            with self.lock:
                self.last_access = time.monotonic()
                settled = self.settle.settled or not wait_new
                if self.frame is not None and self.frame_seq >= max(need, 1) and settled:
                    return self.frame.copy()
            if self.thread is None or not self.thread.is_alive():
                break
            time.sleep(0.01)
        raise RuntimeError(self.error or f"카메라({self.name})에서 프레임을 받지 못했습니다.")

    def jpeg(self, quality: int = 80, wait_new: bool = False) -> bytes:
        frame = self.latest(wait_new=wait_new)
        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
        if not ok:
            raise RuntimeError("JPEG 인코딩 실패")
        return buf.tobytes()

    def status(self) -> dict[str, Any]:
        running = self.thread is not None and self.thread.is_alive()
        shape = None
        with self.lock:
            if self.frame is not None:
                shape = [int(self.frame.shape[1]), int(self.frame.shape[0])]
        return {"running": running, "resolution": shape, "error": self.error}


class CameraHub:
    def __init__(self, cfg_loader: Callable[[], dict[str, Any]]):
        # one live session per camera in config.json (V1 PC: "v1", V2 PC: "v2")
        self.cams = {name: LiveCamera(name, cfg_loader) for name in cfg_loader()["cameras"]}

    def get(self, name: str) -> LiveCamera:
        if cv2 is None:
            raise RuntimeError("OpenCV(cv2)가 설치되지 않았습니다. 먼저 setup.ps1을 실행하세요.")
        if name not in self.cams:
            raise KeyError(name)
        return self.cams[name]

    def release_all(self) -> None:
        for cam in self.cams.values():
            cam.release()

    def status(self) -> dict[str, Any]:
        return {name: cam.status() for name, cam in self.cams.items()}
