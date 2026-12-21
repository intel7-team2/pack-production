"""6셀 팩 하우징 조립 설명서 시뮬레이션 (2026-12-20).

4셀 시안 3 설명서(build_manual_s3_1212.py)와 같은 9단계 · 같은 움직임 방식, 틀은 휴대폰용으로 고친
viewer_manual6_template.html (make_manual6_template_1220.py).
부품 = pack_6s3.pack_items() (6셀 시안 3 — 지금 뽑는 6s3h는 나사 밑구멍 Ø2.2 · 벽 1.2만 다르고 모양 · 자리 같음).
    python build_manual_6s_1220.py [출력 html]
"""
import io
import json
import math
import sys
import contextlib
from pathlib import Path

with contextlib.redirect_stdout(io.StringIO()):
    import pack_model as b
    import pack_top as t
    import pack_v7 as v
    import pack_6s as s6
    import pack_6s3 as s3
    import build_v7mag as mg
    from build_v7 import located
    from build_viewer import mesh_blob

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "팩_6셀_조립설명서_시뮬레이션_1220.html"

ST = s3.stack()
H = s3.H
STEP = {"ct_bot": 1, "w_bot": 1, "bottom": 2, "body": 3, "sb": 3, "mb": 4, "smb": 4, "cell": 5,
        "top": 6, "ct_top": 6, "w_top": 6, "lid": 7, "st": 7, "ml": 8, "sml": 8}
FG = {"ct_bot": "pair", "w_bot": "pair", "top": "lid", "ct_top": "lid", "w_top": "lid", "lid": "lid", "st": "lid", "ml": "lid", "sml": "lid"}
SPIN = {"sb", "smb", "st", "sml"}
ROLES = [("bottom6", "bottom", "bottom"), ("body6", "body", "body"), ("lid6", "lid", "lid"), ("top6", "top", "top"),
         ("cell_", "cell", "cells"), ("ctb_", "ct_bot", "ct_bot"), ("ctt_", "ct_top", "ct_top"), ("wpad_", "w_top", "padwire"),
         ("pad_", "ct_top", "pad"), ("wb_", "w_bot", "w_bot"), ("wt_", "w_top", "w_top"), ("smb_", "smb", "screws"), ("sml_", "sml", "screws"),
         ("sb_", "sb", "screws"), ("st_", "st", "screws"), ("mb2_", "mb", "mag_add"), ("ml2_", "ml", "mag_add"), ("mb_", "mb", "magnets"), ("ml_", "ml", "magnets")]
G6 = s6.GROUPS6
GROUPS = {
    "top": ("① 위 접점판", G6["top"][1], True, "출력"), "lid": ("② 뚜껑 몸통", G6["lid"][1], True, "출력"),
    "body": ("③ 본체", G6["body"][1], True, "출력"), "bottom": ("④ 아래 접점판 (팩 바닥)", G6["bottom"][1], True, "출력"),
    "cells": ("18650 셀 (빨강 = + 위, 파랑 = − 위)", G6["cells"][1], False, "구매"),
    "ct_bot": ("아래 접점 (짝 1–2 · 3–4 · 5–6)", G6["ct"][1], False, "구매"),
    "ct_top": ("위 접점 (짝 2–3 · 4–5, 단독 1 · 6)", G6["ct"][1], False, "구매"),
    "pad": ("측정 패드 (버튼 접점 2개)", G6["pad"][1], False, "구매"),
    "w_bot": ("아래 짝 잇는 선 Ø0.8", G6["wire"][1], False, "직접 납땜"), "w_top": ("위 짝 잇는 선 Ø0.8", G6["wire"][1], False, "직접 납땜"),
    "padwire": ("패드 ↔ 셀 1 · 6 위 접점 선", G6["padwire"][1], False, "직접 납땜"),
    "magnets": ("자석 바깥 장 (빨강 = 본체 · 파랑 = 뚜껑)", G6["magnets"][1], False, "구매"),
    "mag_add": ("자석 안쪽 장 (주황)", mg.AMBER, False, "구매"),
    "screws": ("나사 3 × 10 접시머리", G6["screws"][1], False, "구매"),
}


