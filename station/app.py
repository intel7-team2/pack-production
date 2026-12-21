"""FastAPI backend for 4S Voltage Measurement Station (ESP32-32S + WIZ550io + Q03UDV)."""

from __future__ import annotations

import importlib.util
import platform
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.config import (
    DEFAULT_CONFIG_PATH,
    DEFAULT_FIRMWARE_CONFIG_H,
    load_config,
    parse_head_d_addr,
    render_firmware_config_h,
    save_config,
    write_firmware_config_h,
)
from src.db_store import VoltageDatabase
from src.esp32_client import Esp32LanClient, TrackBSimulator
from src.mc3e_protocol import MockPlcTcpServer, RawMc3eTcpClient

STATIC_DIR = Path(__file__).resolve().parent / "static"

# The page is open to the line LAN (run_station.bat binds 0.0.0.0) so others can watch. Anything that changes
# something (PLC write, config, clearing history) is accepted only from this PC itself.
LOCAL_CLIENTS = {"127.0.0.1", "::1", "localhost"}


def local_only(request: Request) -> None:
    host = request.client.host if request.client else ""
    if host not in LOCAL_CLIENTS:
        raise HTTPException(status_code=403, detail="이 PC(전압 스테이션)에서만 바꿀 수 있습니다")


class SimulatePayload(BaseModel):
    """Request body for running 1 simulated 4S/6S Q03UDV inspection cycle."""

    cells: int = Field(default=4)
    voltage_v: float = Field(default=16.00)
    serial_no: str = ""
    sensor_ok: bool = True
    recontact_recover_v: float | None = None
    simulate_timeout: bool = False
    send_plc_tcp: bool = True


class MockPlcStartPayload(BaseModel):
    host: str = "127.0.0.1"
    port: int | None = None


class PlcTestWritePayload(BaseModel):
    trig: int = Field(default=0, ge=0, le=65535)
    done: int = Field(default=1, ge=0, le=65535)
    voltage_mv: int = Field(default=16000, ge=0, le=65535)
    plc_judge: int = Field(default=1, ge=1, le=2)
    heartbeat: int = Field(default=1, ge=0, le=65535)
    cells: int | None = Field(default=None, ge=0, le=65535)
    use_mock_if_running: bool = True
    # Writing D800~D804 on the real PLC fakes a measurement (D801 done + D803 judge): the line takes it as a
    # result. Only on purpose, never by default.
    allow_real_plc: bool = False


def _pkg_version(name: str) -> str | None:
    spec = importlib.util.find_spec(name)
    if spec is None:
        return None
    try:
        mod = importlib.import_module(name)
        return getattr(mod, "__version__", "installed")
    except Exception:
        return "installed"


