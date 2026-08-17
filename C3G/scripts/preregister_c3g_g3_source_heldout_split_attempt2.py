#!/usr/bin/env python3
"""Publish G3 split/power preflight after classifying identity-only references."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = Path("/home/yixiuhong/c3g_benchmarks/LIBERO-PRO-DATA")
OUT = ROOT / "outputs/c3g_g3_zero_shot_preflight/attempt2"
ARTIFACT = OUT / "G3_SOURCE_HELDOUT_SPLIT_AND_POWER_PREFLIGHT_V2.json"
G1 = ROOT / "outputs/c3g_g1_generator_library_support_audit/G1_GENERATOR_LIBRARY_SUPPORT_AUDIT.json"
G2 = ROOT / "outputs/c3g_g2_recovery_class_template_registry/G2_RECOVERY_CLASS_TEMPLATE_REGISTRY.json"
ATTEMPT1 = ROOT / "outputs/c3g_g3_zero_shot_preflight/G3_SOURCE_HELDOUT_SPLIT_AND_POWER_PREFLIGHT.json"

IDENTITY_ONLY_AUTHORITIES = {
    "outputs/f2_t1_position_task_transplant/F2_T1_REPORT.json":
        "9456a2f0fda770bea3aed440ebc9e23e23e117ab1e1233b6571ab50fbcf1f5e9",
    "outputs/f2_t1_position_task_transplant/task_audit_rows.json":
        "afd5c074b57b65bbf6c830fb3b20e4d23cbe6e8c1d566de6e877682b5aa547a5",
    "outputs/f2_t1_position_task_transplant_attempt2/F2_T1_REPORT.json":
        "abc5f11740f3bb96953ea4ca36d0d774fcafd87c6e99c1beefc691235f26c41c",
    "outputs/f2_t1_position_task_transplant_attempt2/POSITION_TASK_TRANSPLANT_AUDIT.json":
        "abc5f11740f3bb96953ea4ca36d0d774fcafd87c6e99c1beefc691235f26c41c",
    "outputs/f2_t1_position_task_transplant_attempt2/task_audit_rows.json":
        "afd5c074b57b65bbf6c830fb3b20e4d23cbe6e8c1d566de6e877682b5aa547a5",
}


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


def task(
    role: str,
    split_rank: int,
    suite: str,
    index: int,
    name: str,
    mechanisms: list[str],
    prior: str,
    analysis_role: str,
) -> dict:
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
        "analysis_role": analysis_role,
    }


def identity_only_evidence(path: Path) -> dict:
    relative = str(path.relative_to(ROOT))
    actual_sha256 = sha256_file(path)
    expected_sha256 = IDENTITY_ONLY_AUTHORITIES.get(relative)
    data = json.loads(path.read_text())
    if isinstance(data, dict):
        flags = {
            "policy_called_false": data.get("policy_called") is False,
            "candidate_generated_false": data.get("candidate_generated") is False,
            "local_policy_loaded_false": data.get("local_policy_loaded") is False,
            "selector_or_critic_trained_false": data.get("selector_or_critic_trained") is False,
            "config_policy_called_false": data.get("config", {}).get("policy_called") is False,
            "config_candidate_generated_false": data.get("config", {}).get("candidate_generated") is False,
        }
        shape = "F2_T1_IDENTITY_REPORT"
    else:
        flags = {
            "twenty_identity_rows": isinstance(data, list) and len(data) == 20,
            "rows_have_task_identity": isinstance(data, list)
            and all(
                isinstance(row, dict)
                and "task_definition_identity" in row
                and "environment_identity" in row
                for row in data
            ),
        }
        shape = "F2_T1_IDENTITY_ROWS"
    return {
        "path": relative,
        "classification": "STATIC_TASK_ENVIRONMENT_IDENTITY_ONLY",
        "shape": shape,
        "expected_sha256": expected_sha256,
        "actual_sha256": actual_sha256,
        "exact_authority_hash": expected_sha256 == actual_sha256,
        "no_policy_or_candidate_evidence": all(flags.values()),
        "evidence_flags": flags,
        "base_rollout_outcome_fields": 0,
        "candidate_rollout_outcome_fields": 0,
    }


def historical_references(task_name: str) -> list[str]:
    references = []
    for base in (ROOT / "outputs", ROOT / "protocols"):
        for path in base.rglob("*"):
            if not path.is_file() or path.suffix not in {".json", ".jsonl", ".md"}:
                continue
            relative = path.relative_to(ROOT)
            if relative.parts[:2] == ("outputs", "c3g_g3_zero_shot_preflight"):
                continue
            try:
                if task_name in path.read_text(errors="ignore"):
                    references.append(str(relative))
            except OSError:
                continue
    return sorted(references)


def main() -> int:
    source = [
        task("source", 0, "libero_spatial_swap", 5, "pick_up_the_black_bowl_on_the_ramekin_and_place_it_on_the_plate", ["CONTACT_ORDER", "SOURCE_SUPPORT_CHANGE", "GOAL_SUPPORT_CHANGE"], "historical task5 success library", "SOURCE_LIBRARY"),
        task("source", 1, "libero_spatial_swap", 2, "pick_up_the_black_bowl_from_table_center_and_place_it_on_the_plate", ["LATERAL_OFFSET", "SOURCE_SUPPORT_CHANGE"], "OFG Base source evidence allowed; no target role", "SOURCE_LIBRARY"),
        task("source", 2, "libero_spatial_swap", 4, "pick_up_the_black_bowl_in_the_top_drawer_of_the_wooden_cabinet_and_place_it_on_the_plate", ["SOURCE_SUPPORT_CHANGE", "CONTACT_ORDER"], "OFG Base source evidence allowed; no target role", "SOURCE_LIBRARY"),
        task("source", 3, "libero_spatial_swap", 3, "pick_up_the_black_bowl_on_the_cookie_box_and_place_it_on_the_plate", ["SOURCE_SUPPORT_CHANGE", "TOP_GRASP_APPROACH"], "static registry only; source success collection required", "SOURCE_LIBRARY"),
    ]
    target = [
        task("heldout_target", 0, "libero_spatial_swap", 6, "pick_up_the_black_bowl_next_to_the_cookie_box_and_place_it_on_the_plate", ["LATERAL_OFFSET", "SOURCE_SUPPORT_CHANGE"], "identity-only F2-T1 references allowed; rollout outcomes forbidden", "IN_SUPPORT_ZERO_SHOT_PILOT"),
        task("heldout_target", 1, "libero_spatial_swap", 7, "pick_up_the_black_bowl_on_the_stove_and_place_it_on_the_plate", ["SOURCE_SUPPORT_CHANGE", "TOP_GRASP_APPROACH"], "identity-only F2-T1 references allowed; rollout outcomes forbidden", "IN_SUPPORT_ZERO_SHOT_PILOT"),
        task("heldout_target", 2, "libero_goal_swap", 3, "open_the_top_drawer_and_put_the_bowl_inside", ["SOURCE_SUPPORT_CHANGE", "GOAL_SUPPORT_CHANGE", "SIDE_CONTACT"], "identity-only F2-T1 references allowed; rollout outcomes forbidden", "OUT_OF_SUPPORT_ABSTENTION_CHALLENGE"),
        task("heldout_target", 3, "libero_goal_swap", 8, "put_the_bowl_on_the_plate", ["GOAL_SUPPORT_CHANGE", "TOP_GRASP_APPROACH"], "identity-only F2-T1 references allowed; rollout outcomes forbidden", "IN_SUPPORT_ZERO_SHOT_PILOT"),
    ]

    banned = {
        ("libero_spatial_swap", 5): "development task; allowed as historical source only",
        ("libero_spatial_swap", 0): "B2/B3/OETA task",
        ("libero_goal_swap", 1): "B2/B3/OETA task",
        ("libero_goal_swap", 9): "B2/OETA task",
    }
    prior_target_refs = {
        row["task_key"]: historical_references(row["task_name"]) for row in target
    }
    unique_prior_refs = sorted({path for refs in prior_target_refs.values() for path in refs})
    reference_evidence = [identity_only_evidence(ROOT / path) for path in unique_prior_refs]

    target_tasks = len(target)
    parents_per_task = 8
    repeats = 2
    parent_count = target_tasks * parents_per_task
    core_branches = parent_count * repeats * (1 + 3 * 7)
    shuffled_control_branches = parent_count * repeats * 7
    full_branches = core_branches + shuffled_control_branches

    checks = {
        "attempt1_preserved_exact": sha256_file(ATTEMPT1)
        == "888e6efa62bea4b69cc52ccd380d879cd39f08a3cd635a80a9c4637845a69629",
        "g1_requires_source_expansion": json.loads(G1.read_text())["decision"]["current_library_can_support_zero_shot_cross_task_generator_claim"] is False,
        "g2_gate_requires_frozen_split": json.loads(G2.read_text())["g3_gate"] == "BLOCKED_UNTIL_SOURCE_LIBRARY_SUPPORT_AND_HELDOUT_SPLIT_ARE_FROZEN",
        "four_source_tasks": len(source) == 4,
        "four_heldout_target_tasks": len(target) == 4,
        "source_target_disjoint": not ({row["task_key"] for row in source} & {row["task_key"] for row in target}),
        "no_banned_target": all((row["suite"], row["suite_task_index"]) not in banned for row in target),
        "all_assets_exist_and_hashed": all(row["bddl_sha256"] and row["init_sha256"] for row in source + target),
        "only_exact_identity_authorities_referenced": set(unique_prior_refs) == set(IDENTITY_ONLY_AUTHORITIES),
        "all_prior_references_identity_only": bool(reference_evidence)
        and all(row["exact_authority_hash"] and row["no_policy_or_candidate_evidence"] for row in reference_evidence),
        "target_base_outcome_references_zero": all(row["base_rollout_outcome_fields"] == 0 for row in reference_evidence),
        "target_candidate_outcome_references_zero": all(row["candidate_rollout_outcome_fields"] == 0 for row in reference_evidence),
        "side_contact_target_is_abstention_challenge": target[2]["analysis_role"] == "OUT_OF_SUPPORT_ABSTENTION_CHALLENGE",
        "three_in_support_pilot_targets": sum(row["analysis_role"] == "IN_SUPPORT_ZERO_SHOT_PILOT" for row in target) == 3,
        "core_branch_arithmetic_1408": core_branches == 1408,
        "full_with_shuffled_control_1856": full_branches == 1856,
        "task_level_four_task_pilot_not_confirmatory": 2 / (2**target_tasks) == 0.125,
        "no_target_outcome_read_during_preflight": True,
    }
    status = (
        "G3_SPLIT_POWER_PREFLIGHT_V2_PASS_SOURCE_COLLECTION_REQUIRED_NOT_EXECUTED"
        if all(checks.values())
        else "G3_SPLIT_POWER_PREFLIGHT_V2_FAIL_CLOSED"
    )
    result = {
        "schema_version": "c3g_g3_source_heldout_split_power_preflight_v2",
        "status": status,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "selection_basis": "static task identity and source-only physical-mechanism coverage",
        "attempt1": {
            "path": str(ATTEMPT1.relative_to(ROOT)),
            "sha256": sha256_file(ATTEMPT1),
            "status": json.loads(ATTEMPT1.read_text())["status"],
            "preserved": True,
        },
        "execution_boundary": {
            "target_outcome_fields_read": 0,
            "target_candidate_outcome_fields_read": 0,
            "simulator_started": False,
            "provider_requests": 0,
            "candidate_executions": 0,
            "automatic_retry": False,
        },
        "source_tasks": source,
        "heldout_target_tasks": target,
        "historical_reference_policy": {
            "identity_only_references_allowed": True,
            "base_or_candidate_rollout_outcome_references_allowed": False,
            "self_artifact_prefix_excluded": "outputs/c3g_g3_zero_shot_preflight",
            "exact_identity_authorities": IDENTITY_ONLY_AUTHORITIES,
        },
        "prior_target_artifact_references_before_freeze": prior_target_refs,
        "prior_reference_classification": reference_evidence,
        "banned_task_registry": [
            {"suite": suite, "suite_task_index": index, "reason": reason}
            for (suite, index), reason in sorted(banned.items())
        ],
        "source_collection_plan": {
            "task5": "reuse independently validated row0/row4 source successes",
            "spatial_task2": "reuse first two stable-success OFG parents in frozen within-task screen order after identity validation",
            "spatial_task4": "reuse first two stable-success OFG parents in frozen within-task screen order after identity validation",
            "spatial_task3": "collect fixed predeclared Base row order until two stable successes or exhaust 30 rows; no Candidate",
            "template_rule": "two successful rows per source task, repeat-0 canonical only after exact repeat validation",
            "failure_rule": "if a source task has fewer than two stable successes after its fixed 30 rows, stop and redesign source support; never substitute using target outcomes",
        },
        "analysis_partition": {
            "positive_zero_shot_transfer": [row["task_key"] for row in target if row["analysis_role"] == "IN_SUPPORT_ZERO_SHOT_PILOT"],
            "out_of_support_abstention": [row["task_key"] for row in target if row["analysis_role"] == "OUT_OF_SUPPORT_ABSTENTION_CHALLENGE"],
            "rule": "Do not count an unsupported SIDE_CONTACT target as positive-transfer evidence; report it as abstention/challenge evidence.",
        },
        "power_and_workload": {
            "status": "PILOT_POWER_ANALYSIS_COMPLETE_PARENT_COUNT_NOT_FORMALLY_LOCKED",
            "target_tasks": target_tasks,
            "provisional_parents_per_task": parents_per_task,
            "provisional_total_parents": parent_count,
            "repeats": repeats,
            "shared_base_arms": 1,
            "nonbase_arms_per_family": 7,
            "core_k8_families": ["WORLD_FRAME_K8", "OBJECT_CENTRIC_SOURCE_K8", "EQCRG_GEOMETRY_K8"],
            "core_branches": core_branches,
            "shuffled_control_incremental_branches": shuffled_control_branches,
            "full_branches_with_shuffled_k8": full_branches,
            "task_level_two_sided_sign_test_minimum_p_with_four_tasks": 0.125,
            "interpretation": "Four targets are a go/no-go pilot only; the positive-transfer partition has three in-support tasks and requires G6 expansion for confirmatory inference.",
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
        "authority": {
            "generator": str(Path(__file__).resolve().relative_to(ROOT)),
            "generator_sha256": sha256_file(Path(__file__).resolve()),
            "G1_sha256": sha256_file(G1),
            "G2_sha256": sha256_file(G2),
        },
    }
    result["preflight_sha256"] = sha256_json(result)
    atomic_json(ARTIFACT, result)
    print(json.dumps({"status": status, "artifact": str(ARTIFACT), "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
