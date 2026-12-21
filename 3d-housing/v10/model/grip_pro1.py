"""그리퍼 손가락 — 전문가안 한 몸 버전 (2026-12-12 밤, 목업 · 확정 전)

사용자 (12-12): "형상 자체는 마음에 들지만 굳이 두 파트로 나누지 않아도 될 듯"
→ grip_pro(어댑터 + 바꿔 끼우는 끝)의 겉모양 · 기준면 · 볼트 자리는 그대로 두고 한 부품으로 합침.
   긴 손가락 · 짧은 손가락은 각각 한 부품. 바꿀 때는 판 볼트 2개를 풀고 통째로 바꿈.

바뀐 것
  - 끝 고정 나사(접시머리 2 · 턱 안 너트 2)가 없어짐 → 손가락 하나에 M3 × 8 볼트 2 · 너트 2만.
  - 너트는 앞(잡는 면)에서 넣을 수 없으니(앞벽이 막힘) 손가락 옆면에서 밀어 넣는 칸으로.
    칸 안쪽 끝벽에 너트 한 면이 닿으면 볼트 줄에 오고, 볼트가 들어가면 너트는 못 돔.
    칸은 위아래로 길어서 너트가 판 구멍 높이(6.6 ~ 10.3)를 따라감.
  - 두께는 그대로 8.5 = 패드 1 + 앞벽 2.4 + 너트 칸 2.9 + 칸 바닥 2.2 (볼트 M3 × 8 끝이 앞벽과 0.3 떨어짐)
  - 긴 손가락 판 아래는 뒤를 비스듬히 깎음(뿌리 14.5 → 아래 끝 6.0) — 뿌리는 두껍게, 끝은 가볍게.
좌표 · 조건표는 grip_pro와 같음.
"""
import math

import cadquery as cq

import grip_v2 as g2
import grip_v3 as g3
import grip_pro as p

PACK_HALF, PB, TOP, WA = p.PACK_HALF, p.PB, p.TOP, p.WA
PAD, U_PI, U_PO, U_HI, U_HO, HOOK_H, LEDGE = p.PAD, p.U_PI, p.U_PO, p.U_HI, p.U_HO, p.HOOK_H, p.LEDGE
HOLE_Y, BZ0, BZ1, H_DRAW = p.HOLE_Y, p.BZ0, p.BZ1, p.H_DRAW
X, ubox = p.X, p.ubox

FRONT = 2.4                        # 앞벽 (u 1 ~ 3.4)
N_U0 = PAD + FRONT                 # 3.4 너트 칸 앞
N_U1 = U_PI - 2.2                  # 6.3 너트 칸 뒤 (칸 바닥 2.2)
NUT_AF, NUT_T, NUT_CORNER = 5.5, 2.4, 6.35
END_Y = HOLE_Y - NUT_AF / 2        # 11.45 칸 안쪽 끝벽 → 너트 가운데 = 14.2
NZ0, NZ1 = BZ0 - NUT_CORNER / 2 - 0.1, BZ1 + NUT_CORNER / 2 + 0.1   # 3.33 ~ 13.58 (판 아래 끝 기준)
BOLT_W = 4.0                       # 볼트 긴 구멍 폭 (한쪽 ±0.5)
LONG_BOT, SHORT_BOT = p.LONG_BOT, PB - LEDGE    # 50.31 / 64.31
BACK_BOT = 6.0                     # 긴 손가락 아래 끝 두께 (u)
CH = 1.5


def _profile(bot, long):
    """옆 단면(u, z) 바깥 모양."""
    pts = [(PAD, bot + CH), (PAD, TOP - 1.0), (PAD + 1.0, TOP), (U_PI, TOP), (U_PI, PB), (U_HI, PB), (U_HI, PB + HOOK_H),
           (U_HO - 1.2, PB + HOOK_H), (U_HO, PB + HOOK_H - 1.2)]
    if long:
        pts += [(U_HO, PB - LEDGE), (BACK_BOT, bot), (PAD + CH, bot)]
    else:
        pts += [(U_HO, bot + CH), (U_HO - CH, bot), (PAD + CH, bot)]
    return [(X(u), z) for u, z in pts]


