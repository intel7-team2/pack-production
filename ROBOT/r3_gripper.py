"""
R3 Gripper Sorter & Retry Re-feeder (Neuromeka Indy7 / IndyDCP3, PLC .110 over MC protocol)
============================================================================================

Same layout as intel26 robot_programming/plc_conn/palletizing_with_plc.py:
config block at the top, approach/retract along the tool Z axis, TRANSIT vs ACTION speeds,
interlocked double-solenoid gripper. Phase names follow neuromeka-digitaltwin
(PICK_APPROACH -> PICK_PLUNGE -> PICK_GRIP -> PICK_EXTRACT, same for PLACE).
PLC handshake, fake PLC and HMI buttons come from common.py (same as r1/r2/r3.py).

Job code (PLC writes it into JOB_REG = D312, robot reads it once at START)
---------------------------------------------------------------------------
  101 GOOD      conveyor_pick housing -> GOOD box
  102 FINAL_NG  conveyor_pick housing -> FINAL-NG box
  103 RETRY_NG  conveyor_pick housing -> RETRY-NG box   (R1 missed / misplaced a cell)
  111 GOOD_6P   6P pack: conveyor_pick_6p housing -> 6P GOOD spot (one place, 12/21)
  112 FINAL_NG_6P  6P pack (lid / voltage NG): conveyor_pick_6p housing -> the same FINAL-NG box as 102 (12/22)
  113           6P RETRY-NG: no 6P place -> ERROR 8 (not taught), stopper holds the pack
  201 RETRY     (no orders left, conveyor has no pallets)
                  1) top pallet from pallet stack -> conveyor_pallet_drop
                  2) last housing put in RETRY-NG box -> onto that pallet (conveyor_pallet_housing_drop)

Handshake (.110, already in the ladder since 12/15)
  M440 READY  M441 START  M442 BUSY  M443 DONE  M444 ERROR
  D440 error code (see ERR_* below)   D441 job code that finished   D442 box slot used (1..N)

Ladder changes needed on .110 (robot cannot see these, the ladder must guarantee them)
  - D312 now holds 101/102/103 (from the .120 judgment + R1/R2 NG info) instead of 1/2.
    START for 101~103: pack stopped at R3 stopper (M124) AND D312 in 101~103 (keep M440 쨌 /M443 쨌 /M444).
  - START for 201: no pallet / pack anywhere on the conveyor drop spot AND conveyor stopped.
    The robot cannot see the conveyor - setting a pallet onto another pallet is the ladder's to prevent.
  - Clear D312 after DONE (already done per pack). On ERROR keep the stopper up (already done).
  - After an error the robot finishes the SAVED job on the next START, whatever D312 says then.
  - bridge/config/pack_line.toml M444 detail_map still describes the old r3.py error codes.

Motion profile for every pick / place (all distances along the tool Z axis)
  TRAVEL      fast, at TRAVEL_Z (above everything) between areas
  APPROACH    fast down to APPROACH_CLEARANCE above the target
  NEAR        medium down to CREEP_DISTANCE above the target
  PLUNGE      very slow + low acceleration for the last CREEP_DISTANCE mm (gripper tips ~pallet)
  GRIP / RELEASE, settle
  EXTRACT     very slow back up CREEP_DISTANCE, then medium to APPROACH_CLEARANCE, then TRAVEL

Keep-out (voltage measuring apparatus)
  D_1 -> D_2 -> D_3 is a fence line seen from the robot base. The TCP may not go further
  from the base than that line (minus KEEPOUT_MARGIN for jaws + carried housing).
  Every straight move is sampled every PATH_STEP_MM and the WHOLE job is planned and
  checked before the robot moves. A job that would cross the fence is refused (ERR_KEEPOUT)
  and nothing moves. Only the TCP is checked: the elbow/wrist are not (watch the first runs).

Run
  python r3_gripper.py --fake-robot --fake-plc --code 101
        PC only: prints every move of one job with the taught coordinates
  python r3_gripper.py --check [--robot]
        Plan every job for every slot and check keep-out. With --robot also asks the controller
        for IK of every move (read-only, nothing moves) to catch unreachable points / wrist flips
  python r3_gripper.py --robot --fake-plc --code 101 --speed 0.2 --z-offset 80
        Robot only, one job, 80 mm in the air (first test after teaching)
  python r3_gripper.py --robot
        Production: waits for PLC START on .110:5012

  --boxes-empty            operator confirmed all boxes (3 + 6P GOOD) are empty (otherwise counts come from the state file)
  --box-empty retry_ng     operator emptied one box
  --pallets N              operator refilled the pallet stack (N pallets now in the stack)
"""

import argparse
import contextlib
import json
import math
import os
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import indy7_kin as kin
from common import PLC, FakePLC, Station, StationError, EmergencyStop

# ==============================================================================
# CONFIGURATION & CONSTANTS
# ==============================================================================
ROBOT_IP = "192.168.3.5"
PLC_IP = "192.168.3.110"
PLC_PORT = 5012

# Speeds (%). --speed multiplies all of them (start with 0.2 ~ 0.3)
TRAVEL_VEL, TRAVEL_ACC = 50, 40      # open air between areas, at TRAVEL_Z
APPROACH_VEL, APPROACH_ACC = 45, 40  # down to CREEP_DISTANCE above target, no stop there (blends into the creep)
NEAR_VEL, NEAR_ACC = 12, 10          # dashboard "retract" only
CREEP_VEL, CREEP_ACC = 12, 25        # last CREEP_DISTANCE mm down to grip / release: the only slow part.
#                                      Fixed - the speed slider does not scale it (12/17: x0.3 slider made it v4 a5, 6.4 s for 15 mm)
EXTRACT_VEL, EXTRACT_ACC = 25, 20    # back up CREEP_DISTANCE after grip / release, blends into the lift
SLOW_FLOOR = 0.6                     # speed slider never takes approach / extract below this x nominal
TOUCH_BLEND = 5.0                    # mm: approach -> creep and extract -> lift run on without a stop
CARRY_FACTOR = 0.8                   # all speeds x this while holding something
# Pendant travel slider: extra factor on the level moves of a job (VIA / HOP / TRAVEL: to the pick, pick -> place, home).
# Lift, approach, plunge, manual moves and the way home after an error do not change. 1.0 = as before; never above
# TRAVEL_VEL / TRAVEL_ACC.
TRAVEL_BOOST_MIN, TRAVEL_BOOST_MAX = 0.5, 2.5

APPROACH_CLEARANCE = 100.0           # mm above target (tool Z) where fast motion ends
CREEP_DISTANCE = 15.0                # mm above target where creep starts
TRAVEL_Z = None                      # world Z (mm) for moving between areas: above boxes, stack, conveyor
SETTLE_SEC = 0.15                    # wait after arriving before gripping / releasing

# ------------------------------------------------------------------------------
# DIGITAL I/O (bilateral / double solenoid: never both ON)
# ------------------------------------------------------------------------------
DO_GRIPPER_OPEN = 0
DO_GRIPPER_CLOSE = 1
SOLENOID_GAP_SEC = 0.05              # both OFF this long before energising the other coil
GRIPPER_DWELL_SEC = 0.5              # pneumatic settling time
DI_GRIP_SENSOR = None                # robot DI that is ON when jaws closed on a part (None = no sensor)
DI_STOP = None                       # robot DI wired to a stop button (None = PLC EMG only)

# ------------------------------------------------------------------------------
# PLC
# ------------------------------------------------------------------------------
HS = dict(READY="M440", START="M441", BUSY="M442", DONE="M443", ERROR="M444",
          CODE="D440", RESULT="D441")
SLOT_REG = "D442"
JOB_REG = "D312"                     # job code 101/102/103/201 (was 1 OK / 2 NG)
RUN = "M101"
EMG = "M300"
PERM = "M266"

GOOD, FINAL_NG, RETRY_NG, RETRY = 101, 102, 103, 201
# 6P pack (12/21): HMI 1 selects 4P / 6P before the pack reaches the line; .110 writes 111~113 instead of 101~103.
# 111 has its own place, 112 shares the 4P FINAL-NG box. 113 is a known code so the error says what is missing.
GOOD_6P, FINAL_NG_6P, RETRY_NG_6P = 111, 112, 113
JOB_NAMES = {GOOD: "GOOD", FINAL_NG: "FINAL-NG", RETRY_NG: "RETRY-NG", RETRY: "RETRY re-feed",
             GOOD_6P: "6P GOOD", FINAL_NG_6P: "6P FINAL-NG", RETRY_NG_6P: "6P RETRY-NG"}
PACK_6P = (GOOD_6P, FINAL_NG_6P, RETRY_NG_6P)

ERR_GRIP = 1          # nothing in the jaws after grip (needs DI_GRIP_SENSOR)
ERR_BOX = 2           # box full or count unknown
ERR_TIMEOUT = 3       # robot move timeout
ERR_KEEPOUT = 4       # planned path enters the D_1/D_2/D_3 zone, nothing moved
ERR_PALLETS = 5       # pallet stack empty / count unknown
ERR_RETRY_EMPTY = 6   # 201 but no housing in RETRY-NG box
ERR_BAD_CODE = 7      # JOB_REG not 101/102/103/111~113/201
ERR_NOT_TAUGHT = 8    # a coordinate this job needs is still None (also 113: no 6P RETRY-NG place)
ERR_GRIPPER = 9       # gripper outputs both ON / robot fault
ERR_STOPPED = 10      # STOP pressed in the middle of a PLC job: keeps the stopper up until the operator resumes

