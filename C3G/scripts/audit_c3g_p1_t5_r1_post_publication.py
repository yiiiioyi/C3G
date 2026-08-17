#!/usr/bin/env python3
"""Read-only post-publication audit and terminal R1 status."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
EXEC = P1 / "p1_t5_v3_k8_recovery_execution"
OUTPUT = P1 / "P1_T5_R1_POST_PUBLICATION_AUDIT.json"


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
        raise SystemExit("P1_T5_R1_POST_AUDIT_NOT_FRESH")
    route_path = P1 / "P1_T5_R1_FROZEN_SCIENTIFIC_ROUTE.json"
    route_validation_path = P1 / "P1_T5_R1_ROUTE_INDEPENDENT_VALIDATION.json"
    completion_path = P1 / "P1_T5_R1_COMPLETION_INDEPENDENT_VALIDATION.json"
    realized_path = P1 / "P1_T5_R1_REALIZED_EQUIVALENCE_AND_KEFF_AUDIT.json"
    metrics_path = P1 / "P1_T5_R1_FROZEN_METRICS.json"
    route = json.loads(route_path.read_text())
    route_validation = json.loads(route_validation_path.read_text())
    completion = json.loads(completion_path.read_text())
    status = json.loads((P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json").read_text())
    manifests = list((EXEC / "branches").rglob("branch_manifest.json"))
    manifest_hashes_exact = True
    for path in manifests:
        manifest = json.loads(path.read_text())
        manifest_hashes_exact &= manifest["manifest_sha256"] == json_sha(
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
    checks = {
        "completion_still_pass": completion["status"]
        == "P1_T5_V3_K8_COMPLETION_VALIDATION_PASS",
        "all_432_manifests_still_exact": len(manifests) == 432
        and manifest_hashes_exact,
        "route_independently_passed": route_validation["status"] == "PASS"
        and route_validation["published_route"] == route["route"],
        "order_unchanged": file_sha(P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl")
        == "1767adc1407729c901b9242ffba513d44d6dd154d57115fa92b09aad1b21be96",
        "old_incomplete_still_preserved": (
            P1
            / "p1_t5_v3_k8_execution/branches/oc/row-28/candidate-05/"
            ".repeat-0.c3g-p1-t5-v3.tmp.failed"
        ).is_dir(),
        "no_failure_lock": not (EXEC / "P1_T5_V3_FAILURE_LOCK.json").exists(),
        "no_training_mutation_calibration_locked": status[
            "selector_critic_opportunity_training"
        ]
        == 0
        and status["generator_mutation"] == 0
        and status["calibration_locked"] == 0,
        "no_next_stage_started": route["next_stage_automatically_started"]
        is False,
        "reuse_and_retry_zero": route["historical_reuse"] == 0
        and route["automatic_retry"] == 0,
    }
    payload = {
        "schema_version": "c3g_p1_t5_r1_post_publication_audit_v1",
        "status": "P1_T5_R1_POST_PUBLICATION_AUDIT_PASS"
        if all(checks.values())
        else "P1_T5_R1_POST_PUBLICATION_AUDIT_FAIL",
        "final_scientific_route": route["route"],
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "formal_branches": 432,
        "historical_reuse": 0,
        "automatic_retry": 0,
        "next_stage_started": False,
        "source_sha256": {
            "completion_validation": file_sha(completion_path),
            "realized_audit": file_sha(realized_path),
            "metrics": file_sha(metrics_path),
            "route": file_sha(route_path),
            "route_validation": file_sha(route_validation_path),
            "completion": file_sha(EXEC / "P1_T5_V3_COMPLETION.json"),
        },
    }
    payload["audit_sha256"] = json_sha(payload)
    atomic_json(OUTPUT, payload)
    if payload["status"] != "P1_T5_R1_POST_PUBLICATION_AUDIT_PASS":
        raise SystemExit("P1_T5_R1_POST_PUBLICATION_AUDIT_FAIL")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
