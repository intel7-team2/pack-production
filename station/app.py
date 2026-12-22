"""FastAPI backend for the V2 (side lid) Vision Station.

V2 runs on its own PC: no AI model, no dataset, no GPU. V1 (top cell polarity) lives in the
separate pack-production-vision-ai project on the V1 PC.
"""

from __future__ import annotations

import base64
import http.client
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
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
R2_WORKER = _ManagedProc(LOGS_DIR / "r2_worker.log")
YOLO_TRAIN = _ManagedProc(LOGS_DIR / "yolo_train.log")
R2_WORKER_PORT = 8511
PLC_GATEWAY_PORT = 8512
PLC_GATEWAY_URL = f"http://127.0.0.1:{PLC_GATEWAY_PORT}"
_R2_BOOT_LOCK = threading.Lock()
R2_DATASET_RAW = ROOT_DIR / "data" / "r2_dataset" / "raw"
R2_DATASET_LABELS = ROOT_DIR / "data" / "r2_dataset" / "labels"
R2_ONNX_PATH = ROOT_DIR / "configs" / "r2" / "lid_pose.onnx"
R2_META_PATH = ROOT_DIR / "configs" / "r2" / "lid_pose_meta.json"


def _r2_python() -> list[str]:
    """Return interpreter command that has pyrealsense2 and neuromeka installed."""
    for cand in (
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Python" / "Python312" / "python.exe",
        Path(r"C:\Users\user\AppData\Local\Programs\Python\Python312\python.exe"),
    ):
        if cand.is_file():
            return [str(cand)]
    if shutil.which("py"):
        return ["py", "-3"]
    py_exe, _ = _active_python()
    return [py_exe]


def _r2_ping() -> bool:
    try:
        conn = http.client.HTTPConnection("127.0.0.1", R2_WORKER_PORT, timeout=1.2)
        conn.request("GET", "/status", headers={"Connection": "close"})
        resp = conn.getresponse()
        resp.read()
        conn.close()
        return resp.status == 200
    except Exception:
        return False


def _ensure_r2_worker() -> None:
    if _r2_ping():
        return
    with _R2_BOOT_LOCK:
        if _r2_ping():
            return
        if not R2_WORKER.is_running():
            cmd = [*_r2_python(), "-u", "station/r2_worker.py", "--port", str(R2_WORKER_PORT)]
            R2_WORKER.start(cmd)
        deadline = time.time() + 10.0
        while time.time() < deadline:
            if _r2_ping():
                return
            if not R2_WORKER.is_running():
                logs = "\n".join(R2_WORKER.snapshot().get("logs", [])[-12:])
                raise HTTPException(status_code=503, detail=f"R2 워커 시작 실패:\n{logs}")
            time.sleep(0.2)
        raise HTTPException(status_code=504, detail="R2 워커 응답 대기 시간 초과")


def _r2_proxy_json(method: str, path: str, body: dict[str, Any] | None = None, timeout: float = 5.0) -> Any:
    _ensure_r2_worker()
    payload = json.dumps(body or {}).encode("utf-8") if method == "POST" else None
    headers = {"Connection": "close"}
    if method == "POST":
        headers["Content-Type"] = "application/json"
    conn = http.client.HTTPConnection("127.0.0.1", R2_WORKER_PORT, timeout=timeout)
    try:
        conn.request(method, path, body=payload, headers=headers)
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", errors="replace")
        data = json.loads(raw) if raw else {}
        if resp.status >= 400:
            raise HTTPException(status_code=resp.status, detail=data.get("detail", raw))
        return data
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"R2 워커 통신 오류: {exc}") from exc
    finally:
        conn.close()


@app.on_event("shutdown")
def _shutdown_workers() -> None:
    BRIDGE.stop()
    R2_WORKER.stop()
    YOLO_TRAIN.stop()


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
    include_r2: bool = True


class R2CycleReq(BaseModel):
    dry_run: bool = False
    speed: int = 35
    servo_speed: int = 20
    press_speed: int = 3


class R2PassCurrentReq(BaseModel):
    result_code: int = 2


class R2PlcModeReq(BaseModel):
    enabled: bool = False
    ip: str = "192.168.3.130"
    port: int = 5020
    speed: int = 45
    servo_speed: int = 20
    press_speed: int = 3
    gateway_url: str = ""


class R2PlcSkipReq(BaseModel):
    skip: bool = False


class R2GripperReq(BaseModel):
    close: bool = False


