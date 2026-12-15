"""R1 셀 QR 스캔 스테이션 (docs/process.md "셀 ID 확인: R1 스캔 스테이션")

카메라(RealSense D435 RGB 또는 USB 웹캠)를 계속 디코딩하는 스레드를 띄우고,
R1이 셀을 카메라 앞에서 돌리는 동안 읽힌 QR을 받아 판정한다.

라벨 (12/14): 셀마다 1.5 cm QR 2장 (옆면 앞·뒤, 같은 ID). 내용은 run 16의 2A cell_id (예: R0016-001186).
라벨 위쪽 = + 극. 그래서 QR이 바로 서 있으면 + 극이 위, 뒤집혀 있으면 - 극이 위.

판정 (삽입 전)
  ok                 등록된 ID, 방향이 트레이와 같음, 이번 트레이 적재에서 처음 읽은 셀
  no_read            제한 시간 안에 못 읽음 -> 미판독 트레이
  unknown_cell       등록 목록(cell_ids_detail.csv)에 없는 ID -> NG 트레이
  duplicate          이번 트레이 적재에서 이미 팩에 넣은 ID (라벨 중복·같은 셀 재투입) -> NG 트레이
  wrong_orientation  QR 방향이 트레이 방향과 다름 -> NG 트레이

실행
  python cell_scan.py check                  # 라벨 붙인 셀 확인: 32셀 x 앞·뒤 라벨이 모두 읽히는지, 방향이 맞는지
  python cell_scan.py check --cam 1          # 다른 카메라 번호
  python cell_scan.py check --realsense      # pyrealsense2로 D435 RGB 직접 (OpenCV로 안 열릴 때)
  python cell_scan.py live                   # 읽히는 ID·모듈 px·방향만 계속 표시 (거리·조명 맞추기)
  python cell_scan.py register > ../qr/register_events.json
                                             # battery-db 등록 이벤트(phys_cell.registered) 32건, POST /events 본문
                                             #   (--spool: logs/r1_events.jsonl에 덧붙여 허브로)

필요: pip install zxing-cpp opencv-python numpy   (D435 직접: pip install pyrealsense2)
등록 목록: ../qr/cell_ids_detail.csv (qr/get_cells.ps1이 만든 것, side·tray_pos 열)
"""
import argparse
import csv
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
import zxingcpp

HERE = Path(__file__).resolve().parent
REGISTRY = HERE.parent / "qr" / "cell_ids_detail.csv"

ORIENT = {"+": 1, "-": 2}     # battery-db 코드: 1 = + 극 위, 2 = - 극 위 (tray.loaded / pack.cell_placed orientation)


# ======================================================== 등록 목록
def load_registry(path=REGISTRY):
    """{cell_id: "+" 또는 "-"}. side 열이 없으면 방향은 None (방향 판정 안 함)"""
    if not path.exists():
        raise FileNotFoundError(f"{path} 없음 - qr/get_cells.ps1로 먼저 만드세요")
    with path.open(encoding="utf-8-sig", newline="") as f:
        return {r["cell_id"]: (r.get("side") or None) for r in csv.DictReader(f) if r.get("cell_id")}


# ======================================================== 판독
@dataclass
class Hit:
    text: str
    pole_up: str          # "+" = 라벨 위쪽(+ 극)이 화면 위, "-" = 뒤집힘, "?" = 옆으로 누움
    module_px: float      # QR 한 칸이 화면에서 몇 px (3 이상 안정)
    t: float              # time.monotonic()
    center: tuple = (0, 0)
    stage: str = "full"   # full / track / zoom


def pole_from_rotation(rot):
    a = rot % 360
    if a <= 45 or a >= 315:
        return "+"
    if 135 <= a <= 225:
        return "-"
    return "?"


def _decode(gray):
    try:
        return zxingcpp.read_barcodes(gray, formats=zxingcpp.BarcodeFormat.QRCode)
    except (AttributeError, TypeError):
        return zxingcpp.read_barcodes(gray)


