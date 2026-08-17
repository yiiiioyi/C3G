#!/usr/bin/env python3
"""Independently recompute the recovery-backed canonical M1 route."""
from __future__ import annotations

import json
import os
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.utils.hashing import sha256_file, sha256_json

BASE = ROOT / "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8"
RECOVERY = BASE / "recovery_attempt_2"
EX = RECOVERY / "execution"
TARGET = BASE / "C3G_Q2_R1_M1_PUBLICATION_INDEPENDENT_VALIDATION.json"


def load(path: Path):
    return json.loads(path.read_text())


def lines(path: Path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def main() -> None:
    if TARGET.exists():
        raise RuntimeError("publication validation already exists")
    protocol = load(BASE / "C3G_Q2_R1_M1_PROTOCOL.json")
    matrix = load(BASE / "C3G_Q2_R1_M1_OPPORTUNITY_MATRIX.json")
    gate = load(BASE / "C3G_Q2_R1_M1_GATE.json")
    route = load(BASE / "C3G_Q2_R1_M1_ROUTE.json")
    manifest = load(BASE / "C3G_Q2_R1_M1_PUBLICATION_MANIFEST.json")
    completion = load(EX / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_COMPLETION.json")
    completion_validation = load(RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_COMPLETION_INDEPENDENT_VALIDATION.json")
    rows = lines(EX / "C3G_Q2_R1_M1_FORMAL_ROWS.jsonl")
    checks = {
        "manifest_self_hash": sha256_json({k: v for k, v in manifest.items() if k != "manifest_sha256"}) == manifest["manifest_sha256"],
        "published_hashes_exact": all(sha256_file(BASE / name) == digest for name, digest in manifest["files_sha256"].items()),
        "matrix_self_hash": sha256_json({k: v for k, v in matrix.items() if k != "matrix_sha256"}) == matrix["matrix_sha256"],
        "gate_self_hash": sha256_json({k: v for k, v in gate.items() if k != "gate_sha256"}) == gate["gate_sha256"],
        "route_self_hash": sha256_json({k: v for k, v in route.items() if k != "route_sha256"}) == route["route_sha256"],
        "recovery_lineage_exact": completion_validation["status"] == "PASS" and completion["attempt_1_prefix"] == 188 and completion["attempt_2_new"] == 28 and completion["attempt_1_reruns"] == 0,
    }
    groups = defaultdict(list)
    for row in rows:
        groups[(row["canonical_row"], row["candidate_index"])].append(row)
    stable = {key: len(values) == 3 and len({row["terminal_success"] for row in values}) == 1 for key, values in groups.items()}
    truth = {key: "STABLE_SUCCESS" if stable[key] and all(row["terminal_success"] for row in values) else "STABLE_FAILURE" if stable[key] else "UNSTABLE" for key, values in groups.items()}
    parents = protocol["parent_inventory"]["parents"]
    failures = protocol["parent_inventory"]["base_failure"]
    rescue = [parent for parent in failures if any(truth[(parent, candidate)] == "STABLE_SUCCESS" for candidate in range(1, 8))]
    alternatives = [parent for parent in failures if truth[(parent, 1)] == "STABLE_FAILURE" and any(truth[(parent, candidate)] == "STABLE_SUCCESS" for candidate in range(2, 8))]
    dependent = [parent for parent in parents if any(truth[(parent, candidate)] == "STABLE_SUCCESS" for candidate in range(1, 8)) and any(truth[(parent, candidate)] == "STABLE_FAILURE" for candidate in range(1, 8))]
    slot1_harm = [parent for parent in protocol["parent_inventory"]["base_success"] if truth[(parent, 1)] == "STABLE_FAILURE"]
    stable_count = sum(stable.values())
    clauses = {
        "all_96_arms_stable": stable_count == 96,
        "minimum_stable_rescue_parents": len(rescue) >= protocol["m2_gate"]["minimum_stable_rescue_parents"],
        "minimum_parent_specific_alternative_parents": len(alternatives) >= protocol["m2_gate"]["minimum_parent_specific_alternative_parents"],
        "minimum_candidate_dependent_parents": len(dependent) >= protocol["m2_gate"]["minimum_candidate_dependent_parents"],
    }
    m2 = all(clauses.values())
    fixed = stable_count == 96 and all(truth[(parent, 1)] == "STABLE_SUCCESS" for parent in rescue) and not slot1_harm
    no_opportunity = stable_count == 96 and not rescue
    recomputed_route = "M1_PARENT_SPECIFIC_ALTERNATIVES_PASS_M2_AUTHORIZED_NOT_RUN" if m2 else "M1_FIXED_RULE_DOMINATES_SELECTOR_NOT_NECESSARY" if fixed else "M1_NO_FIXED_DURATION_OPPORTUNITY" if no_opportunity else "M1_MATRIX_UNSTABLE_FAIL_CLOSED"
    checks["formal_inventory_exact"] = len(rows) == 288 and len(groups) == 96 and all(len(values) == 3 for values in groups.values())
    checks["metrics_recomputed"] = gate["stable_arms"] == stable_count and gate["stable_rescue_parents"] == rescue and gate["parent_specific_alternative_parents"] == alternatives and gate["candidate_dependent_parents"] == dependent and gate["slot1_harm_success_parents"] == slot1_harm
    checks["gate_recomputed"] = gate["m2_clauses"] == clauses and gate["m2_authorized"] == m2
    checks["unique_route_recomputed"] = recomputed_route == gate["selected_route"] == route["unique_route"] and route["route_precedence"] == protocol["route_precedence"]
    checks["publication_zero_execution"] = all(value == 0 for value in route["publication_execution_counters"].values())
    status = "PASS" if all(checks.values()) else "FAIL"
    result = {
        "schema_version": "c3g_q2_r1_m1_recovery_publication_validation_v1",
        "status": status,
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "recomputed_route": recomputed_route,
        "recomputed": {"stable_arms": stable_count, "rescue_parents": rescue, "alternative_parents": alternatives, "candidate_dependent_parents": dependent, "slot1_harm_success_parents": slot1_harm},
        "validation_execution": {"simulator": 0, "env_step": 0, "provider": 0, "training": 0, "calibration": 0, "locked": 0},
    }
    result["validation_sha256"] = sha256_json(result)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": status, "checks": f"{sum(checks.values())}/{len(checks)}", "route": recomputed_route}, sort_keys=True))
    if status != "PASS":
        raise RuntimeError("recovery publication validation failed")


if __name__ == "__main__":
    main()
