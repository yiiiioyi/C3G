#!/usr/bin/env python3
"""Publish the fail-closed P1-T5 V3 K8 infrastructure-blocked state."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
EXECUTION = P1 / "p1_t5_v3_k8_execution"
FAILURE = EXECUTION / "P1_T5_V3_FAILURE_LOCK.json"
OUTPUT = P1 / "P1_T5_V3_K8_FORMAL_EXECUTION_STATUS.json"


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
        raise SystemExit("P1_T5_V3_FORMAL_EXECUTION_STATUS_NOT_FRESH")
    failure = json.loads(FAILURE.read_text())
    inventory = [
        json.loads(line)
        for line in (
            P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
        ).read_text().splitlines()
        if line.strip()
    ]
    first_order = json.loads(
        (P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl").read_text().splitlines()[0]
    )
    first_parent = next(
        row for row in inventory if row["pilot_parent_id"] == first_order["parent_id"]
    )
    frozen_vector = np.asarray(first_parent["translation_xyz_m"], dtype=np.float64)
    t4_realized_vector = (
        frozen_vector
        / float(np.linalg.norm(frozen_vector))
        * float(first_parent["magnitude_m"])
    )
    failed_temporary = (
        EXECUTION
        / "branches"
        / "oc"
        / f"row-{int(first_parent['canonical_row']):02d}"
        / f"candidate-{int(first_order['candidate_id']):02d}"
        / f".repeat-{int(first_order['repeat_id'])}.c3g-p1-t5-v3.tmp.failed"
    )
    manifests = list((EXECUTION / "branches").rglob("branch_manifest.json"))
    summaries = list((EXECUTION / "branches").rglob("branch_summary.json"))
    payload = {
        "schema_version": "c3g_p1_t5_v3_formal_execution_status_v1",
        "status": "P1_T5_V3_K8_INFRASTRUCTURE_BLOCKED",
        "failure_class": "restore_identity_mismatch",
        "failure_coordinate": first_order,
        "failure_message": failure["error"],
        "completed_prefix_branches": failure["completed_prefix_branches"],
        "complete_formal_branches": len(manifests),
        "incomplete_branch_bundles_excluded": 1,
        "failed_temporary_scene_path": str(failed_temporary),
        "failed_temporary_scene_preserved": failed_temporary.is_dir(),
        "automatic_retry": False,
        "aggregate_generated": False,
        "scientific_route_published": False,
        "recovery_requires_new_explicit_authorization": True,
        "outcome_inspection_for_recovery": False,
        "scientific_outcomes_available": len(summaries),
        "static_first_mismatch_mechanism": {
            "classification": "implementation_restore_contract_mismatch",
            "description": (
                "D4 T4 generated its realized translation by normalizing the "
                "inventory vector and multiplying by magnitude; the formal runner "
                "passed the serialized inventory vector directly."
            ),
            "first_parent_id": first_parent["pilot_parent_id"],
            "serialized_vector_norm_m": float(np.linalg.norm(frozen_vector)),
            "declared_magnitude_m": float(first_parent["magnitude_m"]),
            "vectors_bit_exact": bool(np.array_equal(frozen_vector, t4_realized_vector)),
            "maximum_component_delta_m": float(
                np.max(np.abs(t4_realized_vector - frozen_vector))
            ),
            "causal_status": (
                "deterministic implementation mismatch identified statically; "
                "no recovery simulator rerun performed"
            ),
        },
        "counters": {
            "formal_branches_completed": 0,
            "formal_candidate_steps": 0,
            "provider_inference_requests": 0,
            "k8_outcomes_read_for_recovery": 0,
            "automatic_retries": 0,
            "simulator_environments_created_before_hard_stop": 1,
        },
        "source_sha256": {
            "failure_lock": sha256_file(FAILURE),
            "authorization": sha256_file(
                P1 / "P1_T5_V3_K8_EXPLICIT_EXECUTION_AUTHORIZATION.json"
            ),
            "execution_t0": sha256_file(P1 / "P1_T5_V3_K8_EXECUTION_T0.json"),
            "execution_t0_validation": sha256_file(
                P1 / "P1_T5_V3_K8_EXECUTION_T0_INDEPENDENT_VALIDATION.json"
            ),
            "formal_launch_log": sha256_file(P1 / "P1_T5_V3_K8_FORMAL_LAUNCH.log"),
            "inventory": sha256_file(
                P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
            ),
            "execution_order": sha256_file(
                P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"
            ),
            "guarded_runner": sha256_file(
                ROOT / "scripts/run_c3g_p1_t5_v3_k8_guarded.py"
            ),
            "d4_probe_helper": sha256_file(
                ROOT / "scripts/run_c3g_p1_t4_d4_bounded_bisection.py"
            ),
        },
    }
    payload["status_sha256"] = sha256_json(payload)
    atomic_json(OUTPUT, payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
