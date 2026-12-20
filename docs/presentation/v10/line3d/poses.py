"""3D 그림에 쓰는 로봇 자세. 티칭 좌표(r1_qr.py, r2_topplace.py, r3_gripper.py)에서 관절각을 구한다 → poses.json"""
import json, pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "ROBOT"))
import numpy as np, indy7_kin as K

def ik(x, y, z, q0, w=None):
    """플랜지를 (x, y, z) mm에, 아래를 보게. w = 손목 각도 deg (None이면 자유)"""
    best = None
    for seed in (q0, [np.degrees(np.arctan2(y, x)), -30, -90, 0, -60, 0]):
        q = np.array(seed, float)
        def err(q):
            t = K.tcp_frames(q, 0)[-1]; e = list((t[:3, 3] - [x, y, z]) / 100) + list(t[:3, 2] - [0, 0, -1])
            return np.array(e + ([t[0, 0] - np.cos(np.radians(w)), t[1, 0] - np.sin(np.radians(w))] if w is not None else [0.02 * q[5] / 90]))
        for _ in range(400):
            e = err(q); J = np.array([(err(q + np.eye(6)[i] * .01) - e) / .01 for i in range(6)]).T
            q = q - np.clip(J.T @ np.linalg.solve(J @ J.T + 1e-6 * np.eye(len(e)), e), -8, 8)
        n = np.linalg.norm(err(q)[:6])
        if best is None or n < best[0]: best = (n, q)
    print([round(v, 1) for v in (x, y, z)], "err", round(best[0], 4), best[1].round(1)); return [round(float(v), 2) for v in best[1]]

H = [0, 0, -90, 0, -90, 0]
json.dump({"r1": ik(322, 468, 575, H, 97), "r2": ik(223.9, -302.4, 213.4 + 110, H, 180), "r3": ik(242.2, -599.1, 65.9 + 210 + 60, [-51, -42, -69, 0, -70, -51])},
          open(HERE / "poses.json", "w"))