# ------------------------------------------------------------------------------
# TAUGHT POINTS - joint angles (deg), taught 12/17 on R3
# The controller TCP was ~210 mm (left from the suction tool; the gripper tips are ~120-130 mm).
# That is fine: XYZ is the controller's forward_kin of these joints, so commanding that XYZ with
# the same TCP returns the arm to exactly these joints. With a real robot the program recomputes
# XYZ from the joints at start-up, so a later TCP change in Conty cannot shift the targets.
# ------------------------------------------------------------------------------
TAUGHT_J = {
    "HOME":                 [0.0, 0.0, -90.0, 0.0, -90.0, 0.0],
    "D_1":                  [-7.44, -17.07, -97.11, -0.06, -68.89, -7.43],
    "D_2":                  [18.25, -9.11, -106.68, 1.37, -66.98, 17.65],
    "D_3":                  [-7.44, -29.07, -79.27, 1.32, -74.56, 17.76],
    "PALLET_PICK":          [-67.57, -21.67, -111.41, -0.56, -49.08, -67.16],
    "CONVEYOR_PALLET_DROP": [-25.19, -60.65, -45.5, 1.44, -76.58, -25.68],
    "CONVEYOR_PICK":        [42.3, -38.77, -83.74, 0.29, -57.42, 42.13],
    "RNG_1": [-41.55, -14.48, -119.12, -2.5, -49.46, -39.89],
    "RNG_2": [-32.66, -20.61, -111.02, -1.77, -51.82, -31.57],
    "RNG_3": [-51.21, -25.77, -101.97, -2.9, -55.08, -49.48],
    "FNG_1": [-77.75, -37.55, -79.76, -0.16, -63.47, -77.56],
    "FNG_2": [-69.32, -37.46, -79.67, 0.12, -64.41, -69.24],
    "FNG_3": [-79.64, -52.24, -51.44, -0.13, -77.46, -79.46],
    "GOOD_1": [-59.13, -38.22, -76.59, -0.18, -66.36, -59.05],
    "GOOD_2": [-51.24, -42.48, -68.97, 0.04, -69.96, -51.27],
    "GOOD_3": [-63.36, -53.01, -48.5, -0.22, -80.21, -63.29],
    "CONVEYOR_PALLET_HOUSING_DROP": None,   # derived, see HOUSING_DROP_FROM
    "GOOD_4": None, "FNG_4": None, "RNG_4": None,   # derived: 4th corner of the 2 x 2 box (teach to override)
    # 6P pack (taught 12/21 on R3): taller / wider housing, its own grip height and one GOOD place
    "CONVEYOR_PICK_6P":     [42.15, -39.36, -82.85, 0.22, -58.68, 42.10],
    "GOOD6_1":              [10.81, 0.33, -134.72, 0.5, -45.93, 10.75],
}

# Retry housing onto the pallet just dropped on the conveyor (12/17 decision):
# X/Y + orientation of CONVEYOR_PALLET_DROP, height of CONVEYOR_PICK (housing on a pallet on the conveyor)
HOUSING_DROP_FROM = ("CONVEYOR_PALLET_DROP", "CONVEYOR_PICK")

# Offline copy of the controller's forward_kin (12/17, TCP ~210 mm) for --check / fake runs
TAUGHT_XYZ = {
    "HOME":                 [350.0, -186.5, 312.0, 0.0, -180.0, 0.0],
    "D_1":                  [400.2, -240.8, 149.6, -0.3, -176.9, 0.0],
    "D_2":                  [400.5, -54.1, 150.7, -0.3, -177.0, 0.0],
    "D_3":                  [500.1, -243.5, 141.8, 179.7, -3.1, 154.4],
    "PALLET_PICK":          [-20.3, -448.2, 42.8, 178.2, -1.2, 180.0],
    "CONVEYOR_PALLET_DROP": [564.4, -459.6, -18.6, -2.4, -178.1, 0.2],
    "CONVEYOR_PICK":        [551.0, 251.8, 24.0, -0.2, -179.9, 0.0],
    "RNG_1": [127.5, -381.3, 63.0, -0.6, -176.5, 0.0],
    "RNG_2": [228.3, -380.4, 55.8, -0.7, -176.4, 0.1],
    "RNG_3": [126.8, -484.1, 61.2, -0.7, -176.4, 0.0],
    "FNG_1": [-60.4, -606.1, 58.7, 179.3, -0.3, 179.9],
    "FNG_2": [28.7, -601.9, 59.4, 178.5, -0.5, 179.9],
    "FNG_3": [-60.8, -709.7, 55.3, 178.9, -0.3, 179.8],
    "GOOD_1": [140.2, -600.5, 69.3, 179.1, -0.7, 180.0],
    "GOOD_2": [242.2, -599.1, 65.9, -1.1, -179.2, 0.0],
    "GOOD_3": [140.9, -700.6, 63.8, 178.6, -1.0, 180.0],
    "CONVEYOR_PALLET_HOUSING_DROP": None,
    # 12/21 6P points: indy7_kin.fk (same numbers as the controller for the 12/17 points), not read from Conty
    "CONVEYOR_PICK_6P": [550.0, 248.2, 22.8, 0.5, -179.2, -0.1],
    "GOOD6_1": [274.1, -134.7, 66.0, -0.3, -179.6, -0.3],
}

TRAVEL_Z = 393.5                     # world Z (same TCP) - only used now when the low level can't be reached
HOP_MIN_Z = 150.0                    # lowest level for travel between areas (TCP z; real jaw tips ~85 mm higher)

# Highest reachable TCP z straight above each point (controller IK, 12/17, seeded with its joints).
# Far points cannot reach TRAVEL_Z: travel descends to (ceiling - TOP_MARGIN) before arriving there.
TOP_Z = {
    "HOME": 392.0, "PALLET_PICK": 392.8, "CONVEYOR_PALLET_DROP": 191.4, "CONVEYOR_PICK": 389.0,
    "RNG_1": 393.0, "RNG_2": 390.8, "RNG_3": 391.2,
    "FNG_1": 388.7, "FNG_2": 389.4, "FNG_3": 255.3,
    "GOOD_1": 389.3, "GOOD_2": 355.9, "GOOD_3": 243.8,
    "CONVEYOR_PICK_6P": 392.8, "GOOD6_1": 391.0,      # indy7_kin.top_z, 12/21
}
TOP_MARGIN = 15.0                    # stay this far below the reach limit
TOP_RADIUS = 80.0                    # a target within this XY distance of a taught point uses its ceiling

# Filled from TAUGHT_XYZ by apply_taught()
HOME = CONVEYOR_PICK = CONVEYOR_PICK_6P = CONVEYOR_PALLET_DROP = CONVEYOR_PALLET_HOUSING_DROP = PALLET_PICK = None
D_1 = D_2 = D_3 = None

# Keep-out: the voltage tester. D_1 - D_2 is its face toward the robot; everything further from the
# base than that face is forbidden (D_3 marks its depth and must lie inside the zone).
KEEPOUT_MARGIN = 30.0                # jaws + half the carried housing, mm
KEEPOUT_DEPTH = 2000.0               # how far the zone extends away from the face, mm
KEEPOUT_ABOVE_Z = None               # if set, TCP above this world Z may pass over the tester
PATH_STEP_MM = 5.0
DETOUR_CLEARANCE = 80.0              # travel legs keep this far from the tester (or no closer than their own ends)
# 12/17: FINAL-NG travel cut to 214 mm from the base axis at TCP z 159 -> COLLISION stop. Conveyor <-> boxes
# must pass between the base and the tester face (x ~400), so the route needs both limits.
BASE_MIN_R = 300.0                   # travel legs keep the TCP this far from the base axis (XY), or no closer than their ends
VIA_RADII = tuple(float(r) for r in range(300, 501, 10))   # detour waypoint ring
VIA_STEP_DEG = 3
BLEND_RADIUS = 40.0                  # travel waypoints are rounded (no stop) with this radius, mm. 0 = stop at each

# Boxes: 2 x 2, slot names in fill order (layout picture: 1 front-right, 2 back-right, 3 front-left).
# Slots 1-3 are taught; slot 4 (back-left) is derived: 2 + 3 - 1 (the fourth corner), orientation of 1.
# pick = the conveyor point that job grips the housing at (6P housing has its own).
BOXES = {
    GOOD:     dict(key="good",     name="GOOD box",     slots=["GOOD_1", "GOOD_2", "GOOD_3", "GOOD_4"], poses=None,
                   pick="CONVEYOR_PICK"),
    FINAL_NG: dict(key="final_ng", name="FINAL-NG box", slots=["FNG_1", "FNG_2", "FNG_3", "FNG_4"], poses=None,
                   pick="CONVEYOR_PICK"),
    RETRY_NG: dict(key="retry_ng", name="RETRY-NG box", slots=["RNG_1", "RNG_2", "RNG_3", "RNG_4"], poses=None,
                   pick="CONVEYOR_PICK"),
    # 6P GOOD: one place (12/21). Full after one pack -> ERROR 2 until the operator empties it (pendant "비웠음").
    GOOD_6P:  dict(key="good_6p",  name="6P GOOD box",  slots=["GOOD6_1"], poses=None, pick="CONVEYOR_PICK_6P"),
    # 6P FINAL-NG (12/22): same box, slots and count (same key) as 102, gripped at the 6P height. The 92 mm side lies
    # along the belt = robot Y, where the slots are 103 mm apart. The box walls are close: watch the first one slowly.
    FINAL_NG_6P: dict(key="final_ng", name="FINAL-NG box", slots=["FNG_1", "FNG_2", "FNG_3", "FNG_4"], poses=None,
                      pick="CONVEYOR_PICK_6P"),
}
PALLET_MAX = 1                       # one pallet at the pallet spot

