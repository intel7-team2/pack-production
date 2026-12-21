"""v10 3D 모델 내보내기: 부품별 STEP · 출력 자세 STL, 조립 STEP, 부품 그림, 목록.

실행 (3d-housing/v10/model 에서, CadQuery 2.8 이 있는 파이썬):
    python export_models.py
결과: ../out/
"""
import math
from pathlib import Path

import cadquery as cq
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.image as mpimg
from cadquery.vis import show

import pack_model as p
from build_viewer import estimate, hm

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "out"
BED = (200.0, 200.0, 185.0)            # Sindoh DP200 출력 범위 (mm)
plt.rcParams["font.family"] = "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False


def flip(wp):
    """윗면이 베드에 닿게 뒤집는다."""
    return wp.rotate((0, 0, 0), (1, 0, 0), 180)


def bounds(shape):
    """실제 형상 범위 (곡면 때문에 넉넉하게 잡히는 BoundingBox 대신 면을 잘게 나눠 잰다)."""
    v, _ = shape.tessellate(0.05)
    xs, ys, zs = [q.x for q in v], [q.y for q in v], [q.z for q in v]
    return min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)


def to_bed(wp):
    """가운데를 원점에, 밑면을 z = 0 에 둔다."""
    x0, y0, z0, x1, y1, z1 = bounds(wp.val())
    return wp.translate((-(x0 + x1) / 2, -(y0 + y1) / 2, -z0))


def asm_of(items, names_ok, title, explode=0.0):
    a = cq.Assembly(name=title)
    for it in items:
        if not names_ok(it):
            continue
        x, y, z = it["pos"]
        a.add(it["shape"], name=it["name"], loc=p.loc(x, y, z + it["ex"] * explode, it["rx"], it["rz"]),
              color=cq.Color(*it["color"], 1.0))
    return a


