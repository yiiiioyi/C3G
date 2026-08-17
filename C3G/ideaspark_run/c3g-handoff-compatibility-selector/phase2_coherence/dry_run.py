"""IdeaSpark Phase 2.3 executable trace; Python standard library only."""
from __future__ import annotations

import ast
import base64
import collections
import hashlib
import itertools
import json
import math
import pathlib
import struct
import zipfile


ROOT = pathlib.Path("/home/__compress_data/yixiuhong/C3G")
BASE = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
INV = BASE / "p1_s3_s6_execution_v1/P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
P0 = BASE / "p1_s3_s6_execution_v1/s3_parent_materialization/parents/P1S3P-000/attempt-00-primary"


def npy_member(path: pathlib.Path, member: str):
    with zipfile.ZipFile(path) as archive:
        raw = archive.read(member + ".npy")
    if raw[:6] != b"\x93NUMPY":
        raise ValueError("bad npy")
    major = raw[6]
    if major == 1:
        header_len = int.from_bytes(raw[8:10], "little")
        start = 10
    else:
        header_len = int.from_bytes(raw[8:12], "little")
        start = 12
    header = ast.literal_eval(raw[start:start + header_len].decode("latin1").strip())
    return header["descr"], tuple(header["shape"]), raw[start + header_len:]


def stable_observation_from_closure(path: pathlib.Path):
    encoded = {}
    with zipfile.ZipFile(path) as archive:
        members = sorted(n[:-4] for n in archive.namelist()
                         if n.startswith("observable/") and n.endswith("/_current_observed_value.npy"))
    for member in members:
        dtype, shape, data = npy_member(path, member)
        key = member.split("/")[1]
        encoded[key] = {
            "dtype": dtype,
            "shape": list(shape),
            "bytes_base64": base64.b64encode(data).decode("ascii"),
        }
    payload = json.dumps(encoded, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(payload).hexdigest(), len(encoded)


def numeric_member(path: pathlib.Path, member: str):
    dtype, shape, data = npy_member(path, member)
    formats = {"<f8": "<d", "<f4": "<f", "<i8": "<q", "<i4": "<i"}
    if dtype not in formats:
        raise ValueError("unsupported numeric dtype: " + dtype)
    width = struct.calcsize(formats[dtype])
    return [struct.unpack(formats[dtype], data[i:i + width])[0]
            for i in range(0, len(data), width)], shape


rows = [json.loads(line) for line in INV.read_text().splitlines() if line.strip()]
cells = collections.Counter(row["cohort_cell"] for row in rows)
families = collections.Counter(row["perturbation_type"] for row in rows)
severities = collections.Counter(row["severity"] for row in rows)
signs = collections.Counter(row["direction_sign"] for row in rows)
goal_hashes = collections.Counter()
observation_matches = 0
observable_counts = collections.Counter()
for row in rows:
    closure = ROOT / row["parent_closure_file"]
    observed_hash, key_count = stable_observation_from_closure(closure)
    observation_matches += observed_hash == row["parent_observation_sha256"]
    observable_counts[key_count] += 1
    _, _, goal_bytes = npy_member(closure, "task/goal_identity")
    goal_hashes[hashlib.sha256(goal_bytes).hexdigest()] += 1
print("COHORT", len(rows), "families", dict(families), "severities", dict(severities),
      "signs", dict(signs), "cells", len(cells), "cell_sizes", sorted(set(cells.values())),
      "goal_hash_counts", sorted(goal_hashes.values()))
print("CLOSURE_OBSERVATION_HASH_MATCH", observation_matches, "/", len(rows),
      "observable_key_counts", dict(observable_counts))
first_closure = ROOT / rows[0]["parent_closure_file"]
first_rebuilt_hash, _ = stable_observation_from_closure(first_closure)
print("CLOSURE_PROVIDER_BYTES", "rebuilt_hash", first_rebuilt_hash,
      "authority_hash", rows[0]["parent_observation_sha256"],
      "exact", first_rebuilt_hash == rows[0]["parent_observation_sha256"])


def mm(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(len(b)))
             for j in range(len(b[0]))] for i in range(len(a))]