def _hits(gray, ox=0, oy=0, scale=1.0, stage="full"):
    out = []
    for r in _decode(gray):
        if not getattr(r, "valid", True) or not r.text:
            continue
        p = r.position
        pts = np.array([[p.top_left.x, p.top_left.y], [p.top_right.x, p.top_right.y],
                        [p.bottom_right.x, p.bottom_right.y], [p.bottom_left.x, p.bottom_left.y]], float)
        side = np.mean([np.linalg.norm(pts[i] - pts[(i + 1) % 4]) for i in range(4)]) / scale
        n = _modules_guess(r.text)
        cx, cy = pts.mean(axis=0) / scale + (ox, oy)
        rot = r.orientation if hasattr(r, "orientation") else getattr(r, "rotation", 0)
        out.append(Hit(r.text, pole_from_rotation(rot), side / n, time.monotonic(), (int(cx), int(cy)), stage))
    return out


def _modules_guess(text):
    """make_cell_qr.py와 같은 설정(M 이상, 짧은 ID)이면 버전 1(21칸). 긴 문자열이면 버전 2(25칸)"""
    return 21 if len(text) <= 14 else 25


def decode_frame(gray, last=None):
    """전체 -> (최근 위치 주변 2배) -> 가운데 2배 순서로 찾는다. 작은 라벨용"""
    hits = _hits(gray)
    if hits:
        return hits
    h, w = gray.shape
    boxes = []
    if last is not None:
        cx, cy = last
        boxes.append(("track", cx - w // 6, cy - h // 6, w // 3, h // 3))
    boxes.append(("zoom", w // 4, h // 4, w // 2, h // 2))
    for stage, x, y, bw, bh in boxes:
        x, y = max(0, x), max(0, y)
        crop = gray[y:y + bh, x:x + bw]
        if crop.size == 0:
            continue
        big = cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        big = cv2.addWeighted(big, 1.6, cv2.GaussianBlur(big, (0, 0), 2), -0.6, 0)   # 약한 샤프닝
        hits = _hits(big, x, y, 2.0, stage)
        if hits:
            return hits
    return []


# ======================================================== 카메라
class Camera:
    def __init__(self, cam=0, realsense=False, width=1920, height=1080):
        self.rs = None
        if realsense:
            import pyrealsense2 as rs
            self.rs = rs.pipeline()
            cfg = rs.config()
            cfg.enable_stream(rs.stream.color, width, height, rs.format.bgr8, 30)
            self.rs.start(cfg)
        else:
            self.cap = cv2.VideoCapture(cam, cv2.CAP_DSHOW) if hasattr(cv2, "CAP_DSHOW") else cv2.VideoCapture(cam)
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            if not self.cap.isOpened():
                raise RuntimeError(f"카메라 {cam} 열기 실패 (--cam 번호, 또는 --realsense)")

    def read(self):
        if self.rs:
            f = self.rs.wait_for_frames(1000).get_color_frame()
            return np.asanyarray(f.get_data()) if f else None
        ok, frame = self.cap.read()
        return frame if ok else None

    def close(self):
        if self.rs:
            self.rs.stop()
        else:
            self.cap.release()


class CellScanner:
    """카메라를 계속 디코딩한다. R1은 begin() -> (셀 회전) -> poll()/wait() 로 쓴다."""

    def __init__(self, camera, registry=None):
        self.camera = camera
        self.registry = registry if registry is not None else load_registry()
        self.lock = threading.Lock()
        self.hits = []            # 최근 판독 (최대 200개)
        self.frame = None         # 화면 표시용 마지막 프레임
        self.fps = 0.0
        self.running = False
        self._last_pos = None
        self._last_pos_t = 0.0

    def start(self):
        self.running = True
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()
        return self

    def stop(self):
        self.running = False
        self.thread.join(timeout=2)
        self.camera.close()

    def _loop(self):
        n, t0 = 0, time.monotonic()
        while self.running:
            frame = self.camera.read()
            if frame is None:
                time.sleep(0.01)
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            last = self._last_pos if time.monotonic() - self._last_pos_t < 1.5 else None
            hits = decode_frame(gray, last)
            with self.lock:
                self.frame = frame
                if hits:
                    self.hits = (self.hits + hits)[-200:]
                    self._last_pos, self._last_pos_t = hits[0].center, hits[0].t
            n += 1
            if n % 15 == 0:
                now = time.monotonic()
                self.fps, t0 = 15 / (now - t0), now

    # ---- R1용
    def begin(self):
        """셀을 카메라 앞에 가져오기 직전에 부른다. 이 시각 뒤의 판독만 본다"""
        self.t_begin = time.monotonic()

    def poll(self):
        """begin() 뒤 처음 읽힌 것 (없으면 None). 회전하는 동안 단계마다 불러 읽히면 바로 멈춘다"""
        with self.lock:
            for h in self.hits:
                if h.t >= self.t_begin:
                    return h
        return None

    def wait(self, timeout):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            h = self.poll()
            if h:
                return h
            time.sleep(0.02)
        return None


# ======================================================== 판정
@dataclass
class Verdict:
    status: str                       # ok / no_read / unknown_cell / duplicate / wrong_orientation
    cell_id: str | None = None
    pole_up: str | None = None
    module_px: float | None = None
    attempts: int = 1

    @property
    def ok(self):
        return self.status == "ok"


@dataclass
class Judge:
    """판정 규칙. placed = 이번 트레이 적재(교체 확인) 뒤 팩에 넣은 실물 셀 ID"""
    registry: dict
    placed: set = field(default_factory=set)

    def judge(self, hit, tray, attempts=1):
        if hit is None:
            return Verdict("no_read", attempts=attempts)
        v = Verdict("ok", hit.text, hit.pole_up, round(hit.module_px, 1), attempts)
        if hit.text not in self.registry:
            v.status = "unknown_cell"
        elif hit.text in self.placed:
            v.status = "duplicate"
        elif hit.pole_up in ("+", "-") and hit.pole_up != tray:
            v.status = "wrong_orientation"
        # 옆으로 누운 QR("?")은 방향을 판단하지 않는다 (R1이 세워 들고 있으므로 거의 없음)
        return v

    def placed_ok(self, cell_id):
        self.placed.add(cell_id)

    def tray_refilled(self, tray):
        """트레이 교체 확인(HMI M220/M221): 그 트레이 셀은 다시 넣을 수 있다"""
        self.placed = {c for c in self.placed if self.registry.get(c) not in (tray, None)}


# ======================================================== 화면 (check / live)
def draw(frame, hits, now):
    for h in hits:
        if now - h.t > 0.5:
            continue
        color = (0, 200, 0) if h.module_px >= 3 else (0, 165, 255) if h.module_px >= 2 else (0, 0, 255)
        cv2.circle(frame, h.center, 40, color, 3)
        cv2.putText(frame, f"{h.text} {h.pole_up}up {h.module_px:.1f}px [{h.stage}]",
                    (h.center[0] - 120, h.center[1] - 50), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)


def run_check(scanner, registry, need_reads=2):
    """라벨 붙인 셀을 한 개씩 카메라 앞에서 천천히 돌린다. 앞·뒤 라벨이 각각 읽히면 완료.
    앞·뒤를 구분할 수 없으므로 '서로 떨어진 두 번의 판독(셀을 돌려서)'을 앞·뒤로 본다:
    한 번 읽힌 뒤 1초 이상 안 보이다가 다시 읽히면 두 번째 라벨로 센다."""
    seen = {c: [] for c in registry}       # cell_id -> 판독 구간 시작 시각들
    wrong = {}
    last_t = {}
    unknown = set()
    print("셀을 하나씩 카메라 앞에서 천천히 한 바퀴 돌리세요. q = 끝내기")
    while True:
        with scanner.lock:
            frame = None if scanner.frame is None else scanner.frame.copy()
            hits = list(scanner.hits[-20:])
        now = time.monotonic()
        for h in hits:
            if h.text not in registry:
                if h.text not in unknown:
                    unknown.add(h.text)
                    print(f"  목록에 없는 ID: {h.text}")
                continue
            if h.t > last_t.get(h.text, 0) + 1.0:          # 새 판독 구간
                seen[h.text].append(h.t)
                n = len(seen[h.text])
                side = registry[h.text]
                ok_dir = side is None or h.pole_up in ("?", side)
                if not ok_dir:
                    wrong[h.text] = h.pole_up
                print(f"  {h.text} ({side} 트레이) 판독 {n}회, {h.pole_up} 위, {h.module_px:.1f} px"
                      + ("" if ok_dir else "  <- 방향이 트레이와 다름 (라벨 위쪽 = + 극 확인)"))
            last_t[h.text] = max(last_t.get(h.text, 0), h.t)
        if frame is not None:
            draw(frame, hits, now)
            done = sum(1 for c in seen if len(seen[c]) >= need_reads)
            cv2.putText(frame, f"done {done}/{len(registry)}  fps {scanner.fps:.0f}", (20, 40),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 255, 255), 3)
            cv2.imshow("cell label check", cv2.resize(frame, None, fx=0.6, fy=0.6))
        if cv2.waitKey(30) & 0xFF == ord("q"):
            break
    cv2.destroyAllWindows()
    print("\n== 결과 ==")
    for side in ("+", "-", None):
        ids = [c for c in registry if registry[c] == side]
        if not ids:
            continue
        print(f"[{side or '?'} 트레이]")
        for c in ids:
            n = len(seen[c])
            mark = "OK " if n >= need_reads and c not in wrong else "-- "
            note = f"판독 구간 {n}" + (f", 방향 틀림({wrong[c]} 위)" if c in wrong else "")
            print(f"  {mark}{c}  {note}")
    missing = [c for c in registry if len(seen[c]) < need_reads]
    print(f"\n앞·뒤 모두 확인 {len(registry) - len(missing)}/{len(registry)}, 방향 틀림 {len(wrong)}, 목록 밖 {len(unknown)}")


def run_live(scanner):
    print("q = 끝내기")
    while True:
        with scanner.lock:
            frame = None if scanner.frame is None else scanner.frame.copy()
            hits = list(scanner.hits[-10:])
        if frame is not None:
            draw(frame, hits, time.monotonic())
            cv2.putText(frame, f"fps {scanner.fps:.0f}", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 255, 255), 3)
            cv2.imshow("cell scan live", cv2.resize(frame, None, fx=0.6, fy=0.6))
        if cv2.waitKey(30) & 0xFF == ord("q"):
            break
    cv2.destroyAllWindows()


def register_events(registry):
    """라벨 세트를 battery-db에 등록하는 POST /events 본문. 라벨 = run 16 cell_id (12/14)"""
    import json
    import uuid
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    ev = [{"event_id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"phys_cell.registered/{cid}")),   # 다시 올려도 같은 ID
           "source": "PACK", "station_code": "PACK-R1", "event_type": "phys_cell.registered",
           "entity_id": cid, "occurred_at": now,
           "payload": {"cell_id": cid, **({"orientation": ORIENT[side]} if side in ORIENT else {})}}
          for cid, side in registry.items()]
    return json.dumps({"events": ev}, ensure_ascii=False, indent=1)


def main():
    ap = argparse.ArgumentParser(description="R1 셀 QR 스캔 스테이션")
    ap.add_argument("mode", choices=["check", "live", "register"])
    ap.add_argument("--cam", type=int, default=0, help="OpenCV 카메라 번호")
    ap.add_argument("--realsense", action="store_true", help="pyrealsense2로 D435 RGB")
    ap.add_argument("--registry", type=Path, default=REGISTRY)
    ap.add_argument("--spool", type=Path, nargs="?", const=HERE / "logs" / "r1_events.jsonl",
                    help="register: 출력 대신 R1 이벤트 파일에 한 줄씩 덧붙임 (허브가 R1 보고로 DB에 보냄). "
                         "기본 logs/r1_events.jsonl. 같은 라벨은 같은 event_id라 여러 번 해도 된다")
    a = ap.parse_args()
    registry = load_registry(a.registry)
    if a.mode == "register":
        body = register_events(registry)
        if a.spool:
            import json
            events = json.loads(body)["events"]
            a.spool.parent.mkdir(parents=True, exist_ok=True)
            with a.spool.open("a", encoding="utf-8") as f:
                for e in events:
                    f.write(json.dumps(e, ensure_ascii=False) + "\n")
            print(f"{len(events)}건 -> {a.spool} (r1_qr_plc.py / r1.py --hub가 켜져 있으면 허브로 나간다)")
        else:
            print(body)
        return
    scanner = CellScanner(Camera(a.cam, a.realsense), registry).start()
    try:
        run_check(scanner, registry) if a.mode == "check" else run_live(scanner)
    finally:
        scanner.stop()


if __name__ == "__main__":
    main()
