#!/usr/bin/env python3
"""Independent artifact validator for the task5 Generator Go/No-Go run.

This validator intentionally does not import the formal runner.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs/f4_task5_generator_go_no_go"
PARENTS = (1, 2, 3, 5)
STABLE_FIELDS = (
    "initial_closure_hash", "initial_observation_tree_hash", "initial_observation_bytes_hash",
    "candidate_descriptor_fingerprint", "terminal_success", "termination_reason",
    "environment_step_count", "provider_request_count", "action_sequence_hash",
    "final_closure_hash", "final_observation_hash", "maximum_reached_stage",
    "failure_type", "skill_completed", "skill_abort_reason",
)


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()


def json_hash(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def action_hash(actions: list[list[float]]) -> str:
    value = np.ascontiguousarray(np.asarray(actions, dtype=np.float64).reshape((-1, 7)))
    digest = hashlib.sha256()
    digest.update(str(value.shape).encode("ascii"))
    digest.update(value.tobytes())
    return digest.hexdigest()


def float32_execution_tolerance(environment_scale: float) -> float:
    return float(np.finfo(np.float32).eps * environment_scale * np.sqrt(3.0) + 1e-12)


def exact_manifest(directory: Path, name: str, expected_files: set[str] | None = None) -> bool:
    manifest = load(directory / name)
    claimed = dict(manifest)
    digest = claimed.pop("manifest_sha256")
    files = claimed["files_sha256"]
    if json_hash(claimed) != digest:
        return False
    if expected_files is not None and set(files) != expected_files:
        return False
    actual = {
        str(path.relative_to(directory)): file_hash(path)
        for path in sorted(directory.rglob("*"))
        if path.is_file() and path.name != name
    }
    return actual == files


def manifest_claims_exact(directory: Path, name: str) -> tuple[bool, set[str]]:
    """Verify every existing claim while returning unclaimed recovery artifacts."""
    manifest = load(directory / name)
    claimed = dict(manifest)
    digest = claimed.pop("manifest_sha256")
    files = claimed["files_sha256"]
    valid = json_hash(claimed) == digest and all(
        (directory / path).is_file() and file_hash(directory / path) == expected
        for path, expected in files.items()
    )
    actual = {
        str(path.relative_to(directory))
        for path in directory.rglob("*")
        if path.is_file() and path.name != name
    }
    return valid, actual - set(files)


def candidate_descriptors(scientific: dict[str, Any]) -> list[dict[str, Any]]:
    result = []
    for item in scientific["candidate_matrix"]:
        descriptor = {
            "candidate_index": int(item["index"]), "family": item["family"],
            "source_template": item["source_template"], "mode": item["mode"],
            "variant": item["variant"],
        }
        descriptor["fingerprint"] = json_hash(descriptor)
        result.append(descriptor)
    return result


def validate() -> dict[str, Any]:
    execution = load(ROOT / "F4_TASK5_GENERATOR_EXECUTION_PROTOCOL.json")
    recovery = load(ROOT / "F4_TASK5_GENERATOR_VALIDATION_RECOVERY_PROTOCOL.json")
    scientific_path = ROOT / execution["scientific_protocol_path"]
    scientific = load(scientific_path)
    descriptors = candidate_descriptors(scientific)
    checks: dict[str, bool] = {}
    checks["execution_protocol_locked_inputs"] = all(
        (ROOT / path).is_file() and file_hash(ROOT / path) == digest
        for path, digest in execution["locked_input_sha256"].items()
    )
    checks["formal_runner_sources_exact"] = all(
        (ROOT / path).is_file() and file_hash(ROOT / path) == digest
        for path, digest in execution["locked_source_sha256"].items()
        if path != "scripts/validate_f4_task5_generator.py"
    )
    checks["attempt1_validator_source_registered"] = (
        execution["locked_source_sha256"]["scripts/validate_f4_task5_generator.py"]
        == recovery["attempt_1_validator_sha256"]
    )
    checks["validation_recovery_source_exact"] = (
        file_hash(ROOT / recovery["validator_path"]) == recovery["attempt_2_validator_sha256"]
    )
    checks["validation_recovery_test_exact"] = (
        file_hash(ROOT / recovery["recovery_test_path"]) == recovery["recovery_test_sha256"]
    )
    checks["pre_recovery_manifest_registered"] = (
        file_hash(OUTPUT / "F4_TASK5_MANIFEST.json") == recovery["pre_recovery_manifest_sha256"]
    )
    checks["scientific_protocol_exact"] = file_hash(scientific_path) == execution["scientific_protocol_sha256"]
    checks["source_lock_ancestor"] = subprocess.run(
        ["git", "merge-base", "--is-ancestor", execution["source_lock_commit"], "HEAD"],
        cwd=ROOT,
    ).returncode == 0
    checks["validation_recovery_lock_ancestor"] = subprocess.run(
        ["git", "merge-base", "--is-ancestor", recovery["validator_source_lock_commit"], "HEAD"],
        cwd=ROOT,
    ).returncode == 0
    checks["candidate_matrix_exact"] = (
        [row["candidate_index"] for row in descriptors] == list(range(8))
        and descriptors[0]["family"] == "base"
        and len({row["fingerprint"] for row in descriptors}) == 8
        and load(OUTPUT / "candidate_matrix.json") == {
            "descriptors": descriptors, "frozen_before_outcomes": True, "outcome_guided_tuning": False
        }
    )
    expected_coordinates = [(p, c, r) for p in PARENTS for c in range(8) for r in range(3)]
    branch_rows = rows(OUTPUT / "F4_TASK5_BRANCH_ROWS.jsonl")
    actual_coordinates = [(int(x["parent_row"]), int(x["candidate_index"]), int(x["repeat_index"])) for x in branch_rows]
    checks["exact_96_coordinate_order"] = actual_coordinates == expected_coordinates and len(set(actual_coordinates)) == 96

    branch_files_ok = True
    branch_content_ok = True
    controller_bounds_ok = True
    privileged_scope_ok = True
    canonical_parent_restore_ok = True
    for summary in branch_rows:
        parent, candidate, repeat = (int(summary["parent_row"]), int(summary["candidate_index"]), int(summary["repeat_index"]))
        branch = OUTPUT / "branches" / f"row-{parent:02d}" / f"candidate-{candidate:02d}" / f"repeat-{repeat}"
        branch_files_ok &= branch.is_dir() and exact_manifest(
            branch, "branch_manifest.json",
            {"branch_summary.json", "provider_rows.jsonl", "stage_rows.json", "step_rows.jsonl"},
        )
        stored = load(branch / "branch_summary.json")
        step_rows = rows(branch / "step_rows.jsonl")
        provider_rows = rows(branch / "provider_rows.jsonl")
        descriptor = descriptors[candidate]
        branch_content_ok &= bool(
            stored == summary
            and summary["candidate_descriptor"] == descriptor
            and summary["candidate_descriptor_fingerprint"] == descriptor["fingerprint"]
            and summary["candidate_effective"] is True
            and summary["base_retained"] == (candidate == 0)
            and int(summary["environment_step_count"]) == len(step_rows)
            and int(summary["provider_request_count"]) == len(provider_rows)
            and int(summary["final_environment_timestep"]) == int(summary["initial_environment_timestep"]) + len(step_rows)
            and summary["action_sequence_hash"] == action_hash([x["environment_action"] for x in step_rows])
            and int(summary["post_terminal_env_step_count"]) == 0
            and int(summary["post_terminal_provider_request_count"]) == 0
            and summary["service_identity_drift"] is False
            and summary["critic_trained"] is False
        )
        canonical_parent_restore_ok &= all(summary["restore_checks"].values())
        for step in step_rows:
            action = np.asarray(step["environment_action"], dtype=np.float64)
            if str(step["phase"]).startswith("skill/"):
                translation_tolerance = float32_execution_tolerance(
                    scientific["closed_loop_controller"]["translation_environment_scale_m"]
                )
                rotation_tolerance = float32_execution_tolerance(
                    scientific["closed_loop_controller"]["rotation_environment_scale_rad"]
                )
                controller_bounds_ok &= bool(
                    np.linalg.norm(action[:3] * scientific["closed_loop_controller"]["translation_environment_scale_m"])
                    <= scientific["closed_loop_controller"]["maximum_translation_step_m"] + translation_tolerance
                    and np.linalg.norm(action[3:6] * scientific["closed_loop_controller"]["rotation_environment_scale_rad"])
                    <= scientific["closed_loop_controller"]["maximum_rotation_step_rad"] + rotation_tolerance
                )
        privileged_scope_ok &= bool(
            summary["privileged_object_pose_used"] == (candidate != 0)
            and summary["privileged_provider_intersection"] == []
            and all(x["privileged_fields_in_request"] == [] for x in provider_rows)
        )
    checks["branch_manifests_exact"] = branch_files_ok
    checks["branch_summaries_recomputed"] = branch_content_ok
    checks["closed_loop_controller_bounds"] = controller_bounds_ok
    checks["development_privilege_not_sent_to_policy"] = privileged_scope_ok
    checks["same_parent_exact_restore"] = canonical_parent_restore_ok

    pair_rows = []
    for parent in PARENTS:
        for candidate in range(8):
            repeats = [x for x in branch_rows if x["parent_row"] == parent and x["candidate_index"] == candidate]
            repeats.sort(key=lambda x: x["repeat_index"])
            exact = {field: len({json.dumps(x[field], sort_keys=True) for x in repeats}) == 1 for field in STABLE_FIELDS}
            stable = len(repeats) == 3 and all(exact.values())
            stable_success = stable and all(x["terminal_success"] for x in repeats)
            pair_rows.append({
                "parent_row": parent, "candidate_index": candidate,
                "candidate_family": repeats[0]["candidate_family"],
                "candidate_descriptor_fingerprint": repeats[0]["candidate_descriptor_fingerprint"],
                "repeat_count": 3, "exact_fields": exact, "stable": stable,
                "stable_success": stable_success, "effective": all(x["candidate_effective"] for x in repeats),
                "truth": "STABLE_SUCCESS" if stable_success else "STABLE_FAILURE" if stable else "NONDETERMINISTIC",
            })
    stored_pairs = rows(OUTPUT / "F4_TASK5_PAIR_STABILITY_ROWS.jsonl")
    checks["pair_stability_recomputed"] = pair_rows == stored_pairs
    parent_rows = []
    for parent in PARENTS:
        values = [x for x in pair_rows if x["parent_row"] == parent]
        base = values[0]["stable_success"]
        rescue = not base and any(x["stable_success"] for x in values[1:])
        parent_rows.append({
            "parent_row": parent, "base_stable_success": base,
            "oracle_at_8": any(x["stable_success"] for x in values),
            "stable_rescue": rescue,
            "stable_successful_candidate_count": sum(x["stable_success"] for x in values),
            "effective_k": len({x["candidate_descriptor_fingerprint"] for x in values if x["effective"]}),
            "harm_observed": base and any(not x["stable_success"] for x in values[1:]),
        })
    stored_parents = load(OUTPUT / "F4_TASK5_PARENT_SUMMARY.json")
    checks["parent_metrics_recomputed"] = parent_rows == stored_parents
    rescue_count = sum(x["stable_rescue"] for x in parent_rows)
    opportunity = rescue_count / 4
    mean_k = sum(x["effective_k"] for x in parent_rows) / 4
    metrics = load(OUTPUT / "F4_TASK5_METRICS.json")
    checks["hard_metric_values_recomputed"] = bool(
        metrics["completed_branch_count"] == 96
        and metrics["stable_rescue_parent_count"] == rescue_count
        and metrics["opportunity_at_8"] == opportunity
        and metrics["mean_effective_k"] == mean_k
        and metrics["nondeterministic_candidate_pair_count"] == sum(not x["stable"] for x in pair_rows)
        and metrics["critic_trained"] is False
    )
    gates = {
        "stable_rescue_at_least_1_of_4": rescue_count >= 1,
        "opportunity_at_8_at_least_25_percent": opportunity >= 0.25,
        "mean_effective_k_at_least_5": mean_k >= 5.0,
    }
    integrity = bool(
        all(checks.values())
        and metrics["nondeterministic_candidate_pair_count"] == 0
        and metrics["infrastructure_failure_count"] == 0
        and metrics["post_terminal_env_step_count"] == 0
        and metrics["post_terminal_provider_request_count"] == 0
        and metrics["service_identity_drift"] is False
    )
    expected_route = (
        "TASK5_GENERATOR_PIPELINE_BLOCKED" if not integrity
        else "TASK5_GENERATOR_GO_NO_GO_PASS" if all(gates.values())
        else "STOP_C3G_LOCAL_RECOVERY_ROUTE" if rescue_count == 0
        else "TASK5_GENERATOR_GO_NO_GO_FAIL"
    )
    route = load(OUTPUT / "F4_TASK5_ROUTE.json")
    checks["route_and_critic_prohibition_exact"] = bool(
        route["status"] == expected_route
        and route["hard_gates"] == gates
        and route["critic_training_authorized"] is False
    )
    checks["outcome_guided_tuning_forbidden"] = bool(
        scientific["candidate_freeze"]["outcome_adaptive_parameter_updates"] is False
        and load(OUTPUT / "candidate_matrix.json")["outcome_guided_tuning"] is False
    )
    manifest_valid, unclaimed = manifest_claims_exact(OUTPUT, "F4_TASK5_MANIFEST.json")
    attempt1 = OUTPUT / recovery["attempt_1_validation_report"]
    checks["pre_validation_root_manifest_exact_with_preserved_attempt1"] = bool(
        manifest_valid
        and unclaimed == {recovery["attempt_1_validation_report"]}
        and attempt1.is_file()
        and file_hash(attempt1) == recovery["attempt_1_validation_sha256"]
    )
    status = expected_route if all(checks.values()) else "TASK5_GENERATOR_INDEPENDENT_VALIDATION_FAIL"
    report = {
        "schema_version": "c3g_f4_task5_independent_validation_v1",
        "status": status,
        "validation_pass": all(checks.values()),
        "checks": checks,
        "recomputed": {
            "stable_rescue_parent_count": rescue_count,
            "opportunity_at_8": opportunity,
            "mean_effective_k": mean_k,
            "hard_gates": gates,
            "expected_route": expected_route,
        },
        "critic_trained": False,
    }
    (OUTPUT / "F4_TASK5_INDEPENDENT_VALIDATION.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    formal_report = load(OUTPUT / "F4_TASK5_REPORT.json")
    formal_report["material_passport"]["verification_status"] = "INDEPENDENTLY_VERIFIED" if report["validation_pass"] else "VALIDATION_FAILED"
    formal_report["independent_validation"] = status
    formal_report["independent_validation_report"] = "F4_TASK5_INDEPENDENT_VALIDATION.json"
    (OUTPUT / "F4_TASK5_REPORT.json").write_text(json.dumps(formal_report, indent=2, sort_keys=True) + "\n")
    files = {
        str(path.relative_to(OUTPUT)): file_hash(path)
        for path in sorted(OUTPUT.rglob("*"))
        if path.is_file() and path.name != "F4_TASK5_MANIFEST.json"
    }
    manifest = {"schema_version": "c3g_f4_task5_generator_manifest_v1", "status": expected_route, "files_sha256": files}
    manifest["manifest_sha256"] = json_hash(manifest)
    (OUTPUT / "F4_TASK5_MANIFEST.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return report


if __name__ == "__main__":
    result = validate()
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(0 if result["validation_pass"] else 1)
