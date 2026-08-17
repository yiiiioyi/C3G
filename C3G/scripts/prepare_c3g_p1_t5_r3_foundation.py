#!/usr/bin/env python3
"""Lock R2, publish the leak audit, and derive a pre-result fixed-probe authority."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
P1 = REPO / "outputs/c3g_p1_task_perturbation_feasibility_v1"
RUN = P1 / "p1_t5_v3_k8_recovery_execution"


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def write(name: str, value: dict, self_key: str) -> None:
    value[self_key] = canonical(value)
    (P1 / name).write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def main() -> None:
    now = datetime.now(timezone.utc).isoformat()
    r2_names = [
        "P1_T5_R2_T0_R1_FAILURE_EVIDENCE_LOCK.json",
        "P1_T5_R2_PREFIX_REUSE_AUDIT.json",
        "P1_T5_R2_STOP_RECORD.json",
        "P1_T5_R2_REJECTION_INDEPENDENT_VALIDATION.json",
    ]
    evidence = [P1 / name for name in r2_names] + [
        P1 / "P1_T5_R1_SUPERVISOR.log",
        P1 / "P1_T5_R1_RECOVERY_FORMAL_LAUNCH.log",
        RUN / "P1_T5_V3_FAILURE_LOCK.json",
        REPO / "scripts/lock_c3g_p1_t5_r2_protocol_contamination.py",
        REPO / "scripts/validate_c3g_p1_t5_r2_rejection_independent.py",
    ]
    if any(not path.is_file() for path in evidence):
        raise SystemExit("R3_T0_REQUIRED_EVIDENCE_MISSING")
    manifests = sorted((RUN / "branches").glob("**/branch_manifest.json"))
    incomplete = (
        RUN
        / "branches/oc/row-47/candidate-03"
        / ".repeat-0.c3g-p1-t5-v3.tmp.failed"
    )
    if len(manifests) != 65 or not incomplete.is_dir():
        raise SystemExit("R3_T0_R1_PRESERVATION_MISMATCH")
    lock = {
        "schema_version": "c3g_p1_t5_r3_rejection_lock_v1",
        "status": "P1_T5_R3_R2_REJECTION_EVIDENCE_LOCKED",
        "created_at_utc": now,
        "current_route": "P1_T5_R2_PREFIX_REUSE_REJECTED_FULL_RESTART_REQUIRED",
        "old_complete_branches": 65,
        "exact_reusable_branches": 0,
        "new_formal_workload": 432,
        "historical_reuse": 0,
        "automatic_retry": 0,
        "old_complete_branches_are_restart_inputs": False,
        "old_incomplete_branch_is_restart_input": False,
        "evidence": [
            {"path": str(path.relative_to(REPO)), "sha256": sha(path)}
            for path in evidence
        ],
        "manifest_locks": [
            {"path": str(path.relative_to(REPO)), "sha256": sha(path)}
            for path in manifests
        ],
        "incomplete_lock": {
            "path": str(incomplete.relative_to(REPO)),
            "preserved": True,
            "files": [
                {"path": str(path.relative_to(REPO)), "sha256": sha(path)}
                for path in sorted(incomplete.rglob("*"))
                if path.is_file()
            ],
        },
    }
    write("P1_T5_R3_T0_R2_REJECTION_EVIDENCE_LOCK.json", lock, "lock_sha256")

    candidate_path = P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_ROWS.jsonl"
    candidates = [
        json.loads(line)
        for line in candidate_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    candidate_contract = [
        {
            "parent_id": row["parent_id"],
            "candidate_id": row["candidate_id"],
            "source_action_sha256": row["source_action_sha256"],
            "executed_prefix_contract_sha256": row[
                "executed_prefix_contract_sha256"
            ],
            "full_action_contract_sha256": row["full_action_contract_sha256"],
            "source_mapping_sha256": row["source_mapping_sha256"],
            "formal_fraction": row["formal_fraction"],
        }
        for row in candidates
    ]
    if len(candidate_contract) != 144:
        raise SystemExit("R3_T1_CANDIDATE_CONTRACT_INCOMPLETE")

    original_probe_path = (
        REPO
        / "outputs/f0_r2_v3_migration/r2_t3_action_gate"
        / "standard_observation_validation.json"
    )
    original_probe = json.loads(original_probe_path.read_text(encoding="utf-8"))
    request = original_probe["requests"][0]
    fixed_authority = {
        "schema_version": "c3g_p1_t5_r3_fixed_probe_authority_v1",
        "status": "P1_T5_R3_FIXED_PROBE_AUTHORITY_DERIVED_FROM_PRE_RESULT_FREEZE",
        "source_path": str(original_probe_path.relative_to(REPO)),
        "source_sha256": sha(original_probe_path),
        "observation_file": original_probe["observation_file"],
        "observation_sha256": original_probe["observation_sha256"],
        "instruction": original_probe["instruction"],
        "instruction_sha256": original_probe["instruction_sha256"],
        "deterministic_seed": original_probe["deterministic_seed"],
        "identity_sha256": original_probe["identity_sha256"],
        "raw_action_hash": request["raw_action_hash"],
        "postprocessed_action_hash": request["postprocessed_action_hash"],
        "environment_action_hash": request["environment_action_hash"],
        "original_repeat_count": original_probe["repeat_count"],
        "local_policy_loaded": False,
        "service_started_by_c3g": False,
        "simulator_created_or_stepped": False,
    }
    write(
        "P1_T5_R3_FIXED_PROBE_AUTHORITY.json",
        fixed_authority,
        "authority_sha256",
    )

    root_cause = {
        "schema_version": "c3g_p1_t5_r3_leak_root_cause_v1",
        "status": "BLIND_AUDIT_USED_POST_OUTCOME_BRANCH_RECORD",
        "created_at_utc": now,
        "call_chain": {
            "caller": "R2 interactive fixed-action-baseline discovery command",
            "executable": "rg",
            "function": "recursive regex search and matching-line emission",
            "input_file_class": (
                "p1_t5_v3_k8_recovery_execution/branches/**/step_rows.jsonl"
            ),
            "key_exposed": "maximum_reached_stage",
            "output_location": "R2 tool output stream",
            "read_purpose": "locate pre-existing fixed-action hash evidence",
        },
        "correct_pre_result_authorities": {
            "candidate_identity_and_action_contract": {
                "path": str(candidate_path.relative_to(REPO)),
                "sha256": sha(candidate_path),
                "coordinate_count": len(candidate_contract),
                "coordinates": candidate_contract,
            },
            "service_fixed_probe": {
                "path": "outputs/c3g_p1_task_perturbation_feasibility_v1/P1_T5_R3_FIXED_PROBE_AUTHORITY.json",
                "source_pre_result_freeze_sha256": fixed_authority["source_sha256"],
            },
        },
        "proof": {
            "candidate_coordinates_exact": len(
                {(row["parent_id"], row["candidate_id"]) for row in candidate_contract}
            )
            == 144,
            "candidate_contract_requires_old_branch_records": False,
            "fixed_probe_requires_old_branch_records": False,
            "old_branch_scientific_records_read_by_this_auditor": 0,
        },
    }
    write("P1_T5_R3_OUTCOME_LEAK_ROOT_CAUSE.json", root_cause, "audit_sha256")

    correction = {
        "schema_version": "c3g_p1_t5_r3_bounded_self_correction_v1",
        "status": "P1_T5_R3_BOUNDED_SELF_CORRECTION_FROZEN",
        "classes": {
            "A": {
                "name": "Pre-execution Engineering Recoverable",
                "maximum_minimal_repairs": 2,
                "formal_execution_allowed": False,
                "required_checks": ["targeted_tests", "full_tests", "diff_check"],
            },
            "B": {
                "name": "Infrastructure Execution Block",
                "action": "immediate_stop_lock_prefix_no_retry_wait_authorization",
            },
            "C": {
                "name": "Scientific-Boundary Violation",
                "action": "immediate_stop_invalidate_no_same_session_continuation",
            },
            "D": {
                "name": "Scientific Negative Result",
                "action": "continue_full_matrix_without_method_change",
            },
        },
        "current_engineering_events": [
            {
                "event": "jsonl_schema_probe_expression_error",
                "class": "A",
                "repair_count": 1,
                "targeted_recheck": "PASS",
            },
            {
                "event": "blind_service_source_schema_not_sanitized",
                "class": "A",
                "repair_count": 2,
                "disposition": "replace_with_derived_pre_result_fixed_probe_authority",
            },
        ],
        "automatic_formal_experiment_entry": False,
    }
    write(
        "P1_T5_R3_BOUNDED_SELF_CORRECTION_FRAMEWORK.json",
        correction,
        "framework_sha256",
    )


if __name__ == "__main__":
    main()
