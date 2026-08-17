#!/usr/bin/env python3
"""Audit realized candidate equivalence and effective K after validated completion."""

from __future__ import annotations

import hashlib
import json
import tempfile
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
EXEC = P1 / "p1_t5_v3_k8_recovery_execution"
BRANCH_ROWS = P1 / "P1_T5_R1_REALIZED_BRANCH_EQUIVALENCE_ROWS.jsonl"
PARENT_ROWS = P1 / "P1_T5_R1_REALIZED_PARENT_EQUIVALENCE_ROWS.jsonl"
OUTPUT = P1 / "P1_T5_R1_REALIZED_EQUIVALENCE_AND_KEFF_AUDIT.json"


def canonical(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode()


def json_sha(value: object) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def atomic_json(path: Path, payload: dict) -> None:
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_jsonl(path: Path, payload: list[dict]) -> None:
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        for row in payload:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUTPUT.exists() or BRANCH_ROWS.exists() or PARENT_ROWS.exists():
        raise SystemExit("P1_T5_R1_REALIZED_AUDIT_NOT_FRESH")
    validation_path = P1 / "P1_T5_R1_COMPLETION_INDEPENDENT_VALIDATION.json"
    validation = json.loads(validation_path.read_text())
    if validation["status"] != "P1_T5_V3_K8_COMPLETION_VALIDATION_PASS":
        raise SystemExit("P1_T5_R1_COMPLETION_NOT_VALIDATED")
    branch_rows = []
    for summary_path in sorted((EXEC / "branches").rglob("branch_summary.json")):
        summary = json.loads(summary_path.read_text())
        step_rows = rows(summary_path.parent / "step_rows.jsonl")
        intervention = [
            row["environment_action"]
            for row in step_rows
            if row["phase"] == "family_intervention"
        ]
        state_action = [
            {
                "phase": row["phase"],
                "phase_step": row["phase_step"],
                "environment_action_hash": row["environment_action_hash"],
                "post_step_closure_hash": row["post_step_closure_hash"],
                "post_step_observation_hash": row["post_step_observation_hash"],
            }
            for row in step_rows
        ]
        contact_events = [
            {
                "phase": row["phase"],
                "phase_step": row["phase_step"],
                "gripper_to_bowl_contact": row["evidence"][
                    "gripper_to_bowl_contact"
                ],
                "bowl_grasp_state": row["evidence"]["bowl_grasp_state"],
                "bowl_stable_on_plate_evidence": row["evidence"][
                    "bowl_stable_on_plate_evidence"
                ],
                "drop_slip_event": row["evidence"]["drop_slip_event"],
                "object_attributed_collision_pairs": row["evidence"][
                    "object_attributed_collision_pairs"
                ],
                "maximum_reached_stage": row["evidence"][
                    "maximum_reached_stage"
                ],
            }
            for row in step_rows
        ]
        terminal_identity = {
            "terminal_success": bool(summary["terminal_success"]),
            "termination_reason": summary["termination_reason"],
            "failure_type": summary["failure_type"],
            "maximum_reached_stage": summary["maximum_reached_stage"],
            "final_environment_timestep": summary["final_environment_timestep"],
        }
        realized = {
            "schema_version": "c3g_p1_t5_r1_realized_branch_equivalence_v1",
            "parent_id": summary["v3_parent_id"],
            "candidate_id": int(summary["candidate_index"]),
            "repeat_id": int(summary["repeat"]),
            "realized_full_action_hash": summary["action_sequence_hash"],
            "realized_executed_prefix_hash": json_sha(intervention),
            "state_action_trajectory_hash": json_sha(state_action),
            "contact_event_sequence_hash": json_sha(contact_events),
            "terminal_outcome_identity": terminal_identity,
            "terminal_outcome_identity_sha256": json_sha(terminal_identity),
            "intervention_steps": len(intervention),
            "total_steps": len(step_rows),
        }
        realized["row_sha256"] = json_sha(realized)
        branch_rows.append(realized)
    branch_rows.sort(
        key=lambda row: (row["parent_id"], row["candidate_id"], row["repeat_id"])
    )
    grouped: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for row in branch_rows:
        grouped[(row["parent_id"], row["candidate_id"])].append(row)
    parent_rows = []
    for parent_id in sorted({row["parent_id"] for row in branch_rows}):
        candidate_representatives = {}
        repeat_exact = {}
        for candidate_id in range(8):
            values = grouped[(parent_id, candidate_id)]
            signatures = {
                (
                    row["realized_full_action_hash"],
                    row["realized_executed_prefix_hash"],
                    row["state_action_trajectory_hash"],
                    row["contact_event_sequence_hash"],
                    row["terminal_outcome_identity_sha256"],
                )
                for row in values
            }
            repeat_exact[candidate_id] = len(values) == 3 and len(signatures) == 1
            candidate_representatives[candidate_id] = next(iter(signatures))
        classes: dict[tuple, list[int]] = defaultdict(list)
        for candidate_id, signature in candidate_representatives.items():
            classes[signature].append(candidate_id)
        unique_classes = sorted(
            (sorted(candidate_ids) for candidate_ids in classes.values()),
            key=lambda values: values[0],
        )
        pair_2_7 = (
            candidate_representatives[2] == candidate_representatives[7]
        )
        parent_row = {
            "schema_version": "c3g_p1_t5_r1_realized_parent_equivalence_v1",
            "parent_id": parent_id,
            "formal_k": 8,
            "realized_k_eff": len(unique_classes),
            "duplicate_ratio": (8 - len(unique_classes)) / 8,
            "unique_realized_trajectory_classes": unique_classes,
            "candidate_2_7_realized_equivalent": pair_2_7,
            "all_candidate_repeat_trajectories_exact": all(repeat_exact.values()),
            "candidate_repeat_trajectory_exact": {
                str(key): value for key, value in repeat_exact.items()
            },
        }
        parent_row["row_sha256"] = json_sha(parent_row)
        parent_rows.append(parent_row)
    atomic_jsonl(BRANCH_ROWS, branch_rows)
    atomic_jsonl(PARENT_ROWS, parent_rows)
    audit = {
        "schema_version": "c3g_p1_t5_r1_realized_equivalence_audit_v1",
        "status": "P1_T5_R1_REALIZED_EQUIVALENCE_AUDIT_PASS"
        if len(branch_rows) == 432
        and len(parent_rows) == 18
        and all(row["candidate_2_7_realized_equivalent"] for row in parent_rows)
        and all(
            row["all_candidate_repeat_trajectories_exact"] for row in parent_rows
        )
        else "P1_T5_R1_REALIZED_EQUIVALENCE_AUDIT_FAIL",
        "formal_k": 8,
        "parents": 18,
        "branches": len(branch_rows),
        "candidate_2_7_equivalent_parents": sum(
            row["candidate_2_7_realized_equivalent"] for row in parent_rows
        ),
        "realized_k_eff_by_parent": {
            row["parent_id"]: row["realized_k_eff"] for row in parent_rows
        },
        "realized_k_eff_min": min(row["realized_k_eff"] for row in parent_rows),
        "realized_k_eff_max": max(row["realized_k_eff"] for row in parent_rows),
        "realized_k_eff_mean": sum(
            row["realized_k_eff"] for row in parent_rows
        )
        / len(parent_rows),
        "overall_duplicate_ratio": sum(
            row["duplicate_ratio"] for row in parent_rows
        )
        / len(parent_rows),
        "formal_branches_reused": 0,
        "automatic_retry": 0,
        "source_sha256": {
            "completion_validation": file_sha(validation_path),
            "branch_rows": file_sha(BRANCH_ROWS),
            "parent_rows": file_sha(PARENT_ROWS),
        },
    }
    audit["audit_sha256"] = json_sha(audit)
    atomic_json(OUTPUT, audit)
    if audit["status"] != "P1_T5_R1_REALIZED_EQUIVALENCE_AUDIT_PASS":
        raise SystemExit("P1_T5_R1_REALIZED_EQUIVALENCE_AUDIT_FAIL")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
