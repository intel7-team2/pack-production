"""4셀 팩 하우징 v7 (자석 2장 겹침) 조립 설명서 시뮬레이션 (2026-12-11).

설명서 문서(Claude Doc)와 같은 9단계를 3D로 움직여 보여 준다.
  - 부품이 차례로 들어오고, 나사는 돌면서 들어간다.
  - 뒤집어서 하는 일(아래 짝 납땜 · 위 접점판 · 뚜껑 자석)은 부품 묶음이 실제로 뒤집힌다.
    뒤집는 축은 앞뒤 방향(측정 구멍 줄을 앞에 둔 채 좌우로 뒤집음)이라, 뒤집힌 동안에는 A가 오른쪽으로 간다.
  - 화면 앞쪽 = 측정 구멍 줄(A · D), 왼쪽 A.
모델은 build_v7mag.py 의 옵션 1(겹침) 부품을 그대로 쓴다. 자석 자리는 설계 값(출력 파일은 5.9로 보정)이다.

실행 (3d-housing/v10/model 에서, CadQuery 2.8 이 있는 파이썬):
    python build_manual_1211.py [출력 html]
기본 결과: ../팩_v7s2_조립설명서_시뮬레이션.html
"""
import json
import math
import sys
from pathlib import Path

import pack_model as b
import pack_v7 as v
import build_v7mag as mg
from build_v7 import located
from build_viewer import mesh_blob

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "팩_v7s2_조립설명서_시뮬레이션.html"

STEP = {"ct_bot": 1, "w_bot": 1, "bottom": 2, "body": 3, "sb": 3, "mb": 4, "smb": 4, "cell": 5,
        "top": 6, "ct_top": 6, "w_top": 6, "lid": 7, "st": 7, "ml": 8, "sml": 8}
FG = {"ct_bot": "pair", "w_bot": "pair", "top": "lid", "ct_top": "lid", "w_top": "lid", "lid": "lid", "st": "lid", "ml": "lid", "sml": "lid"}
SPIN = {"sb", "smb", "st", "sml"}
GROUP_LABEL = {
    "top": "① 위 접점판", "lid": "② 뚜껑 몸통", "body": "③ 본체", "bottom": "④ 아래 접점판",
    "cells": "18650 셀 (빨강 = + 위, 파랑 = − 위)", "ct_top": "위 접점 (짝 B–C · 단독 A · D)", "ct_bot": "아래 접점 (짝 A–B · D–C)",
    "w_bot": "아래 짝 잇는 선 Ø0.8", "w_top": "위 짝 잇는 선 Ø0.8",
    "magnets": "자석 바깥 장 (빨강 = 본체 · 파랑 = 뚜껑)", "mag_add": "자석 안쪽 장 (주황)", "screws": "나사 3 × 10 접시머리",
}


def corner_rank(x, y):
    return [(-1, -1), (1, -1), (1, 1), (-1, 1)].index((int(math.copysign(1, x)), int(math.copysign(1, y))))


def timing(it):
    """(들어오는 거리 dr, 늦춤 dl ms). dr 은 부품 자기 좌표(뒤집기 전) 기준 + 위."""
    r, (x, y, _) = it["role"], it["pos"]
    k = corner_rank(x, y) if abs(x) > 1 or abs(y) > 1 else 4
    if r == "w_bot":
        return -14, 500                      # 짝을 뒤집어 놓았으니 선은 화면 위에서 내려옴
    if r == "body":
        return 46, 0
    if r == "sb":
        return -24, 1100 + 250 * k
    if r == "mb":
        return 24, 140 * k
    if r == "smb":
        return 30, 1500 + 140 * k
    if r == "cell":
        pts = list(b.SLOTS.values())
        return 46, 130 * pts.index(min(pts, key=lambda p: math.hypot(p[0] - x, p[1] - y)))
    if r in ("ct_top", "w_top"):
        return -18, (450 if x > 0 else 1050)  # 뒤집힌 판: 화면 위에서. B–C 짝 먼저, 단독 A · D 다음
    if r == "lid":
        return -40, 0
    if r == "st":
        return 22, 2750 + 200 * k
    if r == "ml":
        return -24, 1300 + 140 * k
    if r == "sml":
        return -30, 2400 + 140 * k
    return 0, 0


