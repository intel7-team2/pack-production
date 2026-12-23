"""기억 파일(정지 기억 · 선반 · 생산 수 …)과 기록(jsonl)을 디스크에 적는다 (V4.5, 12/23).

- 안 깨지게: 곧바로 덮어쓰면, 적는 도중에 디스크가 꽉 차거나 전원이 나갈 때 앞 내용까지 사라진다 (12/22 저녁 서버 PC 의 C 드라이브가 0.2 GB 남은 일).
  옆에 다 적은 뒤 한 번에 바꾼다. 못 적으면 앞 내용이 그대로 남는다.
- 안 기다리게: 적는 일은 따로 도는 줄(스레드) 하나가 한다. 디스크가 바쁘면 한 번 적는 데 몇 초가 걸리기도 하는데,
  그동안 긴급 정지가 같은 자물쇠를 기다리면 벨트가 그만큼 늦게 선다 (12/23 시험: 디스크가 바쁠 때 정지가 5초 늦음).
"""
from __future__ import annotations

import atexit
import ctypes
import logging
import os
import shutil
import sys
import threading
import time
from pathlib import Path

log = logging.getLogger("panel.keep")


class _Writer:
    def __init__(self):
        self.cv = threading.Condition()
        self.q: dict = {}                                      # {(파일, 적는 법): 내용}. 같은 파일을 또 적으면 마지막 것만, 기록은 이어 붙인다
        self.now = None                                        # 지금 적는 파일
        self.th: threading.Thread | None = None

    def put(self, path: Path, kind: str, text: str) -> None:
        with self.cv:
            k = (path, kind)
            self.q[k] = self.q[k] + text if kind == "a" and k in self.q else text
            if self.th is None or not self.th.is_alive():
                self.th = threading.Thread(target=self._run, name="keep", daemon=True)
                self.th.start()
            self.cv.notify_all()

    def _run(self) -> None:
        while True:
            with self.cv:
                while not self.q:
                    self.cv.wait()
                (path, kind), text = next(iter(self.q.items()))
                del self.q[path, kind]
                self.now = path
            try:
                write(path, kind, text)
            except Exception as e:  # noqa: BLE001 — 못 적어도 라인 · 화면은 그대로
                log.warning("못 적음 %s: %s", path.name, e)
            with self.cv:
                self.now = None
                self.cv.notify_all()

    def wait(self, path: Path | None, s: float) -> bool:
        end = time.monotonic() + s
        with self.cv:
            while (self.q or self.now) if path is None else (self.now == path or any(p == path for p, _ in self.q)):
                left = end - time.monotonic()
                if left <= 0:
                    return False
                self.cv.wait(left)
        return True


def write(path: Path, kind: str, text: str | None) -> None:
    if text is None:
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        return
    if kind == "a":
        with open(path, "a", encoding="utf-8") as f:
            f.write(text)
        return
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


_W = _Writer()


def save(path, text: str) -> None:
    """기억 파일을 통째로. 바로 돌아온다"""
    if isinstance(path, Path):
        _W.put(path, "w", text)
    else:                                                      # 시험용 대역 (write_text 만 있음)
        path.write_text(text, encoding="utf-8")


def add(path: Path, row: str) -> None:
    """기록 파일에 한 줄. 바로 돌아온다"""
    _W.put(path, "a", row.rstrip("\n") + "\n")


def drop(path) -> None:
    """기억 파일을 지운다 (적으려던 것이 있으면 그것도 버린다)"""
    if isinstance(path, Path):
        _W.put(path, "w", None)
    else:
        path.unlink(missing_ok=True)


def has(path) -> bool:
    """있나. 적으려던 것이 있으면 다 적은 뒤에 본다"""
    if isinstance(path, Path):
        _W.wait(path, 5.0)
    return path.exists()


def load(path) -> str:
    """적는 중이면 다 적은 뒤에 읽는다"""
    if isinstance(path, Path):
        _W.wait(path, 5.0)
    return path.read_text(encoding="utf-8")


def flush(s: float = 5.0) -> bool:
    return _W.wait(None, s)


atexit.register(flush, 3.0)


class _Mem(ctypes.Structure):
    _fields_ = [("n", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(k, ctypes.c_ulonglong) for k in ("phys", "phys_free", "commit", "commit_free", "virt", "virt_free", "ext")]


def room(where: Path) -> tuple[float | None, float | None]:
    """(남은 디스크 GB, 남은 메모리 GB). 못 재면 None"""
    try:
        disk = shutil.disk_usage(str(where)).free / 1e9
    except OSError:
        disk = None
    mem = None
    if sys.platform == "win32":
        m = _Mem(n=ctypes.sizeof(_Mem))
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            mem = m.commit_free / 1e9
    return disk, mem
