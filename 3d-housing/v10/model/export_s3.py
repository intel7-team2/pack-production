"""v7 자석 겹침 → 시안 3 (틈 줄이기) 출력용 STL (2026-12-11).

12-11 사용자 결정: 시안 3으로 진행 + 팀 의견 "짝 접점 탭 끝이 살짝 겹침" → 짝 자리를 0.35만 옮김(탭 끝 사이 0.7).
모양은 pack_v8.py 의 OPT["S3"] 그대로. 자세 · 묶음 · 자석 자리 출력 보정(5.9 → 30층)은 export_v7s2.py 와 같다.
  위 접점판(D) · 뚜껑 몸통(C)은 뒤집어, 본체(A) · 아래 접점판(B)은 그대로.

만드는 것
  1개씩      D_top_s3 · C_lid_s3 · A_body_s3 · B_bottom_s3
  2개씩      DB_plates_s3 (D 왼쪽 + B 오른쪽) · CA_lid_body_s3 (C 왼쪽 + A 오른쪽), 사이 10 mm
  4개 한 번에 ALL4_s3: 앞줄 D · B, 뒷줄 C · A (2 × 2, 사이 10 mm)

실행 (3d-housing/v10/model 에서):
    python export_s3.py [출력 폴더]    출력 폴더를 안 주면 model/out_print/s3 (git 에 올리지 않는 폴더)
"""
import json
import sys
from pathlib import Path

import cadquery as cq

import pack_model as b
import pack_top as t
import pack_v7 as v
import pack_v8 as x
import export_v7 as e
from build_viewer import estimate, hm

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "out_print" / "s3"
GAP = e.GAP
e.OUT = OUT
SEAT_PRINT = 5.9            # 자석 자리 (본체 · 뚜껑 모두): 층 경계 5.8 · 6.0 가운데 → 30층 = 6.0 으로 찍힘 (export_v7s2.py 와 같음)