if __name__ == "__main__":
    items = p.placements(station=True)
    by = {it["name"]: it for it in items}

    # ───── 출력 부품: (폴더, 파일 이름, 형상(조립 자리), 출력 자세, 개수, 설명)
    parts = [
        ("팩", "01_위접점판", by["topplate"]["shape"], "flip", 1, "윗면(겉면)이 베드에 닿게"),
        ("팩", "02_뚜껑몸통", by["lid"]["shape"], "flip", 1, "윗면(턱 쪽)이 베드에 닿게"),
        ("팩", "03_본체", by["body"]["shape"], "as", 1, "밑면이 베드에 닿게"),
        ("팩", "04_아래접점판", by["deck"]["shape"], "as", 1, "밑면이 베드에 닿게"),
        ("팩", "05_바닥접시", by["base"]["shape"], "as", 1, "밑면이 베드에 닿게"),
        ("지그", "06_받침틀", by["guide"]["shape"], "as", 1, "밑면이 베드에 닿게, 알루미늄 판 1장당 1개"),
        ("안착대", "07_안착대", by["nest"]["shape"], "as", 1, "A · B 공통"),
        ("안착대", "08A_측정받침", by["post_P+"]["shape"], "as", 2, "안착대 A용, 2개"),
        ("안착대", "09B_날개받침_D", by["leafblock_P+"]["shape"], "as", 1, "안착대 B용, D(P+) 자리"),
        ("안착대", "09B_날개받침_C", by["leafblock_P-"]["shape"], "as", 1, "안착대 B용, C(P−) 자리"),
        ("시험조각", "00_시험조각", p.make_coupon(), "as", 1, "셀 구멍 · 자석 자리 · 접점 자리 · 탭 슬롯 맞춤 확인"),
    ]
    rows, renders = [], []
    for folder, name, wp, pose, qty, note in parts:
        d = OUT / folder
        d.mkdir(parents=True, exist_ok=True)
        cq.exporters.export(wp, str(d / f"{name}.step"))                     # CAD용 (조립 자세 그대로)
        pw = to_bed(flip(wp) if pose == "flip" else wp)
        cq.exporters.export(pw, str(d / f"{name}.stl"), tolerance=0.02, angularTolerance=0.1)
        s = pw.val()
        x0, y0, z0, x1, y1, z1 = bounds(s)
        sx, sy, sz = x1 - x0, y1 - y0, z1 - z0
        fits = sx <= BED[0] and sy <= BED[1] and sz <= BED[2]
        g, m = estimate(s)
        rows.append((folder, name, qty, f"{sx:.1f} × {sy:.1f} × {sz:.1f}", "됨" if fits else "안 됨",
                     s.isValid(), f"{g:.0f} g", hm(m), note))
        renders.append((f"{folder} · {name}" + (f" ×{qty}" if qty > 1 else ""), pw))
        print(f"{folder}/{name}: {sx:.1f}×{sy:.1f}×{sz:.1f}, valid={s.isValid()}, 베드 {'OK' if fits else 'X'}")

    # ───── 조립 STEP
    d = OUT / "조립"
    d.mkdir(parents=True, exist_ok=True)
    station = {"nest", "posts", "pins", "w_st", "leafblocks", "leafclips", "w_leaf"}
    jigs = {"jig", "guide", "jigpins"}
    pack_only = lambda it: it["group"] not in station | jigs
    asm_of(items, pack_only, "pack_4s_v10").export(str(d / "팩_전체.step"))
    asm_of(items, lambda it: it["group"] not in station, "pack_on_jig").export(str(d / "팩_지그위.step"))
    asm_of(items, lambda it: pack_only(it) or it["sc"] == "nest", "pack_station_A").export(str(d / "팩_안착대A.step"))
    asm_of(items, lambda it: pack_only(it) or it["sc"] == "leaf", "pack_station_B").export(str(d / "팩_안착대B.step"))

    # ───── 그림: 부품 한눈에 + 팩 분해도
    pic = OUT / "그림"
    pic.mkdir(parents=True, exist_ok=True)
    shots = []
    for title, pw in renders:
        x0, y0, z0, x1, y1, z1 = bounds(pw.val())
        c = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
        r = max(x1 - x0, y1 - y0, z1 - z0)
        path = pic / f"_{len(shots):02d}.png"
        a = cq.Assembly().add(pw, color=cq.Color(0.62, 0.68, 0.76, 1.0))
        show(a, screenshot=str(path), interact=False, width=700, height=560, trihedron=False, gradient=False,
             edges=False, position=(c[0] + r * 1.6, c[1] - r * 2.2, c[2] + r * 1.7), focus=c, viewup=(0, 0, 1),
             roll=0, elevation=0, azimuth=0, zoom=1.0 / (r * 0.85), orthographic=True)
        shots.append((title, path))
    cols = 4
    rws = math.ceil(len(shots) / cols)
    fig, axes = plt.subplots(rws, cols, figsize=(4.2 * cols, 3.6 * rws))
    for ax in axes.flat:
        ax.set_axis_off()
    for ax, (title, path) in zip(axes.flat, shots):
        ax.imshow(mpimg.imread(path))
        ax.set_title(title, fontsize=11)
    fig.suptitle(f"팩 하우징 {p.VERSION} 출력 부품 (출력 자세)", fontsize=15)
    fig.tight_layout()
    fig.savefig(pic / "부품_한눈에.png", dpi=110, facecolor="white")
    plt.close(fig)
    for _, path in shots:
        path.unlink()

    ex = asm_of(items, pack_only, "explode", explode=0.9)
    show(ex, screenshot=str(pic / "팩_분해도.png"), interact=False, width=900, height=1200, trihedron=False,
         gradient=False, edges=False, position=(200, -280, 330), focus=(0, 0, 128), viewup=(0, 0, 1),
         roll=0, elevation=0, azimuth=0, zoom=1.0 / 190, orthographic=True)

    # ───── 목록
    L = [f"# 팩 하우징 {p.VERSION} 3D 모델", "",
         "`model/export_models.py`가 만든 파일. 치수를 고치면 `model/pack_model.py` 맨 위 숫자를 바꾸고 다시 실행한다.", "",
         "- `.stl`: 출력 자세(베드에 닿는 면이 z = 0, 가운데 정렬). 3DWOX Desktop에 바로 불러온다.",
         "- `.step`: CAD용. 조립 자리 그대로라 조립 파일과 같은 좌표다.",
         f"- 출력 범위 기준: Sindoh DP200 {BED[0]:.0f} × {BED[1]:.0f} × {BED[2]:.0f} mm", "",
         "## 출력 부품", "",
         "| 폴더 | 파일 | 개수 | 크기 (mm) | 베드 | 형상 정상 | 무게 어림 | 시간 어림 | 비고 |",
         "|---|---|---|---|---|---|---|---|---|"]
    L += [f"| {a} | {b} | {c} | {s} | {f} | {'예' if v else '아니오'} | {g} | {t} | {n} |" for a, b, c, s, f, v, g, t, n in rows]
    L += ["", "무게 · 시간은 슬라이싱 전 어림(벽 1.2 · 채움 20%). 실제 값은 3DWOX Desktop에서 확인.", "",
          "## 조립 파일 (`조립/`)", "",
          "| 파일 | 들어 있는 것 |", "|---|---|",
          "| `팩_전체.step` | 팩 5부품 + 셀 · 접점 · 자석 · 나사 · 배선 |",
          "| `팩_지그위.step` | 팩 + 알루미늄 판 · 받침틀 · 고정 나사 |",
          "| `팩_안착대A.step` | 팩 + 안착대 + 측정 받침 2개 + 5201 스프링 접점 |",
          "| `팩_안착대B.step` | 팩 + 안착대 + 날개 받침 2개 + 판스프링 클립 |", "",
          "구매 부품(셀 · 접점 · 자석 · 나사 · 클립 · 전선)은 배치 · 간섭 확인용 참고 형상이다.", "",
          "## 그림 (`그림/`)", "",
          "- `부품_한눈에.png`: 출력 부품을 출력 자세로 본 모습",
          "- `팩_분해도.png`: 팩 분해도", ""]
    (OUT / "README.md").write_text("\n".join(L), encoding="utf-8")
    print("done")
