#!/usr/bin/env python3
"""Publish the implementation-only P1-T5 V3 guarded-runner revision."""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
PROTOCOL = P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL.json"
STATUS = P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json"
OLD_PROTOCOL = P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL_V1_PRE_EXECUTION.json"
OLD_STATUS = P1 / "P1_T5_V3_K8_PROTOCOL_STATUS_V1_PRE_EXECUTION.json"
RUNNER = ROOT / "scripts/run_c3g_p1_t5_v3_k8_guarded.py"

EXPECTED_OLD_PROTOCOL = (
    "bd3e13861289665834b08eea37631a2172bf78d75a3901584709327956fd524c"
)
EXPECTED_OLD_STATUS = (
    "6a9f3a92f40d60cf16a7bfac820e30fd6f7dc88cfacdee653b670013426fb69b"
)


def load(path: Path) -> dict:
    return json.loads(path.read_text())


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
    if sha256_file(PROTOCOL) != EXPECTED_OLD_PROTOCOL:
        raise SystemExit("P1_T5_V3_OLD_PROTOCOL_HASH_DRIFT")
    if sha256_file(STATUS) != EXPECTED_OLD_STATUS:
        raise SystemExit("P1_T5_V3_OLD_STATUS_HASH_DRIFT")
    if OLD_PROTOCOL.exists() or OLD_STATUS.exists():
        raise SystemExit("P1_T5_V3_REVISION_ARCHIVE_NOT_FRESH")
    shutil.copy2(PROTOCOL, OLD_PROTOCOL)
    shutil.copy2(STATUS, OLD_STATUS)

    protocol = load(PROTOCOL)
    protocol["schema_version"] = "c3g_p1_t5_v3_k8_formal_protocol_v2"
    protocol["implementation_revision"] = {
        "revision_id": "P1_T5_V3_GUARDED_RUNNER_R2",
        "class": "implementation_only_pre_execution_repair",
        "reason": (
            "Read D4 parent restore hashes from repeat_summaries[0], their actual "
            "frozen location, and require execution-T0 independent validation."
        ),
        "scientific_protocol_changed": False,
        "candidate_contract_changed": False,
        "execution_order_changed": False,
        "formal_workload_changed": False,
        "prior_protocol_file_sha256": EXPECTED_OLD_PROTOCOL,
        "prior_guarded_runner_sha256": protocol["source_sha256"]["guarded_runner"],
    }
    protocol["source_sha256"]["guarded_runner"] = sha256_file(RUNNER)
    protocol["protocol_sha256"] = sha256_json(
        {key: value for key, value in protocol.items() if key != "protocol_sha256"}
    )
    atomic_json(PROTOCOL, protocol)

    status = load(STATUS)
    status["schema_version"] = "c3g_p1_t5_v3_protocol_status_v2"
    status["source_sha256"]["formal_protocol"] = sha256_file(PROTOCOL)
    status["source_sha256"]["guarded_runner"] = sha256_file(RUNNER)
    status["implementation_revision"] = {
        "revision_id": "P1_T5_V3_GUARDED_RUNNER_R2",
        "scientific_protocol_changed": False,
        "prior_status_file_sha256": EXPECTED_OLD_STATUS,
    }
    status["status_sha256"] = sha256_json(
        {key: value for key, value in status.items() if key != "status_sha256"}
    )
    atomic_json(STATUS, status)

    revision = {
        "schema_version": "c3g_p1_t5_v3_runner_revision_v1",
        "status": "P1_T5_V3_GUARDED_RUNNER_R2_PUBLISHED_PENDING_VALIDATION",
        "revision_id": "P1_T5_V3_GUARDED_RUNNER_R2",
        "scientific_protocol_changed": False,
        "candidate_contract_changed": False,
        "execution_order_changed": False,
        "formal_workload_changed": False,
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_requests": 0,
        "formal_k8_branches_executed": 0,
        "k8_outcomes_read": 0,
        "source_sha256": {
            "old_protocol": sha256_file(OLD_PROTOCOL),
            "old_status": sha256_file(OLD_STATUS),
            "revised_protocol": sha256_file(PROTOCOL),
            "revised_status": sha256_file(STATUS),
            "guarded_runner": sha256_file(RUNNER),
        },
    }
    revision["revision_sha256"] = sha256_json(revision)
    atomic_json(P1 / "P1_T5_V3_K8_RUNNER_REVISION.json", revision)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