def items6():
    out = []
    for it in s3.pack_items():
        nm = it["name"]
        role, grp = next((r, g) for p, r, g in ROLES if nm.startswith(p))
        d = dict(it, role=role, group=grp)
        if grp == "mag_add":
            d["color"] = mg.AMBER
        out.append(d)
    return out


def order(x, y):
    """모서리 · 가운데 자리를 한 바퀴 도는 순서."""
    return (math.degrees(math.atan2(y, x)) + 360 + 135) % 360


def timing(it, rank):
    r, (x, y, _) = it["role"], it["pos"]
    k = rank.get(it["name"], 0)
    if r == "w_bot":
        return -14, 500
    if r == "body":
        return 46, 0
    if r == "sb":
        return -24, 1100 + 220 * k
    if r == "mb":
        return 24, 120 * k
    if r == "smb":
        return 30, 1500 + 120 * k
    if r == "cell":
        return 46, 120 * (int(it["name"].split("_")[1]) - 1)
    if r in ("ct_top", "w_top"):
        if it["group"] == "padwire":
            return -18, 1650
        return -18, (450 if x > -5 else 1050)        # 뒤집힌 판: 짝 2–3 · 4–5 먼저, 단독 1 · 6과 패드 다음
    if r == "lid":
        return -40, 0
    if r == "st":
        return 22, 2750 + 180 * k
    if r == "ml":
        return -24, 1300 + 120 * k
    if r == "sml":
        return -30, 2400 + 120 * k
    return 0, 0


def bbox(items):
    bs = [located(it).BoundingBox() for it in items]
    return [min(q.xmin for q in bs), min(q.ymin for q in bs), min(q.zmin for q in bs),
            max(q.xmax for q in bs), max(q.ymax for q in bs), max(q.zmax for q in bs)]


