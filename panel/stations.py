"""스테이션 중계(tools/station_share) 자동 찾기 + 받아 넘기기.

각 스테이션 PC의 중계는 :8590 에서 /health · /cam.jpg · /robot.json 을 연다 (읽기 전용, 패널 PC만 받음).
패널은 라인 망(PLC와 같은 192.168.3.x)을 1분마다 훑어 중계를 찾고, 이름(V1 · V2 · R1 · R2 · R3)으로 기억한다.
화면은 패널 서버를 통해서만 받는다 → 브라우저가 다른 PC에 직접 붙지 않음. 사진을 언제 받을지는 shots.py 가 정한다 (판정 순간 한 장).
중계가 없거나 꺼져 있으면 그 칸만 비고, 패널 · 라인은 그대로 돈다.

panel.toml (없어도 됨):
    [stations]
    port = 8590
    scan = ["192.168.3."]     # 훑을 앞자리. 기본: PLC 주소의 앞 세 자리
    fixed = { V1 = "192.168.3.21" }   # 찾기 대신 고정 (보통 필요 없음)
"""
from __future__ import annotations

import json
import logging
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

log = logging.getLogger("panel.stations")
# 윈도우 인터넷 옵션의 프록시를 타지 않게 (라인 망 PC끼리 바로). 패널 PC에 프록시가 잡혀 있으면 포트는 열려도 요청이 못 감
OPEN = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
_said: set = set()


def _once(key: str, msg: str, *args) -> None:
    if key not in _said:
        _said.add(key)
        log.warning(msg, *args)

SCAN_EVERY_S = 60.0
CHECK_EVERY_S = 10.0
CONNECT_S = 0.3
FETCH_S = 1.5
CACHE_S = {"cam.jpg": 0.08, "robot.json": 0.15}


def _health(base: str, timeout: float) -> dict | None:
    try:
        with OPEN(base + "/health", timeout=timeout) as r:
            d = json.loads(r.read(65536).decode("utf-8"))
        return d if isinstance(d, dict) and d.get("name") else None
    except urllib.error.HTTPError as e:   # 403 = 중계의 --allow 에 이 패널 PC IP가 없음
        _once(f"{base}{e.code}", "스테이션 중계 %s 거절 %s%s", base, e.code, " (중계 --allow에 패널 PC IP 넣기)" if e.code == 403 else "")
    except Exception as e:  # noqa: BLE001
        _once(f"{base}{type(e).__name__}", "스테이션 중계 %s 응답 없음: %s", base, e)
    return None


def _port_open(ip: str, port: int) -> bool:
    try:
        with socket.create_connection((ip, port), timeout=CONNECT_S):
            return True
    except OSError:
        return False


def _info(h: dict) -> dict:
    """중계 /health → 카메라 · 로봇 이름 목록. 새 중계는 cams · robots, 옛 중계(하나짜리)는 중계 이름이 곧 카메라 · 로봇 이름."""
    name = str(h["name"]).upper()
    if "cams" in h or "robots" in h:
        return {"new": True, "cams": [c.upper() for c in h.get("cams") or {}], "robots": [r.upper() for r in h.get("robots") or {}]}
    return {"new": False, "cams": [name] if "cam" in h else [], "robots": [name] if "robot" in h else []}


