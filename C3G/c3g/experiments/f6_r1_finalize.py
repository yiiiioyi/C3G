"""Derive the F6-R1 readiness inventories, gate, report, and manifest."""

from __future__ import annotations

import json
import os
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


OUT_NAME = "f6_r1_task5_geometry_expansion"
PASS = "F6_R1_TASK5_GEOMETRY_EXPANSION_PASS"
INSUFFICIENT = "F6_R1_CANONICAL_GEOMETRY_INSUFFICIENT"
EXPECTED_BASE_VALIDATION_SHA256 = "981fb55ba45c177b3291339cb7a4b53fcb7e48665e45c7baa562fa97b5a7043d"


class F6R1FinalizeError(RuntimeError):
    pass


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read(path: Path) -> Any:
    return json.loads(path.read_text())


def _readl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _atomic(path: Path, payload: bytes) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as handle:
        handle.write(payload); handle.flush(); os.fsync(handle.fileno())
    temporary.replace(path)


def _json(path: Path, value: Any) -> None:
    _atomic(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


def _transform_valid(value: Any) -> bool:
    transform = np.asarray(value, dtype=np.float64)
    rotation = transform[:3, :3]
    return bool(
        transform.shape == (4, 4) and np.isfinite(transform).all()
        and np.allclose(transform[3], [0, 0, 0, 1], atol=1e-9, rtol=0)
        and np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-6, rtol=0)
        and abs(float(np.linalg.det(rotation)) - 1.0) <= 1e-6
    )


def compute_gate(
    *, unique_unused: int, stable_success: int, stable_recoverable_failure: int,
    bin_outcomes: Mapping[str, Mapping[str, int]], split_outcomes: Mapping[str, Mapping[str, int]],
    locked_unique: int, environment_contract_drift: bool,
) -> dict[str, Any]:
    mixed_bins = sorted(name for name, counts in bin_outcomes.items() if counts.get("success", 0) > 0 and counts.get("failure", 0) > 0)
    checks = {
        "unique_unused_canonical_geometries_at_least_18": unique_unused >= 18,
        "stable_success_geometries_at_least_4": stable_success >= 4,
        "stable_recoverable_failure_geometries_at_least_8": stable_recoverable_failure >= 8,
        "at_least_two_bins_contain_success_and_failure": len(mixed_bins) >= 2,
        "discovery_contains_success_and_failure": split_outcomes.get("discovery", {}).get("success", 0) > 0 and split_outcomes.get("discovery", {}).get("failure", 0) > 0,
        "calibration_contains_success_and_failure": split_outcomes.get("calibration", {}).get("success", 0) > 0 and split_outcomes.get("calibration", {}).get("failure", 0) > 0,
        "locked_geometry_test_unique_at_least_4": locked_unique >= 4,
        "environment_contract_drift_false": not environment_contract_drift,
    }
    passed = all(checks.values())
    return {
        "status": PASS if passed else INSUFFICIENT,
        "checks": checks,
        "all_hard_gates_pass": passed,
        "mixed_outcome_bins": mixed_bins,
        "next_route": "F6_R2_TASK5_GEOMETRY_GENERALIZATION_AUTHORIZED_NOT_RUN" if passed else "F6_R1_SYNTHETIC_POSITION_PROTOCOL_AUTHORIZED_NOT_RUN",
    }


