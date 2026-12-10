"""v7 자석 2장 겹침(s2) 출력용 STL (2026-12-10).

export_v7.py 와 같은 자세: 위 접점판(D) · 뚜껑 몸통(C)은 뒤집어, 본체(A) · 아래 접점판(B)은 그대로.
바뀌는 부품은 C · A 뿐 (자석 자리 3 mm 깊어짐). D · B 는 v7 과 같은 형상을 다시 내보낸다.

만드는 것
  1개씩      D_top_v7 · C_lid_v7s2 · A_body_v7s2 · B_bottom_v7
  2개씩      DB_plates_v7 (D 왼쪽 + B 오른쪽) · CA_lid_body_v7s2 (C 왼쪽 + A 오른쪽), 사이 10 mm
  4개 한 번에 ALL4_v7s2: 앞줄 D · B, 뒷줄 C · A (2 × 2, 사이 10 mm)

실행 (3d-housing/v10/model 에서):
    python export_v7s2.py [출력 폴더]    출력 폴더를 안 주면 model/out_print/v7s2 (git 에 올리지 않는 폴더)
"""
import json
import math
import sys
from pathlib import Path

import cadquery as cq

import pack_model as b
import pack_top as t
import pack_v7 as v
import export_v7 as e
from build_viewer import estimate, hm

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "out_print" / "v7s2"
GAP = e.GAP
e.OUT = OUT

# 출력 보정 (2026-12-10 실측: 자석 2장을 겹친 두께 약 5.95, 캘리퍼스 사진 2장)
#   층 0.2 로 뽑으면 뚜껑 자리 6.05 는 31층 = 6.2 로 찍혀 뚜껑 자석이 0.25 들어간다 (본체 쪽 0.25 와 더해 자석 사이 약 0.5).
#   30층 = 6.0 으로 찍히도록 층 경계(5.8 · 6.0) 가운데 값으로 내보낸다 → 뚜껑 자석 0.05 들어감, 자석 사이 약 0.3.
#   밑구멍 바닥 높이는 그대로 둔다 (밑구멍 5.0 → 5.15). 본체 자리는 그대로 (31층 = 6.2, 자석끼리 닿지 않게 남기는 쪽).
#   None 이면 설계 값(pack_v7.MAG_LID_SEAT_S2 = 6.05) 그대로 내보낸다.
LID_SEAT_PRINT = 5.9
# 2026-12-10 오후, 사용자 결정 ("좁게 반영한 버전으로"): 본체 자리도 한 층 얕게 → 자석 사이 0 ~ 0.1 (자석 2장 6.0 ~ 5.95).
#   근거: 받침 3.6 시험에서 자석 1장씩이 닿아도 스프링과 비슷한 힘이었다 → 테두리 면으로 앉는 것보다 붙는 힘이 먼저.
#   본체 자리 6.15 는 31층 = 6.2 로 찍힌다. 30층 = 6.0 으로 찍히도록 층 경계 가운데 값으로 내보낸다.
#   밑구멍은 자리 바닥에서 8.0 그대로 (40층) → 나사와 자석의 관계는 바뀌지 않고, 밑구멍 바닥만 한 층 올라간다.
#   None 이면 설계 값(pack_v7.MAG_BODY_SEAT_S2 = 6.15) 그대로 내보낸다.
BODY_SEAT_PRINT = 5.9