def finger(long=True):
    bot = LONG_BOT if long else SHORT_BOT
    f = cq.Workplane("XZ").polyline(_profile(bot, long)).close().extrude(WA / 2, both=True)
    f = f.cut(ubox(U_PI - 0.4, U_PI + 0.5, -WA / 2 - 1, WA / 2 + 1, PB - 0.5, PB))      # 판 아래 안쪽 모서리 비킴
    f = f.cut(ubox(U_PO - 0.5, U_HI + 0.4, -WA / 2 - 1, WA / 2 + 1, PB - 0.5, PB))      # 판 아래 바깥 모서리 비킴
    for s in (-1, 1):
        y = s * HOLE_Y
        f = f.cut(p._slot_u(BOLT_W, PB + BZ0, PB + BZ1, U_PI + 1, N_U1 - 0.01, y))     # 볼트 세로 긴 구멍
        y0, y1 = (END_Y, WA / 2 + 1) if s > 0 else (-WA / 2 - 1, -END_Y)
        f = f.cut(ubox(N_U0, N_U1, y0, y1, PB + NZ0, PB + NZ1))                          # 옆에서 넣는 너트 칸
        ye = s * WA / 2                                                                    # 칸 입구 모따기 (너트 넣기 쉽게)
        f = f.cut(cq.Workplane("XZ").rect(N_U1 - N_U0 + 1.2, NZ1 - NZ0 + 1.2).extrude(0.6, both=True)
                  .translate((X((N_U0 + N_U1) / 2), ye, PB + (NZ0 + NZ1) / 2)))
    return f


def pad(long=True):
    bot = LONG_BOT if long else SHORT_BOT
    return ubox(0, PAD, -WA / 2 + 1, WA / 2 - 1, bot + CH, TOP - 1.5)


def nut_one(s, h=H_DRAW):
    """M3 너트, 한 면이 칸 끝벽에 닿고(모서리는 위아래) 칸 바닥(판 쪽)에 붙은 상태."""
    d = NUT_AF / math.cos(math.radians(30)) - 0.1
    return (cq.Workplane("YZ").polygon(6, d).extrude(NUT_T).rotate((0, 0, 0), (1, 0, 0), 30)
            .translate((X(N_U1), s * HOLE_Y, PB + h)))


def nuts(h=H_DRAW):
    return nut_one(-1, h).union(nut_one(1, h))


def bolts(h=H_DRAW):
    return p.plate_bolts(h)


def checks():
    ck = p.checks()
    bolt_len = 8.0
    tip_u = U_PO - bolt_len
    ck.update(front=FRONT, nut_room=round(N_U1 - N_U0, 2), floor=round(U_PI - N_U1, 2),
              tip_gap=round(tip_u - N_U0, 2), nut_through=round((N_U1 - NUT_T) - tip_u, 2),
              # 너트는 늘 끝벽에 닿아 y = ±14.2 (돌지 않게) → 구멍 사이 차이는 판 구멍 Ø3.7 안에서 M3(Ø3.0)가 한쪽 0.35씩 받음
              hole_z=(BZ0, BZ1), pitch_ok=(round(2 * HOLE_Y - 0.7, 1), round(2 * HOLE_Y + 0.7, 1)),
              nut_top_wall=round(TOP - (PB + NZ1), 2), nut_bot_wall=round(NZ0, 2), short_to_floor=round(SHORT_BOT - p.LID_LOW, 2),
              short_to_body=round(SHORT_BOT - p.JOINT, 2))
    return ck


def parts():
    out = {}
    pl, bo, nu = p.plate().val(), bolts().val(), nuts().val()
    for k, lg in (("long", True), ("short", False)):
        s = finger(lg).val()
        bb = s.BoundingBox()
        out[k] = dict(valid=bool(s.isValid()), solids=len(s.Solids()), size=[round(bb.xlen, 1), round(bb.ylen, 1), round(bb.zlen, 1)],
                      vol=round(s.Volume() / 1000, 2), est_g=round(g3.print_est(s) * 1.23, 1),
                      overlap_plate_bolt_nut=[round(s.intersect(o).Volume(), 3) for o in (pl, bo, nu)])
    return out


if __name__ == "__main__":
    print(checks())
    for k, v in parts().items():
        print(k, v)
