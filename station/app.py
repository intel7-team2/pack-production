"""FastAPI backend for the V2 (side lid) Vision Station.

V2 runs on its own PC: no AI model, no dataset, no GPU. V1 (top cell polarity) lives in the
separate pack-production-vision-ai project on the V1 PC.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import threading
from collections import deque
from pathlib import Path
from typing import Any

import asyncio

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.camera_live import CameraHub
from src.camera_utils import backend_name, enumerate_cameras
from src.judges import (
    NG_LABELS,
    Vision2Judge,
    imdecode_bytes,
    imread_unicode,
    render_v2_overlay,
)

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp"}
CONFIG_PATH = ROOT_DIR / "configs" / "config.json"
CALIB_PATH = ROOT_DIR / "configs" / "v2_roi_calib.json"
SAMPLES_DIR = ROOT_DIR / "samples"
LOGS_DIR = ROOT_DIR / "logs"
TRACE_PATH = LOGS_DIR / "plc_trace.json"
STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="Battery Vision V2 Station", version="9.0-v2")


class _ManagedProc:
    """Thread-safe subprocess wrapper with bounded log ring buffer."""

    def __init__(self, log_file: Path | None = None):
        self.lock = threading.Lock()
        self.proc: subprocess.Popen[str] | None = None
        self.logs: deque[str] = deque(maxlen=400)
        self.command: list[str] = []
        self.returncode: int | None = None
        self.log_file = log_file

    def is_running(self) -> bool:
        with self.lock:
            if self.proc is None:
                return False
            rc = self.proc.poll()
            if rc is not None:
                self.returncode = rc
                return False
            return True

    def start(self, cmd: list[str]) -> None:
        with self.lock:
            if self.proc is not None and self.proc.poll() is None:
                raise HTTPException(status_code=409, detail="이미 실행 중인 프로세스가 있습니다.")
            self.logs.clear()
            self.returncode = None
            self.command = cmd
            if self.log_file is not None:
                self.log_file.parent.mkdir(parents=True, exist_ok=True)
                self.log_file.write_text("", encoding="utf-8")
            child_env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
            self.proc = subprocess.Popen(
                cmd,
                cwd=str(ROOT_DIR),
                env=child_env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
            threading.Thread(target=self._pump, args=(self.proc,), daemon=True).start()

    def _pump(self, proc: subprocess.Popen[str]) -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            clean = line.rstrip("\r\n")
            with self.lock:
                self.logs.append(clean)
            if self.log_file is not None:
                try:
                    with self.log_file.open("a", encoding="utf-8") as f:
                        f.write(clean + "\n")
                except Exception:
                    pass
        rc = proc.wait()
        with self.lock:
            self.returncode = rc

    def send_stdin(self, text: str) -> None:
        with self.lock:
            if self.proc is None or self.proc.poll() is not None or self.proc.stdin is None:
                raise HTTPException(status_code=409, detail="실행 중인 프로세스가 없습니다.")
            self.proc.stdin.write(text)
            self.proc.stdin.flush()

    def stop(self) -> None:
        with self.lock:
            proc = self.proc
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()

    def snapshot(self) -> dict[str, Any]:
        running = self.is_running()
        with self.lock:
            return {
                "running": running,
                "returncode": self.returncode,
                "command": " ".join(self.command),
                "logs": list(self.logs)[-200:],
            }



BRIDGE = _ManagedProc(LOGS_DIR / "bridge_latest.log")


def _active_python() -> tuple[str, bool]:
    venv_py = ROOT_DIR / ".venv" / "Scripts" / "python.exe"
    if venv_py.is_file():
        return str(venv_py), True
    return sys.executable, False



def _probe_runtime(py_exe: str) -> dict[str, Any]:
    """Probe installed CV/PLC libraries in the active Python (V2 needs no torch/YOLO)."""
    probe_code = (
        "import json, sys\n"
        "out = {'python_version': sys.version.split()[0], 'cv2': False, 'pymcprotocol': False, 'fastapi': False}\n"
        "for name in ('cv2', 'pymcprotocol', 'fastapi'):\n"
        "    try:\n"
        "        __import__(name)\n"
        "        out[name] = True\n"
        "    except Exception:\n"
        "        pass\n"
        "print(json.dumps(out))\n"
    )
    try:
        res = subprocess.run(
            [py_exe, "-c", probe_code],
            capture_output=True,
            text=True,
            timeout=10,
            encoding="utf-8",
            errors="replace",
        )
        if res.returncode == 0 and res.stdout.strip():
            return json.loads(res.stdout.strip().splitlines()[-1])
    except Exception:
        pass
    return {"python_version": sys.version.split()[0], "cv2": False, "pymcprotocol": False, "fastapi": True}


def _load_config() -> dict[str, Any]:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def _load_calib() -> dict[str, Any]:
    if CALIB_PATH.is_file():
        saved = json.loads(CALIB_PATH.read_text(encoding="utf-8"))
        if "edge_roi" in saved:
            return saved
        # old top_roi/dir_roi file: start from the defaults so the calibrator can be redone
    return _load_config()["v2"]["default_calib"]


CAMERAS = CameraHub(_load_config)


def _decode_b64_bytes(raw_b64: str) -> bytes:
    if "," in raw_b64 and raw_b64.strip().startswith("data:"):
        raw_b64 = raw_b64.split(",", 1)[1]
    return base64.b64decode(raw_b64)


def _resolve_sample_or_b64(image_b64: str | None, sample_path: str | None) -> Any:
    if image_b64:
        return imdecode_bytes(_decode_b64_bytes(image_b64))
    if sample_path:
        target = (SAMPLES_DIR / sample_path).resolve()
        if not target.is_relative_to(SAMPLES_DIR.resolve()) or not target.is_file():
            raise HTTPException(status_code=404, detail=f"샘플 파일을 찾을 수 없습니다: {sample_path}")
        frame = imread_unicode(target)
        if frame is None:
            raise HTTPException(status_code=400, detail=f"이미지 디코딩 실패: {sample_path}")
        return frame
    raise HTTPException(status_code=400, detail="image_b64 또는 sample_path 중 하나를 제공해야 합니다.")

# ---------------- Pydantic Request Models ----------------

class V2TestReq(BaseModel):
    image_b64: str | None = None
    sample_path: str | None = None
    calib: dict[str, Any] | None = None


class V2MeasureReq(BaseModel):
    calib: dict[str, Any]
    image_b64: str | None = None
    sample_path: str | None = None


class BridgeStartReq(BaseModel):
    mock_cam: bool = True
    mock_plc: bool = True
    preview: bool = False
    hub_url: str = ""

# ---------------- Routes ----------------

@app.get("/", response_class=HTMLResponse)
def index_page() -> FileResponse:
    # no-cache: without it browsers heuristically reuse an old index.html after updates.
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/api/health")
def api_health() -> dict[str, Any]:
    py_exe, venv_exists = _active_python()
    return {
        "venv_exists": venv_exists,
        "python_exe": py_exe,
        "runtime": _probe_runtime(py_exe),
        "v2_calib_exists": CALIB_PATH.is_file(),
        "bridge_running": BRIDGE.is_running(),
        "hub_url_env": os.environ.get("PACK_HUB_URL", ""),
        "hub_token_configured": bool(os.environ.get("PACK_HUB_TOKEN", "")),
    }


@app.get("/api/v2/calib")
def api_v2_calib_get() -> dict[str, Any]:
    return _load_calib()


@app.post("/api/v2/calib")
def api_v2_calib_save(calib: dict[str, Any]) -> dict[str, Any]:
    try:
        validated = Vision2Judge.validate_calib(calib)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    CALIB_PATH.parent.mkdir(parents=True, exist_ok=True)
    CALIB_PATH.write_text(json.dumps(validated, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"saved": CALIB_PATH.as_posix(), "calib": validated}


@app.post("/api/v2/calib/measure")
def api_v2_calib_measure(req: V2MeasureReq) -> dict[str, Any]:
    """Measure the seated lid top edge in edge_roi -> value for ref_edge_y."""
    frame = _resolve_sample_or_b64(req.image_b64, req.sample_path)
    try:
        return Vision2Judge.measure_reference(req.calib, frame)
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v2/test")
def api_v2_test(req: V2TestReq) -> dict[str, Any]:
    calib = req.calib if req.calib is not None else _load_calib()
    try:
        judge = Vision2Judge(calib)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    frame = _resolve_sample_or_b64(req.image_b64, req.sample_path)
    res, ng, dbg = judge.judge(frame)
    overlay_png = render_v2_overlay(frame, calib, res, ng, dbg)
    devs = _load_config().get("plc", {}).get("devices", {})
    res_dev = devs.get("v2_result", "D256")
    ng_dev = devs.get("v2_ng_code", "D257")
    pass_dev = devs.get("v2_pass", "M122")
    return {
        "res": res,
        "ng": ng,
        "ng_label": NG_LABELS.get(ng, str(ng)),
        "plc_words": {res_dev: res, ng_dev: ng},
        "plc_bits": {pass_dev: 1 if res == 1 else 0},
        "dbg": dbg,
        "overlay_b64": "data:image/png;base64," + base64.b64encode(overlay_png).decode("ascii"),
    }



@app.get("/api/samples")
def api_samples() -> dict[str, list[str]]:
    d = SAMPLES_DIR / "v2"
    items = sorted(f"v2/{p.name}" for p in d.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS) if d.is_dir() else []
    return {"v2": items}


@app.get("/api/samples/image/{sample_path:path}")
def api_samples_image(sample_path: str) -> FileResponse:
    target = (SAMPLES_DIR / sample_path).resolve()
    if not target.is_relative_to(SAMPLES_DIR.resolve()) or not target.is_file():
        raise HTTPException(status_code=404, detail="sample image not found")
    return FileResponse(target)


@app.get("/api/config")
def api_config_get() -> dict[str, Any]:
    return _load_config()



@app.post("/api/config")
def api_config_save(cfg: dict[str, Any]) -> dict[str, Any]:
    for section in ("plc", "cameras", "v2", "logging"):
        if section not in cfg:
            raise HTTPException(status_code=400, detail=f"config.json에 필수 섹션 '{section}'이 없습니다.")
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    CAMERAS.release_all()  # reopen with the new index/exposure on next use
    return {"saved": CONFIG_PATH.as_posix(), "config": cfg}


@app.get("/api/cameras")
def api_cameras() -> dict[str, Any]:
    CAMERAS.release_all()  # probing needs the devices free
    return enumerate_cameras(backend=backend_name(_load_config()["cameras"].get("v2")))


# ---------------- Live camera (preview + snapshot) ----------------

def _live_cam(cam: str):
    if cam != "v2":
        raise HTTPException(status_code=400, detail="이 PC는 V2 전용입니다. cam은 'v2'여야 합니다.")
    if BRIDGE.is_running() and "--mock-cam" not in BRIDGE.command:
        raise HTTPException(status_code=409, detail="PLC 브리지가 실물 카메라를 사용 중입니다. 브리지를 먼저 중지하세요.")
    try:
        return CAMERAS.get(cam)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _grab_still(cam: str) -> Any:
    try:
        return _live_cam(cam).latest(wait_new=True)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/camera/{cam}/stream")
async def api_camera_stream(cam: str, request: Request) -> StreamingResponse:
    live = _live_cam(cam)
    try:
        await asyncio.to_thread(live.latest)  # open the device now so errors surface as HTTP errors
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    async def gen():
        while not await request.is_disconnected():
            try:
                jpg = await asyncio.to_thread(live.jpeg, 75)
            except RuntimeError:
                break
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
            await asyncio.sleep(1 / 15)

    return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=frame")


@app.post("/api/camera/{cam}/snapshot")
def api_camera_snapshot(cam: str) -> dict[str, Any]:
    """Grab one fresh still and return it as a JPEG data URL (for judge tests / calibrator)."""
    frame = _grab_still(cam)
    import cv2

    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 96])
    if not ok:
        raise HTTPException(status_code=500, detail="JPEG 인코딩 실패")
    return {
        "cam": cam,
        "width": int(frame.shape[1]),
        "height": int(frame.shape[0]),
        "image_b64": "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii"),
    }


@app.get("/api/camera/status")
def api_camera_status() -> dict[str, Any]:
    return CAMERAS.status()


@app.post("/api/camera/release")
def api_camera_release() -> dict[str, Any]:
    CAMERAS.release_all()
    return {"released": True}


@app.post("/api/bridge/start")
def api_bridge_start(req: BridgeStartReq) -> dict[str, Any]:
    if not req.mock_cam:
        CAMERAS.release_all()  # hand the USB devices over to the bridge process
    py_exe, _ = _active_python()
    cmd = [py_exe, "-u", "src/vision_plc_bridge.py"]
    if req.mock_cam:
        cmd.append("--mock-cam")
    if req.mock_plc:
        cmd.append("--mock-plc")
    if req.preview:
        cmd.append("--preview")
    hub_url = (req.hub_url or "").strip()
    if hub_url:
        cmd.extend(["--hub", hub_url])
    BRIDGE.start(cmd)
    return {"started": True, "command": " ".join(cmd)}


@app.post("/api/bridge/stop")
def api_bridge_stop() -> dict[str, Any]:
    BRIDGE.stop()
    return {"stopped": True}


@app.post("/api/bridge/trigger")
def api_bridge_trigger() -> dict[str, Any]:
    BRIDGE.send_stdin("2\n")
    return {"triggered": "v2"}


@app.get("/api/bridge/status")
def api_bridge_status() -> dict[str, Any]:
    return BRIDGE.snapshot()


def _hub_spool_status() -> dict[str, int]:
    """Return byte-level spool/sent/pending stats for logs/v2_events.jsonl."""
    ev_path = LOGS_DIR / "v2_events.jsonl"
    off_path = LOGS_DIR / "v2_events.jsonl.hub-offset"
    total_bytes = 0
    sent_bytes = 0
    try:
        if ev_path.is_file():
            total_bytes = ev_path.stat().st_size
        if off_path.is_file():
            sent_bytes = min(total_bytes, int(off_path.read_text(encoding="utf-8").strip() or "0"))
    except Exception:
        pass
    return {
        "total_bytes": total_bytes,
        "sent_bytes": sent_bytes,
        "pending_bytes": max(0, total_bytes - sent_bytes),
    }


@app.get("/api/plc/trace")
def api_plc_trace() -> dict[str, Any]:
    cfg = _load_config()
    plc_cfg = cfg.get("plc", {})
    trace_rel = cfg.get("logging", {}).get("trace_path")
    trace_path = (ROOT_DIR / trace_rel) if trace_rel else TRACE_PATH
    data: dict[str, Any] = {
        "connected": False,
        "plc_ip": plc_cfg.get("ip", "192.168.3.130"),
        "plc_port": plc_cfg.get("port", 5020),
        "mock_cam": False,
        "mock_plc": False,
        "updated_at": None,
        "last_trig_at": None,
        "last_tx_at": None,
        "last_read_at": None,
        "last_cycle_ms": None,
        "last_verdict": None,
        "last_error": None,
        "devices": plc_cfg.get("devices", {}),
        "rx": {},
        "tx": {},
        "actual": {},
        "monitor": {},
        "mismatches": [],
        "events": [],
    }
    if trace_path.is_file():
        try:
            loaded = json.loads(trace_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data.update(loaded)
        except Exception:
            pass
    data["bridge_running"] = BRIDGE.is_running()
    data["hub_spool"] = _hub_spool_status()
    return data


@app.delete("/api/logs/ng")
def api_logs_ng_clear() -> dict[str, int]:
    """Delete test inspection images and JSON metadata while preserving .gitkeep."""
    ng_dir = (ROOT_DIR / _load_config()["logging"]["ng_dir"]).resolve()
    if not ng_dir.is_dir():
        return {"deleted_images": 0, "deleted_meta": 0}
    del_img = 0
    del_meta = 0
    for p in list(ng_dir.rglob("*.jpg")) + list(ng_dir.rglob("*.json")):
        try:
            if p.suffix.lower() == ".jpg":
                p.unlink(missing_ok=True)
                del_img += 1
            else:
                p.unlink(missing_ok=True)
                del_meta += 1
        except Exception:
            pass
    for d in sorted((x for x in ng_dir.rglob("*") if x.is_dir()), reverse=True):
        try:
            if not any(d.iterdir()):
                d.rmdir()
        except Exception:
            pass
    return {"deleted_images": del_img, "deleted_meta": del_meta}


@app.get("/api/logs/ng")
def api_logs_ng(limit: int = 50) -> dict[str, Any]:
    ng_dir = (ROOT_DIR / _load_config()["logging"]["ng_dir"]).resolve()
    if not ng_dir.is_dir():
        return {"items": [], "latest": None, "counts": {"pass": 0, "ng": 0, "total": 0}}
    all_imgs = sorted(ng_dir.rglob("*.jpg"), key=lambda p: p.stat().st_mtime, reverse=True)
    pass_cnt = 0
    ng_cnt = 0
    items: list[dict[str, Any]] = []
    for idx, img_p in enumerate(all_imgs):
        meta: dict[str, Any] = {}
        jp = img_p.with_suffix(".json")
        if jp.is_file():
            try:
                meta = json.loads(jp.read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        res_val = meta.get("res")
        if res_val == 1:
            pass_cnt += 1
        elif res_val is not None:
            ng_cnt += 1
        if idx < limit:
            ng_code = meta.get("ng")
            meta_out = {**meta, "ng_label": NG_LABELS.get(ng_code, str(ng_code or ""))}
            rel = img_p.relative_to(ng_dir).as_posix()
            items.append({"relpath": rel, "meta": meta_out})
    return {
        "items": items,
        "latest": items[0] if items else None,
        "counts": {"pass": pass_cnt, "ng": ng_cnt, "total": len(all_imgs)},
    }


@app.get("/api/logs/ng/image/{relpath:path}")
def api_logs_ng_image(relpath: str, overlay: int = 0) -> Any:
    ng_dir = (ROOT_DIR / _load_config()["logging"]["ng_dir"]).resolve()
    target = (ng_dir / relpath).resolve()
    if not target.is_relative_to(ng_dir) or not target.is_file():
        raise HTTPException(status_code=404, detail="NG evidence image not found")
    if overlay:
        frame = imread_unicode(target)
        jp = target.with_suffix(".json")
        if frame is not None and jp.is_file():
            try:
                meta = json.loads(jp.read_text(encoding="utf-8"))
                png_bytes = render_v2_overlay(
                    frame,
                    _load_calib(),
                    int(meta.get("res", 2)),
                    int(meta.get("ng", 0)),
                    meta.get("dbg") or {},
                )
                return StreamingResponse(iter([png_bytes]), media_type="image/png")
            except Exception:
                pass
    return FileResponse(target)
