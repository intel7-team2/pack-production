"""MELSEC-Q MC Protocol 3E Binary codec, TCP client, and live Mock PLC TCP server."""

from __future__ import annotations

import socket
import struct
import threading
from collections import deque
from datetime import datetime
from typing import Any

import pymcprotocol

DEV_CODE_D = 0xA8
CMD_BATCH_READ = 0x0401
CMD_BATCH_WRITE = 0x1401


def _to_u16(val: int) -> int:
    ival = int(val)
    if 0 <= ival <= 0xFFFF:
        return ival
    raise ValueError(f"Register word out of 16-bit unsigned range: {val}")


def _to_s16(val: int) -> int:
    u = _to_u16(val)
    return u - 0x10000 if u >= 0x8000 else u


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError(f"Socket closed after {len(buf)}/{n} bytes")
        buf.extend(chunk)
    return bytes(buf)


def build_batch_write_d_frame(head_d: int, values: list[int], timer: int = 0x0010) -> bytes:
    """Build MC Protocol 3E Binary Batch Write request for D registers."""
    if not values:
        raise ValueError("values must not be empty")
    words = [_to_u16(v) for v in values]
    head_bytes = int(head_d).to_bytes(3, "little", signed=False)
    body = (
        struct.pack("<HHH", timer, CMD_BATCH_WRITE, 0x0000)
        + head_bytes
        + struct.pack("<BH", DEV_CODE_D, len(words))
        + b"".join(struct.pack("<H", w) for w in words)
    )
    header = struct.pack("<HBBHBB", 0x0050, 0x00, 0xFF, 0x03FF, 0x00, 0)[:7]
    # Subheader (50 00), Net(00), PC(FF), IO(FF 03), Station(00), DataLen(LE)
    header = struct.pack("<HBBHBH", 0x0050, 0x00, 0xFF, 0x03FF, 0x00, len(body))
    return header + body


def build_batch_read_d_frame(head_d: int, count: int, timer: int = 0x0010) -> bytes:
    """Build MC Protocol 3E Binary Batch Read request for D registers."""
    if count <= 0:
        raise ValueError("count must be positive")
    head_bytes = int(head_d).to_bytes(3, "little", signed=False)
    body = (
        struct.pack("<HHH", timer, CMD_BATCH_READ, 0x0000)
        + head_bytes
        + struct.pack("<BH", DEV_CODE_D, int(count))
    )
    header = struct.pack("<HBBHBH", 0x0050, 0x00, 0xFF, 0x03FF, 0x00, len(body))
    return header + body


def parse_mc3e_response(data: bytes) -> tuple[int, list[int]]:
    """Parse MC 3E Binary response frame into (end_code, uint16_words)."""
    if len(data) < 11:
        raise ValueError(f"MC 3E response too short: {len(data)} bytes")
    sub, _net, _pc, _io, _st, data_len, end_code = struct.unpack("<HBBHBHH", data[:11])
    if sub != 0x00D0:
        raise ValueError(f"Invalid MC 3E response subheader: 0x{sub:04X}")
    payload_len = data_len - 2
    payload = data[11 : 11 + payload_len]
    words = [
        struct.unpack("<H", payload[i : i + 2])[0]
        for i in range(0, len(payload) - (len(payload) % 2), 2)
    ]
    return end_code, words


class RawMc3eTcpClient:
    """Direct socket MC Protocol 3E Binary client (supports full uint16 up to 65535)."""

    def __init__(self, ip: str, port: int = 1026, timeout: float = 2.0):
        self.ip = ip
        self.port = int(port)
        self.timeout = float(timeout)

    def _transact(self, tx: bytes) -> tuple[int, list[int], bytes]:
        with socket.create_connection((self.ip, self.port), timeout=self.timeout) as sock:
            sock.settimeout(self.timeout)
            sock.sendall(tx)
            head9 = _recv_exact(sock, 9)
            data_len = struct.unpack("<H", head9[7:9])[0]
            rest = _recv_exact(sock, data_len)
            rx = head9 + rest
            end_code, words = parse_mc3e_response(rx)
            return end_code, words, rx

    def batch_write_d(self, head_d: int, values: list[int]) -> dict[str, Any]:
        tx = build_batch_write_d_frame(head_d, values)
        end_code, _, rx = self._transact(tx)
        return {
            "ok": end_code == 0,
            "end_code": end_code,
            "tx_hex": tx.hex(" ").upper(),
            "rx_hex": rx.hex(" ").upper(),
        }

    def batch_read_d(self, head_d: int, count: int) -> tuple[list[int], str, str]:
        tx = build_batch_read_d_frame(head_d, count)
        end_code, words, rx = self._transact(tx)
        if end_code != 0:
            raise RuntimeError(f"PLC MC 3E read returned error end_code=0x{end_code:04X}")
        return words, tx.hex(" ").upper(), rx.hex(" ").upper()


