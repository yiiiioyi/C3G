#!/usr/bin/env python3
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from task_adapter_v2 import from_dict  # noqa: E402


REGISTRY = Path(__file__).resolve().parents[2] / "outputs/c3g_q2_offline_z1_z10_v1/Z8_THREE_TASK_ADAPTER_REGISTRY.json"


def rejects(value):
    try:
        from_dict(value)
    except (ValueError, TypeError):
        return True
    return False


def main():
    rows = json.loads(REGISTRY.read_text())["tasks"]
    specs = [from_dict(row) for row in rows]
    tests = {
        "three_tasks_exact": len(specs) == 3,
        "three_suites": len({s.suite for s in specs}) == 3,
        "digest_shape": all(len(s.bddl_sha256) == 64 for s in specs),
        "target_object_perturbation": all(s.perturbation_target("target_object_translation") == s.roles["target_object"] for s in specs),
        "goal_perturbation": all(s.perturbation_target("goal_receptacle_translation") == s.roles["goal_receptacle"] for s in specs),
        "eef_perturbation": all(s.perturbation_target("initial_eef_translation") == s.roles["eef"] for s in specs),
        "in_predicate_supported": specs[1].success_predicate.kind == "In",
    }
    bad = copy.deepcopy(rows[0]); bad["roles"].pop("eef"); tests["missing_role_rejected"] = rejects(bad)
    bad = copy.deepcopy(rows[0]); bad["success_predicate"]["kind"] = "Near"; tests["unknown_predicate_rejected"] = rejects(bad)
    bad = copy.deepcopy(rows[0]); bad["extra"] = 1; tests["unknown_field_rejected"] = rejects(bad)
    try:
        specs[0].perturbation_target("source_support_translation")
        tests["unsupported_family_rejected"] = False
    except ValueError:
        tests["unsupported_family_rejected"] = True
    source = (Path(__file__).resolve().parent / "task_adapter_v2.py").read_text()
    tests["generic_source_has_no_task_object_names"] = not any(token in source for token in ["black_bowl", "ramekin", "alphabet_soup", "wine_bottle", "plate_1"])
    report = {"status": "Z8_STATIC_ADAPTER_TESTS_PASS" if all(tests.values()) else "Z8_STATIC_ADAPTER_TESTS_FAIL", "checks": tests, "checks_passed": sum(tests.values()), "checks_total": len(tests), "simulator_imported": False}
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if all(tests.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
