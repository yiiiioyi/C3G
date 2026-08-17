#!/usr/bin/env python3
"""Independent validation of R1 live execution T0."""

from __future__ import annotations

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


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
T0 = P1 / "P1_T5_R1_RECOVERY_EXECUTION_T0.json"
OUTPUT = P1 / "P1_T5_R1_RECOVERY_EXECUTION_T0_INDEPENDENT_VALIDATION.json"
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
    return hashlib.sha256(path.read_bytes()).hexdigest()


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
        raise SystemExit("P1_T5_R1_T0_VALIDATION_NOT_FRESH")
    t0 = json.loads(T0.read_text())
    contract_path = P1 / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json"
    contract = json.loads(contract_path.read_text())
    vectors_exact = True
    for record in contract["parents"]:
        path = P1 / record["vector_file"]
        vector = np.load(path, allow_pickle=False)
        vectors_exact &= (
            vector.dtype.str == "<f8"
            and vector.shape == (3,)
            and hashlib.sha256(vector.tobytes(order="C")).hexdigest()
            == record["vector_sha256"]
            and [int(value) for value in vector.view(np.uint64)]
            == record["uint64_bit_patterns"]
        )
    config = json.loads((ROOT / "configs/external_policy_identity.json").read_text())
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(config))
    health = dict(client.health())
    identity_sha = json_sha(client.identity().to_dict())
    checks = {
        "t0_self_hash": t0["t0_sha256"]
        == json_sha({key: value for key, value in t0.items() if key != "t0_sha256"}),
        "all_t0_checks_pass": t0["status"]
        == "P1_T5_V3_K8_RECOVERY_EXECUTION_READY"
        and t0["checks_passed"] == t0["checks_total"] == 16
        and all(t0["checks"].values()),
        "vectors_recomputed_exact": len(contract["parents"]) == 18 and vectors_exact,
        "order_hash_exact": t0["source_sha256"]["order"]
        == file_sha(P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl")
        == "1767adc1407729c901b9242ffba513d44d6dd154d57115fa92b09aad1b21be96",
        "live_service_exact": health.get("status") == "healthy"
        and identity_sha == EXPECTED_SERVICE,
        "cpu_guard": os.environ.get("C3G_DEVICE") == "cpu"
        and os.environ.get("CUDA_VISIBLE_DEVICES") == "",
        "fresh_output": not (P1 / "p1_t5_v3_k8_recovery_execution").exists(),
        "zero_execution": all(value == 0 for value in t0["counters"].values()),
        "authorization_hash_exact": t0["source_sha256"]["authorization"]
        == file_sha(P1 / "P1_T5_V3_K8_RECOVERY_EXPLICIT_EXECUTION_AUTHORIZATION.json"),
        "old_incomplete_preserved": (
            P1
            / "p1_t5_v3_k8_execution/branches/oc/row-28/candidate-05/"
            ".repeat-0.c3g-p1-t5-v3.tmp.failed"
        ).is_dir(),
    }
    payload = {
        "schema_version": "c3g_p1_t5_r1_recovery_t0_validation_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "live_service_identity_sha256": identity_sha,
        "service_control_requests": 2,
        "provider_inference_requests": 0,
        "formal_branches": 0,
        "outcomes_read": 0,
        "source_sha256": {"t0": file_sha(T0), "contract": file_sha(contract_path)},
    }
    payload["validation_sha256"] = json_sha(payload)
    atomic_json(OUTPUT, payload)
    if payload["status"] != "PASS":
        raise SystemExit("P1_T5_R1_T0_INDEPENDENT_VALIDATION_FAIL")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
