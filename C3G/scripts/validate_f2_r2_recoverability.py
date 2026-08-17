#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PASS = "F2_R2_RECOVERABILITY_INDEPENDENT_VALIDATION_PASS"
EXPECTED_ROUTE = "STOP_CANDIDATE_ROUTE_LOW_RECOVERABILITY"
OUTPUT_RELATIVE = Path("outputs/f2_r2_observability_candidate_truth_v1/recoverability")
INPUT_RELATIVE = Path(
    "outputs/f2_r2_observability_candidate_truth_v1/"
    "instrumented_base_replay_attempt_2"
)
CORE_FILES = {
    "F2_R2_RECOVERABILITY_REPORT.json",
    "F2_R2_RECOVERABILITY_REPORT.md",
    "recoverability_rows.json",
    "parent_selection_rows.json",
    "F2_R2_RECOVERABILITY_EXECUTION.log",
}
VALIDATION_NAME = "F2_R2_RECOVERABILITY_INDEPENDENT_VALIDATION.json"
MANIFEST_NAME = "F2_R2_RECOVERABILITY_MANIFEST.json"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True
        ).encode("utf-8")
    ).hexdigest()


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def atomic_json(path: Path, value: Any) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _first_close(decisions: list[dict[str, Any]]) -> dict[str, Any] | None:
    return next(
        (
            row
            for row in decisions
            if row["gripper_opening_or_command"]["last_environment_command"]
            is not None
            and float(row["gripper_opening_or_command"]["last_environment_command"])
            > 0.0
        ),
        None,
    )


def _first_contact(transitions: list[dict[str, Any]]) -> dict[str, Any] | None:
    return next(
        (row for row in transitions if row.get("to_stage") == "S1_CONTACT_BLACK_BOWL"),
        None,
    )