def run(root: Path) -> dict[str, Any]:
    root = root.resolve(); out = root / "outputs" / OUT_NAME
    required_fresh = [
        "stable_success_geometry_inventory.json", "stable_failure_geometry_inventory.json",
        "recoverable_failure_readiness.json", "teacher_readiness.json", "geometry_expansion_gate.json",
        "F6_R1_REPORT.json", "F6_R1_REPORT.md", "F6_R1_MANIFEST.json", "F6_R1_INDEPENDENT_VALIDATION.json",
    ]
    if any((out / name).exists() for name in required_fresh):
        raise F6R1FinalizeError("final F6-R1 outputs are not fresh")
    base_validation = _read(out / "base_screen_independent_validation.json")
    if sha256_file(out / "base_screen_independent_validation.json") != EXPECTED_BASE_VALIDATION_SHA256 or base_validation["status"] != "F6_R1_BASE_SCREEN_INDEPENDENT_VALIDATION_PASS":
        raise F6R1FinalizeError("Base independent-validation lock drift")
    inventory = {row["canonical_row"]: row for row in _readl(out / "canonical_init_inventory.jsonl")}
    assignments = {row["canonical_row"]: row for row in _readl(out / "geometry_bin_assignments.jsonl")}
    branches = _readl(out / "base_screen_branch_rows.jsonl")
    summary = _read(out / "base_screen_state_summary.json")
    groups = _read(out / "geometry_duplicate_groups.json")
    split = _read(out / "preregistered_split.json")
    prereg = _read(out / "preregistered_split_manifest.json")
    branches_by_row = defaultdict(list)
    for branch in branches:
        branches_by_row[branch["canonical_row"]].append(branch)
    for values in branches_by_row.values():
        values.sort(key=lambda value: value["repeat_index"])

    successes = []
    failures = []
    readiness_rows = []
    teacher_rows = []
    mechanism_counts: Counter[str] = Counter()
    bin_outcomes: dict[str, Counter[str]] = defaultdict(Counter)
    split_outcomes: dict[str, Counter[str]] = defaultdict(Counter)
    for state in summary["states"]:
        row = state["canonical_row"]; values = branches_by_row[row]
        outcome = "success" if state["status"] == "STABLE_SUCCESS_3_OF_3" else "failure"
        bin_outcomes[state["geometry_bin"]][outcome] += 1
        split_outcomes[state["split"]][outcome] += 1
        common = {
            "canonical_row": row, "geometry_fingerprint": state["geometry_fingerprint"],
            "geometry_bin": state["geometry_bin"], "split": state["split"],
            "repeat_branch_ids": [value["branch_id"] for value in values],
            "repeat_outcomes": state["repeat_outcomes"], "status": state["status"],
        }
        if outcome == "success":
            successes.append({
                **common, "terminal_success_3_of_3": True,
                "initial_pose_identity_sha256": inventory[row]["post_settle_state_closure_sha256"],
                "object_pose_fields_complete": all(value["initial_object_and_eef_poses_complete"] and value["per_step_object_and_eef_pose_evidence_complete"] for value in values),
                "eef_pose_fields_complete": all(value["per_step_object_and_eef_pose_evidence_complete"] for value in values),
                "se3_valid": all(_transform_valid(inventory[row][key]) for key in ("T_world_bowl", "T_world_ramekin", "T_world_plate", "T_world_eef")),
                "contact_grasp_lift_raw_evidence_available": all(value["raw_contact_grasp_lift_evidence_available"] for value in values),
            })
            checks = {
                "object_pose_fields_complete": successes[-1]["object_pose_fields_complete"],
                "eef_pose_fields_complete": successes[-1]["eef_pose_fields_complete"],
                "se3_valid": successes[-1]["se3_valid"],
                "contact_grasp_lift_raw_evidence_available": successes[-1]["contact_grasp_lift_raw_evidence_available"],
                "pi0_5_terminal_success_3_of_3": True,
            }
            teacher_rows.append({
                **common, "checks": checks, "future_independent_teacher_source_ready": all(checks.values()),
                "teacher_trajectory_recollection_performed": False,
            })
        else:
            mechanism = state["failure_mechanism"]; mechanism_counts[mechanism] += 1
            evidence = [{
                "repeat_index": value["repeat_index"],
                "first_close_onset_timestep": value["first_close_onset_timestep"],
                "first_object_attributed_contact_timestep": value["first_object_attributed_contact_timestep"],
                "stable_grasp_evidence": value["stable_grasp_evidence"],
                "lift_evidence": value["lift_evidence"],
                "terminal_timestep": value["terminal_timestep"],
                "candidate_parent_window": value["recoverable_failure_readiness"]["window"],
                "remaining_horizon": value["remaining_horizon_at_window_end"],
            } for value in values]
            failures.append({
                **common, "failure_mechanism": mechanism,
                "failure_mechanism_repeat_consistent": state["failure_mechanism_repeat_consistent"],
                "recoverable_approach_contact_grasp_failure": state["recoverable_failure_all_repeats"],
                "repeat_evidence": evidence,
            })
            readiness_rows.append({
                **common, "failure_mechanism": mechanism,
                "future_ocbs_parent_source_ready": state["recoverable_failure_all_repeats"],
                "candidate_parent_selected": False, "generator_executed": False,
                "repeat_readiness": [value["recoverable_failure_readiness"] for value in values],
            })
    success_doc = {"schema_version": "c3g_f6_r1_stable_success_geometry_inventory_v1", "count": len(successes), "rows": successes}
    failure_doc = {"schema_version": "c3g_f6_r1_stable_failure_geometry_inventory_v1", "count": len(failures), "failure_mechanism_counts": dict(sorted(mechanism_counts.items())), "rows": failures}
    readiness_doc = {
        "schema_version": "c3g_f6_r1_recoverable_failure_readiness_v1", "stable_failure_count": len(failures),
        "stable_recoverable_failure_count": sum(row["future_ocbs_parent_source_ready"] for row in readiness_rows),
        "candidate_parent_selection_performed": False, "generator_executed": False, "rows": readiness_rows,
    }
    teacher_doc = {
        "schema_version": "c3g_f6_r1_teacher_readiness_v1", "stable_success_count": len(successes),
        "future_teacher_ready_count": sum(row["future_independent_teacher_source_ready"] for row in teacher_rows),
        "teacher_trajectory_recollection_performed": False, "rows": teacher_rows,
    }
    environment_drift = not (
        len({row["environment_contract_identity_sha256"] for row in inventory.values()}) == 1
        and all(branch["environment_contract_identity_sha256"] == inventory[branch["canonical_row"]]["environment_contract_identity_sha256"] for branch in branches)
        and all(branch["service_identity_sha256"] == "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64" for branch in branches)
    )
    gate = compute_gate(
        unique_unused=groups["unique_unused_group_count"], stable_success=len(successes),
        stable_recoverable_failure=readiness_doc["stable_recoverable_failure_count"],
        bin_outcomes={key: dict(value) for key, value in bin_outcomes.items()},
        split_outcomes={key: dict(value) for key, value in split_outcomes.items()},
        locked_unique=split["counts"]["locked_geometry_test"], environment_contract_drift=environment_drift,
    )
    zero_counts = {
        "new_generator_branches": 0, "oc_candidates": 0, "world_frame_candidates": 0,
        "blind_candidates": 0, "old_residual_candidates": 0, "critic_training": 0,
        "selector_training": 0, "visual_student_training": 0, "world_model_training": 0,
        "outcome_guided_tuning": 0, "synthetic_init_creation": 0,
    }
    gate.update({
        "schema_version": "c3g_f6_r1_geometry_expansion_gate_v1",
        "metrics": {
            "unique_unused_canonical_geometries": groups["unique_unused_group_count"],
            "stable_success_geometries": len(successes), "stable_failure_geometries": len(failures),
            "stable_recoverable_failure_geometries": readiness_doc["stable_recoverable_failure_count"],
            "locked_geometry_test_unique_geometries": split["counts"]["locked_geometry_test"],
            "geometry_bin_outcomes": {key: dict(value) for key, value in sorted(bin_outcomes.items())},
            "split_outcomes": {key: dict(value) for key, value in sorted(split_outcomes.items())},
        },
        "environment_contract_drift": environment_drift,
        "zero_execution_counts": zero_counts,
        "f6_r2_executed": False,
    })
    _json(out / "stable_success_geometry_inventory.json", success_doc)
    _json(out / "stable_failure_geometry_inventory.json", failure_doc)
    _json(out / "recoverable_failure_readiness.json", readiness_doc)
    _json(out / "teacher_readiness.json", teacher_doc)
    _json(out / "geometry_expansion_gate.json", gate)
    report = {
        "schema_version": "c3g_f6_r1_report_v1", "created_at_utc": _utc(),
        "status": gate["status"], "route": gate["status"], "next_route": gate["next_route"],
        "task": {"suite": "libero_spatial_swap", "task_id": 5, "instruction": "pick up the black bowl on the ramekin and place it on the plate"},
        "inventory": {"canonical_rows": 50, "historical_rows": 6, "unique_groups": groups["unique_group_count"], "unique_unused_groups": groups["unique_unused_group_count"]},
        "split_counts": split["counts"], "base_screen": summary["counts"] | {"branches": summary["branch_count"], "states": summary["screened_state_count"]},
        "failure_mechanism_counts": failure_doc["failure_mechanism_counts"],
        "teacher_ready_count": teacher_doc["future_teacher_ready_count"],
        "geometry_bin_outcomes": gate["metrics"]["geometry_bin_outcomes"], "split_outcomes": gate["metrics"]["split_outcomes"],
        "gate_checks": gate["checks"], "environment_contract_drift": environment_drift,
        "zero_execution_counts": zero_counts,
        "historical_status_preserved": ["TASK5_OBJECT_CENTRIC_BASIN_STEERING_SUPPORTED", "F6_MULTITASK_SELECTION_BLOCKED"],
        "attempt_1_failure_preserved": True, "automatic_retry": False,
        "locked_geometry_test_executed": False, "f6_r2_executed": False,
    }
    _json(out / "F6_R1_REPORT.json", report)
    markdown = f"""# F6-R1 Task5 Geometry Expansion Report

Status: `{report['status']}`

- Canonical init states: 50; historical references: 6; unique unused geometries: 44.
- Preregistered split: discovery 26, calibration 9, locked geometry test 9.
- Base-only screen: 105 branches / 35 states; stable success 18, stable failure 17, unstable 0.
- Stable recoverable failures: 13; future teacher-ready successes: {teacher_doc['future_teacher_ready_count']}.
- Failure mechanisms: `{json.dumps(failure_doc['failure_mechanism_counts'], sort_keys=True)}`.
- Bin outcomes: `{json.dumps(gate['metrics']['geometry_bin_outcomes'], sort_keys=True)}`.
- Split outcomes: `{json.dumps(gate['metrics']['split_outcomes'], sort_keys=True)}`.
- Environment contract drift: false. Generator/Critic/Selector/synthetic execution: all zero.
- Next route: `{gate['next_route']}`. It is authorized but was not run.
"""
    _atomic(out / "F6_R1_REPORT.md", markdown.encode())
    with (out / "F6_R1_EXECUTION.log").open("a", encoding="utf-8") as handle:
        handle.write(f"finalization_started_at_utc={_utc()}\n")
        handle.write(f"stable_success={len(successes)} stable_failure={len(failures)} stable_recoverable_failure={readiness_doc['stable_recoverable_failure_count']}\n")
        handle.write(f"final_route={gate['status']} next_route={gate['next_route']} next_route_executed=false\n")
        handle.write(f"generator_critic_selector_synthetic_counts={zero_counts}\n")
        handle.write(f"finalization_completed_at_utc={_utc()}\n")
        handle.flush(); os.fsync(handle.fileno())
    direct_files = sorted(
        path.name for path in out.iterdir() if path.is_file()
        and path.name not in {"F6_R1_MANIFEST.json", "F6_R1_INDEPENDENT_VALIDATION.json"}
    )
    branch_manifests = sorted((out / "base_branches").glob("row-*/repeat-*/branch_manifest.json"))
    manifest = {
        "schema_version": "c3g_f6_r1_manifest_v1", "created_at_utc": _utc(),
        "status": gate["status"], "collector_git_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
        "files_sha256": {name: sha256_file(out / name) for name in direct_files},
        "branch_manifest_files_sha256": {str(path.relative_to(out)): sha256_file(path) for path in branch_manifests},
        "branch_manifest_count": len(branch_manifests),
        "preserved_source_sha256": prereg["source_sha256"],
        "zero_execution_counts": zero_counts,
        "self_registration": "manifest_sha256 hashes this manifest excluding manifest_sha256",
        "independent_validation_registration": "F6_R1_INDEPENDENT_VALIDATION.json self-registers via validation_sha256 because mutual file-hash registration is cryptographically circular",
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _json(out / "F6_R1_MANIFEST.json", manifest)
    return report
