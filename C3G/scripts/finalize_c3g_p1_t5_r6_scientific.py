#!/usr/bin/env python3
"""Run the frozen realized-K, metrics, and route implementations for R6."""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json
from scripts import aggregate_c3g_p1_t5_r1_frozen_metrics as aggregate
from scripts import audit_c3g_p1_t5_r1_realized_equivalence as realized
from scripts import publish_c3g_p1_t5_r1_frozen_route as publish


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
EXEC = P1 / "p1_t5_r6_full_432_execution_v1"
COMPAT = P1 / "p1_t5_r6_compatibility_inputs_v1"
BRANCH_ROWS = P1 / "P1_T5_R6_REALIZED_BRANCH_EQUIVALENCE_ROWS.jsonl"
PARENT_ROWS = P1 / "P1_T5_R6_REALIZED_PARENT_EQUIVALENCE_ROWS.jsonl"
REALIZED_CORE = P1 / "P1_T5_R6_REALIZED_EQUIVALENCE_CORE_AUDIT.json"
REALIZED_OUTPUT = P1 / "P1_T5_R6_REALIZED_EFFECTIVE_K_AUDIT.json"
METRICS_CORE = P1 / "P1_T5_R6_FROZEN_METRICS_CORE.json"
METRICS_OUTPUT = P1 / "P1_T5_R6_FROZEN_METRICS.json"
ROUTE_OUTPUT = P1 / "P1_T5_R6_FROZEN_SCIENTIFIC_ROUTE.json"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def prepare_compat() -> None:
    if COMPAT.exists():
        raise SystemExit("P1_T5_R6_COMPAT_NOT_FRESH")
    COMPAT.mkdir()
    validation = load(P1 / "P1_T5_R6_COMPLETION_INDEPENDENT_VALIDATION.json")
    if validation["status"] != "P1_T5_R6_COMPLETION_VALIDATION_PASS":
        raise SystemExit("P1_T5_R6_COMPLETION_NOT_VALIDATED")
    compat_validation = dict(validation)
    compat_validation["status"] = "P1_T5_V3_K8_COMPLETION_VALIDATION_PASS"
    atomic_json(
        COMPAT / "P1_T5_R1_COMPLETION_INDEPENDENT_VALIDATION.json",
        compat_validation,
    )
    for name in (
        "P1_T5_V3_K8_METRICS_AND_ROUTES.json",
        "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl",
    ):
        shutil.copy2(P1 / name, COMPAT / name)


def main() -> int:
    targets = (
        BRANCH_ROWS,
        PARENT_ROWS,
        REALIZED_CORE,
        REALIZED_OUTPUT,
        METRICS_CORE,
        METRICS_OUTPUT,
        ROUTE_OUTPUT,
    )
    if any(path.exists() for path in targets):
        raise SystemExit("P1_T5_R6_SCIENTIFIC_OUTPUT_NOT_FRESH")
    prepare_compat()
    realized.P1 = COMPAT
    realized.EXEC = EXEC
    realized.BRANCH_ROWS = BRANCH_ROWS
    realized.PARENT_ROWS = PARENT_ROWS
    realized.OUTPUT = REALIZED_CORE
    realized.main()
    realized_core = load(REALIZED_CORE)
    realized_value = {
        "schema_version": "c3g_p1_t5_r6_realized_effective_k_v1",
        "status": "P1_T5_R6_REALIZED_EFFECTIVE_K_AUDIT_PASS"
        if realized_core["status"] == "P1_T5_R1_REALIZED_EQUIVALENCE_AUDIT_PASS"
        else "P1_T5_R6_REALIZED_EFFECTIVE_K_AUDIT_FAIL",
        "formal_k": 8,
        "offline_contract_k_eff": 7,
        "realized_k_eff": {
            "by_parent": realized_core["realized_k_eff_by_parent"],
            "min": realized_core["realized_k_eff_min"],
            "max": realized_core["realized_k_eff_max"],
            "mean": realized_core["realized_k_eff_mean"],
        },
        "duplicate_ratio": realized_core["overall_duplicate_ratio"],
        "candidate_2_7_equivalent_parents": realized_core[
            "candidate_2_7_equivalent_parents"
        ],
        "branches": realized_core["branches"],
        "source_sha256": {
            "core_audit": sha256_file(REALIZED_CORE),
            "branch_rows": sha256_file(BRANCH_ROWS),
            "parent_rows": sha256_file(PARENT_ROWS),
        },
    }
    realized_value["audit_sha256"] = sha256_json(realized_value)
    atomic_json(REALIZED_OUTPUT, realized_value)
    if "PASS" not in realized_value["status"]:
        raise SystemExit(realized_value["status"])

    shutil.copy2(REALIZED_CORE, COMPAT / "P1_T5_R1_REALIZED_EQUIVALENCE_AND_KEFF_AUDIT.json")
    aggregate.P1 = COMPAT
    aggregate.EXEC = EXEC
    aggregate.OUTPUT = METRICS_CORE
    aggregate.main()
    metrics_core = load(METRICS_CORE)
    metrics_value = dict(metrics_core)
    metrics_value["schema_version"] = "c3g_p1_t5_r6_frozen_metrics_v1"
    metrics_value["status"] = "P1_T5_R6_FROZEN_METRICS_COMPLETE"
    metrics_value["formal_k"] = 8
    metrics_value["offline_contract_k_eff"] = 7
    metrics_value["core_metrics_sha256"] = sha256_file(METRICS_CORE)
    metrics_value["metrics_sha256"] = sha256_json(
        {key: value for key, value in metrics_value.items() if key != "metrics_sha256"}
    )
    atomic_json(METRICS_OUTPUT, metrics_value)

    shutil.copy2(METRICS_CORE, COMPAT / "P1_T5_R1_FROZEN_METRICS.json")
    publish.P1 = COMPAT
    publish.OUTPUT = ROUTE_OUTPUT
    publish.main()
    print(load(ROUTE_OUTPUT)["route"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
