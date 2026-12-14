"""셀 QR 판독 시험: 0.5 cm / 1 cm 라벨이 18650 셀에서 읽히는지 확인한다.

    py scan_test.py sim                 # 인쇄 전: 셀 곡면(지름 18.3 mm)에 붙였을 때 해상도·각도별 판독률 (시뮬레이션)
    py scan_test.py cam [--cam 0]       # 실물: 웹캠에 라벨 붙인 셀을 대고 실시간 판독률·모듈 크기(px) 확인
    py scan_test.py img 사진.jpg ...     # 실물: 폰·웹캠으로 찍은 사진(또는 폴더)에서 판독

판독은 zxing-cpp (R1 스캔 스테이션 권장, README 참고). QR 설정은 make_cell_qr.py와 같다 (여백 2모듈, 오류정정 M+boost).
필요: py -m pip install segno zxing-cpp opencv-python numpy

판단 기준 (경험값): QR 한 모듈이 카메라에서 2 px 이상이면 대체로 읽히고, 3 px 이상이면 안정적이다.
cam 모드 화면의 "mod" 값이 그 숫자다. 0.5 cm 라벨은 1 cm보다 모듈이 절반이라 카메라를 2배 가까이 대야 같은 px가 나온다.
"""
import argparse
import collections
import math
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import segno
import zxingcpp

BORDER = 2                 # make_cell_qr.py와 같게
ERROR = "m"
CELL_D_MM = 18.3           # 18650 지름 (필름 포함)
WRAP_GRAY = 70             # 셀 피복 색 (어두운 편으로 가정)
HERE = Path(__file__).parent


def qr_modules(data):
    q = segno.make(data, error=ERROR, micro=False, boost_error=True)
    return np.array(q.matrix, dtype=np.uint8), q.version


def expected_ids():
    f = HERE / "cell_ids.txt"
    if f.exists():
        return [s.strip() for s in f.read_text(encoding="ascii").splitlines() if s.strip()]
    return [f"P{n:03d}" for n in range(1, 25)]


def decode(gray):
    try:
        return zxingcpp.read_barcodes(gray, formats=zxingcpp.BarcodeFormat.QRCode)
    except (AttributeError, TypeError):
        return zxingcpp.read_barcodes(gray)


def rotation_of(r):
    return r.rotation if hasattr(r, "rotation") else getattr(r, "orientation", 0)


def pole_of(rot):
    """라벨 위쪽 = + 극. QR이 바로 서 있으면 + 극이 화면 위쪽."""
    a = rot % 360
    if a <= 45 or a >= 315:
        return "+ up"
    if 135 <= a <= 225:
        return "+ down"
    return "+ side"


# ---------------------------------------------------------------- sim
def render_on_cell(data, size_mm, px_per_mm, yaw_deg, roll_deg, blur_px, noise, rng):
    """라벨을 셀 곡면에 붙이고 정면 카메라(정사영)로 본 회색 이미지.
    셀 축 = 라벨 세로 방향 (라벨 위쪽이 + 극). 라벨 가로가 원통을 감싼다."""
    m, _ = qr_modules(data)
    m = np.pad(m, BORDER)
    n = m.shape[0]
    mod_mm = size_mm / n
    R = CELL_D_MM / 2
    yaw = math.radians(yaw_deg)                 # 라벨 중심이 카메라 정면에서 돌아간 각도
    pad_mm = 4.0
    W = int(round((CELL_D_MM + 2 * pad_mm) * px_per_mm))
    H = int(round((size_mm + 2 * pad_mm) * px_per_mm))
    # 출력 픽셀 중심의 mm 좌표
    xs = (np.arange(W) + 0.5) / px_per_mm - (CELL_D_MM / 2 + pad_mm)
    ys = (np.arange(H) + 0.5) / px_per_mm - (size_mm / 2 + pad_mm)
    X, Y = np.meshgrid(xs, ys)
    on_cell = np.abs(X) < R
    theta = np.arcsin(np.clip(X / R, -1, 1))
    s = R * (theta - yaw)                       # 라벨 중심에서 원통 표면을 따라 잰 가로 거리 (mm)
    u = np.floor((s + size_mm / 2) / mod_mm).astype(int)     # 모듈 열
    v = np.floor((Y + size_mm / 2) / mod_mm).astype(int)     # 모듈 행
    inside = on_cell & (u >= 0) & (u < n) & (v >= 0) & (v < n)
    img = np.full((H, W), 235.0)                # 배경 (흰 작업대)
    img[on_cell] = WRAP_GRAY
    lab = np.where(m[np.clip(v, 0, n - 1), np.clip(u, 0, n - 1)] == 1, 20.0, 240.0)
    img[inside] = lab[inside]
    shade = np.sqrt(np.clip(np.cos(theta), 0, 1))           # 가장자리로 갈수록 어두워짐
    img = np.where(on_cell, img * (0.55 + 0.45 * shade), img)
    # 위 계산은 픽셀 중심 한 점만 봐서 계단이 지므로, 4배로 그린 뒤 줄이는 대신 약하게 흐림을 기본으로 깐다
    img = cv2.GaussianBlur(img, (0, 0), 0.5 + blur_px)
    if roll_deg:
        M = cv2.getRotationMatrix2D((W / 2, H / 2), roll_deg, 1.0)
        img = cv2.warpAffine(img, M, (W, H), borderValue=235)
    img = img + rng.normal(0, noise, img.shape)
    return np.clip(img, 0, 255).astype(np.uint8)


