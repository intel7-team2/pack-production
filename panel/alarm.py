"""알람: 무슨 일인가 · 어느 화면인가 · 무엇을 하면 되나 (V4.5, 12/23).

PLC 비트 하나로 아는 것은 panel.toml [[alarm]] 에, 값을 여러 개 봐야 아는 것은 여기에 있다.
  끊김   PLC 가 끊기면 그 공정 화면에 빨갛게. 전에는 전체 화면에만 떠서, R1 PLC 를 뽑아도 셀 투입 화면은 '정상' 이었다
         로봇 PC(긴빠이모듈)가 끊기면 긴급 정지가 그 팔에 닿지 않는다 → 미리 알린다. 전에는 아무 표시가 없었다
  상자   네 칸이 다 차면 R3 가 다음 팩에서 멈춘다 → 차는 순간 알린다
  서버   PC 의 저장 공간 · 메모리가 바닥나기 전에 (12/22 저녁 C 드라이브 0.2 GB)
기록     켜질 때 · 꺼질 때를 적어 둔다 (logs/alarms-날짜.jsonl). 화면마다 기억하면 30분마다 지워진다.
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timedelta
from pathlib import Path

from .keep import add, load, room

log = logging.getLogger("panel.alarm")
PAGE = {"r1": "02", "v1": "02", "r2": "03", "vt": "04", "main": "04"}
PLC = {"r1": "R1", "v1": "비전 1", "r2": "R2", "vt": "전압", "main": "R3"}
OFF_S = 2.0             # 이만큼 이어서 끊겨 있으면 알람 (잠깐 다시 붙는 것은 빼고)
ARM_S = 6.0
BOOT_S = 20.0           # 서버를 켠 뒤 로봇 PC 를 찾는 시간
DISK_GB, MEM_GB = 1.5, 0.7
KEEP = 40


class Alarms:
    def __init__(self, p, clock=time.monotonic, wall=time.time):
        self.p, self.clock, self.wall = p, clock, wall
        self.t0 = clock()
        self.off: dict[str, float] = {}
        self.pc: tuple = (None, None)
        self.pc_at = 0.0
        self.now: list[dict] = []
        self.seen: dict[str, dict] = {}
        self.rows: list[dict] = []                              # 오래된 것부터 {"t", "e" 끝난 때 또는 None, "text", "lv", "page"}
        self._load()

    # ---- 지금 켜진 것
    def _since(self, key: str, bad: bool) -> float:
        """bad 가 이어진 시간 (초)"""
        if not bad:
            self.off.pop(key, None)
            return 0.0
        return self.clock() - self.off.setdefault(key, self.clock())

    def _links(self, out: list) -> None:
        p = self.p
        for x in p.line.status():
            n = x["name"]
            if self._since("plc." + n, x["link"] != "ONLINE") > OFF_S:
                shut = "[port closed]" in str(x.get("error"))
                out.append({"tag": n + ".link", "text": f"{PLC[n]} PLC 가 끊겼음 · 값이 멈춰 있음", "lv": "a", "page": PAGE[n], "off": n,
                            "fix": ["PLC 담당에게 알리기 (통신 설정)"] if shut else ["PLC 전원 · 랜선 살펴보기", "급하면 현장 비상정지 버튼"]})
        if not p.want_arms or self.clock() - self.t0 < BOOT_S:
            return
        have = p.stations.status()["robots"]
        for n, page in (("R1", "02"), ("R2", "03"), ("R3", "04")):
            if self._since("arm." + n, p.arms.info(n) is None) > ARM_S:
                relay = (have.get(n) or {}).get("ok")
                hit = "긴급 정지가 R3 에는 PLC 로만 닿음" if n == "R3" else f"긴급 정지가 {n} 팔에 안 닿음"
                out.append({"tag": n.lower().replace("r3", "main") + ".arm", "text": f"{n} {'프로그램이 꺼져 있음' if relay else 'PC 가 끊겼음'} · {hit}", "lv": "w", "page": page,
                            "fix": [f"{n} 프로그램 켜기" if relay else f"{n} PC 에서 '긴빠이모듈_시작' 켜기", f"급하면 {n} 본체 비상정지 버튼"]})

    def _pc(self, out: list) -> None:
        if self.clock() - self.pc_at > 30:
            self.pc_at, self.pc = self.clock(), room(self.p.log_dir)
        disk, mem = self.pc
        if disk is not None and disk < DISK_GB:
            out.append({"tag": "pc.disk", "text": f"서버 PC 저장 공간이 거의 없음 ({disk:.1f} GB)", "lv": "w", "page": "01", "fix": ["C 드라이브 비우기"]})
        if mem is not None and mem < MEM_GB:
            out.append({"tag": "pc.mem", "text": f"서버 PC 메모리가 거의 없음 ({mem:.1f} GB)", "lv": "w", "page": "01", "fix": ["쓰지 않는 프로그램 닫기"]})

    def _zones(self, out: list, zs: dict) -> None:
        for k, page, what in (("r1", "02", "하우징"), ("r2", "03", "팩"), ("r3", "04", "팩")):
            st, n, tag = zs[k]["st"], k.upper(), "main" if k == "r3" else k
            eul, iga, eun = (" 을", " 이", " 은") if k == "r1" else (" 를", " 가", " 는")      # 알원 · 알투 · 알쓰리
            if st == "end":
                out.append({"tag": tag + ".ending", "text": f"{n}{eun} 하던 {what}까지 하고 멈춤", "lv": "w", "page": page, "fix": [f"지금 세우려면 '{n} 바로 정지'"]})
            elif st == "stop":
                out.append({"tag": tag + ".held", "text": f"{n}{eul} 세워 두었음", "lv": "i", "page": page, "fix": [f"'{n} 이어서' 1초"]})
            elif st == "man":
                out.append({"tag": tag + ".manual", "text": f"{n} 의 자동 운전이 꺼져 있음", "lv": "w", "page": page, "fix": [f"'{n} 이어서' 1초"]})
            elif st == "fault":
                out.append({"tag": tag + ".fault", "text": f"{n}{iga} 부딪혀서 멈췄음", "lv": "a", "page": page, "fix": ["걸린 것 치우기", "'수동' 칸의 '충돌 풀기' 1초", f"'{n} 이어서' 1초"]})
            elif st == "halt":
                out.append({"tag": tag + ".halt", "text": f"{n}{eul} 바로 세웠음", "lv": "a", "page": page, "fix": [f"'{n} 이어서' 1초" + (" · 처음부터면 '새로 시작'" if k == "r1" else "")]})

    def _belts(self, out: list) -> None:
        """앞 구간은 도는데 뒤 구간이 서 있음 (판넬에서 세웠거나, 켜질 때 못 따라 켜짐)"""
        v = self.p.val_live
        for up, k, fix in (("r1", "v1", "'전체 시작' 1초"), ("r2", "vt", "전압 판넬의 시작 버튼 누르기" if v("r1.running") else "'전체 시작' 1초"), ("vt", "main", "R3 판넬의 시작 버튼 누르기")):
            if self._since("belt." + k, bool(v(up + ".running")) and v(k + ".running") == 0) > 4.0:
                out.append({"tag": k + ".belt", "text": f"{ {'v1': '비전 1', 'vt': '전압 측정', 'main': '분류'}[k]} 벨트가 서 있음", "lv": "a", "page": PAGE[k], "fix": [fix]})

    def _stock(self, out: list) -> None:
        v, w = self.p.val_live, self.p.watch
        for q, n, fix in (("main.box_ok", "OK", ["상자 비우기", "'OK 상자 비웠음' 1초"]), ("main.box_fng", "F-NG", ["상자 비우기", "'F-NG 상자 비웠음' 1초"]), ("main.box_rng", "R-NG", ["R-NG 상자 눌러서 리워크"])):
            if (v(q) or 0) >= 4:
                out.append({"tag": q + ".full", "text": f"{n} 상자가 찼음", "lv": "w", "page": "04", "fix": fix})
        if self._since("lids", w.left() == 0 and bool(v("r2.running")) and not v("r2.holding") and not v("r2.robot_busy")) > 5.0:      # 뚜껑을 채우는 손이 가린 동안 깜빡이지 않게
            out.append({"tag": "r2.lids", "text": f"{'6셀' if w.six() else '4셀'} 뚜껑이 없음", "lv": "w", "page": "03", "fix": ["뚜껑 놓기 (놓으면 카메라가 저절로 셈)"]})

    def build(self, rw: dict, zs: dict) -> list[dict]:
        p, out = self.p, []
        self._links(out)
        dead = {a["off"] for a in out if a.get("off")}
        special = {"r1.robot_error": zs["r1"]["st"], "r2.robot_error": zs["r2"]["st"], "main.robot_error": zs["r3"]["st"]}
        for a in p.alarms:
            tag, plc = a["tag"], a["tag"].split(".", 1)[0]
            if plc in dead or not p.val_live(tag):
                continue
            if special.get(tag) in ("halt", "fault", "stop") or tag == "main.robot_error" and p.ctl.r3_held():      # 까닭을 더 잘 아는 말이 아래에 따로 있다
                continue
            if tag in special and self.clock() - p.now_at.get(tag, -9) < 3.0:         # 화면에서 방금 '바로 정지' 를 눌렀음: 펜던트가 알려 줄 때까지 (1초쯤)
                continue
            if tag == "r1.robot_error" and rw["ask"]:
                continue                                       # R1 이 빈 칸을 묻느라 멈춘 것: '이어서' 가 아니라 답을 해야 한다
            if tag == "main.estop" and p.ctl.on and p.ctl.rest:
                out.append({"tag": "main.rest", "text": "라인을 세워 두었음", "lv": "i", "page": "01", "fix": ["'전체 시작' 1초"]})
                continue
            if tag == "r1.a_stopper" and (p.ctl.on or zs["r1"]["st"] in ("stop", "man", "halt", "fault", "error")):      # R1 이 서 있으니 당연한 일. 까닭은 따로 나온다
                continue
            if tag == "main.estop" and not p.ctl.on:
                out.append({"tag": "main.stuck", "text": "분류 PLC 에 정지 신호가 남아 있음", "lv": "a", "page": "04", "fix": ["'R3 이어서' 1초", "R3 판넬의 시작 버튼 누르기"]})
                continue
            if tag in ("main.a_robot", "main.a_timeout") and (p.held() or p.ctl.on):
                continue
            x = {"tag": tag, "text": a["text"], "lv": a.get("level", "a"), "page": a.get("page", "01"), "fix": a.get("fix", [])}
            if a.get("code"):
                x["code"] = p.val(a["code"])
                x["why"] = a.get("codes", {}).get(str(x["code"]), "")
                x["fix"] = a.get("code_fix", {}).get(str(x["code"]), x["fix"])      # 까닭마다 할 일이 다르다
            out.append(x)
        if not (p.ctl.on or p.ctl.doing):
            self._zones(out, zs)
            self._belts(out)
        full = p.rack.full()
        if full and p.online("main"):
            out.append({"tag": "main.rack_full", "text": full, "lv": "a" if p.val("main.running") else "w", "page": "04", "fix": ["팔레트 선반 누르기", "'선반 올리기' 1초"]})
        if p.rack.st in ("wait", "up", "out", "back"):         # 창을 닫고 잊어버려도 네 화면에 보이게
            out.append({"tag": "main.rack_out", "text": "팔레트를 빼는 중" + (" · R3 는 서 있음" if p.rack.ours else ""), "lv": "w", "page": "04", "fix": ["팔레트 선반 누르기", "'다 뺐음' 1초"]})
        if p.online("main"):
            if rw["st"] in ("pull", "back"):
                out.append({"tag": "main.rework", "text": "리워크 중 · 벨트가 거꾸로 돎", "lv": "w", "page": "04", "fix": []})
            if rw["ask"]:
                out.append({"tag": "r1.rework_ask", "text": "R1 이 빈 칸을 물어봄", "lv": "a", "page": "02", "fix": ["창에서 빈 칸을 고르고 1초"]})
            if rw["st"] == "fail":
                out.append({"tag": "main.rework_fail", "text": "리워크가 멈췄음 · " + rw["msg"], "lv": "a", "page": "04", "fix": ["R-NG 상자 누르기"]})
            self._stock(out)
        self._pc(out)
        out.sort(key=lambda x: {"a": 0, "w": 1}.get(x["lv"], 2))
        return out

    # ---- 기록
    def tick(self, now: list[dict]) -> None:
        self.now, tags = now, {a["tag"] for a in now if a["lv"] != "i"}
        for a in now:
            if a["lv"] != "i" and a["tag"] not in self.seen:
                row = {"t": round(self.wall(), 1), "e": None, "text": a["text"] + (f" · {a['why']}" if a.get("why") else ""), "lv": a["lv"], "page": a["page"]}
                self.seen[a["tag"]] = row
                self.rows = (self.rows + [row])[-KEEP:]
                self._write({**row, "tag": a["tag"], "on": 1})
        for tag in [t for t in self.seen if t not in tags]:
            row = self.seen.pop(tag)
            row["e"] = round(self.wall(), 1)
            self._write({**row, "tag": tag, "on": 0})

    def _file(self, d: datetime) -> Path:
        return self.p.log_dir / f"alarms-{d:%Y%m%d}.jsonl"

    def _write(self, row: dict) -> None:
        add(self._file(datetime.now()), json.dumps(row, ensure_ascii=False))

    def _load(self) -> None:
        d = datetime.now()
        for day in (d - timedelta(days=1), d):
            try:
                for ln in load(self._file(day)).splitlines():
                    x = json.loads(ln)
                    row = {k: x.get(k) for k in ("t", "e", "text", "lv", "page")}
                    if x.get("on"):
                        self.rows.append(row)
                    else:
                        for r in reversed(self.rows):
                            if r["t"] == row["t"] and r["text"] == row["text"]:
                                r["e"] = row["e"]
                                break
            except FileNotFoundError:
                pass
            except Exception as e:  # noqa: BLE001 — 기록이 깨졌어도 화면은 뜬다
                log.warning("알람 기록 읽기 실패: %s", e)
        self.rows = self.rows[-KEEP:]
        for r in self.rows:
            r["e"] = r["e"] or r["t"]                             # 켜진 채 서버가 꺼졌던 것: 언제 꺼졌는지 모른다
