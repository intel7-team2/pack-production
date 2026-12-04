"""FastAPI backend for Track B Voltage Measurement Station (ESP32 + W5500 + INA226)."""

from __future__ import annotations

import importlib.util
import platform
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.arduino_serial_client import (
    ArduinoBridgeService,
    ArduinoSerialClient,
    list_serial_ports,
)
from src.config import (
    DEFAULT_CONFIG_PATH,
    DEFAULT_FIRMWARE_CONFIG_H,
    load_config,
    parse_head_d_addr,
    render_firmware_config_h,
    save_config,
    write_firmware_config_h,
)
from src.db_store import VoltageDatabase, verify_bearer_token
from src.esp32_client import Esp32LanClient, TrackBSimulator
from src.judge import judge_voltage, normalize_cells
from src.mc3e_protocol import MockPlcTcpServer, RawMc3eTcpClient

STATIC_DIR = Path(__file__).resolve().parent / "static"


class VoltageIngestPayload(BaseModel):
    """Payload posted by ESP32+W5500 (or test clients) to POST /api/v1/voltage."""

    device_id: str = "VOLT-TRB-01"
    serial_no: str = ""
    pack_type: str = "4S"
    cells: int | None = None
    voltage_mv: int | None = None
    voltage_v: float
    judge: str | None = None
    ng_code: int | None = None
    ng_label: str | None = None
    retry_count: int = 0
    elapsed_ms: int = 0
    plc_d200: int | None = None
    plc_d201: int | None = None
    plc_d202: int | None = None
    plc_d203: int = 1
    source: str = "ESP32_LAN"


class SimulatePayload(BaseModel):
    """Request body for running 1 simulated Track B inspection cycle."""

    cells: int = Field(default=4)
    voltage_v: float = Field(default=16.00)
    serial_no: str = ""
    sensor_ok: bool = True
    force_db_fail: bool = False
    recontact_recover_v: float | None = None
    send_plc_tcp: bool = True


class Esp32MeasurePayload(BaseModel):
    """Request body for triggering a real ESP32+W5500 measurement over LAN."""

    cells: int = Field(default=4)
    serial_no: str = ""


class ArduinoPingPayload(BaseModel):
    """Request body for pinging an Arduino Uno/Nano over USB serial."""

    port: str | None = None
    baudrate: int | None = None


class ArduinoMeasurePayload(BaseModel):
    """Request body for measuring via Arduino Uno/Nano USB serial + PC dispatch."""

    port: str | None = None
    baudrate: int | None = None
    cells: int = Field(default=4)
    serial_no: str = ""
    send_plc_tcp: bool = True
    post_external_db: bool = False


class MockPlcStartPayload(BaseModel):
    """Request body for starting in-process MC 3E Binary Mock PLC TCP server."""

    host: str = "127.0.0.1"
    port: int | None = None


class PlcTestWritePayload(BaseModel):
    """Request body for writing D200~D203 test words via MC 3E Binary."""

    cells: int = 4
    plc_judge: int = 1
    voltage_mv: int = 16000
    db_ok: int = 1
    use_mock_if_running: bool = True


def _pkg_version(mod_name: str) -> str | None:
    if importlib.util.find_spec(mod_name) is None:
        return None
    try:
        mod = importlib.import_module(mod_name)
        return str(getattr(mod, "__version__", "installed"))
    except Exception:
        return "installed"


