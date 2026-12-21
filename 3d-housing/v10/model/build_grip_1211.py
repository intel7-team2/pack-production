"""그리퍼 손가락 v1 목업 뷰어 (2026-12-11): 지금 손가락(셀용) ↔ v1, 열고 내려가기, 잡기, 들기, 나사 단면.
    python build_grip_1211.py [출력 html]   → 기본 ../그리퍼손가락_v1_목업_1211.html
"""
import json
import sys
from pathlib import Path

import cadquery as cq

import pack_model as b
import pack_v7 as v
import build_v7mag as mg
import jig_v7 as j
import grip_v1 as g
from build_v7 import located
from build_viewer import mesh_blob

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "그리퍼손가락_v1_목업_1211.html"
ALU, WHITE, JIGC, OLD, NEW, PAD, SCREW = (0.78, 0.80, 0.83), (0.93, 0.93, 0.92), (0.86, 0.85, 0.80), (0.22, 0.22, 0.24), (0.95, 0.60, 0.20), (0.15, 0.15, 0.16), (0.62, 0.63, 0.66)
UP = 45.0                       # 그리퍼를 들어 둔 높이
LIFT = 35.0
SY = (g.HOLE_PITCH / 2 - 1.0, g.HOLE_PITCH / 2 + 1.0)   # 단면: 나사 하나를 지나는 2 mm


