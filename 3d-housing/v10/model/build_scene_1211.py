"""
측정 스테이션 장면 — 사진(12-11)에서 내가 이해한 모습을 움직이는 3D로 (확인용, 출력 파일 없음)

  python build_scene_1211.py   → ../스테이션_장면_이해_1211.html

좌표 (세계): 팔레트가 스토퍼에 멈췄을 때 팔레트 윗면 가운데 = 원점. 흐름은 −X 쪽(스토퍼 쪽)으로.
  4셀 팩(v7)은 모델 그대로 놓는다 → 측정 구멍 줄(A · D, x −13)이 스토퍼 쪽, A(P−)가 +Y(스토퍼에서 볼 때 왼쪽).
  스테이션(station_1210 좌표, 끝판 앞면 x 0 · 접점 줄 x +16)은 180° 돌려 x +3 에 둔다
  → 실린더는 팩 가운데보다 흐름 위쪽, 브래킷이 스토퍼 쪽으로 뻗어 접점 줄이 x −13 (사진 1 · 2에서 읽은 어림).
움직임 무리 (뷰어 'a'): fix 고정 · pal 팔레트와 함께 · lid 뚜껑(들어 올림) · tp 위 접점판(앞 모서리를 축으로 젖힘) · head 실린더 끝판 쪽(위아래).
"""
import base64
import io
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "station_1210"))

import cadquery as cq                        # noqa: E402
import pack_model as b                       # noqa: E402
import pack_v7 as v                          # noqa: E402
import station_bracket as sb                 # noqa: E402
from pack_model import block, cyl            # noqa: E402
from build_6s import mesh_blob, hexrgb, m4_screw   # noqa: E402

OUT = HERE.parent / "스테이션_장면_이해_1211.html"
TPL = HERE / "viewer_scene_template.html"
PHOTOS = Path("C:/Users/user/.claude/uploads/a73163f3-e337-4b4b-8d28-7a088da619c0")
H = v.H7
TOP_Z = H["TOTAL"]
ST_X = 3.0                                   # 끝판 앞면 = 팩 가운데보다 흐름 위쪽 3 (접점 줄 16 − 측정 줄 13)
ZB = -b.JIG_T                                # 벨트 윗면 = 팔레트 밑면
X_STOP = -b.JIG / 2                          # 팔레트 앞 끝이 닿는 자리

ALU, WHITE, DARK, YEL = (0.80, 0.82, 0.85), (0.97, 0.96, 0.93), (0.16, 0.17, 0.19), (0.95, 0.72, 0.02)
BLUE, RED = (0.18, 0.44, 0.82), (0.82, 0.23, 0.23)


def arrow(len_, w, x0, y, z):
    """−X 쪽을 가리키는 납작한 화살표 (x0 = 꼬리)."""
    pts = [(x0, y - w / 4), (x0 - len_ * 0.62, y - w / 4), (x0 - len_ * 0.62, y - w / 2), (x0 - len_, y),
           (x0 - len_ * 0.62, y + w / 2), (x0 - len_ * 0.62, y + w / 4), (x0, y + w / 4)]
    return cq.Workplane("XY").workplane(offset=z).polyline(pts).close().extrude(1.2)


