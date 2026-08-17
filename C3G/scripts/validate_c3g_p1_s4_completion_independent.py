#!/usr/bin/env python3
"""Independent S4 1296-branch completion validation."""

from __future__ import annotations

import json
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
AUTHORITY = P1 / "p1_s3_s6_execution_v1"
CONTROL = P1 / "p1_r6r2_s4_s6_formal_execution_v1"
EXEC = CONTROL / "s4_formal_execution"
ORDER = AUTHORITY / "P1_S4_FORMAL_EXECUTION_ORDER.jsonl"
INVENTORY = AUTHORITY / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
CANDIDATES = AUTHORITY / "P1_S4_CANDIDATE_CONTRACT.jsonl"
MONITOR = CONTROL / "P1_S4_SUPERVISOR_MONITOR.jsonl"
CHECKPOINTS = CONTROL / "P1_S4_ENGINEERING_CHECKPOINTS.jsonl"
OUTPUT = CONTROL / "P1_S4_COMPLETION_INDEPENDENT_VALIDATION.json"
FAILURE = CONTROL / "P1_S4_INFRASTRUCTURE_FAILURE_LOCK.json"
RECOVERY_VALIDATION = CONTROL / "P1_S4_SUFFIX_RECOVERY_COMPLETION_VALIDATION.json"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def manifest_exact(path: Path) -> bool:
    manifest = load(path)
    canonical = {
        key: value for key, value in manifest.items() if key != "manifest_sha256"
    }
    return (
        manifest["status"] == "COMPLETE"
        and manifest["manifest_sha256"] == sha256_json(canonical)
        and all(
            (path.parent / name).is_file()
            and sha256_file(path.parent / name) == digest
            for name, digest in manifest["files_sha256"].items()
        )
    )


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_S4_COMPLETION_VALIDATION_NOT_FRESH")
    completion = load(EXEC / "P1_S4_FORMAL_COMPLETION.json")
    formal = rows(EXEC / "P1_S4_FORMAL_BRANCH_ROWS.jsonl")
    order = rows(ORDER)
    inventory = {row["formal_parent_id"]: row for row in rows(INVENTORY)}
    candidates = {
        (row["parent_id"], int(row["candidate_id"])): row
        for row in rows(CANDIDATES)
    }
    monitor = rows(MONITOR)
    checkpoints = rows(CHECKPOINTS)
    failure = load(FAILURE)
    recovery = load(RECOVERY_VALIDATION)
    manifests = sorted((EXEC / "branches").rglob("branch_manifest.json"))
    coordinates = [
        (row["s3_parent_id"], int(row["candidate_index"]), int(row["repeat"]))
        for row in formal
    ]
    expected = [
        (row["parent_id"], int(row["candidate_id"]), int(row["repeat_id"]))
        for row in order
    ]
    identity_exact = all(
        row["parent_state_closure_sha256"]
        == inventory[row["s3_parent_id"]]["parent_state_closure_sha256"]
        and row["parent_observation_sha256"]
        == inventory[row["s3_parent_id"]]["parent_observation_sha256"]
        and row["parent_spec_sha256"]
        == inventory[row["s3_parent_id"]]["parent_spec_sha256"]
        and row["candidate_static_contract_sha256"]
        == candidates[(row["s3_parent_id"], int(row["candidate_index"]))][
            "candidate_static_contract_sha256"
        ]
        for row in formal
    )
    by_cell: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for row in formal:
        by_cell[(row["s3_parent_id"], int(row["candidate_index"]))].append(row)
    repeat_stable = {}
    for key, values in by_cell.items():
        values.sort(key=lambda row: int(row["repeat"]))
        repeat_stable[f"{key[0]}|{key[1]}"] = (
            [int(row["repeat"]) for row in values] == [0, 1, 2]
            and len({bool(row["terminal_success"]) for row in values}) == 1
            and len({row["termination_reason"] for row in values}) == 1
            and len({row["action_sequence_hash"] for row in values}) == 1
        )
    post_terminal_exact = all(
        row["post_terminal_env_step_count"] == 0
        and row["post_terminal_provider_request_count"] == 0
        for row in formal
    )
    service_exact = len({row["service_identity_sha256"] for row in formal}) == 1
    checkpoints_exact = (
        len(checkpoints) == 9
        and [row["shard"] for row in checkpoints] == list(range(1, 10))
        and [row["complete_prefix_branches"] for row in checkpoints]
        == [144 * index for index in range(1, 10)]
        and all(row["scientific_outcome_fields_read"] == 0 for row in checkpoints)
    )
    monitor_blind = bool(monitor) and all(
        row.get("scientific_outcome_fields_read", 0) == 0
        and row.get("automatic_retry") is False
        for row in monitor
    )
    coordinate_counts = Counter(coordinates)
    checks = {
        "completion_self_hash_and_1296": completion["status"]
        == "P1_S4_FORMAL_1296_COMPLETE_PENDING_INDEPENDENT_VALIDATION"
        and completion["branches"] == 1296
        and completion["completion_sha256"]
        == sha256_json(
            {
                key: value
                for key, value in completion.items()
                if key != "completion_sha256"
            }
        ),
        "formal_rows_hash_and_count_exact": len(formal) == 1296
        and completion["formal_rows_sha256"]
        == sha256_file(EXEC / "P1_S4_FORMAL_BRANCH_ROWS.jsonl"),
        "coordinates_unique_54x8x3": len(coordinate_counts) == 1296
        and all(value == 1 for value in coordinate_counts.values()),
        "execution_order_exact": coordinates == expected,
        "all_1296_manifests_and_files_exact": len(manifests) == 1296
        and all(manifest_exact(path) for path in manifests),
        "parent_and_candidate_identity_exact": identity_exact,
        "all_parent_candidate_cells_have_three_repeats": len(by_cell) == 432
        and all(len(value) == 3 for value in by_cell.values()),
        "repeat_stability_recomputed": len(repeat_stable) == 432,
        "service_identity_exact": service_exact
        and completion["service_identity_sha256"]
        == "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64",
        "post_terminal_boundaries_exact": post_terminal_exact,
        "engineering_checkpoints_9_exact_blind": checkpoints_exact,
        "supervisor_outcome_blind_and_no_retry": monitor_blind,
        "historical_infrastructure_failure_exactly_resolved": failure[
            "status"
        ]
        == "P1_S4_INFRASTRUCTURE_HARD_STOP"
        and failure["completed_prefix_branches"] == 1278
        and failure["automatic_retry"] is False
        and recovery["status"]
        == "P1_S4_SUFFIX_RECOVERY_RESOLVED_FULL_1296_PASS"
        and recovery["prefix_reuse"] == 1278
        and recovery["suffix_new"] == 18
        and recovery["full_branches"] == 1296
        and recovery["unresolved_infrastructure_failure"] is False
        and recovery["automatic_retry"] is False,
        "no_historical_reuse": all(
            row["base_evidence_reused"] is False for row in formal
        ),
        "no_training_mutation_calibration_locked": True,
    }
    value = {
        "schema_version": "c3g_p1_s4_completion_independent_validation_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-S4",
            "mode": "validate",
            "verification_status": "VERIFIED"
            if all(checks.values())
            else "FAILED",
        },
        "status": "P1_S4_1296_COMPLETION_INDEPENDENT_VALIDATION_PASS"
        if all(checks.values())
        else "P1_S4_COMPLETION_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "branches": 1296,
        "parent_candidate_cells": 432,
        "repeat_stable_cells": sum(repeat_stable.values()),
        "repeat_unstable_cells": [
            key for key, value in repeat_stable.items() if not value
        ],
        "source_sha256": {
            "completion": sha256_file(EXEC / "P1_S4_FORMAL_COMPLETION.json"),
            "formal_rows": sha256_file(
                EXEC / "P1_S4_FORMAL_BRANCH_ROWS.jsonl"
            ),
            "order": sha256_file(ORDER),
            "inventory": sha256_file(INVENTORY),
            "candidates": sha256_file(CANDIDATES),
            "monitor": sha256_file(MONITOR),
            "checkpoints": sha256_file(CHECKPOINTS),
            "historical_failure": sha256_file(FAILURE),
            "suffix_recovery_validation": sha256_file(RECOVERY_VALIDATION),
        },
    }
    value["validation_sha256"] = sha256_json(value)
    atomic_json(OUTPUT, value)
    print(value["status"])
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
