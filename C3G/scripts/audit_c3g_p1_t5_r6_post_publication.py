#!/usr/bin/env python3
"""Read-only R6 post-publication closure audit."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
EXEC = P1 / "p1_t5_r6_full_432_execution_v1"
OUTPUT = P1 / "P1_T5_R6_POST_PUBLICATION_AUDIT.json"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T5_R6_POST_AUDIT_NOT_FRESH")
    completion = load(P1 / "P1_T5_R6_COMPLETION_INDEPENDENT_VALIDATION.json")
    realized = load(P1 / "P1_T5_R6_REALIZED_EFFECTIVE_K_AUDIT.json")
    metrics = load(P1 / "P1_T5_R6_FROZEN_METRICS.json")
    route = load(P1 / "P1_T5_R6_FROZEN_SCIENTIFIC_ROUTE.json")
    route_validation = load(P1 / "P1_T5_R6_ROUTE_INDEPENDENT_VALIDATION.json")
    monitor = [
        json.loads(line)
        for line in (P1 / "P1_T5_R6_SUPERVISOR_MONITOR.jsonl").read_text().splitlines()
        if line
    ]
    checks = {
        "completion_validation_pass": completion["status"]
        == "P1_T5_R6_COMPLETION_VALIDATION_PASS",
        "realized_audit_pass": realized["status"]
        == "P1_T5_R6_REALIZED_EFFECTIVE_K_AUDIT_PASS",
        "metrics_complete": metrics["status"] == "P1_T5_R6_FROZEN_METRICS_COMPLETE",
        "route_independently_recomputed": route_validation["status"] == "PASS"
        and route_validation["published_route"] == route["route"],
        "all_432_manifests_present": len(
            list((EXEC / "branches").rglob("branch_manifest.json"))
        )
        == 432,
        "no_failure_lock": not (EXEC / "P1_T5_V3_FAILURE_LOCK.json").exists(),
        "execution_order_unchanged": sha256_file(
            P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"
        )
        == "1767adc1407729c901b9242ffba513d44d6dd154d57115fa92b09aad1b21be96",
        "supervisor_blind_and_no_retry": all(
            row.get("forbidden_outcome_fields_read", 0) == 0
            and row.get("automatic_retry") is False
            for row in monitor
        ),
        "reuse_zero": route["historical_reuse"] == 0
        and completion["historical_reuse"] == 0,
        "no_next_stage_started": route["next_stage_automatically_started"] is False,
    }
    value = {
        "schema_version": "c3g_p1_t5_r6_post_publication_audit_v1",
        "status": "P1_T5_R6_POST_PUBLICATION_AUDIT_PASS"
        if all(checks.values())
        else "P1_T5_R6_POST_PUBLICATION_AUDIT_FAIL",
        "final_scientific_route": route["route"],
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "formal_branches": 432,
        "historical_reuse": 0,
        "automatic_retry": 0,
        "next_stage_started": False,
        "source_sha256": {
            "completion_validation": sha256_file(
                P1 / "P1_T5_R6_COMPLETION_INDEPENDENT_VALIDATION.json"
            ),
            "realized_audit": sha256_file(
                P1 / "P1_T5_R6_REALIZED_EFFECTIVE_K_AUDIT.json"
            ),
            "metrics": sha256_file(P1 / "P1_T5_R6_FROZEN_METRICS.json"),
            "route": sha256_file(
                P1 / "P1_T5_R6_FROZEN_SCIENTIFIC_ROUTE.json"
            ),
            "route_validation": sha256_file(
                P1 / "P1_T5_R6_ROUTE_INDEPENDENT_VALIDATION.json"
            ),
        },
    }
    value["audit_sha256"] = sha256_json(value)
    atomic_json(OUTPUT, value)
    print(value["status"])
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