def main():
    n = g.numbers()
    pack = [it for it in mg.kind_items(v.pack_items("v7"), "s2") if it["role"] in ("bottom", "body", "lid", "top")]
    L = lambda wp: wp.val()
    R = lambda wp: g.mirror_x(wp).val()
    screws_l = g.screw_left(-g.HOLE_PITCH / 2).union(g.screw_left(g.HOLE_PITCH / 2))
    # (key, 범례 그룹, 형상, 색, 나오는 단계, 마지막 단계, 움직임 그룹)
    parts = [("pallet", "base", b.make_jig().val(), ALU, 1, 5, None),
             ("guide", "base", j.make_guide_v7().val(), JIGC, 1, 5, None),
             ("body_g", "grip", g.body().val(), ALU, 1, 5, "gB"),
             ("jaw_l", "grip", L(g.jaw_left()), ALU, 1, 5, "gL"), ("jaw_r", "grip", R(g.jaw_left()), ALU, 1, 5, "gR"),
             ("plate_l", "grip", L(g.plate_left()), WHITE, 1, 5, "gL"), ("plate_r", "grip", R(g.plate_left()), WHITE, 1, 5, "gR"),
             ("old_l", "old", L(g.old_finger_left()), OLD, 1, 1, "gL"), ("old_r", "old", R(g.old_finger_left()), OLD, 1, 1, "gR"),
             ("new_l", "new", L(g.finger_left()), NEW, 2, 5, "gL"), ("new_r", "new", R(g.finger_left()), NEW, 2, 5, "gR"),
             ("pad_l", "pad", L(g.pad_left()), PAD, 2, 5, "gL"), ("pad_r", "pad", R(g.pad_left()), PAD, 2, 5, "gR"),
             ("scr_l", "grip", screws_l.val(), SCREW, 1, 5, "gL"), ("scr_r", "grip", g.mirror_x(screws_l).val(), SCREW, 1, 5, "gR")]
    for it in pack:
        parts.append((f"pack_{it['role']}", "pack", located(it), tuple(it["color"]), 1, 5, "pk"))
    slab = cq.Workplane("XY").box(300, SY[1] - SY[0], 400, centered=(True, False, False)).translate((0, SY[0], -50)).val()
    for key, grp, shp, col, st, u, fg in list(parts):
        if key.startswith("old") or key in ("body_g",) or key.startswith("jaw"):
            continue
        sec = shp.intersect(slab)
        if sec.Volume() > 1e-3:
            parts.append((key + "_sec", "sec" if grp != "pack" else "pack", sec, col, 6, 0, None))

    meshes, insts = {}, []
    for key, grp, shp, col, st, u, fg in parts:
        meshes[key] = mesh_blob(shp, 0.03 if grp in ("new", "pad", "sec", "old") else 0.06, 0.3)
        bb = shp.BoundingBox()
        d = {"m": key, "g": grp, "p": [0, 0, 0], "rx": 0, "rz": 0, "c": [round(c, 3) for c in col], "st": st,
             "bb": [round(q, 2) for q in (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)]}
        if u:
            d["u"] = u
        if fg:
            d["fg"] = fg
        if st == 2 and grp in ("new", "pad"):
            d["dr"], d["dl"] = 12, 200 if grp == "new" else 700
        insts.append(d)
    groups = [{"id": "base", "label": "팔레트 + 받침틀 v7", "color": list(JIGC), "shell": False, "kind": "기존"},
              {"id": "pack", "label": "4셀 팩 v7", "color": [0.80, 0.76, 0.66], "shell": True, "kind": "출력"},
              {"id": "grip", "label": "그리퍼 · 흰 판 · 나사 (사진 어림 모양)", "color": list(WHITE), "shell": False, "kind": "기존"},
              {"id": "old", "label": "지금 손가락 (셀용, 어림 모양)", "color": list(OLD), "shell": False, "kind": "기존"},
              {"id": "new", "label": "손가락 v1 (이번 안)", "color": list(NEW), "shell": False, "kind": "출력"},
              {"id": "pad", "label": "고무 패드 (얇은 것, 1 mm로 그림)", "color": list(PAD), "shell": False, "kind": "구매"},
              {"id": "sec", "label": "단면 (나사 자리)", "color": list(NEW), "shell": False, "kind": "보기"}]

    o, c = g.OPEN_DX, g.PHOTO_DX
    K = lambda l, r, bb, pk: {"gL": l, "gR": r, "gB": bb, "pk": pk}
    mir = lambda l: [[q[0], q[1], q[2], -q[3]] for q in l]
    T = lambda yaw, pitch, dist, tg: {"yaw": yaw, "pitch": pitch, "dist": dist, "target": list(tg)}
    s1 = [[0, 0, UP, c]]
    s2 = [[0, 0, UP, c], [600, 0, UP, c], [1700, 0, UP, -o]]
    s3 = [[0, 0, UP, -o], [2000, 0, 0, -o]]
    s4 = [[0, 0, 0, -o], [1300, 0, 0, 0]]
    s5 = [[0, 0, 0, 0], [300, 0, 0, 0], [1900, 0, LIFT, 0]]
    still = [[0, 0, 0, 0]]
    front = T(-28, 16, 440, (0, 0, 112))
    steps = [
        dict(t="지금 손가락 — 셀을 잡던 블록", ms=3200, cam=front, kf=K(s1, mir(s1), [[0, 0, UP]], still),
             d=["지금 검은 손가락은 셀을 잡던 블록입니다(두께 약 27, 끝에 세로 홈). 사진 상태에서 가운데 틈이 약 20이라 팩 66은 들어가지 않습니다.",
                f"12-03에 알려 주신 값으로 그리퍼는 흰 판 바깥 폭 {g.OPEN_OUT:.0f}까지 열리고 {g.CLOSE_OUT:.0f}까지 닫힙니다. 사진(81.2)은 그 중간이었습니다."]),
        dict(t="손가락 v1 — 같은 자리, 같은 나사 2개", ms=3400, cam=front, kf=K(s2, mir(s2), [[0, 0, UP]], still),
             d=[f"기존 손가락을 떼고 같은 나사 구멍 2개(간격 약 {g.HOLE_PITCH:.0f})에 박습니다. 길이 {g.FL:.0f}도 그대로입니다.",
                f"두께만 27 → {g.FT:.0f}로 줄이고, 잡는 면은 평평하게 해서 얇은 고무 패드를 붙입니다.",
                f"판 아래로 {g.HANG:.0f} mm 더 내려옵니다. 이유는 4단계에서 보입니다."]),
        dict(t="열고 내려가기", ms=3000, cam=T(-22, 12, 400, (0, 0, 96)), kf=K(s3, mir(s3), [[0, 0, UP], [2000, 0, 0]], still),
             d=[f"다 연 상태에서 패드와 팩 사이가 한쪽 {n['open_clear']} mm 남습니다. 로봇 위치가 조금 어긋나도 닿지 않습니다.",
                f"손가락 아래 안쪽 모서리는 {g.CH_BOT} mm 깎아 두었습니다."]),
        dict(t="닫아서 잡기 — 본체와 뚜껑을 같이", ms=3600, cam=T(-20, 8, 330, (0, 0, 80)), kf=K(s4, mir(s4), still, still),
             d=[f"손가락 옆면의 가는 홈(이음 표시)을 본체와 뚜껑 이음에 맞추면 본체 {g.JOINT_MARK:.0f} mm와 뚜껑 · 윗판 {n['lid_grip']} mm를 같이 잡습니다.",
                "뚜껑만 잡으면 스프링(약 22 N)과 자석(약 23 N)이 거의 같아 본체가 빠질 수 있어서입니다.",
                f"닫힘 {g.CLOSE_OUT:.0f}까지 한쪽 {n['close_more']} mm가 남아 패드가 팩을 끝까지 누릅니다. 팩 윗면은 조(알루미늄 블록)보다 약 {n['top_to_jaw']} mm 아래입니다."]),
        dict(t="들어 올리기", ms=2600, cam=T(-28, 14, 460, (0, 0, 100)), kf=K(s5, mir(s5), [[0, 0, 0], [300, 0, 0], [1900, 0, LIFT]], [[0, 0, 0], [300, 0, 0], [1900, 0, LIFT]]),
             d=["팩만 들리고 받침틀은 팔레트에 남습니다(받침틀 틈 한쪽 0.6)."]),
        dict(t="단면 — 나사 자리", ms=2600, cam=T(0, 3, 180, (-26, 0, 62)), kf=K(still, still, still, still),
             d=["나사 하나를 지나게 2 mm로 잘라 앞에서 본 모습입니다.",
                f"나사(그림은 M2.6 × 8, 머리 Ø5)는 판 바깥에서 박습니다. 판 {g.PLATE_T}를 지나 손가락에 {n['screw_engage']} mm 물리고, 끝은 잡는 면에서 {n['screw_tip_to_face']} mm 안쪽입니다.",
                f"밑구멍은 Ø{g.HOLE_D} × 깊이 {g.HOLE_DEPTH:.0f}로 막혀 있어 패드 쪽으로 뚫리지 않습니다. 기존 나사가 9 mm보다 길면 구멍 바닥에 닿으니 8 mm 나사를 씁니다."]),
    ]
    tags = []
    tag = lambda p, t, k, t0=0, fg=None: tags.append({"p": [round(q, 2) for q in p], "t": t, "k": k, "t0": t0, **({"fg": fg} if fg else {})})
    zb = g.PLATE_BOT
    tag((0, -24, zb + 9), "가운데 틈 약 20", 1, 400, "gB")
    tag((0, -36, 70), "팩 66", 1, 1000)
    tag((-g.PLATE_OUT - 3, 0, zb + g.HOLE_UP + 6), f"같은 나사 구멍 2개", 2, 1700, "gL")
    tag((-g.PLATE_IN + 3, -g.FL / 2 - 2, zb + 6), f"두께 {g.FT:.0f} + 패드 {g.PAD_T:.0f}", 2, 2100, "gL")
    tag((-g.PLATE_IN + 3, -g.FL / 2 - 2, g.F_BOT + 3), f"판 아래로 {g.HANG:.0f}", 2, 2500, "gL")
    tag((-36, -g.FL / 2 - 4, 80), f"한쪽 {n['open_clear']} 남음", 3, 2100, "gL")
    tag((-g.PLATE_IN + 3, -g.FL / 2 - 2, g.JOINT), "이음 표시 = 본체 · 뚜껑 이음", 4, 1400, "gL")
    tag((g.PLATE_IN - 3, -g.FL / 2 - 2, g.JOINT - 5), f"본체 {g.JOINT_MARK:.0f}", 4, 1900, "gR")
    tag((g.PLATE_IN - 3, -g.FL / 2 - 2, g.JOINT + 12), f"뚜껑 · 윗판 {n['lid_grip']}", 4, 2300, "gR")
    tag((0, -12, g.PACK_TOP + 3), f"조까지 {n['top_to_jaw']}", 4, 2700)
    tag((-42, -44, 10), "받침틀은 그대로", 5, 1900)
    tag((-g.PLATE_OUT - 3, 0, zb + g.HOLE_UP + 4), "나사", 6, 300)
    tag((-36.5, 0, zb + g.HOLE_UP + 5), f"끝 ↔ 잡는 면 {n['screw_tip_to_face']}", 6, 800)
    tag((-33.5, 0, g.F_BOT + 6), f"패드 {g.PAD_T:.0f}", 6, 1200)
    tag((-29, 0, g.JOINT), "이음", 6, 1500)

    rows = [["항목", "지금 (셀용)", "v1"],
            ["두께 (판 → 잡는 면)", "약 27", f"{g.FT:.0f} + 고무 패드 {g.PAD_T:.0f}"],
            ["길이", "37.2", f"{g.FL:.0f}"],
            ["높이", "18 (판 아래 끝까지)", f"{g.ON_PLATE + g.HANG:.0f} (판 아래로 {g.HANG:.0f} 더)"],
            ["잡는 면", "끝에 세로 홈 (셀)", "평평한 면 + 고무 패드"],
            ["고정", "판 바깥에서 나사 2개", f"같은 구멍 2개 (간격 {g.HOLE_PITCH}, 밑구멍 Ø{g.HOLE_D} × {g.HOLE_DEPTH:.0f})"],
            ["다 열었을 때 패드 ↔ 팩", "팩이 안 들어감", f"한쪽 {n['open_clear']}"],
            ["잡은 뒤 더 닫힐 수 있는 길이", "—", f"한쪽 {n['close_more']}"],
            ["잡는 높이", "—", f"이음 아래 {g.JOINT_MARK:.0f} · 위 {n['lid_grip']}"],
            ["팩 윗면 ↔ 조", "—", f"{n['top_to_jaw']}"],
            ["부피 (한 개)", "—", f"{n['vol_cm3']} cm³"]]
    data = {"title": "그리퍼 손가락 v1 (2026-12-11)",
            "subtitle": "기존 검은 손가락과 같은 형식(블록 하나 · 나사 2개)으로, 두께만 줄여 팩 66을 잡게 했습니다. 판 아래로 조금 더 내려와 본체와 뚜껑을 같이 잡습니다. 출력 파일은 팩하우징\\PRINT_grip_v1_1211 (3DWOX 1 · 2개 한 번에 2시간 14분 · 15.1 g).",
            "h": {"steps": "단계별로 보기", "tools": "지금 → v1", "checks": "확인해 주실 것", "cautions": "정한 값 · 어림"},
            "meshes": meshes, "instances": insts, "groups": groups, "steps": steps, "tags": tags,
            "fg": {"gL": [0, 0, 0], "gR": [0, 0, 0], "gB": [0, 0, 0], "pk": [0, 0, 0]}, "final": 4,
            "done_cam": T(-30, 16, 420, (0, 0, 90)), "tools": rows,
            "checks": [f"나사 간격: 사진으로 28.1 ~ 28.8이라 {g.HOLE_PITCH}로 했습니다. 기존 손가락을 떼면 자로 바로 잴 수 있습니다. 다르면 숫자 하나만 고칩니다.",
                       f"벌림 {g.OPEN_OUT:.0f} · 닫힘 {g.CLOSE_OUT:.0f}(12-03)을 흰 판 바깥 폭으로 봤습니다. 판 안쪽을 잰 값이면 여유가 더 커지고 손가락은 그대로 써도 됩니다.",
                       "기존 나사 길이: 9 mm보다 길면 8 mm 나사로 바꿔 주세요."],
            "cautions": [["고무 패드:", f"{g.PAD_T:.0f} mm로 그렸습니다. 0.5 ~ 2 mm 모두 됩니다(열림 여유가 커서). 잡는 면 {g.FL:.0f} × {g.ON_PLATE + g.HANG:.0f}에 35 × 33쯤으로 잘라 붙입니다."],
                         ["그리퍼 모양:", f"몸통 · 조 · 흰 판은 사진 어림입니다(판 두께 {g.PLATE_T}, 조 아랫면 = 손가락 윗면 + {g.JAW_GAP:.0f})."],
                         ["뚜껑만 옮길 때:", "같은 손가락이면 뚜껑 아래 끝을 손가락 아래 끝에 맞춰 잡습니다. 내려놓을 때 본체 옆면을 긁지 않습니다."],
                         ["출력:", "왼쪽 · 오른쪽이 같은 모양이라 같은 부품 2개. 판 쪽 면이 베드, 잡는 면이 위(패드 붙는 면이 매끈하게). 벽 1.6 · 채움 25%."]],
            "unverified": "출력 파일을 만들었습니다. 실물로 달아 본 결과는 아직 없습니다. 그리퍼 모양은 사진 어림이고, 나사 간격 · 벌림 폭은 위 '확인해 주실 것'에 적었습니다."}
    html = (HERE / "viewer_grip_template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    OUT.write_text(html, encoding="utf-8")
    print(n)
    print(f"그리퍼 손가락 목업: 형상 {len(meshes)}종, 삼각형 {sum(m['n'] for m in meshes.values())}, {len(html.encode('utf-8')) / 1e6:.2f} MB → {OUT}")


if __name__ == "__main__":
    main()
