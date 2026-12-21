"""A pulled V1 camera cable: found while idle or at a trigger, reopened without a restart."""

from __future__ import annotations

import time

import numpy as np
import pytest

from src.camera_guard import CameraGuard


class Cam:
    def __init__(self, value: int = 0):
        self.on, self.value, self.released = True, value, False

    def grab(self) -> bool:
        return self.on

    def retrieve(self):
        return True, np.full((2, 2, 3), self.value, dtype=np.uint8)

    def release(self) -> None:
        self.released = True


def until(test, seconds: float = 3.0) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if test():
            return True
        time.sleep(0.005)
    return False


def make(first: Cam, reopen, **kw) -> CameraGuard:
    return CameraGuard(first, reopen, **{"check_s": 0.02, "retry_s": 0.02, "lock_s": 0.1, **kw}).start()


def test_idle_drop_is_noticed_and_reopened() -> None:
    first, second, plugged = Cam(1), Cam(2), []

    def reopen(opening):
        if not plugged:
            raise RuntimeError("없음")
        opening()
        return second

    g = make(first, reopen)
    assert g.capture()[0, 0, 0] == 1 and g.info()["state"] == "ok"
    first.on = False
    assert until(lambda: g.cap is None and g.error == "없음") and first.released
    with pytest.raises(RuntimeError, match="카메라 끊김"):
        g.capture()
    plugged.append(1)
    assert until(lambda: g.state == "ok") and g.capture()[0, 0, 0] == 2 and g.error == ""
    g.stop()


def test_drop_seen_first_by_a_trigger_reopens_at_once() -> None:
    first, second = Cam(1), Cam(2)
    g = make(first, lambda opening: second, check_s=60)
    first.on = False
    with pytest.raises(RuntimeError, match="CAMERA_GRAB_FAILED"):
        g.capture()
    assert until(lambda: g.state == "ok") and g.capture()[0, 0, 0] == 2
    g.stop()


def test_trigger_does_not_wait_for_a_slow_reopen() -> None:
    first = Cam()

    def slow(opening):
        opening()
        time.sleep(1.0)
        return Cam(3)

    g = make(first, slow)
    first.on = False
    assert until(lambda: g.state == "opening")
    t = time.monotonic()
    with pytest.raises(RuntimeError):
        g.capture()
    assert time.monotonic() - t < 0.2
    assert until(lambda: g.state == "ok")
    g.stop()


def test_camera_without_a_picture_is_not_taken() -> None:
    first, dark, good = Cam(), Cam(), Cam(5)
    dark.on, queue = False, []
    queue += [dark, good]
    g = make(first, lambda opening: queue.pop(0))
    first.on = False
    assert until(lambda: g.cap is good) and dark.released and g.capture()[0, 0, 0] == 5
    g.stop()


def test_one_bad_grab_keeps_the_camera() -> None:
    first = Cam(1)
    answers = [False]
    first.grab = lambda: answers.pop() if answers else True
    g = make(first, lambda opening: pytest.fail("reopened"))
    assert until(lambda: not answers)
    time.sleep(0.4)
    assert g.cap is first and g.state == "ok"
    g.stop()


def test_recover_button_restarts_v1_the_same_way(monkeypatch) -> None:
    from fastapi.testclient import TestClient

    import station.app as app_mod

    calls, client = [], TestClient(app_mod.app)
    monkeypatch.setattr(app_mod, "LAST_START", {})
    monkeypatch.setattr(app_mod.BRIDGE, "start", lambda cmd: calls.append(cmd))
    monkeypatch.setattr(app_mod.BRIDGE, "stop", lambda: calls.append("stop"))
    monkeypatch.setattr(app_mod, "resolve_index", lambda cfg: 0)
    assert client.post("/api/bridge/restart").status_code == 409 and calls == []
    assert client.post("/api/bridge/start", json={"mock_cam": False, "mock_plc": False}).status_code == 200
    assert client.post("/api/bridge/restart").status_code == 200
    assert calls[1] == "stop" and calls[2] == calls[0]

    def gone(cfg):
        raise RuntimeError("카메라 없음")

    monkeypatch.setattr(app_mod, "resolve_index", gone)
    r = client.post("/api/bridge/restart")                 # the running V1 is left alone, it reconnects by itself
    assert r.status_code == 400 and "카메라 없음" in r.text and len(calls) == 3