def probe(shape, px, py, d=0.6):
    """출력 자세에서 (px, py)에 가는 기둥을 세워 남은 살의 z 범위. 살이 없으면 None."""
    x0, y0, z0, x1, y1, z1 = e.bounds(shape)
    pin = cq.Workplane("XY").circle(d / 2).extrude(z1 - z0 + 2).translate((px, py, z0 - 1))
    cut = pin.intersect(cq.Workplane(obj=shape))
    if not cut.vals() or cut.val().Volume() < 1e-6:
        return None
    bb = cut.val().BoundingBox()
    return round(bb.zmin, 3), round(bb.zmax, 3)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    o = x.OPT["S3"]
    design = (v.MAG_BODY_SEAT_S2, v.MAG_LID_SEAT_S2, v.MAG_PILOT_S2)
    v.MAG_PILOT_S2 = round(v.MAG_LID_SEAT_S2 + v.MAG_PILOT_S2 - SEAT_PRINT, 3)       # 뚜껑 밑구멍 바닥 높이는 그대로
    v.MAG_LID_SEAT_S2 = SEAT_PRINT
    v.MAG_BODY_SEAT_S2 = SEAT_PRINT
    shapes = {
        "D_top_s3": (x.top8(o), True, "① 위 접점판 · 뒤집어 출력 (겉면이 베드)"),
        "C_lid_s3": (x.lid8(o), True, f"② 뚜껑 몸통 · 뒤집어 출력 (윗면이 베드) · 자석 자리 {SEAT_PRINT} (30층 = 6.0, 설계 {design[1]})"),
        "A_body_s3": (x.body8(o), False, f"③ 본체 · 그대로 (밑면이 베드) · 자석 자리 {SEAT_PRINT} (30층 = 6.0, 설계 {design[0]})"),
        "B_bottom_s3": (x.bottom8(o), False, "④ 아래 접점판 · 그대로 (밑면이 베드)"),
    }
    bed, report = {}, {}
    for name, (wp, fl, note) in shapes.items():
        pw = e.to_bed(e.flip(wp) if fl else wp)
        bed[name] = pw
        path = e.export(pw, name)
        s = pw.val()
        g, m = estimate(s)
        r = e.check_stl(path)
        r.update(valid=bool(s.isValid()), solids=len(s.Solids()), brep_volume=round(s.Volume(), 1), est_g=round(g, 1), est_time=hm(m), note=note)
        report[name] = r
        print(name, r)

    # ── 출력 자세 형상에서 깊이 되읽기. 뒤집은 부품은 팩 좌표 (x, y) → (x, −y)
    sh, bot, top = x.pos8(o)
    D, C, A, B = (bed[k].val() for k in ("D_top_s3", "C_lid_s3", "A_body_s3", "B_bottom_s3"))
    tb, tt, cap, Hb = t.BOT_T, b.TOP_T, b.LID_CAP, v.H7["BODY_H"]
    dq, gd, rd, lt = o["depth"], o["well"][2], o["relief"][2], o["ledge"]
    want = {   # 이름: (부품, x, y, 0 = zmin / 1 = zmax / None = 살 없음, 기대값)
        "아래판 칸 바닥 (A 자리 가운데)": (B, bot["A"][0], bot["A"][1], 1, tb - dq),
        "아래판 칸 바닥 (C 자리 가운데)": (B, bot["C"][0], bot["C"][1], 1, tb - dq),
        "아래판 납땜 자리 바닥 (위)": (B, 0, b.h, 1, tb - dq - gd),
        "아래판 납땜 자리 바닥 (아래)": (B, 0, -b.h, 1, tb - dq - gd),
        "아래판 핀 끝 (26.5, 0)": (B, 26.5, 0, 1, tb + t.PIN_H),
        "아래판 핀 끝 (−22, 0)": (B, -22.0, 0, 1, tb + t.PIN_H),
        "위판 칸 바닥 (B 자리 가운데)": (D, top["B"][0], -top["B"][1], 1, tt - dq),
        "위판 칸 바닥 (A 자리, 측정 구멍 옆)": (D, -19.0, -8.0, 1, tt - dq),
        "위판 납땜 자리 바닥": (D, b.h, 0, 1, tt - dq - gd),
        "위판 핀 끝 (0, 26.5)": (D, 0, -26.5, 1, tt + t.PIN_H),
        "본체 맞은편 홈 (위)": (A, 0, b.h, 0, rd),
        "본체 맞은편 홈 (아래)": (A, 0, -b.h, 0, rd),
        "본체 턱 두께": (A, -b.h + 7.0, b.h, 1, lt),
        "본체 핀 구멍 (26.5, 0)": (A, 26.5, 0, 0, t.PIN_HOLE_D),
        "본체 핀 구멍 (−22, 0)": (A, -22.0, 0, 0, t.PIN_HOLE_D),
        "뚜껑 맞은편 홈": (C, b.h, 0, 0, rd),
        "뚜껑 턱 두께": (C, -b.h + 7.0, -b.h, 1, lt),
        "뚜껑 핀 구멍 (0, 26.5)": (C, 0, -26.5, 0, t.PIN_HOLE_D),
    }
    for i, (px, py) in enumerate(x.BOT_SCREWS8):
        want[f"아래판 나사 구멍 ({px:+.0f}, {py:+.0f})"] = (B, px, py, None, None)
        want[f"본체 아래 밑구멍 ({px:+.0f}, {py:+.0f})"] = (A, px, py, 0, b.SCREW_DEPTH)
    for px, py in x.TOP_SCREWS8:
        want[f"위판 나사 구멍 ({px:+.1f}, {py:+.1f})"] = (D, px, -py, None, None)
        want[f"뚜껑 위 밑구멍 ({px:+.1f}, {py:+.1f})"] = (C, px, -py, 0, v.TOP_PILOT7)
    for px, py in b.CORNERS:
        want[f"본체 자석 자리 ({px:+.1f}, {py:+.1f})"] = (A, px + 3.0 * (1 if px < 0 else -1), py, 1, Hb - SEAT_PRINT)
        want[f"뚜껑 자석 자리 ({px:+.1f}, {py:+.1f})"] = (C, px + 3.0 * (1 if px < 0 else -1), -py, 1, cap - SEAT_PRINT)
        want[f"뚜껑 모서리 나사 사이 살 ({px:+.1f}, {py:+.1f})"] = (C, px, -py, 1, v.TOP_PILOT7 + round(cap - v.TOP_PILOT7 - SEAT_PRINT - v.MAG_PILOT_S2, 3))
    meas, bad = {}, []
    for k, (shp, px, py, which, exp) in want.items():
        got = probe(shp, px, py)
        val = None if got is None else got[which] if which is not None else got
        ok = (got is None) if which is None else (got is not None and abs(val - exp) < 0.02)
        meas[k] = dict(got=val, want=exp, ok=ok)
        print(("  OK " if ok else "  !! ") + k, val, "기대", exp)
        if not ok:
            bad.append(k)
    report["_probe"] = meas
    report["_design"] = dict(option="S3", stack=x.stack("S3"), seat=x.SEAT8, tab_slot=x.TABW8, pair_shift=sh, bot_pos=bot, top_pos=top,
                             top_screws=x.TOP_SCREWS8, bot_screws=x.BOT_SCREWS8, bot_pins=x.BOT_PINS8, mouth=x.MOUTH,
                             mag_seat_design=design[:2], mag_seat_print=SEAT_PRINT, lid_mag_pilot_print=v.MAG_PILOT_S2)
    assert not bad, bad

    def place(name, cx_, cy_):
        w = bed[name]
        x0, y0, _, x1, y1, _ = e.bounds(w.val())
        return w.translate((cx_ - (x0 + x1) / 2, cy_ - (y0 + y1) / 2, 0))

    half = b.BODY / 2 + GAP / 2
    groups = {
        "DB_plates_s3": ([("D_top_s3", -half, 0), ("B_bottom_s3", half, 0)], "D (왼쪽) + B (오른쪽), 사이 10 mm"),
        "CA_lid_body_s3": ([("C_lid_s3", -half, 0), ("A_body_s3", half, 0)], "C (왼쪽) + A (오른쪽), 사이 10 mm"),
        "ALL4_s3": ([("D_top_s3", -half, -half), ("B_bottom_s3", half, -half), ("C_lid_s3", -half, half), ("A_body_s3", half, half)],
                    "앞줄 D (왼쪽) · B (오른쪽), 뒷줄 C (왼쪽) · A (오른쪽), 사이 10 mm"),
    }
    for name, (parts, note) in groups.items():
        both = None
        for pn, px, py in parts:
            w = place(pn, px, py)
            both = w if both is None else both.union(w)
        path = e.export(both, name)
        r = e.check_stl(path)
        vol = sum(report[pn]["volume"] for pn, _, _ in parts)
        r.update(valid=bool(both.val().isValid()), note=note, parts=[pn for pn, _, _ in parts], volume_sum_parts=round(vol, 1))
        assert abs(r["volume"] - vol) < max(1.0, vol * 5e-5), (name, r["volume"], vol)
        report[name] = r
        print(name, r)

    for k, r in report.items():
        if "size" in r:
            r["fits_bed"] = all(a <= c for a, c in zip(r["size"], e.BED))
            assert r["fits_bed"] and r["open_edges"] == 0 and r["over_edges"] == 0 and r["flipped"] == 0, (k, r)
            if "solids" in r:
                assert r["solids"] == 1 and r["valid"], (k, r)
    (OUT / "models.json").write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("done", OUT)