HERE = Path(__file__).resolve().parent
STATE_FILE = HERE / "r3_gripper_state.json"


TAUGHT_NOW: Dict[str, Optional[List[float]]] = {}


def normalize(pose):
    """Same orientation, one Euler form: (u, v, w) ~ (u-+180, -180-v, w-+180). Keeps every taught
    pose near (0, -180, 0) so straight-line orientation interpolation never takes the long way."""
    p = list(pose)
    if len(p) < 6:
        return p
    u, v, w = p[3:6]
    if abs(u) > 90:
        u, v, w = (u - 180 if u > 0 else u + 180), -180 - v, (w - 180 if w > 0 else w + 180)
    v = (v + 180) % 360 - 180
    return [*p[:3], u, v, w]


def apply_taught(xyz: Dict[str, Optional[List[float]]]):
    g = globals()
    TAUGHT_NOW.clear()
    TAUGHT_NOW.update({k: (None if p is None else normalize(p)) for k, p in xyz.items()})
    xy_from, z_from = HOUSING_DROP_FROM
    if TAUGHT_NOW.get("CONVEYOR_PALLET_HOUSING_DROP") is None and TAUGHT_NOW.get(xy_from) and TAUGHT_NOW.get(z_from):
        src = TAUGHT_NOW[xy_from]
        TAUGHT_NOW["CONVEYOR_PALLET_HOUSING_DROP"] = [src[0], src[1], TAUGHT_NOW[z_from][2], *src[3:6]]
    for k in ("HOME", "CONVEYOR_PICK", "CONVEYOR_PICK_6P", "CONVEYOR_PALLET_DROP", "CONVEYOR_PALLET_HOUSING_DROP",
              "PALLET_PICK", "D_1", "D_2", "D_3"):
        g[k] = TAUGHT_NOW.get(k)
    for box in BOXES.values():                       # 4th corner of each 2 x 2 box
        if len(box["slots"]) != 4:
            continue
        s1, s2, s3, s4 = box["slots"]
        p1, p2, p3 = (TAUGHT_NOW.get(s) for s in (s1, s2, s3))
        if TAUGHT_NOW.get(s4) is None and p1 and p2 and p3:
            TAUGHT_NOW[s4] = p4 = [p2[j] + p3[j] - p1[j] for j in range(3)] + list(p1[3:6])
            if TAUGHT_J.get(s4) is None:             # its own reach ceiling (far corners can't go high)
                try:
                    q4 = kin.ik(p4, TAUGHT_J[s1])
                    top = kin.top_z(p4, q4, TRAVEL_Z)
                    TOP_Z[s4] = top if top is not None else p4[2]
                except Exception:  # noqa: BLE001 - unreachable: the planner refuses that slot by itself
                    TOP_Z[s4] = p4[2]
    for box in BOXES.values():
        poses = [TAUGHT_NOW.get(s) for s in box["slots"]]
        box["poses"] = None if any(p is None for p in poses) else [list(p) for p in poses]


def ceiling(pose) -> float:
    """Highest z to travel at over this XY: TRAVEL_Z, lowered near far points the arm can't reach high."""
    best = None
    for k, top in TOP_Z.items():
        t = TAUGHT_NOW.get(k)
        if t is None:
            continue
        d = math.dist(pose[:2], t[:2])
        if d <= TOP_RADIUS and (best is None or d < best[0]):
            best = (d, top)
    return TRAVEL_Z if best is None else min(TRAVEL_Z, best[1] - TOP_MARGIN)


def refresh_from_robot(indy, tol=1.0):
    """Recompute XYZ from TAUGHT_J with the controller's current TCP. Read-only."""
    fresh, moved = {}, []
    for k, q in TAUGHT_J.items():
        if q is None:
            fresh[k] = None
            continue
        p = [float(v) for v in indy.forward_kin(q)["tpos"]]
        fresh[k] = p
        old = TAUGHT_XYZ.get(k)
        if old is not None and math.dist(p[:3], old[:3]) > tol:
            moved.append(f"{k} {math.dist(p[:3], old[:3]):.0f} mm")
    if moved:
        print(f"!! controller TCP differs from 12/17 ({', '.join(moved[:3])} ...): "
              f"using fresh forward_kin, joints stay as taught. Check TRAVEL_Z / KEEPOUT_MARGIN still make sense.")
    apply_taught(fresh)


# Points re-taught from the dashboard ("현재 위치 저장"): joints in r3_points.json override TAUGHT_J.
# XYZ and the travel ceiling come from indy7_kin (same numbers as the controller, checked 12/17).
POINTS_FILE = HERE / "r3_points.json"


def _kin_update(name, q):
    p = kin.fk(q)
    TAUGHT_XYZ[name] = p
    if not name.startswith("D_"):
        top = kin.top_z(p, q, TRAVEL_Z)
        TOP_Z[name] = top if top is not None else p[2]
    return p


def load_point_file():
    if not POINTS_FILE.exists():
        return {}
    try:
        data = json.loads(POINTS_FILE.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        print(f"!! {POINTS_FILE.name} unreadable ({e}) - using the points in this file")
        return {}
    for name, rec in data.items():
        if name in TAUGHT_J and isinstance(rec, dict) and len(rec.get("q", [])) == 6:
            TAUGHT_J[name] = [float(v) for v in rec["q"]]
            _kin_update(name, TAUGHT_J[name])
    if data:
        print(f"  re-taught points from {POINTS_FILE.name}: {', '.join(data)}")
    return data


def save_point(name, q, fk_pose=None):
    """Store joints for one point, recompute XYZ / ceiling / boxes. fk_pose = controller forward_kin."""
    if name not in TAUGHT_J:
        raise ValueError(f"unknown point {name}")
    data = {}
    if POINTS_FILE.exists():
        data = json.loads(POINTS_FILE.read_text(encoding="utf-8"))
    data[name] = {"q": [round(float(v), 3) for v in q], "t": time.strftime("%Y-%m-%d %H:%M:%S")}
    tmp = POINTS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, POINTS_FILE)
    TAUGHT_J[name] = [float(v) for v in q]
    p = _kin_update(name, TAUGHT_J[name])
    if fk_pose is not None:
        TAUGHT_XYZ[name] = [float(v) for v in fk_pose]
    xyz = {k: v for k, v in TAUGHT_NOW.items() if not (k == "CONVEYOR_PALLET_HOUSING_DROP" and TAUGHT_J.get(k) is None)}
    xyz[name] = TAUGHT_XYZ[name]
    apply_taught(xyz)
    return p


POINT_FILE_DATA = load_point_file()
apply_taught(TAUGHT_XYZ)


# ==============================================================================
# GEOMETRY
# ==============================================================================
def tool_z(pose: Sequence[float]):
    """Tool Z axis in the base frame, R = Rz(w) Ry(v) Rx(u) (same as palletizing_with_plc.py).
    Checked 12/17 against the controller's calculate_current_pose_rel (TCP base): identical."""
    u, v, w = (math.radians(a) for a in pose[3:6])
    cu, su, cv, sv, cw, sw = math.cos(u), math.sin(u), math.cos(v), math.sin(v), math.cos(w), math.sin(w)
    return (cw * sv * cu + sw * su, sw * sv * cu - cw * su, cv * cu)


def backoff(pose: Sequence[float], dist: float) -> List[float]:
    """Pose `dist` mm back along -tool Z (straight out the way the jaws came in)."""
    zx, zy, zz = tool_z(pose)
    return [pose[0] - dist * zx, pose[1] - dist * zy, pose[2] - dist * zz, *pose[3:6]]


def with_z(pose: Sequence[float], z: float) -> List[float]:
    return [pose[0], pose[1], z, *pose[3:6]]


def lift(pose: Sequence[float], dz: float) -> List[float]:
    return with_z(pose, pose[2] + dz)


def box_slot(box: dict, idx: int) -> List[float]:
    """idx 1..capacity -> taught grip pose of that slot."""
    return list(box["poses"][idx - 1])


def capacity(box: dict) -> int:
    return len(box["slots"])


def fmt(p) -> str:
    return "(" + ", ".join(f"{v:.1f}" for v in p) + ")"


