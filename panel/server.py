"""웹 패널 서버: PLC 5대 읽기 + 버튼 비트 쓰기 + 화면(HTTP).

안전 규칙 (panel/README.md):
- 쓸 수 있는 번지는 panel.toml [[cmd]] 에 적힌 비트뿐. 그 밖의 쓰기 요청은 거부한다 (워드 쓰기 없음).
- 버튼 하나는 '켜고 → 받았는지 보고 → 반드시 끔'. 끄기에 실패하면 끌 때까지 다시 쓴다.
- 그 PLC가 연결 안 됨이면 버튼 잠금. need 조건이 안 맞으면 잠금 + 까닭.
- 같은 버튼은 끝나기 전에 다시 받지 않는다. 비상정지(M300)가 켜진 PLC는 알람 리셋만 받는다.
- 누른 버튼은 logs/panel-YYYYMMDD.jsonl 에 남긴다.
- HTTP는 기본 127.0.0.1 (패널 PC 안에서만).
"""
from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from bridge.core import Link, Priority
from bridge.devices import Device
from bridge.drivers.mc import McDriver
from bridge.line import Line

from . import __version__
from .stations import Stations

log = logging.getLogger("panel")

ROBOT_ACK_S = 3.0     # 로봇이 버튼을 받아 끄기를 기다리는 시간 (로봇은 0.5초 뒤 끈다: ROBOT/common.py BTN_CLEAR_S)
WRITE_WAIT_S = 2.0    # 쓰기 한 번이 PLC에 닿기를 기다리는 시간
OFF_RETRY = 20        # 끄기 실패 때 다시 쓰는 횟수 (0.25초 간격)


def merge_config(hub: dict, panel: dict, fake_base: int | None = None) -> dict:
    """허브 설정의 PLC · 태그 + 패널 태그로 Line 설정을 만든다. 포트는 패널 전용으로 바꾼다."""
    ports = panel.get("ports", {})
    plcs = []
    for i, p in enumerate(hub["plc"]):
        q = {k: v for k, v in p.items()}
        q["port"] = int(ports.get(p["name"], 5030))
        if fake_base is not None:
            q.update(host="127.0.0.1", port=fake_base + i)
        plcs.append(q)
    tags = [dict(t) for t in hub.get("tag", [])]
    have = {(t["plc"], t["name"]) for t in tags}
    for t in panel.get("tag", []):
        if (t["plc"], t["name"]) in have:
            raise ValueError(f"panel tag {t['plc']}.{t['name']} 이름이 허브 태그와 겹침")
        tags.append(dict(t))      # 허브가 같은 번지를 다른 이름으로 읽어도 둘 다 둔다 (읽기는 한 번)
    defaults = dict(hub.get("defaults", {}))
    defaults["scan_ms"] = int(panel.get("panel", {}).get("scan_ms", 150))
    defaults["read_only"] = False
    return {"line": hub.get("line", "PACK"), "defaults": defaults, "plc": plcs, "tag": tags}


def panel_driver(pc: dict):
    """패널은 쓴다 (허브 make_driver는 쓰기를 거부하므로 따로). 무엇을 쓸지는 Panel이 허용 목록으로 막는다."""
    return McDriver(pc["host"], int(pc["port"]), float(pc.get("timeout_s", 2.0)), read_only=False)


