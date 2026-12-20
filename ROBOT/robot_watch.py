"""Shared by the read-only screens of the robot programs (r1_watch.py, r2_watch.py).

The robot programs are not changed for a screen. Their own calls (PLC read/write, get_robot_data, print, ...) pass
through small wrappers that keep a copy of what went by. No extra request goes to the PLC or the robot, and nothing
here sends a command. A wrapper always makes the real call and swallows only its own errors, so a broken screen
never stops the arm. Look of the pages: static/watch.css, watch.js, watch_twin.js.
"""
import atexit
import json
import re
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

STATIC = Path(__file__).resolve().parent / "static"
CTYPE = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}


def quiet(fn, *a, **kw):
    """The screen's own bookkeeping: an error here stays here."""
    try:
        return fn(*a, **kw)
    except Exception:  # noqa: BLE001
        return None


def tap(obj, name, before=None, after=None, failed=None):
    """Replace obj.name on this one instance: before(*args) -> the real call -> after(result, *args)."""
    real = getattr(obj, name)

    def call(*a, **kw):
        if before:
            quiet(before, *a, **kw)
        try:
            r = real(*a, **kw)
        except Exception as e:
            if failed:
                quiet(failed, e)
            raise
        if after:
            quiet(after, r, *a, **kw)
        return r
    setattr(obj, name, call)


class Through:
    """Everything goes to the real object; subclasses add a copy."""

    def __init__(self, real, watch):
        self._real, self._w = real, watch

    def __getattr__(self, k):
        return getattr(self._real, k)


class TapOut(Through):
    buf = ""

    def write(self, s):
        n = self._real.write(s)
        quiet(self._line, s)
        return n

    def _line(self, s):
        self.buf += s
        while "\n" in self.buf:
            line, self.buf = self.buf.split("\n", 1)
            self._w.on_print(line)


class TapPLC(Through):
    def bit(self, dev):
        v = self._real.bit(dev)
        quiet(self._w.on_plc, dev, v, False)
        return v

    def word(self, dev):
        v = self._real.word(dev)
        quiet(self._w.on_plc, dev, v, False)
        return v

    def set_bit(self, dev, on):
        self._real.set_bit(dev, on)
        quiet(self._w.on_plc, dev, on, True)

    def set_word(self, dev, value):
        self._real.set_word(dev, value)
        quiet(self._w.on_plc, dev, value, True)


