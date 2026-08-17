#!/usr/bin/env python3
"""Independent static/fail-closed validation of the frozen B3 pipeline."""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/b3_narrowed_confirmatory_v1"
LOCK = CONTROL / "B3_DOWNSTREAM_FORMAL_PIPELINE_LOCK.json"
OUTPUT = CONTROL / "B3_DOWNSTREAM_FORMAL_PIPELINE_INDEPENDENT_VALIDATION.json"


PATHS = {
    "formal_runner": ROOT / "scripts/run_c3g_post_d1_b3_formal_1296.py",
    "exercised_branch_engine": ROOT / "scripts/run_c3g_post_d1_b2_eqcrg_formal_144.py",
    "completion_validator": ROOT / "scripts/validate_c3g_post_d1_b3_formal_completion.py",
    "metrics_aggregator": ROOT / "scripts/aggregate_c3g_post_d1_b3_narrowed_metrics.py",
    "metrics_validator": ROOT / "scripts/validate_c3g_post_d1_b3_narrowed_metrics.py",
    "protocol": CONTROL / "B3_PROTOCOL.json",
    "execution_order": CONTROL / "B3_EXECUTION_ORDER.jsonl",
    "planned_parent_inventory": CONTROL / "B3_PLANNED_PARENT_INVENTORY.jsonl",
    "parent_gate_recovery_preparation": CONTROL / "B3_PARENT_GATE_RECOVERY_V2_PREPARATION.json",
    "parent_gate_recovery_validation": CONTROL / "B3_PARENT_GATE_RECOVERY_V2_PREPARATION_INDEPENDENT_VALIDATION.json",
}


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("B3_DOWNSTREAM_VALIDATION_OUTPUT_NOT_FRESH")
    lock = json.loads(LOCK.read_text())
    protocol = json.loads(PATHS["protocol"].read_text())
    order = rows(PATHS["execution_order"])
    planned = rows(PATHS["planned_parent_inventory"])
    preparation = json.loads(PATHS["parent_gate_recovery_preparation"].read_text())
    recovery_validation = json.loads(PATHS["parent_gate_recovery_validation"].read_text())
    source = PATHS["formal_runner"].read_text()
    tree = ast.parse(source)
    imported_modules = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    imported_from = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    clean_environment = os.environ.copy()
    clean_environment.pop("C3G_POST_D1_B3_RUN_ROOT", None)
    clean_environment.pop("C3G_POST_D1_B3_PARENT_ROOT", None)
    guard = subprocess.run(
        [sys.executable, str(PATHS["formal_runner"])],
        cwd=ROOT,
        env={**clean_environment, "PYTHONPATH": str(ROOT)},
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    coordinate_set = {(row["parent_id"], int(row["arm_id"]), int(row["repeat_id"])) for row in order}
    parent_ids = {row["parent_id"] for row in planned}
    checks = {
        "lock_status_exact": lock.get("status") == "B3_DOWNSTREAM_FORMAL_PIPELINE_FROZEN_AWAITING_PARENT_GATE_RECOVERY",
        "all_source_hashes_exact": all(sha256_file(path) == lock["source_sha256"][name] for name, path in PATHS.items()),
        "workload_exact": len(planned) == 54 and len(parent_ids) == 54 and len(order) == len(coordinate_set) == 1296,
        "order_index_exact": all(int(row["execution_index"]) == index for index, row in enumerate(order)),
        "each_parent_8x3": all(sum(row["parent_id"] == parent for row in order) == 24 for parent in parent_ids),
        "protocol_exact": protocol.get("formal_workload") == 1296 and protocol.get("formal_k") == 8 and protocol.get("formal_rules", {}).get("automatic_retry") is False,
        "recovery_preparation_pass": preparation.get("execution_authorized") is False and recovery_validation.get("status") == "B3_PARENT_GATE_RECOVERY_V2_PREPARATION_INDEPENDENT_VALIDATION_PASS_AWAITING_AUTHORIZATION",
        "runner_uses_exercised_engine": "scripts" in imported_from and "run_c3g_post_d1_b2_eqcrg_formal_144" in source and "engine.run_branch" in source,
        "runner_has_required_guards": all(token in source for token in ("B3_FORMAL_EXPLICIT_VERSIONED_PATHS_REQUIRED", "parent_gate_independent_pass", "inventory_54_all_pass", "coordinates_unique_complete", "cpu_guard", "B3_FORMAL_INFRASTRUCTURE_HARD_STOP", "automatic_retry")),
        "no_direct_simulator_import": not any(name.startswith("c3g.sim") for name in imported_modules | imported_from),
        "no_authority_fail_closed": guard.returncode != 0 and "B3_FORMAL_EXPLICIT_VERSIONED_PATHS_REQUIRED" in (guard.stdout + guard.stderr),
        "no_default_output_created": not (CONTROL / "formal_run_not_authorized").exists(),
        "downstream_sequence_present": all(PATHS[name].is_file() for name in ("completion_validator", "metrics_aggregator", "metrics_validator")),
        "zero_execution_lock": all(value == 0 for value in lock["execution_counters"].values()) and lock["formal_execution_started"] is False,
    }
    passed = sum(checks.values())
    value = {
        "schema_version": "c3g_post_d1_b3_downstream_formal_pipeline_independent_validation_v1",
        "status": "B3_DOWNSTREAM_FORMAL_PIPELINE_INDEPENDENT_VALIDATION_PASS_AWAITING_PARENT_GATE_RECOVERY_AUTHORIZATION" if passed == len(checks) else "B3_DOWNSTREAM_FORMAL_PIPELINE_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "imports_formal_runner": False,
        "guard_returncode": guard.returncode,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "formal_branch": 0,
    }
    atomic(OUTPUT, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