class R2PolicyReq(BaseModel):
    error_policy: str | None = None
    max_retries: int | None = None
    auto_tune: bool | None = None


class R2StationTeachReq(BaseModel):
    station: str


class R2PlaceNudgeReq(BaseModel):
    dx_mm: float = 0.0
    dy_mm: float = 0.0
    reset: bool = False


class R2LearnProbeReq(BaseModel):
    hover_z: float = 315.0
    speed: int = 25
    servo_speed: int = 18


class R2LearnJogReq(BaseModel):
    dx_mm: float = 0.0
    dy_mm: float = 0.0
    dz_mm: float = 0.0
    drz_deg: float = 0.0


class R2LearnTestReq(BaseModel):
    action: str


class R2LearnConfirmReq(BaseModel):
    save_z: bool = False
    auto_home: bool = True


class R2LearnCancelReq(BaseModel):
    go_home: bool = True


class R2LearnDeleteReq(BaseModel):
    kind: str
    sample_id: str


class R2LearnToggleReq(BaseModel):
    enabled: bool


class R2ZHeightsReq(BaseModel):
    station_pick_z_mm: dict[str, float] | None = None
    pick_z_floor_mm: float | None = None
    release_z_mm: float | None = None


class R2ProfileModeReq(BaseModel):
    mode: str = "auto"


class R2PoseAnnItem(BaseModel):
    xc: float
    yc: float
    w: float
    h: float
    cx: float
    cy: float
    px: float
    py: float


class R2DatasetLabelReq(BaseModel):
    stem: str
    items: list[R2PoseAnnItem] = []


class R2TrainReq(BaseModel):
    epochs: int = 80
    batch: int = 8
    imgsz: int = 640

# ---------------- Routes ----------------

@app.get("/", response_class=HTMLResponse)
def index_page() -> FileResponse:
    # no-cache: without it browsers heuristically reuse an old index.html after updates.
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/r2-labeler", response_class=HTMLResponse)
def r2_labeler_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "r2_labeler.html", headers={"Cache-Control": "no-cache"})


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


# ---------------- R2 Vision & Robot Control (Tab 05) ----------------

@app.get("/api/r2/status")
def api_r2_status() -> Any:
    return _r2_proxy_json("GET", "/status", timeout=3.0)


@app.post("/api/r2/cycle/start")
def api_r2_cycle_start(req: R2CycleReq) -> Any:
    return _r2_proxy_json("POST", "/cycle/start", req.model_dump(), timeout=4.0)


@app.post("/api/r2/cycle/resume")
def api_r2_cycle_resume(req: R2CycleReq) -> Any:
    return _r2_proxy_json("POST", "/cycle/resume", req.model_dump(), timeout=8.0)


@app.post("/api/r2/plc/pass_current")
def api_r2_plc_pass_current(req: R2PassCurrentReq) -> Any:
    return _r2_proxy_json("POST", "/plc/pass_current", req.model_dump(), timeout=25.0)


@app.post("/api/r2/robot/stop")
def api_r2_robot_stop() -> Any:
    return _r2_proxy_json("POST", "/robot/stop", timeout=3.0)


@app.post("/api/r2/robot/recover")
def api_r2_robot_recover() -> Any:
    return _r2_proxy_json("POST", "/robot/recover", timeout=5.0)


@app.post("/api/r2/robot/home")
def api_r2_robot_home() -> Any:
    return _r2_proxy_json("POST", "/robot/home", {"speed": 25}, timeout=5.0)


@app.post("/api/r2/camera/reset")
def api_r2_camera_reset() -> Any:
    return _r2_proxy_json("POST", "/camera/reset", timeout=4.0)


@app.post("/api/r2/plc/mode")
def api_r2_plc_mode(req: R2PlcModeReq) -> Any:
    return _r2_proxy_json("POST", "/plc/mode", req.model_dump(), timeout=6.0)


@app.post("/api/r2/plc/skip")
def api_r2_plc_skip(req: R2PlcSkipReq) -> Any:
    return _r2_proxy_json("POST", "/plc/skip", req.model_dump(), timeout=5.0)


@app.post("/api/r2/plc/clear_error")
def api_r2_plc_clear_error() -> Any:
    return _r2_proxy_json("POST", "/plc/clear_error", timeout=8.0)


@app.post("/api/r2/robot/gripper")
def api_r2_robot_gripper(req: R2GripperReq) -> Any:
    return _r2_proxy_json("POST", "/robot/gripper", req.model_dump(), timeout=5.0)


