#!/usr/bin/env python3
"""Independent static validator for B3 narrowed-primary preregistration."""

from __future__ import annotations

import hashlib
import json
import tempfile
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
POST = ROOT / "outputs/c3g_post_d1_staged_research_v1"
OUT = POST / "b3_narrowed_confirmatory_v1"
PROTOCOL = OUT / "B3_PROTOCOL.json"
PARENTS = OUT / "B3_PLANNED_PARENT_INVENTORY.jsonl"
ORDER = OUT / "B3_EXECUTION_ORDER.jsonl"
STATUS = OUT / "B3_PREREGISTRATION_STATUS.json"
VALIDATION = OUT / "B3_PREREGISTRATION_INDEPENDENT_VALIDATION.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path):
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if VALIDATION.exists():
        raise SystemExit("B3_PREREGISTRATION_VALIDATION_NOT_FRESH")
    protocol, status = load(PROTOCOL), load(STATUS)
    parents, order = rows(PARENTS), rows(ORDER)
    checks = {}
    checks["status_exact"] = (
        protocol.get("status") == "B3_NARROWED_PRIMARY_PROTOCOL_FROZEN_PARENT_GATE_AUTHORIZED"
        and status.get("status") == "B3_NARROWED_PRIMARY_PROTOCOL_READY_PARENT_GATE_NOT_RUN"
    )
    checks["workload_exact"] = (
        protocol.get("formal_workload") == 1296
        and len(parents) == 54
        and len(order) == 1296
        and protocol.get("formal_k") == 8
    )
    task_counts = Counter(row["task_id"] for row in parents)
    checks["three_tasks_18_each"] = len(task_counts) == 3 and set(task_counts.values()) == {18}
    checks["parent_ids_unique"] = len({row["parent_id"] for row in parents}) == 54
    checks["episode_grid_exact"] = all(
        sorted(row["episode_index"] for row in parents if row["task_id"] == task) == list(range(1, 19))
        for task in task_counts
    )
    cell_counts = Counter((row["task_id"], row["severity"], row["sign"]) for row in parents)
    checks["severity_sign_balance"] = len(cell_counts) == 18 and set(cell_counts.values()) == {3}
    checks["b2_disjoint_outcome_blind"] = all(
        row["episode_index"] != 0
        and row["b2_parent_reuse"] is False
        and row["selection_uses_b2_outcome"] is False
        and row["selection_uses_candidate_outcome"] is False
        for row in parents
    )
    coordinates = {(row["parent_id"], row["arm_id"], row["repeat_id"]) for row in order}
    checks["coordinates_unique_complete"] = (
        len(coordinates) == 1296
        and coordinates == {
            (parent["parent_id"], arm, repeat)
            for parent in parents for arm in range(8) for repeat in range(3)
        }
        and all(row["execution_index"] == index for index, row in enumerate(order))
    )
    primary = protocol["primary_hypothesis"]
    checks["single_primary_exact"] = (
        primary["arm_a"] == 3
        and primary["arm_b"] == 6
        and primary["task_a"] == "P2T0_SPATIAL_BOWL_TO_PLATE"
        and primary["task_b"] == "P2T1_GOAL_BOWL_TO_STOVE"
        and primary["direction_frozen_from_b2_pilot"] == "Delta<0"
        and primary["alpha"] == 0.05
    )
    checks["multiplicity_narrowed"] = (
        protocol["secondary_only"]["all_other_83_task_pair_by_arm_pair_interactions"].startswith("descriptive")
        and protocol["secondary_only"]["task2"].startswith("external-validity")
    )
    checks["power_limits_explicit"] = (
        protocol["power_scope"]["q2_n18_bonferroni84"] == "underpowered across the registered grid"
        and protocol["power_scope"]["n18_single_primary_unadjusted_power"]["interaction_0.4"] == 0.5192
        and protocol["power_scope"]["n18_single_primary_unadjusted_power"]["interaction_0.6"] == 0.895
    )
    source_paths = {
        "C3G_POST_D1_STAGED_AUTONOMOUS_AUTHORIZATION.md": ROOT / "C3G_POST_D1_STAGED_AUTONOMOUS_AUTHORIZATION.md",
        "C3G_POST_D1_EXPERIMENT_TASK_TREE.md": ROOT / "C3G_POST_D1_EXPERIMENT_TASK_TREE.md",
        "B2_SCIENTIFIC_ROUTE.json": POST / "b2_eqcrg_pilot_v1/recovery_v2/B2_SCIENTIFIC_ROUTE.json",
        "B2_FROZEN_METRICS.json": POST / "b2_eqcrg_pilot_v1/recovery_v2/B2_FROZEN_METRICS.json",
        "B2_METRICS_AND_ROUTE_INDEPENDENT_VALIDATION.json": POST / "b2_eqcrg_pilot_v1/recovery_v2/B2_METRICS_AND_ROUTE_INDEPENDENT_VALIDATION.json",
        "Q2_B3_POWER_REPORT.json": POST / "q2_b3_power_v1/Q2_B3_POWER_REPORT.json",
        "Q2_B3_POWER_INDEPENDENT_VALIDATION.json": POST / "q2_b3_power_v1/Q2_B3_POWER_INDEPENDENT_VALIDATION.json",
        "B0_RUNTIME_INDEPENDENT_VALIDATION.json": POST / "b0_position_runtime_preflight_v1/B0_RUNTIME_INDEPENDENT_VALIDATION.json",
        "G1_RUNTIME_WITNESS_INDEPENDENT_VALIDATION.json": POST / "g1_eqcrg_runtime_witness_v1/G1_RUNTIME_WITNESS_INDEPENDENT_VALIDATION.json",
        "G1_EQCRG_V2_FROZEN_DESIGN.json": POST / "b1_g1_executable_contract_v1/G1_EQCRG_V2_FROZEN_DESIGN.json",
        "B0_STATIC_TASK_IDENTITY_AUDIT.json": POST / "b0_b1_static_identity_v1/B0_STATIC_TASK_IDENTITY_AUDIT.json",
    }
    checks["source_hashes_exact"] = all(protocol["sources"].get(name) == sha256(path) for name, path in source_paths.items())
    checks["zero_execution"] = all(status[key] == 0 for key in ("simulator_reset", "env_step", "provider_request", "candidate_execution", "outcome_read")) and status["formal_execution_started"] is False
    checks["hard_boundaries_exact"] = (
        protocol["formal_rules"]["reuse"] == 0
        and protocol["formal_rules"]["automatic_retry"] is False
        and protocol["parent_gate"]["requires_54_of_54"] is True
        and all(item in protocol["forbidden"] for item in ("primary_contrast_change", "Selector_training", "Generator_mutation", "Calibration", "Locked"))
    )
    passed = sum(checks.values())
    result = {
        "schema_version": "c3g_post_d1_b3_preregistration_independent_validation_v1",
        "status": "B3_PREREGISTRATION_INDEPENDENT_VALIDATION_PASS" if passed == len(checks) else "B3_PREREGISTRATION_INDEPENDENT_VALIDATION_FAIL",
        "imports_preregistration_builder": False,
        "checks": checks,
        "passed": passed,
        "total": len(checks),
    }
    atomic(VALIDATION, result)
    print(json.dumps(result, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
