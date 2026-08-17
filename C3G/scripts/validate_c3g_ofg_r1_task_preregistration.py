#!/usr/bin/env python3
"""Independent validation for OFG-R1 task and Base-screen preregistration."""

from __future__ import annotations

import ast
import hashlib
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_ofg_r1_v1/t1_task_preregistration"
REGISTRY = OUT / "OFG_TASK_REGISTRY.json"
PROTOCOL = OUT / "OFG_BASE_SCREEN_PROTOCOL.json"
ORDER = OUT / "OFG_BASE_SCREEN_ORDER.jsonl"
REPORT = OUT / "OFG_TASK_PREREGISTRATION_INDEPENDENT_VALIDATION.json"
TASK_MAP = Path("/home/yixiuhong/c3g_benchmarks/LIBERO-PRO/libero/libero/benchmark/libero_suite_task_map.py")
EXPECTED = (
    ("OFG-PRIMARY-0", "primary", 0, "libero_spatial_swap", 2, "akita_black_bowl_1"),
    ("OFG-PRIMARY-1", "primary", 1, "libero_goal_swap", 2, "wine_bottle_1"),
    ("OFG-PRIMARY-2", "primary", 2, "libero_goal_swap", 6, "cream_cheese_1"),
    ("OFG-PRIMARY-3", "primary", 3, "libero_spatial_swap", 4, "akita_black_bowl_1"),
    ("OFG-RESERVE-0", "reserve", 0, "libero_goal_swap", 4, "akita_black_bowl_1"),
    ("OFG-RESERVE-1", "reserve", 1, "libero_spatial_swap", 3, "akita_black_bowl_1"),
)
BANNED = {
    ("libero_spatial_swap", 5),
    ("libero_spatial_swap", 0),
    ("libero_goal_swap", 1),
    ("libero_goal_swap", 9),
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def official_map() -> dict[str, list[str]]:
    tree = ast.parse(TASK_MAP.read_text(), filename=str(TASK_MAP))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "libero_task_map" for t in node.targets):
            return ast.literal_eval(node.value)
    raise RuntimeError("task map missing")


def atomic_json(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if REPORT.exists():
        raise SystemExit("OFG_T1_PREREG_VALIDATION_NOT_FRESH")
    registry = json.loads(REGISTRY.read_text())
    protocol = json.loads(PROTOCOL.read_text())
    order = [json.loads(line) for line in ORDER.read_text().splitlines() if line]
    mapping = official_map()
    tasks = registry["tasks"]
    expected_exact = all(
        (row["registry_id"], row["role"], row["rank"], row["suite"], row["suite_task_index"], row["target_object"]) == expected
        for row, expected in zip(tasks, EXPECTED)
    ) and len(tasks) == len(EXPECTED)
    assets_exact = all(
        mapping[row["suite"]][row["suite_task_index"]] == row["task_name"]
        and sha256_file(Path(row["bddl_path"])) == row["bddl_sha256"]
        and sha256_file(Path(row["init_state_path"])) == row["init_state_sha256"]
        and row["target_object"] in Path(row["bddl_path"]).read_text()
        for row in tasks
    )
    grouped = {row["registry_id"]: [] for row in tasks}
    for row in order:
        grouped[row["registry_id"]].append(row)
    order_exact = all(
        len(rows) == 30
        and sorted(row["episode_index"] for row in rows) == list(range(30))
        and [row["screen_order_index"] for row in rows] == list(range(30))
        for rows in grouped.values()
    )
    coverage = registry["coverage"]
    checks = {
        "registry_status_exact": registry.get("status") == "OFG_TASK_REGISTRY_FROZEN_BASE_SCREEN_AUTHORIZED",
        "six_tasks_4_plus_2": len(tasks) == 6 and coverage.get("primary_count") == 4 and coverage.get("reserve_count") == 2,
        "expected_task_set_exact": expected_exact,
        "official_identity_and_assets_exact": assets_exact,
        "no_banned_task": all((row["suite"], row["suite_task_index"]) not in BANNED for row in tasks),
        "two_suites": len(coverage.get("suites", [])) >= 2,
        "three_target_object_types": len(coverage.get("target_object_types", [])) >= 3,
        "two_target_relations": len(coverage.get("target_relations", [])) >= 2,
        "not_all_bowl_homologs": any(row["target_object_type"] != "akita_black_bowl" for row in tasks),
        "k8_contract_compatible": all(row.get("current_k8_top_grasp_contract_compatible") is True for row in tasks),
        "outcome_blind_selection": registry.get("candidate_outcome_reads") == 0 and all(row.get("candidate_outcome_inspected_for_selection") is False for row in tasks),
        "protocol_status_exact": protocol.get("status") == "OFG_BASE_SCREEN_PROTOCOL_FROZEN_EXECUTION_AUTHORIZED_ONCE",
        "screen_contract_exact": protocol.get("screen_episode_cap_per_task") == 30 and protocol.get("base_repeats_per_episode") == 2,
        "eligibility_exact": protocol.get("eligibility", {}).get("stable_base_failures_required") == 6 and protocol.get("eligibility", {}).get("stable_base_successes_required") == 2,
        "order_180_exact": len(order) == 180 and order_exact,
        "registry_and_order_hashes_exact": protocol.get("task_registry_sha256") == sha256_file(REGISTRY) and protocol.get("execution_order_sha256") == sha256_file(ORDER),
        "no_candidate_or_formal_authority": protocol.get("candidate_execution_authorized") is False and protocol.get("candidate_outcome_read_authorized") is False and protocol.get("b3_formal_authorized") is False and protocol.get("oeta_formal_authorized") is False,
        "automatic_retry_false": protocol.get("automatic_retry") is False,
        "case_control_estimand_explicit": "not natural task success prevalence" in protocol.get("estimand", ""),
    }
    passed = sum(checks.values())
    value = {
        "schema_version": "c3g_ofg_r1_task_preregistration_independent_validation_v1",
        "status": "OFG_TASK_PREREGISTRATION_INDEPENDENT_VALIDATION_PASS_BASE_SCREEN_READY" if passed == len(checks) else "OFG_TASK_PREREGISTRATION_INDEPENDENT_VALIDATION_FAIL_CLOSED",
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "imports_preregistration_script": False,
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_requests": 0,
        "candidate_executions": 0,
        "candidate_outcome_reads": 0,
    }
    atomic_json(REPORT, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
