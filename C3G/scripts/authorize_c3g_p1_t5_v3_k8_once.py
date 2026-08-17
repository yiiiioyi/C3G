#!/usr/bin/env python3
"""Atomically lock the user's one-time P1-T5 V3 K8 authorization."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
ATTACHMENT = Path(
    "/home/yixiuhong/.codex/attachments/"
    "18ca9a51-2b6a-4188-a9a1-4d34f9e4ba0b/pasted-text.txt"
)
OUTPUT = P1 / "P1_T5_V3_K8_EXPLICIT_EXECUTION_AUTHORIZATION.json"
FORMAL_OUTPUT = P1 / "p1_t5_v3_k8_execution"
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
    if OUTPUT.exists() or FORMAL_OUTPUT.exists():
        raise SystemExit("P1_T5_V3_AUTHORIZATION_OR_OUTPUT_NOT_FRESH")
    paths = {
        "protocol_status": P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json",
        "formal_protocol": P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL.json",
        "execution_order": P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl",
        "inventory": P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl",
        "candidate_identity_audit": P1
        / "P1_T5_V3_K8_CANDIDATE_IDENTITY_AUDIT.json",
        "metrics_routes": P1 / "P1_T5_V3_K8_METRICS_AND_ROUTES.json",
        "guarded_runner": ROOT / "scripts/run_c3g_p1_t5_v3_k8_guarded.py",
        "runner_revision_validation": P1
        / "P1_T5_V3_K8_RUNNER_REVISION_INDEPENDENT_VALIDATION.json",
    }
    payload = {
        "schema_version": "c3g_p1_t5_v3_explicit_execution_authorization_v1",
        "status": "P1_T5_V3_K8_EXPLICIT_EXECUTION_AUTHORIZED_ONCE",
        "authorization_scope": {
            "formal_branches": 432,
            "historical_reuse": 0,
            "new_branches": 432,
            "parents": 18,
            "formal_k": 8,
            "repeats": 3,
            "automatic_retry": False,
            "generator_mutation": False,
            "candidate_mutation": False,
            "selector_critic_opportunity_training": False,
            "calibration_or_locked": False,
        },
        "user_authorization_exact_text": ATTACHMENT.read_text(),
        "user_authorization_source_sha256": sha256_file(ATTACHMENT),
        "protocol_status_sha256": sha256_file(paths["protocol_status"]),
        "protocol_sha256": sha256_file(paths["formal_protocol"]),
        "execution_order_sha256": sha256_file(paths["execution_order"]),
        "inventory_sha256": sha256_file(paths["inventory"]),
        "candidate_identity_audit_sha256": sha256_file(
            paths["candidate_identity_audit"]
        ),
        "metrics_routes_protocol_sha256": sha256_file(paths["metrics_routes"]),
        "guarded_runner_sha256": sha256_file(paths["guarded_runner"]),
        "runner_revision_validation_sha256": sha256_file(
            paths["runner_revision_validation"]
        ),
        "expected_frozen_service_identity_sha256": EXPECTED_SERVICE,
        "fresh_formal_output_path": str(FORMAL_OUTPUT),
        "fresh_formal_output_confirmed_before_publication": not FORMAL_OUTPUT.exists(),
        "publication_counters": {
            "simulator_resets": 0,
            "env_steps": 0,
            "provider_requests": 0,
            "formal_k8_branches_executed": 0,
            "k8_outcomes_read": 0,
        },
        "automatic_retry": False,
    }
    payload["authorization_sha256"] = sha256_json(payload)
    atomic_json(OUTPUT, payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