@app.post("/api/r2/policy")
def api_r2_policy(req: R2PolicyReq) -> Any:
    return _r2_proxy_json("POST", "/policy", req.model_dump(exclude_none=True), timeout=4.0)


@app.post("/api/r2/dataset/capture")
def api_r2_dataset_capture() -> Any:
    return _r2_proxy_json("POST", "/dataset/capture", timeout=6.0)


@app.post("/api/r2/template/capture")
def api_r2_template_capture() -> Any:
    return _r2_proxy_json("POST", "/template/capture", timeout=4.0)


@app.get("/api/r2/incidents")
def api_r2_incidents() -> Any:
    return _r2_proxy_json("GET", "/incidents", timeout=4.0)


@app.get("/api/r2/incidents/{inc_id}")
def api_r2_incident_detail(inc_id: str) -> Any:
    return _r2_proxy_json("GET", f"/incidents/{inc_id}", timeout=4.0)


@app.post("/api/r2/tuning/rollback")
def api_r2_tuning_rollback() -> Any:
    return _r2_proxy_json("POST", "/tuning/rollback", timeout=4.0)


@app.post("/api/r2/station/teach")
def api_r2_station_teach(req: R2StationTeachReq) -> Any:
    return _r2_proxy_json("POST", "/station/teach", req.model_dump(), timeout=5.0)


@app.post("/api/r2/place/teach")
def api_r2_place_teach() -> Any:
    return _r2_proxy_json("POST", "/place/teach", timeout=8.0)


@app.post("/api/r2/place/nudge")
def api_r2_place_nudge(req: R2PlaceNudgeReq) -> Any:
    return _r2_proxy_json("POST", "/place/nudge", req.model_dump(), timeout=4.0)


@app.post("/api/r2/learn/pick/probe")
def api_r2_learn_pick_probe(req: R2LearnProbeReq) -> Any:
    return _r2_proxy_json("POST", "/learn/pick/probe", req.model_dump(), timeout=35.0)


@app.post("/api/r2/learn/place/probe")
def api_r2_learn_place_probe(req: R2LearnProbeReq) -> Any:
    return _r2_proxy_json("POST", "/learn/place/probe", req.model_dump(), timeout=35.0)


@app.post("/api/r2/learn/jog")
def api_r2_learn_jog(req: R2LearnJogReq) -> Any:
    return _r2_proxy_json("POST", "/learn/jog", req.model_dump(), timeout=15.0)


@app.post("/api/r2/learn/test")
def api_r2_learn_test(req: R2LearnTestReq) -> Any:
    return _r2_proxy_json("POST", "/learn/test", req.model_dump(), timeout=35.0)


@app.post("/api/r2/learn/confirm")
def api_r2_learn_confirm(req: R2LearnConfirmReq) -> Any:
    return _r2_proxy_json("POST", "/learn/confirm", req.model_dump(), timeout=35.0)


@app.post("/api/r2/learn/cancel")
def api_r2_learn_cancel(req: R2LearnCancelReq) -> Any:
    return _r2_proxy_json("POST", "/learn/cancel", req.model_dump(), timeout=30.0)


@app.post("/api/r2/learn/sample/delete")
def api_r2_learn_sample_delete(req: R2LearnDeleteReq) -> Any:
    return _r2_proxy_json("POST", "/learn/sample/delete", req.model_dump(), timeout=5.0)


@app.post("/api/r2/learn/toggle")
def api_r2_learn_toggle(req: R2LearnToggleReq) -> Any:
    return _r2_proxy_json("POST", "/learn/toggle", req.model_dump(), timeout=5.0)


@app.post("/api/r2/z_heights")
def api_r2_z_heights(req: R2ZHeightsReq) -> Any:
    return _r2_proxy_json("POST", "/z_heights", req.model_dump(exclude_none=True), timeout=5.0)


@app.post("/api/r2/profile")
def api_r2_profile(req: R2ProfileModeReq) -> Any:
    return _r2_proxy_json("POST", "/profile", req.model_dump(), timeout=4.0)


@app.post("/api/r2/profile/6cell/capture_housing")
def api_r2_profile_6cell_capture_housing() -> Any:
    return _r2_proxy_json("POST", "/profile/6cell/capture_housing", timeout=8.0)


@app.post("/api/r2/profile/6cell/capture_lid")
def api_r2_profile_6cell_capture_lid() -> Any:
    return _r2_proxy_json("POST", "/profile/6cell/capture_lid", timeout=8.0)


