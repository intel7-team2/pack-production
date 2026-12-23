"""전압 기록: 측정이 언제 끝나든 그 팩의 값이 적히는지 (PLC 접속 없음).
12/22 현장 문제를 그대로 만든다: 서버는 D 를 먼저, M 을 나중에 읽고 그 사이에도 래더는 돈다."""
import json
import random
import tempfile
import unittest
from pathlib import Path

from panel import keep
from panel.volts import Volts


class Plc:
    """.120 래더 12-21 의 측정 줄: ESP32 가 D802 · D803 을 쓰고 D801 을 올리면, 다음 스캔에 M134 · D158 · D306 이 같이 바뀐다"""
    def __init__(self, seed):
        self.r, self.d = random.Random(seed), {"D801": 0, "D802": 0, "D803": 0, "D807": 4, "D158": 0, "D306": 0}
        self.m134, self.want, self.t = 0, [], 0.0

    def finish(self, mv, j):
        self.d.update(D802=mv, D803=j)
        self.d["D801"] += 1
        self.d.update(D158=mv, D306=j)
        self.m134, self.want = 1, self.want + [(mv, j)]


class T(unittest.TestCase):
    def run_line(self, seed, packs=60):
        """돌려준 것: (옛 방법으로 적은 것, 새 방법으로 적은 것, 정답)"""
        p, old, new, was = Plc(seed), [], [], 0
        v = Volts(lambda: snap and [snap[k] for k in ("D801", "D802", "D803", "D807")], None)
        snap = {k: x for k, x in p.d.items()}
        v.step()
        for i in range(packs):
            at = p.r.uniform(0, 0.2)                           # 한 바퀴 0.2초 가운데 언제 끝나나 (D 는 0.03초에, M 은 0.15초에 읽음)
            mv, j = p.r.randint(13000, 16800), p.r.choice((1, 1, 2))
            for lap in range(3):
                if lap == 1 and at < 0.03:
                    p.finish(mv, j)
                snap = dict(p.d)
                if lap == 1 and 0.03 <= at < 0.15:
                    p.finish(mv, j)
                m = p.m134
                if lap == 1 and at >= 0.15:
                    p.finish(mv, j)
                if m and not was:
                    old.append((snap["D158"], snap["D306"]))
                was = m
                n = len(v.rows)
                before = v.count
                v.step()
                if v.count != before:
                    new.append((v.rows[-1]["mv"], v.rows[-1]["j"]))
            p.m134 = was = 0
            snap = dict(p.d)
            v.step()
        return old, new, p.want

    def test_pairs(self):
        wrong = total = 0
        for s in range(20):
            old, new, want = self.run_line(s)
            self.assertEqual(new, want)
            wrong += sum(a != b for a, b in zip(old, want))
            total += len(want)
        self.assertGreater(wrong / total, 0.3, "옛 방법의 문제가 다시 만들어지지 않음")

    def test_restart_and_file(self):
        with tempfile.TemporaryDirectory() as d:
            d, now, t = Path(d), [5, 14938, 1, 4], [1000.0]
            v = Volts(lambda: now, d, clock=lambda: t[0])
            v.step(); v.step()
            self.assertEqual([(r["id"], r["t"]) for r in v.rows], [(5, None)])       # 서버를 켜기 전에 잰 것: 값만, 시각은 모름
            now = [6, 14340, 2, 4]; t[0] = 1010.0
            v.step()
            v = Volts(lambda: now, d, clock=lambda: t[0])                            # 다시 켬: 같은 것을 또 적지 않는다
            v.step()
            self.assertEqual([(r["id"], r["mv"], r["j"], r["t"]) for r in v.rows], [(5, 14938, 1, None), (6, 14340, 2, 1010.0)])
            now = None
            v.step()                                                                 # 연결 끊김
            now = [0, 0, 0, 0]
            v.step()                                                                 # PLC 를 지움
            now = [1, 23080, 1, 6]
            v.step()
            self.assertEqual((v.rows[-1]["mv"], v.rows[-1]["cells"], len(v.rows)), (23080, 6, 3))
            keep.flush()
            self.assertEqual(len(next(d.glob("volts-*.jsonl")).read_text(encoding="utf-8").splitlines()), 2)
            json.loads((d / "volts.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
