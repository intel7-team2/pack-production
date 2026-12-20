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
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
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

    def batchread_wordunits(self, headdevice: str, readsize: int = 1) -> list[int]:
        prefix = headdevice[0]
        base = int(headdevice[1:])
        return [self.words.get(f"{prefix}{base + i}", 0) for i in range(readsize)]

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


MONITOR_BITS: tuple[tuple[str, str], ...] = (
    ("M101", "운전 중"),
    ("M102", "알람"),
    ("M505", "단독 우회"),
    ("M507", "로봇 생략"),
    ("M508", "비전2 생략"),
)
MONITOR_WORDS: tuple[tuple[str, str], ...] = (("D710", "내부 스텝"),)
COMPARE_KEYS: tuple[str, ...] = (
    "v2_busy",
    "v2_done",
    "v2_pass",
    "v2_result",
    "v2_ng_code",
    "v2_chk_exist",
    "v2_chk_dir",
    "v2_chk_lift",
    "v2_chk_tilt",
    "sys_ready",
)


def _read_single_bit(plc: Any, dev: str) -> int:
    return int(plc.batchread_bitunits(headdevice=dev, readsize=1)[0])


def _read_single_word(plc: Any, dev: str) -> int:
    return int(plc.batchread_wordunits(headdevice=dev, readsize=1)[0])


def read_plc_snapshot(plc: Any, devs: dict[str, str]) -> dict[str, Any]:
    """Read actual V2 handshake/result devices plus .130 monitoring bits from the PLC."""
    actual: dict[str, int] = {}
    bit_keys = (
        "v2_trig",
        "v2_busy",
        "v2_done",
        "v2_pass",
        "heartbeat",
        "sys_ready",
        "v2_chk_exist",
        "v2_chk_dir",
        "v2_chk_lift",
        "v2_chk_tilt",
    )
    word_keys = ("v2_result", "v2_ng_code")
    for key in bit_keys:
        dev = devs.get(key)
        if dev:
            actual[dev] = _read_single_bit(plc, dev)
    for key in word_keys:
        dev = devs.get(key)
        if dev:
            actual[dev] = _read_single_word(plc, dev)

    monitor: dict[str, int] = {}
    for dev, _ in MONITOR_BITS:
        try:
            monitor[dev] = _read_single_bit(plc, dev)
        except Exception:
            pass
    for dev, _ in MONITOR_WORDS:
        try:
            monitor[dev] = _read_single_word(plc, dev)
        except Exception:
            pass
    return {"actual": actual, "monitor": monitor}


