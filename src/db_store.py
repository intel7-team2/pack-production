"""SQLite persistence & Bearer Token authentication for Track B voltage measurements."""

from __future__ import annotations

import csv
import hmac
import io
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any


def verify_bearer_token(auth_header: str | None, expected_token: str) -> bool:
    """Validate `Authorization: Bearer <token>` using constant-time comparison."""
    if not auth_header or not expected_token:
        return False
    parts = auth_header.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return False
    return hmac.compare_digest(parts[1].strip(), expected_token)


class VoltageDatabase:
    """Thread-safe SQLite store for 4S/6S pack voltage inspection records."""

    def __init__(self, db_path: Path | str, max_records: int = 10000):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.max_records = int(max_records)
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS measurements (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    device_id TEXT NOT NULL,
                    serial_no TEXT NOT NULL,
                    pack_type TEXT NOT NULL,
                    cells INTEGER NOT NULL,
                    voltage_mv INTEGER NOT NULL,
                    voltage_v REAL NOT NULL,
                    judge TEXT NOT NULL,
                    ng_code INTEGER NOT NULL,
                    ng_label TEXT NOT NULL,
                    retry_count INTEGER NOT NULL DEFAULT 0,
                    elapsed_ms INTEGER NOT NULL DEFAULT 0,
                    plc_d200 INTEGER NOT NULL DEFAULT 0,
                    plc_d201 INTEGER NOT NULL DEFAULT 0,
                    plc_d202 INTEGER NOT NULL DEFAULT 0,
                    plc_d203 INTEGER NOT NULL DEFAULT 1,
                    relay_x0 INTEGER NOT NULL DEFAULT 0,
                    relay_x1 INTEGER NOT NULL DEFAULT 0,
                    source TEXT NOT NULL DEFAULT 'ESP32_LAN',
                    db_ok INTEGER NOT NULL DEFAULT 1
                )
                """
            )
            conn.commit()

    def insert_measurement(self, record: dict[str, Any]) -> dict[str, Any]:
        """Insert a measurement record and enforce max_records retention."""
        now_iso = record.get("created_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        cells = int(record["cells"])
        pack_type = str(record.get("pack_type") or f"{cells}S")
        voltage_mv = int(record["voltage_mv"])
        voltage_v = round(float(record.get("voltage_v", voltage_mv / 1000.0)), 3)
        judge = str(record["judge"])
        ng_code = int(record.get("ng_code", 0 if judge == "GOOD" else 1))
        ng_label = str(record.get("ng_label") or ("GOOD" if judge == "GOOD" else "NG"))
        plc_d200 = int(record.get("plc_d200", cells))
        plc_d201 = int(record.get("plc_d201", 1 if judge == "GOOD" else 2))
        plc_d202 = int(record.get("plc_d202", voltage_mv))
        plc_d203 = int(record.get("plc_d203", 1))
        relay_x0 = int(bool(record.get("relay_x0", judge == "GOOD")))
        relay_x1 = int(bool(record.get("relay_x1", judge != "GOOD")))

        row_tuple = (
            now_iso,
            str(record.get("device_id", "VOLT-TRB-01")),
            str(record.get("serial_no", "")),
            pack_type,
            cells,
            voltage_mv,
            voltage_v,
            judge,
            ng_code,
            ng_label,
            int(record.get("retry_count", 0)),
            int(record.get("elapsed_ms", 0)),
            plc_d200,
            plc_d201,
            plc_d202,
            plc_d203,
            relay_x0,
            relay_x1,
            str(record.get("source", "ESP32_LAN")),
            int(bool(record.get("db_ok", True))),
        )

        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO measurements (
                    created_at, device_id, serial_no, pack_type, cells,
                    voltage_mv, voltage_v, judge, ng_code, ng_label,
                    retry_count, elapsed_ms, plc_d200, plc_d201, plc_d202,
                    plc_d203, relay_x0, relay_x1, source, db_ok
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                row_tuple,
            )
            new_id = int(cur.lastrowid)
            if self.max_records > 0:
                conn.execute(
                    """
                    DELETE FROM measurements
                    WHERE id NOT IN (
                        SELECT id FROM measurements ORDER BY id DESC LIMIT ?
                    )
                    """,
                    (self.max_records,),
                )
            conn.commit()
            row = conn.execute("SELECT * FROM measurements WHERE id = ?", (new_id,)).fetchone()
            return dict(row) if row is not None else {"id": new_id}

    def list_measurements(
        self,
        limit: int = 100,
        pack_type: str | None = None,
        judge: str | None = None,
    ) -> list[dict[str, Any]]:
        """Query recent measurement records with optional pack_type and judge filters."""
        clauses: list[str] = []
        params: list[Any] = []
        if pack_type and pack_type.upper() in ("4S", "6S"):
            clauses.append("pack_type = ?")
            params.append(pack_type.upper())
        if judge and judge.upper() in ("GOOD", "NG"):
            clauses.append("judge = ?")
            params.append(judge.upper())

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM measurements {where} ORDER BY id DESC LIMIT ?"
        params.append(int(limit))
        with self._lock, self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def get_stats(self) -> dict[str, Any]:
        """Compute aggregate KPIs and return latest record."""
        with self._lock, self._connect() as conn:
            agg = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN judge = 'GOOD' THEN 1 ELSE 0 END) AS good_count,
                    SUM(CASE WHEN judge != 'GOOD' THEN 1 ELSE 0 END) AS ng_count,
                    SUM(CASE WHEN pack_type = '4S' THEN 1 ELSE 0 END) AS count_4s,
                    SUM(CASE WHEN pack_type = '6S' THEN 1 ELSE 0 END) AS count_6s
                FROM measurements
                """
            ).fetchone()
            latest = conn.execute("SELECT * FROM measurements ORDER BY id DESC LIMIT 1").fetchone()

        total = int(agg["total"] or 0)
        good_count = int(agg["good_count"] or 0)
        ng_count = int(agg["ng_count"] or 0)
        return {
            "total": total,
            "good_count": good_count,
            "ng_count": ng_count,
            "pass_rate_pct": round((good_count / total) * 100.0, 2) if total > 0 else 0.0,
            "count_4s": int(agg["count_4s"] or 0),
            "count_6s": int(agg["count_6s"] or 0),
            "latest": dict(latest) if latest is not None else None,
        }

    def export_csv(self) -> str:
        """Export all measurement records as UTF-8 CSV string."""
        rows = self.list_measurements(limit=self.max_records)
        out = io.StringIO()
        fieldnames = [
            "id", "created_at", "device_id", "serial_no", "pack_type", "cells",
            "voltage_mv", "voltage_v", "judge", "ng_code", "ng_label",
            "retry_count", "elapsed_ms", "plc_d200", "plc_d201", "plc_d202",
            "plc_d203", "relay_x0", "relay_x1", "source", "db_ok",
        ]
        writer = csv.DictWriter(out, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in fieldnames})
        return out.getvalue()

    def clear_all(self) -> int:
        """Delete all measurement records and return deleted row count."""
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM measurements")
            conn.commit()
            return int(cur.rowcount)
