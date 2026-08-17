#!/usr/bin/env python3
"""Single non-retrying B3 54-parent × K8 × 3 formal execution.

The branch engine is the already exercised B2 EQCRG runner. This launcher
provides B3-specific authorities, paths, workload guards and publications.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.utils.hashing import sha256_file
from scripts import run_c3g_post_d1_b2_eqcrg_formal_144 as engine


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/b3_narrowed_confirmatory_v1"
RUN_ROOT = Path(os.environ.get("C3G_POST_D1_B3_RUN_ROOT", str(CONTROL / "formal_run_not_authorized"))).resolve()
PARENT_ROOT = Path(os.environ.get("C3G_POST_D1_B3_PARENT_ROOT", str(CONTROL / "parent_gate_recovery_v2"))).resolve()
OUTPUT = RUN_ROOT / "formal_1296"
FAILURE = RUN_ROOT / "B3_FORMAL_INFRASTRUCTURE_FAILURE.json"
COMPLETION = RUN_ROOT / "B3_FORMAL_COMPLETION.json"
PREFLIGHT = RUN_ROOT / "B3_FORMAL_PREFLIGHT.json"
PROTOCOL = CONTROL / "B3_PROTOCOL.json"
ORDER = CONTROL / "B3_EXECUTION_ORDER.jsonl"
PARENT_VALIDATION = PARENT_ROOT / "B3_PARENT_GATE_INDEPENDENT_VALIDATION.json"
INVENTORY = PARENT_ROOT / "B3_FROZEN_PARENT_INVENTORY.jsonl"
CONFIG = ROOT / "configs/external_policy_identity.json"
AUTHORITY = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/P1_T5_R3_FIXED_PROBE_AUTHORITY.json"
CONTROLLER = ROOT / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json"
EXPECTED_IDENTITY = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def static_preflight() -> tuple[dict, list[dict], list[dict]]:
    required_environment = {
        "C3G_POST_D1_B3_RUN_ROOT": os.environ.get("C3G_POST_D1_B3_RUN_ROOT"),
        "C3G_POST_D1_B3_PARENT_ROOT": os.environ.get("C3G_POST_D1_B3_PARENT_ROOT"),
    }
    if any(value is None for value in required_environment.values()):
        raise SystemExit("B3_FORMAL_EXPLICIT_VERSIONED_PATHS_REQUIRED")
    if any(path.exists() for path in (RUN_ROOT, OUTPUT, FAILURE, COMPLETION, PREFLIGHT)):
        raise SystemExit("B3_FORMAL_RUN_PATH_NOT_FRESH")
    if not all(path.is_file() for path in (PROTOCOL, ORDER, PARENT_VALIDATION, INVENTORY, CONFIG, AUTHORITY, CONTROLLER)):
        raise SystemExit("B3_FORMAL_REQUIRED_AUTHORITY_MISSING")
    protocol = load(PROTOCOL)
    validation = load(PARENT_VALIDATION)
    inventory, order = rows(INVENTORY), rows(ORDER)
    inventory_ids = {row["parent_id"] for row in inventory}
    coordinate_ids = [(row["parent_id"], int(row["arm_id"]), int(row["repeat_id"])) for row in order]
    checks = {
        "protocol_exact": protocol.get("status") == "B3_NARROWED_PRIMARY_PROTOCOL_FROZEN_PARENT_GATE_AUTHORIZED" and protocol.get("formal_workload") == 1296,
        "parent_gate_independent_pass": validation.get("status") == "B3_PARENT_GATE_INDEPENDENT_VALIDATION_PASS_FORMAL_1296_AUTHORIZED",
        "inventory_54_all_pass": len(inventory) == 54 and len(inventory_ids) == 54 and all(row.get("parent_gate_pass") is True for row in inventory),
        "order_1296_index_exact": len(order) == 1296 and all(int(row["execution_index"]) == index for index, row in enumerate(order)),
        "coordinates_unique_complete": len(set(coordinate_ids)) == 1296 and all(parent_id in inventory_ids and 0 <= arm < 8 and 0 <= repeat < 3 for parent_id, arm, repeat in coordinate_ids),
        "each_parent_8x3": all(sum(row["parent_id"] == parent_id for row in order) == 24 for parent_id in inventory_ids),
        "cpu_guard": os.environ.get("C3G_DEVICE") == "cpu" and os.environ.get("CUDA_VISIBLE_DEVICES") == "",
        "fresh_run_root": not RUN_ROOT.exists(),
        "reuse_zero": True,
        "automatic_retry_false": True,
    }
    RUN_ROOT.mkdir(parents=True)
    engine.atomic_json(PREFLIGHT, {
        "schema_version": "c3g_post_d1_b3_formal_preflight_v1",
        "status": "B3_FORMAL_STATIC_PREFLIGHT_PASS_SERVICE_NOT_YET_PROBED" if all(checks.values()) else "B3_FORMAL_PREFLIGHT_BLOCKED",
        "checks": checks,
        "formal_workload": 1296,
        "protocol_sha256": sha256_file(PROTOCOL),
        "execution_order_sha256": sha256_file(ORDER),
        "parent_inventory_sha256": sha256_file(INVENTORY),
        "parent_validation_sha256": sha256_file(PARENT_VALIDATION),
        "branch_engine_sha256": sha256_file(ROOT / "scripts/run_c3g_post_d1_b2_eqcrg_formal_144.py"),
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "automatic_retry": False,
    })
    if not all(checks.values()):
        raise SystemExit(f"B3_FORMAL_STATIC_PREFLIGHT_BLOCKED:{checks}")
    return protocol, inventory, order


def service_preflight(protocol: dict) -> ExternalPolicyServiceClient:
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(load(CONFIG)))
    authority = load(AUTHORITY)
    observation = (ROOT / authority["observation_file"]).read_bytes()
    health = [dict(client.health()) for _ in range(3)]
    identities = [client.identity().to_dict() for _ in range(3)]
    probes = []
    for index in range(3):
        _, _, _, metadata = client.infer(
            observation_bytes=observation,
            instruction=authority["instruction"],
            deterministic_seed=0,
            request_id=f"b3-formal-preflight-{index}",
        )
        probes.append(metadata)
    identity_hashes = {row.get("identity_sha256") for row in probes}
    checks = {
        "health_three": all(row.get("status") in {"ok", "healthy"} for row in health),
        "identity_three_exact": len({json.dumps(row, sort_keys=True) for row in identities}) == 1,
        "identity_authority_exact": identity_hashes == {EXPECTED_IDENTITY},
        "fixed_probe_three_exact": all(row["raw_action_hash"] == authority["raw_action_hash"] and row["postprocessed_action_hash"] == authority["postprocessed_action_hash"] and row["environment_action_hash"] == authority["environment_action_hash"] for row in probes),
        "formal_fraction_exact": protocol.get("formal_k") == 8,
    }
    current = load(PREFLIGHT)
    current.update({
        "status": "B3_FORMAL_1296_EXECUTION_READY" if all(checks.values()) else "B3_FORMAL_PREFLIGHT_BLOCKED",
        "service_checks": checks,
        "service_health": health,
        "service_identity": identities[0],
        "fixed_probe": probes,
        "provider_request": 3,
    })
    engine.atomic_json(PREFLIGHT, current)
    if not all(checks.values()):
        raise SystemExit("B3_FORMAL_SERVICE_PREFLIGHT_BLOCKED")
    return client


def main() -> int:
    protocol, inventory_rows, order = static_preflight()
    client = service_preflight(protocol)
    parents = {row["parent_id"]: row for row in inventory_rows}
    controller = load(CONTROLLER)["closed_loop_controller"]
    engine.OUTPUT = OUTPUT
    OUTPUT.mkdir(parents=True)
    summaries = []
    started = datetime.now(timezone.utc).isoformat()
    try:
        for coordinate in order:
            summary = engine.run_branch(
                client=client,
                parent=parents[coordinate["parent_id"]],
                coordinate=coordinate,
                controller=controller,
            )
            summaries.append(summary)
            engine.atomic_json(OUTPUT / "progress.json", {
                "complete": len(summaries),
                "total": 1296,
                "last_execution_index": int(coordinate["execution_index"]),
                "scientific_outcome_aggregated": False,
                "automatic_retry": False,
            })
    except Exception as exc:
        engine.atomic_json(FAILURE, {
            "schema_version": "c3g_post_d1_b3_formal_failure_v1",
            "status": "B3_FORMAL_INFRASTRUCTURE_HARD_STOP",
            "completed_prefix": len(summaries),
            "failed_coordinate": order[len(summaries)] if len(summaries) < len(order) else None,
            "error_type": type(exc).__name__,
            "error": str(exc),
            "completed_prefix_preserved": True,
            "incomplete_branch_excluded": True,
            "automatic_retry": False,
            "metrics_published": False,
            "scientific_outcome_inspection": 0,
        })
        return 2
    engine.atomic_json(COMPLETION, {
        "schema_version": "c3g_post_d1_b3_formal_completion_v1",
        "status": "B3_FORMAL_1296_COMPLETE_PENDING_INDEPENDENT_VALIDATION",
        "completed": len(summaries),
        "total": 1296,
        "reuse": 0,
        "automatic_retry": False,
        "started_at_utc": started,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "terminal_outcome_aggregation_run": False,
    })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