def scene():
    out = []

    def add(name, key, shape, group, anim, pos=(0, 0, 0), rx=0, rz=0, color=WHITE):
        out.append(dict(name=name, key=key, shape=shape, pos=tuple(pos), rx=rx, rz=rz, group=group, anim=anim, color=color))

    # ── 컨베이어 (고정) ──
    L0, L1 = -140.0, 430.0
    for sy in (-1, 1):
        add(f"belt_{sy}", "belt", block(L1 - L0, 40, 4, (L0 + L1) / 2, 0, ZB - 4), "conv", "fix", (0, sy * 27.5, 0), color=DARK)
        add(f"rail_{sy}", "rail", block(L1 - L0, 20, 38, (L0 + L1) / 2, 0, ZB - 20), "conv", "fix", (0, sy * 62.5, 0), color=ALU)
        add(f"arrow_{sy}", "arrow", arrow(70, 14, 0, 0, 0), "flow", "fix", (260, sy * 62.5, ZB + 18.1), color=YEL)
    add("stopper", "stopper", block(8, 14, 15, 0, 0, 0), "stopper", "fix", (X_STOP - 4, 0, ZB - 12), color=(0.45, 0.47, 0.50))

    # ── 측정 스테이션: 실린더 본체 · 문형 틀 (고정) + 끝판 쪽 (위아래) ──
    body = sb.cyl_body(0)
    add("cyl_body", "cyl_body", body, "station", "fix", (ST_X, 0, 0), rz=180, color=(0.70, 0.73, 0.78))
    head = [("st_bracket", sb.bracket(), (0.95, 0.72, 0.02)), ("st_endplate", sb.end_plate(), (0.76, 0.79, 0.84)),
            ("st_rods", sb.rods(), (0.68, 0.71, 0.76)), ("st_bolts", sb.bolts(), (0.49, 0.52, 0.57))]
    for sy in (-1, 1):                                  # 180° 돌리면 station y −13 → 세계 +13 (스토퍼에서 볼 때 왼쪽) = 파랑 −
        p = sb.probe(sy)
        col, pc = (BLUE, (0.12, 0.25, 0.47)) if sy < 0 else (RED, (0.48, 0.14, 0.14))
        k = "m" if sy < 0 else "p"
        head += [(f"st_cap_{k}", p["cap"], col), (f"st_metal_{k}", p["metal"], (0.79, 0.80, 0.82)),
                 (f"st_nut_{k}", p["nut"], (0.60, 0.63, 0.67)), (f"st_spring_{k}", p["spring"], (0.85, 0.87, 0.90)),
                 (f"st_plug_{k}", p["plug"], pc)]
    for nm, shp, col in head:
        add(nm, nm, cq.Workplane("XY").add(shp.val() if hasattr(shp, "val") else shp), "probe", "head", (ST_X, 0, 0), rz=180, color=col)

    # ── 팔레트 + 받침틀(처음 드린 모양) ──
    add("pallet", "pallet", b.make_jig(), "pallet", "pal", color=ALU)
    add("guide", "guide", b.make_guide(), "guide", "pal", color=WHITE)
    for i, (x, y) in enumerate(b.JIG_OUTERS):
        add(f"m4s_{i}", "m4s", m4_screw(), "m4", "pal", (x, y, -b.JIG_T), color=(0.45, 0.47, 0.50))
        add(f"m4n_{i}", "m4n", b.hexcut(7.0, 3.2, 0, 0, 0), "m4", "pal", (x, y, b.GUIDE_H - b.GUIDE_NUT_DEPTH), color=(0.62, 0.64, 0.67))

    # ── 4셀 팩 v7 ──
    for it in v.pack_items("v7"):
        nm, grp = it["name"], it["group"]
        if grp == "lid" or nm.startswith(("ml_", "sml_")):          # 뚜껑 + 뚜껑 자석 · 나사
            anim = "lid"
        elif grp in ("top", "ct_top", "w_top") or nm.startswith("st_v7"):   # 위 접점판 + 위 접점 · 선 · 위 나사
            anim = "tp"
        else:
            anim = "pal"
        add(nm, it["key"], it["shape"], grp, anim, it["pos"], it["rx"], it["rz"], it["color"])
    return out


# ═════════════════════ 사진 조각 ═════════════════════
def photo(name, box, width=380):
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(PHOTOS / name)).convert("RGB")
    k = im.size[0] / 1500
    c = im.crop(tuple(int(q * k) for q in box))
    c = c.resize((width, int(c.size[1] * width / c.size[0])))
    buf = io.BytesIO()
    c.save(buf, "JPEG", quality=78)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


# ═════════════════════ 보기 데이터 ═════════════════════
def cam(yaw, pitch, dist, target):
    return dict(yaw=yaw, pitch=pitch, dist=dist, target=list(target))


