#!/usr/bin/env python3
"""Publish the user's one-time R1 formal recovery authorization."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUTPUT = P1 / "P1_T5_V3_K8_RECOVERY_EXPLICIT_EXECUTION_AUTHORIZATION.json"
RECOVERY_OUTPUT = P1 / "p1_t5_v3_k8_recovery_execution"
EXPECTED_SERVICE = (
    "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
)


def atomic_json(path: Path, payload: dict) -> None:
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        json.dump(payload, handle, indent=2, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUTPUT.exists() or RECOVERY_OUTPUT.exists():
        raise SystemExit("P1_T5_R1_AUTHORIZATION_OR_OUTPUT_NOT_FRESH")
    protocol = P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL.json"
    status = P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json"
    inventory = P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
    order = P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"
    runner = ROOT / "scripts/run_c3g_p1_t5_v3_k8_guarded.py"
    contract = P1 / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json"
    loader = ROOT / "c3g/experiments/c3g_p1_t5_exact_vector.py"
    r0_final = P1 / "P1_T5_R0_FINAL_INDEPENDENT_VALIDATION.json"
    metrics_routes = P1 / "P1_T5_V3_K8_METRICS_AND_ROUTES.json"
    payload = {
        "schema_version": "c3g_p1_t5_r1_recovery_authorization_v1",
        "status": "P1_T5_V3_K8_RECOVERY_EXPLICIT_EXECUTION_AUTHORIZED_ONCE",
        "user_authorization": (
            "从全新 recovery output 目录，使用 R0 已重新冻结的 exact-vector "
            "contract、canonical loader、guarded runner 和原 execution order，"
            "单次执行完整 18 V3 parents × 8 arms × 3 repeats = 432 formal branches；"
            "允许 completion validation、realized K_eff、frozen metrics、frozen "
            "route 和 post-publication audit；禁止历史复用、首次 incomplete 复用、"
            "自动 retry 及任何 vector/range/Candidate/fraction/K2/metrics/threshold/"
            "precedence/model/training/Calibration/Locked 修改。"
        ),
        "authorization_scope": {
            "parents": 18,
            "formal_k": 8,
            "repeats": 3,
            "formal_branches": 432,
            "new_branches": 432,
            "historical_reuse": 0,
            "first_failure_incomplete_reuse": 0,
            "automatic_retry": False,
        },
        "protocol_sha256": sha256_file(protocol),
        "protocol_status_sha256": sha256_file(status),
        "inventory_sha256": sha256_file(inventory),
        "execution_order_sha256": sha256_file(order),
        "guarded_runner_sha256": sha256_file(runner),
        "exact_vector_contract_sha256": sha256_file(contract),
        "canonical_loader_sha256": sha256_file(loader),
        "r0_final_validation_sha256": sha256_file(r0_final),
        "metrics_routes_sha256": sha256_file(metrics_routes),
        "expected_frozen_service_identity_sha256": EXPECTED_SERVICE,
        "fresh_recovery_output_path": str(RECOVERY_OUTPUT),
        "fresh_recovery_output_confirmed": not RECOVERY_OUTPUT.exists(),
        "automatic_retry": False,
        "forbidden_mutations": {
            "exact_vectors": 0,
            "perturbation_range": 0,
            "candidate_mapping": 0,
            "fraction": 0,
            "k2_portfolio": 0,
            "metrics_thresholds_precedence": 0,
            "selector_critic_opportunity_training": 0,
            "generator": 0,
            "calibration_locked": 0,
        },
        "publication_counters": {
            "formal_branches": 0,
            "candidate_execution": 0,
            "provider_inference_requests": 0,
            "outcomes_read": 0,
            "automatic_retries": 0,
        },
    }
    payload["authorization_sha256"] = sha256_json(payload)
    atomic_json(OUTPUT, payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
