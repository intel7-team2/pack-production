"""Station side of the hub: send what this station did to the pack line hub (bridge/stations.py).

One file, standard library only: copy it to a vision or voltage PC as it is.

    from hub_client import HubClient                   # or: from bridge.hub_client import HubClient
    hub = HubClient("http://<hub PC>:8771", "V1", "logs/v1_events.jsonl").start()
    hub.report("pack.inspected", {"result": "NG", "ng_code": 102, "confidence": 0.91,
                                  "evidence": "logs/ng_evidence/2026-12-15/123.jpg"})
    ...
    hub.stop()

How it works
  - report() appends one line to the spool file (JSONL) and returns. Never blocks and never raises,
    not for the network and not for the disk: the robot or camera loop does not wait for the hub.
    The station must work the same with the hub off, unplugged or never started (bridge/README.md
    "라인 독립 원칙"): a lost report is a gap in the records, never a stopped station.
  - A thread sends new spool lines in batches and remembers how far it got in "<spool>.hub-offset".
    Hub down, PC restarted: it carries on from there. The hub drops a report_id it already has.
  - A program that already writes battery-db event lines (ROBOT/r1.py logs/r1_events.jsonl) does not need
    report(): give its file as the spool and the client follows it. event_id becomes report_id.
  - First start with no offset file: lines already in the spool are old runs, so it starts at the end
    (from_start=True to send them too).
  - Heartbeat every heartbeat_s, so the hub shows the station online even when it has nothing to say.
  - Token: $env:PACK_HUB_TOKEN when the hub is opened to the LAN.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("hub_client")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class HubClient:
    def __init__(self, url: str, station: str, spool: str | Path, token: str | None = None,
                 interval_s: float = 1.0, heartbeat_s: float = 5.0, batch: int = 200, timeout_s: float = 3.0,
                 from_start: bool = False, info: dict | None = None):
        self.url = url.rstrip("/")
        self.station = station
        self.spool = Path(spool)
        self.offset_file = self.spool.with_name(self.spool.name + ".hub-offset")
        self.token = token if token is not None else os.environ.get("PACK_HUB_TOKEN", "")
        self.interval_s, self.heartbeat_s, self.batch, self.timeout_s = interval_s, heartbeat_s, batch, timeout_s
        self.info = dict(info or {})
        self.stats = {"sent": 0, "duplicates": 0, "rejected": 0, "bad_lines": 0, "errors": 0, "spool_errors": 0}
        self.last_error: str | None = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        try:
            self.spool.parent.mkdir(parents=True, exist_ok=True)
            if not self.offset_file.exists():
                start = 0 if from_start or not self.spool.exists() else self.spool.stat().st_size
                self._save_offset(start)
        except OSError as e:  # the thread retries; the station carries on either way
            self.last_error = f"spool {self.spool}: {e}"
            log.warning("hub client: %s", self.last_error)

    # ---- station program side -------------------------------------------------
    def report(self, event_type: str, payload: dict | None = None, entity_id: str | None = None,
               occurred_at: str | None = None) -> str:
        """Append one report to the spool and return its id. The thread sends it.

        Never raises: a full disk, a locked file or a payload json cannot encode loses this report
        (counted in stats["spool_errors"]) and the station carries on."""
        rid = str(uuid.uuid4())
        try:
            line = {"report_id": rid, "event_type": event_type, "entity_id": entity_id,
                    "payload": payload or {}, "occurred_at": occurred_at or now_iso()}
            text = json.dumps(line, ensure_ascii=False, default=str) + "\n"
            with self._lock, self.spool.open("a", encoding="utf-8") as f:
                f.write(text)
        except Exception as e:  # noqa: BLE001 - the station loop must never see a hub error
            self.stats["spool_errors"] += 1
            self.last_error = f"spool {self.spool}: {type(e).__name__}: {e}"
            log.warning("hub client: report %s lost: %s", event_type, self.last_error)
        return rid

    def start(self) -> "HubClient":
        if self._thread and self._thread.is_alive():
            return self
        self._thread = threading.Thread(target=self._run, name=f"hub-client-{self.station}", daemon=True)
        self._thread.start()
        return self

    def stop(self, flush_s: float = 2.0) -> None:
        """Try to send what is left for up to flush_s, then stop. Unsent lines go next time.
        Never raises; with the hub down it returns after about flush_s."""
        end = time.monotonic() + flush_s
        while time.monotonic() < end and self.pending_bytes() > 0 and self.last_error is None:
            time.sleep(0.1)
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=self.timeout_s + 1)

    def pending_bytes(self) -> int:
        try:
            size = self.spool.stat().st_size if self.spool.exists() else 0
        except OSError:
            return 0
        return max(0, size - self._offset())

    # ---- sending --------------------------------------------------------------
    def _offset(self) -> int:
        try:
            return int(self.offset_file.read_text().strip() or 0)
        except (OSError, ValueError):
            return 0

    def _save_offset(self, n: int) -> None:
        tmp = self.offset_file.with_name(self.offset_file.name + ".tmp")
        tmp.write_text(str(n))
        os.replace(tmp, self.offset_file)

    def _post(self, path: str, body: dict) -> tuple[int, dict]:
        req = urllib.request.Request(self.url + path, data=json.dumps(body, ensure_ascii=False).encode(),
                                     method="POST", headers={"Content-Type": "application/json",
                                                             "User-Agent": f"hub-client/{self.station}",
                                                             **({"Authorization": f"Bearer {self.token}"}
                                                                if self.token else {})})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            with e:
                try:
                    return e.code, json.loads(e.read() or b"{}")
                except ValueError:
                    return e.code, {}

    def _read_batch(self, offset: int) -> tuple[list[dict], int]:
        if not self.spool.exists() or self.spool.stat().st_size <= offset:
            if self.spool.exists() and self.spool.stat().st_size < offset:  # spool replaced or truncated
                self._save_offset(0)
            return [], offset
        reports, end = [], offset
        with self.spool.open("rb") as f:
            f.seek(offset)
            for raw in f:
                if not raw.endswith(b"\n"):
                    break  # a line still being written
                end += len(raw)
                text = raw.decode("utf-8", "replace").strip()
                if not text:
                    continue
                try:
                    line = json.loads(text)
                    rid = line.get("report_id") or line.get("event_id") or str(
                        uuid.uuid5(uuid.NAMESPACE_URL, f"{self.spool.resolve()}#{end}"))
                    reports.append({"report_id": rid, "event_type": line["event_type"],
                                    "entity_id": line.get("entity_id"), "payload": line.get("payload") or {},
                                    "occurred_at": line.get("occurred_at") or now_iso()})
                except (ValueError, KeyError, AttributeError):
                    self.stats["bad_lines"] += 1
                if len(reports) >= self.batch:
                    break
        return reports, end

    def send_once(self) -> bool:
        """One batch. True when something was acknowledged."""
        offset = self._offset()
        reports, end = self._read_batch(offset)
        if not reports:
            if end != offset:
                self._save_offset(end)  # only blank or bad lines
            return False
        status, body = self._post("/station/reports", {"station": self.station, "sent_at": now_iso(),
                                                       "reports": reports})
        if status != 200:
            self.last_error = f"hub -> {status} {body}"
            self.stats["errors"] += 1
            return False
        self._save_offset(end)
        self.last_error = None
        self.stats["sent"] += body.get("accepted", 0)
        self.stats["duplicates"] += body.get("duplicates", 0)
        for r in body.get("rejected", []):
            self.stats["rejected"] += 1
            log.warning("hub refused report %s: %s", r.get("report_id"), r.get("error"))
        return True

    def _run(self) -> None:
        last_hb = 0.0
        while not self._stop.is_set():
            try:
                if time.monotonic() - last_hb >= self.heartbeat_s:
                    last_hb = time.monotonic()
                    self._post("/station/heartbeat", {"station": self.station,
                                                      "info": {**self.info, "pending_bytes": self.pending_bytes(),
                                                               **{k: v for k, v in self.stats.items() if v}}})
                while self.send_once() and not self._stop.is_set():
                    pass
            except (OSError, ValueError) as e:  # hub down, network down: try again next round
                self.last_error = f"{type(e).__name__}: {e}"
                self.stats["errors"] += 1
            except Exception:
                log.exception("hub client")
            self._stop.wait(self.interval_s)