def cmd_sim(a):
    rng = np.random.default_rng(1)
    ids = expected_ids()
    data = max(ids, key=len)                    # 가장 긴 ID (가장 빽빽한 QR)
    _, ver = qr_modules(data)
    n = 4 * ver + 17 + 2 * BORDER
    print(f"ID 예: {data}  QR 버전 {ver} ({4 * ver + 17}모듈 + 여백 {BORDER}x2 = {n})")
    print(f"셀 지름 {CELL_D_MM} mm, 시행 {a.trials}회/칸 (매번 roll ±{a.roll}°, 흐림 0~{a.blur} px, 잡음 σ{a.noise})")
    print(f"카메라 거리 추정: 가로 {a.cam_w}px, 수평 화각 {a.fov}° 기준\n")
    ppms = [3, 4, 5, 6, 8, 10, 12, 15, 20]
    yaws = [0, 20, 35]
    fov_mm_per_dist = 2 * math.tan(math.radians(a.fov / 2))
    for size in (10, 5):
        print(f"== {size / 10:g} x {size / 10:g} cm  (모듈 {size / n:.2f} mm)")
        print("  px/mm  모듈px  거리mm | " + " ".join(f"yaw{y:>3}°" for y in yaws))
        for ppm in ppms:
            row = []
            for yaw in yaws:
                ok = 0
                for _ in range(a.trials):
                    img = render_on_cell(data, size, ppm, yaw + rng.uniform(-3, 3),
                                         rng.uniform(-a.roll, a.roll), rng.uniform(0, a.blur), a.noise, rng)
                    ok += any(r.text == data for r in decode(img))
                row.append(ok / a.trials)
            dist = a.cam_w / ppm / fov_mm_per_dist
            print(f"  {ppm:5}  {size / n * ppm:5.1f}  {dist:6.0f} | " + " ".join(f"{r:7.0%}" for r in row))
        print()
    if a.save:
        out = HERE / "sim_samples"
        out.mkdir(exist_ok=True)
        for size in (10, 5):
            for ppm in (5, 10, 20):
                cv2.imwrite(str(out / f"sim_{size}mm_{ppm}ppm_yaw20.png"),
                            render_on_cell(data, size, ppm, 20, 5, 0.5, a.noise, rng))
        print(f"예시 이미지: {out}")
    print("yaw = 라벨이 카메라 정면에서 셀 둘레 방향으로 돌아간 각도. R1이 셀을 최대 90° 돌리며 읽으므로 0~35°면 충분히 지나간다.")
    print("거리mm = 그 px/mm가 나오는 카메라-셀 거리 (초점이 맞는다는 가정). 실물은 cam 모드로 확인.")


