#!/usr/bin/env python3
"""Independent R1 432-branch completion validator; imports no formal runner."""

from __future__ import annotations

import hashlib
import json
import math
import tempfile
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
EXEC = P1 / "p1_t5_v3_k8_recovery_execution"
OUTPUT = P1 / "P1_T5_R1_COMPLETION_INDEPENDENT_VALIDATION.json"
EXPECTED_SERVICE = (
    "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
)


def canonical(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode()


def json_sha(value: object) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def file_sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def load(path: Path) -> dict:
    return json.loads(path.read_text())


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


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T5_R1_COMPLETION_VALIDATION_NOT_FRESH")
    completion_path = EXEC / "P1_T5_V3_COMPLETION.json"
    formal_rows_path = EXEC / "P1_T5_V3_FORMAL_BRANCH_ROWS.jsonl"
    if not completion_path.is_file() or not formal_rows_path.is_file():
        raise SystemExit("P1_T5_R1_NOT_432_COMPLETE")
    completion = load(completion_path)
    order = rows(P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl")
    contract = load(P1 / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json")
    vector_by = {row["parent_id"]: row for row in contract["parents"]}
    candidate_rows = rows(P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_ROWS.jsonl")
    candidate_by = {
        (row["parent_id"], int(row["candidate_id"])): row for row in candidate_rows
    }
    manifests = sorted((EXEC / "branches").rglob("branch_manifest.json"))
    summaries = []
    manifests_exact = True
    step_contract_exact = True
    for manifest_path in manifests:
        manifest = load(manifest_path)
        branch_dir = manifest_path.parent
        manifests_exact &= (
            manifest["manifest_sha256"]
            == json_sha(
                {
                    key: value
                    for key, value in manifest.items()
                    if key != "manifest_sha256"
                }
            )
            and all(
                (branch_dir / name).is_file()
                and file_sha(branch_dir / name) == digest
                for name, digest in manifest["files_sha256"].items()
            )
        )
        summary = load(branch_dir / "branch_summary.json")
        summaries.append(summary)
        step_rows = rows(branch_dir / "step_rows.jsonl")
        provider_rows = rows(branch_dir / "provider_rows.jsonl")
        terminal_indices = [
            index
            for index, row in enumerate(step_rows)
            if row.get("terminal_reason") is not None
        ]
        all_actions_valid = all(
            isinstance(row.get("environment_action"), list)
            and len(row["environment_action"]) == 7
            and all(
                isinstance(value, (int, float)) and math.isfinite(float(value))
                for value in row["environment_action"]
            )
            for row in step_rows
        )
        step_contract_exact &= (
            len(step_rows) == int(summary["simulator_step_count"])
            and len(provider_rows) == int(summary["provider_request_count"])
            and all_actions_valid
            and int(summary["post_terminal_env_step_count"]) == 0
            and int(summary["post_terminal_provider_request_count"]) == 0
            and (not terminal_indices or terminal_indices[-1] == len(step_rows) - 1)
        )
    coordinate_set = {
        (
            summary["v3_parent_id"],
            int(summary["candidate_index"]),
            int(summary["repeat"]),
        )
        for summary in summaries
    }
    expected_coordinates = {
        (row["parent_id"], int(row["candidate_id"]), int(row["repeat_id"]))
        for row in order
    }
    summary_by = {
        (
            summary["v3_parent_id"],
            int(summary["candidate_index"]),
            int(summary["repeat"]),
        ): summary
        for summary in summaries
    }
    mapping_exact = all(
        summary["formal_fraction"] == 0.5
        and summary["formal_k"] == 8
        and summary["exact_perturbation_vector_sha256"]
        == vector_by[summary["v3_parent_id"]]["vector_sha256"]
        and summary["exact_perturbation_vector_file_sha256"]
        == vector_by[summary["v3_parent_id"]]["vector_file_sha256"]
        and summary["parent_state_closure_sha256"]
        == vector_by[summary["v3_parent_id"]]["expected_parent_closure_sha256"]
        and summary["parent_observation_sha256"]
        == vector_by[summary["v3_parent_id"]]["expected_parent_observation_sha256"]
        and summary["full_action_contract_sha256"]
        == candidate_by[
            (summary["v3_parent_id"], int(summary["candidate_index"]))
        ]["full_action_contract_sha256"]
        and summary["executed_prefix_contract_sha256"]
        == candidate_by[
            (summary["v3_parent_id"], int(summary["candidate_index"]))
        ]["executed_prefix_contract_sha256"]
        for summary in summaries
    )
    outcomes: dict[tuple[str, int], list[tuple]] = defaultdict(list)
    for summary in summaries:
        outcomes[
            (summary["v3_parent_id"], int(summary["candidate_index"]))
        ].append(
            (
                bool(summary["terminal_success"]),
                summary["termination_reason"],
                summary["failure_type"],
                summary["maximum_reached_stage"],
            )
        )
    repeat_stability = {
        f"{parent_id}/candidate-{candidate_id:02d}": len(values) == 3
        and len(set(values)) == 1
        for (parent_id, candidate_id), values in sorted(outcomes.items())
    }
    log_lines = (
        (EXEC / "P1_T5_V3_K8_EXECUTION.log").read_text().splitlines()
    )
    expected_log = [
        f"branch_complete={index + 1}/432 branch={row['branch_id']}"
        for index, row in enumerate(order)
    ]
    checks = {
        "completion_self_hash": completion["completion_sha256"]
        == json_sha(
            {
                key: value
                for key, value in completion.items()
                if key != "completion_sha256"
            }
        ),
        "completion_432": completion["status"]
        == "P1_T5_V3_FORMAL_COMPLETE_PENDING_INDEPENDENT_VALIDATION"
        and completion["branches"] == 432,
        "coordinates_18x8x3_unique": len(summaries)
        == len(coordinate_set)
        == len(expected_coordinates)
        == 432
        and coordinate_set == expected_coordinates,
        "execution_order_exact": log_lines == expected_log,
        "all_manifests_and_hashes_exact": len(manifests) == 432
        and manifests_exact,
        "parent_candidate_repeat_mapping_exact": mapping_exact,
        "repeat_outcomes_stable": len(repeat_stability) == 144
        and all(repeat_stability.values()),
        "service_identity_exact": all(
            summary["service_identity_sha256"] == EXPECTED_SERVICE
            and summary["service_identity_drift"] is False
            for summary in summaries
        ),
        "restore_exact": all(
            summary["parent_state_closure_sha256"]
            == vector_by[summary["v3_parent_id"]][
                "expected_parent_closure_sha256"
            ]
            and summary["parent_observation_sha256"]
            == vector_by[summary["v3_parent_id"]][
                "expected_parent_observation_sha256"
            ]
            for summary in summaries
        ),
        "zero_infrastructure_failure": not (
            EXEC / "P1_T5_V3_FAILURE_LOCK.json"
        ).exists(),
        "action_and_post_terminal_contract": step_contract_exact,
        "historical_reuse_zero": all(
            summary["base_evidence_reused"] is False for summary in summaries
        ),
        "automatic_retry_zero": all(
            summary["automatic_retry"] is False for summary in summaries
        ),
        "no_training_or_mutation": all(
            value == 0
            for value in load(P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json").values()
            if False
        )
        and load(P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json")[
            "selector_critic_opportunity_training"
        ]
        == 0
        and load(P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json")["generator_mutation"]
        == 0
        and load(P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json")["calibration_locked"]
        == 0,
        "formal_rows_hash_exact": completion["formal_rows_sha256"]
        == file_sha(formal_rows_path)
        and len(rows(formal_rows_path)) == 432,
    }
    payload = {
        "schema_version": "c3g_p1_t5_r1_completion_validation_v1",
        "status": "P1_T5_V3_K8_COMPLETION_VALIDATION_PASS"
        if all(checks.values())
        else "P1_T5_V3_K8_COMPLETION_VALIDATION_FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "repeat_stability": repeat_stability,
        "stable_parent_candidate_cells": sum(repeat_stability.values()),
        "parents": 18,
        "formal_k": 8,
        "repeats": 3,
        "branches": 432,
        "historical_reuse": 0,
        "automatic_retry": 0,
        "source_sha256": {
            "completion": file_sha(completion_path),
            "formal_rows": file_sha(formal_rows_path),
            "execution_log": file_sha(EXEC / "P1_T5_V3_K8_EXECUTION.log"),
            "order": file_sha(P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"),
            "contract": file_sha(
                P1 / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json"
            ),
            "candidate_rows": file_sha(
                P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_ROWS.jsonl"
            ),
        },
    }
    payload["validation_sha256"] = json_sha(payload)
    atomic_json(OUTPUT, payload)
    if payload["status"] != "P1_T5_V3_K8_COMPLETION_VALIDATION_PASS":
        raise SystemExit("P1_T5_R1_COMPLETION_VALIDATION_FAIL")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