def write_d_via_pymcprotocol(ip: str, port: int, head_device: str, values: list[int]) -> None:
    """Optional pymcprotocol helper converting uint16 words safely to signed 16-bit."""
    cli = pymcprotocol.Type3E()
    cli.setaccessopt(commtype="binary")
    cli.connect(ip, int(port))
    try:
        cli.batchwrite_wordunits(headdevice=head_device, values=[_to_s16(v) for v in values])
    finally:
        cli.close()


class MockPlcTcpServer:
    """In-process MC Protocol 3E Binary TCP server simulating MELSEC-Q D registers."""

    def __init__(self, host: str = "127.0.0.1", port: int = 1026):
        self.host = host
        self.requested_port = int(port)
        self._lock = threading.Lock()
        self._d_regs: dict[int, int] = {}
        self._logs: deque[dict[str, Any]] = deque(maxlen=100)
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.bound_port: int | None = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and not self._stop.is_set()

    def start(self) -> int:
        if self.is_running and self.bound_port is not None:
            return self.bound_port
        self._stop.clear()
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((self.host, self.requested_port))
        srv.listen(8)
        srv.settimeout(0.25)
        self._sock = srv
        self.bound_port = int(srv.getsockname()[1])
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        return self.bound_port

    def stop(self) -> None:
        self._stop.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None

    def get_registers(self, head_d: int = 200, count: int = 4) -> dict[str, int]:
        with self._lock:
            return {f"D{head_d + i}": self._d_regs.get(head_d + i, 0) for i in range(count)}

    def get_logs(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._logs)

    def _serve(self) -> None:
        assert self._sock is not None
        while not self._stop.is_set():
            try:
                conn, addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._handle_client, args=(conn, addr), daemon=True).start()

    def _handle_client(self, conn: socket.socket, addr: tuple[str, int]) -> None:
        with conn:
            conn.settimeout(2.0)
            while not self._stop.is_set():
                try:
                    head9 = _recv_exact(conn, 9)
                except (ConnectionError, OSError, TimeoutError):
                    break
                sub, _net, _pc, _io, _st, data_len = struct.unpack("<HBBHBH", head9)
                if sub != 0x0050 or data_len < 12:
                    break
                try:
                    body = _recv_exact(conn, data_len)
                except (ConnectionError, OSError, TimeoutError):
                    break
                rx_full = head9 + body
                rx_frame, summary = self._process_body(body, addr[0], rx_full)
                conn.sendall(rx_frame)
                with self._lock:
                    self._logs.appendleft(summary)

    def _process_body(self, body: bytes, peer_ip: str, rx_full: bytes) -> tuple[bytes, dict[str, Any]]:
        _timer, cmd, _subcmd = struct.unpack("<HHH", body[:6])
        head_addr = int.from_bytes(body[6:9], "little", signed=False)
        dev_code, points = struct.unpack("<BH", body[9:12])
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]

        if dev_code != DEV_CODE_D:
            end_code = 0xC05A
            resp_body = struct.pack("<H", end_code)
            frame = struct.pack("<HBBHBH", 0x00D0, 0x00, 0xFF, 0x03FF, 0x00, len(resp_body)) + resp_body
            return frame, {"ts": ts, "peer": peer_ip, "op": "ERR", "end_code": end_code, "tx_hex": rx_full.hex(" ").upper()}

        if cmd == CMD_BATCH_WRITE:
            raw_words = body[12 : 12 + points * 2]
            values = [struct.unpack("<H", raw_words[i : i + 2])[0] for i in range(0, len(raw_words), 2)]
            with self._lock:
                for i, val in enumerate(values):
                    self._d_regs[head_addr + i] = val
            resp_body = struct.pack("<H", 0x0000)
            frame = struct.pack("<HBBHBH", 0x00D0, 0x00, 0xFF, 0x03FF, 0x00, len(resp_body)) + resp_body
            return frame, {
                "ts": ts,
                "peer": peer_ip,
                "op": f"WRITE D{head_addr}..D{head_addr + len(values) - 1}",
                "values": values,
                "end_code": 0,
                "req_hex": rx_full.hex(" ").upper(),
                "resp_hex": frame.hex(" ").upper(),
            }

        if cmd == CMD_BATCH_READ:
            with self._lock:
                words = [self._d_regs.get(head_addr + i, 0) for i in range(points)]
            resp_body = struct.pack("<H", 0x0000) + b"".join(struct.pack("<H", w) for w in words)
            frame = struct.pack("<HBBHBH", 0x00D0, 0x00, 0xFF, 0x03FF, 0x00, len(resp_body)) + resp_body
            return frame, {
                "ts": ts,
                "peer": peer_ip,
                "op": f"READ D{head_addr}..D{head_addr + points - 1}",
                "values": words,
                "end_code": 0,
                "req_hex": rx_full.hex(" ").upper(),
                "resp_hex": frame.hex(" ").upper(),
            }

        resp_body = struct.pack("<H", 0xC059)
        frame = struct.pack("<HBBHBH", 0x00D0, 0x00, 0xFF, 0x03FF, 0x00, len(resp_body)) + resp_body
        return frame, {"ts": ts, "peer": peer_ip, "op": f"UNSUPPORTED(0x{cmd:04X})", "end_code": 0xC059}
