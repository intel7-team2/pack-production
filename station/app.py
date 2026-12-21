"""FastAPI backend for the V1 (top cell polarity) AI Training & Commissioning Station.

V2 (side lid) runs on its own PC in the separate pack-production-vision-v2 project.
"""

from __future__ import annotations

import base64
import csv
import json
import os
import shutil
import subprocess
import sys
import threading
from collections import deque
from pathlib import Path
from typing import Any, Callable

import asyncio
from datetime import datetime

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.camera_live import CameraHub
from src.camera_utils import backend_name, enumerate_cameras, resolve_index
from src.msmf_devices import list_msmf_devices
from src.dataset_tools import (
    IMAGE_EXTS,
    audit_dataset,
    delete_sample,
    import_roboflow_zip,
    list_split_samples,
    save_sample_labels,
    save_uploaded_sample,
    sync_data_yaml,
)
from src.plc_monitor import MON_PREFIX, check_plc_config
from src import verdict_photos
from src.judges import (
    NG_LABELS,
    Vision1Judge,
    imdecode_bytes,
    imread_unicode,
    render_v1_overlay,
)

CONFIG_PATH = ROOT_DIR / "configs" / "config.json"
DATASET_DIR = ROOT_DIR / "datasets" / "v1_cell_polarity"
MODELS_DIR = ROOT_DIR / "models"
SAMPLES_DIR = ROOT_DIR / "samples"
LOGS_DIR = ROOT_DIR / "logs"
STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="Battery Vision AI Station", version="8.0")


class _ManagedProc:
    """Thread-safe subprocess wrapper with bounded log ring buffer."""

    def __init__(self, log_file: Path | None = None, on_line: Callable[[str], bool] | None = None):
        self.lock = threading.Lock()
        self.proc: subprocess.Popen[str] | None = None
        self.logs: deque[str] = deque(maxlen=400)
        self.command: list[str] = []
        self.returncode: int | None = None
        self.log_file = log_file
        self.on_line = on_line  # returns True when it took the line (not shown in the log)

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
            self.proc = subprocess.Popen(
                cmd,
                cwd=str(ROOT_DIR),
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},  # else Korean errors arrive as cp949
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
            if self.on_line is not None and self.on_line(clean):
                continue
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


TRAINER = _ManagedProc(LOGS_DIR / "train_latest.log")
PLC_HISTORY_PATH = LOGS_DIR / "plc_history.jsonl"  # every verdict sent, PASS too
PLC_STATE: dict[str, Any] = {}


def _on_bridge_line(line: str) -> bool:
    """Take the bridge's @MON lines. Never raises: the pump must keep emptying the bridge's stdout."""
    if not line.startswith(MON_PREFIX):
        return False
    try:
        msg = json.loads(line[len(MON_PREFIX):])
        if msg.pop("kind") == "state":
            PLC_STATE.clear()
            PLC_STATE.update(msg)
        else:
            PLC_HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
            with PLC_HISTORY_PATH.open("a", encoding="utf-8") as f:
                f.write(json.dumps(msg, ensure_ascii=False) + "\n")
    except Exception as exc:  # noqa: BLE001
        print(f"[MON] {exc}", flush=True)
    return True


BRIDGE = _ManagedProc(LOGS_DIR / "bridge_latest.log", on_line=_on_bridge_line)


def _active_python() -> tuple[str, bool]:
    venv_py = ROOT_DIR / ".venv" / "Scripts" / "python.exe"
    if venv_py.is_file():
        return str(venv_py), True
    return sys.executable, False