def main() -> int:
    root = Path.cwd().resolve()
    output = root / OUTPUT_RELATIVE
    input_dir = root / INPUT_RELATIVE
    require(output.is_dir(), "recoverability output missing")
    require(input_dir.is_dir(), "E012 input missing")
    require(not (output / VALIDATION_NAME).exists(), "validation output is not fresh")
    require(not (output / MANIFEST_NAME).exists(), "manifest output is not fresh")
    actual = {path.name for path in output.iterdir() if path.is_file()}
    require(actual == CORE_FILES, f"pre-validation output file-set drift: {actual}")
    status = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=no"],
        cwd=root,
        capture_output=True,
        check=False,
    )
    require(status.returncode == 0 and not status.stdout, "tracked worktree is not clean")
    validator_commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=root, text=True
    ).strip()
    report_path = output / "F2_R2_RECOVERABILITY_REPORT.json"
    report = load_json(report_path)
    rows = load_json(output / "recoverability_rows.json")
    parents = load_json(output / "parent_selection_rows.json")
    checks: dict[str, bool] = {}
    checks["core_artifact_set_exact"] = actual == CORE_FILES
    checks["report_scope_and_status_exact"] = (
        report.get("schema_version") == "c3g_f2_r2_t3_recoverability_report_v1"
        and report.get("status") == EXPECTED_ROUTE
        and report.get("selected_task")
        == {
            "suite": "libero_spatial_swap",
            "task_id": 5,
            "failure_init_rows": [1, 2, 3, 5],
        }
    )
    audit_commit = report.get("audit_git_commit", "")
    audit_commit_check = subprocess.run(
        ["git", "cat-file", "-e", f"{audit_commit}^{{commit}}"],
        cwd=root,
        capture_output=True,
        check=False,
    )
    checks["audit_commit_exists"] = audit_commit_check.returncode == 0
    checks["audit_sources_exact_at_commit"] = all(
        (root / relative).is_file()
        and sha256_file(root / relative) == expected
        and subprocess.run(
            ["git", "show", f"{audit_commit}:{relative}"],
            cwd=root,
            capture_output=True,
            check=False,
        ).returncode
        == 0
        and hashlib.sha256(
            subprocess.check_output(
                ["git", "show", f"{audit_commit}:{relative}"], cwd=root
            )
        ).hexdigest()
        == expected
        for relative, expected in report["audit_source_sha256"].items()
    )
    checks["input_authority_hashes_exact"] = all(
        (root / relative).is_file()
        and sha256_file(root / relative) == expected
        for relative, expected in report["input_authority"]["input_hashes"].items()
    )
    formal_manifest_path = input_dir / "F2_R2_INSTRUMENTED_BASE_REPLAY_MANIFEST.json"
    formal_manifest = load_json(formal_manifest_path)
    formal_canonical = {
        key: value for key, value in formal_manifest.items() if key != "manifest_sha256"
    }
    checks["e012_manifest_and_all_files_exact"] = (
        formal_manifest.get("manifest_sha256")
        == report["input_authority"]["formal_manifest_canonical_sha256"]
        == sha256_json(formal_canonical)
        and all(
            sha256_file(input_dir / relative) == expected
            for relative, expected in formal_manifest["files_sha256"].items()
        )
    )
    checks["row_sets_exact"] = (
        len(rows) == len(parents) == 4
        and [row["init_row"] for row in rows] == [1, 2, 3, 5]
        and [row["init_row"] for row in parents] == [1, 2, 3, 5]
    )
    expected_recoverability = {1: False, 2: False, 3: False, 5: True}
    expected_failure = {
        1: ("S0_APPROACH_BLACK_BOWL", "S1_CONTACT_BLACK_BOWL", "NO_CONTACT"),
        2: ("S1_CONTACT_BLACK_BOWL", "S2_GRASP_BLACK_BOWL", "FAILED_GRASP"),
        3: ("S0_APPROACH_BLACK_BOWL", "S1_CONTACT_BLACK_BOWL", "NO_CONTACT"),
        5: ("S0_APPROACH_BLACK_BOWL", "S1_CONTACT_BLACK_BOWL", "NO_CONTACT"),
    }
    raw_recomputation_exact = True
    for row, parent in zip(rows, parents):
        init_row = int(row["init_row"])
        first_bundle = input_dir / "episodes" / f"task-05-init-{init_row:02d}-repeat-0"
        second_bundle = input_dir / "episodes" / f"task-05-init-{init_row:02d}-repeat-1"
        first_summary = load_json(first_bundle / "episode_summary.json")
        second_summary = load_json(second_bundle / "episode_summary.json")
        decisions = load_jsonl(first_bundle / "decision_boundary_rows.jsonl")
        transitions = load_jsonl(first_bundle / "stage_transition_rows.jsonl")
        parent_decision = int(first_summary["candidate_parent_decision_index"])
        parent_raw = next(
            item for item in decisions if int(item["decision_index"]) == parent_decision
        )
        distances = [float(item["eef_to_black_bowl_distance"]) for item in decisions]
        minimum_index = min(range(len(distances)), key=distances.__getitem__)
        minimum_decision = int(decisions[minimum_index]["decision_index"])
        first_close = _first_close(decisions)
        first_contact = _first_contact(transitions)
        failure_type = first_summary["primary_failure_type"]
        if failure_type == "NO_CONTACT":
            temporal_valid = parent_decision <= minimum_decision
        else:
            temporal_valid = bool(
                (first_close is not None and parent_decision < int(first_close["decision_index"]))
                or (
                    first_contact is not None
                    and int(first_summary["candidate_parent_environment_timestep"])
                    < int(first_contact["environment_timestep"])
                )
            )
        expected_stage, expected_failed_stage, expected_type = expected_failure[init_row]
        raw_recomputation_exact = raw_recomputation_exact and bool(
            first_summary["candidate_parent_snapshot_hash"]
            == second_summary["candidate_parent_snapshot_hash"]
            == parent["candidate_branch_parent_snapshot_hash"]
            == parent_raw["closure_hash"]
            and first_summary["candidate_parent_observation_hash"]
            == second_summary["candidate_parent_observation_hash"]
            == parent["candidate_branch_parent_observation_hash"]
            == parent_raw["observation_hash"]
            and parent_raw["terminal_reason"] is None
            and parent["snapshot_identity_valid"] is True
            and parent["snapshot_validated_by_e012_v2"] is True
            and parent["terminal_snapshot_excluded"] is True
            and parent["minimum_distance_decision"] == minimum_decision
            and parent["parent_temporal_window_valid"] is temporal_valid
            and parent["selected_as_last_valid_recoverable_parent"]
            is expected_recoverability[init_row]
            and row["action_recoverable"] is expected_recoverability[init_row]
            and row["maximum_reached_stage"] == expected_stage
            and row["first_failed_stage"] == expected_failed_stage
            and row["primary_failure_type"] == expected_type
            and row["remaining_horizon"] == 100
            and row["repeat_consistent"] is True
            and row["evidence_complete"] is True
            and row["recoverability_assessed"] is True
            and row["object_state_recoverable"] is True
            and row["no_reset_required"] is True
            and row["numeric_or_event_evidence_only"] is True
            and float(row["confidence"]) >= 0.90
        )
    checks["raw_parent_and_classification_recomputation_exact"] = raw_recomputation_exact
    gate = report["gate"]
    checks["gate_arithmetic_and_route_exact"] = (
        gate["evidence_complete_count"] == 4
        and gate["recoverability_assessed_count"] == 4
        and gate["recoverable_count"] == 1
        and gate["recoverable_proportion"] == 0.25
        and gate["evidence_gate_passed"] is True
        and gate["assessment_gate_passed"] is True
        and gate["recoverability_gate_passed"] is False
        and gate["status"] == EXPECTED_ROUTE
        and report["route"]
        == {
            "status": EXPECTED_ROUTE,
            "f2_r2_t4_authorized": False,
            "next_task_state": "NO_NEXT_TASK_AUTHORIZED",
            "critic_authorized": False,
        }
    )
    checks["summary_counts_exact"] = report["summary"] == {
        "failure_count": 4,
        "no_contact_recoverable": 1,
        "no_contact_failure_count": 3,
        "failed_grasp_recoverable": 0,
        "failed_grasp_failure_count": 1,
        "snapshot_identity_valid_count": 4,
        "selected_valid_recoverable_parent_count": 1,
        "insufficient_evidence_failure_count": 0,
    }
    boundaries = report["execution_boundaries"]
    checks["zero_execution_boundary_exact"] = boundaries == {
        "simulator_rollouts": 0,
        "environment_resets": 0,
        "environment_steps": 0,
        "policy_inference_requests": 0,
        "base_rollouts_rerun": 0,
        "candidate_generated": False,
        "candidate_truth_pilot_run": False,
        "opportunity_audit_run": False,
        "selector_trained": False,
        "critic_trained": False,
        "frozen_policy_modified": False,
        "task_selection_modified": False,
        "formal_held_out_accessed": False,
    }
    markdown = (output / "F2_R2_RECOVERABILITY_REPORT.md").read_text(
        encoding="utf-8"
    )
    execution_log = load_json(output / "F2_R2_RECOVERABILITY_EXECUTION.log")
    checks["markdown_and_execution_log_exact"] = (
        EXPECTED_ROUTE in markdown
        and execution_log["status"] == EXPECTED_ROUTE
        and execution_log["execution_boundaries"] == boundaries
        and execution_log["gate"] == gate
    )
    require(all(checks.values()), f"recoverability validation failed: {checks}")
    validation = {
        "schema_version": "c3g_f2_r2_t3_recoverability_independent_validation_v1",
        "material_passport": {
            "origin_skill": "academic-research-suite/experiment-agent",
            "origin_mode": "validate",
            "origin_date": datetime.now(timezone.utc).isoformat(),
            "verification_status": "VERIFIED",
            "version_label": "f2_r2_t3_recoverability_validation_v1",
        },
        "status": PASS,
        "source_report_sha256": sha256_file(report_path),
        "validator_git_commit": validator_commit,
        "checks": checks,
        "check_count": len(checks),
        "validated_route": EXPECTED_ROUTE,
        "validated_counts": {
            "evidence_complete": 4,
            "recoverability_assessed": 4,
            "recoverable": 1,
            "recoverable_proportion": 0.25,
        },
        "execution_boundaries": boundaries,
    }
    atomic_json(output / VALIDATION_NAME, validation)
    files = {
        path.name: sha256_file(path)
        for path in sorted(output.iterdir())
        if path.is_file() and path.name != MANIFEST_NAME
    }
    require(set(files) == CORE_FILES | {VALIDATION_NAME}, "final file set drift")
    manifest = {
        "schema_version": "c3g_f2_r2_t3_recoverability_manifest_v1",
        "status": PASS,
        "route": EXPECTED_ROUTE,
        "files_sha256": files,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    atomic_json(output / MANIFEST_NAME, manifest)
    print(
        json.dumps(
            {
                "status": PASS,
                "route": EXPECTED_ROUTE,
                "check_count": len(checks),
                "manifest_sha256": manifest["manifest_sha256"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
