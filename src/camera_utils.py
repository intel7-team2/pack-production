"""USB camera configuration and Windows device enumeration helpers.

Cameras open through Windows Media Foundation ("msmf", the same stack as the Windows
Camera app) by default. Virtual DirectShow-only cameras such as OBS Virtual Camera do
not appear there, so camera numbers only count real devices. Set a camera's
"backend" to "dshow" in config.json to go back to DirectShow.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
from typing import Any

# Without this, MSMF opens can take several seconds while OpenCV sets up GPU transforms.
os.environ.setdefault("OPENCV_VIDEOIO_MSMF_ENABLE_HW_TRANSFORMS", "0")

try:
    import cv2
except ImportError:  # pragma: no cover - optional before setup.ps1
    cv2 = None  # type: ignore[assignment]


from src.msmf_devices import list_msmf_devices

DEFAULT_BACKEND = "msmf"


def backend_name(cam_cfg: dict[str, Any] | None = None) -> str:
    name = str((cam_cfg or {}).get("backend", DEFAULT_BACKEND)).lower()
    return name if name in ("msmf", "dshow") else DEFAULT_BACKEND


def _backend_id(name: str) -> int:
    return cv2.CAP_DSHOW if name == "dshow" else cv2.CAP_MSMF


def resolve_index(cam_cfg: dict[str, Any]) -> int:
    """Return the OpenCV index to open right now.

    With a saved device_path the index is looked up every time, because Windows may renumber
    cameras. A missing device is an error: falling back to the old index could silently judge
    the picture of the other camera. Without a path (or under DirectShow) "index" is used as is.
    """
    path = str(cam_cfg.get("device_path") or "").lower()
    if not path or backend_name(cam_cfg) != "msmf":
        return int(cam_cfg["index"])
    for dev in list_msmf_devices():
        if dev["device_path"].lower() == path:
            return int(dev["index"])
    raise RuntimeError(
        "선택해 둔 카메라가 연결되어 있지 않습니다. USB를 확인하세요. "
        "다른 USB 포트로 옮겼다면 [카메라 선택]에서 다시 골라야 합니다."
    )


def open_camera(cam_cfg: dict[str, Any]) -> Any:
    """Open a camera with locked resolution, FPS, exposure, AWB, and focus."""
    if cv2 is None:
        raise RuntimeError("OpenCV(cv2)가 설치되지 않았습니다. 먼저 setup.ps1을 실행하세요.")
    backend = backend_name(cam_cfg)
    idx = resolve_index(cam_cfg)
    cap = cv2.VideoCapture(idx, _backend_id(backend))
    if not cap.isOpened():
        raise RuntimeError(
            f"카메라(index={idx}, backend={backend})를 열 수 없습니다. "
            "윈도우 카메라 앱 등 다른 프로그램이 쓰고 있지 않은지 확인하세요."
        )
    if backend == "dshow":
        # MSMF picks the compressed format itself; forcing a FOURCC there can break the stream.
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*str(cam_cfg.get("fourcc", "MJPG"))))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, int(cam_cfg.get("width", 640)))
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, int(cam_cfg.get("height", 480)))
    cap.set(cv2.CAP_PROP_FPS, int(cam_cfg.get("fps", 30)))
    cap.set(cv2.CAP_PROP_AUTOFOCUS, 0)
    cap.set(cv2.CAP_PROP_AUTO_WB, 0)
    cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, float(cam_cfg.get("auto_exposure", 0.25)))
    cap.set(cv2.CAP_PROP_EXPOSURE, float(cam_cfg.get("exposure", -6)))
    return cap


class ColorSettle:
    """Tell when a freshly opened camera's auto white balance / exposure has stopped drifting.

    The V1 camera starts with a strong blue cast (mean B-R about +17), holds it unchanged for
    about a second, then drifts until about 6-7 s (B-R about -5, like the training photos).
    CAP_PROP_AUTO_WB=0 is ignored under Media Foundation. A still taken earlier is tinted and
    darker than the training photos, which makes the model misjudge cells. min_s skips the
    frozen first second so it is not mistaken for "settled".
    """

    def __init__(self, min_s: float = 2.5, max_s: float = 8.0, window_s: float = 0.6, tol: float = 1.0):
        self.min_s, self.max_s, self.window_s, self.tol = min_s, max_s, window_s, tol
        self.start: float | None = None
        self.hist: list[tuple[float, Any]] = []
        self.settled = False

    def update(self, frame: Any, now: float) -> bool:
        if self.settled:
            return True
        if self.start is None:
            self.start = now
        mean = frame[::8, ::8].reshape(-1, frame.shape[-1]).mean(axis=0)
        self.hist.append((now, mean))
        self.hist = [(t, m) for t, m in self.hist if now - t <= self.window_s]
        age = now - self.start
        if age >= self.max_s:
            self.settled = True
        elif age >= self.min_s and now - self.hist[0][0] >= self.window_s * 0.8:
            ms = [m for _, m in self.hist]
            spread = max(float(max(c) - min(c)) for c in zip(*ms))
            self.settled = spread <= self.tol
        return self.settled


def warm_up(cap: Any, max_s: float = 8.0) -> None:
    """Read frames until colours settle, so the first triggered still matches later ones."""
    import time

    settle = ColorSettle(max_s=max_s)
    deadline = time.monotonic() + max_s + 2.0
    while time.monotonic() < deadline:
        ok, frame = cap.read()
        if ok and frame is not None and settle.update(frame, time.monotonic()):
            return


def list_windows_pnp_cameras() -> list[dict[str, str]]:
    """Query connected Windows Camera/Image PnP devices via PowerShell."""
    ps_cmd = (
        "Get-PnpDevice -Class Camera,Image -Status OK -ErrorAction SilentlyContinue | "
        "Select-Object FriendlyName,InstanceId,Status | ConvertTo-Json -Compress"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=6,
            encoding="utf-8",
            errors="replace",
        )
        raw = proc.stdout.strip()
        if not raw:
            return []
        data = json.loads(raw)
        if isinstance(data, dict):
            data = [data]
        return [
            {
                "friendly_name": str(d.get("FriendlyName", "")),
                "instance_id": str(d.get("InstanceId", "")),
                "dshow_hint": "\\\\?\\" + str(d.get("InstanceId", "")).replace("\\", "#").lower(),
                "status": str(d.get("Status", "")),
            }
            for d in data
        ]
    except Exception:
        return []


def _thumbnail(cap: Any, first: Any, frames: int = 20, width: int = 480) -> str:
    """JPEG data URL of what the camera sees (a few frames in, so auto exposure has started)."""
    frame = first
    for _ in range(frames):
        ok, nxt = cap.read()
        if ok and nxt is not None:
            frame = nxt
    h, w = frame.shape[:2]
    ok, buf = cv2.imencode(".jpg", cv2.resize(frame, (width, max(1, h * width // w))))
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii") if ok else ""


def enumerate_cameras(
    max_probe: int = 6, backend: str = DEFAULT_BACKEND, previews: bool = False
) -> dict[str, Any]:
    """Return Windows PnP cameras and OpenCV index probe results for one backend."""
    backend = backend_name({"backend": backend})
    pnp = list_windows_pnp_cameras()
    probes: list[dict[str, Any]] = []
    if cv2 is not None:
        devices = {d["index"]: d for d in list_msmf_devices()} if backend == "msmf" else {}
        for idx in sorted(devices) if devices else range(max_probe):
            dev = devices.get(idx, {})
            info = {"index": idx, "name": dev.get("name", ""), "device_path": dev.get("device_path", "")}
            cap = cv2.VideoCapture(idx, _backend_id(backend))
            if cap.isOpened():
                ok, frame = cap.read()  # a depth stream or a busy device opens but gives no frame
                w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                fps = round(float(cap.get(cv2.CAP_PROP_FPS)), 1)
                readable = bool(ok and frame is not None)
                probes.append({
                    **info, "width": w, "height": h, "fps": fps,
                    "backend": backend, "readable": readable,
                    **({"preview": _thumbnail(cap, frame)} if previews and readable else {}),
                })
            elif dev:  # Windows lists it, but another program may hold it
                probes.append({**info, "width": 0, "height": 0, "fps": 0.0, "backend": backend, "readable": False})
            cap.release()
    return {
        "backend": backend,
        "cv2_available": cv2 is not None,
        "pnp_devices": pnp,
        "opencv_indices": probes,
    }
