#!/usr/bin/env python3
"""Synthetic tests for the independent Z2 metrics/route validator."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_z2_metrics_route import validate_bundle  # noqa: E402


def make_bundle(*, completion=True, failure=False, rescue_parents=(0, 3), harm_parents=()):
    parents, rows = [], []
    selector = {}
    for index in range(6):
        family = ["object_translation", "goal_support_translation", "source_support_translation"][index % 3]
        severity = ["mild", "medium", "severe"][index % 3]
        sign = "+" if index % 2 == 0 else "-"
        parent_id = f"SYN-{index:03d}"
        parents.append({"parent_id": parent_id, "perturbation_type": family, "severity": severity, "sign": sign})
        selector[f"{family}|{severity}"] = 1
        for candidate in range(8):
            for repeat in range(3):
                success = candidate in {1, 2}
                if index in rescue_parents and candidate == 2:
                    success = False
                if index in rescue_parents and candidate == 1:
                    success = True
                if index in harm_parents and candidate == 1:
                    success = False
                action_class = 2 if candidate == 7 else candidate
                rows.append({"parent_id": parent_id, "candidate": candidate, "repeat": repeat, "terminal_success": success, "action_hash": f"{parent_id}|R{repeat}|A{action_class}"})
    return {"parents": parents, "rows": rows, "selector_lookup": selector, "completion_exact": completion, "infrastructure_failure": failure}


def expect_error(bundle):
    try:
        validate_bundle(bundle)
    except ValueError:
        return True
    return False


def main() -> int:
    tests = {}
    passed = validate_bundle(make_bundle())
    tests["selector_pass_route"] = passed["route"].startswith("STRUCTURED_SELECTOR") and passed["rescue"] == 2 and passed["harm"] == 0
    baseline = validate_bundle(make_bundle(rescue_parents=()))
    tests["scientific_fail_retains_c2"] = baseline["route"].startswith("CANDIDATE_2")
    blocked = validate_bundle(make_bundle(completion=False))
    tests["completion_precedence_blocks_route"] = blocked["route"].startswith("NO_SCIENTIFIC_ROUTE")
    blocked2 = validate_bundle(make_bundle(failure=True))
    tests["infrastructure_precedence_blocks_route"] = blocked2["route"].startswith("NO_SCIENTIFIC_ROUTE")
    tests["parent_not_repeat_sample"] = passed["parents"] == 6 and passed["branches"] == 144
    tests["formal_k8_realized_k7"] = passed["formal_k"] == 8 and passed["realized_k_eff_min"] == passed["realized_k_eff_max"] == 7 and passed["c2_c7_equal_parent_repeats"] == 18
    malformed = make_bundle()
    malformed["rows"] = malformed["rows"][:-1]
    tests["missing_coordinate_fails_closed"] = expect_error(malformed)
    duplicate = make_bundle()
    duplicate["rows"].append(copy.deepcopy(duplicate["rows"][0]))
    tests["duplicate_coordinate_fails_closed"] = expect_error(duplicate)
    bad_type = make_bundle()
    bad_type["rows"][0]["terminal_success"] = 1
    tests["bool_type_exact"] = expect_error(bad_type)
    unknown_cell = make_bundle()
    unknown_cell["selector_lookup"].pop(next(iter(unknown_cell["selector_lookup"])))
    tests["unknown_cell_fails_closed"] = expect_error(unknown_cell)
    tests["route_independent_of_descriptive_oracle"] = "oracle" not in passed["scientific_checks"]
    tests["bootstrap_deterministic"] = validate_bundle(make_bundle())["paired_bootstrap_95"] == passed["paired_bootstrap_95"]
    report = {"status": "Z2_SYNTHETIC_VALIDATOR_PASS" if all(tests.values()) else "Z2_SYNTHETIC_VALIDATOR_FAIL", "checks": tests, "checks_passed": sum(tests.values()), "checks_total": len(tests), "runtime_counters": {"simulator_reset": 0, "provider_request": 0, "candidate_execution": 0, "current_s4_outcome_read": 0}}
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if all(tests.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