# ---------------------------------------------------------------- cam
def cmd_cam(a):
    ids = set(expected_ids())
    cap = cv2.VideoCapture(a.cam, cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, a.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, a.height)
    if not cap.isOpened():
        sys.exit(f"카메라 {a.cam}을 열 수 없음 (--cam 1 등으로 바꿔 보기)")
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"카메라 {a.cam}: {w}x{h}.  q 종료 / r 통계 초기화 / s 화면 저장")
    hist = collections.deque(maxlen=a.window)   # 최근 프레임별 읽힌 ID 집합
    seen = collections.Counter()
    t0, frames = time.time(), 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames += 1
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        res = decode(gray)
        got = set()
        for r in res:
            p = r.position
            pts = np.array([[p.top_left.x, p.top_left.y], [p.top_right.x, p.top_right.y],
                            [p.bottom_right.x, p.bottom_right.y], [p.bottom_left.x, p.bottom_left.y]], np.int32)
            side = np.mean([np.linalg.norm(pts[i] - pts[(i + 1) % 4]) for i in range(4)])
            _, ver = qr_modules(r.text)
            mod_px = side / (4 * ver + 17)
            known = r.text in ids
            color = (0, 200, 0) if known else (0, 0, 255)
            cv2.polylines(frame, [pts], True, color, 2)
            label = f"{r.text} mod {mod_px:.1f}px {pole_of(rotation_of(r))}" + ("" if known else " UNKNOWN")
            cv2.putText(frame, label, (int(pts[:, 0].min()), int(pts[:, 1].min()) - 8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
            got.add(r.text)
            seen[r.text] += 1
        hist.append(got)
        rate = sum(1 for g in hist if g) / len(hist)
        fps = frames / max(1e-6, time.time() - t0)
        cv2.putText(frame, f"read {rate:.0%} of last {len(hist)} frames  {fps:.0f} fps  ids seen {len(seen)}",
                    (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)
        cv2.imshow("cell QR scan test (q quit, r reset, s save)", frame)
        k = cv2.waitKey(1) & 0xFF
        if k == ord("q"):
            break
        if k == ord("r"):
            hist.clear(); seen.clear(); t0, frames = time.time(), 0
        if k == ord("s"):
            f = HERE / f"cam_{time.strftime('%H%M%S')}.png"
            cv2.imwrite(str(f), frame)
            print("저장:", f)
    cap.release()
    cv2.destroyAllWindows()
    print("읽힌 횟수:", dict(seen))


# ---------------------------------------------------------------- img
def cmd_img(a):
    ids = set(expected_ids())
    files = []
    for p in map(Path, a.paths):
        files += sorted(f for f in p.iterdir() if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".bmp")) if p.is_dir() else [p]
    for f in files:
        img = cv2.imdecode(np.fromfile(str(f), np.uint8), cv2.IMREAD_GRAYSCALE)   # 한글 경로도 되게
        if img is None:
            print(f"{f.name}: 이미지 아님"); continue
        res = decode(img)
        print(f"{f.name}: {len(res)}개")
        for r in res:
            p = r.position
            side = math.dist((p.top_left.x, p.top_left.y), (p.top_right.x, p.top_right.y))
            _, ver = qr_modules(r.text)
            print(f"   {r.text:<14} 모듈 {side / (4 * ver + 17):4.1f}px  {pole_of(rotation_of(r)):<6}"
                  + ("" if r.text in ids else "  (cell_ids.txt에 없음)"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sim", help="셀 곡면 시뮬레이션")
    s.add_argument("--trials", type=int, default=20)
    s.add_argument("--roll", type=float, default=15, help="화면 안 회전 ± 도")
    s.add_argument("--blur", type=float, default=1.0, help="초점 흐림 최대 (px)")
    s.add_argument("--noise", type=float, default=6.0, help="센서 잡음 σ (0~255)")
    s.add_argument("--cam-w", type=int, default=1920, help="거리 추정용 카메라 가로 px")
    s.add_argument("--fov", type=float, default=70, help="거리 추정용 수평 화각 (도)")
    s.add_argument("--save", action="store_true", help="sim_samples/에 예시 이미지 저장")
    c = sub.add_parser("cam", help="웹캠 실시간")
    c.add_argument("--cam", type=int, default=0)
    c.add_argument("--width", type=int, default=1920)
    c.add_argument("--height", type=int, default=1080)
    c.add_argument("--window", type=int, default=60, help="판독률 계산 프레임 수")
    i = sub.add_parser("img", help="사진 판독")
    i.add_argument("paths", nargs="+")
    a = ap.parse_args()
    {"sim": cmd_sim, "cam": cmd_cam, "img": cmd_img}[a.cmd](a)


if __name__ == "__main__":
    main()
