#!/usr/bin/env python3
"""Preregister OFG-R1 tasks and the Base-only eligibility screen."""

from __future__ import annotations

import ast
import hashlib
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_ofg_r1_v1/t1_task_preregistration"
T0 = ROOT / "outputs/c3g_ofg_r1_v1/t0_authority_lock/OFG_T0_AUTHORITY_LOCK_INDEPENDENT_VALIDATION.json"
TASK_MAP = Path("/home/yixiuhong/c3g_benchmarks/LIBERO-PRO/libero/libero/benchmark/libero_suite_task_map.py")
DATA = Path("/home/yixiuhong/c3g_benchmarks/LIBERO-PRO-DATA")

TASKS = (
    {
        "registry_id": "OFG-PRIMARY-0",
        "role": "primary",
        "rank": 0,
        "suite": "libero_spatial_swap",
        "suite_task_index": 2,
        "target_object": "akita_black_bowl_1",
        "target_object_type": "akita_black_bowl",
        "target_relation": "on",
        "structural_category": "table-center pick-and-place transport",
    },
    {
        "registry_id": "OFG-PRIMARY-1",
        "role": "primary",
        "rank": 1,
        "suite": "libero_goal_swap",
        "suite_task_index": 2,
        "target_object": "wine_bottle_1",
        "target_object_type": "wine_bottle",
        "target_relation": "on",
        "structural_category": "elongated-object transport to elevated support",
    },
    {
        "registry_id": "OFG-PRIMARY-2",
        "role": "primary",
        "rank": 2,
        "suite": "libero_goal_swap",
        "suite_task_index": 6,
        "target_object": "cream_cheese_1",
        "target_object_type": "cream_cheese",
        "target_relation": "in",
        "structural_category": "container/receptacle placement",
    },
    {
        "registry_id": "OFG-PRIMARY-3",
        "role": "primary",
        "rank": 3,
        "suite": "libero_spatial_swap",
        "suite_task_index": 4,
        "target_object": "akita_black_bowl_1",
        "target_object_type": "akita_black_bowl",
        "target_relation": "on",
        "structural_category": "drawer-source pick-and-place transport",
    },
    {
        "registry_id": "OFG-RESERVE-0",
        "role": "reserve",
        "rank": 0,
        "suite": "libero_goal_swap",
        "suite_task_index": 4,
        "target_object": "akita_black_bowl_1",
        "target_object_type": "akita_black_bowl",
        "target_relation": "on",
        "structural_category": "transport to elevated support",
    },
    {
        "registry_id": "OFG-RESERVE-1",
        "role": "reserve",
        "rank": 1,
        "suite": "libero_spatial_swap",
        "suite_task_index": 3,
        "target_object": "akita_black_bowl_1",
        "target_object_type": "akita_black_bowl",
        "target_relation": "on",
        "structural_category": "support-source pick-and-place transport",
    },
)

BANNED_TASKS = (
    {"suite": "libero_spatial_swap", "suite_task_index": 5, "reason": "R6/S4/C1-C7 development task"},
    {"suite": "libero_spatial_swap", "suite_task_index": 0, "reason": "B2/B3/OETA task"},
    {"suite": "libero_goal_swap", "suite_task_index": 1, "reason": "B2/B3/OETA task"},
    {"suite": "libero_goal_swap", "suite_task_index": 9, "reason": "B2/OETA task"},
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        handle.write(value)
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_json(path: Path, value: object) -> None:
    atomic_text(path, json.dumps(value, indent=2, sort_keys=True) + "\n")


def task_map() -> dict[str, list[str]]:
    tree = ast.parse(TASK_MAP.read_text(), filename=str(TASK_MAP))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "libero_task_map"
            for target in node.targets
        ):
            value = ast.literal_eval(node.value)
            if isinstance(value, dict):
                return value
    raise RuntimeError("official task map unavailable")