def _probe_runtime(py_exe: str) -> dict[str, Any]:
    """Probe installed ML/CV/PLC libraries and GPU status in the active Python."""
    probe_code = (
        "import json, sys\n"
        "out = {'python_version': sys.version.split()[0], 'torch': False, 'torch_version': None, "
        "'cuda_available': False, 'gpu_name': None, 'vram_gb': None, 'ultralytics': False, "
        "'cv2': False, 'pymcprotocol': False, 'fastapi': False}\n"
        "for name in ('ultralytics', 'cv2', 'pymcprotocol', 'fastapi'):\n"
        "    try:\n"
        "        __import__(name)\n"
        "        out[name] = True\n"
        "    except Exception:\n"
        "        pass\n"
        "try:\n"
        "    import torch\n"
        "    out['torch'] = True\n"
        "    out['torch_version'] = torch.__version__\n"
        "    out['cuda_available'] = bool(torch.cuda.is_available())\n"
        "    if out['cuda_available']:\n"
        "        props = torch.cuda.get_device_properties(0)\n"
        "        out['gpu_name'] = props.name\n"
        "        out['vram_gb'] = round(props.total_memory / (1024**3), 2)\n"
        "except Exception:\n"
        "    pass\n"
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
    return {
        "python_version": sys.version.split()[0],
        "torch": False,
        "torch_version": None,
        "cuda_available": False,
        "gpu_name": None,
        "vram_gb": None,
        "ultralytics": False,
        "cv2": False,
        "pymcprotocol": False,
        "fastapi": True,
    }


def _load_config() -> dict[str, Any]:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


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


def _parse_latest_results_csv() -> list[dict[str, float]]:
    runs_dir = ROOT_DIR / "runs" / "detect"
    if not runs_dir.is_dir():
        return []
    csvs = sorted(runs_dir.glob("*/results.csv"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not csvs:
        return []
    rows = list(csv.DictReader(csvs[0].read_text(encoding="utf-8", errors="replace").splitlines()))
    series: list[dict[str, float]] = []
    for row in rows:
        clean = {k.strip(): v.strip() for k, v in row.items() if k}
        def pick(prefix: str, default: float = 0.0) -> float:
            for k, v in clean.items():
                if k.startswith(prefix):
                    try:
                        return float(v)
                    except ValueError:
                        return default
            return default
        series.append(
            {
                "epoch": pick("epoch"),
                "box_loss": round(pick("train/box_loss"), 4),
                "val_cls_loss": round(pick("val/cls_loss"), 4),
                "mAP50": round(pick("metrics/mAP50("), 4),
                "recall": round(pick("metrics/recall"), 4),
            }
        )
    return series


# ---------------- Pydantic Request Models ----------------

class ZipImportReq(BaseModel):
    zip_b64: str
    clear_existing: bool = False


class SampleUploadReq(BaseModel):
    split: str = Field(..., pattern="^(train|val)$")
    filename: str
    image_b64: str
    label_text: str | None = None


class LabelBox(BaseModel):
    cls_id: int = Field(..., ge=0, le=2)
    cx: float = Field(..., ge=0.0, le=1.0)
    cy: float = Field(..., ge=0.0, le=1.0)
    w: float = Field(..., gt=0.0, le=1.0)
    h: float = Field(..., gt=0.0, le=1.0)


class SaveLabelReq(BaseModel):
    split: str = Field(..., pattern="^(train|val)$")
    filename: str
    boxes: list[LabelBox] = Field(default_factory=list)


class DeleteSampleReq(BaseModel):
    split: str = Field(..., pattern="^(train|val)$")
    filename: str


class AutoLabelReq(BaseModel):
    split: str = Field(..., pattern="^(train|val)$")
    filename: str
    conf: float = Field(0.35, ge=0.1, le=0.95)


class TrainStartReq(BaseModel):
    epochs: int = Field(80, ge=1, le=300)
    imgsz: int = Field(640, ge=320, le=1280)
    batch: int = Field(0, ge=0, le=64)
    patience: int = Field(20, ge=1, le=100)
    hsv_v: float = Field(0.25, ge=0.0, le=1.0)
    degrees: float = Field(5.0, ge=0.0, le=45.0)
    allow_cpu: bool = False


class PromoteModelReq(BaseModel):
    archive_name: str


class V1TestReq(BaseModel):
    image_b64: str | None = None
    sample_path: str | None = None
    conf_thresh: float = Field(0.85, ge=0.1, le=0.99)


class CameraCaptureReq(BaseModel):
    split: str = Field(..., pattern="^(train|val)$")


class CameraSelectReq(BaseModel):
    index: int = Field(..., ge=0)
    device_path: str = ""


class BridgeStartReq(BaseModel):
    mock_cam: bool = True
    mock_plc: bool = True
    preview: bool = False


# ---------------- Routes ----------------

@app.get("/", response_class=HTMLResponse)
def index_page() -> FileResponse:
    # no-cache: without it browsers heuristically reuse an old index.html after updates.
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/api/health")
def api_health() -> dict[str, Any]:
    py_exe, venv_exists = _active_python()
    runtime = _probe_runtime(py_exe)
    pretrained = MODELS_DIR / "pretrained" / "yolov8n.pt"
    best_pt = MODELS_DIR / "v1_cell_polarity_best.pt"
    report_path = MODELS_DIR / "v1_training_report.json"
    audit = audit_dataset(DATASET_DIR)

    v1_report = None
    if report_path.is_file():
        try:
            v1_report = json.loads(report_path.read_text(encoding="utf-8"))
        except Exception:
            v1_report = None

    return {
        "venv_exists": venv_exists,
        "python_exe": py_exe,
        "runtime": runtime,
        "pretrained_yolov8n": {
            "exists": pretrained.is_file(),
            "size_mb": round(pretrained.stat().st_size / (1024 * 1024), 2) if pretrained.is_file() else 0.0,
        },
        "v1_best_model": {
            "exists": best_pt.is_file(),
            "size_mb": round(best_pt.stat().st_size / (1024 * 1024), 2) if best_pt.is_file() else 0.0,
            "mtime": int(best_pt.stat().st_mtime) if best_pt.is_file() else None,
        },
        "v1_training_report": v1_report,
        "dataset_counts": {
            "train": audit["splits"]["train"]["images"],
            "val": audit["splits"]["val"]["images"],
            "ready": audit["ready_for_training"],
        },
        "trainer_running": TRAINER.is_running(),
        "bridge_running": BRIDGE.is_running(),
    }


@app.get("/api/dataset/audit")
def api_dataset_audit() -> dict[str, Any]:
    return audit_dataset(DATASET_DIR)


@app.post("/api/dataset/sync-yaml")
def api_dataset_sync_yaml() -> dict[str, Any]:
    p = sync_data_yaml(DATASET_DIR)
    return {"yaml_path": p.as_posix(), "audit": audit_dataset(DATASET_DIR)}


@app.post("/api/dataset/import-zip")
def api_dataset_import_zip(req: ZipImportReq) -> dict[str, Any]:
    try:
        zbytes = _decode_b64_bytes(req.zip_b64)
        return import_roboflow_zip(zbytes, DATASET_DIR, clear_existing=req.clear_existing)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"ZIP 가져오기 실패: {exc}") from exc


@app.post("/api/dataset/upload")
def api_dataset_upload(req: SampleUploadReq) -> dict[str, Any]:
    try:
        img_bytes = _decode_b64_bytes(req.image_b64)
        saved = save_uploaded_sample(DATASET_DIR, req.split, req.filename, img_bytes, req.label_text)
        return {"saved": saved, "audit": audit_dataset(DATASET_DIR)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/dataset/samples")
def api_dataset_samples(split: str = Query("train", pattern="^(train|val)$"), limit: int = 300) -> dict[str, Any]:
    return {"split": split, "items": list_split_samples(DATASET_DIR, split, limit=limit)}


@app.post("/api/dataset/save-label")
def api_dataset_save_label(req: SaveLabelReq) -> dict[str, Any]:
    try:
        boxes = [b.model_dump() for b in req.boxes]
        saved = save_sample_labels(DATASET_DIR, req.split, req.filename, boxes)
        return {"saved": saved, "audit": audit_dataset(DATASET_DIR)}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/dataset/delete")
def api_dataset_delete(req: DeleteSampleReq) -> dict[str, Any]:
    try:
        deleted = delete_sample(DATASET_DIR, req.split, req.filename)
        return {"deleted": deleted, "audit": audit_dataset(DATASET_DIR)}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/dataset/auto-label")
def api_dataset_auto_label(req: AutoLabelReq) -> dict[str, Any]:
    best_pt = MODELS_DIR / "v1_cell_polarity_best.pt"
    if not best_pt.is_file():
        raise HTTPException(
            status_code=400,
            detail="1차 학습 모델(models/v1_cell_polarity_best.pt)이 아직 없습니다. 먼저 20~30장 직접 라벨링 후 [03 학습]을 1회 실행하면 AI 자동 예측을 쓸 수 있습니다.",
        )
    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise HTTPException(status_code=400, detail="ultralytics가 설치되지 않았습니다.") from exc

    img_dir = (DATASET_DIR / req.split / "images").resolve()
    img_path = (img_dir / Path(req.filename).name).resolve()
    if not img_path.is_relative_to(img_dir) or not img_path.is_file():
        raise HTTPException(status_code=404, detail="이미지 파일을 찾을 수 없습니다.")
    frame = imread_unicode(img_path)
    if frame is None:
        raise HTTPException(status_code=400, detail="이미지 읽기 실패")

    img_h, img_w = frame.shape[:2]
    model = YOLO(str(best_pt))
    res = model.predict(source=frame, conf=req.conf, verbose=False)[0]
    boxes: list[dict[str, Any]] = []
    if res.boxes is not None:
        for b in res.boxes:
            cx, cy, w, h = b.xywh[0].tolist()
            cls_id = int(b.cls[0])
            boxes.append(
                {
                    "cls_id": cls_id,
                    "cls": str(res.names[cls_id]),
                    "cx": round(float(cx) / img_w, 6),
                    "cy": round(float(cy) / img_h, 6),
                    "w": round(float(w) / img_w, 6),
                    "h": round(float(h) / img_h, 6),
                    "conf": round(float(b.conf[0]), 3),
                }
            )
    return {"filename": img_path.name, "boxes": boxes}


@app.get("/api/dataset/image/{split}/{filename}")
def api_dataset_image(split: str, filename: str) -> FileResponse:
    if split not in ("train", "val"):
        raise HTTPException(status_code=400, detail="invalid split")
    base_dir = (DATASET_DIR / split / "images").resolve()
    target = (base_dir / filename).resolve()
    if not target.is_relative_to(base_dir) or not target.is_file():
        raise HTTPException(status_code=404, detail="image not found")
    return FileResponse(target)


@app.post("/api/train/start")
def api_train_start(req: TrainStartReq) -> dict[str, Any]:
    py_exe, _ = _active_python()
    cmd = [
        py_exe,
        "scripts/train_v1.py",
        "--epochs",
        str(req.epochs),
        "--imgsz",
        str(req.imgsz),
        "--batch",
        str(req.batch),
        "--patience",
        str(req.patience),
        "--hsv-v",
        str(req.hsv_v),
        "--degrees",
        str(req.degrees),
    ]
    if req.allow_cpu:
        cmd.append("--allow-cpu")
    TRAINER.start(cmd)
    return {"started": True, "command": " ".join(cmd)}


@app.post("/api/train/stop")
def api_train_stop() -> dict[str, Any]:
    TRAINER.stop()
    return {"stopped": True}


@app.get("/api/train/status")
def api_train_status() -> dict[str, Any]:
    snap = TRAINER.snapshot()
    report_path = MODELS_DIR / "v1_training_report.json"
    report = None
    if report_path.is_file():
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
        except Exception:
            report = None
    archive_dir = MODELS_DIR / "archive"
    archives = []
    if archive_dir.is_dir():
        for p in sorted(archive_dir.glob("*.pt"), key=lambda x: x.stat().st_mtime, reverse=True):
            archives.append(
                {
                    "name": p.name,
                    "size_mb": round(p.stat().st_size / (1024 * 1024), 2),
                    "mtime": int(p.stat().st_mtime),
                }
            )
    snap["series"] = _parse_latest_results_csv()
    snap["report"] = report
    snap["archives"] = archives
    return snap


@app.post("/api/models/promote")
def api_models_promote(req: PromoteModelReq) -> dict[str, Any]:
    archive_dir = (MODELS_DIR / "archive").resolve()
    src = (archive_dir / req.archive_name).resolve()
    if not src.is_relative_to(archive_dir) or not src.is_file() or src.suffix != ".pt":
        raise HTTPException(status_code=404, detail="아카이브 모델 파일을 찾을 수 없습니다.")
    dst = MODELS_DIR / "v1_cell_polarity_best.pt"
    shutil.copy2(src, dst)
    return {"promoted": src.name, "target": dst.as_posix()}


@app.post("/api/v1/test")
def api_v1_test(req: V1TestReq) -> dict[str, Any]:
    best_pt = MODELS_DIR / "v1_cell_polarity_best.pt"
    if not best_pt.is_file():
        raise HTTPException(
            status_code=400,
            detail="학습된 모델(models/v1_cell_polarity_best.pt)이 없습니다. 먼저 V1 데이터를 학습하세요.",
        )
    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise HTTPException(
            status_code=400,
            detail="현재 Python 환경에 ultralytics가 설치되어 있지 않습니다. .\\setup.ps1 실행 후 .venv로 기동하세요.",
        ) from exc

    frame = _resolve_sample_or_b64(req.image_b64, req.sample_path)
    model = YOLO(str(best_pt))
    judge = Vision1Judge.from_config(model, _load_config()["v1"], req.conf_thresh)
    res, ng, dbg = judge.judge(frame)
    dets = dbg.get("dets", [])
    overlay_png = render_v1_overlay(frame, dets, res, ng, dbg)
    return {
        "res": res,
        "ng": ng,
        "ng_label": NG_LABELS.get(ng, str(ng)),
        "plc_words": {"M121": 1 if res == 1 else 0},
        "dbg": {k: v for k, v in dbg.items() if k != "slots"},
        "overlay_b64": "data:image/png;base64," + base64.b64encode(overlay_png).decode("ascii"),
    }


@app.get("/api/samples")
def api_samples() -> dict[str, list[str]]:
    res: dict[str, list[str]] = {"v1": []}
    for key in ("v1",):
        d = SAMPLES_DIR / key
        if d.is_dir():
            res[key] = sorted(
                f"{key}/{p.name}" for p in d.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS
            )
    return res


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
    for section in ("plc", "cameras", "v1", "logging"):
        if section not in cfg:
            raise HTTPException(status_code=400, detail=f"config.json에 필수 섹션 '{section}'이 없습니다.")
    problem = check_plc_config(cfg["plc"])
    if problem:
        raise HTTPException(status_code=400, detail=problem)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    CAMERAS.release_all()  # reopen with the new index/exposure on next use
    return {"saved": CONFIG_PATH.as_posix(), "config": cfg}


@app.get("/api/cameras")
def api_cameras() -> dict[str, Any]:
    _require_camera_free()
    CAMERAS.release_all()  # probing needs the devices free
    cam_cfg = _load_config()["cameras"]["v1"]
    info = enumerate_cameras(backend=backend_name(cam_cfg), previews=True)
    saved = str(cam_cfg.get("device_path") or "").lower()
    for p in info["opencv_indices"]:
        path = p["device_path"].lower()
        p["selected"] = path == saved if saved and path else p["index"] == int(cam_cfg["index"])
    return info


@app.get("/api/camera/connected")
def api_camera_connected() -> dict[str, Any]:
    """Which cameras Windows lists now and whether V1's is one of them. Opens none, so it is safe while V1 runs."""
    cam_cfg = _load_config()["cameras"]["v1"]
    saved = str(cam_cfg.get("device_path") or "").lower()
    if not saved or backend_name(cam_cfg) != "msmf":
        return {"known": False, "connected": None, "cameras": []}  # only a number is saved: cannot tell
    try:
        # A RealSense lists its depth sensor as a second camera.
        devices = [d for d in list_msmf_devices() if not d["name"].lower().endswith("depth")]
    except OSError as exc:
        return {"known": False, "connected": None, "cameras": [], "error": str(exc)}
    cameras = [{"name": d["name"], "selected": d["device_path"].lower() == saved} for d in devices]
    return {"known": True, "connected": any(c["selected"] for c in cameras), "cameras": cameras}


@app.post("/api/camera/select")
def api_camera_select(req: CameraSelectReq) -> dict[str, Any]:
    """Remember which physical camera V1 uses (by device path, so renumbering does not matter)."""
    _require_camera_free()
    cfg = _load_config()
    cfg["cameras"]["v1"].update(index=req.index, device_path=req.device_path)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    CAMERAS.release_all()  # reopen with the new camera on next use
    return {"camera": cfg["cameras"]["v1"]}


# ---------------- Live camera (preview + capture) ----------------

def _require_camera_free() -> None:
    if BRIDGE.is_running() and "--mock-cam" not in BRIDGE.command:
        raise HTTPException(status_code=409, detail="PLC 브리지가 실물 카메라를 사용 중입니다. 브리지를 먼저 중지하세요.")


def _live_cam(cam: str):
    if cam != "v1":
        raise HTTPException(status_code=400, detail="이 PC는 V1 전용입니다. cam은 'v1'이어야 합니다. (V2는 V2 PC의 pack-production-vision-v2)")
    _require_camera_free()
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
    """Grab one fresh still and return it as a JPEG data URL (for judge tests)."""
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


@app.post("/api/camera/{cam}/capture")
def api_camera_capture(cam: str, req: CameraCaptureReq) -> dict[str, Any]:
    """Grab one fresh still and save it straight into the V1 dataset split."""
    frame = _grab_still(cam)
    import cv2

    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 96])
    if not ok:
        raise HTTPException(status_code=500, detail="JPEG 인코딩 실패")
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
    fname = f"{cam}_{req.split}_{ts}.jpg"
    saved = save_uploaded_sample(DATASET_DIR, req.split, fname, buf.tobytes())
    return {"saved": saved, "filename": fname, "audit": audit_dataset(DATASET_DIR)}


@app.get("/api/camera/status")
def api_camera_status() -> dict[str, Any]:
    return CAMERAS.status()


@app.post("/api/camera/release")
def api_camera_release() -> dict[str, Any]:
    CAMERAS.release_all()
    return {"released": True}


LAST_START: dict[str, BridgeStartReq] = {}  # what [시작] was last pressed with, for the recover button
RESTART_LOCK = threading.Lock()


@app.post("/api/bridge/restart")
def api_bridge_restart() -> dict[str, Any]:
    """[V1 복구]: stop V1 and start it again the same way. Also used by the R1 console's button."""
    req = LAST_START.get("req")
    if req is None:
        raise HTTPException(status_code=409, detail="V1을 아직 한 번도 시작하지 않았습니다. V1 화면에서 [시작]을 누르세요.")
    if not RESTART_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="이미 복구하는 중입니다.")
    try:
        if not req.mock_cam:
            try:
                resolve_index(_load_config()["cameras"]["v1"])  # no camera: a restart would only leave V1 off
            except RuntimeError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        BRIDGE.stop()
        return api_bridge_start(req)
    finally:
        RESTART_LOCK.release()


