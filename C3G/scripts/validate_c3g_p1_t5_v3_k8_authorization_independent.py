#!/usr/bin/env python3
"""Independent outcome-blind validation of the one-time authorization lock."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
AUTH = P1 / "P1_T5_V3_K8_EXPLICIT_EXECUTION_AUTHORIZATION.json"
OUTPUT = P1 / "P1_T5_V3_K8_EXPLICIT_EXECUTION_AUTHORIZATION_INDEPENDENT_VALIDATION.json"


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
        raise SystemExit("P1_T5_V3_AUTH_VALIDATION_NOT_FRESH")
    auth = json.loads(AUTH.read_text())
    scope = auth["authorization_scope"]
    expected = {
        "protocol_status_sha256": P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json",
        "protocol_sha256": P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL.json",
        "execution_order_sha256": P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl",
        "inventory_sha256": P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl",
        "candidate_identity_audit_sha256": P1
        / "P1_T5_V3_K8_CANDIDATE_IDENTITY_AUDIT.json",
        "metrics_routes_protocol_sha256": P1
        / "P1_T5_V3_K8_METRICS_AND_ROUTES.json",
        "guarded_runner_sha256": ROOT / "scripts/run_c3g_p1_t5_v3_k8_guarded.py",
        "runner_revision_validation_sha256": P1
        / "P1_T5_V3_K8_RUNNER_REVISION_INDEPENDENT_VALIDATION.json",
    }
    forbidden = [
        "自动重试",
        "Generator 修改",
        "Candidate 修改",
        "Selector/Critic/Opportunity 训练",
        "Calibration 或 Locked",
    ]
    checks = {
        "authorization_self_hash": auth["authorization_sha256"]
        == sha256_json(
            {key: value for key, value in auth.items() if key != "authorization_sha256"}
        ),
        "source_hashes_exact": all(
            auth[field] == sha256_file(path) for field, path in expected.items()
        ),
        "scope_exact": scope["formal_branches"] == 432
        and scope["historical_reuse"] == 0
        and scope["new_branches"] == 432
        and scope["parents"] == 18
        and scope["formal_k"] == 8
        and scope["repeats"] == 3
        and scope["automatic_retry"] is False,
        "forbidden_scope_preserved": all(
            scope[key] is False
            for key in [
                "generator_mutation",
                "candidate_mutation",
                "selector_critic_opportunity_training",
                "calibration_or_locked",
            ]
        )
        and all(term in auth["user_authorization_exact_text"] for term in forbidden),
        "service_identity_exact": auth[
            "expected_frozen_service_identity_sha256"
        ]
        == "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64",
        "fresh_output_locked": auth["fresh_formal_output_confirmed_before_publication"]
        is True
        and auth["fresh_formal_output_path"]
        == str(P1 / "p1_t5_v3_k8_execution")
        and not (P1 / "p1_t5_v3_k8_execution").exists(),
        "zero_prepublication_execution": all(
            value == 0 for value in auth["publication_counters"].values()
        ),
        "automatic_retry_false": auth["automatic_retry"] is False,
    }
    payload = {
        "schema_version": "c3g_p1_t5_v3_authorization_validation_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "source_sha256": {"authorization": sha256_file(AUTH)},
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_requests": 0,
        "formal_k8_branches_executed": 0,
        "k8_outcomes_read": 0,
    }
    payload["validation_sha256"] = sha256_json(payload)
    atomic_json(OUTPUT, payload)
    if payload["status"] != "PASS":
        raise SystemExit("P1_T5_V3_AUTHORIZATION_VALIDATION_FAIL")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
