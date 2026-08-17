#!/usr/bin/env python3
"""Independently recompute the R6 route from stable branch outcomes."""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json
from scripts import validate_c3g_p1_t5_r1_route_independent as core


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
EXEC = P1 / "p1_t5_r6_full_432_execution_v1"
COMPAT = P1 / "p1_t5_r6_compatibility_inputs_v1"
CORE = P1 / "P1_T5_R6_ROUTE_CORE_INDEPENDENT_VALIDATION.json"
OUTPUT = P1 / "P1_T5_R6_ROUTE_INDEPENDENT_VALIDATION.json"


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if CORE.exists() or OUTPUT.exists():
        raise SystemExit("P1_T5_R6_ROUTE_VALIDATION_NOT_FRESH")
    shutil.copy2(
        P1 / "P1_T5_R6_FROZEN_SCIENTIFIC_ROUTE.json",
        COMPAT / "P1_T5_R1_FROZEN_SCIENTIFIC_ROUTE.json",
    )
    core.P1 = COMPAT
    core.EXEC = EXEC
    core.OUTPUT = CORE
    core.main()
    base = json.loads(CORE.read_text())
    route = json.loads(
        (P1 / "P1_T5_R6_FROZEN_SCIENTIFIC_ROUTE.json").read_text()
    )
    checks = {
        "core_independent_recomputation_pass": base["status"] == "PASS"
        and base["checks_passed"] == base["checks_total"],
        "published_route_exact": base["published_route"] == route["route"],
        "recomputed_route_exact": base["recomputed_route"] == route["route"],
        "route_allowed": route["route"]
        in {
            "P1_FIXED_OR_MINIMAL_PORTFOLIO_SUFFICIENT",
            "P1_PARENT_CONDITIONED_SELECTOR_JUSTIFIED",
            "P1_GENERATOR_EXPANSION_JUSTIFIED",
            "P1_OPPORTUNITY_INSUFFICIENT",
        },
        "no_next_stage": route["next_stage_automatically_started"] is False,
    }
    value = {
        "schema_version": "c3g_p1_t5_r6_route_validation_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "published_route": route["route"],
        "recomputed_route": base["recomputed_route"],
        "recomputed_route_metrics": base["recomputed_route_metrics"],
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "source_sha256": {
            "core_validation": sha256_file(CORE),
            "route": sha256_file(P1 / "P1_T5_R6_FROZEN_SCIENTIFIC_ROUTE.json"),
            "metrics": sha256_file(P1 / "P1_T5_R6_FROZEN_METRICS.json"),
        },
    }
    value["validation_sha256"] = sha256_json(value)
    atomic_json(OUTPUT, value)
    print(value["status"])
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())

