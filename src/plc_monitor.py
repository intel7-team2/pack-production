"""What the bridge wrote to the PLC and what the PLC holds now, for the station's 05 tab.

Only the bridge talks to the PLC (one MC port accepts one client), so the station cannot read the
registers itself. The bridge wraps its connection in TrackedPLC and prints "@MON {json}" lines,
which the station picks out of stdout. Monitoring must never change the handshake: a watch address
the PLC refuses is shown as an error and the loop goes on.
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime
from typing import Any

MON_PREFIX = "@MON "
BIT_DEVICE = re.compile(r"^M\d{1,5}$")
WATCH_DEVICE = re.compile(r"^([MD]\d{1,5}|[XYB][0-9A-F]{1,4})$")
WRITE_LABELS = {"v1_done": "완료", "v1_pass": "판정", "heartbeat": "하트비트"}
OPTIONAL_LABELS = {"v1_retry": "재작업 NG"}  # older configs do not have it


def check_plc_config(plc: dict[str, Any]) -> str | None:
    """Return a Korean error message if the PLC section could write somewhere it should not."""
    devs, watch = plc.get("devices") or {}, plc.get("watch") or []
    try:
        if not 1 <= int(plc.get("port")) <= 65535:
            return "PLC 포트는 1~65535여야 합니다."
    except (TypeError, ValueError):
        return "PLC 포트가 숫자가 아닙니다."
    names = {"v1_trig": "트리거", **WRITE_LABELS, **{k: v for k, v in OPTIONAL_LABELS.items() if devs.get(k)}}
    for key, label in names.items():
        if not BIT_DEVICE.match(str(devs.get(key, ""))):
            return f"{label} 번지는 M460처럼 M 번지여야 합니다: '{devs.get(key, '')}'"
    used = [devs[k] for k in names]
    if len(set(used)) != len(used):
        return "트리거·판정·완료·하트비트 번지는 서로 달라야 합니다."
    for w in watch:
        dev = str(w.get("device", ""))
        if not WATCH_DEVICE.match(dev):
            return f"감시 번지를 알 수 없습니다: '{dev}' (예: D216, M101, X102, B141)"
        if dev in used:
            return f"{dev}는 감시(읽기 전용) 번지라서 신호 번지로 쓸 수 없습니다. 둘 중 하나를 바꾸세요."
    return None


class TrackedPLC:
    """PLC connection that remembers the last value written to and read from each device."""

    def __init__(self, plc: Any):
        self.plc = plc
        self.sent: dict[str, int] = {}
        self.seen: dict[str, dict[str, Any]] = {}

    def batchwrite_bitunits(self, headdevice: str, values: list[int]) -> None:
        self.plc.batchwrite_bitunits(headdevice=headdevice, values=values)
        self.sent[headdevice] = int(values[0])

    def batchwrite_wordunits(self, headdevice: str, values: list[int]) -> None:
        self.plc.batchwrite_wordunits(headdevice=headdevice, values=values)
        self.sent[headdevice] = int(values[0])

    def batchread_bitunits(self, headdevice: str, readsize: int = 1) -> list[int]:
        values = self.plc.batchread_bitunits(headdevice=headdevice, readsize=readsize)
        self._saw(headdevice, values[0])
        return values

    def _saw(self, device: str, value: int) -> None:
        # compared at read time, so a later write does not make an old reading look wrong
        ok = int(value) == self.sent[device] if device in self.sent else None
        self.seen[device] = {"value": int(value), "ok": ok}

    def read(self, device: str) -> int | None:
        """Read one device for display. A refused address is recorded; a dead link still raises."""
        try:
            if device[0] == "D":
                value = self.plc.batchread_wordunits(headdevice=device, readsize=1)[0]
                self._saw(device, value)
                return int(value)
            return int(self.batchread_bitunits(device)[0])
        except OSError:
            raise
        except Exception as exc:  # noqa: BLE001 - e.g. MCProtocolError: address outside the PLC's range
            self.seen[device] = {"value": None, "ok": None, "error": f"{type(exc).__name__}: {exc}"}
            return None

    def close(self) -> None:
        self.plc.close()


class Monitor:
    """Prints the connection state about twice a second and one line per verdict sent."""

    def __init__(self, enabled: bool, plc_cfg: dict[str, Any], mock_plc: bool, mock_cam: bool):
        self.enabled = enabled
        devs = plc_cfg["devices"]
        self.devices = [devs[k] for k in ("v1_trig", *WRITE_LABELS, *OPTIONAL_LABELS) if devs.get(k)]
        self.rotation = self.devices[1:] + [w["device"] for w in plc_cfg.get("watch") or []]
        self.info = {"mock_plc": mock_plc, "mock_cam": mock_cam, "ip": plc_cfg["ip"], "port": plc_cfg["port"]}
        self.i = 0
        self.last = 0.0

    def _emit(self, kind: str, body: dict[str, Any]) -> None:
        if not self.enabled:
            return
        try:
            print(MON_PREFIX + json.dumps({"kind": kind, **body}, ensure_ascii=False), flush=True)
        except Exception:  # noqa: BLE001 - the display must not stop the line
            pass

    def state(self, link: str, plc: TrackedPLC | None = None, error: str = "") -> None:
        self.last = time.monotonic()
        self._emit("state", {**self.info, "link": link, "error": error,
                             "sent": plc.sent if plc else {}, "seen": plc.seen if plc else {}})

    def poll(self, plc: TrackedPLC) -> None:
        """One extra read per loop turn (round robin), so the trigger is never kept waiting."""
        if not self.enabled:
            return
        if self.rotation:
            plc.read(self.rotation[self.i % len(self.rotation)])
            self.i += 1
        if time.monotonic() - self.last >= 0.5:
            self.state("connected", plc)

    def verdict(self, plc: TrackedPLC, devs: dict[str, str], res: int, ng: int, label: str, ms: float,
                dbg: dict[str, Any]) -> str | None:
        """Read the judgement and done bits back right after writing them. Returns the history time."""
        if not self.enabled:
            return None
        when = datetime.now().isoformat(timespec="milliseconds")
        checks = [{"device": devs[k], "sent": plc.sent.get(devs[k]), "read": plc.read(devs[k])}
                  for k in ("v1_pass", "v1_retry", "v1_done") if devs.get(k)]
        self._emit("verdict", {
            "time": when, "mock_plc": self.info["mock_plc"],
            "mock_cam": self.info["mock_cam"], "res": int(res), "ng": int(ng), "label": label,
            "ms": round(ms), "checks": checks, "ok": all(c["sent"] == c["read"] for c in checks),
            "min_conf": dbg.get("min_conf"), "reason": dbg.get("reason"),
        })
        self.state("connected", plc)
        return when