@app.post("/api/bridge/start")
def api_bridge_start(req: BridgeStartReq) -> dict[str, Any]:
    if req.mock_cam and not req.mock_plc:
        raise HTTPException(
            status_code=400,
            detail="샘플 사진의 판정은 실제 PLC로 보낼 수 없습니다. [샘플 사진]을 끄고 다시 시작하세요.",
        )
    problem = check_plc_config(_load_config()["plc"])
    if problem:
        raise HTTPException(status_code=400, detail=problem)
    if not req.mock_cam and not BRIDGE.is_running():
        try:
            resolve_index(_load_config()["cameras"]["v1"])  # say it here, not in a process that dies at once
        except RuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not req.mock_cam:
        CAMERAS.release_all()  # hand the USB devices over to the bridge process
    py_exe, _ = _active_python()
    cmd = [py_exe, "-u", "src/vision_plc_bridge.py", "--config", str(CONFIG_PATH), "--monitor"]
    if req.mock_cam:
        cmd.append("--mock-cam")
    if req.mock_plc:
        cmd.append("--mock-plc")
    if req.preview:
        cmd.append("--preview")
    # Hub address from this PC's environment, never from the repo. Practice runs must not report as real packs.
    hub_url = os.environ.get("PACK_HUB_URL", "").strip()
    if hub_url and not req.mock_cam and not req.mock_plc:
        cmd += ["--hub", hub_url]
    if not BRIDGE.is_running():
        PLC_STATE.clear()
    BRIDGE.start(cmd)
    LAST_START["req"] = req
    return {"started": True, "command": " ".join(cmd)}


