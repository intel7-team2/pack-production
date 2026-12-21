"""V1 (top cell polarity) MC 3E Binary PLC bridge: backoff reconnect, 1Hz heartbeat, NG log rotation.

This PC only runs V1. V2 (side lid) runs on its own PC (pack-production-vision-v2) with its own
bridge, port and heartbeat. On .140 (configs/config.json): trigger M460, PASS bit M121, done M461, heartbeat M465.
"""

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

from src.camera_guard import CameraGuard
from src.camera_utils import open_camera, warm_up
from src.plc_monitor import Monitor, TrackedPLC
from src.verdict_photos import save_in_background
from src.judges import (
    NG_LABELS,
    NG_SYSTEM_ERR,
    RES_NG,
    RES_PASS,
    Vision1Judge,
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
    """Interactive stdin mock PLC: type 1 to raise the V1 trigger; logs what DONE carries."""

    def __init__(self, devs: dict[str, str], stop_event: threading.Event | None = None):
        self.devs = devs
        self.stop_event = stop_event
        self.bits = {v: 0 for v in devs.values() if v.startswith("M")}
        self.words = {v: 0 for v in devs.values() if v.startswith("D")}
        threading.Thread(target=self._cli, daemon=True).start()

    def _cli(self) -> None:
        print(f"[MOCK-PLC] 입력: 1 (V1_TRIG {self.devs['v1_trig']}) | q (종료)", flush=True)
        while True:
            try:
                cmd = input().strip().lower()
            except EOFError:
                break
            if cmd == "1":
                self.bits[self.devs["v1_trig"]] = 1
                print(f"[MOCK-PLC] V1_TRIG ({self.devs['v1_trig']}) = 1", flush=True)
            elif cmd == "q":
                if self.stop_event is not None:
                    self.stop_event.set()
                break

    def batchread_bitunits(self, headdevice: str, readsize: int = 1) -> list[int]:
        return [self.bits.get(headdevice, 0)]

    def batchread_wordunits(self, headdevice: str, readsize: int = 1) -> list[int]:
        return [self.words.get(headdevice, 0)]

    def batchwrite_wordunits(self, headdevice: str, values: list[int]) -> None:
        base = int(headdevice[1:])
        for i, v in enumerate(values):
            self.words[f"D{base + i}"] = int(v)

    def batchwrite_bitunits(self, headdevice: str, values: list[int]) -> None:
        self.bits[headdevice] = int(values[0])
        if headdevice == self.devs["v1_done"] and values[0] == 1:
            shown = [f"{self.devs[k]}={self.bits.get(self.devs[k], self.words.get(self.devs[k]))}"
                     for k in ("v1_pass", "v1_result", "v1_ng_code") if self.devs.get(k)]
            print(f"[MOCK] V1 DONE -> {', '.join(shown)}", flush=True)
            self.bits[self.devs["v1_trig"]] = 0

    def close(self) -> None:
        pass


def open_cam(c: dict[str, Any]) -> Any:
    cap = open_camera(c)
    warm_up(cap)  # let auto white balance settle so the first trigger is not blue-tinted
    return cap


def reopen_cam(c: dict[str, Any], opening: Any) -> Any:
    """open_cam for CameraGuard: say when the device answered, and do not settle a camera that sends no picture."""
    cap = open_camera(c)
    opening()
    if not cap.read()[0]:
        cap.release()
        raise RuntimeError("카메라는 열렸지만 영상이 없습니다")
    warm_up(cap)
    return cap


def log_ng(lcfg: dict[str, Any], st: str, frame: np.ndarray, res: int, ng: int, dbg: dict[str, Any]) -> str | None:
    """Persist NG evidence image + JSON metadata and enforce 2,000-file rotation."""
    if res == RES_PASS and not lcfg.get("save_pass", False):
        return None
    day_dir = Path(lcfg["ng_dir"]) / datetime.now().strftime("%Y%m%d")
    day_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%H%M%S_%f")[:-3]
    stem = f"{st}_r{res}_ng{ng}_{ts}"
    img_path = day_dir / f"{stem}.jpg"
    imwrite_unicode(img_path, frame, quality=92)
    (day_dir / f"{stem}.json").write_text(
        json.dumps({"ts": ts, "st": st, "res": res, "ng": ng, "dbg": dbg}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    imgs = sorted(Path(lcfg["ng_dir"]).rglob("*.jpg"), key=lambda p: p.stat().st_mtime)
    max_files = int(lcfg.get("max_files", 2000))
    for old in imgs[: max(0, len(imgs) - max_files)]:
        old.unlink(missing_ok=True)
        old.with_suffix(".json").unlink(missing_ok=True)
    return str(img_path)


def hub_payload(res: int, ng: int, dbg: dict[str, Any], evidence_path: str | None = None) -> dict[str, Any]:
    """What V1 tells the hub about one verdict (attached to the PLC's pack.inspected).

    cells  what each slot holds as this camera sees it ({"A": "neg", "B": "empty", ...}), when all four (or six) were found
    fill   only for a RETRY-NG pack (M467): the cell each empty slot still needs ([{"slot": "B", "want": "pos"}]).
           The hub keeps it with the RETRY-NG box slot, so the 201 refeed can say what to put back where."""
    payload: dict[str, Any] = {"result": "OK" if res == RES_PASS else "NG", "ng_code": int(ng)}
    if "min_conf" in dbg:
        payload["confidence"] = float(dbg["min_conf"])
    if evidence_path:
        payload["evidence"] = evidence_path
    if dbg.get("cells"):
        payload["cells"] = dict(dbg["cells"])
    if dbg.get("retry"):
        payload["retry"] = True
        payload["fill"] = list(dbg.get("fill") or [])
    return payload


def write_result_then_done(plc: Any, devs: dict[str, str], res: int, ng: int, retry: bool = False) -> None:
    """Result first, DONE last (race-free). .140 reads the PASS bit (M121, 1 = PASS) when DONE (M461) rises.
    v1_retry (M467) = NG only because a cell is missing: the ladders carry it to R3 as D312 = 103 (RETRY-NG).
    Result/NG words and BUSY are written only when the config names them (.140 has none)."""
    if devs.get("v1_result"):
        plc.batchwrite_wordunits(headdevice=devs["v1_result"], values=[res, ng])
    if devs.get("v1_pass"):
        plc.batchwrite_bitunits(headdevice=devs["v1_pass"], values=[1 if res == RES_PASS else 0])
    if devs.get("v1_retry"):
        plc.batchwrite_bitunits(headdevice=devs["v1_retry"], values=[1 if retry and res != RES_PASS else 0])
    if devs.get("v1_busy"):
        plc.batchwrite_bitunits(headdevice=devs["v1_busy"], values=[0])
    plc.batchwrite_bitunits(headdevice=devs["v1_done"], values=[1])


def clear_done(plc: Any, devs: dict[str, str]) -> None:
    """DONE off, and the PASS bit to NG: nothing left for the ladder to read as a verdict."""
    plc.batchwrite_bitunits(headdevice=devs["v1_done"], values=[0])
    for key in ("v1_pass", "v1_retry"):
        if devs.get(key):
            plc.batchwrite_bitunits(headdevice=devs[key], values=[0])


def main() -> None:
    ap = argparse.ArgumentParser(description="V1 Vision-PLC MC 3E Binary Bridge")
    ap.add_argument("--config", default="configs/config.json")
    ap.add_argument("--mock-cam", action="store_true")
    ap.add_argument("--mock-plc", action="store_true")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--hub", default="", help="Pack line hub URL (e.g. http://127.0.0.1:8771)")
    ap.add_argument("--monitor", action="store_true", help="Print @MON lines for the station's 05 tab")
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

    v1_j = Vision1Judge.from_config(v1_m, cfg["v1"])
    if v1_m is not None:
        # The first inference takes seconds (GPU setup); do it now, not inside .140's 8 s limit (T12).
        v1_j.judge(np.zeros((720, 1280, 3), dtype=np.uint8))

    c1 = MockCamera("samples/v1") if args.mock_cam else open_cam(cfg["cameras"]["v1"])

    ccfg = cfg["cameras"]["v1"]
    cam = CameraGuard(c1, (lambda opening: MockCamera("samples/v1")) if args.mock_cam else
                      (lambda opening: reopen_cam(ccfg, opening)), ccfg["flush_grabs"])
    if not args.mock_cam:
        cam.start()

    pq: queue.Queue[tuple[str, np.ndarray]] = queue.Queue(maxsize=2)
    if args.preview and cv2 is not None:
        def _pv() -> None:
            while True:
                t, im = pq.get()
                cv2.imshow(t, im)
                cv2.waitKey(1)

        threading.Thread(target=_pv, daemon=True).start()

    stop_event = threading.Event()
    plc = TrackedPLC(MockPLC(devs, stop_event=stop_event)) if args.mock_plc else None
    mon = Monitor(args.monitor, cfg["plc"], args.mock_plc, args.mock_cam)
    backoffs, retry, p1, hb, lhb = [1.0, 2.0, 4.0, 5.0], 0, 0, 0, 0.0

    hub = None
    if args.hub:
        try:
            from src.hub_client import HubClient

            hub = HubClient(args.hub, "V1", "logs/v1_events.jsonl", info={"script": "vision_plc_bridge.py"}).start()
        except Exception as e:
            print(f"[HUB] 준비 실패, 허브 없이 진행: {e}", flush=True)

    print(
        f"[BRIDGE-V1] 시작 | mock_cam={args.mock_cam} | mock_plc={args.mock_plc} | "
        f"PLC={cfg['plc']['ip']}:{cfg['plc']['port']}",
        flush=True,
    )

    try:
        while not stop_event.is_set():
            try:
                mon.info["camera"] = cam.info()
                if plc is None:
                    if retry == 0:  # on a retry keep showing why the last attempt failed
                        mon.state("connecting")
                    cli = pymcprotocol.Type3E()
                    cli.setaccessopt(commtype="binary")
                    cli.connect(cfg["plc"]["ip"], int(cfg["plc"]["port"]))
                    plc = TrackedPLC(cli)
                    retry = 0
                    # .140 reads M461 + M121 as levels, not an edge: a DONE left on from before a link drop or
                    # restart would pass the next pack on the old verdict. Start every connection from DONE off.
                    clear_done(plc, devs)
                    if devs.get("sys_ready"):
                        plc.batchwrite_bitunits(headdevice=devs["sys_ready"], values=[1])
                    print(f"[PLC] 연결 완료 ({cfg['plc']['ip']}:{cfg['plc']['port']})", flush=True)

                now = time.monotonic()
                if now - lhb >= 1.0:  # 메인 루프 전용 1Hz Heartbeat
                    hb ^= 1
                    plc.batchwrite_bitunits(headdevice=devs["heartbeat"], values=[hb])
                    lhb = now

                t1 = plc.batchread_bitunits(headdevice=devs["v1_trig"], readsize=1)[0]

                if p1 == 0 and t1 == 1:
                    t_trig = time.monotonic()
                    if devs.get("v1_busy"):
                        plc.batchwrite_bitunits(headdevice=devs["v1_busy"], values=[1])
                    fr = None
                    dbg: dict[str, Any] = {}
                    try:
                        fr = cam.capture()
                        r, ng, dbg = (RES_PASS, 0, {"mock": True}) if v1_m is None else v1_j.judge(fr)
                    except Exception as exc:
                        r, ng, dbg = RES_NG, NG_SYSTEM_ERR, {"error": str(exc), "reason": str(exc)}
                        print(f"[V1-ERR] {exc}", flush=True)

                    write_result_then_done(plc, devs, r, ng, bool(dbg.get("retry")))
                    when = mon.verdict(plc, devs, r, ng, NG_LABELS.get(ng, str(ng)), (time.monotonic() - t_trig) * 1000, dbg)
                    if when and fr is not None:
                        save_in_background(when, fr, r, ng, dbg)

                    evidence_path: str | None = None
                    if fr is not None:
                        try:
                            evidence_path = log_ng(cfg["logging"], "V1", fr, r, ng, dbg)
                        except Exception as exc:
                            print(f"[LOG-NG] 저장 실패 (판정·PLC 영향 없음): {exc}", flush=True)
                        if args.preview and not pq.full():
                            try:
                                pq.put_nowait(("V1", fr))
                            except Exception:
                                pass

                    if hub:
                        try:
                            hub.report("pack.inspected", hub_payload(r, ng, dbg, evidence_path))
                        except Exception as e:
                            print(f"[HUB] {e}", flush=True)
                elif t1 == 0 and p1 == 1:
                    clear_done(plc, devs)
                else:
                    mon.poll(plc)

                p1 = t1
                time.sleep(0.02)
            except KeyboardInterrupt:
                break
            except Exception as err:
                w = backoffs[min(retry, len(backoffs) - 1)]
                retry += 1
                print(f"[RECONNECT {w:.1f}s] {err}", flush=True)
                mon.state("reconnecting", error=str(err))
                if not args.mock_plc and plc is not None:
                    try:
                        plc.close()
                    except Exception:
                        pass
                    plc = None
                p1 = 0
                time.sleep(w)
    finally:
        cam.stop()
        if hub:
            try:
                hub.stop()
            except Exception as e:
                print(f"[HUB] 종료 실패: {e}", flush=True)


if __name__ == "__main__":
    main()