@app.post("/api/r2/model/reload")
def api_r2_model_reload() -> Any:
    return _r2_proxy_json("POST", "/model/reload", timeout=4.0)


def _safe_dataset_stem(stem: str) -> str:
    clean = Path(stem).name
    if clean != stem or not clean or ".." in clean or "/" in clean or "\\" in clean:
        raise HTTPException(status_code=400, detail="잘못된 파일 이름입니다.")
    return clean


@app.get("/api/r2/dataset/list")
def api_r2_dataset_list() -> dict[str, Any]:
    R2_DATASET_RAW.mkdir(parents=True, exist_ok=True)
    R2_DATASET_LABELS.mkdir(parents=True, exist_ok=True)
    items: list[dict[str, Any]] = []
    for jpg in sorted(R2_DATASET_RAW.glob("*.jpg"), reverse=True):
        stem = jpg.stem
        lbl_p = R2_DATASET_LABELS / f"{stem}.txt"
        meta_p = R2_DATASET_RAW / f"{stem}.json"
        labels: list[dict[str, float]] = []
        if lbl_p.is_file():
            for line in lbl_p.read_text(encoding="utf-8").splitlines():
                parts = line.strip().split()
                if len(parts) >= 11:
                    _, xc, yc, w, h, cx, cy, _, px, py, _ = map(float, parts[:11])
                    labels.append({
                        "xc": round(xc * 1280.0, 1),
                        "yc": round(yc * 720.0, 1),
                        "w": round(w * 1280.0, 1),
                        "h": round(h * 720.0, 1),
                        "cx": round(cx * 1280.0, 1),
                        "cy": round(cy * 720.0, 1),
                        "px": round(px * 1280.0, 1),
                        "py": round(py * 720.0, 1),
                    })
        draft_lids = []
        if meta_p.is_file():
            try:
                draft_lids = json.loads(meta_p.read_text(encoding="utf-8")).get("lids", [])
            except Exception:
                pass
        items.append({
            "stem": stem,
            "file": jpg.name,
            "labeled": lbl_p.is_file(),
            "labels": labels,
            "draft_lids": draft_lids,
        })
    return {"items": items}


@app.get("/api/r2/dataset/image/{stem}")
def api_r2_dataset_image(stem: str) -> FileResponse:
    s = _safe_dataset_stem(stem)
    target = (R2_DATASET_RAW / f"{s}.jpg").resolve()
    if not target.is_relative_to(R2_DATASET_RAW.resolve()) or not target.is_file():
        raise HTTPException(status_code=404, detail="Dataset image not found")
    return FileResponse(target)


@app.post("/api/r2/dataset/label")
def api_r2_dataset_label(req: R2DatasetLabelReq) -> dict[str, Any]:
    s = _safe_dataset_stem(req.stem)
    if not (R2_DATASET_RAW / f"{s}.jpg").is_file():
        raise HTTPException(status_code=404, detail="Dataset image not found")
    R2_DATASET_LABELS.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    for it in req.items:
        xc = max(0.0, min(1.0, it.xc / 1280.0))
        yc = max(0.0, min(1.0, it.yc / 720.0))
        w = max(0.005, min(1.0, it.w / 1280.0))
        h = max(0.005, min(1.0, it.h / 720.0))
        cx = max(0.0, min(1.0, it.cx / 1280.0))
        cy = max(0.0, min(1.0, it.cy / 720.0))
        px = max(0.0, min(1.0, it.px / 1280.0))
        py = max(0.0, min(1.0, it.py / 720.0))
        lines.append(f"0 {xc:.6f} {yc:.6f} {w:.6f} {h:.6f} {cx:.6f} {cy:.6f} 2 {px:.6f} {py:.6f} 2")
    lbl_p = R2_DATASET_LABELS / f"{s}.txt"
    lbl_p.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return {"ok": True, "stem": s, "count": len(lines)}


@app.delete("/api/r2/dataset/{stem}")
def api_r2_dataset_delete(stem: str) -> dict[str, Any]:
    s = _safe_dataset_stem(stem)
    removed = 0
    for p in (
        R2_DATASET_RAW / f"{s}.jpg",
        R2_DATASET_RAW / f"{s}.json",
        R2_DATASET_RAW / f"{s}_depth.npy",
        R2_DATASET_LABELS / f"{s}.txt",
    ):
        if p.is_file():
            p.unlink()
            removed += 1
    return {"ok": True, "removed": removed}


