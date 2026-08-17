"""IdeaSpark Phase 2.3 dry run for PPRG; standard library only."""
from __future__ import annotations

import collections
import json
import math
import pathlib
import zipfile

ROOT = pathlib.Path("/home/yixiuhong/C3G")
RUN = ROOT / "ideaspark_run/c3g-generator-v2-opportunity-redesign"
CANDIDATE = json.loads((RUN / "phase2_generate/phase2_generate_output.json").read_text())
B2 = ROOT / "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1/B2_FROZEN_PARENT_INVENTORY.jsonl"
B2_ROWS = [json.loads(x) for x in B2.read_text().splitlines() if x.strip()]

pairs = [
    (("DEPTH_NEG", "YAW_NEG", "LATERAL_NEG"), ("YAW_NEG", "LATERAL_NEG", "DEPTH_NEG")),
    (("DEPTH_POS", "YAW_POS", "LATERAL_POS"), ("YAW_POS", "LATERAL_POS", "DEPTH_POS")),
    (("DEPTH_NEG", "YAW_POS", "LATERAL_NEG"), ("YAW_POS", "LATERAL_NEG", "DEPTH_NEG")),
    (("DEPTH_POS", "YAW_NEG", "LATERAL_POS"), ("YAW_NEG", "LATERAL_POS", "DEPTH_POS")),
]
print("PAIR_ISOLATION", [collections.Counter(a) == collections.Counter(d) for a, d in pairs],
      "unique_arms", len(set(x for pair in pairs for x in pair)))

# Actual eqcrg_v2 has yaw +/- pi/36 and every unspliced compilation uses one
# fixed rotation at all six phases. Therefore its adjacent rotation envelope is 0.
yaw = {"YAW_NEG": -math.pi/36, "YAW_POS": math.pi/36,
       "DEPTH_NEG": 0.0, "DEPTH_POS": 0.0,
       "LATERAL_NEG": 0.0, "LATERAL_POS": 0.0}
unspliced_rotation_envelope = 0.0
word_rows = []
for pair_id, pair in enumerate(pairs, 1):
    for side, word in zip(("a", "d"), pair):
        jumps = [abs(yaw[word[i+1]] - yaw[word[i]]) for i in range(2)]
        word_rows.append((f"{side}{pair_id}", word, jumps,
                          max(jumps) <= unspliced_rotation_envelope))
print("ROTATION_ENVELOPE_RAD", unspliced_rotation_envelope)
for arm, word, jumps, passed in word_rows:
    print("CONTINUITY", arm, word, "jumps_deg",
          [round(math.degrees(x), 6) for x in jumps], "pass", passed)
print("CONTINUITY_PASS_WORDS", sum(row[3] for row in word_rows), "/8",
      "PASS_CELLS", sum(row[3] for row in word_rows)*6, "/48")

planned = [
    ("LIBERO_GOAL", 0, 31001, 24), ("LIBERO_GOAL", 0, 31002, 24),
    ("LIBERO_GOAL", 1, 31101, 24), ("LIBERO_GOAL", 1, 31102, 24),
    ("LIBERO_GOAL", 2, 31201, 24), ("LIBERO_GOAL", 2, 31202, 24),
]
b2_tuples = {(r["suite"], int(r["suite_task_index"]), int(r["environment_seed"])) for r in B2_ROWS}
authorized_suites = set(json.loads((ROOT / "LIBERO_PRO_BENCHMARK_IDENTITY.json").read_text())["authorized_primary_suites"])
print("PARENT_PLAN", "rows", len(planned), "authorized_suite_rows",
      sum(p[0] in authorized_suites for p in planned), "materialized_files", 0,
      "restore_hashes", 0, "tuple_intersection_B2",
      sum((p[0], p[1], p[2]) in b2_tuples for p in planned))
print("B2_AUTHORIZED_SUITES", sorted(authorized_suites), "B2_PARENT_HASHES", len(B2_ROWS))

eq = (ROOT / "c3g/candidates/eqcrg_v2.py").read_text()
controller = (ROOT / "c3g/experiments/f4_task5_generator.py").read_text()
repo_python = "\n".join(p.read_text(errors="ignore") for p in
                         [ROOT / "c3g/candidates/eqcrg_v2.py",
                          ROOT / "c3g/candidates/safety.py"])
print("STATIC_GATE_PRODUCERS", "compile_recovery", "def compile_recovery" in eq,
      "controller_clips", "np.clip(action, -1.0, 1.0)" in controller,
      "ik_callable", "def inverse_kin" in repo_python or "def ik_" in repo_python,
      "swept_collision_callable", "def swept" in repo_python)

example_branch = ROOT / "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1/recovery_v2/formal_144/branches/B2P-0-0/arm-0/repeat-0/trajectory.npz"
with zipfile.ZipFile(example_branch) as archive:
    members = sorted(archive.namelist())
print("EXISTING_TRACE_MEMBERS", members,
      "has_object_pose", any("object" in x for x in members),
      "has_eef_pose", any("eef" in x for x in members),
      "has_contact_pairs", any("pair" in x for x in members))

def q(x, width):
    return round(x / width)

trace_a = ((q(0.1009, .002), q(math.radians(1.1), math.radians(2)), q(.0014, .001), -1, (("finger", "bowl"),)),)
trace_b = ((q(0.1011, .002), q(math.radians(0.9), math.radians(2)), q(.0011, .001), -1, (("finger", "bowl"),)),)
print("Q_EXAMPLE", trace_a, trace_b, "equal", trace_a == trace_b,
      "position_unit", "m", "orientation_unit", "rad", "action_unit", "normalized_OSC")
repeat_outcomes = [True, True, False]
print("REPEAT_AMBIGUITY", repeat_outcomes, "any", any(repeat_outcomes),
      "majority", sum(repeat_outcomes) >= 2, "unanimous_available",
      len(set(repeat_outcomes)) == 1, "candidate_rule", "UNDEFINED")

print("BRANCH_LEDGER", "parents", 6, "visible_arms", 8, "repeats", 3,
      "formal", 6*8*3, "hidden", 0,
      "continuity_implied_formal_execution", 0)
print("CLAIM_SCOPE", "pilot_feasibility_only", True, "deployment_claim", False)

# Independent naive comparison: a constant contact-operator word changes the
# multiset, whereas the proposed pair preserves it exactly.
naive_a = pairs[0][0]
naive_b = (naive_a[2],)*3
full_b = pairs[0][1]
print("NAIVE_COMPARISON", "naive_counter_equal",
      collections.Counter(naive_a) == collections.Counter(naive_b),
      "full_counter_equal", collections.Counter(naive_a) == collections.Counter(full_b),
      "naive_changed_operator_counts", sum((collections.Counter(naive_a)-collections.Counter(naive_b)).values()))
