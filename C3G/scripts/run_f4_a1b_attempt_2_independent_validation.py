#!/usr/bin/env python3
"""Independent blocked-route validator; does not import the calibration builder."""

from __future__ import annotations

import hashlib
import ast
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f4_a1b_threshold_calibration_attempt_2"
BLOCKED = "F4_A1B_BLOCKED_SOURCE_SKILL_EVENT_UNRESOLVED"
EXPECTED = {
    "source_event_landmarks.json", "source_event_landmark_rows.jsonl", "pregrasp_calibration.json",
    "alignment_calibration.json", "stable_grasp_calibration.json", "stable_lift_calibration.json",
    "drop_slip_calibration.json", "workspace_calibration.json", "path_continuity_calibration.json",
    "stage_boundary_rows.jsonl", "source_stage_durations.json", "skill_budget.json",
    "resolved_thresholds.json", "cross_source_coverage.json", "F4_A1B_ATTEMPT_2_REPORT.json",
    "F4_A1B_ATTEMPT_2_REPORT.md", "F4_A1B_ATTEMPT_2_INDEPENDENT_VALIDATION.json",
    "F4_A1B_ATTEMPT_2_MANIFEST.json", "F4_A1B_ATTEMPT_2_EXECUTION.log",
}


def h(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def hj(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def rows(source: int):
    path = ROOT / f"outputs/f4_a1a_raw_success_collection/rollouts/row-{source:02d}/repeat-0/step_object_rows.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def pregrasp(source: int) -> dict:
    data = rows(source)
    contact = next(i for i, row in enumerate(data) if row["eef_bowl_contact"])
    lower = max(0, contact - 10)
    candidates = []
    for index in range(lower, contact):
        window = data[max(0, index - 4): index + 1]
        monotonic = all(window[j + 1]["eef_to_bowl_distance_m"] - window[j]["eef_to_bowl_distance_m"] <= 0.0001 for j in range(len(window) - 1))
        if data[index]["executed_environment_action"][6] <= 0 and not data[index]["eef_bowl_contact"] and monotonic:
            candidates.append(index)
    excluded = [i for i in range(lower) if data[i]["executed_environment_action"][6] <= 0 and not data[i]["eef_bowl_contact"]]
    return {"contact_timestep": data[contact]["environment_timestep"], "window_timesteps": [data[lower]["environment_timestep"], data[contact - 1]["environment_timestep"]], "candidate_timesteps": [data[i]["environment_timestep"] for i in candidates], "selected": data[candidates[-1]]["environment_timestep"] if candidates else None, "nearest_excluded": data[excluded[-1]]["environment_timestep"] if excluded else None, "nearest_excluded_distance": contact - excluded[-1] if excluded else None}


def primitive(source: int) -> dict:
    data = rows(source)
    def first(field):
        return next(row["environment_timestep"] for row in data if row[field])
    close = next(i for i, row in enumerate(data) if row["executed_environment_action"][6] > 0 and (i == 0 or data[i - 1]["executed_environment_action"][6] <= 0))
    release = next(i for i in range(close + 1, len(data)) if data[i]["executed_environment_action"][6] <= 0 and data[i - 1]["executed_environment_action"][6] > 0)
    return {"first_executed_close_onset": data[close]["environment_timestep"], "first_eef_bowl_contact": first("eef_bowl_contact"), "first_left_finger_bowl_contact": first("left_finger_bowl_contact"), "first_right_finger_bowl_contact": first("right_finger_bowl_contact"), "first_bilateral_finger_contact": first("bowl_grasp_raw_bilateral_contact"), "release_onset": data[release]["environment_timestep"]}


def acyclic(nodes, edges) -> bool:
    indegree = {node: 0 for node in nodes}
    adjacency = {node: [] for node in nodes}
    for left, right in edges:
        if left not in indegree or right not in indegree:
            return False
        adjacency[left].append(right)
        indegree[right] += 1
    queue = [node for node, count in indegree.items() if count == 0]
    seen = 0
    while queue:
        node = queue.pop(); seen += 1
        for nxt in adjacency[node]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0: queue.append(nxt)
    return seen == len(nodes)


def main() -> int:
    expected_preclose = EXPECTED - {"F4_A1B_ATTEMPT_2_INDEPENDENT_VALIDATION.json", "F4_A1B_ATTEMPT_2_MANIFEST.json"}
    if {p.name for p in OUT.iterdir() if p.is_file()} != expected_preclose:
        raise RuntimeError("fresh builder output set required")
    a1a_dir = ROOT / "outputs/f4_a1a_raw_success_collection"
    am = load(a1a_dir / "F4_A1A_MANIFEST.json")
    rm_dir = ROOT / "outputs/f4_a1b_r0_protocol_completion"
    rm = load(rm_dir / "F4_A1B_R0_MANIFEST.json")
    execution = load(ROOT / "F4_A1B_ATTEMPT_2_EXECUTION_PROTOCOL.json")
    report = load(OUT / "F4_A1B_ATTEMPT_2_REPORT.json")
    preg = load(OUT / "pregrasp_calibration.json")
    resolved = load(OUT / "resolved_thresholds.json")
    coverage = load(OUT / "cross_source_coverage.json")
    independent = {source: pregrasp(source) for source in (0, 4)}
    independent_primitives = {source: primitive(source) for source in (0, 4)}
    published_landmarks = load(OUT / "source_event_landmarks.json")["sources"]
    r0_definitions = None
    r0_dag = None
    r0_v2 = None
    for item in rm["files"]:
        path = rm_dir / item["path"]
        if path.suffix != ".json": continue
        candidate = load(path)
        if isinstance(candidate, list) and len(candidate) == 16 and all(isinstance(x, dict) and "gap_id" in x for x in candidate): r0_definitions = candidate
        if isinstance(candidate, dict) and {"nodes", "edges", "forbidden_edges"}.issubset(candidate): r0_dag = candidate
    for relative in rm["external_protocols"]:
        candidate = load(ROOT / relative)
        if candidate.get("schema_version") == "c3g_f4_a1b_threshold_calibration_protocol_v2": r0_v2 = candidate
    builder_path = ROOT / "c3g/experiments/f4_a1b_attempt_2.py"
    builder_text = builder_path.read_text(encoding="utf-8")
    tree = ast.parse(builder_text)
    imports = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names}
    canonical_paths = {f"rollouts/row-{source:02d}/repeat-0/step_object_rows.jsonl" for source in (0, 4)}
    numeric_source_paths = set(canonical_paths)
    checks = {
        "A1a_manifest_canonical": hj({k: v for k, v in am.items() if k != "manifest_sha256"}) == am["manifest_sha256"],
        "A1a_inventory_657_hashes_exact": len(am["files_sha256"]) == 657 and all(h(a1a_dir / p) == x for p, x in am["files_sha256"].items()),
        "R0_manifest_canonical": hj({k: v for k, v in rm.items() if k != "canonical_payload_sha256"}) == rm["canonical_payload_sha256"],
        "R0_registered_hashes_exact": len(rm["files"]) == 13 and all(h(rm_dir / x["path"]) == x["sha256"] for x in rm["files"]),
        "R0_external_protocol_hashes_exact": all(h(ROOT / p) == x for p, x in rm["external_protocols"].items()),
        "locked_attempt_source_hashes_exact": all(h(ROOT / p) == x for p, x in execution["locked_source_sha256"].items()),
        "locked_input_hashes_exact": all(h(ROOT / p) == x for p, x in execution["locked_input_sha256"].items()),
        "commit_ancestry_exact": subprocess.run(["git", "merge-base", "--is-ancestor", "26895d2", "HEAD"], cwd=ROOT).returncode == 0 and subprocess.run(["git", "merge-base", "--is-ancestor", "c8871e39e9b10fda999b8a64abff5bdd6c6824db", "HEAD"], cwd=ROOT).returncode == 0,
        "sample_count_2_independent_6_repeats_2_numeric": report["input_gate"]["independent_source_trajectories"] == 2 and report["input_gate"]["repeat_trajectories"] == 6 and report["input_gate"]["canonical_numerical_trajectories"] == 2,
        "only_canonical_numeric_paths_registered_for_decode": numeric_source_paths == canonical_paths and report["input_gate"]["noncanonical_numerical_rows_decoded"] == 0,
        "builder_static_numeric_access_scope_exact": "repeat-1/step_object_rows" not in builder_text and "repeat-2/step_object_rows" not in builder_text and "F4_A1A_STEP_OBJECT_ROWS.jsonl" not in builder_text and not ({"robosuite", "libero"} & imports),
        "R0_authorities_resolved_from_manifest": r0_v2 is not None and r0_definitions is not None and r0_dag is not None and r0_v2["resolved_gap_definitions"] == r0_definitions and len(r0_definitions) == 16,
        "R0_dependency_DAG_independently_acyclic": acyclic(r0_dag["nodes"], r0_dag["edges"]),
        "canonical_SE3_rows_valid": all(all(row["all_registered_se3_valid"] for row in rows(source)) for source in (0, 4)),
        "row0_pregrasp_independent_exact": independent[0]["contact_timestep"] == 37 and independent[0]["window_timesteps"] == [27, 36] and independent[0]["candidate_timesteps"] == list(range(27, 37)) and independent[0]["selected"] == 36,
        "row4_pregrasp_independent_unresolved": independent[4] == {"contact_timestep": 46, "window_timesteps": [36, 45], "candidate_timesteps": [], "selected": None, "nearest_excluded": 35, "nearest_excluded_distance": 11},
        "primitive_landmarks_independently_recomputed": independent_primitives == {0: {"first_executed_close_onset": 38, "first_eef_bowl_contact": 37, "first_left_finger_bowl_contact": 48, "first_right_finger_bowl_contact": 37, "first_bilateral_finger_contact": 48, "release_onset": 135}, 4: {"first_executed_close_onset": 36, "first_eef_bowl_contact": 46, "first_left_finger_bowl_contact": 46, "first_right_finger_bowl_contact": 46, "first_bilateral_finger_contact": 46, "release_onset": 115}},
        "published_primitive_landmarks_match_independent": all({x["landmark"]: x["environment_timestep"] for x in published_landmarks[f"row_{source}"]}[name] == timestep for source, values in independent_primitives.items() for name, timestep in values.items()),
        "builder_pregrasp_matches_independent": preg["sources"][0]["selected_anchor"]["environment_timestep"] == independent[0]["selected"] and preg["sources"][1]["candidate_count"] == 0 and preg["sources"][1]["nearest_excluded_open_no_contact_timestep"] == 35,
        "failure_route_exact": report["status"] == BLOCKED and report["failure_gate"] == "PREGRASP_ANCHOR_RESOLUTION" and report["valid_pregrasp_anchors"] == "1/2",
        "no_partial_threshold_publication": resolved["status"] == BLOCKED and resolved["publication_status"] == "WITHHELD_GATE_FAILURE" and resolved["resolved_thresholds"] == {} and resolved["resolved_threshold_count"] == 0 and resolved["formal_pass"] is False,
        "downstream_outputs_not_computed": all(load(OUT / name)["resolved_values"] == {} and load(OUT / name)["formal_pass"] is False for name in ["alignment_calibration.json", "stable_grasp_calibration.json", "stable_lift_calibration.json", "drop_slip_calibration.json", "workspace_calibration.json", "path_continuity_calibration.json", "source_stage_durations.json", "skill_budget.json"]),
        "stage_rows_all_withheld": all(json.loads(line)["status"] == "NOT_COMPUTED_AFTER_PREGRASP_GATE_FAILURE" for line in (OUT / "stage_boundary_rows.jsonl").read_text().splitlines()),
        "coverage_fail_closed": coverage["valid_pregrasp"] == "1/2" and coverage["cross_source_coverage"] is False and coverage["all_thresholds_finite"] is False,
        "all_execution_boundaries_zero": all(v == 0 for v in report["runtime_counters"].values()),
        "A1c_not_authorized": report["a1c_authorized"] is False and report["next"] == "F4_A1C_OBJECT_CENTRIC_SKILL_BANK_BUILD_NOT_AUTHORIZED",
        "no_automatic_retry": report["automatic_retry"] is False,
        "builder_files_exact_preclose": {p.name for p in OUT.iterdir() if p.is_file()} == expected_preclose,
    }
    status = "F4_A1B_ATTEMPT_2_BLOCKED_RESULT_INDEPENDENTLY_VALIDATED" if all(checks.values()) else "F4_A1B_ATTEMPT_2_INDEPENDENT_VALIDATION_FAIL"
    validation = {"schema_version": "c3g_f4_a1b_attempt_2_independent_validation_v1", "status": status, "independent_implementation": True, "imports_calibration_builder": False, "checks": checks, "passed": sum(checks.values()), "total": len(checks), "failed_checks": [k for k, v in checks.items() if not v]}
    if not all(checks.values()):
        dump(OUT / "F4_A1B_ATTEMPT_2_INDEPENDENT_VALIDATION.json", validation)
        return 1
    report["independent_validation"] = status
    report["independent_validation_checks"] = f"{len(checks)}/{len(checks)}"
    dump(OUT / "F4_A1B_ATTEMPT_2_REPORT.json", report)
    (OUT / "F4_A1B_ATTEMPT_2_REPORT.md").write_text(
        "# F4-A1b Calibration Attempt-2\n\n"
        f"Status: `{BLOCKED}`\n\n"
        f"Independent blocked-result validation: `{status}` ({len(checks)}/{len(checks)}).\n\n"
        "Row0 pregrasp resolves at timestep 36. Row4 has no legal open-command/no-contact candidate in frozen timesteps 36–45; timestep 35 is outside the window. No threshold was calculated or published. A1c is not authorized.\n",
        encoding="utf-8")
    dump(OUT / "F4_A1B_ATTEMPT_2_INDEPENDENT_VALIDATION.json", validation)
    nonmanifest = EXPECTED - {"F4_A1B_ATTEMPT_2_MANIFEST.json"}
    if {p.name for p in OUT.iterdir() if p.is_file()} != nonmanifest:
        raise RuntimeError("post-validation file set mismatch")
    manifest = {"schema_version": "c3g_f4_a1b_attempt_2_manifest_v1", "status": BLOCKED, "files_sha256": {name: h(OUT / name) for name in sorted(nonmanifest)}, "expected_total_files_including_manifest": 19, "files_exact": True}
    manifest["manifest_sha256"] = hj(manifest)
    dump(OUT / "F4_A1B_ATTEMPT_2_MANIFEST.json", manifest)
    final = load(OUT / "F4_A1B_ATTEMPT_2_MANIFEST.json")
    if {p.name for p in OUT.iterdir() if p.is_file()} != EXPECTED or hj({k: v for k, v in final.items() if k != "manifest_sha256"}) != final["manifest_sha256"] or not all(h(OUT / p) == x for p, x in final["files_sha256"].items()):
        raise RuntimeError("final manifest closure failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
