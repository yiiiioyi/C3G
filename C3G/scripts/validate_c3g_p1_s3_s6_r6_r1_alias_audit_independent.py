#!/usr/bin/env python3
"""Independent offline validation of the R6-R1 controller alias audit."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
OUT = (
    ROOT
    / "outputs/c3g_p1_task_perturbation_feasibility_v1"
    / "p1_s3_s6_r6_r1_alias_aware_audit_v1"
)
AUDIT = OUT / "P1_S3_S6_R6_R1_ALIAS_AWARE_LAST_WRITER_AUDIT.json"
REPORT = OUT / "P1_S3_S6_R6_R1_ALIAS_AUDIT_INDEPENDENT_VALIDATION.json"
TARGETS = ("ee_ori_mat", "ee_pos", "initial_joint")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if REPORT.exists():
        raise SystemExit("ALIAS_INDEPENDENT_VALIDATION_NOT_FRESH")
    audit = json.loads(AUDIT.read_text(encoding="utf-8"))
    events = audit["assignment_events"]
    field_count = int(audit["controller_payload_field_count"])
    expected_count = 3 * field_count
    derived_indirect = {}
    derived_last = {}
    for target in TARGETS:
        rows = []
        for event in events:
            changed = (
                event["target_state_before"][target]["bytes_sha256"]
                != event["target_state_after"][target]["bytes_sha256"]
            )
            if changed and event["assigned_attribute"] != target:
                rows.append(event)
        derived_indirect[target] = rows
        derived_last[target] = rows[-1] if rows else None

    snapshot_path = ROOT / audit["source_sha256"]["parent_snapshot"]
    # The source entry is a hash rather than a path, so independently resolve the
    # authoritative file from the frozen S3 inventory.
    inventory_path = (
        ROOT
        / "outputs/c3g_p1_task_perturbation_feasibility_v1"
        / "p1_s3_s6_execution_v1/P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
    )
    rows = [
        json.loads(line)
        for line in inventory_path.read_text(encoding="utf-8").splitlines()
        if line
    ]
    parent = next(row for row in rows if row["formal_parent_id"] == "P1S3P-046")
    with np.load(ROOT / parent["parent_closure_file"], allow_pickle=False) as archive:
        frozen_hashes = {
            target: hashlib.sha256(
                np.ascontiguousarray(
                    np.asarray(archive[f"controller/0/{target}"])
                ).tobytes()
            ).hexdigest()
            for target in TARGETS
        }

    alias_pairs = {
        frozenset((row["left"], row["right"])): row
        for row in audit["alias_graph_before_restore"]
    }
    expected_pairs = {
        "ee_ori_mat": "initial_ee_ori_mat",
        "ee_pos": "initial_ee_pos",
        "initial_joint": "joint_pos",
    }
    checks = {
        "audit_identified_status": audit["status"]
        == "P1_S3_S6_R6_R1_ALIAS_AWARE_LAST_WRITER_IDENTIFIED",
        "classification_exact": audit["classification"]
        == "CONTROLLER_NDARRAY_ALIAS_IN_PLACE_RESTORE_OVERWRITE",
        "three_complete_replay_batches": len(events) == expected_count
        and audit["actual_controller_assignment_events"] == expected_count
        and {event["replay_batch"] for event in events} == {1, 2, 3}
        and all(
            sum(event["replay_batch"] == batch for event in events) == field_count
            for batch in (1, 2, 3)
        ),
        "continuous_assignment_indices": [
            event["controller_assignment_index"] for event in events
        ]
        == list(range(1, expected_count + 1)),
        "indirect_sets_recomputed": all(
            [event["controller_assignment_index"] for event in derived_indirect[target]]
            == [
                event["controller_assignment_index"]
                for event in audit["indirect_events_by_target"][target]
            ]
            for target in TARGETS
        ),
        "unique_last_writers_recomputed": all(
            derived_last[target] is not None
            and derived_last[target]["controller_assignment_index"]
            == audit["unique_last_writer_by_target"][target][
                "controller_assignment_index"
            ]
            for target in TARGETS
        ),
        "last_writer_attributes_exact": all(
            derived_last[target]["assigned_attribute"] == expected_pairs[target]
            for target in TARGETS
        ),
        "last_writers_in_final_batch": all(
            derived_last[target]["replay_batch"] == 3 for target in TARGETS
        ),
        "last_writer_alias_flags_true": all(
            derived_last[target]["shares_memory_with_target_before"][target]
            for target in TARGETS
        ),
        "runtime_alias_graph_exact": all(
            frozenset((target, sibling)) in alias_pairs
            and alias_pairs[frozenset((target, sibling))]["same_object"]
            for target, sibling in expected_pairs.items()
        ),
        "direct_assignments_write_payload_bytes": all(
            event["assigned_after"]["bytes_sha256"]
            == event["assigned_payload"]["bytes_sha256"]
            for event in events
        ),
        "direct_target_assignments_write_frozen_bytes": all(
            event["assigned_after"]["bytes_sha256"]
            == frozen_hashes[event["assigned_attribute"]]
            for event in events
            if event["assigned_attribute"] in TARGETS
        ),
        "last_writer_hashes_equal_final_mismatch": all(
            derived_last[target]["target_state_after"][target]["bytes_sha256"]
            == audit["end_target_records"][target]["bytes_sha256"]
            and audit["end_target_records"][target]["bytes_sha256"]
            != frozen_hashes[target]
            for target in TARGETS
        ),
        "causal_chain_exact": audit["causal_chain_exact"] is True,
        "no_probe_error": audit["probe_error"] is None,
        "execution_and_repair_boundaries_zero": audit["formal_rollout_env_steps"]
        == 0
        and audit["provider_inferences"] == 0
        and audit["candidate_executions"] == 0
        and audit["outcome_reads"] == 0
        and audit["restore_repairs"] == 0
        and audit["p1s3p046_formal_revalidations"] == 0
        and audit["parent_preflight_54_runs"] == 0
        and audit["formal_s4_branches"] == 0,
        "single_run_no_retry": audit["simulator_resets"] == 1
        and audit["restore_calls"] == 1
        and audit["automatic_retry"] is False,
    }
    status = (
        "P1_S3_S6_R6_R1_ALIAS_AUDIT_INDEPENDENT_VALIDATION_PASS"
        if all(checks.values())
        else "P1_S3_S6_R6_R1_ALIAS_AUDIT_INDEPENDENT_VALIDATION_FAILED"
    )
    report = {
        "schema_version": "c3g_p1_s3_s6_r6_r1_alias_audit_independent_validation_v1",
        "status": status,
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "independent_classification": (
            "CONTROLLER_NDARRAY_ALIAS_IN_PLACE_RESTORE_OVERWRITE"
            if all(checks.values())
            else "UNRESOLVED"
        ),
        "independent_unique_last_writer": {
            target: {
                "assigned_attribute": derived_last[target]["assigned_attribute"],
                "assignment_index": derived_last[target][
                    "controller_assignment_index"
                ],
                "replay_batch": derived_last[target]["replay_batch"],
            }
            for target in TARGETS
            if derived_last[target] is not None
        },
        "audit_sha256": sha256_file(AUDIT),
        "imports_probe": False,
        "imports_restore": False,
        "imports_formal_runner": False,
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(REPORT, report)
    print(status)
    print(report["independent_classification"])
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