class KeepOut:
    """Zone = the D_1-D_2 face pushed KEEPOUT_DEPTH away from the base, grown by `margin`."""

    def __init__(self, d1, d2, d3=None, margin=30.0, above_z=None, depth=KEEPOUT_DEPTH):
        self.margin, self.above_z, self.poly = margin, above_z, None
        if d1 is None or d2 is None:
            return
        # Face direction from D_1 -> D_2, normal pointing away from the base. The zone spans all
        # three points sideways and starts at whichever point is nearest the base.
        a = (d1[0], d1[1])
        ex, ey = d2[0] - a[0], d2[1] - a[1]
        L = math.hypot(ex, ey)
        ux, uy = ex / L, ey / L
        nx, ny = -uy, ux
        mid = (a[0] + ex / 2, a[1] + ey / 2)
        if nx * mid[0] + ny * mid[1] < 0:          # normal must point away from the base
            nx, ny = -nx, -ny
        pts = [p for p in (d1, d2, d3) if p is not None]
        s = [(p[0] - a[0]) * ux + (p[1] - a[1]) * uy for p in pts]
        near = min((p[0] - a[0]) * nx + (p[1] - a[1]) * ny for p in pts)

        def at(si, ni):
            return (a[0] + ux * si + nx * ni, a[1] + uy * si + ny * ni)
        self.poly = [at(min(s), near), at(max(s), near), at(max(s), near + depth), at(min(s), near + depth)]

    def _inside(self, p):
        sign = None
        for a, b in zip(self.poly, self.poly[1:] + self.poly[:1]):
            c = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
            s = c >= 0
            if sign is None:
                sign = s
            elif s != sign:
                return False
        return True

    @staticmethod
    def _seg_dist(p, a, b):
        ex, ey = b[0] - a[0], b[1] - a[1]
        L2 = ex * ex + ey * ey
        s = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * ex + (p[1] - a[1]) * ey) / L2))
        return math.hypot(p[0] - a[0] - s * ex, p[1] - a[1] - s * ey)

    def violates(self, pose) -> bool:
        if self.poly is None:
            return False
        if self.above_z is not None and pose[2] > self.above_z:
            return False
        p = (pose[0], pose[1])
        if self._inside(p):
            return True
        return any(self._seg_dist(p, a, b) < self.margin for a, b in zip(self.poly, self.poly[1:] + self.poly[:1]))

    def clear(self, a, b) -> bool:
        n = max(1, int(math.dist(a[:3], b[:3]) / PATH_STEP_MM))
        return not any(self.violates([a[j] + (b[j] - a[j]) * i / n for j in range(3)]) for i in range(n + 1))

    def check_path(self, a, b, label=""):
        n = max(1, int(math.dist(a[:3], b[:3]) / PATH_STEP_MM))
        for i in range(n + 1):
            p = [a[j] + (b[j] - a[j]) * i / n for j in range(3)]
            if self.violates(p):
                raise StationError(ERR_KEEPOUT, f"keep-out: {label} passes {fmt(p)} (voltage tester zone)")

    def dist(self, pose) -> float:
        """XY distance from the tester zone (0 inside). Infinite if no zone / above KEEPOUT_ABOVE_Z."""
        if self.poly is None or (self.above_z is not None and pose[2] > self.above_z):
            return math.inf
        p = (pose[0], pose[1])
        if self._inside(p):
            return 0.0
        return min(self._seg_dist(p, a, b) for a, b in zip(self.poly, self.poly[1:] + self.poly[:1]))

    @staticmethod
    def _cross(p, q, r, s):
        d = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])  # noqa: E731
        return d(p, q, r) * d(p, q, s) < 0 and d(r, s, p) * d(r, s, q) < 0

    def leg_min(self, a, b) -> float:
        if self.above_z is None and self.poly is not None:     # exact: XY segment vs polygon
            p, q = (a[0], a[1]), (b[0], b[1])
            if self._inside(p) or self._inside(q):
                return 0.0
            edges = list(zip(self.poly, self.poly[1:] + self.poly[:1]))
            if any(self._cross(p, q, e0, e1) for e0, e1 in edges):
                return 0.0
            return min(min(self._seg_dist(p, e0, e1), self._seg_dist(q, e0, e1),
                           self._seg_dist(e0, p, q), self._seg_dist(e1, p, q)) for e0, e1 in edges)
        n = max(1, int(math.dist(a[:3], b[:3]) / PATH_STEP_MM))
        return min(self.dist([a[j] + (b[j] - a[j]) * i / n for j in range(3)]) for i in range(n + 1))

    @staticmethod
    def base_r_min(a, b) -> float:
        """Closest XY distance of the straight leg a->b to the base axis."""
        return KeepOut._seg_dist((0.0, 0.0), a[:2], b[:2])

    @staticmethod
    def base_ok(a, b) -> bool:
        need = min(BASE_MIN_R, math.hypot(a[0], a[1]), math.hypot(b[0], b[1])) - 1.0
        return KeepOut.base_r_min(a, b) >= need

    def roomy(self, a, b) -> bool:
        """The leg never gets closer to the tester than DETOUR_CLEARANCE, nor to the base axis than
        BASE_MIN_R - or than its own ends if they already sit closer (e.g. HOME is ~50 mm from the face)."""
        if not self.base_ok(a, b):
            return False
        if self.poly is None:
            return True
        need = min(DETOUR_CLEARANCE, self.dist(a), self.dist(b)) - 1.0
        return self.leg_min(a, b) >= max(need, self.margin)

    def detour(self, a, b):
        """[] if a->b keeps its distance from the tester and the base, else 1 (or 2) waypoints on a ring
        around the base that keep both. Shortest such route wins."""
        if a is None or self.roomy(a, b):
            return []
        cands = []
        for r in VIA_RADII:
            for deg in range(-180, 180, VIA_STEP_DEG):
                v = [r * math.cos(math.radians(deg)), r * math.sin(math.radians(deg)), b[2], *b[3:6]]
                if self.dist(v) >= DETOUR_CLEARANCE:
                    cands.append(v)
        # Shortest first, stop at the first route that keeps both limits (checking every pair took minutes).
        L = lambda p, q: math.dist(p[:2], q[:2])  # noqa: E731
        for v in sorted(cands, key=lambda v: L(a, v) + L(v, b)):
            if self.roomy(a, v) and self.roomy(v, b):
                return [v]
        first = sorted((v for v in cands if self.roomy(a, v)), key=lambda v: L(a, v))[:300]   # two waypoints
        last = sorted((w for w in cands if self.roomy(w, b)), key=lambda w: L(w, b))[:300]
        da = [L(a, v) for v in first]
        db = [L(w, b) for w in last]
        pairs = sorted((da[i] + L(v, w) + db[j], i, j) for i, v in enumerate(first) for j, w in enumerate(last))
        for _, i, j in pairs:
            if self.roomy(first[i], last[j]):
                return [first[i], last[j]]
        raise StationError(ERR_KEEPOUT, f"keep-out: no detour from {fmt(a[:3])} to {fmt(b[:3])} "
                                        f"clear of the tester ({DETOUR_CLEARANCE:.0f}) and the base ({BASE_MIN_R:.0f})")


# ==============================================================================
# ROBOT (IndyDCP3) - palletize style motion with stop checks
# ==============================================================================
class Move:
    def __init__(self, phase, pose, vel, acc, blend=0.0, level=False, carrying=False):
        self.phase, self.pose, self.vel, self.acc = phase, list(pose), vel, acc
        self.level, self.carrying = level, carrying
        self.boost = False      # level move of a job: takes the pendant travel slider, read when it is sent
        self.blend = blend      # > 0: do not stop here, round the corner into the next move with this radius (mm)


