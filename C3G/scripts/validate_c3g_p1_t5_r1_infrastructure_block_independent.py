#!/usr/bin/env python3
"""Independently validate the R1 hard stop and preserved 65-branch prefix."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
EXEC = P1 / "p1_t5_v3_k8_recovery_execution"
STATUS = P1 / "P1_T5_R1_FORMAL_EXECUTION_STATUS.json"
OUTPUT = P1 / "P1_T5_R1_INFRASTRUCTURE_BLOCK_INDEPENDENT_VALIDATION.json"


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
        raise SystemExit("P1_T5_R1_BLOCK_VALIDATION_NOT_FRESH")
    status = json.loads(STATUS.read_text())
    failure_path = EXEC / "P1_T5_V3_FAILURE_LOCK.json"
    failure = json.loads(failure_path.read_text())
    order = [
        json.loads(line)
        for line in (
            P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"
        ).read_text().splitlines()
        if line.strip()
    ]
    completed = int(failure["completed_prefix_branches"])
    expected_log = [
        f"branch_complete={index + 1}/432 branch={row['branch_id']}"
        for index, row in enumerate(order[:completed])
    ]
    actual_log = (EXEC / "P1_T5_V3_K8_EXECUTION.log").read_text().splitlines()
    manifests = sorted((EXEC / "branches").rglob("branch_manifest.json"))
    manifests_exact = True
    for path in manifests:
        manifest = json.loads(path.read_text())
        manifests_exact &= manifest["manifest_sha256"] == json_sha(
            {
                key: value
                for key, value in manifest.items()
                if key != "manifest_sha256"
            }
        ) and all(
            (path.parent / name).is_file()
            and file_sha(path.parent / name) == digest
            for name, digest in manifest["files_sha256"].items()
        )
    incomplete = list((EXEC / "branches").rglob("*.tmp.failed"))
    forbidden = [
        EXEC / "P1_T5_V3_COMPLETION.json",
        EXEC / "P1_T5_V3_FORMAL_BRANCH_ROWS.jsonl",
        P1 / "P1_T5_R1_COMPLETION_INDEPENDENT_VALIDATION.json",
        P1 / "P1_T5_R1_REALIZED_EQUIVALENCE_AND_KEFF_AUDIT.json",
        P1 / "P1_T5_R1_FROZEN_METRICS.json",
        P1 / "P1_T5_R1_FROZEN_SCIENTIFIC_ROUTE.json",
    ]
    checks = {
        "failure_self_hash": failure["failure_sha256"]
        == json_sha(
            {key: value for key, value in failure.items() if key != "failure_sha256"}
        ),
        "status_self_hash": status["status_sha256"]
        == json_sha(
            {key: value for key, value in status.items() if key != "status_sha256"}
        ),
        "provider_timeout_exact": failure["error_type"]
        == "ExternalPolicyServiceUnavailable"
        and "TimeoutError: timed out" in failure["error"]
        and status["failure_class"] == "provider_identity_timeout",
        "prefix_65_order_exact": completed
        == status["completed_prefix_branches"]
        == 65
        and actual_log == expected_log,
        "prefix_manifests_exact": len(manifests) == 65 and manifests_exact,
        "failure_coordinate_exact": status["failure_coordinate"] == order[65]
        and order[65]["parent_id"] == "P1D4R-08"
        and order[65]["candidate_id"] == 3
        and order[65]["repeat_id"] == 0,
        "incomplete_preserved_excluded": len(incomplete) == 1
        and str(incomplete[0]) == status["incomplete_branch_path"],
        "no_retry_or_reuse": failure["automatic_retry"] is False
        and status["automatic_retry"] is False
        and status["historical_reuse"] == 0
        and status["first_failure_incomplete_reuse"] == 0,
        "no_recovery_outcome_inspection": failure[
            "outcome_inspection_for_recovery"
        ]
        is False
        and status["outcome_inspection_for_recovery"] is False,
        "no_completion_aggregate_or_route": all(not path.exists() for path in forbidden)
        and status["scientific_route_published"] is False,
        "new_authorization_required": status[
            "recovery_requires_new_explicit_authorization"
        ]
        is True,
        "old_first_failure_preserved": (
            P1
            / "p1_t5_v3_k8_execution/branches/oc/row-28/candidate-05/"
            ".repeat-0.c3g-p1-t5-v3.tmp.failed"
        ).is_dir(),
    }
    payload = {
        "schema_version": "c3g_p1_t5_r1_infrastructure_block_validation_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "published_status": status["status"],
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "complete_prefix_branches": 65,
        "automatic_retry": 0,
        "historical_reuse": 0,
        "outcomes_read_for_recovery": 0,
        "source_sha256": {
            "status": file_sha(STATUS),
            "failure_lock": file_sha(failure_path),
            "execution_log": file_sha(EXEC / "P1_T5_V3_K8_EXECUTION.log"),
        },
    }
    payload["validation_sha256"] = json_sha(payload)
    atomic_json(OUTPUT, payload)
    if payload["status"] != "PASS":
        raise SystemExit("P1_T5_R1_INFRASTRUCTURE_BLOCK_VALIDATION_FAIL")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