@app.post("/api/r2/model/train")
def api_r2_model_train(req: R2TrainReq) -> dict[str, Any]:
    yolo_py = ROOT_DIR / ".venv_yolo" / "Scripts" / "python.exe"
    if not yolo_py.is_file():
        raise HTTPException(status_code=503, detail=".venv_yolo 환경이 아직 준비되지 않았습니다.")
    cmd = [
        str(yolo_py),
        "-u",
        "scripts/train_r2_lid_pose.py",
        "--epochs", str(max(10, min(300, int(req.epochs)))),
        "--batch", str(max(2, min(32, int(req.batch)))),
        "--imgsz", str(int(req.imgsz)),
    ]
    YOLO_TRAIN.start(cmd)
    return {"started": True, "command": " ".join(cmd)}


@app.get("/api/r2/model/train/status")
def api_r2_model_train_status() -> dict[str, Any]:
    meta: dict[str, Any] = {}
    if R2_META_PATH.is_file():
        try:
            meta = json.loads(R2_META_PATH.read_text(encoding="utf-8"))
        except Exception:
            meta = {}
    return {
        **YOLO_TRAIN.snapshot(),
        "model_exists": R2_ONNX_PATH.is_file(),
        "model_meta": meta,
    }


@app.get("/api/r2/stream")
async def api_r2_stream(request: Request) -> StreamingResponse:
    await asyncio.to_thread(_ensure_r2_worker)

    async def gen():
        resp = None
        try:
            resp = await asyncio.to_thread(
                urllib.request.urlopen,
                f"http://127.0.0.1:{R2_WORKER_PORT}/stream",
                None,
                6.0,
            )
            while not await request.is_disconnected():
                chunk = await asyncio.to_thread(resp.read, 8192)
                if not chunk:
                    break
                yield chunk
        except Exception:
            return
        finally:
            if resp is not None:
                try:
                    resp.close()
                except Exception:
                    pass

    return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=frame")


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
    cmd = [py_exe, "-u", "src/vision_plc_bridge.py", "--plc-gateway-port", str(PLC_GATEWAY_PORT)]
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

    plc_cfg = _load_config().get("plc", {})
    r2_linked = False
    r2_error: str | None = None
    if req.include_r2:
        try:
            _r2_proxy_json(
                "POST",
                "/plc/mode",
                {
                    "enabled": True,
                    "ip": str(plc_cfg.get("ip", "192.168.3.130")),
                    "port": int(plc_cfg.get("port", 5020)),
                    "speed": 45,
                    "gateway_url": PLC_GATEWAY_URL,
                },
                timeout=3.0,
            )
            r2_linked = True
        except Exception as exc:
            r2_error = getattr(exc, "detail", str(exc))
    elif _r2_ping():
        try:
            _r2_proxy_json("POST", "/plc/mode", {"enabled": False}, timeout=2.0)
        except Exception:
            pass
    return {
        "started": True,
        "command": " ".join(cmd),
        "r2_linked": r2_linked,
        "r2_error": r2_error,
        "shared_port": int(plc_cfg.get("port", 5020)),
    }


@app.post("/api/bridge/stop")
def api_bridge_stop() -> dict[str, Any]:
    if _r2_ping():
        try:
            _r2_proxy_json("POST", "/plc/mode", {"enabled": False}, timeout=2.0)
        except Exception:
            pass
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


def _fetch_r2_plc_status() -> dict[str, Any]:
    empty: dict[str, Any] = {
        "available": False,
        "enabled": False,
        "connected": False,
        "ip": "192.168.3.130",
        "port": 5020,
        "gateway_url": "",
        "shared_port": False,
        "error": None,
        "cycles": 0,
        "tx": {},
        "actual": {},
        "mismatches": [],
        "events": [],
        "last_read_at": None,
        "last_trig_at": None,
    }
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{R2_WORKER_PORT}/status",
            headers={"Connection": "close"},
        )
        with urllib.request.urlopen(req, timeout=0.45) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        plc = payload.get("plc") or {}
        return {
            **empty,
            **plc,
            "available": True,
            "stage_id": payload.get("stage_id"),
            "stage_label": payload.get("stage_label"),
            "cycle_running": bool(payload.get("cycle_running", False)),
            "robot_connected": bool((payload.get("robot") or {}).get("connected", False)),
            "camera_connected": bool((payload.get("camera") or {}).get("connected", False)),
        }
    except Exception:
        return empty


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
    data["r2"] = _fetch_r2_plc_status()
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