class R3Robot:
    """movel + wait with op_state/stop checks, interlocked gripper."""

    def __init__(self, ip, stop_check=lambda: False):
        from neuromeka import IndyDCP3, OpState, TaskBaseType, StopCategory, BlendingType
        self.indy = IndyDCP3(robot_ip=ip, index=0)
        self.OpState, self.Base, self.Stop, self.Blend = OpState, TaskBaseType, StopCategory, BlendingType
        self.queued = False     # blended moves sent and not yet waited for
        self.stop_check = stop_check
        self.fault_states = {OpState.VIOLATE, OpState.COLLISION, OpState.STOP_AND_OFF,
                             getattr(OpState, "VIOLATE_HARD", OpState.VIOLATE)}

    # ---- I/O
    def _signals(self, raw):
        sig = raw.get("signals", []) if isinstance(raw, dict) else raw
        out = {}
        for s in sig or []:
            if isinstance(s, dict):
                out[int(s.get("address", -1))] = s.get("state") in (1, True, "ON", "STATE_ON")
        return out

    def di(self, pin) -> bool:
        return self._signals(self.indy.get_di()).get(pin, False)

    def do_states(self) -> Dict[int, bool]:
        return self._signals(self.indy.get_do())

    def _set_do(self, pin, on):
        self.indy.set_do([{"address": pin, "state": 1 if on else 0}])

    def gripper(self, close: bool):
        """Double solenoid: de-energise the other coil, wait, energise this one, verify."""
        on_pin, off_pin = (DO_GRIPPER_CLOSE, DO_GRIPPER_OPEN) if close else (DO_GRIPPER_OPEN, DO_GRIPPER_CLOSE)
        self._set_do(off_pin, False)
        time.sleep(SOLENOID_GAP_SEC)
        self._set_do(on_pin, True)
        st = self.do_states()
        if st.get(DO_GRIPPER_OPEN) and st.get(DO_GRIPPER_CLOSE):
            self._set_do(DO_GRIPPER_OPEN, False)
            self._set_do(DO_GRIPPER_CLOSE, False)
            raise StationError(ERR_GRIPPER, "gripper DO0 and DO1 both ON - both turned off")
        time.sleep(GRIPPER_DWELL_SEC)

    def gripper_state(self) -> Optional[bool]:
        """True closed, False open, None unknown (both off / both on)."""
        st = self.do_states()
        o, c = st.get(DO_GRIPPER_OPEN, False), st.get(DO_GRIPPER_CLOSE, False)
        return None if o == c else c

    def holding(self) -> Optional[bool]:
        return None if DI_GRIP_SENSOR is None else self.di(DI_GRIP_SENSOR)

    # ---- motion
    def ok(self) -> bool:
        return self.indy.get_robot_data().get("op_state") in (self.OpState.IDLE, self.OpState.MOVING)

    def pose(self):
        return list(self.indy.get_robot_data()["p"])

    def recover(self, timeout=15.0):
        """Clear a COLLISION / VIOLATE stop (same as Conty's recover). Returns the op_state name it ended in.
        Does not move the arm; the controller only re-enables it where it stands."""
        st = self.indy.get_robot_data().get("op_state")
        if st in (self.OpState.IDLE, self.OpState.MOVING):
            return "IDLE"
        self.indy.recover()
        t0 = time.time()
        while time.time() - t0 < timeout:
            time.sleep(0.3)
            st = self.indy.get_robot_data().get("op_state")
            if st == self.OpState.IDLE:
                return "IDLE"
        raise StationError(ERR_GRIPPER, f"recover: robot still in op_state {st} after {timeout:.0f} s "
                                        f"(emergency button pressed? servo off? -> Conty)")

    def stop(self):
        self.queued = False
        try:
            self.indy.stop_motion(stop_category=self.Stop.CAT2)
        except Exception as e:  # noqa: BLE001
            print(f"  [WARN] stop_motion failed: {e}")

    def _stopping(self) -> bool:
        return self.stop_check() or (DI_STOP is not None and self.di(DI_STOP))

    def movel(self, pose, vel, acc, timeout=60.0, blend=0.0):
        """blend > 0: queue the move (BlendingType.DUPLICATE, corner radius `blend`) and return at once -
        the robot does not stop at `pose`. The next move with blend 0 waits for the whole chain."""
        if self._stopping():
            if self.queued:
                self.stop()                                 # queued moves are still running
            raise EmergencyStop()
        if blend > 0 or self.queued:
            self.indy.movel(ttarget=list(pose), blending_type=self.Blend.DUPLICATE, blending_radius=float(blend),
                            base_type=self.Base.ABSOLUTE, vel_ratio=vel, acc_ratio=acc)
        else:
            self.indy.movel(ttarget=list(pose), base_type=self.Base.ABSOLUTE, vel_ratio=vel, acc_ratio=acc)
        t0 = time.time()
        while time.time() - t0 < 0.5:                       # wait for motion to start
            if self.indy.get_motion_data().get("is_in_motion", False):
                break
            time.sleep(0.02)
        if blend > 0:
            self.queued = True
            st = self.indy.get_robot_data().get("op_state")
            if st in self.fault_states:
                raise StationError(ERR_GRIPPER, f"robot op_state {st} (collision/violation) - 대시보드 리셋 (또는 Conty 복구)")
            return
        self.queued = False
        self._wait_idle(t0, timeout * 3)                    # the wait covers the queued moves too

    def wait_done(self, timeout=180.0):
        """After blended moves: wait until the chain has finished."""
        if self.queued:
            self.queued = False
            self._wait_idle(time.time(), timeout)

    def _wait_idle(self, t0, timeout):
        while time.time() - t0 < timeout:
            if self._stopping():
                self.stop()
                raise EmergencyStop()
            m, st = self.indy.get_motion_data(), self.indy.get_robot_data().get("op_state")
            if st in self.fault_states:
                raise StationError(ERR_GRIPPER, f"robot op_state {st} (collision/violation) - 대시보드 리셋 (또는 Conty 복구)")
            if not m.get("is_in_motion", False) and st == self.OpState.IDLE:
                return
            time.sleep(0.02)
        self.stop()
        raise StationError(ERR_TIMEOUT, "robot move timeout")

    def move_j(self, pose, speed):        # common.Station.run() calls this once (already at HOME)
        self.movel(pose, speed, speed)

    # ---- pendant (dashboard hold-to-jog): non-blocking, re-targeted while the button is held
    def joints(self):
        return list(self.indy.get_robot_data()["q"])

    def jog_to(self, kind, target, vel):
        """Start a move toward target without waiting ('task' pose or 'joint' angles), Conty teaching mode.
        Returns False when the controller refuses because the previous jog move is still running
        (Conty 3.3 does not re-target a running move: 'Another motion is running'). 12/19: that refusal
        used to stop the hold-jog after ~20 mm - now the caller just tries again once the move ends."""
        if self._stopping():
            raise EmergencyStop()
        st = self.indy.get_robot_data().get("op_state")
        if st in self.fault_states:
            raise StationError(ERR_GRIPPER, f"robot op_state {st} - 대시보드 리셋 (또는 Conty 복구)")
        try:
            if kind == "task":
                self.indy.movel(ttarget=list(target), base_type=self.Base.ABSOLUTE, vel_ratio=vel, acc_ratio=vel,
                                teaching_mode=True)
            else:
                from neuromeka import JointBaseType
                self.indy.movej(jtarget=list(target), base_type=JointBaseType.ABSOLUTE, vel_ratio=vel, acc_ratio=vel,
                                teaching_mode=True)
        except Exception as e:  # noqa: BLE001  (grpc.RpcError)
            if "Another motion is running" in str(e):
                return False
            raise
        return True

    def in_motion(self) -> bool:
        return bool(self.indy.get_motion_data().get("is_in_motion", False))


class FakeR3Robot:
    def __init__(self, start=None):
        self.p, self.closed = (list(start) if start else None), None

    def gripper(self, close):
        self.closed = close
        print(f"    [ROBOT] gripper {'CLOSE (DO0 off -> DO1 on)' if close else 'OPEN (DO1 off -> DO0 on)'}")

    def gripper_state(self):
        return self.closed

    def holding(self):
        return None

    def ok(self):
        return True

    def pose(self):
        return self.p

    def stop(self):
        print("    [ROBOT] stop")

    def movel(self, pose, vel, acc, timeout=60.0, blend=0.0):
        self.p = list(pose)

    def move_j(self, pose, speed):
        self.movel(pose, speed, speed)


# ==============================================================================
# STATE (box counts, pallet stack, job progress) - survives restarts / crashes
# ==============================================================================
class State:
    """job = {"code": 101..201, "op": index of the pick/place in that job, "holding": bool}.
    Saved right after every grip and every release, so a restart never picks twice or places twice."""

    def __init__(self, path: Path):
        self.path = path
        self.d = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        self.d.setdefault("boxes", {})          # key -> count, missing = unknown
        self.d.setdefault("pallets", None)      # pallets left in stack, None = unknown
        self.d.setdefault("job", None)

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.d, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)              # atomic: a crash never leaves half a file

    def saved_job(self):
        """The stopped job the next START must finish, or None = read D312 again. With empty jaws a 101/102/103
        job (or a 201 that has not moved its pallet) has nothing to finish, and the pack at the stopper may be
        another one by now. 12/20: a 102 that stopped before the pick sent the next GOOD pack to FINAL-NG."""
        job = self.d["job"]
        if job and not job["holding"] and (job["code"] != RETRY or job["op"] == 0):
            return None
        return job

    def count(self, code) -> Optional[int]:
        return self.d["boxes"].get(BOXES[code]["key"])

    def set_count(self, code, n):
        self.d["boxes"][BOXES[code]["key"]] = n


class Op:
    """One pick + place. src/dst are taught poses (None if not needed on resume)."""

    def __init__(self, label, src, dst, on_grip=None, on_release=None, slot=None):
        self.label, self.src, self.dst = label, src, dst
        self.on_grip, self.on_release, self.slot = on_grip, on_release, slot


