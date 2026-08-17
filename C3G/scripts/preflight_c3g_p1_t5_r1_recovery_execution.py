#!/usr/bin/env python3
"""Live R1 recovery execution preflight; performs no policy inference or simulation."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import tempfile
from pathlib import Path

import numpy as np

from c3g.policy.service_preflight import (
    ExternalPolicyServiceClient,
    ExternalPolicyServiceConfig,
)
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUTPUT = P1 / "P1_T5_R1_RECOVERY_EXECUTION_T0.json"
RECOVERY_OUTPUT = P1 / "p1_t5_v3_k8_recovery_execution"
EXPECTED_SERVICE = (
    "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
)


def atomic_json(path: Path, payload: dict) -> None:
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def raw_sha(vector: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(vector).tobytes(order="C")).hexdigest()


def main() -> int:
    if OUTPUT.exists() or RECOVERY_OUTPUT.exists():
        raise SystemExit("P1_T5_R1_T0_OR_RECOVERY_OUTPUT_NOT_FRESH")
    protocol_path = P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL.json"
    status_path = P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json"
    auth_path = P1 / "P1_T5_V3_K8_RECOVERY_EXPLICIT_EXECUTION_AUTHORIZATION.json"
    auth_validation_path = P1 / "P1_T5_R1_RECOVERY_AUTHORIZATION_INDEPENDENT_VALIDATION.json"
    contract_path = P1 / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json"
    recon_path = P1 / "P1_T5_R0_RECONSTRUCTION_INDEPENDENT_VALIDATION.json"
    order_path = P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"
    inventory_path = P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
    runner_path = ROOT / "scripts/run_c3g_p1_t5_v3_k8_guarded.py"
    loader_path = ROOT / "c3g/experiments/c3g_p1_t5_exact_vector.py"
    protocol = json.loads(protocol_path.read_text())
    status = json.loads(status_path.read_text())
    auth = json.loads(auth_path.read_text())
    contract = json.loads(contract_path.read_text())
    recon = json.loads(recon_path.read_text())
    order = [
        json.loads(line) for line in order_path.read_text().splitlines() if line.strip()
    ]
    inventory = [
        json.loads(line)
        for line in inventory_path.read_text().splitlines()
        if line.strip()
    ]
    vector_exact = []
    for record in contract["parents"]:
        path = P1 / record["vector_file"]
        vector = np.load(path, allow_pickle=False)
        vector_exact.append(
            vector.dtype.str == "<f8"
            and vector.shape == (3,)
            and vector.flags.c_contiguous
            and sha256_file(path) == record["vector_file_sha256"]
            and raw_sha(vector) == record["vector_sha256"]
            and [int(value) for value in vector.view(np.uint64)]
            == record["uint64_bit_patterns"]
        )
    runner_source = runner_path.read_text()
    ast.parse(runner_source)
    config = json.loads((ROOT / "configs/external_policy_identity.json").read_text())
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(config))
    health = dict(client.health())
    identity_sha = sha256_json(client.identity().to_dict())
    old_incomplete = (
        P1
        / "p1_t5_v3_k8_execution/branches/oc/row-28/candidate-05/"
        ".repeat-0.c3g-p1-t5-v3.tmp.failed"
    )
    checks = {
        "r0_status_exact": status["status"]
        == "P1_T5_V3_K8_RECOVERY_READY_AWAITING_EXPLICIT_EXECUTION_AUTHORIZATION"
        and json.loads((P1 / "P1_T5_R0_FINAL_INDEPENDENT_VALIDATION.json").read_text())[
            "status"
        ]
        == "PASS",
        "authorization_exact": auth["status"]
        == "P1_T5_V3_K8_RECOVERY_EXPLICIT_EXECUTION_AUTHORIZED_ONCE"
        and auth["authorization_sha256"]
        == sha256_json(
            {key: value for key, value in auth.items() if key != "authorization_sha256"}
        )
        and json.loads(auth_validation_path.read_text())["status"] == "PASS",
        "exact_vectors_18": len(vector_exact) == 18 and all(vector_exact),
        "canonical_loader_unique_entry": "load_frozen_exact_perturbation_vector"
        in runner_source
        and "validate_runtime_vector" in runner_source
        and "PerturbationSpec.from_mapping(item)" not in runner_source
        and 'item["translation_xyz_m"]' not in runner_source,
        "reconstruction_18_pass": recon["status"] == "PASS"
        and recon["parents_independently_recomputed"] == 18,
        "order_exact": sha256_file(order_path)
        == "1767adc1407729c901b9242ffba513d44d6dd154d57115fa92b09aad1b21be96"
        and len(order) == 432,
        "formal_workload_432": protocol["formal_workload"]["branches"] == 432
        and protocol["formal_workload"]["parents"] == 18
        and protocol["formal_workload"]["formal_k"] == 8
        and protocol["formal_workload"]["repeats"] == 3,
        "reuse_zero": protocol["formal_workload"]["exact_reuse_branches"] == 0
        and auth["authorization_scope"]["historical_reuse"] == 0
        and auth["authorization_scope"]["first_failure_incomplete_reuse"] == 0,
        "fresh_output_paths": not RECOVERY_OUTPUT.exists(),
        "service_health_pass": health.get("status") == "healthy"
        and health.get("policy_loaded") is True,
        "service_identity_exact": identity_sha == EXPECTED_SERVICE
        == auth["expected_frozen_service_identity_sha256"],
        "cpu_guard": os.environ.get("C3G_DEVICE") == "cpu"
        and os.environ.get("CUDA_VISIBLE_DEVICES") == "",
        "forbidden_operations_zero": all(
            value == 0 for value in auth["forbidden_mutations"].values()
        ),
        "old_incomplete_preserved_excluded": old_incomplete.is_dir()
        and all(row["branch_id"] != "oc-row-28-candidate-05-repeat-0" for row in order),
        "inventory_exact": len(inventory) == 18
        and sha256_file(inventory_path) == auth["inventory_sha256"],
        "frozen_sources_exact": sha256_file(protocol_path)
        == auth["protocol_sha256"]
        and sha256_file(status_path) == auth["protocol_status_sha256"]
        and sha256_file(runner_path) == auth["guarded_runner_sha256"]
        and sha256_file(loader_path) == auth["canonical_loader_sha256"]
        and sha256_file(contract_path) == auth["exact_vector_contract_sha256"],
    }
    payload = {
        "schema_version": "c3g_p1_t5_r1_recovery_execution_t0_v1",
        "status": "P1_T5_V3_K8_RECOVERY_EXECUTION_READY"
        if all(checks.values())
        else "P1_T5_V3_K8_RECOVERY_EXECUTION_BLOCKED",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "live_service": {
            "health": health,
            "identity_sha256": identity_sha,
            "service_control_requests": 2,
            "provider_inference_requests": 0,
        },
        "workload": {
            "parents": 18,
            "formal_k": 8,
            "repeats": 3,
            "formal_branches": 432,
            "reuse": 0,
        },
        "automatic_retry": False,
        "counters": {
            "formal_branches": 0,
            "candidate_execution": 0,
            "provider_inference_requests": 0,
            "outcomes_read": 0,
            "training_mutation_calibration_locked": 0,
        },
        "source_sha256": {
            "protocol": sha256_file(protocol_path),
            "status": sha256_file(status_path),
            "authorization": sha256_file(auth_path),
            "authorization_validation": sha256_file(auth_validation_path),
            "contract": sha256_file(contract_path),
            "reconstruction_validation": sha256_file(recon_path),
            "order": sha256_file(order_path),
            "inventory": sha256_file(inventory_path),
            "runner": sha256_file(runner_path),
            "loader": sha256_file(loader_path),
        },
    }
    payload["t0_sha256"] = sha256_json(payload)
    atomic_json(OUTPUT, payload)
    if payload["status"] != "P1_T5_V3_K8_RECOVERY_EXECUTION_READY":
        raise SystemExit("P1_T5_R1_RECOVERY_EXECUTION_PREFLIGHT_BLOCKED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
