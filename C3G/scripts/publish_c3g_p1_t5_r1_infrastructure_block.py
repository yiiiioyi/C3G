#!/usr/bin/env python3
"""Publish the R1 provider-timeout hard-stop without inspecting outcomes."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
EXEC = P1 / "p1_t5_v3_k8_recovery_execution"
FAILURE = EXEC / "P1_T5_V3_FAILURE_LOCK.json"
OUTPUT = P1 / "P1_T5_R1_FORMAL_EXECUTION_STATUS.json"


def canonical(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode()


def json_sha(value: object) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def file_sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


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
        raise SystemExit("P1_T5_R1_EXECUTION_STATUS_NOT_FRESH")
    failure = json.loads(FAILURE.read_text())
    order = [
        json.loads(line)
        for line in (
            P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"
        ).read_text().splitlines()
        if line.strip()
    ]
    completed = int(failure["completed_prefix_branches"])
    log_lines = (EXEC / "P1_T5_V3_K8_EXECUTION.log").read_text().splitlines()
    expected_prefix = [
        f"branch_complete={index + 1}/432 branch={row['branch_id']}"
        for index, row in enumerate(order[:completed])
    ]
    manifests = list((EXEC / "branches").rglob("branch_manifest.json"))
    incomplete = list((EXEC / "branches").rglob("*.tmp.failed"))
    post_outputs = [
        P1 / "P1_T5_R1_COMPLETION_INDEPENDENT_VALIDATION.json",
        P1 / "P1_T5_R1_REALIZED_EQUIVALENCE_AND_KEFF_AUDIT.json",
        P1 / "P1_T5_R1_FROZEN_METRICS.json",
        P1 / "P1_T5_R1_FROZEN_SCIENTIFIC_ROUTE.json",
    ]
    payload = {
        "schema_version": "c3g_p1_t5_r1_formal_execution_status_v1",
        "status": "P1_T5_V3_K8_INFRASTRUCTURE_BLOCKED",
        "failure_class": "provider_identity_timeout",
        "failure_error_type": failure["error_type"],
        "failure_message": failure["error"],
        "completed_prefix_branches": completed,
        "completed_prefix_order_exact": log_lines == expected_prefix,
        "failure_coordinate": order[completed],
        "complete_manifest_count": len(manifests),
        "incomplete_branch_count": len(incomplete),
        "incomplete_branch_path": str(incomplete[0]) if incomplete else None,
        "incomplete_branch_preserved_and_excluded": len(incomplete) == 1,
        "historical_reuse": 0,
        "first_failure_incomplete_reuse": 0,
        "automatic_retry": False,
        "outcome_inspection_for_recovery": False,
        "completion_validation_generated": False,
        "realized_equivalence_audit_generated": False,
        "metrics_aggregate_generated": False,
        "scientific_route_published": False,
        "post_processing_outputs_absent": all(
            not path.exists() for path in post_outputs
        ),
        "recovery_requires_new_explicit_authorization": True,
        "source_sha256": {
            "failure_lock": file_sha(FAILURE),
            "execution_log": file_sha(EXEC / "P1_T5_V3_K8_EXECUTION.log"),
            "order": file_sha(P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"),
            "authorization": file_sha(
                P1 / "P1_T5_V3_K8_RECOVERY_EXPLICIT_EXECUTION_AUTHORIZATION.json"
            ),
            "r1_t0": file_sha(P1 / "P1_T5_R1_RECOVERY_EXECUTION_T0.json"),
            "r1_t0_validation": file_sha(
                P1 / "P1_T5_R1_RECOVERY_EXECUTION_T0_INDEPENDENT_VALIDATION.json"
            ),
            "supervisor_log": file_sha(P1 / "P1_T5_R1_SUPERVISOR.log"),
        },
    }
    payload["status_sha256"] = json_sha(payload)
    atomic_json(OUTPUT, payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