def create_app(
    config_path: Path | str | None = None,
    db_path: Path | str | None = None,
    firmware_config_h: Path | str | None = None,
) -> FastAPI:
    """Create isolated FastAPI station instance (injectable paths for pytest)."""
    cfg_file = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
    fw_h_file = Path(firmware_config_h) if firmware_config_h else DEFAULT_FIRMWARE_CONFIG_H

    initial_cfg = load_config(cfg_file)
    resolved_db = (
        Path(db_path)
        if db_path
        else (ROOT_DIR / initial_cfg.get("station", {}).get("db_file", "logs/voltage_measurements.db"))
    )
    db_store = VoltageDatabase(
        resolved_db,
        max_records=int(initial_cfg.get("station", {}).get("max_records", 10000)),
    )

    state: dict[str, Any] = {
        "mock_plc": None,
        "last_sim": None,
    }

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        srv: MockPlcTcpServer | None = state.get("mock_plc")
        if srv is not None:
            srv.stop()
            state["mock_plc"] = None

    app = FastAPI(title="Battery Voltage Measurement Station (Track B)", version="1.0", lifespan=lifespan)

    def _get_cfg() -> dict[str, Any]:
        return load_config(cfg_file)

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-store"})

    @app.get("/api/overview")
    def api_overview() -> dict[str, Any]:
        cfg = _get_cfg()
        stats = db_store.get_stats()
        srv: MockPlcTcpServer | None = state["mock_plc"]
        head_d = parse_head_d_addr(cfg["plc"]["head_device"])
        expected_h = render_firmware_config_h(cfg)
        current_h = fw_h_file.read_text(encoding="utf-8") if fw_h_file.exists() else ""
        ard_ino = ROOT_DIR / "firmware" / "arduino_uno_nano_ina226" / "arduino_uno_nano_ina226.ino"
        ard_cfg = cfg.get("arduino", {})
        return {
            "track": "B",
            "title": "4S·6S 배터리 전압측정 스테이션 (ESP32 LAN · Arduino USB 겸용)",
            "environment": {
                "python": platform.python_version(),
                "os": f"{platform.system()} {platform.release()}",
                "fastapi": _pkg_version("fastapi"),
                "pymcprotocol": _pkg_version("pymcprotocol"),
                "requests": _pkg_version("requests"),
                "pyserial": _pkg_version("serial"),
            },
            "arduino": {
                "firmware_exists": ard_ino.exists(),
                "default_port": ard_cfg.get("port", "COM5"),
                "baudrate": int(ard_cfg.get("baudrate", 115200)),
                "detected_ports": [p["device"] for p in list_serial_ports()],
            },
            "config": cfg,
            "stats": stats,
            "firmware_synced": current_h == expected_h,
            "firmware_config_h": str(fw_h_file),
            "mock_plc": {
                "running": bool(srv and srv.is_running),
                "host": srv.host if srv else None,
                "port": srv.bound_port if srv else None,
                "registers": srv.get_registers(head_d, 4) if (srv and srv.is_running) else {},
            },
            "last_sim": state["last_sim"],
        }

    @app.post("/api/v1/voltage", status_code=201)
    def api_ingest_voltage(
        payload: VoltageIngestPayload,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        cfg = _get_cfg()
        expected_token = str(cfg.get("db", {}).get("api_token", ""))
        if not verify_bearer_token(authorization, expected_token):
            raise HTTPException(status_code=401, detail="Invalid or missing Bearer token")

        try:
            cells = normalize_cells(payload.cells if payload.cells is not None else payload.pack_type)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        evaluated = judge_voltage(cells, payload.voltage_v, cfg=cfg)
        record = db_store.insert_measurement(
            {
                "device_id": payload.device_id,
                "serial_no": payload.serial_no or f"LAN-{cells}S",
                "pack_type": f"{cells}S",
                "cells": cells,
                "voltage_mv": payload.voltage_mv if payload.voltage_mv is not None else evaluated.voltage_mv,
                "voltage_v": round(payload.voltage_v, 3),
                "judge": payload.judge or evaluated.judge,
                "ng_code": payload.ng_code if payload.ng_code is not None else evaluated.ng_code,
                "ng_label": payload.ng_label or evaluated.ng_label,
                "retry_count": payload.retry_count,
                "elapsed_ms": payload.elapsed_ms,
                "plc_d200": payload.plc_d200 if payload.plc_d200 is not None else cells,
                "plc_d201": payload.plc_d201 if payload.plc_d201 is not None else evaluated.plc_judge,
                "plc_d202": payload.plc_d202 if payload.plc_d202 is not None else evaluated.voltage_mv,
                "plc_d203": payload.plc_d203,
                "relay_x0": (payload.judge or evaluated.judge) == "GOOD",
                "relay_x1": (payload.judge or evaluated.judge) != "GOOD",
                "source": payload.source,
                "db_ok": True,
            }
        )
        return {"ok": True, "record": record}

    @app.post("/api/simulate")
    def api_simulate(payload: SimulatePayload) -> dict[str, Any]:
        cfg = _get_cfg()
        srv: MockPlcTcpServer | None = state["mock_plc"]
        mock_running = bool(srv and srv.is_running)
        sim = TrackBSimulator(
            cfg,
            db_callback=db_store.insert_measurement,
            plc_host_override="127.0.0.1" if mock_running else None,
            plc_port_override=srv.bound_port if (srv and mock_running) else None,
        )
        try:
            result = sim.run_cycle(
                cells=payload.cells,
                voltage_v=payload.voltage_v,
                serial_no=payload.serial_no,
                sensor_ok=payload.sensor_ok,
                force_db_fail=payload.force_db_fail,
                recontact_recover_v=payload.recontact_recover_v,
                post_to_url=False,
                send_plc_tcp=payload.send_plc_tcp and mock_running,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        state["last_sim"] = result
        return result

    @app.post("/api/esp32/ping")
    def api_esp32_ping() -> dict[str, Any]:
        cfg = _get_cfg()
        dev = cfg["device"]
        cli = Esp32LanClient(dev["static_ip"], int(dev.get("http_port", 80)), timeout=1.8)
        try:
            status = cli.get_status()
            return {"ok": True, "status": status}
        except Exception as exc:
            return {"ok": False, "error": str(exc), "target": cli.base_url}

    @app.post("/api/esp32/measure")
    def api_esp32_measure(payload: Esp32MeasurePayload) -> dict[str, Any]:
        cfg = _get_cfg()
        dev = cfg["device"]
        cli = Esp32LanClient(dev["static_ip"], int(dev.get("http_port", 80)), timeout=2.5)
        try:
            status = cli.trigger_measure(payload.cells, payload.serial_no)
            return {"ok": True, "status": status}
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"ESP32 통신 실패 ({cli.base_url}): {exc}") from exc

    @app.get("/api/arduino/ports")
    def api_arduino_ports() -> dict[str, Any]:
        cfg = _get_cfg()
        ard = cfg.get("arduino", {})
        return {
            "ports": list_serial_ports(),
            "default_port": ard.get("port", "COM5"),
            "baudrate": int(ard.get("baudrate", 115200)),
        }

    @app.post("/api/arduino/ping")
    def api_arduino_ping(payload: ArduinoPingPayload | None = None) -> dict[str, Any]:
        cfg = _get_cfg()
        ard = cfg.get("arduino", {})
        port = (payload.port if payload and payload.port else ard.get("port", "COM5")).strip()
        baud = int(payload.baudrate if payload and payload.baudrate else ard.get("baudrate", 115200))
        cli = ArduinoSerialClient(
            port=port,
            baudrate=baud,
            timeout=float(ard.get("timeout_sec", 2.0)),
            boot_wait=float(ard.get("boot_wait_sec", 1.8)),
        )
        try:
            return cli.ping()
        except Exception as exc:
            return {"ok": False, "port": port, "error": str(exc)}

    @app.post("/api/arduino/measure")
    def api_arduino_measure(payload: ArduinoMeasurePayload) -> dict[str, Any]:
        cfg = _get_cfg()
        ard = cfg.get("arduino", {})
        port = (payload.port or ard.get("port", "COM5")).strip()
        baud = int(payload.baudrate or ard.get("baudrate", 115200))
        cli = ArduinoSerialClient(
            port=port,
            baudrate=baud,
            timeout=float(ard.get("timeout_sec", 2.0)),
            boot_wait=float(ard.get("boot_wait_sec", 1.8)),
        )
        srv: MockPlcTcpServer | None = state["mock_plc"]
        mock_running = bool(srv and srv.is_running)
        svc = ArduinoBridgeService(cfg)
        try:
            result = svc.inspect_and_dispatch(
                client=cli,
                cells=payload.cells,
                serial_no=payload.serial_no,
                db_callback=db_store.insert_measurement,
                post_external_db=payload.post_external_db,
                send_plc_tcp=payload.send_plc_tcp,
                plc_host_override="127.0.0.1" if mock_running else None,
                plc_port_override=srv.bound_port if (srv and mock_running) else None,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Arduino USB 통신 실패 ({port}): {exc}") from exc
        state["last_sim"] = result
        return result

    @app.get("/api/measurements")
    def api_measurements(
        limit: int = Query(default=100, ge=1, le=2000),
        pack_type: str | None = Query(default=None),
        judge: str | None = Query(default=None),
    ) -> dict[str, Any]:
        rows = db_store.list_measurements(limit=limit, pack_type=pack_type, judge=judge)
        return {"items": rows, "stats": db_store.get_stats()}

    @app.get("/api/measurements/export.csv")
    def api_measurements_csv() -> PlainTextResponse:
        csv_text = db_store.export_csv()
        return PlainTextResponse(
            content=csv_text,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="voltage_measurements.csv"'},
        )

    @app.delete("/api/measurements")
    def api_measurements_clear() -> dict[str, Any]:
        deleted = db_store.clear_all()
        return {"ok": True, "deleted": deleted}

    @app.get("/api/plc/status")
    def api_plc_status() -> dict[str, Any]:
        cfg = _get_cfg()
        head_d = parse_head_d_addr(cfg["plc"]["head_device"])
        srv: MockPlcTcpServer | None = state["mock_plc"]
        running = bool(srv and srv.is_running)
        return {
            "running": running,
            "host": srv.host if srv else None,
            "port": srv.bound_port if srv else None,
            "target_ip": cfg["plc"]["ip"],
            "target_port": cfg["plc"]["port"],
            "head_device": f"D{head_d}",
            "mode": cfg["plc"]["mode"],
            "registers": srv.get_registers(head_d, 4) if (srv and running) else {},
            "logs": srv.get_logs() if srv else [],
        }

    @app.post("/api/plc/mock/start")
    def api_plc_mock_start(payload: MockPlcStartPayload | None = None) -> dict[str, Any]:
        cfg = _get_cfg()
        srv: MockPlcTcpServer | None = state["mock_plc"]
        if srv is not None and srv.is_running:
            return {"ok": True, "already_running": True, "host": srv.host, "port": srv.bound_port}
        req_host = payload.host if payload else "127.0.0.1"
        req_port = payload.port if (payload and payload.port is not None) else int(cfg["plc"]["port"])
        srv = MockPlcTcpServer(host=req_host, port=req_port)
        try:
            bound = srv.start()
        except OSError as exc:
            raise HTTPException(status_code=409, detail=f"Mock PLC 포트 바인드 실패({req_host}:{req_port}): {exc}") from exc
        state["mock_plc"] = srv
        return {"ok": True, "already_running": False, "host": srv.host, "port": bound}

    @app.post("/api/plc/mock/stop")
    def api_plc_mock_stop() -> dict[str, Any]:
        srv: MockPlcTcpServer | None = state["mock_plc"]
        if srv is not None:
            srv.stop()
            state["mock_plc"] = None
        return {"ok": True, "running": False}

    @app.post("/api/plc/test-write")
    def api_plc_test_write(payload: PlcTestWritePayload) -> dict[str, Any]:
        cfg = _get_cfg()
        head_d = parse_head_d_addr(cfg["plc"]["head_device"])
        srv: MockPlcTcpServer | None = state["mock_plc"]
        if payload.use_mock_if_running and srv is not None and srv.is_running and srv.bound_port is not None:
            ip, port = "127.0.0.1", srv.bound_port
            target_kind = "MOCK_PLC"
        else:
            ip, port = str(cfg["plc"]["ip"]), int(cfg["plc"]["port"])
            target_kind = "REAL_PLC"

        words = [int(payload.cells), int(payload.plc_judge), int(payload.voltage_mv), int(payload.db_ok)]
        try:
            res = RawMc3eTcpClient(ip, port, timeout=float(cfg["plc"].get("timeout_sec", 2.0))).batch_write_d(
                head_d, words
            )
            return {
                "ok": res["ok"],
                "target": f"{ip}:{port}",
                "target_kind": target_kind,
                "head_device": f"D{head_d}",
                "values": words,
                **res,
            }
        except OSError as exc:
            raise HTTPException(status_code=502, detail=f"PLC TCP 연결 실패 ({ip}:{port}): {exc}") from exc

    @app.get("/api/config")
    def api_get_config() -> dict[str, Any]:
        return _get_cfg()

    @app.put("/api/config")
    def api_put_config(new_cfg: dict[str, Any]) -> dict[str, Any]:
        try:
            # Validate IP/MAC/D-register formatting before saving
            render_firmware_config_h(new_cfg)
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"설정 형식 오류: {exc}") from exc
        save_config(new_cfg, cfg_file)
        return {"ok": True, "config": new_cfg}

    @app.get("/api/firmware/config-h")
    def api_get_firmware_config_h() -> dict[str, Any]:
        cfg = _get_cfg()
        rendered = render_firmware_config_h(cfg)
        on_disk = fw_h_file.read_text(encoding="utf-8") if fw_h_file.exists() else ""
        return {
            "path": str(fw_h_file),
            "synced": rendered == on_disk,
            "rendered": rendered,
            "on_disk": on_disk,
        }

    @app.post("/api/firmware/sync-config")
    def api_sync_firmware_config() -> dict[str, Any]:
        cfg = _get_cfg()
        out = write_firmware_config_h(cfg, fw_h_file)
        return {"ok": True, "path": str(out), "synced": True}

    return app


app = create_app()
