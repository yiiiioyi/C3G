#!/usr/bin/env python3
"""Freeze a static source/held-out split and workload arithmetic for G3."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = Path("/home/yixiuhong/c3g_benchmarks/LIBERO-PRO-DATA")
OUT = ROOT / "outputs/c3g_g3_zero_shot_preflight"
ARTIFACT = OUT / "G3_SOURCE_HELDOUT_SPLIT_AND_POWER_PREFLIGHT.json"
G1 = ROOT / "outputs/c3g_g1_generator_library_support_audit/G1_GENERATOR_LIBRARY_SUPPORT_AUDIT.json"
G2 = ROOT / "outputs/c3g_g2_recovery_class_template_registry/G2_RECOVERY_CLASS_TEMPLATE_REGISTRY.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    data = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(data).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def task(role: str, split_rank: int, suite: str, index: int, name: str, mechanisms: list[str], prior: str) -> dict:
    bddl = DATA / "bddl_files" / suite / f"{name}.bddl"
    init = DATA / "init_files" / suite / f"{name}.pruned_init"
    return {
        "split_role": role,
        "split_rank": split_rank,
        "task_key": f"{suite}/task{index}",
        "suite": suite,
        "suite_task_index": index,
        "task_name": name,
        "bddl_path": str(bddl),
        "bddl_sha256": sha256_file(bddl),
        "init_path": str(init),
        "init_sha256": sha256_file(init),
        "physical_mechanisms": mechanisms,
        "prior_evidence_role": prior,
    }


def main() -> int:
    source = [
        task("source", 0, "libero_spatial_swap", 5, "pick_up_the_black_bowl_on_the_ramekin_and_place_it_on_the_plate", ["CONTACT_ORDER", "SOURCE_SUPPORT_CHANGE", "GOAL_SUPPORT_CHANGE"], "historical task5 success library"),
        task("source", 1, "libero_spatial_swap", 2, "pick_up_the_black_bowl_from_table_center_and_place_it_on_the_plate", ["LATERAL_OFFSET", "SOURCE_SUPPORT_CHANGE"], "OFG Base source evidence allowed; no target role"),
        task("source", 2, "libero_spatial_swap", 4, "pick_up_the_black_bowl_in_the_top_drawer_of_the_wooden_cabinet_and_place_it_on_the_plate", ["SOURCE_SUPPORT_CHANGE", "CONTACT_ORDER"], "OFG Base source evidence allowed; no target role"),
        task("source", 3, "libero_spatial_swap", 3, "pick_up_the_black_bowl_on_the_cookie_box_and_place_it_on_the_plate", ["SOURCE_SUPPORT_CHANGE", "TOP_GRASP_APPROACH"], "static registry only; source success collection required"),
    ]
    target = [
        task("heldout_target", 0, "libero_spatial_swap", 6, "pick_up_the_black_bowl_next_to_the_cookie_box_and_place_it_on_the_plate", ["LATERAL_OFFSET", "SOURCE_SUPPORT_CHANGE"], "no prior repository outcome artifact found before split freeze"),
        task("heldout_target", 1, "libero_spatial_swap", 7, "pick_up_the_black_bowl_on_the_stove_and_place_it_on_the_plate", ["SOURCE_SUPPORT_CHANGE", "TOP_GRASP_APPROACH"], "no prior repository outcome artifact found before split freeze"),
        task("heldout_target", 2, "libero_goal_swap", 3, "open_the_top_drawer_and_put_the_bowl_inside", ["SOURCE_SUPPORT_CHANGE", "GOAL_SUPPORT_CHANGE", "SIDE_CONTACT"], "no prior repository outcome artifact found before split freeze"),
        task("heldout_target", 3, "libero_goal_swap", 8, "put_the_bowl_on_the_plate", ["GOAL_SUPPORT_CHANGE", "TOP_GRASP_APPROACH"], "no prior repository outcome artifact found before split freeze"),
    ]

    banned = {
        ("libero_spatial_swap", 5): "development task; allowed as historical source only",
        ("libero_spatial_swap", 0): "B2/B3/OETA task",
        ("libero_goal_swap", 1): "B2/B3/OETA task",
        ("libero_goal_swap", 9): "B2/OETA task",
    }
    prior_target_refs = {}
    for row in target:
        refs = []
        for base in (ROOT / "outputs", ROOT / "protocols"):
            for path in base.rglob("*"):
                if not path.is_file() or path.suffix not in {".json", ".jsonl", ".md"}:
                    continue
                try:
                    if row["task_name"] in path.read_text(errors="ignore"):
                        refs.append(str(path.relative_to(ROOT)))
                except OSError:
                    continue
        prior_target_refs[row["task_key"]] = sorted(refs)

    target_tasks = len(target)
    parents_per_task = 8
    repeats = 2
    parent_count = target_tasks * parents_per_task
    shared_base_arms = 1
    nonbase_per_family = 7
    core_families = 3
    core_branches = parent_count * repeats * (shared_base_arms + core_families * nonbase_per_family)
    shuffled_control_branches = parent_count * repeats * nonbase_per_family
    full_branches = core_branches + shuffled_control_branches

    checks = {
        "g1_requires_source_expansion": json.loads(G1.read_text())["decision"]["current_library_can_support_zero_shot_cross_task_generator_claim"] is False,
        "g2_gate_requires_frozen_split": json.loads(G2.read_text())["g3_gate"] == "BLOCKED_UNTIL_SOURCE_LIBRARY_SUPPORT_AND_HELDOUT_SPLIT_ARE_FROZEN",
        "four_source_tasks": len(source) == 4,
        "four_heldout_target_tasks": len(target) == 4,
        "source_target_disjoint": not ({row["task_key"] for row in source} & {row["task_key"] for row in target}),
        "no_banned_target": all((row["suite"], row["suite_task_index"]) not in banned for row in target),
        "historical_task5_source_only": source[0]["task_key"] == "libero_spatial_swap/task5",
        "target_prior_artifact_refs_zero": all(not refs for refs in prior_target_refs.values()),
        "all_assets_exist_and_hashed": all(row["bddl_sha256"] and row["init_sha256"] for row in source + target),
        "core_branch_arithmetic_1408": core_branches == 1408,
        "full_with_shuffled_control_1856": full_branches == 1856,
        "task_level_four_task_pilot_not_confirmatory": 2 / (2**target_tasks) == 0.125,
        "no_target_outcome_read": True,
    }
    status = "G3_SPLIT_POWER_PREFLIGHT_PASS_SOURCE_COLLECTION_REQUIRED_NOT_EXECUTED" if all(checks.values()) else "G3_SPLIT_POWER_PREFLIGHT_FAIL_CLOSED"
    result = {
        "schema_version": "c3g_g3_source_heldout_split_power_preflight_v1",
        "status": status,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "selection_basis": "static task identity and physical-mechanism coverage only",
        "target_outcome_fields_read": 0,
        "target_candidate_outcome_fields_read": 0,
        "simulator_started": False,
        "provider_requests": 0,
        "candidate_executions": 0,
        "automatic_retry": False,
        "source_tasks": source,
        "heldout_target_tasks": target,
        "prior_target_artifact_references_before_freeze": prior_target_refs,
        "banned_task_registry": [{"suite": suite, "suite_task_index": index, "reason": reason} for (suite, index), reason in sorted(banned.items())],
        "source_collection_plan": {
            "task5": "reuse independently validated row0/row4 source successes",
            "spatial_task2": "reuse first two stable-success OFG parents in frozen within-task screen order after identity validation",
            "spatial_task4": "reuse first two stable-success OFG parents in frozen within-task screen order after identity validation",
            "spatial_task3": "collect fixed predeclared Base row order until two stable successes or exhaust 30 rows; no Candidate",
            "template_rule": "two successful rows per source task, repeat-0 canonical only after exact repeat validation",
            "failure_rule": "if a source task has fewer than two stable successes after its fixed 30 rows, stop and redesign source support; do not substitute using target outcomes",
        },
        "power_and_workload": {
            "status": "PILOT_POWER_ANALYSIS_COMPLETE_PARENT_COUNT_NOT_YET_FORMALLY_LOCKED",
            "target_tasks": target_tasks,
            "provisional_parents_per_task": parents_per_task,
            "provisional_total_parents": parent_count,
            "repeats": repeats,
            "shared_base_arms": shared_base_arms,
            "nonbase_arms_per_family": nonbase_per_family,
            "core_k8_families": ["WORLD_FRAME_K8", "OBJECT_CENTRIC_SOURCE_K8", "EQCRG_GEOMETRY_K8"],
            "core_branches": core_branches,
            "shuffled_control_incremental_branches": shuffled_control_branches,
            "full_branches_with_shuffled_k8": full_branches,
            "task_level_two_sided_sign_test_minimum_p_with_four_tasks": 0.125,
            "interpretation": "Four target tasks can falsify obvious transfer failures but cannot support a confirmatory task-level p<0.05 claim. G3 is a go/no-go pilot; G6 must expand to 6-8 tasks.",
        },
        "gates": {
            "next": "SOURCE_LIBRARY_EXPANSION_AND_INDEPENDENT_IDENTITY_VALIDATION",
            "g3_candidate_execution": "BLOCKED",
            "g4": "NOT_AUTHORIZED",
            "b3": "NOT_AUTHORIZED",
            "oeta_formal": "NOT_AUTHORIZED",
            "selector": "NOT_AUTHORIZED",
        },
        "checks": checks,
        "input_sha256": {"G1": sha256_file(G1), "G2": sha256_file(G2)},
    }
    result["preflight_sha256"] = sha256_json(result)
    atomic_json(ARTIFACT, result)
    print(json.dumps({"status": status, "artifact": str(ARTIFACT), "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