def create_app(
    config_path: Path | str = DEFAULT_CONFIG_PATH,
    db_path: Path | str | None = None,
    firmware_config_h: Path | str = DEFAULT_FIRMWARE_CONFIG_H,
) -> FastAPI:
    cfg_file = Path(config_path)
    fw_h_file = Path(firmware_config_h)

    initial_cfg = load_config(cfg_file)
    resolved_db = Path(db_path) if db_path is not None else (ROOT_DIR / initial_cfg["station"]["db_file"])
    db_store = VoltageDatabase(resolved_db, max_records=initial_cfg["station"]["max_records"])

    state: dict[str, Any] = {
        "mock_plc": None,
        "last_sim": None,
    }

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        try:
            yield
        finally:
            srv: MockPlcTcpServer | None = state.get("mock_plc")
            if srv is not None:
                srv.stop()
                state["mock_plc"] = None

    app = FastAPI(title="4S/6S Voltage Station (ESP32 + WIZ550io + Q03UDV)", lifespan=lifespan)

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
        return {
            "track": "B",
            "title": "4S/6S 배터리 전압측정 스테이션 (ESP32-32S · WIZ550io · INA226 · Q03UDV)",
            "environment": {
                "python": platform.python_version(),
                "os": f"{platform.system()} {platform.release()}",
                "fastapi": _pkg_version("fastapi"),
                "pymcprotocol": _pkg_version("pymcprotocol"),
                "requests": _pkg_version("requests"),
            },
            "config": cfg,
            "stats": stats,
            "firmware_synced": current_h == expected_h,
            "firmware_config_h": str(fw_h_file),
            "mock_plc": {
                "running": bool(srv and srv.is_running),
                "host": srv.host if srv else None,
                "port": srv.bound_port if srv else None,
                "registers": srv.get_registers(head_d, 8) if (srv and srv.is_running) else {},
            },
            "last_sim": state["last_sim"],
        }

    @app.post("/api/simulate", dependencies=[Depends(local_only)])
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
        result = sim.run_cycle(
            voltage_v=payload.voltage_v,
            serial_no=payload.serial_no,
            sensor_ok=payload.sensor_ok,
            recontact_recover_v=payload.recontact_recover_v,
            simulate_timeout=payload.simulate_timeout,
            send_plc_tcp=payload.send_plc_tcp and mock_running,
            cells=payload.cells,
        )
        state["last_sim"] = result
        return result

    @app.post("/api/esp32/ping")
    def api_esp32_ping() -> dict[str, Any]:
        cfg = _get_cfg()
        dev = cfg["device"]
        cli = Esp32LanClient(dev["static_ip"], int(dev.get("http_port", 80)), timeout=1.0)
        try:
            status = cli.get_status()
            return {"ok": True, "status": status}
        except Exception as exc:
            return {"ok": False, "error": str(exc), "target": cli.base_url}

    @app.get("/api/measurements")
    def api_measurements(
        limit: int = Query(default=100, ge=1, le=2000),
        judge: str | None = Query(default=None),
    ) -> dict[str, Any]:
        rows = db_store.list_measurements(limit=limit, judge=judge)
        return {"items": rows, "stats": db_store.get_stats()}

    @app.get("/api/measurements/export.csv")
    def api_measurements_csv() -> PlainTextResponse:
        csv_text = db_store.export_csv()
        return PlainTextResponse(
            content=csv_text,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="voltage_measurements.csv"'},
        )

    @app.delete("/api/measurements", dependencies=[Depends(local_only)])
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
            "plc_model": cfg["plc"].get("model", "Q03UDV"),
            "target_ip": cfg["plc"]["ip"],
            "target_port": cfg["plc"]["port"],
            "head_device": f"D{head_d}",
            "mode": cfg["plc"]["mode"],
            "registers": srv.get_registers(head_d, 8) if (srv and running) else {},
            "logs": srv.get_logs() if srv else [],
        }

    @app.post("/api/plc/mock/start", dependencies=[Depends(local_only)])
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

    @app.post("/api/plc/mock/stop", dependencies=[Depends(local_only)])
    def api_plc_mock_stop() -> dict[str, Any]:
        srv: MockPlcTcpServer | None = state["mock_plc"]
        if srv is not None:
            srv.stop()
            state["mock_plc"] = None
        return {"ok": True, "running": False}

    @app.post("/api/plc/test-write", dependencies=[Depends(local_only)])
    def api_plc_test_write(payload: PlcTestWritePayload) -> dict[str, Any]:
        cfg = _get_cfg()
        head_d = parse_head_d_addr(cfg["plc"]["head_device"])
        srv: MockPlcTcpServer | None = state["mock_plc"]
        if payload.use_mock_if_running and srv is not None and srv.is_running and srv.bound_port is not None:
            ip, port = "127.0.0.1", srv.bound_port
            target_kind = "MOCK_PLC"
        else:
            if not payload.allow_real_plc:
                raise HTTPException(
                    status_code=409,
                    detail="모의 PLC가 꺼져 있어 실제 PLC에 쓰게 됩니다. 실제 PLC 쓰기는 allow_real_plc=true일 때만",
                )
            ip, port = str(cfg["plc"]["ip"]), int(cfg["plc"]["port"])
            target_kind = "REAL_PLC"

        words = [
            int(payload.trig),
            int(payload.done),
            int(payload.voltage_mv),
            int(payload.plc_judge),
            int(payload.heartbeat),
        ]
        try:
            cli = RawMc3eTcpClient(ip, port, timeout=float(cfg["plc"].get("timeout_sec", 0.45)))
            res = cli.batch_write_d(head_d, words)
            if res["ok"] and payload.cells is not None:
                # Write D807 separately so D805/D806 are never touched.
                res_cells = cli.batch_write_d(head_d + 7, [int(payload.cells)])
                res["ok"] = bool(res["ok"] and res_cells["ok"])
            return {
                "ok": res["ok"],
                "target": f"{ip}:{port}",
                "target_kind": target_kind,
                "head_device": f"D{head_d}",
                "values": words,
                "cells": payload.cells,
                **res,
            }
        except OSError as exc:
            raise HTTPException(status_code=502, detail=f"PLC TCP 연결 실패 ({ip}:{port}): {exc}") from exc

    @app.get("/api/config")
    def api_get_config() -> dict[str, Any]:
        return _get_cfg()

    @app.put("/api/config", dependencies=[Depends(local_only)])
    def api_put_config(new_cfg: dict[str, Any]) -> dict[str, Any]:
        try:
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

    @app.post("/api/firmware/sync-config", dependencies=[Depends(local_only)])
    def api_sync_firmware_config() -> dict[str, Any]:
        cfg = _get_cfg()
        out = write_firmware_config_h(cfg, fw_h_file)
        return {"ok": True, "path": str(out), "synced": True}

    return app


app = create_app()