def bbox(items):
    bs = [located(it).BoundingBox() for it in items]
    return [min(q.xmin for q in bs), min(q.ymin for q in bs), min(q.zmin for q in bs),
            max(q.xmax for q in bs), max(q.ymax for q in bs), max(q.zmax for q in bs)]


def main():
    base = v.pack_items("v7")
    items = mg.kind_items(base, "s2")
    for it in items:
        r = it["role"]
        it["st"] = STEP[r]
        it["fg"] = FG.get(r)
        it["dr"], it["dl"] = timing(it)
        it["sp"] = r in SPIN

    by = lambda *rs: [it for it in items if it["role"] in rs]
    H = v.H7
    ZL, TOTAL = H["Z_LID"], H["TOTAL"]
    lid_bb, pair_bb = bbox(by("lid", "top")), bbox(by("ct_bot", "w_bot"))
    cell_top = bbox(by("cell"))[5]
    ctop_bb = bbox(by("ct_top"))
    cbot_bb = pair_bb
    lid_c = [0.0, 0.0, round((lid_bb[2] + lid_bb[5]) / 2, 2)]
    pair_c = [0.0, 0.0, round((pair_bb[2] + pair_bb[5]) / 2, 2)]
    LIFT, FLOAT, PZ = 46.0, round(v.PRESS7, 2), 26.0
    print(f"ZL {ZL:.2f} TOTAL {TOTAL:.2f} 뚜껑 묶음 z {lid_bb[2]:.2f}~{lid_bb[5]:.2f} 짝 z {pair_bb[2]:.2f}~{pair_bb[5]:.2f} 셀 위 {cell_top:.2f} 뜸 {FLOAT}")

    # ───────── 형상 · 배치 ─────────
    meshes, insts, used = {}, [], set()
    for it in items:
        if it["key"] not in meshes:
            small = it["group"] in ("w_bot", "w_top", "screws", "ct_top", "ct_bot", "magnets", "mag_add")
            meshes[it["key"]] = mesh_blob(it["shape"].val(), 0.03 if small else 0.06, 0.5 if small else 0.35)
        bb = located(it).BoundingBox()
        x, y, z = it["pos"]
        d = {"m": it["key"], "g": it["group"], "p": [round(x, 3), round(y, 3), round(z, 3)], "rx": it["rx"], "rz": it["rz"],
             "c": [round(c, 3) for c in it["color"]], "st": it["st"], "bb": [round(q, 2) for q in (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)]}
        for k in ("fg", "dr", "dl", "sp"):
            if it[k]:
                d[k] = it[k]
        insts.append(d)
        used.add(it["group"])
    groups = [{"id": g, "label": GROUP_LABEL.get(g, lab), "color": list(col), "shell": shell, "kind": kind}
              for g, (lab, col, shell, kind) in mg.GROUPS.items() if g in used]

    # ───────── 뒤집는 묶음의 움직임: [시각 ms, 각도, 높이] ─────────
    REST = {"pair": [[0, 0, 0]], "lid": [[0, 0, LIFT]]}
    KF = {
        1: {"pair": [[0, 180, PZ]]},
        2: {"pair": [[0, 180, PZ], [350, 180, PZ], [1350, 0, PZ], [2300, 0, 0]]},
        6: {"lid": [[0, 180, LIFT]]},
        7: {"lid": [[0, 180, LIFT], [1300, 180, LIFT], [2450, 0, LIFT]]},
        8: {"lid": [[0, 0, LIFT], [150, 0, LIFT], [1150, 180, LIFT]]},
        9: {"lid": [[0, 180, LIFT], [250, 180, LIFT], [1250, 0, LIFT], [2450, 0, FLOAT], [3900, 0, FLOAT], [4250, 0, 0]]},
    }

    m = b.MAG_POS
    lz = lid_c[2] + LIFT
    T = lambda yaw, pitch, dist, tg: {"yaw": yaw, "pitch": pitch, "dist": dist, "target": [round(q, 2) for q in tg]}
    S = [
        dict(t="아래 짝 2개 납땜", only="pair", ms=3000, cam=T(-64, 40, 140, (0, 0, pair_c[2] + PZ)),
             d=["A–B 짝 = 버튼 접점(A) + 스프링 접점(B), D–C 짝 = 스프링 접점(D) + 버튼 접점(C).",
                "판 밖에서 두 접점의 탭 끝 구멍에 Ø0.8 선을 ㄷ자로 걸어 납땜합니다. 판 위에서 납땜하면 PLA가 녹습니다.",
                "멀티미터로 짝 양 끝이 0 Ω인지 봅니다."]),
        dict(t="④ 아래 접점판에 짝 넣기", ms=3400, cam=T(-64, 42, 215, (0, 0, 10)),
             d=["판 자리 옆 표시를 봅니다: ◎ = 스프링 자리(B · D), ● = 버튼 자리(A · C).",
                "선이 판의 홈 쪽으로 가게 짝을 뒤집어 자리에 눌러 넣습니다."]),
        dict(t="③ 본체 얹고 바닥 나사 2개", ms=4600, cam=T(-64, 12, 330, (0, 0, 26)), cam2=dict(at=1000, **T(-64, -38, 250, (0, 0, 8))),
             d=["아래 접점판 위의 핀 2개에 본체 밑면 구멍을 맞춰 얹습니다. 핀 거리가 달라 한 방향으로만 들어갑니다.",
                "팩을 뒤집어 밑에서 3 × 10 접시머리 2개를 조입니다. 머리가 밑면보다 3 mm 안으로 들어갑니다."]),
        dict(t="본체 자석 8장 (모서리 4곳 × 2장)", ms=3800, xray=True, cam=T(-64, 32, 270, (0, 0, ZL - 8)),
             d=["자석 두 장을 서로 붙인 채로, 넓은 접시 구멍이 위로 보이게 모서리 자리에 넣습니다. 저절로 붙은 그대로가 맞는 방향입니다.",
                "3 × 10(있으면 3 × 12)으로 조입니다. 머리가 자석에 닿으면 바로 멈춥니다.",
                "다 넣으면 자석 면이 본체 윗면과 거의 같은 높이이고, 나사 머리는 자석 면 아래에 있어야 합니다."]),
        dict(t="셀 4개", ms=3000, cam=T(-64, 42, 290, (0, 0, ZL)),
             d=["본체 윗면 가운데 + 표시 쪽 B · D는 + 가 위, − 표시 쪽 A · C는 − 가 위로 넣습니다."]),
        dict(t="위 짝 납땜, ① 위 접점판에 위 접점 넣기", only="lid", ms=3000, cam=T(-64, 44, 190, (0, 0, lz)),
             d=["B–C 짝 = 버튼 접점(B) + 스프링 접점(C). 1단계와 같이 판 밖에서 납땜합니다.",
                "위 접점판을 측정 구멍 줄이 앞에 오게 둔 채 좌우로 뒤집어(겉면이 아래로) 놓고 자리 표시 ◎ · ●에 맞춰 넣습니다: B–C 짝, 단독 A(스프링), 단독 D(버튼).",
                "단독 A · D는 측정 구멍 바로 밑 자리입니다."]),
        dict(t="② 뚜껑 몸통과 위 접점판 합치고 위 나사 3개", only="lid", ms=4600, cam=T(-64, 30, 230, (0, 0, lz)),
             d=["뚜껑 몸통을 거꾸로 들고, 위 접점판 가운데 양옆 핀 2개에 맞춰 얹습니다. 핀 거리가 달라 한 방향으로만 맞습니다.",
                "둘을 함께 뒤집고, 위 접점판 겉면에서 3 × 10 접시머리 3개(모서리 2 · 가운데 1)를 조입니다."]),
        dict(t="뚜껑 자석 8장 (모서리 4곳 × 2장)", only="lid", ms=4400, cam=T(-64, 36, 230, (0, 0, lz)),
             d=["뚜껑 묶음을 뒤집어 책상에 놓습니다.",
                "맞는 자석 고르기: 자석 하나를 4단계에서 넣은 본체 자석 위에 올려 봅니다. 당겨 붙고 위에서 좁은 구멍(평평한 면)이 보이면 뚜껑용입니다.",
                "그 자석의 평평한 면에 한 장을 더 붙이고, 더 붙인 장이 안쪽으로 가게 자리에 넣습니다.",
                "3 × 10으로 조입니다. 뚜껑 쪽은 3 × 10만 씁니다(대각 두 모서리는 위 나사와 같은 줄이라 긴 나사가 안 맞음)."]),
        dict(t="덮기", ms=5600, cam=T(-64, 18, 360, (0, 0, ZL + 6)),
             d=["본체와 뚜껑 가장자리의 볼록 줄 · 홈이 서로 맞물리는 방향으로 뚜껑 묶음을 얹습니다. 한 방향으로만 맞습니다.",
                f"얹으면 스프링이 받쳐 약 {FLOAT:.0f} mm 떠 있습니다. 눌러 닫으면 모서리 4곳 자석이 잡습니다."]),
    ]
    for k, s in enumerate(S, 1):
        s["kf"] = {g: KF.get(k, {}).get(g, REST[g]) for g in ("pair", "lid")}

    # ───────── 글씨표: p(부품 좌표) · 단계 · 묶음 · 보이는 시간(ms) ─────────
    TAGS = []

    def tag(p, text, step, fg=None, t0=0, t1=None):
        d = {"p": [round(q, 2) for q in p], "t": text, "k": step, "t0": t0}
        if fg:
            d["fg"] = fg
        if t1:
            d["t1"] = t1
        TAGS.append(d)

    h = b.h
    zb = cbot_bb[2] - 3                                        # 짝 밑(뒤집으면 위)
    tag((0, h, zb), "A–B 짝", 1, "pair")
    tag((0, -h, zb), "D–C 짝", 1, "pair")
    tag((-h - 9, 0, zb), "초록 = 탭 끝을 잇는 선", 1, "pair", 600)
    zt = cbot_bb[5] + 4
    for s_, (x, y) in b.SLOTS.items():
        tag((x, y, zt), f"{s_} {'스프링' if s_ in 'BD' else '버튼'}", 2, "pair", 2300)
    tag((-b.BODY / 2 - 10, 0, 0), "앞 = 측정 구멍 줄", 2, None, 0)
    tag((-b.BODY / 2 - 10, 0, 0), "앞 = 측정 구멍 줄", 5, None, 0)
    tag((0, -b.BODY / 2 - 6, -6), "밑에서 나사 2개 (머리가 밑면보다 3 mm 안으로)", 3, None, 1300)
    tag((-m, -m, ZL + 13), "빨강(바깥) + 주황(안쪽) 2장", 4, None, 400)
    tag((m, -m, ZL + 24), "머리가 자석에 닿으면 멈춤", 4, None, 2000)
    for s_, (x, y) in b.SLOTS.items():
        tag((x, y, cell_top + 5), f"{s_}  {'+ 위' if v.UP7[s_] else '− 위'}", 5, None, 700)
    zc = ctop_bb[2] - 4                                        # 위 접점 밑(뒤집으면 위)
    tag((13, 0, zc), "B–C 짝", 6, "lid", 500)
    tag((-13, h, zc), "A 스프링", 6, "lid", 1100)
    tag((-13, -h, zc), "D 버튼", 6, "lid", 1100)
    tag((0, -b.BODY / 2 - 4, lid_bb[2] - 6), "핀 2개에 맞춰 얹기", 7, "lid", 0, 1300)
    tag((0, -b.BODY / 2 - 4, lid_bb[5] + 6), "함께 뒤집고 위에서 나사 3개", 7, "lid", 2500)
    tag((-m, -m, lid_bb[2] - 9), "파랑(바깥) + 주황(안쪽) 2장", 8, "lid", 1400)
    tag((m, -m, lid_bb[2] - 8), "뚜껑 쪽은 3 × 10만", 8, "lid", 2500)
    tag((0, -b.BODY / 2 - 4, ZL + 14), f"얹으면 약 {FLOAT:.0f} mm 뜸 → 눌러 닫기", 9, None, 2500, 4000)
    tag((0, -b.BODY / 2 - 4, ZL + 14), "닫힘: 자석이 잡음", 9, None, 4300)

    tools = [
        ["구분", "이름", "수량", "메모"],
        ["출력", "① 위 접점판", "1", "겉면에 측정 구멍 2개와 + · − 표시"],
        ["출력", "② 뚜껑 몸통", "1", "밑면 모서리에 자석 자리 4곳"],
        ["출력", "③ 본체", "1", "윗면 가운데에 셀 방향 표시 + · −"],
        ["출력", "④ 아래 접점판", "1", "팩 바닥"],
        ["구매", "18650 셀", "4", ""],
        ["구매", "스프링 접점 (Keystone 5201)", "4", "아래 2 · 위 2"],
        ["구매", "버튼 접점 (Keystone 5223)", "4", "아래 2 · 위 2"],
        ["구매", "접시 자석 Ø7.7 × 3", "16", "본체 8 · 뚜껑 8, 한 자리에 2장씩"],
        ["구매", "3 × 10 접시머리 철판피스", "13", "바닥 2 · 위 접점판 3 · 자석 8. 본체 자석 4곳은 3 × 12가 있으면 그것을 씀"],
        ["구매", "Ø0.8 주석 도금 선 (또는 저항 다리)", "짝 3개분", "아래 짝 2 · 위 짝 1"],
        ["공구", "십자 드라이버, 인두 · 실납 · 플럭스, 멀티미터", "", ""],
    ]
    checks = [
        "멀티미터 빨강 리드를 D 구멍(+ 표시), 검정 리드를 A 구멍(− 표시)에 대어 양수 전압이 나온다.",
        "0 V 근처이거나 정상의 절반쯤이면 셀이 거꾸로 들어갔거나 짝 납땜이 끊긴 것이다. 셀 방향과 짝 저항(0 Ω)을 다시 본다.",
        "뚜껑 네 모서리가 뜨지 않고 붙어 있고, 팩을 흔들어도 전압이 끊기지 않는다.",
        "측정 스테이션에는 측정 구멍 줄이 스토퍼 쪽으로 가게 놓는다. 그러면 파랑(−) 단자가 A, 빨강(+) 단자가 D에 닿는다.",
        "스테이션 단자 높이를 v5 팩에 맞춰 두었다면, v7은 1.5 mm 높으니 단자를 1.5 mm(약 두 바퀴) 올린다.",
    ]
    cautions = [
        ["자석 나사를 더 돌리지 않기.", "3 × 10이 자석 2장을 지나면 제대로 무는 나사산이 약 1.75 mm뿐입니다. 더 돌리면 나사산이 뭉개지니, 한 번 조인 뒤에는 풀지 않는 편이 좋습니다."],
        ["나사 머리가 자석 면보다 나오면 안 됨.", "본체 자석과 뚜껑 자석 사이가 0 ~ 0.1 mm라, 머리가 나오면 그만큼 뚜껑이 뜹니다."],
        ["핀은 깎지 않기.", "위 · 아래 접점판 핀은 한 방향으로만 맞게 거리를 다르게 한 것입니다. v7은 깎지 않고 그대로 끼워집니다."],
        ["자석 종류 섞지 않기.", "본체용과 뚜껑용은 서로 당기는 짝입니다. 같은 자리 2장은 저절로 붙은 방향 그대로 넣습니다."],
        ["셀 방향.", "하나라도 거꾸로면 전압이 0이거나 정상의 절반쯤으로 낮게 나옵니다. 넣기 전에 본체 + · − 표시를 봅니다."],
    ]

    data = {"title": "4셀 팩 하우징 v7 조립 설명서 (자석 2장 겹침)",
            "subtitle": "2026-12-11 · 12-10에 뽑기 시작한 자석 2장 겹침 판(PRINT_v7_자석겹침_1210) 기준. 화면 앞쪽이 측정 구멍 줄(A · D)이고 왼쪽이 A입니다. "
                        "뒤집어서 하는 단계는 부품이 화면에서도 뒤집힙니다(측정 구멍 줄을 앞에 둔 채 좌우로). 실물로 확인하기 전 판입니다.",
            "meshes": meshes, "instances": insts, "groups": groups, "steps": S, "tags": TAGS,
            "fg": {"pair": pair_c, "lid": lid_c}, "tools": tools, "checks": checks, "cautions": cautions,
            "unverified": "이 판은 처음 뽑는 것이라 아직 실물로 확인하지 못했습니다. 뚜껑이 잘 붙는지, 나사가 헛돌지 않는지, 머리가 자석 면 아래로 들어가는지 결과를 알려 주세요."}
    html = (HERE / "viewer_manual_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    OUT.write_text(html, encoding="utf-8")
    tri = sum(mm["n"] for mm in meshes.values())
    print(f"설명서 시뮬레이션: 형상 {len(meshes)}종, 부품 {len(insts)}개, 삼각형 {tri}, 파일 {len(html.encode('utf-8')) / 1e6:.2f} MB → {OUT}")


if __name__ == "__main__":
    main()