def quat_matrix(q, order):
    if order == "xyzw":
        x, y, z, w = q
    else:
        w, x, y, z = q
    n = math.sqrt(w*w + x*x + y*y + z*z)
    w, x, y, z = w/n, x/n, y/n, z/n
    return [[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
            [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
            [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]]


def transform(pos, quat, order):
    r = quat_matrix(quat, order)
    return [r[0] + [pos[0]], r[1] + [pos[1]], r[2] + [pos[2]], [0., 0., 0., 1.]]


def transpose3(r):
    return [[r[j][i] for j in range(3)] for i in range(3)]


def rotvec(r):
    cosine = max(-1., min(1., (r[0][0] + r[1][1] + r[2][2] - 1.) / 2.))
    angle = math.acos(cosine)
    if angle < 1e-10:
        return [0., 0., 0.]
    scale = angle / (2. * math.sin(angle))
    return [scale*(r[2][1]-r[1][2]), scale*(r[0][2]-r[2][0]), scale*(r[1][0]-r[0][1])]


def bounded(v, cap):
    n = math.sqrt(sum(x*x for x in v))
    return v if n <= cap or n == 0 else [x*cap/n for x in v]


def yaw(angle):
    c, s = math.cos(angle), math.sin(angle)
    return [[c, -s, 0., 0.], [s, c, 0., 0.], [0., 0., 1., 0.], [0., 0., 0., 1.]]


summary = json.loads((P0 / "attempt_summary.json").read_text())
eef_pos, _ = numeric_member(first_closure, "observable/robot0_eef_pos/_current_observed_value")
eef_quat, _ = numeric_member(first_closure, "observable/robot0_eef_quat/_current_observed_value")
bowl_pos, _ = numeric_member(first_closure, "observable/akita_black_bowl_1_pos/_current_observed_value")
bowl_quat, _ = numeric_member(first_closure, "observable/akita_black_bowl_1_quat/_current_observed_value")
world_eef = transform(eef_pos, eef_quat, "xyzw")
world_bowl = transform(bowl_pos, bowl_quat, "xyzw")
protocol = json.loads((ROOT / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json").read_text())
controller = protocol["closed_loop_controller"]


def first_direction(candidate_index):
    descriptor = next(x for x in protocol["candidate_matrix"] if x["index"] == candidate_index)
    graph_path = ROOT / "outputs/f4_a1c_sparse_object_centric_skill_bank" / (descriptor["source_template"].replace("source_template", "source_graph") + ".json")
    graph = json.loads(graph_path.read_text())
    target = next(x["target_T_bowl_eef"] for x in graph["geometry_nodes"] if x["kind"] == "pregrasp")
    angle = float(descriptor["variant"].get("wrist_yaw_rad", 0.))
    if angle:
        target = mm(target, yaw(angle))
    world_target = mm(world_bowl, target)
    translation = bounded([world_target[i][3] - world_eef[i][3] for i in range(3)],
                          float(controller["maximum_translation_step_m"]))
    r_target = [row[:3] for row in world_target[:3]]
    r_current = [row[:3] for row in world_eef[:3]]
    rotation = bounded(rotvec(mm(r_target, transpose3(r_current))),
                       float(controller["maximum_rotation_step_rad"]))
    action = [x/float(controller["translation_environment_scale_m"]) for x in translation]
    action += [x/float(controller["rotation_environment_scale_rad"]) for x in rotation]
    action += [-1.]
    return [max(-1., min(1., x)) for x in action]


d1, d6 = first_direction(1), first_direction(6)
print("DIRECTIONS_R7", len(d1), [round(x, 8) for x in d1], len(d6), [round(x, 8) for x in d6],
      "l2_delta", round(math.sqrt(sum((x-y)**2 for x, y in zip(d1, d6))), 8),
      "source", "closure_observable_pose+frozen_descriptor+graph+controller_constants")


# Convex-hull/simplex projection and ordinary NNLS differ even in one dimension.
actions = [1., 2.]
direction = 0.5
hull_distance = min(abs(direction - 1.), abs(direction - 2.))
nnls_weight = max(0., direction/actions[0])
cone_distance = abs(nnls_weight*actions[0] - direction)
eps = 1e-8
print("HULL_VS_NNLS", "d", direction, "hull_distance", hull_distance,
      "nnls_weight", nnls_weight, "nnls_sum", nnls_weight,
      "cone_distance", cone_distance,
      "kappa_hull", 1-hull_distance/(abs(direction)+eps),
      "kappa_cone", 1-cone_distance/(abs(direction)+eps))


def kappa(interval, d):
    lo, hi = min(interval), max(interval)
    distance = lo-d if d < lo else d-hi if d > hi else 0.
    return 1. - distance/(abs(d)+1e-8)


cones = [(0., 1.), (0., 1.), (0., 1.)]
matched_d1 = [2., .5, .5]
matched_d6 = [.8, 2., .5]
labels = ["R", "H", "N"]


def utility(ds1, ds6):
    decisions = [kappa(cones[i], ds6[i]) > kappa(cones[i], ds1[i]) for i in range(3)]
    r = sum(decisions[i] and labels[i] == "R" for i in range(3))
    h = sum(decisions[i] and labels[i] == "H" for i in range(3))
    return decisions, r-3*h


matched_decisions, matched_t = utility(matched_d1, matched_d6)
null = collections.Counter()
for p1 in itertools.permutations(matched_d1):
    for p6 in itertools.permutations(matched_d6):
        null[utility(p1, p6)[1]] += 1
print("SMALL_EXACT_NULL", "states", sum(null.values()), "distribution", dict(sorted(null.items())),
      "matched", matched_decisions, matched_t)
print("NAIVE_ID_ONLY", "decisions", [True, True, True], "T", 1-3)


keyed = {"C1": .2, "C6": .8}
orders = [("C1", "C6"), ("C6", "C1")]
keyed_results = [keyed["C6"] - keyed["C1"] for _ in orders]
print("SLOT_INVARIANCE", keyed_results, "decisions", [x > 0 for x in keyed_results])


f18 = math.factorial(18)
print("PERMUTATION_STATES", "18!", f18, "one_18_stratum_pair", f18**2,
      "three_18_strata", f18**6, "eighteen_3_parent_cells", 6**36,
      "one_54_stratum_pair_digits", len(str(math.factorial(54)**2)))
print("EXISTING54_ANALYSIS_ROLE", "development_only", "outcomes_researcher_known", True,
      "prospective_or_confirmatory", False)
