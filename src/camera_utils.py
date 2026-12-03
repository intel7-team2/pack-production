"""DirectShow USB camera configuration and Windows device enumeration helpers."""

from __future__ import annotations

import json
import subprocess
from typing import Any

try:
    import cv2
except ImportError:  # pragma: no cover - optional before setup.ps1
    cv2 = None  # type: ignore[assignment]


def open_camera(cam_cfg: dict[str, Any]) -> Any:
    """Open a DirectShow camera with locked MJPG, resolution, FPS, exposure, AWB, and focus."""
    if cv2 is None:
        raise RuntimeError("OpenCV(cv2)가 설치되지 않았습니다. 먼저 setup.ps1을 실행하세요.")
    idx = int(cam_cfg["index"])
    cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
    if not cap.isOpened():
        raise RuntimeError(
            f"카메라(index={idx}, device_path={cam_cfg.get('device_path', '')})를 열 수 없습니다."
        )
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*str(cam_cfg.get("fourcc", "MJPG"))))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, int(cam_cfg.get("width", 640)))
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, int(cam_cfg.get("height", 480)))
    cap.set(cv2.CAP_PROP_FPS, int(cam_cfg.get("fps", 30)))
    cap.set(cv2.CAP_PROP_AUTOFOCUS, 0)
    cap.set(cv2.CAP_PROP_AUTO_WB, 0)
    cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, float(cam_cfg.get("auto_exposure", 0.25)))
    cap.set(cv2.CAP_PROP_EXPOSURE, float(cam_cfg.get("exposure", -6)))
    return cap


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


def enumerate_cameras(max_probe: int = 6) -> dict[str, Any]:
    """Return Windows PnP cameras and OpenCV DirectShow index probe results."""
    pnp = list_windows_pnp_cameras()
    probes: list[dict[str, Any]] = []
    if cv2 is not None:
        for idx in range(max_probe):
            cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
            if cap.isOpened():
                w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                fps = round(float(cap.get(cv2.CAP_PROP_FPS)), 1)
                probes.append({"index": idx, "width": w, "height": h, "fps": fps, "backend": "CAP_DSHOW"})
                cap.release()
    return {
        "cv2_available": cv2 is not None,
        "pnp_devices": pnp,
        "opencv_indices": probes,
    }
