#!/usr/bin/env python3
"""Pure path-contract tests for the prepared, unapplied Z3 repair."""

from pathlib import PurePosixPath
import json


def main() -> int:
    p1 = PurePosixPath("outputs/c3g_p1_task_perturbation_feasibility_v1")
    authority = p1 / "p1_s3_s6_execution_v1"
    control = p1 / "p1_r6r2_s4_s6_formal_execution_v1"
    execution = control / "s4_formal_execution"
    mapping = {
        "order": authority / "P1_S4_FORMAL_EXECUTION_ORDER.jsonl",
        "inventory": authority / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl",
        "candidate_contract": authority / "P1_S4_CANDIDATE_CONTRACT.jsonl",
        "formal_rows": execution / "P1_S4_FORMAL_BRANCH_ROWS.jsonl",
        "monitor": control / "P1_S4_SUPERVISOR_MONITOR.jsonl",
        "checkpoints": control / "P1_S4_ENGINEERING_CHECKPOINTS.jsonl",
        "failure": control / "P1_S4_INFRASTRUCTURE_FAILURE_LOCK.json",
        "completion_validation": control / "P1_S4_COMPLETION_INDEPENDENT_VALIDATION.json",
        "metrics": control / "P1_S5_FROZEN_METRICS.json",
        "route": control / "P1_S6_FROZEN_SELECTOR_OR_BASELINE.json",
    }
    tests = {
        "roots_distinct": authority != control,
        "execution_nested_under_control": execution.parent == control,
        "order_authority": mapping["order"].parent == authority,
        "inventory_authority": mapping["inventory"].parent == authority,
        "candidate_contract_authority": mapping["candidate_contract"].parent == authority,
        "formal_rows_execution": mapping["formal_rows"].parent == execution,
        "monitor_control": mapping["monitor"].parent == control,
        "checkpoints_control": mapping["checkpoints"].parent == control,
        "failure_control": mapping["failure"].parent == control,
        "publications_control": mapping["completion_validation"].parent == mapping["metrics"].parent == mapping["route"].parent == control,
    }
    report = {"status": "Z3_SYNTHETIC_PATH_MAPPING_PASS" if all(tests.values()) else "Z3_SYNTHETIC_PATH_MAPPING_FAIL", "checks": tests, "checks_passed": sum(tests.values()), "checks_total": len(tests)}
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if all(tests.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