# ==============================================================================
# R3 STATION
# ==============================================================================
class R3Gripper(Station):
    name = "R3"
    perm = PERM
    always = ("M280", "M281", "M282", "M284")   # pause, box emptied, pallet placed: no arm motion
    during = ("M280",)                          # pause pressed while the arm moves: taken after the cycle
    hmi_paused = False                          # paused by HMI M280 (not by the dashboard's MANUAL or STOP)
    run_dev = RUN
    emg_dev = EMG
    retreat_on_error = True

    def __init__(self, plc, robot, state: State, speed_scale=1.0, z_offset=0.0):
        super().__init__(plc, robot, HS, HOME, speed_scale=speed_scale, z_offset=z_offset)
        self.state = state
        self.travel_boost = 1.0              # pendant: level moves of a job (TRAVEL_BOOST_MIN..MAX)
        self.motion = threading.Lock()       # one mover at a time (PLC job or dashboard)
        self.shown = {}                      # HMI words already written
        self.soft_stop = threading.Event()   # dashboard STOP: holds until reset
        self.clear_req = False               # operator acknowledged the error: loop clears M444 once READY is on
        self.fence = KeepOut(D_1, D_2, D_3, KEEPOUT_MARGIN, KEEPOUT_ABOVE_Z)

    # ---- speeds / offsets
    def sp(self, v, carrying=False, floor=0.0):
        """floor: the speed slider scales this move down to no less than floor x nominal."""
        return max(1, min(100, round(v * max(self.speed_scale, floor) * (CARRY_FACTOR if carrying else 1.0))))

    def travel_sp(self, carrying=False, boost=False):
        """(vel, acc) of a level move between areas. boost: with the pendant travel slider."""
        k = self.travel_boost if boost else 1.0
        return tuple(max(1, min(top, round(self.sp(top, carrying) * k))) for top in (TRAVEL_VEL, TRAVEL_ACC))

    def send(self, m):
        """Print + movel. A boosted move takes the sliders as they are now, not as they were at planning."""
        if m.boost:
            m.vel, m.acc = self.travel_sp(m.carrying, True)
        print(f"  {m.phase:<30} {fmt(m.pose)}  v{m.vel} a{m.acc}")
        self.robot.movel(m.pose, m.vel, m.acc, blend=m.blend)

    def off(self, pose):
        """--z-offset air run: every taught target lifted, HOME / TRAVEL_Z unchanged."""
        return lift(pose, self.z_offset) if self.z_offset else list(pose)

    # ---- motion building blocks
    def hop_z(self, cur, target):
        """Low level travel: max(z of both ends, HOP_MIN_Z), if that is under the reach ceiling at both
        ends. The tester is passed around in XY (detour), never over, so height buys nothing there.
        None = climb to the ceiling as before."""
        if cur is None or TRAVEL_Z is None:
            return None
        z = max(cur[2], target[2], HOP_MIN_Z)
        if z > min(max(ceiling(cur), cur[2]), max(ceiling(target), target[2])) + 0.5:
            return None
        return z

    def travel_to(self, cur, target, carrying, phase, land=None):
        """cur -> across -> straight down to `land` (default target; target = the point above it).
        Clear of the tester: a level hop at the higher end's z. Otherwise up to the ceiling, across
        (via a detour near the base if needed), down. The last move ends with the robot's own decel."""
        moves = []
        end = target if land is None else land
        fast, carry = (self.sp(APPROACH_VEL, carrying, SLOW_FLOOR), self.sp(APPROACH_ACC, carrying, SLOW_FLOOR)), self.travel_sp(carrying)

        def add(ph, pose, v, a, level=False):
            prev = moves[-1].pose if moves else cur
            if prev is None or math.dist(prev[:3], pose[:3]) > 0.5:
                moves.append(Move(f"{phase}_{ph}", pose, v, a, level=level, carrying=carrying))

        z = self.hop_z(cur, target)
        if z is not None:
            a, b = with_z(cur, z), with_z(target, z)
            add("LIFT", a, *fast)
            for v in self.fence.detour(a, b):
                add("VIA", v, *carry, level=True)
            add("HOP", b, *carry, level=True)
        elif TRAVEL_Z is not None:
            hi = None
            if cur is not None:
                hi = with_z(cur, max(ceiling(cur), cur[2]))
                add("LIFT", hi, *fast)
            over = with_z(target, max(ceiling(target), target[2]))
            for v in self.fence.detour(hi, over):
                add("VIA", v, *carry, level=True)
            add("TRAVEL", over, *carry, level=True)
        add("APPROACH", end, *fast)
        self.round_corners(cur, moves)
        return moves

    def round_corners(self, cur, moves):
        """No stop at the travel waypoints: every corner but the last gets a blend radius, if the rounded
        corner (inside the chord BLEND_RADIUS before -> after the point) still keeps off the tester and base."""
        for i in range(len(moves) - 1):
            prev = moves[i - 1].pose if i else cur
            c, nxt = moves[i].pose, moves[i + 1].pose
            if prev is None:
                continue
            lin, lout = math.dist(prev[:3], c[:3]), math.dist(c[:3], nxt[:3])
            r = min(BLEND_RADIUS, 0.4 * lin, 0.4 * lout)
            if r < 5.0:
                continue
            pa = [c[j] + (prev[j] - c[j]) * r / lin for j in range(3)]
            pb = [c[j] + (nxt[j] - c[j]) * r / lout for j in range(3)]
            base_need = min(BASE_MIN_R, math.hypot(pa[0], pa[1]), math.hypot(pb[0], pb[1])) - 30.0
            if self.fence.leg_min(pa, pb) >= KEEPOUT_MARGIN + 10.0 and self.fence.base_r_min(pa, pb) >= base_need:
                moves[i].blend = round(r, 1)

    def touch(self, target, carrying, phase):
        """Last CREEP_DISTANCE to the target (travel_to(..., land=backoff(target, CREEP_DISTANCE)) first).
        Fixed slow speed, the slider does not change it."""
        return [Move(f"{phase}_PLUNGE", target, CREEP_VEL, CREEP_ACC)]

    def extract(self, target, carrying, phase):
        """target -> CREEP_DISTANCE back up, no stop at the end (runs on into the next lift)."""
        return [Move(f"{phase}_EXTRACT", backoff(target, CREEP_DISTANCE), self.sp(EXTRACT_VEL, carrying, SLOW_FLOOR),
                     self.sp(EXTRACT_ACC, carrying, SLOW_FLOOR), blend=TOUCH_BLEND)]

    @staticmethod
    def into_creep(moves):
        """The approach runs straight on into the creep (same vertical line): no stop CREEP_DISTANCE above."""
        if moves and moves[-1].phase.endswith("_APPROACH"):
            moves[-1].blend = TOUCH_BLEND
        return moves

    def op_segments(self, cur, op: Op, holding: bool):
        """[(action, moves)] for one pick/place. holding=True: resume, skip the pick half.
        action after the moves: 'open' / 'close' / None. Returns (segments, end pose)."""
        dst = self.off(op.dst)
        a_dst = backoff(dst, APPROACH_CLEARANCE)
        segs = []
        if not holding:
            src = self.off(op.src)
            a_src = backoff(src, APPROACH_CLEARANCE)
            segs += [("open", []),                                               # jaws open BEFORE going down
                     (None, self.into_creep(self.travel_to(cur, a_src, False, f"PICK[{op.label}]",
                                                           land=backoff(src, CREEP_DISTANCE)))),
                     ("close", self.touch(src, False, f"PICK[{op.label}]")),
                     (None, self.extract(src, True, f"PICK[{op.label}]"))]
            cur = backoff(src, CREEP_DISTANCE)
        segs += [(None, self.into_creep(self.travel_to(cur, a_dst, True, f"PLACE[{op.label}]",
                                                       land=backoff(dst, CREEP_DISTANCE)))),
                 ("open", self.touch(dst, True, f"PLACE[{op.label}]")),
                 (None, self.extract(dst, False, f"PLACE[{op.label}]"))]
        return segs, backoff(dst, CREEP_DISTANCE)

    def check_moves(self, start, moves: List[Move]):
        """Refuse before moving if any straight line enters the keep-out or cuts in toward the base."""
        prev = start
        for m in moves:
            if prev is not None:
                self.fence.check_path(prev, m.pose, m.phase)
                if not self.fence.base_ok(prev, m.pose):
                    raise StationError(ERR_KEEPOUT, f"base: {m.phase} passes {self.fence.base_r_min(prev, m.pose):.0f} mm "
                                                    f"from the base axis (min {BASE_MIN_R:.0f})")
            elif self.fence.violates(m.pose):
                raise StationError(ERR_KEEPOUT, f"keep-out: {m.phase} target {fmt(m.pose)}")
            prev = m.pose

    def need(self, **coords):
        missing = [k for k, v in coords.items() if v is None]
        if missing:
            raise StationError(ERR_NOT_TAUGHT, f"not taught yet: {', '.join(missing)}")

    # ---- jobs = list of Op, built from the state at START
    def ops_for(self, code, first_op, holding) -> List[Op]:
        st = self.state
        if code == RETRY_NG_6P:
            raise StationError(ERR_NOT_TAUGHT, f"{code} {JOB_NAMES[code]}: no 6P RETRY-NG place taught - take the pack off by hand")
        if code in BOXES:
            box = BOXES[code]
            pick = TAUGHT_NOW.get(box["pick"])
            self.need(HOME=HOME, TRAVEL_Z=TRAVEL_Z, **{box["pick"]: pick, box["key"] + "_box_slots": box["poses"]})
            n = st.count(code)
            if n is None:
                raise StationError(ERR_BOX, f"{box['name']} count unknown - empty it, run with --box-empty {box['key']}")
            if n >= capacity(box):
                raise StationError(ERR_BOX, f"{box['name']} full ({n}/{capacity(box)})")
            slot = n + 1

            def placed():
                st.set_count(code, slot)
                self.plc.set_word(SLOT_REG, slot)
            return [Op(JOB_NAMES[code], pick, box_slot(box, slot), on_release=placed, slot=slot)]

        # 201: pallet spot -> conveyor, then last RETRY-NG housing -> onto that pallet
        self.need(HOME=HOME, TRAVEL_Z=TRAVEL_Z, PALLET_PICK=PALLET_PICK,
                  CONVEYOR_PALLET_DROP=CONVEYOR_PALLET_DROP,
                  CONVEYOR_PALLET_HOUSING_DROP=CONVEYOR_PALLET_HOUSING_DROP, retry_ng_box_slots=BOXES[RETRY_NG]["poses"])
        ops = []
        if first_op == 0:
            pallets = st.d["pallets"]
            if not holding and not pallets:
                raise StationError(ERR_PALLETS, f"no pallet at the pallet spot ({pallets}) - put one back, run with --pallets 1")
            ops.append(Op("PALLET", PALLET_PICK if not holding else None, CONVEYOR_PALLET_DROP,
                          on_grip=lambda: st.d.update(pallets=pallets - 1)))
        n = st.count(RETRY_NG)
        if not (first_op == 1 and holding) and not n:
            raise StationError(ERR_RETRY_EMPTY, f"RETRY-NG box has no housing (count {n})")
        src = box_slot(BOXES[RETRY_NG], n) if n else None

        def taken():
            st.set_count(RETRY_NG, n - 1)
            self.plc.set_word(SLOT_REG, n)
        ops.append(Op("RETRY-HOUSING", None if (first_op == 1 and holding) else src,
                      CONVEYOR_PALLET_HOUSING_DROP, on_grip=taken, slot=n))
        return ops

    def plan(self, code, start, first_op=0, holding=False):
        """Whole job + return home, keep-out checked before anything moves."""
        ops = self.ops_for(code, first_op, holding)
        plan, cur = [], start
        for k, op in enumerate(ops):
            segs, cur = self.op_segments(cur, op, holding and k == 0)
            plan.append((first_op + k, op, segs))
        home = self.travel_to(cur, HOME, False, "HOME")
        moves = [m for _, _, segs in plan for _, mv in segs for m in mv] + home
        self.check_moves(start, moves)
        for m in moves:
            if m.level:
                m.boost = True
                m.vel, m.acc = self.travel_sp(m.carrying, True)
        return plan, home

    # ---- execution
    def execute(self, code, plan, home):
        st = self.state
        for idx, op, segs in plan:
            for action, moves in segs:
                for m in moves:
                    self.send(m)
                if action == "close":
                    self._settle()
                    time.sleep(SETTLE_SEC)
                    self.robot.gripper(True)
                    if self.robot.holding() is False:
                        self.robot.gripper(False)
                        raise StationError(ERR_GRIP, f"{op.label}: grip sensor OFF after close - nothing in the jaws")
                    if op.on_grip:
                        op.on_grip()
                    st.d["job"] = {"code": code, "op": idx, "holding": True}
                    st.save()
                elif action == "open":
                    if moves:
                        time.sleep(SETTLE_SEC)
                    if not moves and self.robot.gripper_state() is False:
                        continue                            # already open, nothing to do
                    self._settle()                          # never switch the jaws while a blended move runs
                    self.robot.gripper(False)
                    if moves:                               # a real release (not the pre-pick open)
                        if op.on_release:
                            op.on_release()
                        st.d["job"] = {"code": code, "op": idx + 1, "holding": False}
                        st.save()
        for m in home:
            self.send(m)
        self._settle()
        st.d["job"] = None
        st.save()

    def _settle(self):
        if hasattr(self.robot, "wait_done"):
            self.robot.wait_done()

    def cycle(self, start_step):
        job = self.state.saved_job()
        code = job["code"] if job else self.plc.word(JOB_REG)    # latch once; a resume finishes the saved job
        if code not in JOB_NAMES:
            raise StationError(ERR_BAD_CODE, f"{JOB_REG} = {code}: not 101/102/103/111/112/113/201")
        first, holding = (job["op"], job["holding"]) if job else (0, False)
        print(f"  job {code} {JOB_NAMES[code]}" + (f" (resume op {first}, holding={holding})" if job else ""))
        plan, home = self.plan(code, self.robot.pose(), first, holding)
        if not job and self.state.d["job"]:
            self.state.d["job"] = None                  # dropped: execute() saves the job once the part is gripped
            self.state.save()
        self.execute(code, plan, home)
        print(f"  job {code} {JOB_NAMES[code]} done")
        return code

    # ---- start-up / error recovery
    def go_home_safe(self):
        cur = self.robot.pose()
        if cur is not None and self.fence.violates(cur):
            raise StationError(ERR_KEEPOUT, f"robot is inside the keep-out at {fmt(cur)} - jog it out by hand")
        moves = self.travel_to(cur, HOME, False, "HOME")
        self.check_moves(cur, moves)
        for m in moves:
            self.send(m)

    def retreat(self):
        """After an error: creep back along tool Z, then home via TRAVEL_Z. Never opens the jaws."""
        try:
            if not self.robot.ok():
                print("  R3 robot faulted - left in place (recover in Conty, then HMI resume)")
                return
            p = self.robot.pose()
            if p is not None:
                out = backoff(p, CREEP_DISTANCE)
                self.fence.check_path(p, out, "RETREAT")
                self.robot.movel(out, self.sp(CREEP_VEL), self.sp(CREEP_ACC))
            self.go_home_safe()
        except Exception as e:  # noqa: BLE001 - report, keep the original error
            print(f"  R3 retreat failed: {e}")

    def run(self, max_cycles=None):
        if HOME is None or TRAVEL_Z is None:
            raise SystemExit("HOME / TRAVEL_Z not taught - fill in the coordinates block first")
        job = self.state.saved_job()
        if job:
            print(f"  state file: job {job['code']} unfinished (op {job['op']}, holding={job['holding']}). "
                  f"Next START finishes it.")
        print("R3 start: safe move home (up to TRAVEL_Z first)")
        self.go_home_safe()
        self.loop(max_cycles=max_cycles)

    def loop(self, max_cycles=None, should_quit=lambda: False):
        """common.Station.run without its straight-line move home (that move is not keep-out checked).
        Holds self.motion while a cycle runs so a dashboard move can never overlap a PLC job."""
        hs, done = self.hs, 0
        try:
            while (max_cycles is None or done < max_cycles) and not should_quit():
                try:
                    ready = self.robot.ok() and not self.paused
                    self.plc.set_bit(hs["READY"], ready)
                    if ready and self.clear_req:
                        self.clear_error()
                    if self.emg_dev and self.plc.bit(self.emg_dev):
                        raise EmergencyStop()
                    self.manual()
                    self.show()
                    running = self.run_dev is None or self.plc.bit(self.run_dev)
                    if running and not self.paused and self.plc.bit(hs["START"]) and self.motion.acquire(blocking=False):
                        try:
                            self.show(busy=True)
                            self.do_cycle()
                        except EmergencyStop:
                            # ERROR before READY can drop (STOP -> MANUAL): with both off the ladder's 5 s timer
                            # (T1 & /M440 & /M444) lowers the stopper and the unsorted pack leaves.
                            try:
                                if not self.plc.bit(hs["DONE"]):   # DONE 뒤의 STOP은 분류가 끝난 뒤 → ERROR 아님
                                    self.plc.set_word(hs["CODE"], ERR_STOPPED)
                                    self.plc.set_bit(hs["ERROR"], True)
                            except Exception as e:  # noqa: BLE001 - a dead PLC link must not skip the robot stop
                                print(f"  PLC write failed on STOP: {e}")
                            raise
                        finally:
                            self.motion.release()
                        done += 1
                    else:
                        time.sleep(0.05)
                except EmergencyStop:
                    print("  STOP: robot stopped")
                    self.robot.stop()
                    self.plc.set_bit(hs["BUSY"], False)
                    while (self.emg_dev and self.plc.bit(self.emg_dev)) or self.soft_stop.is_set():
                        if should_quit():
                            break
                        time.sleep(0.2)
                    try:                                # DONE 뒤 STOP: 안 끄면 다음 START(/M443)가 안 온다
                        if self.plc.bit(hs["DONE"]):
                            while self.plc.bit(hs["START"]) and not should_quit():
                                time.sleep(0.05)
                            self.plc.set_bit(hs["DONE"], False)
                    except Exception as e:  # noqa: BLE001
                        print(f"  DONE 끄기 실패: {e}")
                    self.drop_stale()
        except KeyboardInterrupt:
            print("\nCtrl+C: robot stop")
            self.robot.stop()
        finally:
            self.plc.set_bit(hs["READY"], False)
            self.plc.set_bit(hs["BUSY"], False)

    # ---- error release. M441 START needs /M444, so nothing starts again until the robot side clears it
    def clear_error(self):
        """Loop thread only, right after READY = 1 was written (never clear ERROR while READY is off,
        the ladder would lower the stopper). The pack still at the stopper gets a new START."""
        self.clear_req = False
        self.plc.set_word(self.hs["CODE"], 0)
        self.plc.set_bit(self.hs["ERROR"], False)
        print("  R3 ERROR cleared by operator - waiting for START")

    def resume(self):
        """HMI M279. Same release as the dashboard's AUTO button."""
        self.paused = False
        self.clear_req = True

    # ---- HMI buttons (R3-04 screen, same addresses as r3.py)
    def buttons(self):
        return {
            "M274": self._manual_open,
            "M275": self._manual_close,
            "M279": self._hmi_resume,
            "M280": self._hmi_pause,
            "M281": lambda: self.clear_box(GOOD),
            "M282": lambda: self.clear_box(FINAL_NG),
            "M284": self.pallet_placed,
        }

    def permitted(self, dev):
        # undoing an HMI pause is normal running, not recovery: no manual permission, as long as there is no error
        if dev == "M279" and self.hmi_paused and not self.plc.bit(self.hs["ERROR"]):
            return True
        return super().permitted(dev)

    def _hmi_pause(self):
        if not self.paused:
            self.hmi_paused = True
        self.pause()

    @contextlib.contextmanager
    def _still(self):
        """HMI buttons that resume or change a count: only while nobody (job or pendant) is moving the arm."""
        if not self.motion.acquire(blocking=False):
            raise StationError(9, "로봇이 움직이는 중")
        try:
            yield
        finally:
            self.motion.release()

    def _hmi_resume(self):
        """Only undoes an HMI pause or an error. The dashboard's MANUAL / STOP is released on the dashboard,
        and so is an HMI pause once someone has used the pendant (Dash._run clears hmi_paused)."""
        with self._still():
            if self.soft_stop.is_set() or (self.paused and not self.hmi_paused):
                raise StationError(9, "R3 화면이 수동 또는 STOP - 화면에서 자동으로 바꾸세요")
            self.hmi_paused = False
            self.resume()

    def pallet_placed(self):
        with self._still():
            self.state.d["pallets"] = 1
            self.state.save()
        print("  empty pallet placed by operator")

    def show(self, busy=False):
        """Numbers for the HMI (docs/hmi-plan.md HMI 4), written only when they change."""
        st = self.state
        n = {c: st.count(c) for c in (GOOD, FINAL_NG, RETRY_NG)}
        spare = lambda c: 0 if n[c] is None else capacity(BOXES[c]) - n[c]     # unknown count = no room (robot refuses)
        now = {"D157": 1 if busy else 2 if self.plc.bit(HS["ERROR"]) else 3 if self.paused else 0,
               "D160": n[GOOD] or 0, "D161": n[FINAL_NG] or 0, "D162": spare(GOOD), "D163": spare(FINAL_NG),
               "D165": n[RETRY_NG] or 0, "D166": st.d["pallets"] or 0}
        for dev, v in now.items():
            if self.shown.get(dev) != v:
                self.plc.set_word(dev, v)
                self.shown[dev] = v

    def _manual_grip(self, close):
        with self._still():
            self.robot.gripper(close)

    def _manual_close(self):
        self._manual_grip(True)

    def _manual_open(self):
        self._manual_grip(False)
        job = self.state.d["job"]
        if job and job["holding"]:
            print("  manual open: the held part is now the operator's - job cancelled")
            self.state.d["job"] = None
            self.state.save()

    def clear_box(self, code):
        with self._still():
            self.state.set_count(code, 0)
            self.state.save()
        print(f"  {BOXES[code]['name']} emptied by operator")