class WatchBase:
    page = ""                                        # file in static/
    err_bit = None                                   # PLC bit of the program's ERROR: text is cleared when it goes off

    def __init__(self, meta):
        self.meta, self.boot = meta, time.time()     # boot: tells a page that the program was started again
        self.ev, self.lock, self.seq = deque(maxlen=400), threading.Lock(), 0
        self.sig, self.robot, self.grip, self.error, self.ended = {}, {}, None, "", False
        self.station = self.hub = None

    # ---- what goes by
    def log(self, kind, text):
        with self.lock:
            self.seq += 1
            self.ev.append({"n": self.seq, "at": time.time(), "k": kind, "x": text})

    def on_print(self, line):
        line = line.strip()
        m = re.match(r"(?:R\d )?에러 (\d+): (.+)", line)
        if m:
            self.error = m[2]
        if line and "[PLC]" not in line and not re.match(r"\[로봇\] (직선|빠른) 이동", line):
            self.log("err" if m else "info", line)

    def on_plc(self, dev, v, wrote):
        v = int(v)
        if self.sig.get(dev) != v:
            self.sig[dev] = v
            self.log("plc_w" if wrote else "plc_r", f"{dev} = {v}")
        if dev == self.err_bit and wrote and not v:
            self.error = ""

    def on_robot(self, d):
        self.robot = {"q": [float(x) for x in d["q"]], "p": [float(x) for x in d["p"]], "op": int(d["op_state"])}

    def on_robot_fail(self, e):
        self.robot = {**self.robot, "op": -1, "err": f"{type(e).__name__}: {e}"}

    def on_grip(self, close):
        self.grip = bool(close)
        self.log("io", "닫기 (DO1)" if close else "열기 (DO0)")

    def on_move(self, pose, v):
        self.log("move", f"({pose[0]:.0f}, {pose[1]:.0f}, {pose[2]:.0f})  v{v}")

    def tap_robot(self, robot):
        tap(robot, "grip", self.on_grip)
        if getattr(robot, "indy", None) is not None:
            tap(robot.indy, "get_robot_data", None, self.on_robot, self.on_robot_fail)

    # ---- for the page
    def base(self, since, robot):
        with self.lock:
            ev = [e for e in self.ev if e["n"] > since]
        sim, hub = getattr(robot, "status", None), self.hub
        return {"now": time.time(), "boot": self.boot, "events": ev, "sig": dict(self.sig), "ended": self.ended,
                "robot": sim() if sim else self.robot, "grip": self.grip, "error": self.error,
                "hub": None if hub is None else {"error": str(hub.last_error or "")}}

    def picture(self):
        return b""

    def frame_jpeg(self, query):
        return self.picture()

    def extra(self, path, query):
        """More pages or data for a subclass: (body, content type, code) or None"""
        return None

    def post(self, path, body):
        """Buttons of a subclass's page (r1_console.py): (body, content type, code) or None. Plain watch pages have none."""
        return None

    def serve(self, port):
        watch = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, body, ctype="application/json", code=200):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                path, _, query = self.path.partition("?")
                if path in ("/", "/watch"):
                    return self._send((STATIC / watch.page).read_bytes(), "text/html; charset=utf-8")
                if path == "/api/state":
                    m = re.search(r"since=(\d+)", query)
                    return self._send(json.dumps(watch.snapshot(int(m[1]) if m else 0), default=str).encode())
                if path == "/api/layout":
                    return self._send(json.dumps(watch.meta, default=str).encode())
                if path == "/api/frame":
                    body = watch.frame_jpeg(query)   # not frame(): r1_watch keeps the camera picture in self.frame
                    return self._send(body, "image/jpeg", 200 if body else 404)
                try:
                    x = watch.extra(path, query)
                except Exception:  # noqa: BLE001 - a screen's extra must never take the page down
                    x = None
                if x:
                    return self._send(*x)
                name = path.removeprefix("/static/")
                f = STATIC / name
                if path.startswith("/static/") and "/" not in name and "\\" not in name and ".." not in name and f.is_file():
                    return self._send(f.read_bytes(), CTYPE.get(f.suffix, "application/octet-stream"))
                self._send(b"{}", code=404)

            def do_POST(self):
                # Only this page's own script sends X-R1: a form or script on another website cannot (browser asks first)
                if self.headers.get("X-R1") != "1":
                    return self._send(b"{}", code=403)
                n = min(int(self.headers.get("Content-Length") or 0), 65536)
                try:
                    x = watch.post(self.path.partition("?")[0], self.rfile.read(n) if n else b"")
                except Exception as e:  # noqa: BLE001
                    x = (json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"}).encode(), "application/json", 500)
                self._send(*(x or (b"{}", "application/json", 404)))

        class Server(ThreadingHTTPServer):
            daemon_threads, allow_reuse_address = True, False      # Windows: reuse would let two programs share the port

            def handle_error(self, request, client_address):       # a closed browser tab is not worth a traceback here
                pass

        srv = Server(("127.0.0.1", port), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()

    def go(self, port, plc=None):
        """Open the page. Returns the PLC object to use from now on."""
        self.serve(port)
        sys.stdout = TapOut(sys.stdout, self)
        atexit.register(self._end)
        print(f"보는 화면: http://127.0.0.1:{port}")
        return None if plc is None else TapPLC(plc, self)

    def _end(self):
        """The program is over: leave the page a moment to see that it ended and did not just drop out."""
        self.ended = True
        time.sleep(0.4)


class SimRobot:
    """--fake-robot --watch: an arm that takes time to move, joints from indy7_kin, so the screen has something to show."""
    MM_PER_S = 1000.0
    TICK = 0.03
    op = 5

    def __init__(self, home):
        """home = pose (mm, deg)"""
        import indy7_kin
        self.k, self.p = indy7_kin, list(home)
        for seed in ([-28, -20, -100, 0, -60, 150], [-28, 20, -110, 0, -90, -28], [0, 0, -90, 0, -90, 0], [0, -30, -90, 0, -60, 180]):
            try:
                self.q = self.k.ik(self.p, seed, tcp=0)
                break
            except self.k.Unreachable:
                self.q = [0, 0, -90, 0, -90, 0]

    def move_l(self, pose, speed):
        self.op = 6
        mm, deg = self.k.pose_gap(self.p, pose)
        a, n = list(self.p), max(1, round(max(mm, deg * 3) / (self.MM_PER_S * speed / 100 * self.TICK)))
        for i in range(1, n + 1):
            p = list(pose) if i == n else self.k.interp(a, pose, i / n)
            try:
                self.q = self.k.ik(p, self.q, tcp=0)
            except self.k.Unreachable:               # the model cannot follow this line: keep going, catch up at the end
                pass
            self.p = p
            time.sleep(self.TICK)
        self.op = 5

    move_j = move_l

    def move_q(self, q, speed):
        """Joint move (deg)"""
        self.op = 6
        a, n = list(self.q), max(1, round(max(abs(x - y) for x, y in zip(self.q, q)) / (150 * speed / 100 * self.TICK)))
        for i in range(1, n + 1):
            self.q = [x + (y - x) * i / n for x, y in zip(a, q)]
            self.p = self.k.fk(self.q, tcp=0)
            time.sleep(self.TICK)
        self.op = 5

    def pose(self):
        return tuple(self.p)

    def grip(self, close):
        pass

    def holding(self):
        return None

    def stop(self):
        pass

    def ok(self):
        return True

    def status(self):
        return {"q": self.q, "p": self.p, "op": self.op}