class Panel:
    def __init__(self, hub_cfg: dict, panel_cfg: dict, root: Path, fake_base: int | None = None):
        self.root = root
        self.pcfg = panel_cfg
        self.cfg = merge_config(hub_cfg, panel_cfg, fake_base)
        self.line = Line(self.cfg, panel_driver)
        self.cmds = {c["id"]: c for c in panel_cfg.get("cmd", [])}
        self.alarms = panel_cfg.get("alarm", [])
        self.allowed = {(c["plc"], str(Device.parse(c["device"]))) for c in self.cmds.values()}
        for c in self.cmds.values():
            if not Device.parse(c["device"]).is_bit:
                raise ValueError(f"cmd {c['id']}: 비트만 쓴다 ({c['device']})")
            if c["plc"] not in self.line.plcs:
                raise ValueError(f"cmd {c['id']}: plc {c['plc']!r} 없음")
            for n in c.get("need", []):
                self.line.resolve(n.lstrip("!"))
        for a in self.alarms:
            self.line.resolve(a["tag"])
            if a.get("code"):
                self.line.resolve(a["code"])
        self.busy: dict[str, dict] = {}       # 지금 처리 중인 버튼
        self.last: dict[str, dict] = {}       # 버튼마다 마지막 결과
        self.lock = threading.Lock()
        self.log_dir = root / panel_cfg.get("panel", {}).get("log_dir", "panel/logs")
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.stations = Stations(panel_cfg, [p.get("host", "") for p in hub_cfg.get("plc", [])])   # 가짜 PLC여도 훑는 곳은 실제 라인 망

    # ---- 읽기 ---------------------------------------------------------------------------------------
    def online(self, plc: str) -> bool:
        return self.line.plcs[plc].engine.snapshot.link is Link.ONLINE

    def val(self, q: str):
        try:
            return self.line.value(q)
        except KeyError:
            return None

    def check(self, cid: str) -> str | None:
        """버튼을 지금 누를 수 있으면 None, 아니면 까닭."""
        c = self.cmds[cid]
        if not self.online(c["plc"]):
            return f"{self.line.plcs[c['plc']].label} PLC 연결 안 됨"
        if cid in self.busy:
            return "처리 중"
        est = f"{c['plc']}.estop"
        if self.line.has(est) and self.val(est) and c["device"] != "M141":
            return "비상정지 중 · 알람 리셋만 됨"
        why = c.get("why", {})
        for n in c.get("need", []):
            v = self.val(n.lstrip("!"))
            if v is None:
                return f"{n.lstrip('!')} 값 모름"
            if bool(v) == n.startswith("!"):
                return why.get(n, f"조건 {n} 안 맞음")
        return None

    def state(self) -> dict:
        """화면 여러 대가 같은 0.1초 안에 물으면 한 번만 만든다 (PLC 읽기는 150 ms마다라 더 자주 만들 까닭 없음)."""
        now = time.time()
        with self.lock:
            hit = getattr(self, "_st", None)
            if hit and now - hit[0] < 0.1:
                return dict(hit[1])
        st = self._state()
        with self.lock:
            self._st = (now, st)
        return dict(st)

    def _state(self) -> dict:
        v = {}
        for name, p in self.line.plcs.items():
            snap = p.engine.snapshot
            on = snap.link is Link.ONLINE
            for t in p.engine.tags:
                x = snap.value(t) if on else None
                v[f"{name}.{t.name}"] = (1 if x else 0) if isinstance(x, bool) else x
        al = []
        for a in self.alarms:
            if self.val(a["tag"]):
                x = {"tag": a["tag"], "text": a["text"], "lv": a.get("level", "a"), "page": a.get("page", "01"), "fix": a.get("fix", [])}
                if a.get("code"):
                    code = self.val(a["code"])
                    x["code"] = code
                    x["why"] = a.get("codes", {}).get(str(code), "")
                al.append(x)
        with self.lock:
            cmds = {}
            for cid in self.cmds:
                why = self.check(cid)
                cmds[cid] = {"ok": why is None, "why": why, "busy": self.busy.get(cid, {}).get("st"), "last": self.last.get(cid)}
        return {"t": time.time(), "ver": __version__, "plc": self.line.status(), "v": v, "alarms": al, "cmds": cmds, "st": self.stations.status()}

    # ---- 쓰기 ---------------------------------------------------------------------------------------
    def _write(self, plc: str, dev: str, val: int) -> str | None:
        if (plc, str(Device.parse(dev))) not in self.allowed:          # 마지막 방어선: 목록 밖 번지는 절대 안 씀
            raise PermissionError(f"{plc} {dev} 는 쓰기 목록에 없음")
        req = self.line.plcs[plc].engine.write(dev, [val], Priority.COMMAND, source="panel")
        if not req.done.wait(WRITE_WAIT_S):
            return "PLC 응답 없음"
        return req.error

    def _bit(self, plc: str, dev: str):
        snap = self.line.plcs[plc].engine.snapshot
        if snap.link is not Link.ONLINE:
            return None
        return snap.raw.get(Device.parse(dev))

    def _off(self, c: dict) -> bool:
        for _ in range(OFF_RETRY):
            try:
                if self._write(c["plc"], c["device"], 0) is None:
                    return True
            except Exception as e:  # noqa: BLE001 — 끄기는 끝까지 시도
                log.warning("끄기 실패 %s: %s", c["id"], e)
            time.sleep(0.25)
        log.error("버튼 %s(%s %s)를 끄지 못함 — PLC에서 확인", c["id"], c["plc"], c["device"])
        return False

    def press(self, cid: str, by: str = "panel") -> dict:
        if cid not in self.cmds:
            return {"ok": False, "msg": "없는 버튼"}
        c = self.cmds[cid]
        with self.lock:
            why = self.check(cid)
            if why:
                self._record(c, "blocked", why, by)
                return {"ok": False, "msg": why}
            self.busy[cid] = {"st": "sent", "t": time.time()}
            self._st = None
        threading.Thread(target=self._run, args=(c, by), name=f"cmd-{cid}", daemon=True).start()
        return {"ok": True, "msg": "보냄"}

    def _run(self, c: dict, by: str) -> None:
        cid, res, msg = c["id"], "failed", ""
        try:
            eng = self.line.plcs[c["plc"]].engine
            err = self._write(c["plc"], c["device"], 1)
            if err:
                msg = f"쓰기 실패: {err}"
                return
            rev = eng.snapshot.revision          # 쓴 뒤의 읽기부터 본다 (쓰기 전에 읽은 0을 '받음'으로 보지 않게)
            with self.lock:
                self.busy[cid]["st"] = "run"
            if c.get("kind") == "robot":
                end = time.time() + float(c.get("ack_s", ROBOT_ACK_S))
                while time.time() < end:
                    snap = eng.wait_for(rev, 0.3)
                    if snap.revision <= rev:
                        continue
                    rev = snap.revision
                    if self._bit(c["plc"], c["device"]) == 0:
                        res, msg = "done", "받음"
                        return
                msg = "로봇이 안 받음 (로봇 프로그램 · 수동 권한 확인)"
            else:
                time.sleep(int(c.get("pulse_ms", 500)) / 1000)
                res, msg = "done", "보냄"
        except Exception as e:  # noqa: BLE001
            msg = f"오류: {e}"
        finally:
            off = self._off(c)
            if not off:
                res, msg = "failed", "끄기 실패 — PLC 확인"
            with self.lock:
                self.busy.pop(cid, None)
                self.last[cid] = {"res": res, "msg": msg, "t": time.time()}
                self._st = None
            self._record(c, res, msg, by)

    def _record(self, c: dict, res: str, msg: str, by: str) -> None:
        row = {"t": datetime.now().isoformat(timespec="milliseconds"), "id": c["id"], "plc": c["plc"], "device": c["device"],
               "label": c.get("label", ""), "res": res, "msg": msg, "by": by}
        log.info("버튼 %s %s %s: %s %s", c["id"], c["plc"], c["device"], res, msg)
        try:
            with open(self.log_dir / f"panel-{datetime.now():%Y%m%d}.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        except OSError as e:          # 기록 실패는 버튼 동작을 막지 않는다
            log.warning("기록 실패: %s", e)

    # ---- 시작 · 끝 ------------------------------------------------------------------------------------
    def start(self) -> None:
        self.line.start()
        self.stations.start()

    def stop(self) -> None:
        for cid in list(self.busy):       # 끝나는 중에 켜져 있던 버튼은 끈다
            self._off(self.cmds[cid])
        self.stations.stop()
        self.line.stop()


LOCAL = ("127.0.0.1", "::1", "::ffff:127.0.0.1")


class Screens:
    """다른 패널(화면만)의 목록. 같은 라인 망이면 화면은 볼 수 있고, 버튼은 메인 패널에서 '허용'한 패널만 누른다.
    허용한 목록은 exe 옆 screens.json 에 남는다 (껐다 켜도 그대로)."""

    def __init__(self, path: Path, prefixes: list[str]):
        self.path, self.prefixes = path, prefixes
        self.lock = threading.Lock()
        self.seen: dict[str, float] = {}           # IP → 마지막으로 값(/api/state)을 물은 때
        try:
            self.ok = set(json.loads(path.read_text(encoding="utf-8")).get("ok", []))
        except Exception:  # noqa: BLE001 — 없으면 빈 목록
            self.ok = set()

    def on_net(self, ip: str) -> bool:
        return ip in LOCAL or any(ip.startswith(p) for p in self.prefixes)

    def poll(self, ip: str) -> None:
        with self.lock:
            self.seen[ip] = time.time()

    def ago(self, ip: str) -> float | None:
        t = self.seen.get(ip)
        return round(time.time() - t, 1) if t else None

    def allowed(self, ip: str) -> bool:
        return ip in LOCAL or ip in self.ok

    def set(self, ip: str, ok: bool) -> None:
        with self.lock:
            (self.ok.add if ok else self.ok.discard)(ip)
            self.path.write_text(json.dumps({"ok": sorted(self.ok)}, ensure_ascii=False), encoding="utf-8")
        logging.getLogger("panel").warning("화면 %s 버튼 %s", ip, "허용" if ok else "막음")

    def view(self) -> dict:
        now = time.time()
        with self.lock:
            live = {ip for ip, t in self.seen.items() if ip not in LOCAL and now - t < 30}
            return {"pending": sorted(live - self.ok), "ok": sorted(self.ok), "live": sorted(live)}


class Http(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, panel: Panel, static: Path, host: str, port: int, screens: Screens | None = None):
        self.panel, self.static = panel, static
        self.screens = screens or Screens(Path("screens.json"), [])
        self.quit = threading.Event()      # 화면의 '종료' 버튼 → __main__ 이 서버 · 화면을 닫는다
        self.last_poll = 0.0                # 화면이 마지막으로 /api/state 를 물은 때 (화면 지킴이)
        super().__init__((host, port), Handler)


class Handler(BaseHTTPRequestHandler):
    server: Http
    protocol_version = "HTTP/1.1"     # 연결을 다시 씀 (모든 응답에 Content-Length, 영상만 끝나면 닫음)
    timeout = 60                      # 쉬는 연결은 1분 뒤 닫음
    TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
             ".png": "image/png", ".webp": "image/webp", ".json": "application/json", ".svg": "image/svg+xml", ".woff2": "font/woff2"}

    def log_message(self, fmt, *args):  # 요청마다 찍지 않는다
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def _ip(self) -> str:
        return self.client_address[0]

    def do_GET(self):
        ip, sc = self._ip(), self.server.screens
        if not sc.on_net(ip):                               # 라인 망 밖은 아무것도 안 줌
            return self._send(403, b"forbidden", "text/plain")
        path = self.path.split("?")[0].split("#")[0]
        if path == "/api/state":
            sc.poll(ip)
            if ip in LOCAL:
                self.server.last_poll = time.time()         # 화면 지킴이는 메인 패널 자기 화면만 본다
            st = self.server.panel.state()
            st["me"] = {"local": ip in LOCAL, "ok": sc.allowed(ip), "ip": ip}
            if ip in LOCAL:
                st["screens"] = sc.view()
            return self._json(st)
        if path == "/api/hello":                            # 화면만 패널이 메인 패널을 찾을 때
            return self._json({"main": True, "ver": __version__})
        if path == "/api/seen":                             # 화면만 패널: 내 화면이 마지막으로 값을 물은 뒤 몇 초
            return self._json({"ago": sc.ago(ip)})
        if path.startswith("/api/station/") and path.endswith("/cam.mjpg"):   # 영상: 카메라마다 중계 연결 하나를 화면들이 나눠 씀
            self.close_connection = True                     # 끝 없는 응답 → 이 연결은 영상 전용
            return self._mjpg(path.split("/")[3])
        if path.startswith("/api/station/"):            # 스테이션 중계에서 받은 사진 · 로봇 위치 (읽기만)
            parts = path.split("/")
            got = self.server.panel.stations.get(parts[3], parts[4]) if len(parts) == 5 else None
            return self._send(200, *got) if got else self._send(404, b"no data", "text/plain")
        if path == "/api/config":
            p = self.server.panel
            return self._json({"cmds": {k: {x: c.get(x) for x in ("label", "page", "plc", "device", "kind", "hold")} for k, c in p.cmds.items()},
                               "ver": __version__})
        rel = "index.html" if path in ("/", "") else path.lstrip("/")
        f = (self.server.static / rel).resolve()
        if self.server.static.resolve() not in f.parents and f != self.server.static.resolve() or not f.is_file():
            return self._send(404, b"not found", "text/plain")
        stt = f.stat()
        tag = f'"{stt.st_mtime_ns:x}-{stt.st_size:x}"'
        if self.headers.get("If-None-Match") == tag:
            self.send_response(304)
            self.send_header("ETag", tag)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body = f.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", self.TYPES.get(f.suffix, "application/octet-stream"))
        self.send_header("Cache-Control", "no-cache")      # 쓰기 전에 매번 바뀌었는지 물음
        self.send_header("ETag", tag)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _mjpg(self, name: str) -> None:
        st = self.server.panel.stations
        feed = st.feed(name)
        if feed is None:
            return self._send(404, b"no stream", "text/plain")
        gap = 1.0 / max(0.5, float(st.video_fps))
        CRLF = bytes([13, 10])
        feed.join()
        head, seq, sent = False, 0, 0.0
        try:
            while True:
                with feed.cv:
                    feed.cv.wait_for(lambda: feed.seq != seq or not feed.alive, timeout=8)
                    if feed.seq == seq:
                        if not feed.alive:
                            break
                        continue
                wait = gap - (time.time() - sent)
                if wait > 0:
                    time.sleep(wait)                     # 1초 video_fps 장까지. 기다린 동안 온 것 중 최신을 보냄
                with feed.cv:
                    img, ctype, seq = feed.img, feed.ctype, feed.seq
                if not head:
                    self.send_response(200)
                    self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    head = True
                sent = time.time()
                self.wfile.write(b"--frame" + CRLF + b"Content-Type: " + ctype + CRLF + b"Content-Length: "
                                 + str(len(img)).encode() + CRLF + CRLF + img + CRLF)
                self.wfile.flush()
        except OSError:                                  # 화면이 칸을 닫음
            pass
        finally:
            feed.leave()
        if not head and feed.raw:                        # 길이 없는 옛 중계: 처음 방식대로 그대로 흘려보냄
            r = st.stream(name)
            if r is None:
                return self._send(404, b"no stream", "text/plain")
            try:
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.end_headers()
                while True:
                    chunk = r.read1(65536) if hasattr(r, "read1") else r.read(16384)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
            except OSError:
                pass
            finally:
                r.close()
        elif not head:
            self._send(404, b"no frame", "text/plain")

    def do_POST(self):
        path = self.path.split("?")[0]
        ip, sc = self._ip(), self.server.screens
        if not sc.on_net(ip):
            return self._json({"ok": False, "msg": "거부"}, 403)
        if not (path.startswith("/api/cmd/") or path == "/api/quit" or path.startswith("/api/screens/")):
            return self._json({"ok": False, "msg": "없는 주소"}, 404)
        if self.headers.get("X-Panel") != "1":           # 다른 사이트가 몰래 보내는 요청 막기 (브라우저는 이 헤더를 못 붙임)
            return self._json({"ok": False, "msg": "거부"}, 403)
        if path.startswith("/api/screens/"):             # /api/screens/allow/<ip> · /deny/<ip> : 메인 패널 화면에서만
            parts = path.split("/")
            if ip not in LOCAL or len(parts) != 5 or parts[3] not in ("allow", "deny"):
                return self._json({"ok": False, "msg": "메인 패널에서만"}, 403)
            sc.set(parts[4], parts[3] == "allow")
            return self._json({"ok": True, "msg": "허용" if parts[3] == "allow" else "막음"})
        if path == "/api/quit" and ip not in LOCAL:
            return self._json({"ok": False, "msg": "메인 패널은 여기서 못 끔"}, 403)
        if path.startswith("/api/cmd/") and not sc.allowed(ip):
            return self._json({"ok": False, "msg": "메인 패널에서 이 화면을 허용해야 버튼이 됨"})
        if path == "/api/quit":
            self._json({"ok": True, "msg": "패널 끔 (라인은 그대로)"})
            self.server.quit.set()
            return
        cid = path.rsplit("/", 1)[1]
        self._json(self.server.panel.press(cid, by="panel" if ip in LOCAL else f"screen {ip}"))