# ---------------- R2 Vision & Robot Control (Tab 05) ----------------

@app.get("/api/r2/status")
def api_r2_status() -> Any:
    return _r2_proxy_json("GET", "/status", timeout=3.0)


@app.post("/api/r2/cycle/start")
def api_r2_cycle_start(req: R2CycleReq) -> Any:
    return _r2_proxy_json("POST", "/cycle/start", req.model_dump(), timeout=4.0)


@app.post("/api/r2/cycle/resume")
def api_r2_cycle_resume(req: R2CycleReq) -> Any:
    return _r2_proxy_json("POST", "/cycle/resume", req.model_dump(), timeout=8.0)


@app.post("/api/r2/plc/pass_current")
def api_r2_plc_pass_current(req: R2PassCurrentReq) -> Any:
    return _r2_proxy_json("POST", "/plc/pass_current", req.model_dump(), timeout=25.0)


@app.post("/api/r2/robot/stop")
def api_r2_robot_stop() -> Any:
    return _r2_proxy_json("POST", "/robot/stop", timeout=3.0)


@app.post("/api/r2/robot/recover")
def api_r2_robot_recover() -> Any:
    return _r2_proxy_json("POST", "/robot/recover", timeout=5.0)


@app.post("/api/r2/robot/home")
def api_r2_robot_home() -> Any:
    return _r2_proxy_json("POST", "/robot/home", {"speed": 25}, timeout=5.0)


@app.post("/api/r2/camera/reset")
def api_r2_camera_reset() -> Any:
    return _r2_proxy_json("POST", "/camera/reset", timeout=4.0)


@app.post("/api/r2/plc/mode")
def api_r2_plc_mode(req: R2PlcModeReq) -> Any:
    return _r2_proxy_json("POST", "/plc/mode", req.model_dump(), timeout=6.0)


@app.post("/api/r2/plc/skip")
def api_r2_plc_skip(req: R2PlcSkipReq) -> Any:
    return _r2_proxy_json("POST", "/plc/skip", req.model_dump(), timeout=5.0)


@app.post("/api/r2/plc/clear_error")
def api_r2_plc_clear_error() -> Any:
    return _r2_proxy_json("POST", "/plc/clear_error", timeout=8.0)


@app.post("/api/r2/robot/gripper")
def api_r2_robot_gripper(req: R2GripperReq) -> Any:
    return _r2_proxy_json("POST", "/robot/gripper", req.model_dump(), timeout=5.0)


@app.post("/api/r2/policy")
def api_r2_policy(req: R2PolicyReq) -> Any:
    return _r2_proxy_json("POST", "/policy", req.model_dump(exclude_none=True), timeout=4.0)


@app.post("/api/r2/dataset/capture")
def api_r2_dataset_capture() -> Any:
    return _r2_proxy_json("POST", "/dataset/capture", timeout=6.0)


@app.post("/api/r2/template/capture")
def api_r2_template_capture() -> Any:
    return _r2_proxy_json("POST", "/template/capture", timeout=4.0)


@app.get("/api/r2/incidents")
def api_r2_incidents() -> Any:
    return _r2_proxy_json("GET", "/incidents", timeout=4.0)


@app.get("/api/r2/incidents/{inc_id}")
def api_r2_incident_detail(inc_id: str) -> Any:
    return _r2_proxy_json("GET", f"/incidents/{inc_id}", timeout=4.0)


@app.post("/api/r2/tuning/rollback")
def api_r2_tuning_rollback() -> Any:
    return _r2_proxy_json("POST", "/tuning/rollback", timeout=4.0)


@app.post("/api/r2/station/teach")
def api_r2_station_teach(req: R2StationTeachReq) -> Any:
    return _r2_proxy_json("POST", "/station/teach", req.model_dump(), timeout=5.0)


@app.post("/api/r2/place/teach")
def api_r2_place_teach() -> Any:
    return _r2_proxy_json("POST", "/place/teach", timeout=8.0)


@app.post("/api/r2/place/nudge")
def api_r2_place_nudge(req: R2PlaceNudgeReq) -> Any:
    return _r2_proxy_json("POST", "/place/nudge", req.model_dump(), timeout=4.0)


@app.post("/api/r2/learn/pick/probe")
def api_r2_learn_pick_probe(req: R2LearnProbeReq) -> Any:
    return _r2_proxy_json("POST", "/learn/pick/probe", req.model_dump(), timeout=35.0)