def probe_top(shape, x, y, d=0.6):
    """(x, y) 에 가는 기둥을 세워 그 자리에 남은 살의 z 범위를 본다 (출력 자세 기준)."""
    x0, y0, z0, x1, y1, z1 = e.bounds(shape)
    pin = cq.Workplane("XY").circle(d / 2).extrude(z1 - z0 + 2).translate((x, y, z0 - 1))
    cut = pin.intersect(cq.Workplane(obj=shape))
    if not cut.vals() or cut.val().Volume() < 1e-6:
        return None
    bb = cut.val().BoundingBox()
    return round(bb.zmin, 3), round(bb.zmax, 3)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    design_lid_seat = v.MAG_LID_SEAT_S2
    if LID_SEAT_PRINT is not None:                                        # lid7 이 모듈 값을 읽으므로 내보내는 동안만 바꿔 둔다
        v.MAG_PILOT_S2 = round(v.MAG_LID_SEAT_S2 + v.MAG_PILOT_S2 - LID_SEAT_PRINT, 3)
        v.MAG_LID_SEAT_S2 = LID_SEAT_PRINT
    design_body_seat = v.MAG_BODY_SEAT_S2
    if BODY_SEAT_PRINT is not None:                                       # body7 도 모듈 값을 읽는다
        v.MAG_BODY_SEAT_S2 = BODY_SEAT_PRINT
    body_note = (f"자석 자리 {v.MAG_BODY_SEAT_S2}" if BODY_SEAT_PRINT is None
                 else f"자석 자리 {v.MAG_BODY_SEAT_S2} (출력 보정: 30층 = 6.0 으로 찍힘, 설계 값 {design_body_seat})")
    lid_note = (f"자석 자리 {v.MAG_LID_SEAT_S2}" if LID_SEAT_PRINT is None
                else f"자석 자리 {v.MAG_LID_SEAT_S2} (출력 보정: 30층 = 6.0 으로 찍힘, 설계 값 {design_lid_seat})")
    shapes = {
        "D_top_v7": (v.top7(), True, "① 위 접점판 · 뒤집어 출력 (겉면이 베드) · v7 과 같음"),
        "C_lid_v7s2": (v.lid7("s2"), True, "② 뚜껑 몸통 · 뒤집어 출력 (윗면이 베드) · " + lid_note),
        "A_body_v7s2": (v.body7("s2"), False, "③ 본체 · 그대로 (밑면이 베드) · " + body_note),
        "B_bottom_v7": (v.bottom7(), False, "④ 아래 접점판 · 그대로 (밑면이 베드) · v7 과 같음"),
    }
    bed, report = {}, {}
    for name, (wp, fl, note) in shapes.items():
        pw = e.to_bed(e.flip(wp) if fl else wp)
        bed[name] = pw
        path = e.export(pw, name)
        s = pw.val()
        g, m = estimate(s)
        r = e.check_stl(path)
        r.update(valid=bool(s.isValid()), brep_volume=round(s.Volume(), 1), est_g=round(g, 1), est_time=hm(m), note=note)
        report[name] = r
        print(name, r)

    # ── v7 과 비교: D · B 는 같아야 하고, C · A 는 자석 자리만큼만 줄어야 한다
    v7 = {k: {"brep_volume": round(f().val().Volume(), 1)} for k, f in                # 자석 1장 v7 의 부피 (같은 모델에서 바로 계산)
          (("D_top_v7", v.top7), ("C_lid_v7", v.lid7), ("A_body_v7", v.body7), ("B_bottom_v7", v.bottom7))}
    seat = math.pi * (t.MAG_SEAT_D5 / 2) ** 2 * (v.MAG_BODY_SEAT_S2 - v.MAG_BODY_SEAT7) * 4     # 자리가 깊어진 만큼 × 4곳
    ring = math.pi * ((t.MAG_SEAT_D5 / 2) ** 2 - (v.PILOT7 / 2) ** 2)     # 자리 넓이 − 밑구멍 넓이
    expect = {"D_top_v7": ("D_top_v7", 0.0), "B_bottom_v7": ("B_bottom_v7", 0.0),
              "A_body_v7s2": ("A_body_v7", -seat),                       # 밑구멍도 같이 내려감 → 줄어드는 양 = 자리 부피
              "C_lid_v7s2": ("C_lid_v7", -ring * (v.MAG_LID_SEAT_S2 - b.MAG_SEAT) * 4)}   # 밑구멍 바닥 그대로 → 자리가 깊어진 만큼의 고리 부피
    for k, (k7, dv) in expect.items():
        got = report[k]["brep_volume"] - v7[k7]["brep_volume"]
        report[k].update(v7_volume=v7[k7]["brep_volume"], dv=round(got, 1), dv_expect=round(dv, 1))
        print(f"부피 차 {k}: {got:+.1f} (예상 {dv:+.1f})")
        assert abs(got - dv) < 2.0, (k, got, dv)

    # ── 자석 자리 · 밑구멍 깊이를 출력 자세 형상에서 되읽기 (모서리 한 곳씩)
    cx, cy = b.CORNERS[0]
    A, C = bed["A_body_v7s2"].val(), bed["C_lid_v7s2"].val()
    Hb = v.H7["BODY_H"]                                                   # 본체 윗면 (산등성이 빼고)
    a_seat = probe_top(A, cx + 3.0, cy)                                   # 자리 안 · 밑구멍 밖
    a_pil = probe_top(A, cx, cy)                                          # 밑구멍 가운데
    c_seat = probe_top(C, cx + 3.0, -cy)                                  # 뒤집었으므로 y 반대. 자리 입구는 위 (z = 뚜껑 높이)
    c_pil = probe_top(C, cx, -cy)
    cap = b.LID_CAP
    meas = dict(body_seat=round(Hb - a_seat[1], 2), body_pilot=round(a_seat[1] - a_pil[1], 2),
                lid_seat=round(cap - c_seat[1], 2), lid_pilot=round(c_seat[1] - c_pil[1], 2),
                lid_roof_over_pilot=round(c_pil[1] - c_pil[0], 2), body_h=Hb, lid_cap=cap)
    roofs = []
    for qx, qy in b.CORNERS:                                               # 뚜껑 모서리마다 밑구멍 위에 남은 살 (위 나사와 같은 줄이면 0.95)
        q = probe_top(C, qx, -qy)
        roofs.append(round(q[1] - q[0], 2))
    meas["lid_roof_each_corner"] = roofs
    print("되읽은 깊이", meas)
    assert abs(meas["body_seat"] - v.MAG_BODY_SEAT_S2) < 0.02 and abs(meas["body_pilot"] - b.SCREW_DEPTH) < 0.02
    assert abs(meas["lid_seat"] - v.MAG_LID_SEAT_S2) < 0.02 and abs(meas["lid_pilot"] - v.MAG_PILOT_S2) < 0.02
    assert abs(meas["lid_seat"] + meas["lid_pilot"] - (design_lid_seat + b.SCREW_DEPTH - b.MAG_H)) < 0.02      # 밑구멍 바닥 높이는 보정해도 그대로
    meas.update(lid_seat_design=design_lid_seat, lid_seat_print_override=LID_SEAT_PRINT,
                body_seat_design=design_body_seat, body_seat_print_override=BODY_SEAT_PRINT)
    lh = 0.2                                                              # 층 가운데(0.1 + 0.2 n)가 자리 안에 드는 층 수 = 찍히는 깊이
    meas["body_seat_layers"] = sum(1 for n in range(400) if Hb - meas["body_seat"] < 0.1 + lh * n < Hb)
    meas["body_pilot_layers"] = sum(1 for n in range(400) if Hb - meas["body_seat"] - meas["body_pilot"] < 0.1 + lh * n < Hb - meas["body_seat"])
    print("본체 자리 · 밑구멍이 찍히는 층 수", meas["body_seat_layers"], meas["body_pilot_layers"])
    report["_measured"] = meas

    def place(name, cx_, cy_):
        w = bed[name]
        x0, y0, _, x1, y1, _ = e.bounds(w.val())
        return w.translate((cx_ - (x0 + x1) / 2, cy_ - (y0 + y1) / 2, 0))

    half = v.BODY / 2 + GAP / 2
    groups = {
        "DB_plates_v7": ([("D_top_v7", -half, 0), ("B_bottom_v7", half, 0)], "D (왼쪽) + B (오른쪽), 사이 10 mm · v7 과 같음"),
        "CA_lid_body_v7s2": ([("C_lid_v7s2", -half, 0), ("A_body_v7s2", half, 0)], "C (왼쪽) + A (오른쪽), 사이 10 mm"),
        "ALL4_v7s2": ([("D_top_v7", -half, -half), ("B_bottom_v7", half, -half), ("C_lid_v7s2", -half, half), ("A_body_v7s2", half, half)],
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
        assert abs(r["volume"] - vol) < max(1.0, vol * 5e-5), (name, r["volume"], vol)      # 삼각형으로 바꿀 때 생기는 차이만 허용
        report[name] = r
        print(name, r)

    for k, r in report.items():
        if "size" in r:
            r["fits_bed"] = all(a <= c for a, c in zip(r["size"], e.BED))
            assert r["fits_bed"] and r["open_edges"] == 0 and r["over_edges"] == 0 and r["flipped"] == 0, (k, r)
    (OUT / "models.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("done", OUT)
