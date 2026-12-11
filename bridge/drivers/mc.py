"""MC protocol (3E frame, binary) driver for one MELSEC-Q PLC over Ethernet.

Uses the standard-library client in bridge/mc_proto.py, so nothing to install. The PLC side needs an
Ethernet open setting for "MC protocol, binary, TCP" on the port given here (one port per client: the
robot scripts and vision PCs keep their own ports). Reading needs nothing else; writing also needs
"write during RUN" allowed, and the pack bridge does not write yet.

Batch read limits (SH-080008): 960 words, 7168 bits per request. We stay well under both.
"""
from __future__ import annotations

import struct

from ..devices import Device
from ..mc_proto import McClient, McError
from .base import DriverError

# socket.timeout is an OSError; EOFError = the PLC closed the socket (RESET, parameter write);
# struct.error / IndexError = a short or garbled reply
LINK_ERRORS = (OSError, EOFError, McError, ValueError, struct.error, IndexError)

MAX_WORDS = 480
MAX_BITS = 3584


class McDriver:
    def __init__(self, host: str, port: int, timeout_s: float = 2.0, read_only: bool = True):
        self.host, self.port, self.timeout_s, self.read_only = host, int(port), float(timeout_s), read_only
        self._client: McClient | None = None

    def _c(self) -> McClient:
        if self._client is None:
            try:
                self._client = McClient(self.host, self.port, self.timeout_s)
            except OSError as e:
                raise DriverError(f"connect {self.host}:{self.port}: {e}") from e
        return self._client

    def _fail(self, what: str, e: Exception) -> DriverError:
        self.close()
        return DriverError(f"{what} {self.host}:{self.port}: {e}")

    def read(self, bank: str, start: int, count: int) -> list[int]:
        bits = Device(bank, start).is_bit
        step = MAX_BITS if bits else MAX_WORDS
        out: list[int] = []
        for off in range(0, count, step):
            n = min(step, count - off)
            dev = str(Device(bank, start + off))
            try:
                out += self._c().read_bits(dev, n) if bits else self._c().read_words(dev, n)
            except LINK_ERRORS as e:
                raise self._fail("read", e) from e
        return out

    def write(self, bank: str, start: int, values: list[int]) -> None:
        if self.read_only:
            raise DriverError(f"{self.host}: driver is read-only (set read_only = false to write)")
        dev = str(Device(bank, start))
        try:
            if Device(bank, start).is_bit:
                self._c().write_bits(dev, values)
            else:
                self._c().write_words(dev, values)
        except LINK_ERRORS as e:
            raise self._fail("write", e) from e

    def close(self) -> None:
        if self._client is not None:
            try:
                self._client.close()
            except OSError:
                pass
            self._client = None


__all__ = ["McDriver"]
