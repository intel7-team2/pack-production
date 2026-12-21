"""Read-only screen for R1 (r1_qr_plc.py --watch): http://127.0.0.1:8781

Copies what the program already reads and writes, camera frames included (see robot_watch.py).
Page: static/r1_watch.html
"""
import threading
import time

from robot_watch import SimRobot, TapOut, TapPLC, Through, WatchBase, quiet, tap  # noqa: F401 - SimRobot: r1_qr_plc.py

FRAME_W = 960                                      # width of the camera picture sent to the page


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


class Watch(WatchBase):
    page, err_bit = "r1_watch.html", "M404"

    def __init__(self, meta):
        super().__init__(meta)
        self.phase, self.phase_at, self.slot = "", time.time(), 0
        self.slots, self.housing, self.t0, self.t1 = {}, 0, None, None
        self.failed = {"yellow": [], "blue": []}     # cells put back because the QR could not be read
        self.frame, self.frame_n, self.drop, self.reading, self.hit = None, 0, 0, False, None
        self.code, self.scan_s, self.spin = None, None, 0
        self.cv2 = self.roi = None
        self.jpg, self.jpg_n, self.jpg_lock = b"", 0, threading.Lock()

    # ---- what goes by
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

    def on_plan(self, r):
        """한 칸 비워 보내는 하우징 / 재투입으로 돌아온 하우징: 이번에 넣지 않는 칸"""
        kind, fill = r
        if kind != "full":
            self.slots = {n: {"skip": True} if kind == "leave" else {"old": True}
                          for n in range(1, len(self.station.slots) + 1) if n not in fill}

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
        tap(station, "plan", None, lambda r: self.on_plan(r))
        tap(station, "one_slot", lambda n: setattr(self, "slot", n), self.on_placed)
        tap(station, "new_tray", self.on_new_tray)
        tap(qr, "pick", self.on_pick)
        tap(qr, "scan", self.on_scan, self.on_scanned)
        tap(qr, "put_back", self.on_put_back)
        tap(qr, "place", lambda q: self.set_phase("place"))
        tap(qr, "safe_home", lambda *a: self.set_phase("home"), lambda *a: self.set_phase(""))
        for name in ("move_l", "move_j"):
            tap(qr, name, lambda pose, speed: self.on_move(pose, qr.sp(speed)))
        self.tap_robot(robot)
        if getattr(cam, "cap", None) is not None:
            self.cv2 = cam.cv2
            tap(cam, "read", self.on_read, self.on_read_end, self.on_read_end)
            cam.cap, cam.zx = TapCap(cam.cap, self), TapZx(cam.zx, self)

    # ---- for the page
    def snapshot(self, since):
        st = self.station
        return {**self.base(since, st.robot if st else None),
                "phase": self.phase, "phase_at": self.phase_at, "slot": self.slot, "housing": self.housing,
                "slots": {str(k): dict(v) for k, v in list(self.slots.items())}, "t0": self.t0, "t1": self.t1,
                "next": dict(st.next_cell) if st else {}, "order": {k: list(v) for k, v in st.order.items()} if st else {}, "failed": {k: list(v) for k, v in self.failed.items()},
                "inserted": st.inserted if st else 0,
                "cam": {"n": self.frame_n, "reading": self.reading, "hit": self.hit, "code": self.code,
                        "scan_s": self.scan_s, "spin": self.spin, "real": self.cv2 is not None}}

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


def start(plc, port, q, conn):
    """q = the r1_qr module (taught points). Returns (watch, plc to use from now on)."""
    trays = {t: [q.cell_pose(t, i)[:3] for i in range(1, q.ROWS * q.COLS + 1)] for t in q.TRAYS}
    w = Watch({"trays": trays, "places": {t: [p[:3] for p in v] for t, v in q.PLACES.items()}, "qr": q.QR_POSE[:3],
               "home": q.HOME[:3], "grip_len": q.GRIPPER_LEN, "qr_drop": q.QR_DROP, "conn": conn})
    return w, w.go(port, plc)