class PlcTraceRecorder:
    """Thread-safe best-effort trace & register snapshot writer for the web UI."""

    def __init__(
        self,
        trace_path: Path,
        devs: dict[str, str],
        plc_ip: str,
        plc_port: int,
        mock_cam: bool,
        mock_plc: bool,
    ) -> None:
        self.trace_path = trace_path
        self.devs = devs
        self.plc_ip = plc_ip
        self.plc_port = plc_port
        self.mock_cam = mock_cam
        self.mock_plc = mock_plc
        self.connected = False
        self.rx: dict[str, int] = {}
        self.tx: dict[str, int] = {}
        self.actual: dict[str, int] = {}
        self.monitor: dict[str, int] = {}
        self.events: deque[dict[str, str]] = deque(maxlen=80)
        self.last_trig_at: str | None = None
        self.last_tx_at: str | None = None
        self.last_read_at: str | None = None
        self.last_cycle_ms: float | None = None
        self.last_verdict: dict[str, Any] | None = None
        self.last_error: str | None = None

    @staticmethod
    def _now_str() -> str:
        return datetime.now().strftime("%H:%M:%S.%f")[:-3]

    def record_event(self, direction: str, summary: str) -> None:
        self.events.append({"ts": self._now_str(), "dir": direction, "summary": summary})

    def record_tx(self, updates: dict[str, int], summary: str | None = None) -> None:
        self.tx.update({k: int(v) for k, v in updates.items()})
        self.last_tx_at = self._now_str()
        if summary:
            self.record_event("TX", summary)

    def record_verdict_tx(self, res: int, ng: int, dbg: dict[str, Any] | None = None) -> None:
        bits = compute_v2_detail_bits(res, ng, dbg)
        updates: dict[str, int] = {
            self.devs["v2_result"]: int(res),
            self.devs["v2_busy"]: 0,
            self.devs["v2_done"]: 1,
        }
        if self.devs.get("v2_ng_code"):
            updates[self.devs["v2_ng_code"]] = int(ng)
        if self.devs.get("v2_pass"):
            updates[self.devs["v2_pass"]] = bits["pass_bit"]
        for key, bkey in (
            ("v2_chk_exist", "exist_bit"),
            ("v2_chk_dir", "dir_bit"),
            ("v2_chk_lift", "lift_bit"),
            ("v2_chk_tilt", "tilt_bit"),
        ):
            if self.devs.get(key):
                updates[self.devs[key]] = bits[bkey]
        verdict_lbl = "양품 PASS" if int(res) == RES_PASS else f"불량 NG({ng})"
        res_dev = self.devs.get("v2_result", "D256")
        ng_dev = self.devs.get("v2_ng_code", "D257")
        pass_dev = self.devs.get("v2_pass", "M122")
        done_dev = self.devs.get("v2_done", "M463")
        summary = (
            f"판정 송신 [{verdict_lbl}] · {res_dev}={int(res)} · {ng_dev}={int(ng)} · "
            f"{pass_dev}={bits['pass_bit']} · 완료({done_dev})=1"
        )
        self.record_tx(updates, summary)

    def refresh_from_plc(self, plc: Any, log_read: bool = False) -> None:
        snap = read_plc_snapshot(plc, self.devs)
        self.actual = snap["actual"]
        self.monitor = snap["monitor"]
        self.last_read_at = self._now_str()
        if log_read:
            mismatches = self.mismatches()
            res_dev = self.devs.get("v2_result", "D256")
            ng_dev = self.devs.get("v2_ng_code", "D257")
            done_dev = self.devs.get("v2_done", "M463")
            pass_dev = self.devs.get("v2_pass", "M122")
            status = "일치" if not mismatches else f"불일치({', '.join(m['device'] for m in mismatches)})"
            self.record_event(
                "READ",
                f"PLC 검증: {res_dev}={self.actual.get(res_dev)} · {ng_dev}={self.actual.get(ng_dev)} · "
                f"{pass_dev}={self.actual.get(pass_dev)} · {done_dev}={self.actual.get(done_dev)} ({status})",
            )

    def mismatches(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for key in COMPARE_KEYS:
            dev = self.devs.get(key)
            if not dev or dev not in self.tx or dev not in self.actual:
                continue
            if int(self.tx[dev]) != int(self.actual[dev]):
                out.append({"device": dev, "key": key, "tx": self.tx[dev], "actual": self.actual[dev]})
        return out

    def snapshot(self) -> dict[str, Any]:
        return {
            "connected": self.connected,
            "plc_ip": self.plc_ip,
            "plc_port": self.plc_port,
            "mock_cam": self.mock_cam,
            "mock_plc": self.mock_plc,
            "updated_at": datetime.now().isoformat(timespec="seconds"),
            "last_trig_at": self.last_trig_at,
            "last_tx_at": self.last_tx_at,
            "last_read_at": self.last_read_at,
            "last_cycle_ms": self.last_cycle_ms,
            "last_verdict": self.last_verdict,
            "last_error": self.last_error,
            "devices": dict(self.devs),
            "rx": dict(self.rx),
            "tx": dict(self.tx),
            "actual": dict(self.actual),
            "monitor": dict(self.monitor),
            "mismatches": self.mismatches(),
            "events": list(self.events),
        }

    def flush(self) -> None:
        self.trace_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.trace_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.snapshot(), ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.trace_path)


def _safe_trace(fn: Any, *args: Any, **kwargs: Any) -> None:
    try:
        fn(*args, **kwargs)
    except Exception:
        pass


