"""
Indy7 kinematics (Craig MDH), from neuromeka-digitaltwin src/digitaltwin/domain/kinematics.py.

Checked 12/17 against the R3 controller's forward_kin: HOME, D_1, CONVEYOR_PICK, GOOD_3, PALLET_PICK
agree to 0.1 mm with TCP_MM = 210 (the controller's tool frame). Used offline: the simulated arm,
joint-jog keep-out checks, and poses/ceilings of points re-taught from the dashboard.
Model only: no joint limits beyond JOINT_LIMITS, no collision model.
"""
import math
from typing import List, Optional

import numpy as np

MDH_PARAMS = [
    {"alpha": 0.0, "a": 0.0, "theta0": 0.0, "d": 300.0},
    {"alpha": 90.0, "a": 0.0, "theta0": 90.0, "d": 0.0},
    {"alpha": 0.0, "a": 450.0, "theta0": 90.0, "d": 3.5},
    {"alpha": 90.0, "a": 0.0, "theta0": 180.0, "d": 350.0},
    {"alpha": 90.0, "a": 0.0, "theta0": 180.0, "d": 183.0},
    {"alpha": 90.0, "a": 0.0, "theta0": 180.0, "d": 228.0},
]
TCP_MM = 210.0                                     # controller tool frame (along flange Z)
JOINT_LIMITS = [(-175, 175)] * 5 + [(-215, 215)]


class Unreachable(ValueError):
    pass


def frames(q):
    t, out = np.eye(4), []
    for angle, p in zip(q, MDH_PARAMS):
        al, th = np.radians([p["alpha"], p["theta0"] + angle])
        ca, sa, ct, st = np.cos(al), np.sin(al), np.cos(th), np.sin(th)
        t = t @ np.array([[ct, -st, 0, p["a"]],
                          [ca * st, ca * ct, -sa, -sa * p["d"]],
                          [sa * st, sa * ct, ca, ca * p["d"]],
                          [0, 0, 0, 1]])
        out.append(t)
    return out


def tcp_frames(q, tcp=TCP_MM):
    fs = frames(q)
    t = fs[-1].copy()
    t[:3, 3] = t[:3, 3] + t[:3, 2] * tcp
    return fs[:-1] + [t]


def pose_to_T(pose):
    """[x, y, z, u, v, w] (mm, deg), R = Rz(w) Ry(v) Rx(u) - same as the controller."""
    u, v, w = np.radians(pose[3:6])
    cu, su, cv, sv, cw, sw = np.cos(u), np.sin(u), np.cos(v), np.sin(v), np.cos(w), np.sin(w)
    t = np.eye(4)
    t[:3, :3] = [[cw * cv, cw * sv * su - sw * cu, cw * sv * cu + sw * su],
                 [sw * cv, sw * sv * su + cw * cu, sw * sv * cu - cw * su],
                 [-sv, cv * su, cv * cu]]
    t[:3, 3] = pose[:3]
    return t


def T_to_pose(t) -> List[float]:
    r = t[:3, :3]
    v = math.degrees(math.asin(max(-1.0, min(1.0, -r[2, 0]))))
    if abs(r[2, 0]) < 0.99999:
        u = math.degrees(math.atan2(r[2, 1], r[2, 2]))
        w = math.degrees(math.atan2(r[1, 0], r[0, 0]))
    else:                                           # gimbal: put everything in w
        u, w = 0.0, math.degrees(math.atan2(-r[0, 1], r[1, 1]))
    return [float(t[0, 3]), float(t[1, 3]), float(t[2, 3]), u, v, w]


def fk(q, tcp=TCP_MM) -> List[float]:
    return T_to_pose(tcp_frames(q, tcp)[-1])


def _rotvec(r):
    c = np.clip((np.trace(r) - 1) / 2, -1, 1)
    a = np.arccos(c)
    s = np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1]])
    if a < 1e-7:
        return s / 2
    if np.pi - a < 1e-5:
        _, vec = np.linalg.eigh((r + r.T) / 2)
        ax = vec[:, -1]
        return a * (-ax if np.dot(ax, s) < 0 else ax)
    return a * s / (2 * np.sin(a))


def _rotexp(v):
    a = np.linalg.norm(v)
    if a < 1e-12:
        return np.eye(3)
    x, y, z = v / a
    s = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + np.sin(a) * s + (1 - np.cos(a)) * (s @ s)


def pose_gap(p0, p1):
    """(mm, deg) between two poses - orientation by the shortest rotation, not Euler numbers."""
    r = pose_to_T(p1)[:3, :3] @ pose_to_T(p0)[:3, :3].T
    return math.dist(p0[:3], p1[:3]), math.degrees(np.linalg.norm(_rotvec(r)))


def interp(p0, p1, k) -> List[float]:
    """Straight line, orientation along the shortest rotation (as the controller's movel)."""
    r0, r1 = pose_to_T(p0)[:3, :3], pose_to_T(p1)[:3, :3]
    t = np.eye(4)
    t[:3, :3] = _rotexp(_rotvec(r1 @ r0.T) * k) @ r0
    t[:3, 3] = [a + (b - a) * k for a, b in zip(p0[:3], p1[:3])]
    return T_to_pose(t)


def ik(pose, seed, tcp=TCP_MM, iters=100) -> List[float]:
    """Seeded damped least squares (as the digital twin). Raises Unreachable."""
    target = pose_to_T(pose)
    q = np.asarray(seed, dtype=float).copy()
    scale = 300.0

    def err(t):
        return np.r_[(target[:3, 3] - t[:3, 3]) / scale, _rotvec(target[:3, :3] @ t[:3, :3].T)]

    for _ in range(iters):
        fs = tcp_frames(q, tcp)
        cur = fs[-1]
        res = err(cur)
        if np.linalg.norm(res[:3]) * scale < 0.02 and np.linalg.norm(res[3:]) < 1e-4:
            if any(not (lo <= a <= hi) for a, (lo, hi) in zip(q, JOINT_LIMITS)):
                raise Unreachable("joint limit")
            return q.tolist()
        jac = np.column_stack([np.r_[np.cross(f[:3, 2], cur[:3, 3] - f[:3, 3]) / scale, f[:3, 2]] for f in fs])
        d = jac.T @ np.linalg.solve(jac @ jac.T + 0.001 ** 2 * np.eye(6), res)
        d *= min(1.0, 0.2 / max(np.max(np.abs(d)), 1e-12))
        for k in (1.0, 0.5, 0.25, 0.125, 0.0625):
            cand = q + np.degrees(d) * k
            if np.linalg.norm(err(tcp_frames(cand, tcp)[-1])) < np.linalg.norm(res):
                q = cand
                break
        else:
            break
    raise Unreachable("pose unreachable in the model")


def top_z(pose, seed, limit_z: float, step=5.0) -> Optional[float]:
    """Highest z (<= limit_z) straight above pose the model reaches without a wrist flip."""
    q, best, z = list(seed), None, pose[2]
    while z <= limit_z + 1e-6:
        try:
            nq = ik([pose[0], pose[1], z, *pose[3:6]], q)
        except Unreachable:
            break
        if max(abs(a - b) for a, b in zip(nq, q)) > 20:
            break
        q, best, z = nq, z, z + step
    return best
