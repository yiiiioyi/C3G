#!/usr/bin/env python3
"""Independent static validation of the implementation-only runner revision."""

from __future__ import annotations

import ast
import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"


def load(name: str) -> dict:
    return json.loads((P1 / name).read_text())


def atomic_json(path: Path, payload: dict) -> None:
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def without(mapping: dict, *keys: str) -> dict:
    return {key: value for key, value in mapping.items() if key not in keys}


def main() -> int:
    protocol_path = P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL.json"
    status_path = P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json"
    old_protocol_path = P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL_V1_PRE_EXECUTION.json"
    old_status_path = P1 / "P1_T5_V3_K8_PROTOCOL_STATUS_V1_PRE_EXECUTION.json"
    revision_path = P1 / "P1_T5_V3_K8_RUNNER_REVISION.json"
    runner_path = ROOT / "scripts/run_c3g_p1_t5_v3_k8_guarded.py"
    protocol = json.loads(protocol_path.read_text())
    status = json.loads(status_path.read_text())
    old_protocol = json.loads(old_protocol_path.read_text())
    old_status = json.loads(old_status_path.read_text())
    revision = json.loads(revision_path.read_text())
    runner_source = runner_path.read_text()
    compact_runner_source = "".join(runner_source.split())
    ast.parse(runner_source)

    scientific_fields = [
        "branch_contract",
        "candidate_contract",
        "execution_order",
        "formal_workload",
        "inventory",
        "range_version",
    ]
    checks = {
        "old_protocol_preserved": sha256_file(old_protocol_path)
        == "bd3e13861289665834b08eea37631a2172bf78d75a3901584709327956fd524c",
        "old_status_preserved": sha256_file(old_status_path)
        == "6a9f3a92f40d60cf16a7bfac820e30fd6f7dc88cfacdee653b670013426fb69b",
        "protocol_self_hash": protocol["protocol_sha256"]
        == sha256_json(without(protocol, "protocol_sha256")),
        "status_self_hash": status["status_sha256"]
        == sha256_json(without(status, "status_sha256")),
        "revision_self_hash": revision["revision_sha256"]
        == sha256_json(without(revision, "revision_sha256")),
        "scientific_fields_unchanged": all(
            protocol[field] == old_protocol[field] for field in scientific_fields
        ),
        "authorization_still_not_consumed": protocol["authorization"][
            "formal_k8_execution"
        ]
        == "NOT_AUTHORIZED"
        and status["formal_k8_execution"] == "NOT_AUTHORIZED",
        "zero_execution": all(
            status[key] == 0
            for key in [
                "provider_requests",
                "simulator_resets",
                "env_steps",
                "formal_k8_branches_executed",
                "k8_outcomes_read",
            ]
        ),
        "runner_hash_locked": protocol["source_sha256"]["guarded_runner"]
        == sha256_file(runner_path)
        == status["source_sha256"]["guarded_runner"],
        "protocol_file_hash_locked": status["source_sha256"]["formal_protocol"]
        == sha256_file(protocol_path),
        "actual_proof_path_used": 'proof["repeat_summaries"][0]'
        in compact_runner_source
        and 'repeat_proof["parent_state_closure_sha256"]'
        in compact_runner_source
        and 'repeat_proof["parent_observation_sha256"]'
        in compact_runner_source,
        "execution_t0_guard_required": "EXECUTION_T0_VALIDATION" in runner_source
        and "P1_T5_V3_K8_EXECUTION_READY" in runner_source,
        "formal_contract_unchanged": protocol["formal_workload"]
        == {
            "branches": 432,
            "exact_reuse_branches": 0,
            "formal_k": 8,
            "new_simulator_branches": 432,
            "parents": 18,
            "rejected_historical_branches": 72,
            "repeats": 3,
        },
        "prior_authority_preserved": old_status["status"]
        == "P1_T5_V3_K8_PROTOCOL_READY_AWAITING_EXPLICIT_EXECUTION_AUTHORIZATION",
    }
    payload = {
        "schema_version": "c3g_p1_t5_v3_runner_revision_validation_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "scientific_protocol_changed": False,
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_requests": 0,
        "formal_k8_branches_executed": 0,
        "k8_outcomes_read": 0,
        "source_sha256": {
            "old_protocol": sha256_file(old_protocol_path),
            "old_status": sha256_file(old_status_path),
            "protocol": sha256_file(protocol_path),
            "status": sha256_file(status_path),
            "revision": sha256_file(revision_path),
            "guarded_runner": sha256_file(runner_path),
        },
    }
    payload["validation_sha256"] = sha256_json(payload)
    atomic_json(P1 / "P1_T5_V3_K8_RUNNER_REVISION_INDEPENDENT_VALIDATION.json", payload)
    if payload["status"] != "PASS":
        raise SystemExit("P1_T5_V3_RUNNER_REVISION_VALIDATION_FAIL")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