# ==============================================================================
# CHECKS / FAKE PLC
# ==============================================================================
def make_fake_plc(code):
    init = {RUN: 1, HS["START"]: 1, JOB_REG: code}

    def ladder(plc, dev, value):
        if dev in (HS["DONE"], HS["ERROR"]) and value == 1:
            plc.mem[HS["START"]] = 0
    return FakePLC(init, on_set=ladder)


IK_STEP_MM = 25.0
IK_MAX_STEP_DEG = 20.0


def ik_check(indy, start_pose, start_q, moves: List[Move], label):
    """Walks every straight line the way movel does: controller IK every IK_STEP_MM, each seeded with
    the previous joints. Read-only. Flags points outside the workspace and joint jumps (wrist flips)."""
    p0, q, worst, problems = list(start_pose), list(start_q), 0.0, []
    for m in moves:
        n = max(1, int(math.dist(p0[:3], m.pose[:3]) / IK_STEP_MM))
        for i in range(1, n + 1):
            p = normalize(kin.interp(p0, m.pose, i / n))   # shortest rotation, as movel does
            try:
                res = indy.inverse_kin(p, q)
                nq = [float(v) for v in res.get("jpos", [])]
            except Exception as e:  # noqa: BLE001
                nq, res = [], {"response": {"msg": type(e).__name__}}
            if len(nq) != 6:
                problems.append(f"{m.phase} at {fmt(p[:3])} out of reach ({res.get('response', {}).get('msg', '')})")
                return problems, worst
            jump = max(abs(a - b) for a, b in zip(nq, q))
            worst = max(worst, jump)
            if jump > IK_MAX_STEP_DEG:
                problems.append(f"{m.phase} at {fmt(p[:3])}: joints jump {jump:.0f} deg in {IK_STEP_MM:.0f} mm (wrist flip?)")
                return problems, worst
            q = nq
        p0 = list(m.pose)
    return problems, worst