@app.post("/api/bridge/stop")
def api_bridge_stop() -> dict[str, Any]:
    BRIDGE.stop()
    return {"stopped": True}


@app.post("/api/bridge/trigger")
def api_bridge_trigger() -> dict[str, Any]:
    BRIDGE.send_stdin("1\n")
    return {"triggered": "v1"}


@app.get("/api/bridge/status")
def api_bridge_status() -> dict[str, Any]:
    return {**BRIDGE.snapshot(), "plc": dict(PLC_STATE)}


@app.get("/api/bridge/history")
def api_bridge_history(limit: int = Query(30, ge=1, le=500)) -> dict[str, Any]:
    """Verdicts sent to the PLC, newest first."""
    if not PLC_HISTORY_PATH.is_file():
        return {"items": []}
    items = []
    with PLC_HISTORY_PATH.open(encoding="utf-8") as f:
        for line in deque(f, maxlen=limit):
            try:
                item = json.loads(line)
                path = verdict_photos.photo_path(item.get("time", ""))
            except (ValueError, AttributeError):
                continue
            item["photo"] = path is not None and path.is_file()
            items.append(item)
    return {"items": items[::-1]}


@app.get("/api/bridge/photo/{time}")
def api_bridge_photo(time: str) -> FileResponse:
    """Annotated photo of one verdict, by its history time."""
    path = verdict_photos.photo_path(time)
    if path is None or not path.is_file():
        raise HTTPException(status_code=404, detail="이 판정의 사진이 없습니다.")
    return FileResponse(path, media_type="image/jpeg")


@app.get("/api/logs/ng")
def api_logs_ng(limit: int = 50) -> dict[str, Any]:
    ng_dir = (ROOT_DIR / _load_config()["logging"]["ng_dir"]).resolve()
    if not ng_dir.is_dir():
        return {"items": []}
    imgs = sorted(ng_dir.rglob("*.jpg"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
    items: list[dict[str, Any]] = []
    for img_p in imgs:
        meta = {}
        jp = img_p.with_suffix(".json")
        if jp.is_file():
            try:
                meta = json.loads(jp.read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        rel = img_p.relative_to(ng_dir).as_posix()
        items.append({"relpath": rel, "meta": meta})
    return {"items": items}


@app.get("/api/logs/ng/image/{relpath:path}")
def api_logs_ng_image(relpath: str) -> FileResponse:
    ng_dir = (ROOT_DIR / _load_config()["logging"]["ng_dir"]).resolve()
    target = (ng_dir / relpath).resolve()
    if not target.is_relative_to(ng_dir) or not target.is_file():
        raise HTTPException(status_code=404, detail="NG evidence image not found")
    return FileResponse(target)
