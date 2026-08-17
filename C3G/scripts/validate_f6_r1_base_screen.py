#!/usr/bin/env python3
"""Independent validator for the F6-R1 task5 Base-only screen."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r1_task5_geometry_expansion"
SERVICE_SHA = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
TASK_SHA = "0c63b5ce16374ff83d2b46f9a06e4406cfb1386927e6288f514e878d80c23dd0"


def canonical_hash(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(encoded).hexdigest()


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text())


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def mechanism(*, success: bool, termination: str, contact: bool, stable: bool, lost: bool, lift: bool) -> str | None:
    if success:
        return None
    if not contact:
        return "NO_CONTACT"
    if not stable:
        return "FAILED_GRASP"
    if lost and not lift:
        return "POLICY_REVERSION"
    if termination == "TIME_LIMIT" and (stable or lift):
        return "TIME_LIMIT_AFTER_PARTIAL_PROGRESS"
    return "OTHER"


def first_true_timestep(timesteps: np.ndarray, values: np.ndarray) -> int | None:
    indices = np.flatnonzero(values)
    return None if not len(indices) else int(timesteps[int(indices[0])])


def stable_grasp_onset(timesteps: np.ndarray, grasp: np.ndarray) -> int | None:
    for index in range(2, len(grasp)):
        if bool(grasp[index - 2]) and bool(grasp[index - 1]) and bool(grasp[index]):
            return int(timesteps[index - 2])
    return None


def expected_readiness(
    *, label: str | None, decisions: list[dict[str, Any]], first_close: int | None,
    first_contact: int | None, stable_onset: int | None, had_lift: bool,
) -> dict[str, Any]:
    if label is None:
        return {"recoverable_approach_contact_grasp_failure": False, "rule": "SUCCESS_NOT_FAILURE", "candidate_parent_selection_performed": False, "window": None}
    legal = []
    rule = "NOT_RECOVERABLE_APPROACH_CONTACT_GRASP_FAILURE"
    if label == "NO_CONTACT":
        minimum = min(decisions, key=lambda row: (row["eef_to_bowl_distance_m"], row["decision_index"]))
        legal = [row for row in decisions if row["decision_index"] <= minimum["decision_index"]]
        rule = "BOUNDARIES_THROUGH_GLOBAL_MINIMUM_EEF_TO_BOWL_DISTANCE"
    elif label == "FAILED_GRASP":
        values = [value for value in (first_close, first_contact) if value is not None]
        boundary = min(values) if values else None
        legal = [row for row in decisions if boundary is not None and row["environment_timestep"] < boundary]
        rule = "BOUNDARIES_STRICTLY_BEFORE_FIRST_CLOSE_OR_OBJECT_CONTACT"
    elif label in {"POLICY_REVERSION", "TIME_LIMIT_AFTER_PARTIAL_PROGRESS"} and not had_lift:
        legal = [row for row in decisions if stable_onset is not None and row["environment_timestep"] < stable_onset]
        rule = "GRASP_PHASE_ONLY_BOUNDARIES_BEFORE_FIRST_STABLE_GRASP"
    legal = [row for row in legal if row["remaining_horizon"] >= 100]
    if not legal:
        return {"recoverable_approach_contact_grasp_failure": False, "rule": rule, "candidate_parent_selection_performed": False, "window": None}
    return {
        "recoverable_approach_contact_grasp_failure": True,
        "rule": rule,
        "candidate_parent_selection_performed": False,
        "window": {
            "start_decision_index": legal[0]["decision_index"],
            "start_environment_timestep": legal[0]["environment_timestep"],
            "end_decision_index": legal[-1]["decision_index"],
            "end_environment_timestep": legal[-1]["environment_timestep"],
            "end_remaining_horizon": legal[-1]["remaining_horizon"],
            "legal_boundary_count": len(legal),
        },
    }


def main() -> None:
    protocol = read_json(ROOT / "F6_R1_BASE_SCREEN_PROTOCOL.json")
    prereg = read_json(OUT / "preregistered_split_manifest.json")
    split = read_json(OUT / "preregistered_split.json")
    inventory = {row["canonical_row"]: row for row in read_jsonl(OUT / "canonical_init_inventory.jsonl")}
    assignments = {row["canonical_row"]: row for row in read_jsonl(OUT / "geometry_bin_assignments.jsonl")}
    global_rows = read_jsonl(OUT / "base_screen_branch_rows.jsonl")
    state_summary = read_json(OUT / "base_screen_state_summary.json")
    global_by_id = {row["branch_id"]: row for row in global_rows}
    screen_rows = protocol["screen_rows"]
    locked = set(protocol["locked_geometry_test_rows_excluded"])

    checks: dict[str, bool] = {}
    checks["preregistration_hash_closure_unchanged"] = file_hash(OUT / "preregistered_split_manifest.json") == protocol["preregistered_split_manifest_file_sha256"] and all(file_hash(OUT / name) == value for name, value in prereg["files_sha256"].items())
    checks["exact_screen_population_no_locked_rows"] = sorted(screen_rows) == sorted(split["rows"]["discovery"] + split["rows"]["calibration"]) and not (set(screen_rows) & locked)
    checks["base_branch_count_exact"] = len(global_rows) == len(global_by_id) == 105
    checks["global_branch_order_exact"] = [(row["canonical_row"], row["repeat_index"]) for row in global_rows] == sorted((row["canonical_row"], row["repeat_index"]) for row in global_rows)

    branch_manifests = sorted((OUT / "base_branches").glob("row-*/repeat-*/branch_manifest.json"))
    checks["branch_manifest_count_exact"] = len(branch_manifests) == 105
    manifests_ok = True
    raw_evidence_ok = True
    classifications_ok = True
    readiness_ok = True
    identity_ok = True
    terminal_ok = True
    branch_rows_exact = True
    pose_arrays_ok = True
    for manifest_path in branch_manifests:
        branch_dir = manifest_path.parent
        branch_manifest = read_json(manifest_path)
        canonical = {key: value for key, value in branch_manifest.items() if key != "manifest_sha256"}
        manifests_ok &= canonical_hash(canonical) == branch_manifest["manifest_sha256"]
        manifests_ok &= all(file_hash(branch_dir / name) == value for name, value in branch_manifest["files_sha256"].items())
        summary = read_json(branch_dir / "branch_summary.json")
        branch_rows_exact &= global_by_id.get(summary["branch_id"]) == summary
        decisions = read_jsonl(branch_dir / "decision_boundaries.jsonl")
        with np.load(branch_dir / "step_evidence.npz", allow_pickle=False) as data:
            timestep = np.asarray(data["environment_timestep"])
            commands = np.asarray(data["gripper_command"])
            contact = np.asarray(data["object_contact"], dtype=bool)
            grasp = np.asarray(data["bilateral_grasp"], dtype=bool)
            lift = np.asarray(data["lift"], dtype=bool)
            success = np.asarray(data["task_success"], dtype=bool)
            close_onset = first_true_timestep(timestep, np.isfinite(commands) & (commands > 0))
            contact_onset = first_true_timestep(timestep, contact)
            grasp_onset = stable_grasp_onset(timestep, grasp)
            lift_onset = first_true_timestep(timestep, lift)
            lost = bool(grasp_onset is not None and np.any((timestep > grasp_onset + 1) & ~grasp))
            label = mechanism(success=bool(summary["terminal_success"]), termination=summary["termination_reason"], contact=bool(np.any(contact)), stable=grasp_onset is not None, lost=lost, lift=bool(np.any(lift)))
            raw_evidence_ok &= close_onset == summary["first_close_onset_timestep"] and contact_onset == summary["first_object_attributed_contact_timestep"]
            raw_evidence_ok &= grasp_onset == summary["stable_grasp_evidence"]["onset_timestep"] and lift_onset == summary["lift_evidence"]["onset_timestep"]
            classifications_ok &= label == summary["failure_mechanism"]
            readiness_ok &= expected_readiness(label=label, decisions=decisions, first_close=close_onset, first_contact=contact_onset, stable_onset=grasp_onset, had_lift=bool(np.any(lift))) == summary["recoverable_failure_readiness"]
            pose_arrays_ok &= all(np.asarray(data[key]).shape == (len(timestep), 7) and np.isfinite(data[key]).all() for key in ("eef_pose", "black_bowl_pose", "ramekin_pose", "plate_pose"))
            terminal_ok &= bool(success[-1]) == bool(summary["terminal_success"])
            terminal_ok &= int(timestep[-1]) == int(summary["terminal_timestep"])
        row = summary["canonical_row"]
        identity_ok &= summary["service_identity_sha256"] == SERVICE_SHA and summary["task_definition_identity_sha256"] == TASK_SHA
        identity_ok &= summary["initial_state_array_identity_sha256"] == inventory[row]["initial_state_array_identity_sha256"]
        identity_ok &= summary["initial_state_closure_sha256"] == inventory[row]["post_settle_state_closure_sha256"]
        identity_ok &= summary["geometry_fingerprint"] == assignments[row]["geometry_fingerprint"] and summary["geometry_bin"] == assignments[row]["geometry_bin"] and summary["split"] == assignments[row]["split"]
        terminal_ok &= summary["provider_request_count"] == summary["decision_count"] and summary["provider_calls_after_terminal"] == 0 and summary["post_terminal_step_attempts"] == 0
        terminal_ok &= summary["termination_reason"] in {"SUCCESS", "TIME_LIMIT"} and summary["automatic_retry"] is False
    checks["all_branch_manifests_and_files_exact"] = manifests_ok
    checks["global_branch_rows_match_atomic_summaries"] = branch_rows_exact
    checks["raw_event_timesteps_independently_recomputed"] = raw_evidence_ok
    checks["failure_mechanisms_independently_recomputed"] = classifications_ok
    checks["recoverability_windows_independently_recomputed"] = readiness_ok
    checks["environment_service_init_and_split_identities_exact"] = identity_ok
    checks["terminal_and_no_post_terminal_execution_exact"] = terminal_ok
    checks["per_step_object_and_eef_pose_arrays_complete"] = pose_arrays_ok

    by_state = {row: sorted((value for value in global_rows if value["canonical_row"] == row), key=lambda value: value["repeat_index"]) for row in screen_rows}
    checks["two_plus_confirmation_repeat_contract_exact"] = all(
        len(values) == 3 and [value["repeat_index"] for value in values] == [0, 1, 2]
        and values[0]["terminal_success"] == values[1]["terminal_success"] == values[2]["terminal_success"]
        and [value["repeat_role"] for value in values] == ["SCREEN", "SCREEN", "STABLE_CONFIRMATION"]
        for values in by_state.values()
    )
    computed_counts = {
        "stable_success": sum(all(value["terminal_success"] for value in values) for values in by_state.values()),
        "stable_failure": sum(all(not value["terminal_success"] for value in values) for values in by_state.values()),
        "unstable": 0,
        "stable_recoverable_failure": sum(all(not value["terminal_success"] and value["recoverable_failure_readiness"]["recoverable_approach_contact_grasp_failure"] for value in values) for values in by_state.values()),
    }
    checks["stable_state_summary_independently_recomputed"] = computed_counts == state_summary["counts"] == {"stable_success": 18, "stable_failure": 17, "unstable": 0, "stable_recoverable_failure": 13} and state_summary["branch_count"] == 105
    checks["automatic_retry_false_everywhere"] = protocol["automatic_retry"] is False and state_summary["automatic_retry"] is False and all(row["automatic_retry"] is False for row in global_rows)
    checks["generator_critic_selector_zero"] = protocol["base_candidate_only"] is True and protocol["candidate_parent_selection"] is False and all(value == 0 for value in protocol["forbidden_execution_counts"].values()) and not any("candidate" in path.name.lower() for path in (OUT / "base_branches").rglob("*"))
    checks["all_checks_pass"] = all(checks.values())
    result = {
        "schema_version": "c3g_f6_r1_base_screen_independent_validation_v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "F6_R1_BASE_SCREEN_INDEPENDENT_VALIDATION_PASS" if checks["all_checks_pass"] else "F6_R1_BASE_SCREEN_INDEPENDENT_VALIDATION_FAIL",
        "validator_imports_builder_runner_or_aggregation": False,
        "checks": checks,
        "passed_check_count": sum(checks.values()),
        "total_check_count": len(checks),
        "recomputed_counts": computed_counts,
    }
    (OUT / "base_screen_independent_validation.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(result["status"], result["passed_check_count"], result["total_check_count"], computed_counts)
    if not checks["all_checks_pass"]:
        print([key for key, value in checks.items() if not value])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
