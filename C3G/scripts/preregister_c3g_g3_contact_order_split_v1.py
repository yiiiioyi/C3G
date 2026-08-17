#!/usr/bin/env python3
"""Outcome-blind G3-B split freeze for CONTACT_ORDER object-centric pick-and-place."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = Path("/home/yixiuhong/c3g_benchmarks/LIBERO-PRO-DATA")
SOURCE_RECON = ROOT / "outputs/c3g_g3_source_library_expansion/preregistration/G3_CONTACT_ORDER_SOURCE_SUPPORT_RECONCILIATION_V1.json"
SOURCE_RECON_VALIDATION = ROOT / "outputs/c3g_g3_source_library_expansion/preregistration/G3_CONTACT_ORDER_SOURCE_SUPPORT_RECONCILIATION_V1_INDEPENDENT_VALIDATION.json"
PRIOR_SPLIT = ROOT / "outputs/c3g_g3_zero_shot_preflight/attempt2/G3_SOURCE_HELDOUT_SPLIT_AND_POWER_PREFLIGHT_V2.json"
PRIOR_SPLIT_VALIDATION = ROOT / "outputs/c3g_g3_zero_shot_preflight/attempt2/G3_SOURCE_HELDOUT_SPLIT_AND_POWER_PREFLIGHT_V2_INDEPENDENT_VALIDATION.json"
OUT = ROOT / "outputs/c3g_g3_contact_order_split/v1/G3_CONTACT_ORDER_SOURCE_HELDOUT_SPLIT_PREFLIGHT_V1.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def task_identity(prior: dict, key: str) -> dict:
    for task in prior["heldout_target_tasks"]:
        if task["task_key"] == key:
            return dict(task)
    raise KeyError(key)


def static_contact_order_member(task: dict) -> bool:
    name = task["task_name"]
    bddl = Path(task["bddl_path"]).read_text().lower()
    return (
        task["suite"] == "libero_spatial_swap"
        and "pick_up_the_black_bowl" in name
        and "place_it_on_the_plate" in name
        and "drawer" not in name
        and "open" not in name
        and "side_contact" not in task.get("physical_mechanisms", [])
        and "plate_1" in bddl
    )


def main() -> int:
    source = json.loads(SOURCE_RECON.read_text())
    source_validation = json.loads(SOURCE_RECON_VALIDATION.read_text())
    prior = json.loads(PRIOR_SPLIT.read_text())
    prior_validation = json.loads(PRIOR_SPLIT_VALIDATION.read_text())
    targets = [task_identity(prior, "libero_spatial_swap/task6"), task_identity(prior, "libero_spatial_swap/task7")]
    target_parent_order = {
        "libero_spatial_swap/task6": [
            {"parent_rank": 0, "episode_index": 0, "environment_seed": 20266060},
            {"parent_rank": 1, "episode_index": 1, "environment_seed": 20266061},
        ],
        "libero_spatial_swap/task7": [
            {"parent_rank": 0, "episode_index": 0, "environment_seed": 20267070},
            {"parent_rank": 1, "episode_index": 1, "environment_seed": 20267071},
        ],
    }
    arms = [
        {"arm_index": 0, "arm_id": "BASE_FROZEN_PROVIDER", "role": "baseline", "deployable": True},
        {"arm_index": 1, "arm_id": "SOURCE_TEMPLATE_TASK4", "role": "source_template", "deployable": True},
        {"arm_index": 2, "arm_id": "SOURCE_TEMPLATE_TASK5", "role": "source_template", "deployable": True},
        {"arm_index": 3, "arm_id": "GEOMETRY_NOMINAL", "role": "geometry_only", "deployable": True},
        {"arm_index": 4, "arm_id": "GEOMETRY_LATERAL_NEG", "role": "geometry_only", "deployable": True},
        {"arm_index": 5, "arm_id": "SHUFFLED_BLIND_SOURCE", "role": "negative_control", "deployable": False},
        {"arm_index": 6, "arm_id": "ABSTAIN_TO_BASE", "role": "abstain", "deployable": True},
        {"arm_index": 7, "arm_id": "ORACLE_AT_K", "role": "analysis_only_upper_bound", "deployable": False},
    ]
    source_keys = [task["task_key"] for task in source["source_tasks"]]
    target_keys = [task["task_key"] for task in targets]
    pilot_branch_count = 3 * 2 * len(arms) * 3
    checks = {
        "source_reconciliation_pass": source.get("status") == "G3_CONTACT_ORDER_SOURCE_SUPPORT_RECONCILIATION_PASS_TWO_SOURCE_TASKS",
        "source_reconciliation_independent_pass": source_validation.get("status") == "PASS",
        "prior_split_identity_exact": prior.get("preflight_sha256") == sha256_json({key: value for key, value in prior.items() if key != "preflight_sha256"}),
        "prior_split_independent_pass": prior_validation.get("status") == "PASS",
        "two_contact_order_sources": source_keys == ["libero_spatial_swap/task4", "libero_spatial_swap/task5"],
        "two_heldout_contact_order_candidates": len(targets) == 2 and all(static_contact_order_member(task) for task in targets),
        "source_target_disjoint": not (set(source_keys) & set(target_keys)),
        "target_assets_exact": all(
            sha256_file(Path(task["bddl_path"])) == task["bddl_sha256"]
            and sha256_file(Path(task["init_path"])) == task["init_sha256"]
            for task in targets
        ),
        "two_parent_orders_per_target": all(len(rows) == 2 and [row["parent_rank"] for row in rows] == [0, 1] for rows in target_parent_order.values()),
        "k8_arm_map_exact": len(arms) == 8 and [row["arm_index"] for row in arms] == list(range(8)),
        "required_control_roles_present": {row["role"] for row in arms} >= {"baseline", "source_template", "geometry_only", "negative_control", "abstain", "analysis_only_upper_bound"},
        "pilot_branch_arithmetic_144": pilot_branch_count == 144,
        "target_outcomes_not_read": True,
        "candidate_not_executed": True,
        "automatic_retry_false": True,
    }
    result = {
        "schema_version": "c3g_g3_contact_order_source_heldout_split_preflight_v1",
        "status": "G3_CONTACT_ORDER_SPLIT_PREFLIGHT_PASS_G3C_READY_NOT_EXECUTED" if all(checks.values()) else "G3_CONTACT_ORDER_SPLIT_PREFLIGHT_FAIL_CLOSED",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "class_definition": {
            "class_id": "CONTACT_ORDER",
            "name": "object-centric pick-and-place contact ordering",
            "inclusion_rule": "same frozen eef-delta/gripper interface; pick up the black bowl and place it on the plate; predeclared open/contact/close source-template interface; no drawer-opening or SIDE_CONTACT requirement",
            "exclusion_rule": "drawer opening, SIDE_CONTACT, target-outcome-derived membership, or any target demonstration/trajectory in the source library",
        },
        "source_tasks": source["source_tasks"],
        "heldout_target_tasks": targets,
        "target_parent_order": target_parent_order,
        "pilot": {
            "primary_target": "libero_spatial_swap/task6",
            "confirmatory_target": "libero_spatial_swap/task7",
            "source_tasks_per_fold": 2,
            "parents_per_task": 2,
            "repeats": 3,
            "arms": arms,
            "branch_count": pilot_branch_count,
            "selection_freeze": "arm order, task roles, parent orders, repeat count, and K=8 are fixed before target outcome access; Oracle@K is analysis-only and cannot alter execution order.",
        },
        "authority": {
            "source_reconciliation": str(SOURCE_RECON.relative_to(ROOT)),
            "source_reconciliation_sha256": sha256_file(SOURCE_RECON),
            "source_reconciliation_validation": str(SOURCE_RECON_VALIDATION.relative_to(ROOT)),
            "prior_split": str(PRIOR_SPLIT.relative_to(ROOT)),
            "prior_split_sha256": sha256_file(PRIOR_SPLIT),
        },
        "checks": checks,
        "execution_boundary": {
            "simulator_started": False,
            "provider_requests": 0,
            "candidate_executions": 0,
            "target_outcome_fields_read": 0,
            "automatic_retry": False,
        },
    }
    result["preflight_sha256"] = sha256_json(result)
    atomic_json(OUT, result)
    print(json.dumps({"status": result["status"], "artifact": str(OUT), "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
