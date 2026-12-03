"""MC 3E Binary PLC bridge with exponential backoff, 1Hz main-loop HB, and NG log rotation."""

from __future__ import annotations

import argparse
import glob
import json
import os
import queue
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pymcprotocol

try:
    import cv2
except ImportError:  # pragma: no cover - optional before setup.ps1
    cv2 = None  # type: ignore[assignment]

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.camera_utils import open_camera
from src.judges import (
    NG_SYSTEM_ERR,
    RES_NG,
    RES_PASS,
    Vision1Judge,
    Vision2Judge,
    flush_and_capture,
    imread_unicode,
    imwrite_unicode,
)


class MockCamera:
    """Folder-backed mock camera supporting grab() + retrieve() for offline testing."""

    def __init__(self, folder: str):
        self.paths = sorted(
            glob.glob(os.path.join(folder, "*.jpg")) + glob.glob(os.path.join(folder, "*.png"))
        )
        self.i = 0

    def grab(self) -> bool:
        return True

    def retrieve(self) -> tuple[bool, np.ndarray]:
        if not self.paths:
            return True, np.full((480, 640, 3), 220, dtype=np.uint8)
        img = imread_unicode(self.paths[self.i % len(self.paths)])
        self.i += 1
        return (img is not None), img


class MockPLC:
    """Interactive stdin mock PLC simulating M100/M105 triggers and D100..D106 latches."""

    def __init__(self, devs: dict[str, str], stop_event: threading.Event | None = None):
        self.devs = devs
        self.stop_event = stop_event
        self.bits = {v: 0 for v in devs.values() if v.startswith("M")}
        self.words = {v: 0 for v in devs.values() if v.startswith("D")}
        threading.Thread(target=self._cli, daemon=True).start()

    def _cli(self) -> None:
        print("[MOCK-PLC] 입력: 1 (V1_TRIG) | 2 (V2_TRIG) | q (종료)", flush=True)
        while True:
            try:
                cmd = input().strip().lower()
            except EOFError:
                break
            if cmd == "1":
                self.bits[self.devs["v1_trig"]] = 1
                print("[MOCK-PLC] V1_TRIG (M100) = 1", flush=True)
            elif cmd == "2":
                self.bits[self.devs["v2_trig"]] = 1
                print("[MOCK-PLC] V2_TRIG (M105) = 1", flush=True)
            elif cmd == "q":
                if self.stop_event is not None:
                    self.stop_event.set()
                break

    def batchread_bitunits(self, headdevice: str, readsize: int = 1) -> list[int]:
        return [self.bits.get(headdevice, 0)]

    def batchwrite_wordunits(self, headdevice: str, values: list[int]) -> None:
        base = int(headdevice[1:])
        for i, v in enumerate(values):
            self.words[f"D{base + i}"] = int(v)

    def batchwrite_bitunits(self, headdevice: str, values: list[int]) -> None:
        self.bits[headdevice] = int(values[0])
        if headdevice == self.devs["v1_done"] and values[0] == 1:
            print(
                f"[MOCK] V1 DONE -> {self.devs['v1_result']}={self.words.get(self.devs['v1_result'])}, "
                f"{self.devs['v1_ng_code']}={self.words.get(self.devs['v1_ng_code'])}",
                flush=True,
            )
            self.bits[self.devs["v1_trig"]] = 0
        elif headdevice == self.devs["v2_done"] and values[0] == 1:
            print(
                f"[MOCK] V2 DONE -> {self.devs['v2_result']}={self.words.get(self.devs['v2_result'])}, "
                f"{self.devs['v2_ng_code']}={self.words.get(self.devs['v2_ng_code'])}",
                flush=True,
            )
            self.bits[self.devs["v2_trig"]] = 0

    def close(self) -> None:
        pass


def open_cam(c: dict[str, Any]) -> Any:
    return open_camera(c)


