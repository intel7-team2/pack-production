"""4셀 팩 하우징 시안 3 (틈 줄이기) 조립 설명서 시뮬레이션 (2026-12-12).

build_manual_1211.py (v7 자석 2장 겹침)와 같은 9단계 · 같은 화면 틀(viewer_manual_template.html).
부품만 시안 3(pack_v8.OPT["S3"])으로 바꾼다:
  - 네 출력 부품 = pack_v8.bottom8 · body8 · lid8 · top8 (칸 12.6 × 11.8 · 깊이 0.8 · 납땜 자리 · 맞은편 홈)
  - 접점 자리 = pack_v8.pos8 (짝 탭 끝 사이 0.7), 칸 깊이 0.8만큼 접점이 0.2 더 들어감, 스프링 눌림 2.7
  - 바닥 나사 모서리 4개 · 위 나사 모서리 4 + 가운데 1, 아래 접점판 핀은 변 가운데
  - 자석 2장 겹침 · 본체 높이는 v7 자석 겹침과 같음
주소 끝에 #shot=N 을 붙이면 N단계가 끝난 모습만 화면 가득 그린다(설명서 그림 찍기용, N = 0이면 완성 모습).

실행 (3d-housing/v10/model 에서, CadQuery 2.8 이 있는 파이썬):
    python build_manual_s3_1212.py [출력 html]
기본 결과: ../팩_시안3_조립설명서_시뮬레이션_1212.html
"""
import json
import math
import sys
from pathlib import Path

import pack_model as b
import pack_top as t
import pack_v7 as v
import pack_v8 as p8
import build_v7mag as mg
from build_v7 import located
from build_viewer import mesh_blob

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "팩_시안3_조립설명서_시뮬레이션_1212.html"

O = p8.OPT["S3"]
H3 = p8.H8(O)
S3 = p8.stack("S3")
_, P_BOT, P_TOP = p8.pos8(O)
DQ = O["depth"]                                   # 칸 깊이 0.8
Z_BOT_BACK = t.BOT_T - DQ                         # 아래 접점 뒷면 5.2
FACE_BOT = Z_BOT_BACK + b.CT_T                    # 아래 접점 앞면
Z_TOP_BACK = H3["Z_TP"] + DQ                      # 위 접점 뒷면
SPL = round(v.SPRING_FREE7 - S3["press"], 3)     # 눌린 스프링 길이 (눌림 2.7)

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


SHOT = """<style>body.shot #side,body.shot #bar,body.shot #cap,body.shot #prog{display:none}body.shot #app{grid-template-columns:1fr}</style>
<script>
(function () { const m = /shot=(\\d+)/.exec(location.hash); if (!m) return; const n = +m[1]; document.body.classList.add("shot");
  const go = () => { if ($("#msg").style.display !== "none") { setTimeout(go, 50); return; }
    setStep(n); st.c2 = true; const s = cur(); const q = /cam=([-\d.]+),([-\d.]+),([-\d.]+),([-\d.]+)/.exec(location.hash);
    camTo(q ? { yaw: +q[1], pitch: +q[2], dist: +q[3], target: [0, 0, +q[4]] } : s ? stepCam(s.cam2 || s.cam) : stepCam(DONE_CAM), 1);
    if (D.xtags) { const orig = drawTags; drawTags = function (vp, w, h, dpr, F) { orig(vp, w, h, dpr, F);
      const col = getComputedStyle(document.documentElement).getPropertyValue("--tag").trim(); tctx.font = '600 14px "Malgun Gothic",sans-serif'; tctx.textAlign = "right"; tctx.textBaseline = "middle";
      for (const g of D.xtags) { const P = project(g.p, vp, w, h); if (!P) continue; const tw = tctx.measureText(g.t).width + 14;
        tctx.fillStyle = "#fff"; tctx.beginPath(); tctx.roundRect(P[0] - tw, P[1] - 12, tw, 24, 5); tctx.fill(); tctx.strokeStyle = col; tctx.lineWidth = 1.2; tctx.stroke();
        tctx.fillStyle = col; tctx.fillText(g.t, P[0] - 7, P[1] + 0.5); } }; }
    const hold = () => { st.t0 = -1e7; st.anim = null; requestAnimationFrame(hold); }; hold();
    setTimeout(() => { document.title = "READY"; }, 400); };
  go(); })();
</script>
"""