class Stations:
    def __init__(self, cfg: dict, plc_hosts: list[str]):
        c = cfg.get("stations", {}) if cfg else {}
        self.port = int(c.get("port", 8590))
        prefixes = c.get("scan") or sorted({h.rsplit(".", 1)[0] + "." for h in plc_hosts if h.count(".") == 3})
        self.prefixes = [p if p.endswith(".") else p + "." for p in prefixes]
        self.hosts = list(c.get("hosts", []))        # 시험용: 훑지 않고 이 주소들만 ("127.0.0.1:18590")
        self.fixed = {k.upper(): v for k, v in (c.get("fixed") or {}).items()}
        self.found: dict[str, dict] = {}             # 이름 → {"base", "ok", "seen", "cam", "robot"}
        self.cache: dict[tuple, tuple] = {}
        self.lock = threading.Lock()
        self._stop, self._wake = threading.Event(), threading.Event()      # _wake: 중계가 대답을 안 했다 → 10초를 기다리지 않고 바로 살펴본다
        self.enabled = c.get("enabled", True)

    # ---- 찾기 ----
    def _candidates(self) -> list[str]:
        if self.hosts:
            return ["http://" + h for h in self.hosts]
        out = [f"http://{ip}:{self.port}" for ip in self.fixed.values()]
        ips = [p + str(i) for p in self.prefixes for i in range(1, 255)]
        with ThreadPoolExecutor(max_workers=48) as ex:
            opened = [ip for ip, ok in zip(ips, ex.map(lambda ip: _port_open(ip, self.port), ips)) if ok]
        out += [f"http://{ip}:{self.port}" for ip in opened]
        return list(dict.fromkeys(out))

    def scan(self) -> None:
        for base in self._candidates():
            h = _health(base, FETCH_S)
            if not h:
                continue
            name = str(h["name"]).upper()
            with self.lock:
                old = self.found.get(name)
                info = _info(h)
                if not old or old["base"] != base or old["cams"] != info["cams"]:
                    log.warning("스테이션 중계 찾음: %s %s (카메라 %s · 로봇 %s)", name, base, info["cams"], info["robots"])
                self.found[name] = {"base": base, "ok": True, "seen": time.time(), **info}

    def check(self) -> None:
        with self.lock:
            items = list(self.found.items())
        for name, s in items:
            h = _health(s["base"], FETCH_S)
            with self.lock:
                s["ok"] = bool(h)
                if h:
                    s["seen"] = time.time()
                    s.update(_info(h))

    def _loop(self) -> None:
        last_scan = 0.0
        while not self._stop.is_set():
            try:
                if time.time() - last_scan > SCAN_EVERY_S:
                    self.scan()
                    last_scan = time.time()
                else:
                    self.check()
            except Exception as e:  # noqa: BLE001 — 찾기가 실패해도 패널은 계속
                log.warning("스테이션 찾기 오류: %s", e)
            self._wake.wait(CHECK_EVERY_S)
            self._wake.clear()
            self._stop.wait(0.5)

    def start(self) -> None:
        if self.enabled:
            threading.Thread(target=self._loop, name="stations", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    # ---- 화면에 넘기기 ----
    def status(self) -> dict:
        """화면용: 카메라 이름(V1 · QR · R2 · V2) · 로봇 이름(R1 · R2 · R3)마다 받을 수 있는지."""
        with self.lock:
            out = {"cams": {}, "robots": {}, "relays": {}}
            for n, s in self.found.items():
                out["relays"][n] = {"ok": s["ok"], "addr": s["base"].split("//", 1)[1]}
                for c in s["cams"]:
                    out["cams"][c] = {"ok": s["ok"] or out["cams"].get(c, {}).get("ok", False), "by": n}
                for r in s["robots"]:
                    out["robots"][r] = {"ok": s["ok"] or out["robots"].get(r, {}).get("ok", False), "by": n}
            return out

    def _where(self, kind: str, name: str, ext: str) -> str | None:
        """카메라 · 로봇 이름 → 그걸 가진 (살아 있는) 중계의 주소."""
        n = name.upper()
        with self.lock:
            for s in self.found.values():
                if s["ok"] and n in s[kind]:
                    if s["new"]:
                        return f"{s['base']}/{'cam' if kind == 'cams' else 'robot'}/{n}.{ext}"
                    return f"{s['base']}/{'cam' if kind == 'cams' else 'robot'}.{ext}"
        return None

    def do(self, name: str, act: str) -> tuple[bool, str]:
        """로봇 PC의 긴빠이모듈에 일을 시킨다 (긴급 정지 · 이어서). (됐나, 까닭)"""
        url = self._where("robots", name, "json")
        if not url:
            return False, "긴빠이모듈 연결 안 됨"
        base = url.split("/robot", 1)[0]
        rq = urllib.request.Request(f"{base}/do/{name}/{act}", data=b"", method="POST", headers={"X-Panel": "1"})
        try:
            with OPEN(rq, timeout=1.5 + (30 if act != "stop" else 12)) as r:
                d = json.loads(r.read(65536).decode("utf-8"))
            return bool(d.get("ok")), str(d.get("msg") or "")
        except urllib.error.HTTPError as e:
            return False, {403: "긴빠이모듈이 이 서버를 거절", 404: "긴빠이모듈에 없는 일", 405: "긴빠이모듈이 옛 판"}.get(e.code, f"HTTP {e.code}")
        except Exception as e:  # noqa: BLE001
            return False, f"긴빠이모듈 대답 없음 ({type(e).__name__})"

    def shot(self, name: str, after: str = "", wait: float = 0.0) -> tuple[bytes, str, str, dict | None] | None:
        """사진 한 장: (사진, 형식, 표시, 딸린 것 = QR 테두리 · 번호). after = 마지막으로 받은 사진의 표시.
        새 중계는 after 와 다른 사진이 생길 때까지 wait 초 기다렸다 답한다 (없으면 304). 옛 중계는 그냥 지금 사진을 준다 (표시 없음)."""
        url = self._where("cams", name, "jpg")
        if not url:
            return None
        url += "?" + urllib.parse.urlencode({"after": after, "wait": f"{wait:.1f}"})
        try:
            with OPEN(url, timeout=wait + FETCH_S) as r:
                body = r.read(4 * 1024 * 1024)
                try:
                    info = json.loads(r.headers.get("X-Shot-Info") or "null")
                except ValueError:
                    info = None
                return (body, r.headers.get("Content-Type", "image/jpeg"), r.headers.get("X-Shot-Key") or "", info) if body else None
        except urllib.error.HTTPError as e:
            if e.code not in (304, 404):              # 304 새 사진 없음 · 404 아직 한 장도 없음
                _once(f"{name}shot{e.code}", "스테이션 %s 사진 못 받음: HTTP %s", name, e.code)
        except Exception as e:  # noqa: BLE001 — 중계가 꺼짐
            self._wake.set()
            _once(f"{name}shot{type(e).__name__}", "스테이션 %s 사진 못 받음: %s", name, e)
        return None

    def get(self, name: str, what: str) -> tuple[bytes, str] | None:
        """what = cam.jpg | robot.json. 짧게 캐시해서 화면이 여러 번 물어도 중계에는 한 번만."""
        if what not in CACHE_S:
            return None
        url = self._where("cams" if what == "cam.jpg" else "robots", name, what.rsplit(".", 1)[1])
        if not url:
            return None
        key = (name.upper(), what)
        with self.lock:
            hit = self.cache.get(key)
            if hit and time.time() - hit[0] < CACHE_S[what]:
                return hit[1], hit[2]
        try:
            with OPEN(url, timeout=FETCH_S) as r:
                body, ctype = r.read(4 * 1024 * 1024), r.headers.get("Content-Type", "application/octet-stream")
        except Exception as e:  # noqa: BLE001 — 첫 사진은 중계가 막 가져오기 시작해 404일 수 있음
            if not hasattr(e, "code"):                # 답이 온 것(404 …)이 아니라 아예 안 닿음
                self._wake.set()
            _once(f"{name}{what}{getattr(e, 'code', type(e).__name__)}", "스테이션 %s %s 못 받음: %s", name, what, e)
            return None
        _once(f"{name}{what}ok", "스테이션 %s %s 받기 시작 (%d B)", name, what, len(body))
        with self.lock:
            self.cache[key] = (time.time(), body, ctype)
        return body, ctype
