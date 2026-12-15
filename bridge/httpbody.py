"""Request bodies for the bridge's small HTTP servers (live.py, stations.py).

Refusing a request while the client is still sending its body makes Windows reset the connection,
and the client then sees a reset instead of the status. So a refused request's body is read and
thrown away first, in small chunks (never held in memory), up to a cap; the handler's socket
timeout bounds how long a silent client can hold a thread.
"""
from __future__ import annotations

CHUNK = 64 * 1024
TIMEOUT_S = 10        # BaseHTTPRequestHandler.timeout: a client that stops sending is dropped


def content_length(headers) -> int | None:
    """Body length, or None when it is unknown (chunked, missing number, negative): close after answering."""
    if headers.get("Transfer-Encoding"):
        return None
    raw = headers.get("Content-Length")
    if raw is None:
        return 0
    try:
        n = int(raw)
    except ValueError:
        return None
    return n if n >= 0 else None


def drain(handler, n: int | None, cap: int) -> None:
    """Before refusing: read and drop up to `cap` bytes of the body. Unknown or larger bodies close the connection."""
    if n is None or n > cap:
        handler.close_connection = True
    left = min(n or 0, cap)
    while left > 0:
        got = handler.rfile.read(min(left, CHUNK))
        if not got:
            break
        left -= len(got)
