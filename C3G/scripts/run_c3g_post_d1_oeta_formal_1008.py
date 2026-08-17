#!/usr/bin/env python3
"""Guarded, single-run OETA 21×2×8×3 formal execution."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from c3g.data.real_fresh_lineage import stable_observation_bytes
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.utils.hashing import sha256_file
from scripts import run_c3g_post_d1_b2_eqcrg_formal_144 as engine


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/oeta_observation_equivalent_twins_v1"
PROTOCOL = CONTROL / "OETA_PREREGISTERED_PROTOCOL.json"
ORDER = CONTROL / "OETA_EXECUTION_ORDER.jsonl"
AUTHORIZATION = CONTROL / "OETA_FORMAL_1008_AUTHORIZATION.json"
RUN_ROOT = Path(os.environ.get("C3G_POST_D1_OETA_RUN_ROOT", str(CONTROL / "formal_not_authorized"))).resolve()
PAIR_ROOT = Path(os.environ.get("C3G_POST_D1_OETA_PAIR_ROOT", str(CONTROL / "pair_materialization_not_authorized"))).resolve()
PAIR_VALIDATION = PAIR_ROOT / "OETA_PAIR_GATE_INDEPENDENT_VALIDATION.json"
INVENTORY = PAIR_ROOT / "OETA_FROZEN_TWIN_INVENTORY.jsonl"
OUTPUT = RUN_ROOT / "formal_1008"
PREFLIGHT = RUN_ROOT / "OETA_FORMAL_PREFLIGHT.json"
FAILURE = RUN_ROOT / "OETA_FORMAL_INFRASTRUCTURE_FAILURE.json"
COMPLETION = RUN_ROOT / "OETA_FORMAL_COMPLETION.json"
CONFIG = ROOT / "configs/external_policy_identity.json"
AUTHORITY = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/P1_T5_R3_FIXED_PROBE_AUTHORITY.json"
CONTROLLER = ROOT / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json"
EXPECTED_IDENTITY = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
BASE_ADAPTER_FOR = engine.adapter_for


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def ahash(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value)
    digest = hashlib.sha256()
    digest.update(array.dtype.str.encode("ascii"))
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def target_indices(adapter, target: str) -> list[int]:
    inner = adapter.env.env
    model = inner.sim.model
    root_body = int(inner.obj_body_id[target])
    descendants = {root_body}
    changed = True
    while changed:
        changed = False
        for body, parent in enumerate(np.asarray(model.body_parentid, dtype=np.int64)):
            if int(parent) in descendants and body not in descendants:
                descendants.add(body)
                changed = True
    indices = [index for index, body in enumerate(np.asarray(model.geom_bodyid, dtype=np.int64)) if int(body) in descendants and (int(model.geom_contype[index]) != 0 or int(model.geom_conaffinity[index]) != 0)]
    if not indices:
        raise RuntimeError("OETA target collision geom set empty")
    return sorted(indices)


def contact_hash(adapter) -> str:
    sim = adapter.env.env.sim
    values = []
    for index in range(int(sim.data.ncon)):
        contact = sim.data.contact[index]
        values.append(sorted((sim.model.geom_id2name(int(contact.geom1)) or "", sim.model.geom_id2name(int(contact.geom2)) or "")))
    return hashlib.sha256(json.dumps(sorted(values), separators=(",", ":")).encode()).hexdigest()


def visible_hash(adapter) -> str:
    return hashlib.sha256(stable_observation_bytes(adapter.current_observation())).hexdigest()


def guarded_adapter(parent: dict):
    adapter = BASE_ADAPTER_FOR(parent)
    original_reset = adapter.reset
    original_restore = adapter.restore_state
    holder: dict[str, object] = {}

    def reset():
        result = original_reset()
        holder["canonical"] = np.asarray(adapter.env.env.sim.model.geom_friction, dtype=np.float64).copy()
        holder["indices"] = target_indices(adapter, parent["target_object"])
        return result

    def restore(snapshot):
        result = original_restore(snapshot)
        canonical = np.asarray(holder["canonical"], dtype=np.float64)
        indices = list(holder["indices"])
        friction = adapter.env.env.sim.model.geom_friction
        friction[:] = canonical
        friction[np.asarray(indices, dtype=np.int64), 0] = canonical[np.asarray(indices, dtype=np.int64), 0] * float(parent["sliding_friction_multiplier"])
        adapter.env.env.sim.forward()
        adapter.env._post_process()
        adapter.env._update_observables(force=True)
        adapter._last_observation = adapter.env.env._get_observations()
        actual_closure = adapter.state_closure_hash()
        actual_visible = visible_hash(adapter)
        actual_contact = contact_hash(adapter)
        actual_friction = ahash(np.asarray(friction, dtype=np.float64))
        if actual_closure != parent["closure_sha256"]:
            raise RuntimeError("OETA formal closure identity mismatch")
        if actual_visible != parent["visible_observation_sha256"]:
            raise RuntimeError("OETA formal visible observation identity mismatch")
        if actual_contact != parent["contact_sha256"]:
            raise RuntimeError("OETA formal contact identity mismatch")
        if actual_friction != parent["applied_friction_sha256"]:
            raise RuntimeError("OETA formal friction model identity mismatch")
        engine.atomic_json(Path(parent["formal_identity_evidence_path"]), {
            "status": "OETA_FORMAL_PREACTION_IDENTITY_PASS",
            "side_parent_id": parent["parent_id"],
            "pair_id": parent["pair_id"],
            "side_id": parent["side_id"],
            "sliding_friction_multiplier": parent["sliding_friction_multiplier"],
            "target_geom_count": len(indices),
            "target_geom_indices": indices,
            "closure_expected": parent["closure_sha256"],
            "closure_actual": actual_closure,
            "visible_expected": parent["visible_observation_sha256"],
            "visible_actual": actual_visible,
            "contact_expected": parent["contact_sha256"],
            "contact_actual": actual_contact,
            "friction_expected": parent["applied_friction_sha256"],
            "friction_actual": actual_friction,
            "all_exact": True,
            "env_step_before_identity": 0,
            "provider_request_before_identity": 0,
        })
        return result

    adapter.reset = reset
    adapter.restore_state = restore
    return adapter


def side_parents(inventory: list[dict]) -> dict[str, dict]:
    result = {}
    for pair in inventory:
        for side in pair["sides"]:
            side_parent_id = f"{pair['pair_id']}--{side['side_id']}"
            result[side_parent_id] = {
                "parent_id": side_parent_id,
                "pair_id": pair["pair_id"],
                "pair_kind": pair["pair_kind"],
                "side_id": side["side_id"],
                "sliding_friction_multiplier": float(side["sliding_friction_multiplier"]),
                "suite": pair["suite"],
                "suite_task_index": int(pair["suite_task_index"]),
                "episode_index": int(pair["episode_index"]),
                "environment_seed": int(pair["environment_seed"]),
                "target_object": pair["target_object"],
                "task_id": pair["task_id"],
                "closure_file": pair["closure_file"],
                "closure_sha256": pair["closure_sha256"],
                "visible_observation_sha256": side["visible_observation_sha256"],
                "contact_sha256": side["contact_sha256"],
                "applied_friction_sha256": side["model_evidence"]["applied_friction_sha256"],
            }
    return result


def main() -> int:
    if os.environ.get("C3G_POST_D1_OETA_RUN_ROOT") is None or os.environ.get("C3G_POST_D1_OETA_PAIR_ROOT") is None:
        raise SystemExit("OETA_FORMAL_EXPLICIT_VERSIONED_PATHS_REQUIRED")
    if not AUTHORIZATION.is_file():
        raise SystemExit("OETA_FORMAL_EXPLICIT_AUTHORIZATION_REQUIRED")
    if RUN_ROOT.exists():
        raise SystemExit("OETA_FORMAL_RUN_ROOT_NOT_FRESH")
    authorization = load(AUTHORIZATION)
    if authorization.get("status") != "OETA_FORMAL_1008_EXPLICITLY_AUTHORIZED_ONCE":
        raise SystemExit("OETA_FORMAL_AUTHORIZATION_INVALID")
    required = (PROTOCOL, ORDER, PAIR_VALIDATION, INVENTORY, CONFIG, AUTHORITY, CONTROLLER)
    if not all(path.is_file() for path in required):
        raise SystemExit("OETA_FORMAL_AUTHORITY_MISSING")
    protocol, pair_validation = load(PROTOCOL), load(PAIR_VALIDATION)
    inventory, order = rows(INVENTORY), rows(ORDER)
    parents = side_parents(inventory)
    converted = []
    for coordinate in order:
        side_parent_id = f"{coordinate['pair_id']}--{coordinate['side_id']}"
        converted.append({
            "execution_index": int(coordinate["execution_index"]),
            "parent_id": side_parent_id,
            "arm_id": int(coordinate["arm_id"]),
            "repeat_id": int(coordinate["repeat_id"]),
            "oeta_coordinate_sha256": coordinate["coordinate_sha256"],
        })
    checks = {
        "authorization_protocol_exact": authorization.get("protocol_sha256") == sha256_file(PROTOCOL),
        "authorization_order_exact": authorization.get("execution_order_sha256") == sha256_file(ORDER),
        "authorization_pair_validation_exact": authorization.get("pair_validation_sha256") == sha256_file(PAIR_VALIDATION),
        "protocol_1008_exact": protocol.get("status") == "OETA_PROTOCOL_FROZEN_PAIR_MATERIALIZATION_NOT_AUTHORIZED" and protocol.get("formal_workload") == 1008,
        "pair_gate_pass": pair_validation.get("status") == "OETA_PAIR_GATE_INDEPENDENT_VALIDATION_PASS_FORMAL_1008_AWAITING_EXPLICIT_AUTHORIZATION",
        "inventory_21_pairs_42_sides": len(inventory) == 21 and len(parents) == 42 and all(row.get("pair_gate_pass") is True for row in inventory),
        "order_1008_exact": len(converted) == 1008 and all(row["execution_index"] == index for index, row in enumerate(converted)),
        "coordinates_unique": len({(row["parent_id"], row["arm_id"], row["repeat_id"]) for row in converted}) == 1008,
        "cpu_guard": os.environ.get("C3G_DEVICE") == "cpu" and os.environ.get("CUDA_VISIBLE_DEVICES") == "",
        "fresh": not RUN_ROOT.exists(),
    }
    RUN_ROOT.mkdir(parents=True)
    engine.atomic_json(PREFLIGHT, {"status": "OETA_FORMAL_STATIC_PREFLIGHT_PASS_SERVICE_NOT_YET_PROBED" if all(checks.values()) else "OETA_FORMAL_PREFLIGHT_BLOCKED", "checks": checks, "simulator_reset": 0, "env_step": 0, "provider_request": 0, "candidate_execution": 0, "outcome_read": 0, "automatic_retry": False})
    if not all(checks.values()):
        raise SystemExit(f"OETA_FORMAL_PREFLIGHT_BLOCKED:{checks}")
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(load(CONFIG)))
    authority = load(AUTHORITY)
    observation = (ROOT / authority["observation_file"]).read_bytes()
    health = [dict(client.health()) for _ in range(3)]
    identities = [client.identity().to_dict() for _ in range(3)]
    probes = []
    for index in range(3):
        _, _, _, metadata = client.infer(observation_bytes=observation, instruction=authority["instruction"], deterministic_seed=0, request_id=f"oeta-formal-preflight-{index}")
        probes.append(metadata)
    service_checks = {
        "health_three": all(row.get("status") in {"ok", "healthy"} for row in health),
        "identity_three_exact": len({json.dumps(row, sort_keys=True) for row in identities}) == 1,
        "identity_authority_exact": {row.get("identity_sha256") for row in probes} == {EXPECTED_IDENTITY},
        "fixed_probe_three_exact": all(row["raw_action_hash"] == authority["raw_action_hash"] and row["postprocessed_action_hash"] == authority["postprocessed_action_hash"] and row["environment_action_hash"] == authority["environment_action_hash"] for row in probes),
    }
    preflight = load(PREFLIGHT)
    preflight.update({"status": "OETA_FORMAL_1008_EXECUTION_READY" if all(service_checks.values()) else "OETA_FORMAL_PREFLIGHT_BLOCKED", "service_checks": service_checks, "service_identity": identities[0], "provider_request": 3})
    engine.atomic_json(PREFLIGHT, preflight)
    if not all(service_checks.values()):
        raise SystemExit("OETA_FORMAL_SERVICE_PREFLIGHT_BLOCKED")
    engine.OUTPUT = OUTPUT
    engine.adapter_for = guarded_adapter
    controller = load(CONTROLLER)["closed_loop_controller"]
    OUTPUT.mkdir()
    summaries = []
    started = datetime.now(timezone.utc).isoformat()
    try:
        for coordinate in converted:
            branch_parent = dict(parents[coordinate["parent_id"]])
            branch_parent["formal_identity_evidence_path"] = str(
                OUTPUT / "branches" / branch_parent["parent_id"] / f"arm-{coordinate['arm_id']}" / f"repeat-{coordinate['repeat_id']}.tmp" / "oeta_preaction_identity.json"
            )
            summary = engine.run_branch(client=client, parent=branch_parent, coordinate=coordinate, controller=controller)
            summaries.append(summary)
            engine.atomic_json(OUTPUT / "progress.json", {"complete": len(summaries), "total": 1008, "last_execution_index": coordinate["execution_index"], "scientific_outcome_aggregated": False, "automatic_retry": False})
    except Exception as exc:
        engine.atomic_json(FAILURE, {"status": "OETA_FORMAL_INFRASTRUCTURE_HARD_STOP", "completed_prefix": len(summaries), "failed_coordinate": converted[len(summaries)] if len(summaries) < len(converted) else None, "error_type": type(exc).__name__, "error": str(exc), "completed_prefix_preserved": True, "incomplete_branch_excluded": True, "automatic_retry": False, "metrics_published": False, "scientific_outcome_inspection": 0})
        return 2
    engine.atomic_json(COMPLETION, {"status": "OETA_FORMAL_1008_COMPLETE_PENDING_INDEPENDENT_VALIDATION", "completed": len(summaries), "total": 1008, "pairs": 21, "sides": 42, "formal_k": 8, "repeats": 3, "reuse": 0, "automatic_retry": False, "started_at_utc": started, "completed_at_utc": datetime.now(timezone.utc).isoformat(), "terminal_outcome_aggregation_run": False})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
