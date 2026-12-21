"""6셀 팩 (시안 3 개선 반영, pack_6s3.py) 출력용 STL (2026-12-11).

자세 · 자석 자리 출력 보정은 4셀 export_s3.py 와 같다: 위 접점판(D) · 뚜껑 몸통(C)은 뒤집어, 본체(A) · 아래 접점판(B)은 그대로,
자석 자리 5.9 (층 경계 5.8 · 6.0 가운데 → 30층 = 6.0).

만드는 것
  1개씩       D_top_6s3 · C_lid_6s3 · A_body_6s3 · B_bottom_6s3   (92 × 66)
  2개씩       DB_plates_6s3 (D 위 + B 아래) · CA_lid_body_6s3 (C 위 + A 아래), 사이 10 mm → 92 × 142
  4개 한 번에 ALL4_6s3: 92 × 66 네 개를 바람개비처럼 돌려 놓음 → 168 × 168 (2 × 2 로 놓으면 194로 판 200에 너무 빠듯)
              C (왼쪽 위, 가로) · A (오른쪽 위, 세로) · B (오른쪽 아래, 가로) · D (왼쪽 아래, 세로), 사이 10 mm

실행 (3d-housing/v10/model 에서):
    python export_6s3.py [출력 폴더]    출력 폴더를 안 주면 model/out_print/6s3 (git 에 올리지 않는 폴더)
"""
import json
import sys
from pathlib import Path

import cadquery as cq

import pack_model as b
import pack_top as t
import pack_v7 as v
import pack_6s3 as n
import export_v7 as e
from build_viewer import estimate, hm
from export_s3 import probe, SEAT_PRINT

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "out_print" / "6s3"
GAP = e.GAP
e.OUT = OUT
W, D = n.BX, n.BY                                       # 92 × 66
PW = (W + D + GAP) / 2                                  # 바람개비 반 폭 84
ALL4 = {   # 이름: (가운데 x, y, z 축 회전 °)
    "C_lid_6s3": (-(PW - W / 2), PW - D / 2, 0),
    "A_body_6s3": (PW - D / 2, PW - W / 2, 90),
    "B_bottom_6s3": (PW - W / 2, -(PW - D / 2), 0),
    "D_top_6s3": (-(PW - D / 2), -(PW - W / 2), 90),
}
PAIRS2 = {"DB_plates_6s3": {"D_top_6s3": (0, D / 2 + GAP / 2, 0), "B_bottom_6s3": (0, -(D / 2 + GAP / 2), 0)},
          "CA_lid_body_6s3": {"C_lid_6s3": (0, D / 2 + GAP / 2, 0), "A_body_6s3": (0, -(D / 2 + GAP / 2), 0)}}