def main() -> int:
    if OUT.exists():
        raise SystemExit("OFG_T1_PREREGISTRATION_OUTPUT_NOT_FRESH")
    t0 = json.loads(T0.read_text())
    if t0.get("status") != "OFG_T0_AUTHORITY_LOCK_INDEPENDENT_VALIDATION_PASS_T1_AUTHORIZED":
        raise SystemExit("OFG_T1_T0_PRECONDITION_FAIL")
    mapping = task_map()
    rows = []
    for task in TASKS:
        suite = task["suite"]
        index = int(task["suite_task_index"])
        name = mapping[suite][index]
        bddl = DATA / "bddl_files" / suite / f"{name}.bddl"
        init_state = DATA / "init_files" / suite / f"{name}.pruned_init"
        forbidden = [
            row for row in BANNED_TASKS
            if row["suite"] == suite and int(row["suite_task_index"]) == index
        ]
        rows.append(
            {
                **task,
                "task_name": name,
                "bddl_path": str(bddl),
                "bddl_sha256": sha256_file(bddl),
                "init_state_path": str(init_state),
                "init_state_sha256": sha256_file(init_state),
                "available_init_rows": 50,
                "candidate_outcome_inspected_for_selection": False,
                "previous_candidate_outcome_task": bool(forbidden),
                "previous_candidate_outcome_reason": forbidden[0]["reason"] if forbidden else None,
                "current_k8_top_grasp_contract_compatible": True,
            }
        )

    coverage = {
        "task_count": len(rows),
        "primary_count": sum(row["role"] == "primary" for row in rows),
        "reserve_count": sum(row["role"] == "reserve" for row in rows),
        "suites": sorted({row["suite"] for row in rows}),
        "target_object_types": sorted({row["target_object_type"] for row in rows}),
        "target_relations": sorted({row["target_relation"] for row in rows}),
        "structural_categories": sorted({row["structural_category"] for row in rows}),
    }
    registry = {
        "schema_version": "c3g_ofg_r1_task_registry_v1",
        "status": "OFG_TASK_REGISTRY_FROZEN_BASE_SCREEN_AUTHORIZED",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "selection_basis": "static task identity, K8 top-grasp contract compatibility, structural coverage and prior-task exclusion only",
        "tasks": rows,
        "coverage": coverage,
        "banned_tasks": list(BANNED_TASKS),
        "reserve_substitution_rule": "replace failed primary slots in primary-rank order using reserve-rank order; candidate outcomes are never available; final four must retain at least two suites, three target-object types and two target relations or stop with task-support blocker",
        "task_map_path": str(TASK_MAP),
        "task_map_sha256": sha256_file(TASK_MAP),
        "candidate_outcome_reads": 0,
    }
    atomic_json(OUT / "OFG_TASK_REGISTRY.json", registry)

    execution_rows = []
    for task in rows:
        ranked = sorted(
            range(30),
            key=lambda episode: hashlib.sha256(
                f"C3G-OFG-R1|{task['suite']}|{task['suite_task_index']}|{episode}".encode()
            ).hexdigest(),
        )
        for order_index, episode in enumerate(ranked):
            execution_rows.append(
                {
                    "registry_id": task["registry_id"],
                    "task_role": task["role"],
                    "task_rank": task["rank"],
                    "screen_order_index": order_index,
                    "suite": task["suite"],
                    "suite_task_index": task["suite_task_index"],
                    "episode_index": episode,
                    "environment_seed": 20261100 + rows.index(task) * 100 + episode,
                    "order_sha256": hashlib.sha256(
                        f"C3G-OFG-R1|{task['registry_id']}|{order_index}|{episode}".encode()
                    ).hexdigest(),
                }
            )
    order_path = OUT / "OFG_BASE_SCREEN_ORDER.jsonl"
    atomic_text(order_path, "".join(json.dumps(row, sort_keys=True) + "\n" for row in execution_rows))
    protocol = {
        "schema_version": "c3g_ofg_r1_base_screen_protocol_v1",
        "status": "OFG_BASE_SCREEN_PROTOCOL_FROZEN_EXECUTION_AUTHORIZED_ONCE",
        "design": "four primary tasks plus two ordered reserves; deterministic Base-only screen",
        "screen_episode_cap_per_task": 30,
        "base_repeats_per_episode": 2,
        "eligibility": {
            "stable_base_failures_required": 6,
            "stable_base_successes_required": 2,
            "stable_failure": "0 of 2 Base repeats succeed",
            "stable_success": "2 of 2 Base repeats succeed",
            "unstable": "1 of 2 Base repeats succeeds; exclude and do not add a third repeat",
            "infrastructure_failure": "hard stop without automatic retry",
            "action_rejection": "task ineligible",
        },
        "stopping_rule": "within each task's frozen episode order, stop after 6 stable failures and 2 stable successes; otherwise exhaust 30 and apply ordered reserve rule",
        "parent_selection": "the first six stable failures and first two stable successes in frozen hash order become provisional T2 parents",
        "parent_state_epoch": "post-reset, post-10-step-settle, before any provider request or Base continuation",
        "maximum_episode_steps": 400,
        "provider_chunk_consumption": 10,
        "candidate_execution_authorized": False,
        "candidate_outcome_read_authorized": False,
        "selector_training_authorized": False,
        "b3_formal_authorized": False,
        "oeta_formal_authorized": False,
        "automatic_retry": False,
        "task_registry_sha256": sha256_file(OUT / "OFG_TASK_REGISTRY.json"),
        "execution_order_path": str(order_path.relative_to(ROOT)),
        "execution_order_sha256": sha256_file(order_path),
        "frozen_policy_identity_sha256": sha256_file(ROOT / "configs/external_policy_identity.json"),
        "t0_validation_sha256": sha256_file(T0),
        "estimand": "recovery opportunity among eligible stable Base-failure and Base-success-control parents; not natural task success prevalence",
    }
    atomic_json(OUT / "OFG_BASE_SCREEN_PROTOCOL.json", protocol)
    print(json.dumps({"status": registry["status"], "coverage": coverage}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