def s3_items(items):
    """v7 자석 겹침 목록(kind_items 's2')을 시안 3 부품으로 바꾼다."""
    sb = next(it for it in items if it["role"] == "sb")
    st_ = next(it for it in items if it["role"] == "st")
    spring, button = t.contact_real(True, spring_len=SPL), t.contact_real(False)
    out = []
    for it in items:
        r, d = it["role"], dict(it)
        if r in ("sb", "st"):
            continue
        if r == "bottom":
            d.update(key="bottom_s3", shape=p8.bottom8(O))
        elif r == "body":
            d.update(key="body_s3", shape=p8.body8(O), pos=(0, 0, t.BOT_T))
        elif r == "lid":
            d.update(key="lid_s3", shape=p8.lid8(O), pos=(0, 0, H3["Z_LID"]))
        elif r == "top":
            d.update(key="top_s3", shape=p8.top8(O), pos=(0, 0, H3["Z_TP"]))
        elif r in ("ct_bot", "ct_top"):
            s_ = it["name"].split("_")[2]
            px, py, pa = (P_BOT if r == "ct_bot" else P_TOP)[s_]
            sp = (v.BOT_TYPE7 if r == "ct_bot" else v.TOP_TYPE7)[s_] == "spring"
            d.update(pos=(px, py, Z_BOT_BACK if r == "ct_bot" else Z_TOP_BACK), rz=pa,
                     key="ct_spring_s3" if sp else "ct_button", shape=spring if sp else button)
        elif r == "cell":
            s_ = it["name"].split("_")[1]
            cx, cy = b.SLOTS[s_]
            d.update(pos=(cx, cy, FACE_BOT + SPL if v.UP7[s_] else FACE_BOT + v.BTN_UP + v.CELL_L7))
        elif r == "w_bot":
            p0, p1 = ("A", "B") if "_ab" in it["name"] else ("D", "C")
            d.update(key=f"w_{p0}{p1}_s3", shape=v.staple7(v.tab_hole7(*P_BOT[p0]), v.tab_hole7(*P_BOT[p1]), Z_BOT_BACK, True))
        elif r == "w_top":
            d.update(key="w_BC_s3", shape=v.staple7(v.tab_hole7(*P_TOP["B"]), v.tab_hole7(*P_TOP["C"]), Z_TOP_BACK, False))
        out.append(d)
    for i, (sx, sy) in enumerate(p8.BOT_SCREWS8):
        out.append(dict(sb, name=f"sb_s3_{i}", pos=(sx, sy, v.BOT_HEAD7)))
    for i, (sx, sy) in enumerate(p8.TOP_SCREWS8):
        out.append(dict(st_, name=f"st_s3_{i}", pos=(sx, sy, H3["TOTAL"] - t.TOP_CSK_SINK5 - 0.45)))
    return out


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
    items = s3_items(mg.kind_items(base, "s2"))
    for it in items:
        r = it["role"]
        it["st"] = STEP[r]
        it["fg"] = FG.get(r)
        it["dr"], it["dl"] = timing(it)
        it["sp"] = r in SPIN

    by = lambda *rs: [it for it in items if it["role"] in rs]
    H = H3
    ZL, TOTAL = H["Z_LID"], H["TOTAL"]
    lid_bb, pair_bb = bbox(by("lid", "top")), bbox(by("ct_bot", "w_bot"))
    cell_top = bbox(by("cell"))[5]
    ctop_bb = bbox(by("ct_top"))
    cbot_bb = pair_bb
    lid_c = [0.0, 0.0, round((lid_bb[2] + lid_bb[5]) / 2, 2)]
    pair_c = [0.0, 0.0, round((pair_bb[2] + pair_bb[5]) / 2, 2)]
    LIFT, FLOAT, PZ = 46.0, round(S3["press"], 2), 26.0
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
        d["r"], d["ex"] = it["role"], it.get("ex", 0)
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
                "두 접점의 탭 끝을 마주 보게 놓되, 탭 끝 사이를 Ø0.8 선 굵기쯤(약 0.7 mm) 띄웁니다. 탭 끝끼리 붙이면 칸에 빡빡하게 걸립니다.",
                "판 밖에서 탭 끝 구멍에 Ø0.8 선을 ㄷ자로 걸어 납땜합니다. 판 위에서 납땜하면 PLA가 녹습니다.",
                "납은 구멍 둘레에만 얇게 올립니다. 셀이 닿는 앞면 쪽으로 1 mm 넘게 볼록하면 판이 뜹니다.",
                "멀티미터로 짝 양 끝이 0 Ω인지 봅니다."]),
        dict(t="④ 아래 접점판에 짝 넣기", ms=3400, cam=T(-64, 42, 215, (0, 0, 10)),
             d=["판 자리 옆 표시를 봅니다: ◎ = 스프링 자리(B · D), ● = 버튼 자리(A · C).",
                "선과 납땜한 곳이 판 가운데 깊은 홈(납땜 자리)에 들어가게 짝을 뒤집어 자리에 넣습니다.",
                "칸이 넓어지고 돌기가 없어져 손으로 가볍게 눌러 들어가야 합니다. 들어간 접점은 판 윗면보다 나오지 않습니다.",
                "빡빡하면 1단계의 탭 끝 사이가 좁은 것입니다. 힘으로 누르지 말고 짝 간격을 다시 봅니다."]),
        dict(t="③ 본체 얹고 바닥 나사 4개", ms=5000, cam=T(-64, 12, 330, (0, 0, 26)), cam2=dict(at=1000, **T(-64, -38, 250, (0, 0, 8))),
             d=["아래 접점판 변 가운데의 핀 2개에 본체 밑면 구멍을 맞춰 얹습니다. 핀 거리가 달라 한 방향으로만 들어갑니다.",
                "팩을 뒤집어 밑에서 3 × 10 접시머리 4개(네 모서리)를 대각선 순서로 조금씩 조입니다. 머리가 밑면보다 3 mm 안으로 들어갑니다."]),
        dict(t="본체 자석 8장 (모서리 4곳 × 2장)", ms=3800, xray=True, cam=T(-64, 32, 270, (0, 0, ZL - 8)),
             d=["자석 두 장을 서로 붙인 채로, 넓은 접시 구멍이 위로 보이게 모서리 자리에 넣습니다. 저절로 붙은 그대로가 맞는 방향입니다.",
                "3 × 10(있으면 3 × 12)으로 조입니다. 머리가 자석에 닿으면 바로 멈춥니다.",
                "다 넣으면 자석 면이 본체 윗면과 거의 같은 높이이고, 나사 머리는 자석 면 아래에 있어야 합니다."]),
        dict(t="셀 4개", ms=3000, cam=T(-64, 42, 290, (0, 0, ZL)),
             d=["본체 윗면 가운데 + 표시 쪽 B · D는 + 가 위, − 표시 쪽 A · C는 − 가 위로 넣습니다."]),
        dict(t="위 짝 납땜, ① 위 접점판에 위 접점 넣기", only="lid", ms=3000, cam=T(-64, 44, 190, (0, 0, lz)),
             d=["B–C 짝 = 버튼 접점(B) + 스프링 접점(C). 1단계와 같이 탭 끝 사이를 약 0.7 mm 띄우고 판 밖에서 납땜합니다.",
                "위 접점판을 측정 구멍 줄이 앞에 오게 둔 채 좌우로 뒤집어(겉면이 아래로) 놓고 자리 표시 ◎ · ●에 맞춰 넣습니다: B–C 짝, 단독 A(스프링), 단독 D(버튼).",
                "B–C 짝의 선과 납땜한 곳은 판 가운데 깊은 홈에 들어갑니다. 단독 A · D는 측정 구멍 바로 밑 자리입니다."]),
        dict(t="② 뚜껑 몸통과 위 접점판 합치고 위 나사 5개", only="lid", ms=5000, cam=T(-64, 30, 230, (0, 0, lz)),
             d=["뚜껑 몸통을 거꾸로 들고, 위 접점판 가운데 양옆 핀 2개에 맞춰 얹습니다. 핀 거리가 달라 한 방향으로만 맞습니다.",
                "둘을 함께 뒤집고, 위 접점판 겉면에서 3 × 10 접시머리 5개(네 모서리 + 가운데)를 조입니다. 가운데를 먼저, 모서리는 대각선 순서로."]),
        dict(t="뚜껑 자석 8장 (모서리 4곳 × 2장)", only="lid", ms=4400, cam=T(-64, 36, 230, (0, 0, lz)),
             d=["뚜껑 묶음을 뒤집어 책상에 놓습니다.",
                "맞는 자석 고르기: 자석 하나를 4단계에서 넣은 본체 자석 위에 올려 봅니다. 당겨 붙고 위에서 좁은 구멍(평평한 면)이 보이면 뚜껑용입니다.",
                "그 자석의 평평한 면에 한 장을 더 붙이고, 더 붙인 장이 안쪽으로 가게 자리에 넣습니다.",
                "3 × 10으로 조입니다. 뚜껑 쪽은 3 × 10만 씁니다. 네 모서리 모두 위 나사와 같은 줄이라 긴 나사는 위 나사 구멍까지 뚫고 나갑니다."]),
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
    tag((0, 0, zb - 7), "탭 끝 사이 약 0.7 mm (붙이지 않음)", 1, "pair", 1200)
    zt = cbot_bb[5] + 4
    for s_, (x, y) in b.SLOTS.items():
        tag((x, y, zt), f"{s_} {'스프링' if s_ in 'BD' else '버튼'}", 2, "pair", 2300)
    tag((-b.BODY / 2 - 10, 0, 0), "앞 = 측정 구멍 줄", 2, None, 0)
    tag((-b.BODY / 2 - 10, 0, 0), "앞 = 측정 구멍 줄", 5, None, 0)
    tag((0, -b.BODY / 2 - 6, -6), "밑에서 나사 4개 (머리가 밑면보다 3 mm 안으로)", 3, None, 1300)
    tag((-m, -m, ZL + 13), "빨강(바깥) + 주황(안쪽) 2장", 4, None, 400)
    tag((m, -m, ZL + 24), "머리가 자석에 닿으면 멈춤", 4, None, 2000)
    for s_, (x, y) in b.SLOTS.items():
        tag((x, y, cell_top + 5), f"{s_}  {'+ 위' if v.UP7[s_] else '− 위'}", 5, None, 700)
    zc = ctop_bb[2] - 4                                        # 위 접점 밑(뒤집으면 위)
    tag((13, 0, zc), "B–C 짝", 6, "lid", 500)
    tag((-13, h, zc), "A 스프링", 6, "lid", 1100)
    tag((-13, -h, zc), "D 버튼", 6, "lid", 1100)
    tag((0, -b.BODY / 2 - 4, lid_bb[2] - 6), "핀 2개에 맞춰 얹기", 7, "lid", 0, 1300)
    tag((0, -b.BODY / 2 - 4, lid_bb[5] + 6), "함께 뒤집고 위에서 나사 5개", 7, "lid", 2500)
    tag((-m, -m, lid_bb[2] - 9), "파랑(바깥) + 주황(안쪽) 2장", 8, "lid", 1400)
    tag((m, -m, lid_bb[2] - 8), "뚜껑 쪽은 3 × 10만 (네 모서리 모두)", 8, "lid", 2500)
    tag((0, -b.BODY / 2 - 4, ZL + 14), f"얹으면 약 {FLOAT:.0f} mm 뜸 → 눌러 닫기", 9, None, 2500, 4000)
    tag((0, -b.BODY / 2 - 4, ZL + 14), "닫힘: 자석이 잡음", 9, None, 4300)

    tools = [
        ["구분", "이름", "수량", "메모"],
        ["출력", "① 위 접점판", "1", "겉면에 측정 구멍 2개와 + · − 표시, 나사 자리 5곳"],
        ["출력", "② 뚜껑 몸통", "1", "밑면 모서리에 자석 자리 4곳"],
        ["출력", "③ 본체", "1", "윗면 가운데에 셀 방향 표시 + · −"],
        ["출력", "④ 아래 접점판", "1", "팩 바닥, 나사 자리 4곳 · 변 가운데 핀 2개"],
        ["구매", "18650 셀", "4", ""],
        ["구매", "스프링 접점 (Keystone 5201)", "4", "아래 2 · 위 2"],
        ["구매", "버튼 접점 (Keystone 5223)", "4", "아래 2 · 위 2"],
        ["구매", "접시 자석 Ø7.7 × 3", "16", "본체 8 · 뚜껑 8, 한 자리에 2장씩"],
        ["구매", "3 × 10 접시머리 철판피스", "17", "바닥 4 · 위 접점판 5 · 자석 8. 본체 자석 4곳은 3 × 12가 있으면 그것을 씀"],
        ["구매", "Ø0.8 주석 도금 선 (또는 저항 다리)", "짝 3개분", "아래 짝 2 · 위 짝 1"],
        ["공구", "십자 드라이버, 인두 · 실납 · 플럭스, 멀티미터, 캘리퍼스", "", ""],
    ]
    checks = [
        "멀티미터 빨강 리드를 D 구멍(+ 표시), 검정 리드를 A 구멍(− 표시)에 대어 양수 전압이 나온다.",
        "0 V 근처이거나 정상의 절반쯤이면 셀이 거꾸로 들어갔거나 짝 납땜이 끊긴 것이다. 셀 방향과 짝 저항(0 Ω)을 다시 본다.",
        "뚜껑 네 모서리가 뜨지 않고 붙어 있고, 팩을 흔들어도 전압이 끊기지 않는다.",
        "틈 세 곳을 캘리퍼스나 틈새 게이지로 잰다: 위 접점판 ↔ 뚜껑, 아래 접점판 ↔ 본체, 뚜껑 ↔ 본체 이음. 이전 v7은 0.4 · 0.8 · 0.65 mm였다.",
        "측정 스테이션에는 측정 구멍 줄이 스토퍼 쪽으로 가게 놓는다. 그러면 파랑(−) 단자가 A, 빨강(+) 단자가 D에 닿는다. 팩 높이는 v7과 같다.",
    ]
    cautions = [
        ["v7 부품과 섞지 않기.", "나사 자리와 핀 자리가 바뀌어 v7 본체 · 뚜껑 · 접점판과 맞지 않습니다. 네 부품을 모두 이번 출력으로 씁니다."],
        ["짝 탭 끝 붙이지 않기.", "짝 자리는 탭 끝 사이 약 0.7 mm에 맞춰 놓았습니다. 붙여서 납땜하면 칸에 빡빡하게 걸립니다."],
        ["자석 나사를 더 돌리지 않기.", "3 × 10이 자석 2장을 지나면 제대로 무는 나사산이 약 1.75 mm뿐입니다. 한 번 조인 뒤에는 풀지 않는 편이 좋습니다."],
        ["나사 머리가 자석 면보다 나오면 안 됨.", "본체 자석과 뚜껑 자석 사이가 0 ~ 0.1 mm라, 머리가 나오면 그만큼 뚜껑이 뜹니다."],
        ["핀은 깎지 않기.", "위 · 아래 접점판 핀은 한 방향으로만 맞게 거리를 다르게 한 것입니다. 그대로 끼워집니다."],
        ["셀 방향.", "하나라도 거꾸로면 전압이 0이거나 정상의 절반쯤으로 낮게 나옵니다. 넣기 전에 본체 + · − 표시를 봅니다."],
    ]

    data = {"title": "4셀 팩 하우징 시안 3 조립 설명서 (틈 줄이기)",
            "subtitle": "2026-12-12 · 12-11에 뽑은 시안 3(PRINT_s3_틈줄이기_1211) 기준. 화면 앞쪽이 측정 구멍 줄(A · D)이고 왼쪽이 A입니다. "
                        "뒤집어서 하는 단계는 부품이 화면에서도 뒤집힙니다(측정 구멍 줄을 앞에 둔 채 좌우로). 실물로 확인하기 전 판입니다.",
            "meshes": meshes, "instances": insts, "groups": groups, "steps": S, "tags": TAGS,
            "fg": {"pair": pair_c, "lid": lid_c}, "tools": tools, "checks": checks, "cautions": cautions,
            "unverified": "시안 3은 처음 뽑는 것이라 아직 실물로 확인하지 못했습니다. 접점이 칸에 힘 없이 들어가는지, 틈 세 곳이 얼마인지, 뚜껑이 잘 붙는지 결과를 알려 주세요."}
    html = (HERE / "viewer_manual_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    html = html.replace("<title>4셀 팩 하우징 v7 조립 설명서 (자석 2장 겹침) — 시뮬레이션</title>", f"<title>{data['title']} — 시뮬레이션</title>")
    html = html.replace("</body>", SHOT + "</body>")
    OUT.write_text(html, encoding="utf-8")
    if len(sys.argv) > 2:                 # 찍기용 펼친 그림: python build_manual_s3_1212.py <html> <펼친 html>
        ex = [dict(i, p=[i["p"][0], i["p"][1], round(i["p"][2] + i["ex"], 3)],
                   bb=[i["bb"][0], i["bb"][1], round(i["bb"][2] + i["ex"], 2), i["bb"][3], i["bb"][4], round(i["bb"][5] + i["ex"], 2)]) for i in insts]
        def zmid(*rs):
            zs = [(i["bb"][2] + i["bb"][5]) / 2 for i in ex if i["r"] in rs]
            return round(sum(zs) / len(zs), 1)
        LX, LY = -25.5, 52.2                  # 화면 왼쪽 (보는 방향 yaw −58 ~ −64에서 팩 왼쪽 모서리 바깥)
        xt = [("위 나사 5개", ("st",)), ("① 위 접점판", ("top",)), ("위 접점 (B–C 짝 · 단독 A · D)", ("ct_top", "w_top")),
              ("② 뚜껑 몸통", ("lid",)), ("뚜껑 자석 2장 × 4곳 + 나사", ("ml", "sml")), ("셀 4개", ("cell",)),
              ("본체 자석 2장 × 4곳 + 나사", ("mb", "smb")), ("③ 본체", ("body",)), ("아래 접점 (A–B 짝 · D–C 짝)", ("ct_bot", "w_bot")),
              ("④ 아래 접점판", ("bottom",)), ("바닥 나사 4개", ("sb",))]
        data2 = dict(data, instances=ex, xtags=[{"p": [LX, LY, 100.0 if rs == ("cell",) else zmid(*rs)], "t": tx} for tx, rs in xt])
        h2 = (HERE / "viewer_manual_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data2, ensure_ascii=False))
        Path(sys.argv[2]).write_text(h2.replace("</body>", SHOT + "</body>"), encoding="utf-8")
        print("펼친 그림 꼬리표", data2["xtags"])
    tri = sum(mm["n"] for mm in meshes.values())
    print(f"설명서 시뮬레이션: 형상 {len(meshes)}종, 부품 {len(insts)}개, 삼각형 {tri}, 파일 {len(html.encode('utf-8')) / 1e6:.2f} MB → {OUT}")


if __name__ == "__main__":
    main()
