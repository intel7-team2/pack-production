"""USB camera configuration and Windows device enumeration helpers.

Cameras open through Windows Media Foundation ("msmf", the same stack as the Windows
Camera app) by default. Virtual DirectShow-only cameras such as OBS Virtual Camera do
not appear there, so camera numbers only count real devices. Set a camera's
"backend" to "dshow" in config.json to go back to DirectShow.
"""

from __future__ import annotations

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


DEFAULT_BACKEND = "msmf"


def backend_name(cam_cfg: dict[str, Any] | None = None) -> str:
    name = str((cam_cfg or {}).get("backend", DEFAULT_BACKEND)).lower()
    return name if name in ("msmf", "dshow") else DEFAULT_BACKEND


def _backend_id(name: str) -> int:
    return cv2.CAP_DSHOW if name == "dshow" else cv2.CAP_MSMF


def open_camera(cam_cfg: dict[str, Any]) -> Any:
    """Open a camera with locked resolution, FPS, exposure, AWB, and focus."""
    import time

    if cv2 is None:
        raise RuntimeError("OpenCV(cv2)가 설치되지 않았습니다. 먼저 setup.ps1을 실행하세요.")
    idx = int(cam_cfg["index"])
    backend = backend_name(cam_cfg)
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
    for _ in range(3):
        ok, frame = cap.read()
        if ok and frame is not None:
            return cap
        time.sleep(0.05)
    cap.release()
    raise RuntimeError(
        f"카메라(index={idx}, backend={backend})에서 프레임을 읽을 수 없습니다. "
        "Depth 모듈이거나 다른 프로그램이 사용 중일 수 있습니다. 02탭 [연결된 카메라 찾기]로 번호를 다시 확인하세요."
    )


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
    fails = 0
    while time.monotonic() < deadline:
        ok, frame = cap.read()
        if not ok or frame is None:
            fails += 1
            if fails > 50:
                raise RuntimeError("CAMERA_WARMUP_FAILED")
            time.sleep(0.02)
            continue
        fails = 0
        if settle.update(frame, time.monotonic()):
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


def enumerate_cameras(max_probe: int = 6, backend: str = DEFAULT_BACKEND) -> dict[str, Any]:
    """Return Windows PnP cameras and OpenCV index probe results for one backend."""
    backend = backend_name({"backend": backend})
    pnp = list_windows_pnp_cameras()
    probes: list[dict[str, Any]] = []
    if cv2 is not None:
        for idx in range(max_probe):
            cap = cv2.VideoCapture(idx, _backend_id(backend))
            if cap.isOpened():
                ok, frame = cap.read()  # a depth stream or a busy device opens but gives no frame
                w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                fps = round(float(cap.get(cv2.CAP_PROP_FPS)), 1)
                probes.append({
                    "index": idx, "width": w, "height": h, "fps": fps,
                    "backend": backend, "readable": bool(ok and frame is not None),
                })
            cap.release()
    return {
        "backend": backend,
        "cv2_available": cv2 is not None,
        "pnp_devices": pnp,
        "opencv_indices": probes,
    }