def check_all(state: State, indy=None):
    """--check: plan every job for every slot from HOME, test keep-out (and IK with a robot).
    Nothing moves."""
    r3 = R3Gripper(FakePLC(), FakeR3Robot(HOME), state)
    saved = json.loads(json.dumps(state.d))
    ok = True
    cases = [(code, slot) for code in BOXES for slot in range(1, capacity(BOXES[code]) + 1)]
    cases += [(RETRY, slot) for slot in range(1, capacity(BOXES[RETRY_NG]) + 1)]
    for code, slot in cases:
        state.d = json.loads(json.dumps(saved))
        state.d["boxes"] = {b["key"]: 0 for b in BOXES.values()}
        state.d["pallets"] = 1
        if code == RETRY:
            state.d["boxes"]["retry_ng"] = slot          # take housing from this slot
        else:
            state.d["boxes"][BOXES[code]["key"]] = slot - 1
        tag = f"{code} {JOB_NAMES[code]:<14} slot {slot}"
        try:
            plan, home = r3.plan(code, HOME)
            moves = [m for _, _, segs in plan for _, mv in segs for m in mv] + home
            vias = sum(1 for m in moves if m.phase.endswith("_VIA"))
            pts = [HOME] + [m.pose for m in moves]
            closest = min(r3.fence.leg_min(a, b) for a, b in zip(pts, pts[1:]))
            via_gap = min((r3.fence.dist(m.pose) for m in moves if m.phase.endswith("_VIA")), default=None)
            base_r = min(r3.fence.base_r_min(a, b) for a, b in zip(pts, pts[1:]))
            extra = (f", closest to tester {closest:.0f} mm, to base axis {base_r:.0f} mm"
                     + (f", detour {via_gap:.0f} mm away" if via_gap is not None else ""))
            if indy is not None:
                problems, worst = ik_check(indy, HOME, TAUGHT_J["HOME"], moves, tag)
                if problems:
                    ok = False
                    print(f"  {tag}  IK PROBLEM: " + "; ".join(problems[:3]))
                    continue
                extra += f", IK ok (max joint step {worst:.0f} deg)"
            print(f"  {tag}  OK ({len(moves)} moves, {vias} detour{'s' if vias != 1 else ''}{extra})")
        except StationError as e:
            ok = False
            print(f"  {tag}  REFUSED (err {e.code}): {e}")
    state.d = saved
    return ok


def main():
    ap = argparse.ArgumentParser(description="R3 gripper sorter (101/102/103, 6P 111) + retry re-feed (201)")
    ap.add_argument("--robot", nargs="?", const=ROBOT_IP, help=f"Indy7 IP (default {ROBOT_IP})")
    ap.add_argument("--plc", default=PLC_IP)
    ap.add_argument("--port", type=int, default=PLC_PORT)
    ap.add_argument("--speed", type=float, default=0.3, help="speed scale (start 0.2 ~ 0.3)")
    ap.add_argument("--z-offset", type=float, default=0.0, help="air run: lift every taught target this many mm")
    ap.add_argument("--fake-robot", action="store_true")
    ap.add_argument("--fake-plc", action="store_true", help="no PLC, run one job (--code)")
    ap.add_argument("--code", type=int, default=GOOD, choices=sorted(JOB_NAMES), help="job for --fake-plc")
    ap.add_argument("--check", action="store_true",
                    help="plan all jobs/slots, check keep-out (+ controller IK with --robot), then exit. Nothing moves")
    ap.add_argument("--boxes-empty", action="store_true", help="operator emptied all boxes (6P GOOD too)")
    ap.add_argument("--box-empty", action="append", default=[], choices=sorted({b["key"] for b in BOXES.values()}))
    ap.add_argument("--pallets", type=int, choices=[0, 1], help="1 = a pallet is at the pallet spot")
    ap.add_argument("--state", type=Path, help="state file (default r3_gripper_state.json, fake runs use logs/fake/)")
    a = ap.parse_args()

    fake = a.fake_robot or a.fake_plc
    state = State(a.state or (HERE / "logs" / "fake" / STATE_FILE.name if fake else STATE_FILE))
    for code, box in BOXES.items():
        if a.boxes_empty or box["key"] in a.box_empty:
            state.d["boxes"][box["key"]] = 0
    if a.pallets is not None:
        state.d["pallets"] = a.pallets
    if not a.check:
        state.save()
    print(f"state: {state.path}  boxes {state.d['boxes']}  pallets {state.d['pallets']}  job {state.d['job']}")

    indy = None
    if a.robot and not a.fake_robot:
        from neuromeka import IndyDCP3
        indy = IndyDCP3(robot_ip=a.robot, index=0)
        refresh_from_robot(indy)                     # XYZ from the taught joints with the current TCP

    if a.check:
        raise SystemExit(0 if check_all(state, indy) else 1)

    plc = make_fake_plc(a.code) if a.fake_plc else PLC(a.plc, a.port)
    stop_check = (lambda: plc.bit(EMG)) if EMG else (lambda: False)
    if a.fake_robot:
        robot = FakeR3Robot(HOME)
    elif a.robot:
        robot = R3Robot(a.robot, stop_check=stop_check)
    else:
        ap.error("--robot [IP] or --fake-robot")

    R3Gripper(plc, robot, state, speed_scale=a.speed, z_offset=a.z_offset).run(
        max_cycles=1 if a.fake_plc else None)


if __name__ == "__main__":
    main()
