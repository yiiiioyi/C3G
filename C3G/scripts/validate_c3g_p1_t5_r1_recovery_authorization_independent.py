#!/usr/bin/env python3
"""Independent static validation of the one-time R1 recovery authorization."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
AUTH = P1 / "P1_T5_V3_K8_RECOVERY_EXPLICIT_EXECUTION_AUTHORIZATION.json"
OUTPUT = P1 / "P1_T5_R1_RECOVERY_AUTHORIZATION_INDEPENDENT_VALIDATION.json"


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
        raise SystemExit("P1_T5_R1_AUTH_VALIDATION_NOT_FRESH")
    auth = json.loads(AUTH.read_text())
    source_paths = {
        "protocol_sha256": P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL.json",
        "protocol_status_sha256": P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json",
        "inventory_sha256": P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl",
        "execution_order_sha256": P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl",
        "guarded_runner_sha256": ROOT / "scripts/run_c3g_p1_t5_v3_k8_guarded.py",
        "exact_vector_contract_sha256": P1
        / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json",
        "canonical_loader_sha256": ROOT
        / "c3g/experiments/c3g_p1_t5_exact_vector.py",
        "r0_final_validation_sha256": P1
        / "P1_T5_R0_FINAL_INDEPENDENT_VALIDATION.json",
        "metrics_routes_sha256": P1 / "P1_T5_V3_K8_METRICS_AND_ROUTES.json",
    }
    scope = auth["authorization_scope"]
    checks = {
        "self_hash": auth["authorization_sha256"]
        == sha256_json(
            {key: value for key, value in auth.items() if key != "authorization_sha256"}
        ),
        "source_hashes_exact": all(
            auth[field] == sha256_file(path) for field, path in source_paths.items()
        ),
        "scope_432_new_zero_reuse": scope
        == {
            "parents": 18,
            "formal_k": 8,
            "repeats": 3,
            "formal_branches": 432,
            "new_branches": 432,
            "historical_reuse": 0,
            "first_failure_incomplete_reuse": 0,
            "automatic_retry": False,
        },
        "order_exact": auth["execution_order_sha256"]
        == "1767adc1407729c901b9242ffba513d44d6dd154d57115fa92b09aad1b21be96",
        "all_mutations_forbidden": all(
            value == 0 for value in auth["forbidden_mutations"].values()
        ),
        "zero_prepublication_counters": all(
            value == 0 for value in auth["publication_counters"].values()
        ),
        "fresh_output": auth["fresh_recovery_output_confirmed"] is True
        and not (P1 / "p1_t5_v3_k8_recovery_execution").exists(),
        "automatic_retry_false": auth["automatic_retry"] is False,
    }
    payload = {
        "schema_version": "c3g_p1_t5_r1_recovery_authorization_validation_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "formal_branches": 0,
        "provider_inference_requests": 0,
        "outcomes_read": 0,
        "source_sha256": {"authorization": sha256_file(AUTH)},
    }
    payload["validation_sha256"] = sha256_json(payload)
    atomic_json(OUTPUT, payload)
    if payload["status"] != "PASS":
        raise SystemExit("P1_T5_R1_AUTHORIZATION_VALIDATION_FAIL")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