@app.post("/api/r2/learn/place/probe")
def api_r2_learn_place_probe(req: R2LearnProbeReq) -> Any:
    return _r2_proxy_json("POST", "/learn/place/probe", req.model_dump(), timeout=35.0)


@app.post("/api/r2/learn/jog")
def api_r2_learn_jog(req: R2LearnJogReq) -> Any:
    return _r2_proxy_json("POST", "/learn/jog", req.model_dump(), timeout=15.0)


@app.post("/api/r2/learn/test")
def api_r2_learn_test(req: R2LearnTestReq) -> Any:
    return _r2_proxy_json("POST", "/learn/test", req.model_dump(), timeout=35.0)


@app.post("/api/r2/learn/confirm")
def api_r2_learn_confirm(req: R2LearnConfirmReq) -> Any:
    return _r2_proxy_json("POST", "/learn/confirm", req.model_dump(), timeout=35.0)


@app.post("/api/r2/learn/cancel")
def api_r2_learn_cancel(req: R2LearnCancelReq) -> Any:
    return _r2_proxy_json("POST", "/learn/cancel", req.model_dump(), timeout=30.0)


@app.post("/api/r2/learn/sample/delete")
def api_r2_learn_sample_delete(req: R2LearnDeleteReq) -> Any:
    return _r2_proxy_json("POST", "/learn/sample/delete", req.model_dump(), timeout=5.0)


@app.post("/api/r2/learn/toggle")
def api_r2_learn_toggle(req: R2LearnToggleReq) -> Any:
    return _r2_proxy_json("POST", "/learn/toggle", req.model_dump(), timeout=5.0)


@app.post("/api/r2/z_heights")
def api_r2_z_heights(req: R2ZHeightsReq) -> Any:
    return _r2_proxy_json("POST", "/z_heights", req.model_dump(exclude_none=True), timeout=5.0)


@app.post("/api/r2/profile")
def api_r2_profile(req: R2ProfileModeReq) -> Any:
    return _r2_proxy_json("POST", "/profile", req.model_dump(), timeout=4.0)


@app.post("/api/r2/profile/6cell/capture_housing")
def api_r2_profile_6cell_capture_housing() -> Any:
    return _r2_proxy_json("POST", "/profile/6cell/capture_housing", timeout=8.0)


@app.post("/api/r2/profile/6cell/capture_lid")
def api_r2_profile_6cell_capture_lid() -> Any:
    return _r2_proxy_json("POST", "/profile/6cell/capture_lid", timeout=8.0)


@app.post("/api/r2/model/reload")
def api_r2_model_reload() -> Any:
    return _r2_proxy_json("POST", "/model/reload", timeout=4.0)


def _safe_dataset_stem(stem: str) -> str:
    clean = Path(stem).name
    if clean != stem or not clean or ".." in clean or "/" in clean or "\\" in clean:
        raise HTTPException(status_code=400, detail="잘못된 파일 이름입니다.")
    return clean


@app.get("/api/r2/dataset/list")
def api_r2_dataset_list() -> dict[str, Any]:
    R2_DATASET_RAW.mkdir(parents=True, exist_ok=True)
    R2_DATASET_LABELS.mkdir(parents=True, exist_ok=True)
    items: list[dict[str, Any]] = []
    for jpg in sorted(R2_DATASET_RAW.glob("*.jpg"), reverse=True):
        stem = jpg.stem
        lbl_p = R2_DATASET_LABELS / f"{stem}.txt"
        meta_p = R2_DATASET_RAW / f"{stem}.json"
        labels: list[dict[str, float]] = []
        if lbl_p.is_file():
            for line in lbl_p.read_text(encoding="utf-8").splitlines():
                parts = line.strip().split()
                if len(parts) >= 11:
                    _, xc, yc, w, h, cx, cy, _, px, py, _ = map(float, parts[:11])
                    labels.append({
                        "xc": round(xc * 1280.0, 1),
                        "yc": round(yc * 720.0, 1),
                        "w": round(w * 1280.0, 1),
                        "h": round(h * 720.0, 1),
                        "cx": round(cx * 1280.0, 1),
                        "cy": round(cy * 720.0, 1),
                        "px": round(px * 1280.0, 1),
                        "py": round(py * 720.0, 1),
                    })
        draft_lids = []
        if meta_p.is_file():
            try:
                draft_lids = json.loads(meta_p.read_text(encoding="utf-8")).get("lids", [])
            except Exception:
                pass
        items.append({
            "stem": stem,
            "file": jpg.name,
            "labeled": lbl_p.is_file(),
            "labels": labels,
            "draft_lids": draft_lids,
        })
    return {"items": items}


