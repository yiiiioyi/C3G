#!/usr/bin/env python3
"""Execute 18 reconstruction-only parent checks with no Candidate or provider."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

import numpy as np

from c3g.data.real_fresh_lineage import stable_observation_bytes
from c3g.experiments.c3g_p1_perturbation import (
    PerturbationSpec,
    build_perturbed_adapter,
)
from c3g.experiments.c3g_p1_t5_exact_vector import (
    load_frozen_exact_perturbation_vector,
    validate_runtime_vector,
)
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
T0 = P1 / "P1_T5_R0_RECONSTRUCTION_PREFLIGHT_T0.json"
OUTPUT = P1 / "p1_t5_r0_reconstruction_preflight_v1"
INVENTORY = P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
EXPECTED_TASK = "0c63b5ce16374ff83d2b46f9a06e4406cfb1386927e6288f514e878d80c23dd0"


def atomic_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    t0 = json.loads(T0.read_text())
    if (
        t0["status"] != "P1_T5_R0_RECONSTRUCTION_PREFLIGHT_READY"
        or t0["source_sha256"]["exact_vector_contract"]
        != sha256_file(P1 / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json")
        or t0["source_sha256"]["canonical_loader"]
        != sha256_file(ROOT / "c3g/experiments/c3g_p1_t5_exact_vector.py")
        or OUTPUT.exists()
        or os.environ.get("C3G_DEVICE") != "cpu"
        or os.environ.get("CUDA_VISIBLE_DEVICES") != ""
    ):
        raise SystemExit("P1_T5_R0_RECONSTRUCTION_PREFLIGHT_AUTHORITY_FAIL")
    inventory = [
        json.loads(line) for line in INVENTORY.read_text().splitlines() if line.strip()
    ]
    base_protocol = json.loads(
        (ROOT / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json").read_text()
    )
    OUTPUT.mkdir(parents=True)
    parent_rows = []
    try:
        for item in sorted(inventory, key=lambda row: row["pilot_parent_id"]):
            parent_id = item["pilot_parent_id"]
            frozen = load_frozen_exact_perturbation_vector(
                parent_id,
                expected_magnitude_m=float(item["magnitude_m"]),
            )
            validate_runtime_vector(parent_id, frozen.vector)
            spec = PerturbationSpec(
                perturbation_type=str(item["perturbation_type"]),
                translation_xyz_m=tuple(float(value) for value in frozen.vector),
            )
            adapter = build_perturbed_adapter(
                root=ROOT,
                base_protocol=base_protocol,
                init_row=int(item["canonical_row"]),
                spec=spec,
            )
            try:
                observation = adapter.reset()
                snapshot = adapter.save_state()
                observation_bytes = stable_observation_bytes(observation)
                observation_sha = hashlib.sha256(observation_bytes).hexdigest()
                runtime = adapter._runtime_termination_state()
                parent_dir = OUTPUT / "parents" / parent_id
                parent_dir.mkdir(parents=True)
                np.savez(
                    parent_dir / "closure_payload.npz",
                    **{
                        key: np.asarray(value)
                        for key, value in snapshot.closure.payload.items()
                    },
                )
                np.savez(
                    parent_dir / "observation_arrays.npz",
                    **{
                        key: np.asarray(value)
                        for key, value in observation.items()
                    },
                )
                row = {
                    "schema_version": "c3g_p1_t5_r0_parent_reconstruction_v1",
                    "parent_id": parent_id,
                    "canonical_row": int(item["canonical_row"]),
                    "exact_vector_sha256": frozen.vector_sha256,
                    "exact_vector_file_sha256": frozen.vector_file_sha256,
                    "exact_vector_uint64_bit_patterns": list(
                        frozen.uint64_bit_patterns
                    ),
                    "reconstructed_parent_closure_sha256": snapshot.state_hash,
                    "expected_parent_closure_sha256": frozen.expected_parent_closure_sha256,
                    "reconstructed_parent_observation_sha256": observation_sha,
                    "expected_parent_observation_sha256": frozen.expected_parent_observation_sha256,
                    "task_identity_sha256": adapter.task_definition.identity[
                        "identity_sha256"
                    ]
                    if adapter.task_definition is not None
                    else None,
                    "environment_timestep": int(runtime["environment_step"]),
                    "environment_horizon": int(runtime["environment_horizon"]),
                    "non_terminal": not adapter._episode_done
                    and not bool(runtime["internal_done"]),
                    "closure_payload_sha256": sha256_file(
                        parent_dir / "closure_payload.npz"
                    ),
                    "observation_arrays_sha256": sha256_file(
                        parent_dir / "observation_arrays.npz"
                    ),
                    "candidate_execution": 0,
                    "provider_inference_requests": 0,
                    "continuation_steps": 0,
                    "terminal_rollout_steps": 0,
                    "outcomes_read": 0,
                }
                row["pass"] = (
                    row["reconstructed_parent_closure_sha256"]
                    == row["expected_parent_closure_sha256"]
                    and row["reconstructed_parent_observation_sha256"]
                    == row["expected_parent_observation_sha256"]
                    and row["task_identity_sha256"] == EXPECTED_TASK
                    and row["environment_timestep"] == 20
                    and row["non_terminal"]
                )
                row["row_sha256"] = sha256_json(row)
                atomic_json(parent_dir / "reconstruction_summary.json", row)
                parent_rows.append(row)
                print(
                    json.dumps(
                        {
                            "parent_id": parent_id,
                            "status": "PASS" if row["pass"] else "FAIL",
                        }
                    ),
                    flush=True,
                )
                if not row["pass"]:
                    raise RuntimeError(
                        f"P1_T5_R0_PARENT_RECONSTRUCTION_FAIL:{parent_id}"
                    )
            finally:
                adapter.close()
    except Exception as exc:
        failure = {
            "schema_version": "c3g_p1_t5_r0_preflight_failure_v1",
            "status": "P1_T5_R0_RECONSTRUCTION_PREFLIGHT_BLOCKED",
            "completed_parents": len(parent_rows),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "automatic_retry": False,
            "candidate_execution": 0,
            "provider_inference_requests": 0,
            "outcomes_read": 0,
        }
        failure["failure_sha256"] = sha256_json(failure)
        atomic_json(OUTPUT / "P1_T5_R0_PREFLIGHT_FAILURE_LOCK.json", failure)
        raise
    report = {
        "schema_version": "c3g_p1_t5_r0_reconstruction_preflight_v1",
        "status": "P1_T5_R0_18_PARENT_RECONSTRUCTION_PASS",
        "parents": 18,
        "parents_passed": sum(row["pass"] for row in parent_rows),
        "simulator_environment_constructions": 18,
        "candidate_execution": 0,
        "provider_inference_requests": 0,
        "continuation_steps": 0,
        "terminal_rollout_steps": 0,
        "outcomes_read": 0,
        "formal_k8_branches": 0,
        "automatic_retry": False,
        "parent_summary_sha256": {
            row["parent_id"]: sha256_file(
                OUTPUT / "parents" / row["parent_id"] / "reconstruction_summary.json"
            )
            for row in parent_rows
        },
        "source_sha256": {
            "t0": sha256_file(T0),
            "inventory": sha256_file(INVENTORY),
            "exact_vector_contract": sha256_file(
                P1 / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json"
            ),
            "canonical_loader": sha256_file(
                ROOT / "c3g/experiments/c3g_p1_t5_exact_vector.py"
            ),
            "preflight_runner": sha256_file(Path(__file__)),
            "perturbation_implementation": sha256_file(
                ROOT / "c3g/experiments/c3g_p1_perturbation.py"
            ),
        },
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(OUTPUT / "P1_T5_R0_RECONSTRUCTION_PREFLIGHT_REPORT.json", report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