def build():
    items = scene()
    meshes, inst = {}, []
    for it in items:
        if it["key"] not in meshes:
            meshes[it["key"]] = mesh_blob(it["shape"].val() if hasattr(it["shape"], "val") else it["shape"])
        inst.append(dict(n=it["name"], k=it["key"], g=it["group"], a=it["anim"], p=list(it["pos"]), rx=it["rx"], rz=it["rz"], c=list(it["color"])))

    PI = 3.14159265
    views = {"iso": cam(-2.35, 0.52, 640, (70, 0, 70)), "top": cam(-PI / 2, 1.5, 560, (60, 0, 0)),
             "front": cam(PI, 0.62, 420, (-10, 0, 80)), "side": cam(-PI / 2, 0.12, 620, (60, 0, 110))}
    # 카드: seq = 차례로 할 일 (set 바로 · to 움직여서 · wait ms)
    up, down = sb.STROKE, 0.0
    cards = [
        dict(t="팔레트가 흘러와 스토퍼에 멈춤",
             h="<p>팔레트가 벨트를 타고 와서 <b>앞 끝이 스토퍼에 닿아</b> 멈춥니다. 측정 구멍 두 개가 있는 줄이 <b>스토퍼 쪽</b>에 옵니다.</p>",
             cam=cam(-2.2, 0.50, 640, (90, 0, 60)),
             seq=[dict(set=dict(px=300, hz=up, hg=0, lu=0, ls=0)), dict(wait=300), dict(to=dict(px=0))]),
        dict(t="실린더가 내려와 전극이 닿음",
             h="<p>스토퍼 쪽에서 보면 <b>파랑(−) 왼쪽 · 빨강(+) 오른쪽</b>입니다. 실린더는 팩 가운데보다 <b>흐름 위쪽</b>에 있고, "
               "브래킷이 스토퍼 쪽으로 뻗어서 전극이 팩의 스토퍼 쪽 절반에 닿는다고 읽었습니다 <span class='q'>③</span></p>",
             imgs=[(photo("7e21a0de-image.jpg", (430, 120, 1470, 1760)), "사진 1 (스토퍼 쪽에서)")],
             cam=cam(PI - 0.22, 0.58, 430, (-15, 0, 105)),
             seq=[dict(set=dict(px=0, hg=0, lu=0, ls=0)), dict(to=dict(hz=up)), dict(wait=200), dict(to=dict(hz=down)), dict(wait=700), dict(to=dict(hz=up))]),
        dict(t="윗판을 그대로 들어 올려 책처럼 펼침",
             h="<p>뚜껑 몸통과 위 접점판을 <b>뽑은 방향 그대로</b> 들어 올리고(셀 위에서 찍은 사진), 둘 사이를 <b>책처럼 펼친</b> 모습(위 접점판 사진)으로 이해했습니다. "
               "접히는 선은 <b>측정 구멍 쪽 모서리</b>입니다.</p>"
               "<ul><li>접점판에서 접히는 선 쪽 줄: 왼쪽 <b>−</b> 스프링 · 오른쪽 <b>+</b> 버튼 → 측정 구멍 바로 밑</li>"
               "<li>먼 줄: 두 셀을 잇는 짝 (왼쪽 버튼 · 오른쪽 스프링)</li>"
               "<li>셀 (측정 구멍 쪽에서 볼 때): 앞 왼쪽 − 위 · 앞 오른쪽 + 위 · 뒤 왼쪽 + 위 · 뒤 오른쪽 − 위</li></ul>"
               "<p>→ 4셀 v7 모델 배치와 그대로 같습니다.</p>"
               "<p><b>깎은 가이드 = 위 접점판 핀</b>으로 이해했습니다 <span class='q'>②</span> 핀은 뚜껑 몸통 구멍에 한 방향으로만 맞게 "
               "좌우 길이를 다르게 해 두었는데, 실물은 접점판을 <b>180° 돌려</b> 끼워서 핀이 구멍과 엇갈립니다. 그래서 핀을 깎은 것으로 봅니다 "
               "(펼친 사진 가운데 양옆 자국). v7은 핀은 그대로 두고 안쪽 자리만 돌려서, 깎지 않아도 끼워지게 했습니다.</p>",
             imgs=[(photo("221af893-image.jpg", (380, 330, 1200, 1530)), "셀 위에서 — 뽑은 방향 그대로 들어 올림"),
                   (photo("1bd02fde-image.jpg", (200, 480, 980, 1660)), "책처럼 펼친 모습 (위: 뚜껑 몸통 윗면 · 아래: 위 접점판)"),
                   (photo("1bd02fde-image.jpg", (330, 1200, 900, 1480)), "접점판 가운데 양옆 = 깎은 핀 자국")],
             cam=cam(PI - 0.12, 1.05, 330, (-45, 55, 80)),
             seq=[dict(set=dict(px=0, lu=0, ls=0, hg=0)), dict(to=dict(hz=up)), dict(to=dict(lu=1)), dict(to=dict(ls=1)), dict(wait=400), dict(to=dict(hg=-180))]),
        dict(t="받침틀 — 제가 잘못 읽은 곳",
             h="<p>처음 드린 받침틀은 모서리 <b>귀 4개가 벽보다 8.6 mm 밖으로</b> 나와 있습니다. 그래서 귀와 귀 사이로 "
               "<b>팔레트 윗면</b>이 보입니다. 이걸 '앞·뒤 벽을 낮췄다'고 잘못 읽었습니다 — 그 말은 거둡니다.</p>"
               "<p>'깎은 가이드'는 받침틀이 아니라 <b>위 접점판 핀</b>이었던 것으로 봅니다(카드 3). 받침틀은 <b>처음 모양 그대로</b>로 이해했습니다 <span class='q'>①</span></p>",
             imgs=[(photo("e0e48df4-image.jpg", (380, 1160, 1060, 1500)), "사진 2 (앞 벽 부분)")],
             cam=cam(PI + 0.42, 0.40, 200, (-42, 0, 10)), hl=["guide", "pallet", "m4"],
             seq=[dict(set=dict(px=0, hz=up, hg=0, lu=0, ls=0))]),
        dict(t="확인된 것 ① ② · 남은 것 ③", ask=True,
             h="<ol><li><b>받침틀</b>: 처음 모양 그대로. '앞·뒤 벽 낮춤'은 제가 잘못 읽은 것 ✓</li>"
               "<li><b>깎은 가이드</b>: 위 접점판 핀. 접점판을 180° 돌려 끼우느라 깎음 ✓ (펼친 사진)</li>"
               "<li><b>실린더 자리</b>: 팩 가운데보다 흐름 위쪽, 브래킷이 스토퍼 쪽으로 뻗음 — 사진으로 어림한 것이라 아직 확인 전</li></ol>",
             cam=cam(-2.5, 0.62, 600, (40, 0, 90)),
             seq=[dict(set=dict(px=0, hz=up, lu=0, ls=0, hg=0))]),
    ]
    zt = TOP_Z
    labels = [
        dict(t="흐름 → 스토퍼 쪽", p=[230, -62.5, ZB + 20], a="fix", c=[0, 1]),
        dict(t="스토퍼", p=[X_STOP - 4, 0, ZB + 4], a="fix", c=[0, 1, 2, 5]),
        dict(t="실린더 (틀은 생략, 어림 자리)", p=[ST_X + 9, 0, 215], a="fix", c=[0, 1, 2, 5]),
        dict(t="파랑 −", p=[-13, 13, 140], a="head", c=[2]),
        dict(t="빨강 +", p=[-13, -13, 140], a="head", c=[2]),
        dict(t="측정 구멍 줄 (스토퍼 쪽)", p=[-13, 0, zt + 2], a="tp", c=[1]),
        dict(t="− 스프링 (A 위)", p=[-13 + 0.7, 13, H["Z_LID_TAB"] - 3], a="tp", c=[3]),
        dict(t="+ 버튼 (D 위)", p=[-13 + 0.7, -13, H["Z_LID_TAB"] - 3], a="tp", c=[3]),
        dict(t="짝 (B–C)", p=[13, 0, H["Z_LID_TAB"] - 3], a="tp", c=[3]),
        dict(t="뚜껑 몸통 윗면", p=[10, 0, H["Z_TP"] + 0.5], a="lid", c=[3]),
        dict(t="접히는 선 (측정 구멍 쪽 모서리)", p=[-b.BODY / 2, 0, H["Z_TP"]], a="lid", c=[3], cls="ok"),
        dict(t="− 위", p=[-13, 13, 84], a="pal", c=[3]), dict(t="+ 위", p=[-13, -13, 84], a="pal", c=[3]),
        dict(t="+ 위", p=[13, 13, 84], a="pal", c=[3]), dict(t="− 위", p=[13, -13, 84], a="pal", c=[3]),
        dict(t="귀 (벽보다 밖으로 나옴)", p=[-39.5, 39.5, 9], a="pal", c=[4]),
        dict(t="귀", p=[-39.5, -39.5, 9], a="pal", c=[4]),
        dict(t="귀 사이 = 팔레트 윗면 (낮춘 벽 아님)", p=[-44, 0, 0.5], a="pal", c=[4], cls="ok"),
        dict(t="① 받침틀 = 처음 모양 그대로", p=[-39.5, -39.5, 14], a="pal", c=[0, 4, 5], cls="ok"),
        dict(t="② 핀 — 실물은 깎고 180° 돌려 끼움", p=[0, -22, H["Z_TP"] - 3], a="tp", c=[0, 3, 5], cls="ok"),
        dict(t="핀 구멍", p=[0, 26.5, H["Z_TP"] + 0.3], a="lid", c=[3]),
        dict(t="③ 실린더가 여기 맞나요?", p=[ST_X + 9, 30, 185], a="fix", c=[0, 2, 5], cls="warn"),
    ]
    legend = [("팔레트 (알루미늄)", hexrgb(ALU)), ("받침틀 (처음 드린 모양)", hexrgb(WHITE)), ("본체", hexrgb(v.GROUPS7["body"][1])),
              ("뚜껑 몸통", hexrgb(v.GROUPS7["lid"][1])), ("위 · 아래 접점판", hexrgb(v.GROUPS7["top"][1])),
              ("셀: 빨강 + 위 · 파랑 − 위", hexrgb(v.RED_CELL)), ("측정 브래킷", hexrgb((0.95, 0.72, 0.02))), ("흐름 화살표", hexrgb(YEL))]
    data = dict(meshes=meshes, inst=inst, views=views, cards=cards, labels=labels, legend=legend,
                hinge=dict(x=-b.BODY / 2, z=H["Z_TP"]), stroke=up)
    html = TPL.read_text(encoding="utf-8")
    html = html.replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    OUT.write_text(html, encoding="utf-8")
    print(OUT.name, round(OUT.stat().st_size / 1e6, 2), "MB ·", len(meshes), "meshes ·", len(inst), "parts")


if __name__ == "__main__":
    build()