@app.get("/api/r2/dataset/image/{stem}")
def api_r2_dataset_image(stem: str) -> FileResponse:
    s = _safe_dataset_stem(stem)
    target = (R2_DATASET_RAW / f"{s}.jpg").resolve()
    if not target.is_relative_to(R2_DATASET_RAW.resolve()) or not target.is_file():
        raise HTTPException(status_code=404, detail="Dataset image not found")
    return FileResponse(target)


@app.post("/api/r2/dataset/label")
def api_r2_dataset_label(req: R2DatasetLabelReq) -> dict[str, Any]:
    s = _safe_dataset_stem(req.stem)
    if not (R2_DATASET_RAW / f"{s}.jpg").is_file():
        raise HTTPException(status_code=404, detail="Dataset image not found")
    R2_DATASET_LABELS.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    for it in req.items:
        xc = max(0.0, min(1.0, it.xc / 1280.0))
        yc = max(0.0, min(1.0, it.yc / 720.0))
        w = max(0.005, min(1.0, it.w / 1280.0))
        h = max(0.005, min(1.0, it.h / 720.0))
        cx = max(0.0, min(1.0, it.cx / 1280.0))
        cy = max(0.0, min(1.0, it.cy / 720.0))
        px = max(0.0, min(1.0, it.px / 1280.0))
        py = max(0.0, min(1.0, it.py / 720.0))
        lines.append(f"0 {xc:.6f} {yc:.6f} {w:.6f} {h:.6f} {cx:.6f} {cy:.6f} 2 {px:.6f} {py:.6f} 2")
    lbl_p = R2_DATASET_LABELS / f"{s}.txt"
    lbl_p.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return {"ok": True, "stem": s, "count": len(lines)}


@app.delete("/api/r2/dataset/{stem}")
def api_r2_dataset_delete(stem: str) -> dict[str, Any]:
    s = _safe_dataset_stem(stem)
    removed = 0
    for p in (
        R2_DATASET_RAW / f"{s}.jpg",
        R2_DATASET_RAW / f"{s}.json",
        R2_DATASET_RAW / f"{s}_depth.npy",
        R2_DATASET_LABELS / f"{s}.txt",
    ):
        if p.is_file():
            p.unlink()
            removed += 1
    return {"ok": True, "removed": removed}


@app.post("/api/r2/model/train")
def api_r2_model_train(req: R2TrainReq) -> dict[str, Any]:
    yolo_py = ROOT_DIR / ".venv_yolo" / "Scripts" / "python.exe"
    if not yolo_py.is_file():
        raise HTTPException(status_code=503, detail=".venv_yolo 환경이 아직 준비되지 않았습니다.")
    cmd = [
        str(yolo_py),
        "-u",
        "scripts/train_r2_lid_pose.py",
        "--epochs", str(max(10, min(300, int(req.epochs)))),
        "--batch", str(max(2, min(32, int(req.batch)))),
        "--imgsz", str(int(req.imgsz)),
    ]
    YOLO_TRAIN.start(cmd)
    return {"started": True, "command": " ".join(cmd)}


@app.get("/api/r2/model/train/status")
def api_r2_model_train_status() -> dict[str, Any]:
    meta: dict[str, Any] = {}
    if R2_META_PATH.is_file():
        try:
            meta = json.loads(R2_META_PATH.read_text(encoding="utf-8"))
        except Exception:
            meta = {}
    return {
        **YOLO_TRAIN.snapshot(),
        "model_exists": R2_ONNX_PATH.is_file(),
        "model_meta": meta,
    }


@app.get("/api/r2/stream")
async def api_r2_stream(request: Request) -> StreamingResponse:
    await asyncio.to_thread(_ensure_r2_worker)

    async def gen():
        resp = None
        try:
            resp = await asyncio.to_thread(
                urllib.request.urlopen,
                f"http://127.0.0.1:{R2_WORKER_PORT}/stream",
                None,
                6.0,
            )
            while not await request.is_disconnected():
                chunk = await asyncio.to_thread(resp.read, 8192)
                if not chunk:
                    break
                yield chunk
        except Exception:
            return
        finally:
            if resp is not None:
                try:
                    resp.close()
                except Exception:
                    pass

    return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=frame")