def log_ng(lcfg: dict[str, Any], st: str, frame: np.ndarray, res: int, ng: int, dbg: dict[str, Any]) -> None:
    """Persist NG evidence image + JSON metadata and enforce 2,000-file rotation."""
    if res == RES_PASS and not lcfg.get("save_pass", False):
        return
    day_dir = Path(lcfg["ng_dir"]) / datetime.now().strftime("%Y%m%d")
    day_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%H%M%S_%f")[:-3]
    stem = f"{st}_r{res}_ng{ng}_{ts}"
    imwrite_unicode(day_dir / f"{stem}.jpg", frame, quality=92)
    (day_dir / f"{stem}.json").write_text(
        json.dumps({"ts": ts, "st": st, "res": res, "ng": ng, "dbg": dbg}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    imgs = sorted(Path(lcfg["ng_dir"]).rglob("*.jpg"), key=lambda p: p.stat().st_mtime)
    max_files = int(lcfg.get("max_files", 2000))
    for old in imgs[: max(0, len(imgs) - max_files)]:
        old.unlink(missing_ok=True)
        old.with_suffix(".json").unlink(missing_ok=True)


def write_result_then_done(plc: Any, devs: dict[str, str], st: str, res: int, ng: int) -> None:
    """Write RESULT/NG_CODE words BEFORE clearing BUSY and setting DONE (race-free)."""
    r_dev = devs["v1_result"] if st == "V1" else devs["v2_result"]
    b_dev = devs["v1_busy"] if st == "V1" else devs["v2_busy"]
    d_dev = devs["v1_done"] if st == "V1" else devs["v2_done"]
    plc.batchwrite_wordunits(headdevice=r_dev, values=[res, ng])
    plc.batchwrite_bitunits(headdevice=b_dev, values=[0])
    plc.batchwrite_bitunits(headdevice=d_dev, values=[1])


def main() -> None:
    ap = argparse.ArgumentParser(description="Vision-PLC MC 3E Binary Bridge")
    ap.add_argument("--config", default="configs/config.json")
    ap.add_argument("--mock-cam", action="store_true")
    ap.add_argument("--mock-plc", action="store_true")
    ap.add_argument("--preview", action="store_true")
    args = ap.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    devs = cfg["plc"]["devices"]

    model_path = Path(cfg["v1"]["model_path"])
    if args.mock_cam and not model_path.exists():
        v1_m = None
        print(f"[WARN] V1 모델 미존재({model_path}) -> Mock 카메라 V1은 PASS(mock)로 동작합니다.", flush=True)
    else:
        from ultralytics import YOLO

        v1_m = YOLO(str(model_path))

    v1_j = Vision1Judge(v1_m, cfg["v1"]["conf_thresh"], tuple(cfg["v1"]["expected_cw"]))
    calib_path = Path(cfg["v2"]["calib_path"])
    cal = json.loads(calib_path.read_text(encoding="utf-8")) if calib_path.exists() else cfg["v2"]["default_calib"]
    v2_j = Vision2Judge(cal)

    c1 = MockCamera("samples/v1") if args.mock_cam else open_cam(cfg["cameras"]["v1"])
    c2 = MockCamera("samples/v2") if args.mock_cam else open_cam(cfg["cameras"]["v2"])

    pq: queue.Queue[tuple[str, np.ndarray]] = queue.Queue(maxsize=2)
    if args.preview and cv2 is not None:
        def _pv() -> None:
            while True:
                t, im = pq.get()
                cv2.imshow(t, im)
                cv2.waitKey(1)

        threading.Thread(target=_pv, daemon=True).start()

    stop_event = threading.Event()
    plc = MockPLC(devs, stop_event=stop_event) if args.mock_plc else None
    backoffs, retry, p1, p2, hb, lhb = [1.0, 2.0, 4.0, 5.0], 0, 0, 0, 0, 0.0

    print(
        f"[BRIDGE] 시작 | mock_cam={args.mock_cam} | mock_plc={args.mock_plc} | "
        f"PLC={cfg['plc']['ip']}:{cfg['plc']['port']}",
        flush=True,
    )

    while not stop_event.is_set():
        try:
            if plc is None:
                cli = pymcprotocol.Type3E()
                cli.setaccessopt(commtype="binary")
                cli.connect(cfg["plc"]["ip"], int(cfg["plc"]["port"]))
                plc = cli
                retry = 0
                plc.batchwrite_bitunits(headdevice=devs["sys_ready"], values=[1])
                print(f"[PLC] 연결 완료 ({cfg['plc']['ip']}:{cfg['plc']['port']})", flush=True)

            now = time.monotonic()
            if now - lhb >= 1.0:  # 메인 루프 전용 1Hz Heartbeat
                hb ^= 1
                plc.batchwrite_bitunits(headdevice=devs["heartbeat"], values=[hb])
                lhb = now

            t1 = plc.batchread_bitunits(headdevice=devs["v1_trig"], readsize=1)[0]
            t2 = plc.batchread_bitunits(headdevice=devs["v2_trig"], readsize=1)[0]

            if p1 == 0 and t1 == 1:
                plc.batchwrite_bitunits(headdevice=devs["v1_busy"], values=[1])
                try:
                    fr = flush_and_capture(c1, cfg["cameras"]["v1"]["flush_grabs"])
                    r, ng, dbg = (RES_PASS, 0, {"mock": True}) if v1_m is None else v1_j.judge(fr)
                    log_ng(cfg["logging"], "V1", fr, r, ng, dbg)
                    if args.preview and not pq.full():
                        pq.put_nowait(("V1", fr))
                except Exception as exc:
                    r, ng = RES_NG, NG_SYSTEM_ERR
                    print(f"[V1-ERR] {exc}", flush=True)
                write_result_then_done(plc, devs, "V1", r, ng)
            elif p1 == 1 and t1 == 0:
                plc.batchwrite_bitunits(headdevice=devs["v1_done"], values=[0])

            if p2 == 0 and t2 == 1:
                plc.batchwrite_bitunits(headdevice=devs["v2_busy"], values=[1])
                try:
                    fr = flush_and_capture(c2, cfg["cameras"]["v2"]["flush_grabs"])
                    r, ng, dbg = v2_j.judge(fr)
                    log_ng(cfg["logging"], "V2", fr, r, ng, dbg)
                    if args.preview and not pq.full():
                        pq.put_nowait(("V2", fr))
                except Exception as exc:
                    r, ng = RES_NG, NG_SYSTEM_ERR
                    print(f"[V2-ERR] {exc}", flush=True)
                write_result_then_done(plc, devs, "V2", r, ng)
            elif p2 == 1 and t2 == 0:
                plc.batchwrite_bitunits(headdevice=devs["v2_done"], values=[0])

            p1, p2 = t1, t2
            time.sleep(0.02)
        except KeyboardInterrupt:
            break
        except Exception as err:
            w = backoffs[min(retry, len(backoffs) - 1)]
            retry += 1
            print(f"[RECONNECT {w:.1f}s] {err}", flush=True)
            if not args.mock_plc and plc is not None:
                try:
                    plc.close()
                except Exception:
                    pass
                plc = None
            p1, p2 = 0, 0
            time.sleep(w)


if __name__ == "__main__":
    main()