def main():
    items = items6()
    rank = {}
    for r in ("sb", "st", "mb", "smb", "ml", "sml"):
        rs = sorted([it for it in items if it["role"] == r], key=lambda it: (order(it["pos"][0], it["pos"][1]), it["pos"][2]))
        for k, it in enumerate(rs):
            rank[it["name"]] = k if r not in ("mb", "ml") else k // 2
    for it in items:
        r = it["role"]
        it["st"] = STEP[r]
        it["fg"] = FG.get(r)
        it["dr"], it["dl"] = timing(it, rank)
        it["sp"] = r in SPIN

    by = lambda *rs: [it for it in items if it["role"] in rs]
    ZL = H["Z_LID"]
    lid_bb, pair_bb = bbox(by("lid", "top")), bbox(by("ct_bot", "w_bot"))
    cell_top = bbox(by("cell"))[5]
    ctop_bb = bbox(by("ct_top"))
    lid_c = [0.0, 0.0, round((lid_bb[2] + lid_bb[5]) / 2, 2)]
    pair_c = [0.0, 0.0, round((pair_bb[2] + pair_bb[5]) / 2, 2)]
    LIFT, FLOAT, PZ = 46.0, round(ST["press"], 2), 26.0
    print(f"ZL {ZL:.2f} 뚜껑 묶음 z {lid_bb[2]:.2f}~{lid_bb[5]:.2f} 짝 z {pair_bb[2]:.2f}~{pair_bb[5]:.2f} 셀 위 {cell_top:.2f} 뜸 {FLOAT}")

    meshes, insts, used = {}, [], set()
    for it in items:
        if it["key"] not in meshes:
            small = it["group"] in ("w_bot", "w_top", "padwire", "screws", "ct_top", "ct_bot", "pad", "magnets", "mag_add")
            meshes[it["key"]] = mesh_blob(it["shape"].val(), 0.03 if small else 0.06, 0.5 if small else 0.35)
        bb = located(it).BoundingBox()
        x, y, z = it["pos"]
        d = {"m": it["key"], "g": it["group"], "p": [round(x, 3), round(y, 3), round(z, 3)], "rx": it["rx"], "rz": it["rz"],
             "c": [round(c, 3) for c in it["color"]], "st": it["st"], "bb": [round(q, 2) for q in (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)]}
        for k in ("fg", "dr", "dl", "sp"):
            if it[k]:
                d[k] = it[k]
        d["r"], d["ex"] = it["role"], it.get("ex", 0)
        insts.append(d)
        used.add(it["group"])
    groups = [{"id": g, "label": lab, "color": list(col), "shell": shell, "kind": kind} for g, (lab, col, shell, kind) in GROUPS.items() if g in used]

    REST = {"pair": [[0, 0, 0]], "lid": [[0, 0, LIFT]]}
    KF = {
        1: {"pair": [[0, 180, PZ]]},
        2: {"pair": [[0, 180, PZ], [350, 180, PZ], [1350, 0, PZ], [2300, 0, 0]]},
        6: {"lid": [[0, 180, LIFT]]},
        7: {"lid": [[0, 180, LIFT], [1300, 180, LIFT], [2450, 0, LIFT]]},
        8: {"lid": [[0, 0, LIFT], [150, 0, LIFT], [1150, 180, LIFT]]},
        9: {"lid": [[0, 180, LIFT], [250, 180, LIFT], [1250, 0, LIFT], [2450, 0, FLOAT], [3900, 0, FLOAT], [4250, 0, 0]]},
    }
    lz = lid_c[2] + LIFT
    T = lambda yaw, pitch, dist, tg: {"yaw": yaw, "pitch": pitch, "dist": dist, "target": [round(q, 2) for q in tg]}
    K = 1.2                                                   # 4셀보다 넓어 조금 멀리서
    S = [
        dict(t="아래 짝 3개 납땜", only="pair", ms=3000, cam=T(-64, 40, 140 * K, (0, 0, pair_c[2] + PZ)),
             d=["짝 1–2 · 3–4 · 5–6 = 스프링 접점(셀 1 · 3 · 5 자리) + 버튼 접점(셀 2 · 4 · 6 자리).",
                "두 접점의 탭 끝을 마주 보게 놓되, 탭 끝 사이를 Ø0.8 선 굵기쯤(약 0.7 mm) 띄웁니다. 붙이면 칸에 빡빡하게 걸립니다.",
                "판 밖에서 탭 끝 구멍에 Ø0.8 선을 ㄷ자로 걸어 납땜합니다. 판 위에서 납땜하면 PLA가 녹습니다.",
                "납은 구멍 둘레에만 얇게. 멀티미터로 짝마다 양 끝이 0 Ω인지 봅니다."]),
        dict(t="④ 아래 접점판에 짝 넣기", ms=3400, cam=T(-64, 42, 215 * K, (0, 0, 10)),
             d=["판 자리 옆 표시를 봅니다: ◎ = 스프링 자리, ● = 버튼 자리.",
                "선과 납땜한 곳이 판의 깊은 홈(납땜 자리)에 들어가게 짝을 뒤집어 넣습니다. 3쌍 모두 같은 방법.",
                "손으로 가볍게 눌러 들어가야 합니다. 빡빡하면 1단계의 탭 끝 사이가 좁은 것입니다."]),
        dict(t="③ 본체 얹고 바닥 나사 6개", ms=5000, cam=T(-64, 12, 330 * K, (0, 0, 26)), cam2=dict(at=1000, **T(-64, -38, 250 * K, (0, 0, 8))),
             d=["아래 접점판 핀 2개에 본체 밑면 구멍을 맞춰 얹습니다. 핀 자리가 비대칭이라 한 방향으로만 들어갑니다.",
                "팩을 뒤집어 밑에서 3 × 10 접시머리 6개(네 모서리 + 가운데 2)를 조입니다. 가운데 2개 먼저, 모서리는 대각선 순서로."]),
        dict(t="본체 자석 12장 (6곳 × 2장)", ms=4200, xray=True, cam=T(-64, 32, 270 * K, (0, 0, ZL - 8)),
             d=["자석 자리는 네 모서리 + 긴 변 가운데 근처 2곳, 모두 6곳입니다.",
                "자석 두 장을 서로 붙인 채로, 넓은 접시 구멍이 위로 보이게 넣습니다. 저절로 붙은 그대로가 맞는 방향입니다.",
                "3 × 10(있으면 3 × 12)으로 조입니다. 머리가 자석에 닿으면 바로 멈춥니다. 나사 머리는 자석 면 아래에."]),
        dict(t="셀 6개", ms=3200, cam=T(-64, 42, 290 * K, (0, 0, ZL)),
             d=["셀 1 · 3 · 5는 + 가 위, 셀 2 · 4 · 6은 − 가 위입니다 (화면 빨강 = + 위, 파랑 = − 위).",
                "측정 구멍 쪽 짧은 변에 셀 1 · 6이 있고, 1 → 2 → 3 줄과 6 → 5 → 4 줄이 나란히 있습니다. 번호는 화면 꼬리표를 봅니다. 한 줄에서 위 방향이 번갈아 바뀝니다."]),
        dict(t="위 짝 2개 · 패드 납땜, ① 위 접점판에 넣기", only="lid", ms=3400, cam=T(-64, 44, 190 * K, (0, 0, lz)),
             d=["짝 2–3 · 4–5 = 스프링 접점(셀 2 · 4 자리) + 버튼 접점(셀 3 · 5 자리). 1단계와 같이 탭 끝 사이 약 0.7 mm 띄워 판 밖에서 납땜.",
                "단독 접점: 셀 1 자리 = 버튼(팩 +), 셀 6 자리 = 스프링(팩 −).",
                "측정 패드(버튼 접점 2개)를 셀 1 · 6 단독 접점에 짧은 선으로 하나씩 납땜합니다. 패드 + 는 셀 1 쪽, 패드 − 는 셀 6 쪽.",
                "위 접점판을 겉면이 아래로 가게 뒤집어 놓고 ◎ · ● 표시에 맞춰 넣습니다. 짝 선은 가운데 홈, 패드 선은 판 뒤 홈(깊이 3.1)에 눕혀 넣습니다."]),
        dict(t="② 뚜껑 몸통과 위 접점판 합치고 위 나사 6개", only="lid", ms=5000, cam=T(-64, 30, 230 * K, (0, 0, lz)),
             d=["뚜껑 몸통을 거꾸로 들고 위 접점판 핀 2개에 맞춰 얹습니다. 핀 자리가 비대칭이라 한 방향으로만 맞습니다.",
                "둘을 함께 뒤집고, 위 접점판 겉면에서 3 × 10 접시머리 6개(네 모서리 + 가운데 2)를 조입니다. 가운데 먼저, 모서리는 대각선 순서로."]),
        dict(t="뚜껑 자석 12장 (6곳 × 2장)", only="lid", ms=4600, cam=T(-64, 36, 230 * K, (0, 0, lz)),
             d=["뚜껑 묶음을 뒤집어 책상에 놓습니다.",
                "맞는 자석 고르기: 자석 하나를 본체 자석 위에 올려 봅니다. 당겨 붙고 위에서 좁은 구멍(평평한 면)이 보이면 뚜껑용입니다.",
                "그 자석의 평평한 면에 한 장을 더 붙이고, 더 붙인 장이 안쪽으로 가게 넣습니다.",
                "3 × 10으로 조입니다. 뚜껑 쪽은 3 × 10만 씁니다 (모서리 자석은 위 나사와 같은 줄)."]),
        dict(t="덮기", ms=5600, cam=T(-64, 18, 360 * K, (0, 0, ZL + 6)),
             d=["본체와 뚜껑 가장자리의 볼록 줄 · 홈이 맞물리는 방향으로 얹습니다. 한 방향으로만 맞습니다.",
                f"얹으면 스프링이 받쳐 약 {FLOAT:.0f} mm 떠 있습니다. 눌러 닫으면 자석 6곳이 잡습니다."]),
    ]
    for k, s in enumerate(S, 1):
        s["kf"] = {g: KF.get(k, {}).get(g, REST[g]) for g in ("pair", "lid")}

    TAGS = []

    def tag(p, text, step, fg=None, t0=0, t1=None):
        d = {"p": [round(q, 2) for q in p], "t": text, "k": step, "t0": t0}
        if fg:
            d["fg"] = fg
        if t1:
            d["t1"] = t1
        TAGS.append(d)

    zb = pair_bb[2] - 3
    for p_, q_ in s6.BOT_PAIRS:
        (x1, y1), (x2, y2) = s6.CELLS[p_], s6.CELLS[q_]
        tag(((x1 + x2) / 2, (y1 + y2) / 2, zb), f"{p_}–{q_} 짝", 1, "pair")
    tag((0, 0, zb - 7), "탭 끝 사이 약 0.7 mm (붙이지 않음)", 1, "pair", 1200)
    zt = pair_bb[5] + 4
    for s_, (x, y) in s6.CELLS.items():
        tag((x, y, zt), f"{s_} {'스프링' if s6.BOT_TYPE[s_] == 'spring' else '버튼'}", 2, "pair", 2300)
    tag((-s6.BX / 2 - 12, 0, 0), "측정 구멍 쪽", 2)
    tag((-s6.BX / 2 - 12, 0, 0), "측정 구멍 쪽", 5)
    tag((0, -s6.BY / 2 - 6, -6), "밑에서 나사 6개", 3, None, 1300)
    m0 = s3.MAGS[0]
    tag((m0[0], m0[1], ZL + 13), "빨강(바깥) + 주황(안쪽) 2장 × 6곳", 4, None, 400)
    for s_, (x, y) in s6.CELLS.items():
        tag((x, y, cell_top + 5), f"{s_}  {'+ 위' if s6.UP[s_] else '− 위'}", 5, None, 700)
    zc = ctop_bb[2] - 4
    tag((13, -13, zc), "2–3 짝", 6, "lid", 500)
    tag((13, 13, zc), "4–5 짝", 6, "lid", 500)
    tag((-26, -16, zc), "1 버튼 (팩 +)", 6, "lid", 1100)
    tag((-26, 16, zc), "6 스프링 (팩 −)", 6, "lid", 1100)
    tag((-13, -5, zc - 7), "패드 + · − (짧은 선으로 1 · 6에)", 6, "lid", 1700)
    tag((0, -s6.BY / 2 - 4, lid_bb[2] - 6), "핀 2개에 맞춰 얹기", 7, "lid", 0, 1300)
    tag((0, -s6.BY / 2 - 4, lid_bb[5] + 6), "함께 뒤집고 위에서 나사 6개", 7, "lid", 2500)
    tag((m0[0], m0[1], lid_bb[2] - 9), "파랑(바깥) + 주황(안쪽) 2장 × 6곳", 8, "lid", 1400)
    tag((0, -s6.BY / 2 - 4, ZL + 14), f"얹으면 약 {FLOAT:.0f} mm 뜸 → 눌러 닫기", 9, None, 2500, 4000)
    tag((0, -s6.BY / 2 - 4, ZL + 14), "닫힘: 자석이 잡음", 9, None, 4300)

    tools = [
        ["구분", "이름", "수량", "메모"],
        ["출력", "① 위 접점판", "1", "겉면에 측정 구멍 2개, 나사 자리 6곳"],
        ["출력", "② 뚜껑 몸통", "1", "밑면에 자석 자리 6곳"],
        ["출력", "③ 본체", "1", "윗면에 자석 자리 6곳"],
        ["출력", "④ 아래 접점판", "1", "팩 바닥, 나사 자리 6곳 · 핀 2개"],
        ["구매", "18650 셀", "6", "같은 종류 · 같은 충전 상태로"],
        ["구매", "스프링 접점 (Keystone 5201)", "6", "아래 3 · 위 3"],
        ["구매", "버튼 접점 (Keystone 5223)", "8", "아래 3 · 위 3 · 측정 패드 2"],
        ["구매", "접시 자석 Ø7.7 × 3", "24", "본체 12 · 뚜껑 12, 한 자리에 2장씩"],
        ["구매", "3 × 10 접시머리 철판피스", "24", "바닥 6 · 위 접점판 6 · 자석 12"],
        ["구매", "Ø0.8 주석 도금 선 (또는 저항 다리)", "짝 5개 + 패드 2", "아래 짝 3 · 위 짝 2 · 패드 선 2"],
        ["공구", "십자 드라이버, 인두 · 실납 · 플럭스, 멀티미터, 캘리퍼스", "", ""],
    ]
    checks = [
        "멀티미터 빨강 리드를 패드 +(셀 1 쪽), 검정 리드를 패드 −(셀 6 쪽)에 대어 양수 전압이 나온다. 셀 6개 직렬이라 약 21 ~ 25 V.",
        "정상보다 7 V쯤(셀 두 개 몫) 낮으면 셀 하나가 거꾸로, 0 V 근처면 짝 납땜이나 패드 선이 끊긴 것이다.",
        "뚜껑이 뜨지 않고 붙어 있고, 팩을 흔들어도 전압이 끊기지 않는다.",
        "측정 패드 자리는 4셀 측정 자리와 같은 좌표라 측정 스테이션 브래킷을 그대로 쓴다. 처음 한 번은 전극이 패드에 닿는지 눈으로 본다.",
        "팔레트에는 6셀 받침틀(+ 6셀 막는 블록)을 쓴다. 4셀 막는 블록은 6셀 팩에 닿는다. 뚜껑 놓는 자리는 6셀 뚜껑 자리 블록.",
    ]
    cautions = [
        ["4셀 부품과 섞지 않기.", "크기 · 나사 · 핀 자리가 다릅니다. 네 부품 모두 6셀 출력으로 씁니다."],
        ["짝 탭 끝 붙이지 않기.", "탭 끝 사이 약 0.7 mm에 맞춰 놓은 자리입니다."],
        ["패드 선은 홈 안에.", "패드 선이 판 뒤 홈보다 볼록하면 위 접점판과 뚜껑 사이가 뜹니다. 납땜 덩어리도 얇게."],
        ["자석 나사를 더 돌리지 않기.", "한 번 조인 뒤에는 풀지 않는 편이 좋습니다. 나사 머리가 자석 면보다 나오면 그만큼 뚜껑이 뜹니다."],
        ["핀은 깎지 않기.", "위 · 아래 접점판 핀은 한 방향으로만 맞게 비대칭으로 둔 것입니다."],
        ["셀 방향.", "한 줄에서 + 위 · − 위가 번갈아 바뀝니다. 넣기 전에 한 번 더 봅니다."],
    ]
    data = {"title": "6셀 팩 하우징 조립 설명서",
            "subtitle": "2026-12-20 · 6셀 하우징(밑구멍 Ø2.2 · 벽 1.2, 오늘 넣은 6팩 폴더 출력 파일) 기준. 셀 2줄 × 3, 직렬 1 → 6 (팩 + = 셀 1, 팩 − = 셀 6). "
                        "뒤집어서 하는 단계는 화면에서도 뒤집힙니다. 실물로 조립해 보기 전 판입니다.",
            "meshes": meshes, "instances": insts, "groups": groups, "steps": S, "tags": TAGS,
            "fg": {"pair": pair_c, "lid": lid_c}, "tools": tools, "checks": checks, "cautions": cautions,
            "unverified": "6셀은 아직 실물로 조립해 보지 않았습니다. 접점이 칸에 힘 없이 들어가는지, 패드 선이 홈에 들어가는지, 뚜껑이 잘 닫히는지 결과를 알려 주세요."}
    html = (HERE / "viewer_manual6_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    html = html.replace("<title>4셀 팩 하우징 v7 조립 설명서 (자석 2장 겹침) — 시뮬레이션</title>", f"<title>{data['title']}</title>\n<meta name=\"claude:search\" content=\"18650 셀 6개 배터리 팩 하우징을 조립하는 순서를 3D로 보여 주는 설명서. 아홉 단계를 차례로 재생하거나 단계를 골라 볼 수 있고, 준비물 표와 조립 뒤 확인 · 주의 사항이 탭에 있습니다. 조립 매뉴얼, 3D 조립 시뮬레이션.\">")
    html = html.replace("const DONE_CAM = { yaw: -64, pitch: 24, dist: 330, target: [0, 0, 44] };", "const DONE_CAM = { yaw: -64, pitch: 24, dist: 400, target: [0, 0, 44] };")
    OUT.write_text(html, encoding="utf-8")
    tri = sum(mm["n"] for mm in meshes.values())
    print(f"설명서: 형상 {len(meshes)}종, 부품 {len(insts)}개, 삼각형 {tri}, 파일 {len(html.encode('utf-8')) / 1e6:.2f} MB → {OUT}")


if __name__ == "__main__":
    main()
