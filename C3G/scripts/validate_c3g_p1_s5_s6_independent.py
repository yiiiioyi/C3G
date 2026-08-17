#!/usr/bin/env python3
"""Independently recompute the S5 gate and validate the published S6 route."""

from __future__ import annotations

import json
import tempfile
from collections import defaultdict
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
AUTHORITY = P1 / "p1_s3_s6_execution_v1"
OUT = P1 / "p1_r6r2_s4_s6_formal_execution_v1"
FORMAL = OUT / "s4_formal_execution/P1_S4_FORMAL_BRANCH_ROWS.jsonl"
INVENTORY = AUTHORITY / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
RECOVERY_VALIDATION = OUT / "P1_S4_SUFFIX_RECOVERY_COMPLETION_VALIDATION.json"
METRICS = OUT / "P1_S5_FROZEN_METRICS.json"
K_AUDIT = OUT / "P1_S5_REALIZED_EFFECTIVE_K_AUDIT.json"
GATE = OUT / "P1_S5_STRUCTURED_SELECTOR_GATE.json"
ROUTE = OUT / "P1_S6_FROZEN_SELECTOR_OR_BASELINE.json"
SELECTOR = (
    P1
    / "p1_s2_structured_selector_protocol_v1"
    / "P1_S2_STRUCTURED_SELECTOR_V1.json"
)
VALIDATION = OUT / "P1_S6_INDEPENDENT_RECOMPUTATION.json"
AUDIT = OUT / "P1_S6_POST_PUBLICATION_AUDIT.json"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if VALIDATION.exists() or AUDIT.exists():
        raise SystemExit("P1_S6_INDEPENDENT_OUTPUT_NOT_FRESH")
    formal, inventory_rows = rows(FORMAL), rows(INVENTORY)
    inventory = {row["formal_parent_id"]: row for row in inventory_rows}
    metrics, gate, route = load(METRICS), load(GATE), load(ROUTE)
    recovery_validation = load(RECOVERY_VALIDATION)
    repeated_by_id: dict[tuple[str, int], dict[int, bool]] = defaultdict(dict)
    for row in formal:
        repeated_by_id[
            (row["s3_parent_id"], int(row["candidate_index"]))
        ][int(row["repeat"])] = bool(row["terminal_success"])
    repeated = {
        key: [values[index] for index in range(3)]
        for key, values in repeated_by_id.items()
        if set(values) == {0, 1, 2}
    }
    labels = {key: int(sum(values) >= 2) for key, values in repeated.items()}
    c2_success = phase_success = rescue = harm = 0
    rescue_cells = set()
    for parent_id, item in inventory.items():
        selected = (
            1
            if item["perturbation_type"] == "object_translation"
            and item["severity"] == "medium"
            else 2
        )
        c2 = labels[(parent_id, 2)]
        phase = labels[(parent_id, selected)]
        c2_success += c2
        phase_success += phase
        if phase and not c2:
            rescue += 1
            rescue_cells.add(
                f"{item['perturbation_type']}|{item['severity']}|"
                f"{item['direction_sign']}"
            )
        if c2 and not phase:
            harm += 1
    checks_recomputed = {
        "s3_exact_restore_and_passive_stability_54_of_54": len(inventory) == 54,
        "infrastructure_failure_zero": recovery_validation["status"]
        == "P1_S4_SUFFIX_RECOVERY_RESOLVED_FULL_1296_PASS"
        and recovery_validation["unresolved_infrastructure_failure"] is False
        and recovery_validation["automatic_retry"] is False,
        "phase_strictly_exceeds_candidate2": phase_success > c2_success,
        "relative_harm_zero": harm == 0,
        "net_rescue_at_least_one": rescue - harm >= 1,
        "rescue_in_at_least_two_sign_stratified_cells": len(rescue_cells) >= 2,
    }
    passed = all(checks_recomputed.values())
    expected_pending = (
        "STRUCTURED_SELECTOR_V1_FROZEN_INDEPENDENT_VALIDATION_PENDING"
        if passed
        else "CANDIDATE_2_FIXED_SAFE_BASELINE_FROZEN_INDEPENDENT_VALIDATION_PENDING"
    )
    checks = {
        "formal_shape_recomputed_54x8x3": len(formal) == 1296
        and len(repeated) == 432
        and all(len(values) == 3 for values in repeated.values()),
        "published_metrics_self_hash": metrics["metrics_sha256"]
        == sha256_json(
            {key: value for key, value in metrics.items() if key != "metrics_sha256"}
        ),
        "published_gate_self_hash": gate["gate_sha256"]
        == sha256_json(
            {key: value for key, value in gate.items() if key != "gate_sha256"}
        ),
        "published_route_self_hash": route["route_sha256"]
        == sha256_json(
            {key: value for key, value in route.items() if key != "route_sha256"}
        ),
        "metrics_core_recomputed_exact": metrics["success_parents"]["Candidate2"]
        == c2_success
        and metrics["success_parents"]["Phase_heuristic"] == phase_success
        and metrics["phase_vs_candidate2"]["rescue"] == rescue
        and metrics["phase_vs_candidate2"]["harm"] == harm
        and metrics["phase_vs_candidate2"]["net_rescue"] == rescue - harm,
        "gate_checks_recomputed_exact": gate["checks"] == checks_recomputed
        and (gate["status"] == "STRUCTURED_SELECTOR_INDEPENDENT_COHORT_VALIDATED")
        == passed,
        "route_precedence_exact": route["status"] == expected_pending
        and route["selected_policy"]
        == (
            "C2_ANCHORED_PHASE_HEURISTIC_V1"
            if passed
            else "CANDIDATE_2_FIXED_SAFE_BASELINE"
        ),
        "no_rule_or_complex_model_mutation": route["selector_rule_mutated"] is False
        and route["complex_model_trained"] is False,
        "no_unknown_family_claim": route["unknown_family_generalization_claim"]
        is False,
        "no_calibration_locked_or_automatic_next_stage": route["calibration"] == 0
        and route["locked"] == 0
        and route["automatic_next_stage"] is False,
    }
    validation_pass = all(checks.values())
    final_status = (
        "STRUCTURED_SELECTOR_V1_FROZEN_INDEPENDENTLY_VALIDATED"
        if passed
        else "CANDIDATE_2_FIXED_SAFE_BASELINE_FROZEN"
    )
    value = {
        "schema_version": "c3g_p1_s6_independent_recomputation_v1",
        "status": "P1_S6_INDEPENDENT_RECOMPUTATION_PASS"
        if validation_pass
        else "P1_S6_INDEPENDENT_RECOMPUTATION_FAIL",
        "scientific_final_status": final_status if validation_pass else None,
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "recomputed": {
            "candidate2_success": c2_success,
            "phase_success": phase_success,
            "rescue": rescue,
            "harm": harm,
            "net_rescue": rescue - harm,
            "rescued_sign_stratified_cells": sorted(rescue_cells),
        },
        "source_sha256": {
            "formal_rows": sha256_file(FORMAL),
            "inventory": sha256_file(INVENTORY),
            "metrics": sha256_file(METRICS),
            "gate": sha256_file(GATE),
            "route": sha256_file(ROUTE),
        },
    }
    value["validation_sha256"] = sha256_json(value)
    atomic_json(VALIDATION, value)
    audit_checks = {
        "independent_validation_pass": validation_pass,
        "all_published_source_hashes_current": all(
            sha256_file(
                {
                    "gate": GATE,
                    "metrics": METRICS,
                    "k_audit": K_AUDIT,
                    "selector_v1": SELECTOR,
                }[key]
            )
            == digest
            for key, digest in route["source_sha256"].items()
        ),
        "formal_evidence_immutable_since_metrics": metrics["source_sha256"][
            "formal_rows"
        ]
        == sha256_file(FORMAL),
        "single_scientific_route": final_status
        in {
            "STRUCTURED_SELECTOR_V1_FROZEN_INDEPENDENTLY_VALIDATED",
            "CANDIDATE_2_FIXED_SAFE_BASELINE_FROZEN",
        },
        "no_calibration_or_locked": route["calibration"] == route["locked"] == 0,
        "no_automatic_next_stage": route["automatic_next_stage"] is False,
        "no_automatic_retry": recovery_validation["automatic_retry"] is False,
    }
    audit = {
        "schema_version": "c3g_p1_s6_post_publication_audit_v1",
        "status": "P1_S6_POST_PUBLICATION_AUDIT_PASS"
        if all(audit_checks.values())
        else "P1_S6_POST_PUBLICATION_AUDIT_FAIL",
        "scientific_final_status": final_status if all(audit_checks.values()) else None,
        "checks": audit_checks,
        "checks_passed": sum(audit_checks.values()),
        "checks_total": len(audit_checks),
        "source_sha256": {
            "independent_validation": sha256_file(VALIDATION),
            "route": sha256_file(ROUTE),
            "metrics": sha256_file(METRICS),
            "gate": sha256_file(GATE),
        },
    }
    audit["audit_sha256"] = sha256_json(audit)
    atomic_json(AUDIT, audit)
    print(audit["status"], final_status)
    return 0 if all(audit_checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
