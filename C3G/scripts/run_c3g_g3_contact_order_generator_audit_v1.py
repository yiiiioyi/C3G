#!/usr/bin/env python3
"""Run the bounded G3-C outcome-blind compiler/runtime witness audit.

This is deliberately not a Candidate rollout: after each canonical reset it
only compiles frozen declarations and evaluates the frozen controller on three
pre-step target poses. No provider call, ``env.step`` candidate action, or
terminal outcome accessor is reachable from this runner.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

from c3g.candidates.eqcrg_v2 import compile_frozen_library
from c3g.experiments.f4_task5_generator import _controller_action
from c3g.experiments.f4_task5_mechanism_controls import current_world_eef
from c3g.sim.libero_pro_task_transplant import PositionTaskTransplantAdapter, PositionTaskTransplantConfig


ROOT = Path(__file__).resolve().parents[1]
PROTO = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v1/G3_CONTACT_ORDER_GENERATOR_AUDIT_PROTOCOL_V1.json"
AUTH = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v1/G3_CONTACT_ORDER_GENERATOR_AUDIT_AUTHORIZATION_V1.json"
OUT = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v1"
REPORT = OUT / "G3_CONTACT_ORDER_GENERATOR_AUDIT_REPORT_V1.json"
T0 = OUT / "G3_CONTACT_ORDER_GENERATOR_AUDIT_T0_V1.json"
FAILURE = OUT / "G3_CONTACT_ORDER_GENERATOR_AUDIT_FAILURE_V1.json"
IDENTITY = ROOT / "LIBERO_PRO_BENCHMARK_IDENTITY.json"
CONTROLLER = ROOT / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json"


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def hash_array(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value, dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.dtype.str.encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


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
    if not radii or max(radii) <= 0.0:
        raise RuntimeError(f"target object has no bounded geometry: {name}")
    radius = min(max(radii), 0.2)
    return transform, (radius, radius, radius)


def contact_events(adapter: PositionTaskTransplantAdapter, target: str) -> list[dict[str, Any]]:
    sim = adapter.env.env.sim
    events: list[dict[str, Any]] = []
    target_body = int(adapter.env.env.obj_body_id[target])
    target_geoms = {index for index, value in enumerate(np.asarray(sim.model.geom_bodyid, dtype=int)) if value == target_body}
    for index in range(int(sim.data.ncon)):
        contact = sim.data.contact[index]
        events.append({"index": int(index), "geom1": int(contact.geom1), "geom2": int(contact.geom2), "target_in_pair": bool({int(contact.geom1), int(contact.geom2)} & target_geoms)})
    return events


def _task_target(adapter: PositionTaskTransplantAdapter) -> str:
    inner = adapter.env.env
    names = sorted(str(name) for name in inner.obj_body_id.keys())
    bowls = [name for name in names if "bowl" in name.lower()]
    if len(bowls) != 1:
        raise RuntimeError(f"expected one bowl target, got {bowls}")
    return bowls[0]


def main() -> int:
    if REPORT.exists() or FAILURE.exists() or T0.exists():
        raise SystemExit("G3C_OUTPUT_ROOT_NOT_FRESH")
    protocol = json.loads(PROTO.read_text())
    authorization = json.loads(AUTH.read_text())
    if authorization.get("status") != "G3C_OUTCOME_BLIND_GENERATOR_AUDIT_AUTHORIZED_ONCE" or authorization.get("remaining_authority") != 0:
        raise SystemExit("G3C_AUTHORIZATION_INVALID")
    t0 = {
        "schema_version": "c3g_g3_contact_order_generator_audit_t0_v1",
        "status": "G3C_OUTCOME_BLIND_GENERATOR_AUDIT_STARTED",
        "protocol_sha256": sha256_json({key: value for key, value in protocol.items() if key != "protocol_sha256"}),
        "authorization_sha256": sha256_json({key: value for key, value in authorization.items() if key != "authorization_sha256"}),
        "declared_tasks": len(protocol["task_order"]),
        "declared_k": protocol["declared_k"],
        "phases": protocol["runtime_witness"]["phases"],
        "candidate_env_steps": 0,
        "provider_requests": 0,
        "target_outcome_fields_read": 0,
        "automatic_retry": False,
    }
    t0["t0_sha256"] = sha256_json(t0)
    atomic_json(T0, t0)
    rows: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    controller = json.loads(CONTROLLER.read_text())["closed_loop_controller"]
    resets = 0
    settle_steps = 0
    for task in protocol["task_order"]:
        adapter = None
        try:
            parent = task["parent"]
            adapter = PositionTaskTransplantAdapter(PositionTaskTransplantConfig(
                suite=task["suite"], task_id=int(task["suite_task_index"]), episode_index=int(parent["episode_index"]), seed=int(parent["environment_seed"]), identity_path=IDENTITY, settle_steps=10,
            ))
            adapter.reset()
            resets += 1
            settle_steps += 10
            target = _task_target(adapter)
            object_transform, extents = object_geometry(adapter, target)
            eef_transform = current_world_eef(adapter)
            library = {item.class_id: item for item in compile_frozen_library(object_transform=object_transform, eef_transform=eef_transform, object_half_extents_m=extents)}
            state = np.asarray(adapter.env.get_sim_state(), dtype=np.float64).reshape(-1)
            events = contact_events(adapter, target)
            state_hash = hash_array(state)
            contact_hash = sha256_json(events)
            for declaration in protocol["declarations"]:
                item = library[declaration["execution_operator_id"]]
                actions = []
                controller_metrics = []
                for phase_index, gripper in zip((0, 2, 5), (-1.0, -1.0, 1.0)):
                    action, metrics = _controller_action(eef_transform, item.target_transforms[phase_index], gripper=gripper, controller=controller)
                    actions.append(np.asarray(action, dtype=np.float64))
                    controller_metrics.append(metrics)
                action_prefix = np.stack(actions)
                execution_signature = {"target_sha256": item.target_sha256, "action_prefix_sha256": hash_array(action_prefix), "state_sha256": state_hash, "contact_event_sha256": contact_hash}
                rows.append({
                    "task_key": task["task_key"], "task_role": task["role"], "suite": task["suite"], "suite_task_index": task["suite_task_index"], "episode_index": parent["episode_index"], "environment_seed": parent["environment_seed"], "target_object": target,
                    "declaration_id": declaration["declaration_id"], "semantic_token": declaration["semantic_token"], "role": declaration["role"], "value_producer": declaration["value_producer"], "source_task": declaration.get("source_task"), "execution_operator_id": declaration["execution_operator_id"],
                    "producer": item.producer, "consumer": item.consumer, "runtime_witness": {"controller_consumer_invoked": True, "action_shape": list(action_prefix.shape), "action_dtype": str(action_prefix.dtype), "controller_metrics": controller_metrics},
                    "target_sha256": item.target_sha256, "target_transforms": item.target_transforms.tolist(), "action_prefix": action_prefix.tolist(), "action_prefix_sha256": hash_array(action_prefix), "state_vector": state.tolist(), "state_sha256": state_hash, "contact_events": events, "contact_event_sha256": contact_hash, "execution_signature_sha256": sha256_json(execution_signature),
                    "candidate_execution": False, "env_steps": 0, "provider_request": 0, "target_outcome_read": 0,
                })
        except Exception as exc:
            failures.append({"task_key": task["task_key"], "error_type": type(exc).__name__, "error": str(exc)})
        finally:
            if adapter is not None:
                adapter.close()
    by_task: dict[str, dict[str, Any]] = {}
    for task in protocol["task_order"]:
        selected = [row for row in rows if row["task_key"] == task["task_key"]]
        signatures = {row["execution_signature_sha256"] for row in selected}
        by_task[task["task_key"]] = {"declared_k": len(selected), "realized_k_eff": len(signatures), "duplicate_quotient": len(selected) - len(signatures), "declaration_ids": [row["declaration_id"] for row in selected]}
    passed = not failures and len(rows) == 36 and all(item["declared_k"] == 9 and item["realized_k_eff"] == 7 and item["duplicate_quotient"] == 2 for item in by_task.values())
    report = {
        "schema_version": "c3g_g3_contact_order_generator_audit_report_v1", "status": "G3C_OUTCOME_BLIND_GENERATOR_AUDIT_PASS_G3D_READY_NOT_EXECUTED" if passed else "G3C_OUTCOME_BLIND_GENERATOR_AUDIT_FAIL_CLOSED", "protocol_sha256": sha256_file(PROTO), "authorization_sha256": sha256_file(AUTH), "task_classes": by_task, "rows": rows, "failures": failures,
        "simulator_resets": resets, "settle_env_steps": settle_steps, "candidate_env_steps": 0, "candidate_executions": 0, "provider_requests": 0, "target_outcome_fields_read": 0, "automatic_retry": False, "g3d_authorized_to_start": False,
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(REPORT, report)
    if not passed:
        failure = {"schema_version": "c3g_g3_contact_order_generator_audit_failure_v1", "status": "G3C_RUNTIME_FAIL_CLOSED", "report_sha256": report["report_sha256"], "failures": failures, "automatic_retry": False, "candidate_executions": 0, "provider_requests": 0, "target_outcome_fields_read": 0}
        atomic_json(FAILURE, failure)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
