"""V2 (side lid) MC 3E Binary PLC bridge: backoff reconnect, 1Hz heartbeat, NG log rotation.

This PC only runs V2. V1 (top cell polarity) runs on its own PC with its own bridge, so the
heartbeat / sys_ready bits in config.json must be this PC's own bits, not V1's.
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

from src.camera_utils import open_camera, warm_up
from src.judges import (
    NG_SYSTEM_ERR,
    NG_V2_LID_LIFTED,
    NG_V2_LID_MISSING,
    RES_NG,
    RES_PASS,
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
    """Interactive stdin mock PLC simulating the V2 trigger and result latches."""

    def __init__(self, devs: dict[str, str], stop_event: threading.Event | None = None):
        self.devs = devs
        self.stop_event = stop_event
        self.bits = {v: 0 for v in devs.values() if v.startswith("M")}
        self.words = {v: 0 for v in devs.values() if v.startswith("D")}
        threading.Thread(target=self._cli, daemon=True).start()

    def _cli(self) -> None:
        print(f"[MOCK-PLC] 입력: 2 (V2_TRIG {self.devs['v2_trig']}) | q (종료)", flush=True)
        while True:
            try:
                cmd = input().strip().lower()
            except EOFError:
                break
            if cmd == "2":
                self.bits[self.devs["v2_trig"]] = 1
                print(f"[MOCK-PLC] V2_TRIG ({self.devs['v2_trig']}) = 1", flush=True)
            elif cmd == "q":
                if self.stop_event is not None:
                    self.stop_event.set()
                break

    def batchread_bitunits(self, headdevice: str, readsize: int = 1) -> list[int]:
        prefix = headdevice[0]
        base = int(headdevice[1:])
        return [self.bits.get(f"{prefix}{base + i}", 0) for i in range(readsize)]

    def batchwrite_wordunits(self, headdevice: str, values: list[int]) -> None:
        prefix = headdevice[0]
        base = int(headdevice[1:])
        for i, v in enumerate(values):
            self.words[f"{prefix}{base + i}"] = int(v)

    def batchwrite_bitunits(self, headdevice: str, values: list[int]) -> None:
        prefix = headdevice[0]
        base = int(headdevice[1:])
        for i, v in enumerate(values):
            self.bits[f"{prefix}{base + i}"] = int(v)
        if headdevice == self.devs["v2_done"] and values[0] == 1:
            pass_dev = self.devs.get("v2_pass")
            pass_str = f", {pass_dev}={self.bits.get(pass_dev)}" if pass_dev else ""
            chk_keys = ("v2_chk_exist", "v2_chk_dir", "v2_chk_lift", "v2_chk_tilt")
            chk_parts = [f"{self.devs[k]}={self.bits.get(self.devs[k])}" for k in chk_keys if k in self.devs]
            chk_str = f" [{', '.join(chk_parts)}]" if chk_parts else ""
            print(
                f"[MOCK] V2 DONE -> {self.devs['v2_result']}={self.words.get(self.devs['v2_result'])}, "
                f"{self.devs['v2_ng_code']}={self.words.get(self.devs['v2_ng_code'])}{pass_str}{chk_str}",
                flush=True,
            )
            self.bits[self.devs["v2_trig"]] = 0

    def close(self) -> None:
        pass


def open_cam(c: dict[str, Any]) -> Any:
    cap = open_camera(c)
    warm_up(cap)  # let auto white balance settle so the first trigger is not tinted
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


def _parse_dec_device(dev: str) -> tuple[str, int] | None:
    """Split a decimal PLC device name (e.g. 'D256', 'M246') into (prefix, index)."""
    if len(dev) >= 2 and dev[0] in {"M", "D"} and dev[1:].isdigit():
        return dev[0], int(dev[1:])
    return None


def _are_consecutive_devices(dev_list: list[str]) -> bool:
    """Return True when devices share a decimal prefix and increment by +1 each step."""
    parsed = [_parse_dec_device(d) for d in dev_list]
    if not parsed or any(p is None for p in parsed):
        return False
    prefix, start = parsed[0]  # type: ignore[misc]
    return all(p == prefix and idx == start + offset for offset, (p, idx) in enumerate(parsed))  # type: ignore[misc]


def compute_v2_detail_bits(res: int, ng: int, dbg: dict[str, Any] | None = None) -> dict[str, int]:
    """Derive M122 pass bit and optional HMI R2-03 check bits (M246..M249) from V2 verdict."""
    pass_bit = 1 if res == RES_PASS else 0
    if res == RES_PASS:
        return {"pass_bit": 1, "exist_bit": 1, "dir_bit": 1, "lift_bit": 1, "tilt_bit": 1}
    if ng in (NG_V2_LID_MISSING, NG_SYSTEM_ERR):
        return {"pass_bit": 0, "exist_bit": 0, "dir_bit": 0, "lift_bit": 0, "tilt_bit": 0}
    # NG_V2_LID_LIFTED (202): lid body exists, but orientation/seating failed (lifted)
    info = dbg or {}
    lift_max = float(info.get("lift_max_px", 4.0) or 4.0)
    tilt_px = abs(float(info.get("tilt_px", 0.0) or 0.0))
    tilt_bit = 0 if tilt_px > lift_max else 1
    return {
        "pass_bit": pass_bit,
        "exist_bit": 1,
        "dir_bit": 0,
        "lift_bit": 0 if ng == NG_V2_LID_LIFTED else 1,
        "tilt_bit": tilt_bit,
    }


def write_result_then_done(
    plc: Any,
    devs: dict[str, str],
    res: int,
    ng: int,
    dbg: dict[str, Any] | None = None,
) -> None:
    """Write result words/bits (D256/D257, M122, M246..M249) BEFORE clearing BUSY and setting DONE."""
    res_dev = devs["v2_result"]
    ng_dev = devs.get("v2_ng_code")
    if ng_dev is None or _are_consecutive_devices([res_dev, ng_dev]):
        plc.batchwrite_wordunits(headdevice=res_dev, values=[res, ng])
    else:
        plc.batchwrite_wordunits(headdevice=res_dev, values=[res])
        plc.batchwrite_wordunits(headdevice=ng_dev, values=[ng])

    bits = compute_v2_detail_bits(res, ng, dbg)
    if devs.get("v2_pass"):
        plc.batchwrite_bitunits(headdevice=devs["v2_pass"], values=[bits["pass_bit"]])

    # Optional HMI R2-03 detail bits (M246..M249); failures here must not block DONE/M122.
    chk_pairs = [
        ("v2_chk_exist", bits["exist_bit"]),
        ("v2_chk_dir", bits["dir_bit"]),
        ("v2_chk_lift", bits["lift_bit"]),
        ("v2_chk_tilt", bits["tilt_bit"]),
    ]
    present = [(devs[k], val) for k, val in chk_pairs if devs.get(k)]
    if present:
        try:
            chk_devs = [d for d, _ in present]
            chk_vals = [v for _, v in present]
            if _are_consecutive_devices(chk_devs):
                plc.batchwrite_bitunits(headdevice=chk_devs[0], values=chk_vals)
            else:
                for dev, val in present:
                    plc.batchwrite_bitunits(headdevice=dev, values=[val])
        except Exception as exc:
            print(f"[WARN] 상세 표시 비트 쓰기 실패(무시): {exc}", flush=True)

    plc.batchwrite_bitunits(headdevice=devs["v2_busy"], values=[0])
    plc.batchwrite_bitunits(headdevice=devs["v2_done"], values=[1])


def main() -> None:
    ap = argparse.ArgumentParser(description="V2 Vision-PLC MC 3E Binary Bridge")
    ap.add_argument("--config", default="configs/config.json")
    ap.add_argument("--mock-cam", action="store_true")
    ap.add_argument("--mock-plc", action="store_true")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--hub", default="", help="Pack line hub URL (e.g. http://127.0.0.1:8771)")
    args = ap.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    devs = cfg["plc"]["devices"]

    calib_path = Path(cfg["v2"]["calib_path"])
    cal = json.loads(calib_path.read_text(encoding="utf-8")) if calib_path.exists() else cfg["v2"]["default_calib"]
    if "edge_roi" not in cal:
        print("[WARN] 예전 형식(top_roi/dir_roi) 캘리브레이션 -> 기본값으로 동작합니다. 웹 02탭에서 다시 잡으세요.", flush=True)
        cal = cfg["v2"]["default_calib"]
    v2_j = Vision2Judge(cal)

    cam = MockCamera("samples/v2") if args.mock_cam else open_cam(cfg["cameras"]["v2"])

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
    backoffs, retry, prev, hb, lhb = [1.0, 2.0, 4.0, 5.0], 0, 0, 0, 0.0

    hub = None
    if args.hub:
        try:
            from src.hub_client import HubClient

            hub = HubClient(args.hub, "V2", "logs/v2_events.jsonl", info={"script": "vision_plc_bridge.py"}).start()
            print(f"[HUB] 보고 시작 -> {args.hub}", flush=True)
        except Exception as e:
            print(f"[HUB] 준비 실패, 허브 없이 진행: {e}", flush=True)

    print(
        f"[BRIDGE-V2] 시작 | mock_cam={args.mock_cam} | mock_plc={args.mock_plc} | "
        f"PLC={cfg['plc']['ip']}:{cfg['plc']['port']}" + (f" | hub={args.hub}" if args.hub else ""),
        flush=True,
    )

    try:
        while not stop_event.is_set():
            try:
                if plc is None:
                    cli = pymcprotocol.Type3E()
                    cli.setaccessopt(commtype="binary")
                    cli.connect(cfg["plc"]["ip"], int(cfg["plc"]["port"]))
                    plc = cli
                    retry = 0
                    for clear_key in ("v2_done", "v2_pass"):
                        if devs.get(clear_key):
                            plc.batchwrite_bitunits(headdevice=devs[clear_key], values=[0])
                    plc.batchwrite_bitunits(headdevice=devs["sys_ready"], values=[1])
                    print(f"[PLC] 연결 완료 ({cfg['plc']['ip']}:{cfg['plc']['port']})", flush=True)

                now = time.monotonic()
                if now - lhb >= 1.0:  # 메인 루프 전용 1Hz Heartbeat
                    hb ^= 1
                    plc.batchwrite_bitunits(headdevice=devs["heartbeat"], values=[hb])
                    lhb = now

                trig = plc.batchread_bitunits(headdevice=devs["v2_trig"], readsize=1)[0]

                if prev == 0 and trig == 1:
                    plc.batchwrite_bitunits(headdevice=devs["v2_busy"], values=[1])
                    dbg: dict[str, Any] = {}
                    fr = None
                    try:
                        fr = flush_and_capture(cam, cfg["cameras"]["v2"]["flush_grabs"])
                        r, ng, dbg = v2_j.judge(fr)
                    except Exception as exc:
                        r, ng = RES_NG, NG_SYSTEM_ERR
                        dbg = {"error": str(exc)}
                        print(f"[V2-ERR] {exc}", flush=True)

                    write_result_then_done(plc, devs, r, ng, dbg)
                    verdict = "PASS" if r == RES_PASS else f"NG({ng})"
                    lift_txt = f", lift={dbg['lift_px']}px" if "lift_px" in dbg else ""
                    print(
                        f"[V2] {verdict} -> {devs['v2_result']}={r}, {devs['v2_ng_code']}={ng}"
                        + (f", {devs['v2_pass']}={1 if r == RES_PASS else 0}" if devs.get("v2_pass") else "")
                        + lift_txt,
                        flush=True,
                    )

                    evidence_path: str | None = None
                    if fr is not None:
                        try:
                            evidence_path = log_ng(cfg["logging"], "V2", fr, r, ng, dbg)
                        except Exception as exc:
                            print(f"[WARN] NG 로그 저장 실패(무시): {exc}", flush=True)
                        if args.preview and not pq.full():
                            pq.put_nowait(("V2", fr))

                    if hub:
                        try:
                            payload: dict[str, Any] = {
                                "result": "OK" if r == RES_PASS else "NG",
                                "ng_code": int(ng),
                            }
                            if evidence_path:
                                payload["evidence"] = evidence_path
                            hub.report("pack.inspected", payload)
                        except Exception as e:
                            print(f"[HUB] {e}", flush=True)
                elif prev == 1 and trig == 0:
                    plc.batchwrite_bitunits(headdevice=devs["v2_done"], values=[0])

                prev = trig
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
                prev = 0
                time.sleep(w)
    finally:
        if hub:
            try:
                hub.stop()
            except Exception as e:
                print(f"[HUB] 종료 실패: {e}", flush=True)


if __name__ == "__main__":
    main()
