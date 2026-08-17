#!/usr/bin/env python3
"""Single, non-retrying 144-branch EQCRG falsification pilot."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from c3g.candidates.eqcrg_v2 import compile_frozen_library
from c3g.data.real_fresh_lineage import stable_observation_bytes
from c3g.experiments.c3g_p1_s3_parent import load_snapshot
from c3g.experiments.f4_task5_generator import _controller_action
from c3g.experiments.f4_task5_mechanism_controls import current_world_eef
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.sim.libero_pro_task_transplant import PositionTaskTransplantAdapter, PositionTaskTransplantConfig
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1"
RUN_ROOT = Path(os.environ.get("C3G_POST_D1_B2_RUN_ROOT", str(CONTROL))).resolve()
OUTPUT = RUN_ROOT / "formal_144"
FAILURE = RUN_ROOT / "B2_FORMAL_INFRASTRUCTURE_FAILURE.json"
COMPLETION = RUN_ROOT / "B2_FORMAL_COMPLETION.json"
PROTOCOL = CONTROL / "B2_PROTOCOL.json"
PARENT_VALIDATION = CONTROL / "B2_PARENT_GATE_INDEPENDENT_VALIDATION.json"
INVENTORY = CONTROL / "B2_FROZEN_PARENT_INVENTORY.jsonl"
ORDER = CONTROL / "B2_EXECUTION_ORDER.jsonl"
CONFIG = ROOT / "configs/external_policy_identity.json"
AUTHORITY = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/P1_T5_R3_FIXED_PROBE_AUTHORITY.json"
CONTROLLER = ROOT / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def array_hash(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value, dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def object_geometry(adapter: PositionTaskTransplantAdapter, name: str) -> tuple[np.ndarray, tuple[float, float, float]]:
    inner = adapter.env.env
    body = int(inner.obj_body_id[name])
    transform = np.eye(4, dtype=np.float64)
    transform[:3, :3] = np.asarray(inner.sim.data.body_xmat[body]).reshape(3, 3)
    transform[:3, 3] = np.asarray(inner.sim.data.body_xpos[body])
    descendants = {body}
    changed = True
    while changed:
        changed = False
        for child, parent in enumerate(np.asarray(inner.sim.model.body_parentid, dtype=int)):
            if parent in descendants and child not in descendants:
                descendants.add(child)
                changed = True
    radii = [float(inner.sim.model.geom_rbound[index]) for index, geom_body in enumerate(np.asarray(inner.sim.model.geom_bodyid, dtype=int)) if geom_body in descendants]
    if not radii:
        raise RuntimeError("target object geometry unavailable")
    radius = min(max(radii), 0.2)
    return transform, (radius, radius, radius)


def target_robot_contact(adapter: PositionTaskTransplantAdapter, target: str) -> bool:
    sim = adapter.env.env.sim
    body = int(adapter.env.env.obj_body_id[target])
    target_geoms = {index for index, value in enumerate(np.asarray(sim.model.geom_bodyid, dtype=int)) if value == body}
    for index in range(int(sim.data.ncon)):
        contact = sim.data.contact[index]
        first, second = int(contact.geom1), int(contact.geom2)
        if first in target_geoms or second in target_geoms:
            other = second if first in target_geoms else first
            name = sim.model.geom_id2name(other) or ""
            if "robot0" in name.lower() or "panda" in name.lower():
                return True
    return False


def adapter_for(parent: dict) -> PositionTaskTransplantAdapter:
    return PositionTaskTransplantAdapter(PositionTaskTransplantConfig(
        suite=parent["suite"], task_id=int(parent["suite_task_index"]), episode_index=int(parent["episode_index"]),
        seed=int(parent["environment_seed"]), identity_path=ROOT / "LIBERO_PRO_BENCHMARK_IDENTITY.json", settle_steps=10,
    ))


def preflight() -> tuple[ExternalPolicyServiceClient, dict, list[dict], list[dict]]:
    if OUTPUT.exists() or FAILURE.exists() or COMPLETION.exists():
        raise SystemExit("B2_FORMAL_PATH_NOT_FRESH")
    protocol = load(PROTOCOL)
    validation = load(PARENT_VALIDATION)
    inventory, order = rows(INVENTORY), rows(ORDER)
    checks = {
        "protocol_exact": protocol.get("status") == "B2_EQCRG_144_PROTOCOL_FROZEN_PARENT_MATERIALIZATION_AUTHORIZED" and protocol["formal_workload"] == 144,
        "parent_gate_exact": validation.get("status") == "B2_PARENT_GATE_INDEPENDENT_VALIDATION_PASS_FORMAL_144_AUTHORIZED",
        "inventory_6": len(inventory) == 6 and all(row["parent_gate_pass"] for row in inventory),
        "order_144": len(order) == 144 and all(row["execution_index"] == index for index, row in enumerate(order)),
        "cpu_guard": os.environ.get("C3G_DEVICE") == "cpu" and os.environ.get("CUDA_VISIBLE_DEVICES") == "",
        "fresh": not OUTPUT.exists() and not FAILURE.exists() and not COMPLETION.exists(),
    }
    if not all(checks.values()):
        raise SystemExit(f"B2_FORMAL_PREFLIGHT_STATIC_FAIL:{checks}")
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(load(CONFIG)))
    authority = load(AUTHORITY)
    observation = (ROOT / authority["observation_file"]).read_bytes()
    health = [dict(client.health()) for _ in range(3)]
    identities = [client.identity().to_dict() for _ in range(3)]
    probe = []
    for index in range(3):
        _, _, _, metadata = client.infer(observation_bytes=observation, instruction=authority["instruction"], deterministic_seed=0, request_id=f"b2-preflight-{index}")
        probe.append(metadata)
    checks.update({
        "health_three": all(row.get("status") in {"ok", "healthy"} for row in health),
        "identity_three_exact": len({json.dumps(row, sort_keys=True) for row in identities}) == 1,
        "fixed_probe_three_exact": all(row["raw_action_hash"] == authority["raw_action_hash"] and row["postprocessed_action_hash"] == authority["postprocessed_action_hash"] and row["environment_action_hash"] == authority["environment_action_hash"] for row in probe),
    })
    value = {
        "schema_version": "c3g_post_d1_b2_formal_preflight_v1",
        "status": "B2_FORMAL_144_EXECUTION_READY" if all(checks.values()) else "B2_FORMAL_PREFLIGHT_BLOCKED",
        "checks": checks,
        "service_health": health,
        "service_identity": identities[0],
        "fixed_probe": probe,
        "formal_outcome_read": 0,
        "simulator_reset": 0,
        "env_step": 0,
        "automatic_retry": False,
    }
    atomic_json(RUN_ROOT / "B2_FORMAL_PREFLIGHT.json", value)
    if not all(checks.values()):
        raise SystemExit("B2_FORMAL_PREFLIGHT_BLOCKED")
    return client, protocol, inventory, order


def run_branch(*, client: ExternalPolicyServiceClient, parent: dict, coordinate: dict, controller: dict) -> dict:
    branch_id = f"{parent['parent_id']}-arm-{coordinate['arm_id']}-repeat-{coordinate['repeat_id']}"
    final = OUTPUT / "branches" / parent["parent_id"] / f"arm-{coordinate['arm_id']}" / f"repeat-{coordinate['repeat_id']}"
    temporary = final.with_name(final.name + ".tmp")
    if final.exists() or temporary.exists():
        raise RuntimeError(f"branch path not fresh: {branch_id}")
    temporary.mkdir(parents=True)
    adapter = adapter_for(parent)
    actions, states, contacts, phases, providers = [], [], [], [], []
    success = False
    terminal_reason = None
    try:
        adapter.reset()
        snapshot = load_snapshot(ROOT / parent["closure_file"], parent["closure_sha256"])
        adapter.restore_state(snapshot)
        arm = int(coordinate["arm_id"])
        contact_seen = False
        if arm > 0:
            obj, extents = object_geometry(adapter, parent["target_object"])
            library = compile_frozen_library(object_transform=obj, eef_transform=current_world_eef(adapter), object_half_extents_m=extents)
            candidate = library[arm - 1]
            for phase_index in range(3):
                for phase_step in range(8):
                    contact_seen = contact_seen or target_robot_contact(adapter, parent["target_object"])
                    action, _ = _controller_action(current_world_eef(adapter), candidate.target_transforms[phase_index], gripper=1.0 if contact_seen else -1.0, controller=controller)
                    action = np.asarray(action, dtype=np.float64)
                    _, _, done, info = adapter.env.step(action.astype(np.float32))
                    actions.append(action.copy())
                    states.append(np.asarray(adapter.env.get_sim_state(), dtype=np.float64).copy())
                    contacts.append(target_robot_contact(adapter, parent["target_object"]))
                    phases.append(f"candidate:{candidate.class_id}:{candidate.phase_names[phase_index]}:{phase_step}")
                    success = bool(adapter.env.check_success() or info.get("is_success", False))
                    if success or done:
                        terminal_reason = "SUCCESS" if success else "ENV_DONE"
                        break
                if terminal_reason is not None:
                    break
        decision = 0
        while terminal_reason is None and int(adapter.env.env.timestep) < int(adapter.env.env.horizon):
            observation = stable_observation_bytes(adapter.current_observation())
            raw, post, environment, metadata = client.infer(
                observation_bytes=observation,
                instruction=adapter.task_instruction,
                deterministic_seed=0,
                request_id=f"b2:{branch_id}:decision-{decision}",
            )
            providers.append(metadata)
            for offset, action in enumerate(environment[:10]):
                action = np.asarray(action, dtype=np.float64)
                _, _, done, info = adapter.env.step(action.astype(np.float32))
                actions.append(action.copy())
                states.append(np.asarray(adapter.env.get_sim_state(), dtype=np.float64).copy())
                contacts.append(target_robot_contact(adapter, parent["target_object"]))
                phases.append(f"pi0.5:{decision}:{offset}")
                success = bool(adapter.env.check_success() or info.get("is_success", False))
                if success or done or int(adapter.env.env.timestep) >= int(adapter.env.env.horizon):
                    terminal_reason = "SUCCESS" if success else "TIME_LIMIT_OR_ENV_DONE"
                    break
            decision += 1
        if terminal_reason is None:
            terminal_reason = "TIME_LIMIT"
        action_array = np.stack(actions) if actions else np.empty((0, 7), dtype=np.float64)
        state_array = np.stack(states) if states else np.empty((0, 0), dtype=np.float64)
        np.savez_compressed(temporary / "trajectory.npz", actions=action_array, states=state_array, target_contacts=np.asarray(contacts, dtype=np.bool_))
        atomic_json(temporary / "provider_rows.json", providers)
        summary = {
            "schema_version": "c3g_post_d1_b2_branch_v1",
            "status": "COMPLETE",
            "branch_id": branch_id,
            "execution_index": coordinate["execution_index"],
            "parent_id": parent["parent_id"],
            "task_id": parent["task_id"],
            "arm_id": arm,
            "repeat_id": coordinate["repeat_id"],
            "formal_fraction": 0.5,
            "candidate_prefix_steps": 0 if arm == 0 else min(24, len(actions)),
            "environment_steps": len(actions),
            "provider_requests": len(providers),
            "terminal_success": success,
            "terminal_reason": terminal_reason,
            "action_sequence_sha256": array_hash(action_array),
            "state_trajectory_sha256": array_hash(state_array),
            "contact_event_sha256": hashlib.sha256(json.dumps(contacts, separators=(",", ":")).encode()).hexdigest(),
            "phase_sequence_sha256": hashlib.sha256(json.dumps(phases, separators=(",", ":")).encode()).hexdigest(),
            "parent_closure_sha256": parent["closure_sha256"],
            "infrastructure_failure": False,
            "post_terminal_env_step": 0,
            "post_terminal_provider_request": 0,
            "automatic_retry": False,
        }
        summary["summary_sha256"] = sha256_json(summary)
        atomic_json(temporary / "branch_summary.json", summary)
        manifest = {path.name: sha256_file(path) for path in sorted(temporary.iterdir()) if path.is_file()}
        atomic_json(temporary / "branch_manifest.json", {"status": "COMPLETE", "branch_id": branch_id, "files_sha256": manifest})
        final.parent.mkdir(parents=True, exist_ok=True)
        temporary.replace(final)
        return summary
    finally:
        adapter.close()


def main() -> int:
    client, protocol, inventory_rows, order = preflight()
    parents = {row["parent_id"]: row for row in inventory_rows}
    controller = load(CONTROLLER)["closed_loop_controller"]
    OUTPUT.mkdir(parents=True)
    summaries = []
    started = datetime.now(timezone.utc).isoformat()
    try:
        for coordinate in order:
            summary = run_branch(client=client, parent=parents[coordinate["parent_id"]], coordinate=coordinate, controller=controller)
            summaries.append(summary)
            atomic_json(OUTPUT / "progress.json", {"complete": len(summaries), "total": 144, "last_execution_index": coordinate["execution_index"], "scientific_outcome_aggregated": False, "automatic_retry": False})
    except Exception as exc:
        failure = {
            "schema_version": "c3g_post_d1_b2_formal_failure_v1",
            "status": "B2_FORMAL_INFRASTRUCTURE_HARD_STOP",
            "completed_prefix": len(summaries),
            "failed_coordinate": order[len(summaries)] if len(summaries) < len(order) else None,
            "error_type": type(exc).__name__,
            "error": str(exc),
            "incomplete_branch_excluded": True,
            "automatic_retry": False,
            "metrics_published": False,
        }
        atomic_json(FAILURE, failure)
        return 2
    completion = {
        "schema_version": "c3g_post_d1_b2_formal_completion_v1",
        "status": "B2_FORMAL_144_COMPLETE_PENDING_INDEPENDENT_VALIDATION",
        "completed": len(summaries),
        "total": 144,
        "reuse": 0,
        "automatic_retry": False,
        "started_at_utc": started,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "terminal_outcome_aggregation_run": False,
    }
    atomic_json(COMPLETION, completion)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