class _QuietGatewayServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 16

    def handle_error(self, request: Any, client_address: Any) -> None:
        exc_type, _, _ = sys.exc_info()
        if exc_type in (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            return
        super().handle_error(request, client_address)


class PlcGatewayServer:
    """Thread-safe localhost HTTP gateway sharing the single MC 3E PLC socket with R2."""

    def __init__(self, port: int, plc_lock: threading.Lock, plc_holder: dict[str, Any]) -> None:
        self.port = int(port)
        self.plc_lock = plc_lock
        self.plc_holder = plc_holder
        self.server: _QuietGatewayServer | None = None
        self.thread: threading.Thread | None = None

    def _make_handler(self) -> type[BaseHTTPRequestHandler]:
        plc_lock = self.plc_lock
        plc_holder = self.plc_holder

        class _Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args: Any) -> None:
                return

            def _send_json(self, code: int, payload: dict[str, Any]) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                if self.path == "/health":
                    with plc_lock:
                        connected = plc_holder.get("plc") is not None
                        ip = plc_holder.get("ip", "")
                        port = int(plc_holder.get("port", 0))
                        mock_plc = bool(plc_holder.get("mock_plc", False))
                    self._send_json(200, {
                        "ok": True,
                        "connected": connected,
                        "ip": ip,
                        "port": port,
                        "mock_plc": mock_plc,
                    })
                    return
                self._send_json(404, {"ok": False, "detail": "Not found"})

            def do_POST(self) -> None:
                if self.path != "/mc/ops":
                    self._send_json(404, {"ok": False, "detail": "Not found"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0") or "0")
                    raw = self.rfile.read(length) if length > 0 else b"{}"
                    body = json.loads(raw.decode("utf-8"))
                    ops = body.get("ops")
                    if not isinstance(ops, list):
                        self._send_json(400, {"ok": False, "detail": "ops must be a list"})
                        return
                except Exception as exc:
                    self._send_json(400, {"ok": False, "detail": str(exc)})
                    return

                with plc_lock:
                    plc = plc_holder.get("plc")
                    if plc is None:
                        self._send_json(503, {"ok": False, "detail": "PLC 연결 대기 중"})
                        return
                    try:
                        results: list[list[int] | None] = []
                        for item in ops:
                            op = str(item.get("op", ""))
                            head = str(item.get("head", ""))
                            if op == "read_bits":
                                size = int(item.get("size", 1))
                                vals = plc.batchread_bitunits(headdevice=head, readsize=size)
                                results.append([int(v) for v in vals])
                            elif op == "read_words":
                                size = int(item.get("size", 1))
                                vals = plc.batchread_wordunits(headdevice=head, readsize=size)
                                results.append([int(v) for v in vals])
                            elif op == "write_bits":
                                vals = [int(v) for v in (item.get("values") or [])]
                                plc.batchwrite_bitunits(headdevice=head, values=vals)
                                results.append(None)
                            elif op == "write_words":
                                vals = [int(v) for v in (item.get("values") or [])]
                                plc.batchwrite_wordunits(headdevice=head, values=vals)
                                results.append(None)
                            else:
                                self._send_json(400, {"ok": False, "detail": f"Unsupported op: {op}"})
                                return
                    except Exception as exc:
                        if not plc_holder.get("mock_plc", False):
                            try:
                                plc.close()
                            except Exception:
                                pass
                            plc_holder["plc"] = None
                        self._send_json(503, {"ok": False, "detail": str(exc)})
                        return

                self._send_json(200, {"ok": True, "results": results})

        return _Handler

    def start(self) -> int:
        srv = _QuietGatewayServer(("127.0.0.1", self.port), self._make_handler())
        self.server = srv
        actual_port = int(srv.server_address[1])
        self.port = actual_port
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        self.thread = t
        return actual_port

    def close(self) -> None:
        srv = self.server
        self.server = None
        if srv is not None:
            try:
                srv.shutdown()
            except Exception:
                pass
            try:
                srv.server_close()
            except Exception:
                pass


def start_plc_gateway(port: int, plc_lock: threading.Lock, plc_holder: dict[str, Any]) -> PlcGatewayServer:
    gw = PlcGatewayServer(port, plc_lock, plc_holder)
    gw.start()
    return gw


def main() -> None:
    ap = argparse.ArgumentParser(description="V2 Vision-PLC MC 3E Binary Bridge")
    ap.add_argument("--config", default="configs/config.json")
    ap.add_argument("--mock-cam", action="store_true")
    ap.add_argument("--mock-plc", action="store_true")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--hub", default="", help="Pack line hub URL (e.g. http://127.0.0.1:8771)")
    ap.add_argument("--plc-gateway-port", type=int, default=0, help="Localhost HTTP port to share the PLC socket with R2 (0=disabled)")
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
    plc_lock = threading.Lock()
    plc_holder: dict[str, Any] = {
        "plc": plc,
        "ip": cfg["plc"]["ip"],
        "port": int(cfg["plc"]["port"]),
        "mock_plc": bool(args.mock_plc),
    }
    gateway: PlcGatewayServer | None = None
    if int(args.plc_gateway_port) > 0:
        gateway = start_plc_gateway(int(args.plc_gateway_port), plc_lock, plc_holder)
        print(f"[PLC-GW] 단일 포트 공유 게이트웨이 시작 -> 127.0.0.1:{gateway.port}", flush=True)
    backoffs, retry, prev, hb, lhb = [1.0, 2.0, 4.0, 5.0], 0, 0, 0, 0.0
    trace_path = Path(cfg.get("logging", {}).get("trace_path", "logs/plc_trace.json"))
    trace = PlcTraceRecorder(
        trace_path,
        devs,
        cfg["plc"]["ip"],
        int(cfg["plc"]["port"]),
        args.mock_cam,
        args.mock_plc,
    )
    if args.mock_plc and plc is not None:
        trace.connected = True
        _safe_trace(trace.record_event, "SYS", "MockPLC 시작")
        with plc_lock:
            _safe_trace(trace.refresh_from_plc, plc)
        _safe_trace(trace.flush)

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
                with plc_lock:
                    if plc_holder["plc"] is None:
                        plc = None
                    if plc is None:
                        cli = pymcprotocol.Type3E()
                        cli.setaccessopt(commtype="binary")
                        cli.connect(cfg["plc"]["ip"], int(cfg["plc"]["port"]))
                        plc = cli
                        plc_holder["plc"] = plc
                        retry = 0
                        init_tx: dict[str, int] = {}
                        for clear_key in ("v2_done", "v2_pass"):
                            if devs.get(clear_key):
                                plc.batchwrite_bitunits(headdevice=devs[clear_key], values=[0])
                                init_tx[devs[clear_key]] = 0
                        plc.batchwrite_bitunits(headdevice=devs["sys_ready"], values=[1])
                        init_tx[devs["sys_ready"]] = 1
                        trace.connected = True
                        trace.last_error = None
                        _safe_trace(trace.record_event, "SYS", f"PLC 연결 완료 ({cfg['plc']['ip']}:{cfg['plc']['port']})")
                        _safe_trace(
                            trace.record_tx,
                            init_tx,
                            f"초기화: 완료({devs.get('v2_done', 'M463')})=0 · 판정({devs.get('v2_pass', 'M122')})=0 · 준비({devs.get('sys_ready', 'M466')})=1",
                        )
                        _safe_trace(trace.refresh_from_plc, plc, log_read=True)
                        _safe_trace(trace.flush)
                        print(f"[PLC] 연결 완료 ({cfg['plc']['ip']}:{cfg['plc']['port']})", flush=True)

                    now = time.monotonic()
                    hb_ticked = False
                    if now - lhb >= 1.0:  # 메인 루프 전용 1Hz Heartbeat
                        hb ^= 1
                        plc.batchwrite_bitunits(headdevice=devs["heartbeat"], values=[hb])
                        lhb = now
                        hb_ticked = True
                        _safe_trace(trace.record_tx, {devs["heartbeat"]: hb})

                    trig = plc.batchread_bitunits(headdevice=devs["v2_trig"], readsize=1)[0]
                    trace.rx[devs["v2_trig"]] = int(trig)

                if prev == 0 and trig == 1:
                    t_start = time.monotonic()
                    trace.last_trig_at = PlcTraceRecorder._now_str()
                    _safe_trace(trace.record_event, "RX", f"트리거 수신 {devs['v2_trig']}=1 (촬영·판정 시작)")
                    with plc_lock:
                        if plc_holder["plc"] is None:
                            raise ConnectionError("PLC 연결 끊김")
                        plc.batchwrite_bitunits(headdevice=devs["v2_busy"], values=[1])
                    _safe_trace(trace.record_tx, {devs["v2_busy"]: 1})
                    dbg: dict[str, Any] = {}
                    fr = None
                    try:
                        fr = flush_and_capture(cam, cfg["cameras"]["v2"]["flush_grabs"])
                        r, ng, dbg = v2_j.judge(fr)
                    except Exception as exc:
                        r, ng = RES_NG, NG_SYSTEM_ERR
                        dbg = {"error": str(exc)}
                        print(f"[V2-ERR] {exc}", flush=True)

                    with plc_lock:
                        if plc_holder["plc"] is None:
                            raise ConnectionError("PLC 연결 끊김")
                        write_result_then_done(plc, devs, r, ng, dbg)
                    cycle_ms = round((time.monotonic() - t_start) * 1000.0, 1)
                    trace.last_cycle_ms = cycle_ms
                    trace.last_verdict = {"res": int(r), "ng": int(ng), "cycle_ms": cycle_ms}
                    _safe_trace(trace.record_verdict_tx, r, ng, dbg)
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

                    with plc_lock:
                        if plc_holder["plc"] is not None:
                            _safe_trace(trace.refresh_from_plc, plc, log_read=True)
                    _safe_trace(trace.flush)
                elif prev == 1 and trig == 0:
                    with plc_lock:
                        if plc_holder["plc"] is None:
                            raise ConnectionError("PLC 연결 끊김")
                        plc.batchwrite_bitunits(headdevice=devs["v2_done"], values=[0])
                        _safe_trace(trace.record_event, "RX", f"트리거 해제 {devs['v2_trig']}=0 → 완료({devs['v2_done']})=0 초기화")
                        _safe_trace(trace.record_tx, {devs["v2_done"]: 0})
                        _safe_trace(trace.refresh_from_plc, plc)
                    _safe_trace(trace.flush)
                elif hb_ticked:
                    with plc_lock:
                        if plc_holder["plc"] is not None:
                            _safe_trace(trace.refresh_from_plc, plc)
                    _safe_trace(trace.flush)

                prev = trig
                time.sleep(0.02)
            except KeyboardInterrupt:
                break
            except Exception as err:
                w = backoffs[min(retry, len(backoffs) - 1)]
                retry += 1
                trace.connected = False
                trace.last_error = str(err)
                _safe_trace(trace.record_event, "SYS", f"연결 오류 ({w:.1f}s 후 재시도): {err}")
                _safe_trace(trace.flush)
                print(f"[RECONNECT {w:.1f}s] {err}", flush=True)
                if not args.mock_plc:
                    with plc_lock:
                        if plc is not None:
                            try:
                                plc.close()
                            except Exception:
                                pass
                            plc = None
                        plc_holder["plc"] = None
                prev = 0
                time.sleep(w)
    finally:
        if gateway is not None:
            gateway.close()
        trace.connected = False
        _safe_trace(trace.record_event, "SYS", "브리지 종료")
        _safe_trace(trace.flush)
        if hub:
            try:
                hub.stop()
            except Exception as e:
                print(f"[HUB] 종료 실패: {e}", flush=True)


if __name__ == "__main__":
    main()
