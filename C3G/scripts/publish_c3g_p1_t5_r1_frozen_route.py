#!/usr/bin/env python3
"""Publish exactly one route using the preregistered P1-T5 precedence."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUTPUT = P1 / "P1_T5_R1_FROZEN_SCIENTIFIC_ROUTE.json"


def canonical(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode()


def json_sha(value: object) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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
        raise SystemExit("P1_T5_R1_ROUTE_NOT_FRESH")
    metrics_path = P1 / "P1_T5_R1_FROZEN_METRICS.json"
    protocol_path = P1 / "P1_T5_V3_K8_METRICS_AND_ROUTES.json"
    metrics = json.loads(metrics_path.read_text())
    protocol = json.loads(protocol_path.read_text())
    if (
        metrics["status"] != "P1_T5_R1_FROZEN_METRICS_COMPLETE"
        or metrics["metrics_sha256"]
        != json_sha(
            {key: value for key, value in metrics.items() if key != "metrics_sha256"}
        )
        or protocol["route_precedence"] != metrics["frozen_precedence"]
        or protocol["route_thresholds"] != metrics["frozen_thresholds"]
    ):
        raise SystemExit("P1_T5_R1_ROUTE_AUTHORITY_FAIL")
    value = metrics["route_metrics"]
    conditions = [
        {
            "precedence": 1,
            "route": "P1_OPPORTUNITY_INSUFFICIENT",
            "satisfied": value["oracle_minus_base_pp"] < 8,
        },
        {
            "precedence": 2,
            "route": "P1_GENERATOR_EXPANSION_JUSTIFIED",
            "satisfied": value["stable_all_fail_parents"] >= 2
            and value["stable_all_fail_perturbation_groups"] >= 2,
        },
        {
            "precedence": 3,
            "route": "P1_PARENT_CONDITIONED_SELECTOR_JUSTIFIED",
            "satisfied": value["oracle_minus_strongest_fixed_pp"] >= 8
            and value["stable_candidate_dependent_parents"] >= 6
            and value["candidate_dependent_perturbation_groups"] >= 2
            and value["oracle_minus_k2_pp"] >= 5,
        },
        {
            "precedence": 4,
            "route": "P1_FIXED_OR_MINIMAL_PORTFOLIO_SUFFICIENT",
            "satisfied": min(
                value["oracle_minus_strongest_safe_fixed_pp"],
                value["oracle_minus_k2_pp"],
            )
            <= 5
            and value["selected_baseline_stable_harm_parents"] == 0,
        },
    ]
    chosen = next(
        (row["route"] for row in conditions if row["satisfied"]),
        "P1_ROUTE_CRITERIA_NOT_MET_FAIL_CLOSED",
    )
    payload = {
        "schema_version": "c3g_p1_t5_r1_frozen_route_v1",
        "status": chosen,
        "route": chosen,
        "route_conditions": conditions,
        "route_metrics": value,
        "frozen_precedence": protocol["route_precedence"],
        "frozen_thresholds": protocol["route_thresholds"],
        "manual_route_selection": False,
        "formal_k": 8,
        "realized_k_eff": metrics["realized_k_eff"],
        "duplicate_ratio": metrics["duplicate_ratio"],
        "historical_reuse": 0,
        "automatic_retry": 0,
        "training_or_mutation": 0,
        "next_stage_automatically_started": False,
        "source_sha256": {
            "metrics": file_sha(metrics_path),
            "metrics_routes_protocol": file_sha(protocol_path),
            "completion_validation": file_sha(
                P1 / "P1_T5_R1_COMPLETION_INDEPENDENT_VALIDATION.json"
            ),
            "realized_audit": file_sha(
                P1 / "P1_T5_R1_REALIZED_EQUIVALENCE_AND_KEFF_AUDIT.json"
            ),
        },
    }
    payload["route_sha256"] = json_sha(payload)
    atomic_json(OUTPUT, payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
