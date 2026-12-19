"""Read-only screen for R1 (r1_qr_plc.py --watch): http://127.0.0.1:8781

The program is not changed for this. Its own calls (PLC read/write, get_robot_data, camera frames, print) pass
through small wrappers that keep a copy of what went by. No extra request goes to the PLC, the robot or the camera,
and nothing here sends a command. A wrapper always makes the real call and swallows only its own errors,
so a broken screen never stops the arm. Page: static/r1_watch.html, look shared with R3 (static/watch.css, watch.js).
"""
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
FRAME_W = 960                                      # width of the camera picture sent to the page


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


class TapCap(Through):
    def read(self, *a):
        r = self._real.read(*a)
        quiet(self._w.on_frame, *r)
        return r


class TapZx(Through):
    def read_barcodes(self, image, *a, **kw):
        r = self._real.read_barcodes(image, *a, **kw)
        quiet(self._w.on_codes, image, r)
        return r


class Watch:
    def __init__(self, meta):
        self.meta, self.boot = meta, time.time()     # boot: tells a page that the program was started again
        self.ev, self.lock, self.seq = deque(maxlen=400), threading.Lock(), 0
        self.sig, self.robot, self.grip = {}, {}, None
        self.error, self.phase, self.phase_at, self.slot = "", "", time.time(), 0
        self.slots, self.housing, self.t0, self.t1 = {}, 0, None, None
        self.failed = {"yellow": [], "blue": []}     # cells put back because the QR could not be read
        self.frame, self.frame_n, self.drop, self.reading, self.hit = None, 0, 0, False, None
        self.code, self.scan_s, self.spin = None, None, 0
        self.station = self.hub = self.cv2 = None
        self.roi = None
        self.jpg, self.jpg_n, self.jpg_lock = b"", 0, threading.Lock()

    # ---- what goes by
    def log(self, kind, text):
        with self.lock:
            self.seq += 1
            self.ev.append({"n": self.seq, "at": time.time(), "k": kind, "x": text})

    def on_print(self, line):
        line = line.strip()
        m = re.match(r"R1 에러 (\d+): (.+)", line)
        if m:
            self.error = m[2]
        if line and "[PLC]" not in line and not re.match(r"\[로봇\] (직선|빠른) 이동", line):
            self.log("err" if m else "info", line)

    def on_plc(self, dev, v, wrote):
        v = int(v)
        if self.sig.get(dev) != v:
            self.sig[dev] = v
            self.log("plc_w" if wrote else "plc_r", f"{dev} = {v}")
        if dev == "M404" and wrote and not v:
            self.error = ""

    def on_robot(self, d):
        self.robot = {"q": [float(x) for x in d["q"]], "p": [float(x) for x in d["p"]], "op": int(d["op_state"])}

    def on_robot_fail(self, e):
        self.robot = {**self.robot, "op": -1, "err": f"{type(e).__name__}: {e}"}

    def on_frame(self, ok, frame):
        if not ok or not self.reading:
            return
        if self.drop:                                # the program throws these away too: pictures from before the stop
            self.drop -= 1
            return
        self.frame, self.frame_n, self.hit = frame, self.frame_n + 1, None

    def on_codes(self, image, found):
        r = next((x for x in found if x.text), None)
        if r is None or self.frame is None:
            return
        h, w = self.frame.shape[:2]
        x0 = y0 = 0
        k = 1.0
        if image.shape[:2] != (h, w):                # decode() also tries an enlarged cut-out (QR_ROI)
            a, b, c, _ = self.roi
            x0, y0 = int(a * w), int(b * h)
            k = image.shape[1] / (int(c * w) - x0)
        p = r.position
        self.hit = [[(x0 + q.x / k) / w, (y0 + q.y / k) / h]
                    for q in (p.top_left, p.top_right, p.bottom_right, p.bottom_left)]

    def set_phase(self, name):
        self.phase, self.phase_at = name, time.time()

    # ---- the program's steps
    def on_cycle(self, start):
        # resumed half way: keep the cells already placed (after a restart of the program their codes are not known)
        self.slots = {n: self.slots[n] if self.slots.get(n, {}).get("done") else {"old": True} for n in range(1, start)}
        self.housing += 1 if start == 1 or not self.housing else 0
        self.t0, self.t1 = time.time(), None

    def on_pick(self, tray, idx):
        s = self.slots.get(self.slot) or {}
        self.slots[self.slot] = {"tray": tray, "idx": idx, "tries": s.get("tries", 0) + 1, "t0": s.get("t0") or time.time()}
        self.set_phase("pick")

    def on_scan(self):
        self.code, self.scan_s, self.spin = None, None, 0
        self.set_phase("scan")

    def on_scanned(self, code):
        q = self.station.qr
        self.code, self.scan_s, self.spin = code, q.scan_s, round(q.spin_deg or 0)
        self.slots[self.slot].update(code=code, scan_s=q.scan_s)

    def on_put_back(self, _p):
        s = self.slots[self.slot]
        self.failed[s["tray"]].append(s["idx"])
        self.set_phase("back")

    def on_placed(self, _r, n):
        self.slots[n].update(done=True, t1=time.time())

    def on_new_tray(self, tray):
        self.failed[tray] = []

    def on_read(self, *_a, **_kw):
        self.drop, self.reading = self.meta["qr_drop"], True

    def on_read_end(self, *_a, **_kw):
        self.reading = False

    def on_cycle_end(self, *_a):
        self.t1 = time.time()
        self.set_phase("")

    # ---- putting the wrappers on
    def attach(self, station, cam, roi):
        self.station, self.roi = station, roi
        qr, robot = station.qr, station.robot
        tap(station, "cycle", self.on_cycle, self.on_cycle_end, self.on_cycle_end)
        tap(station, "one_slot", lambda n: setattr(self, "slot", n), self.on_placed)
        tap(station, "new_tray", self.on_new_tray)
        tap(qr, "pick", self.on_pick)
        tap(qr, "scan", self.on_scan, self.on_scanned)
        tap(qr, "put_back", self.on_put_back)
        tap(qr, "place", lambda q: self.set_phase("place"))
        tap(qr, "safe_home", lambda *a: self.set_phase("home"), lambda *a: self.set_phase(""))
        for name in ("move_l", "move_j"):
            tap(qr, name, lambda pose, speed: self.log("move", f"({pose[0]:.0f}, {pose[1]:.0f}, {pose[2]:.0f})  v{qr.sp(speed)}"))
        tap(robot, "grip", self.on_grip)
        if getattr(robot, "indy", None) is not None:
            tap(robot.indy, "get_robot_data", None, self.on_robot, self.on_robot_fail)
        if getattr(cam, "cap", None) is not None:
            self.cv2 = cam.cv2
            tap(cam, "read", self.on_read, self.on_read_end, self.on_read_end)
            cam.cap, cam.zx = TapCap(cam.cap, self), TapZx(cam.zx, self)

    def on_grip(self, close):
        self.grip = bool(close)
        self.log("io", "닫기 (DO1)" if close else "열기 (DO0)")

    # ---- for the page
    def snapshot(self, since):
        with self.lock:
            ev = [e for e in self.ev if e["n"] > since]
        st, hub = self.station, self.hub
        sim = getattr(st.robot, "status", None) if st else None
        return {"now": time.time(), "boot": self.boot, "events": ev, "sig": dict(self.sig),
                "robot": sim() if sim else self.robot, "grip": self.grip, "error": self.error,
                "phase": self.phase, "phase_at": self.phase_at, "slot": self.slot, "housing": self.housing,
                "slots": {str(k): dict(v) for k, v in list(self.slots.items())}, "t0": self.t0, "t1": self.t1,
                "next": dict(st.next_cell) if st else {}, "failed": {k: list(v) for k, v in self.failed.items()},
                "inserted": st.inserted if st else 0,
                "cam": {"n": self.frame_n, "reading": self.reading, "hit": self.hit, "code": self.code,
                        "scan_s": self.scan_s, "spin": self.spin, "real": self.cv2 is not None},
                "hub": None if hub is None else {"error": str(hub.last_error or "")}}

    def picture(self):
        """Latest camera frame as JPEG, made here (page's thread) and only when a page asks."""
        with self.jpg_lock:
            frame, n = self.frame, self.frame_n
            if frame is None:
                return b""
            if n != self.jpg_n:
                h, w = frame.shape[:2]
                small = self.cv2.resize(frame, (FRAME_W, round(h * FRAME_W / w)), interpolation=self.cv2.INTER_AREA)
                ok, buf = self.cv2.imencode(".jpg", small, [self.cv2.IMWRITE_JPEG_QUALITY, 82])
                if ok:
                    self.jpg, self.jpg_n = buf.tobytes(), n
            return self.jpg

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
                    return self._send((STATIC / "r1_watch.html").read_bytes(), "text/html; charset=utf-8")
                if path == "/api/state":
                    m = re.search(r"since=(\d+)", query)
                    return self._send(json.dumps(watch.snapshot(int(m[1]) if m else 0), default=str).encode())
                if path == "/api/layout":
                    return self._send(json.dumps(watch.meta, default=str).encode())
                if path == "/api/frame":
                    body = watch.picture()
                    return self._send(body, "image/jpeg", 200 if body else 404)
                name = path.removeprefix("/static/")
                f = STATIC / name
                if path.startswith("/static/") and "/" not in name and "\\" not in name and ".." not in name and f.is_file():
                    return self._send(f.read_bytes(), CTYPE.get(f.suffix, "application/octet-stream"))
                self._send(b"{}", code=404)

        class Server(ThreadingHTTPServer):
            daemon_threads, allow_reuse_address = True, False      # Windows: reuse would let two programs share the port

            def handle_error(self, request, client_address):       # a closed browser tab is not worth a traceback here
                pass

        srv = Server(("127.0.0.1", port), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()


def start(plc, port, q, conn):
    """q = the r1_qr module (taught points). Returns (watch, plc to use from now on)."""
    trays = {t: [q.cell_pose(t, i)[:3] for i in range(1, q.ROWS * q.COLS + 1)] for t in q.TRAYS}
    w = Watch({"trays": trays, "places": {t: [p[:3] for p in v] for t, v in q.PLACES.items()}, "qr": q.QR_POSE[:3],
               "home": q.HOME[:3], "grip_len": q.GRIPPER_LEN, "qr_drop": q.QR_DROP, "conn": conn})
    w.serve(port)
    sys.stdout = TapOut(sys.stdout, w)
    print(f"보는 화면: http://127.0.0.1:{port}")
    return w, TapPLC(plc, w)


class SimRobot:
    """--fake-robot --watch: an arm that takes time to move, joints from indy7_kin, so the screen has something to show."""
    MM_PER_S = 1000.0
    TICK = 0.03

    def __init__(self, home):
        import indy7_kin
        self.k, self.p = indy7_kin, list(home)
        for seed in ([-28, -20, -100, 0, -60, 150], [-28, 20, -110, 0, -90, -28], [0, 0, -90, 0, -90, 0], [0, -30, -90, 0, -60, 180]):
            try:
                self.q = self.k.ik(self.p, seed, tcp=0)
                break
            except self.k.Unreachable:
                self.q = [0, 0, -90, 0, -90, 0]

    def move_l(self, pose, speed):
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

    move_j = move_l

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
        return {"q": self.q, "p": self.p, "op": 5}