def place(wp, cx_, cy_, rot):
    if rot:
        wp = wp.rotate((0, 0, 0), (0, 0, 1), rot)
    x0, y0, _, x1, y1, _ = e.bounds(wp.val())
    return wp.translate((cx_ - (x0 + x1) / 2, cy_ - (y0 + y1) / 2, 0))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    design = (v.MAG_BODY_SEAT_S2, v.MAG_LID_SEAT_S2, v.MAG_PILOT_S2)
    v.MAG_PILOT_S2 = round(v.MAG_LID_SEAT_S2 + v.MAG_PILOT_S2 - SEAT_PRINT, 3)
    v.MAG_LID_SEAT_S2 = SEAT_PRINT
    v.MAG_BODY_SEAT_S2 = SEAT_PRINT
    shapes = {
        "D_top_6s3": (n.top6(), True, "① 위 접점판 · 뒤집어 출력 (겉면이 베드)"),
        "C_lid_6s3": (n.lid6(), True, f"② 뚜껑 몸통 · 뒤집어 출력 (윗면이 베드) · 자석 자리 {SEAT_PRINT} (30층, 설계 {design[1]})"),
        "A_body_6s3": (n.body6(), False, f"③ 본체 · 그대로 (밑면이 베드) · 자석 자리 {SEAT_PRINT} (30층, 설계 {design[0]})"),
        "B_bottom_6s3": (n.bottom6(), False, "④ 아래 접점판 · 그대로 (밑면이 베드)"),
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

    # ── 출력 자세에서 깊이 되읽기 (뒤집은 부품은 팩 좌표 (x, y) → (x, −y))
    D_, C_, A_, B_ = (bed[k].val() for k in ("D_top_6s3", "C_lid_6s3", "A_body_6s3", "B_bottom_6s3"))
    tb, tt, cap, Hb = t.BOT_T, b.TOP_T, b.LID_CAP, n.H["BODY_H"]
    dq, gd, rd, lt = n.DQ, n.WD, n.RD, n.LEDGE
    want = {}
    for s, (px, py, a) in n.BOT.items():
        want[f"아래판 칸 바닥 (셀 {s})"] = (B_, px, py, 1, tb - dq)
    for pq in n.BOT_PAIRS:
        mx, my, _, _ = n.pair_mid(*pq, n.BOT)
        want[f"아래판 납땜 자리 바닥 ({pq[0]}–{pq[1]})"] = (B_, mx, my, 1, tb - dq - gd)
        want[f"본체 맞은편 홈 ({pq[0]}–{pq[1]})"] = (A_, mx, my, 0, rd)
    for px, py in n.BOT_PINS:
        want[f"아래판 핀 끝 ({px:+.1f}, {py:+.1f})"] = (B_, px, py, 1, tb + t.PIN_H)
        want[f"본체 핀 구멍 ({px:+.1f}, {py:+.1f})"] = (A_, px, py, 0, t.PIN_HOLE_D)
    for s, (px, py, a) in n.TOP.items():
        want[f"위판 칸 바닥 (셀 {s})"] = (D_, px, -py, 1, tt - dq)
    for k, (px, py, a) in n.PAD.items():
        want[f"위판 패드 칸 바닥 ({k}, 측정 구멍 옆)"] = (D_, px - 4.5, -(py + (-5.5 if py < 0 else 5.5)), 1, tt - n.PAD_DEPTH)
        (h1x, h1y), (h2x, h2y) = n.padwire_holes(k)
        want[f"위판 패드 선 홈 바닥 ({k})"] = (D_, (h1x + h2x) / 2, -h1y, 1, tt - n.PADWIRE_DEPTH)
        want[f"뚜껑 패드 선 홈 ({k} 쪽 셀 탭 아래)"] = (C_, h1x, -(h1y + (-n.LID_POCKET_OUT if h1y < 0 else n.LID_POCKET_OUT)), 0, rd)
        cx, cy = n.PAD_XY[k]
        want[f"위판 측정 구멍 ({k})"] = (D_, cx, -cy, None, None)
    for pq in n.TOP_PAIRS:
        mx, my, _, _ = n.pair_mid(*pq, n.TOP)
        want[f"위판 납땜 자리 바닥 ({pq[0]}–{pq[1]})"] = (D_, mx, -my, 1, tt - dq - gd)
        want[f"뚜껑 맞은편 홈 ({pq[0]}–{pq[1]})"] = (C_, mx, -my, 0, rd)
    for px, py in n.LID_PINS:
        want[f"위판 핀 끝 ({px:+.1f}, {py:+.1f})"] = (D_, px, -py, 1, tt + t.PIN_H)
        want[f"뚜껑 핀 구멍 ({px:+.1f}, {py:+.1f})"] = (C_, px, -py, 0, t.PIN_HOLE_D)
    want["본체 턱 두께 (셀 1 옆)"] = (A_, -26 + 7.0, -13, 1, lt)
    want["본체 턱 두께 (셀 4 옆)"] = (A_, 26 - 7.0, 13, 1, lt)
    want["뚜껑 턱 두께 (셀 1 옆)"] = (C_, -26 + 7.0, 13, 1, lt)
    want["뚜껑 턱 두께 (셀 4 옆)"] = (C_, 26 - 7.0, -13, 1, lt)
    for px, py in n.BOT_SCREWS:
        want[f"아래판 나사 구멍 ({px:+.0f}, {py:+.0f})"] = (B_, px, py, None, None)
        want[f"본체 아래 밑구멍 ({px:+.0f}, {py:+.0f})"] = (A_, px, py, 0, b.SCREW_DEPTH)
    for px, py in n.TOP_SCREWS:
        want[f"위판 나사 구멍 ({px:+.1f}, {py:+.1f})"] = (D_, px, -py, None, None)
        want[f"뚜껑 위 밑구멍 ({px:+.1f}, {py:+.1f})"] = (C_, px, -py, 0, v.TOP_PILOT7)
    corners = set(map(tuple, n.TOP_SCREWS))
    for px, py in n.MAGS:
        ox = 3.0 * (1 if px < 0 else -1)
        want[f"본체 자석 자리 ({px:+.1f}, {py:+.1f})"] = (A_, px + ox, py, 1, Hb - SEAT_PRINT)
        want[f"뚜껑 자석 자리 ({px:+.1f}, {py:+.1f})"] = (C_, px + ox, -py, 1, cap - SEAT_PRINT)
        if (px, py) in corners:
            want[f"뚜껑 모서리 나사 사이 살 ({px:+.1f}, {py:+.1f})"] = (C_, px, -py, 1, v.TOP_PILOT7 + round(cap - v.TOP_PILOT7 - SEAT_PRINT - v.MAG_PILOT_S2, 3))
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
    report["_design"] = dict(stack=n.stack(), seat=n.SEAT, tab_slot=n.TABW, pair_shift=n.PAIR, bot_pos=n.BOT, top_pos=n.TOP, pad_pos=n.PAD,
                             top_screws=n.TOP_SCREWS, bot_screws=n.BOT_SCREWS, bot_pins=n.BOT_PINS, lid_pins=n.LID_PINS, mags=n.MAGS,
                             mouth=n.MOUTH, pad_depth=n.PAD_DEPTH, padwire_depth=n.PADWIRE_DEPTH, lid_pocket=n.LID_POCKET,
                             mag_seat_design=design[:2], mag_seat_print=SEAT_PRINT, lid_mag_pilot_print=v.MAG_PILOT_S2,
                             all4_layout=ALL4, pairs2_layout=PAIRS2)
    assert not bad, bad

    groups = dict(PAIRS2)
    groups["ALL4_6s3"] = ALL4
    for name, lay in groups.items():
        both = None
        for pn, (px, py, rot) in lay.items():
            w = place(bed[pn], px, py, rot)
            both = w if both is None else both.union(w)
        path = e.export(both, name)
        r = e.check_stl(path)
        vol = sum(report[pn]["volume"] for pn in lay)
        r.update(valid=bool(both.val().isValid()), parts=list(lay), layout=lay, volume_sum_parts=round(vol, 1))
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
