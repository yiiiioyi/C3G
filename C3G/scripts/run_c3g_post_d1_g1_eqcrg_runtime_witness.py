#!/usr/bin/env python3
"""Bounded no-provider runtime witness for the frozen EQCRG-V2 compiler."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from c3g.candidates.eqcrg_v2 import compile_frozen_library
from c3g.experiments.f4_task5_generator import _controller_action
from c3g.experiments.f4_task5_mechanism_controls import current_world_eef
from c3g.sim.libero_pro_task_transplant import PositionTaskTransplantAdapter, PositionTaskTransplantConfig
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_post_d1_staged_research_v1/g1_eqcrg_runtime_witness_v1"
STATIC = ROOT / "outputs/c3g_post_d1_staged_research_v1/b0_b1_static_identity_v1/B0_STATIC_TASK_IDENTITY_AUDIT.json"
DESIGN = ROOT / "outputs/c3g_post_d1_staged_research_v1/b1_g1_executable_contract_v1/G1_EQCRG_V2_FROZEN_DESIGN.json"
MODULE = ROOT / "c3g/candidates/eqcrg_v2.py"
CONTROLLER = ROOT / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json"


def atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def ahash(value: np.ndarray) -> str:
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
    if not radii or max(radii) <= 0.0:
        raise RuntimeError(f"target object has no bounded geometry: {name}")
    radius = min(max(radii), 0.2)
    return transform, (radius, radius, radius)


def target_contact(adapter: PositionTaskTransplantAdapter, target: str) -> bool:
    sim = adapter.env.env.sim
    body = int(adapter.env.env.obj_body_id[target])
    target_geoms = {index for index, value in enumerate(np.asarray(sim.model.geom_bodyid, dtype=int)) if value == body}
    for index in range(int(sim.data.ncon)):
        contact = sim.data.contact[index]
        pair = {int(contact.geom1), int(contact.geom2)}
        if pair & target_geoms:
            other = next(iter(pair - target_geoms), None)
            if other is not None:
                name = sim.model.geom_id2name(other) or ""
                if "robot0" in name.lower() or "panda" in name.lower():
                    return True
    return False


def main() -> int:
    if OUT.exists():
        raise SystemExit("G1_WITNESS_OUTPUT_NOT_FRESH")
    static = json.loads(STATIC.read_text())
    design = json.loads(DESIGN.read_text())
    controller = json.loads(CONTROLLER.read_text())["closed_loop_controller"]
    if design.get("status") != "G1_OUTCOME_BLIND_EXECUTABLE_QUOTIENT_GENERATOR_V2_DESIGN_FROZEN_NOT_IMPLEMENTED":
        raise SystemExit("G1_DESIGN_NOT_FROZEN")
    OUT.mkdir(parents=True)
    t0 = {
        "schema_version": "c3g_post_d1_g1_runtime_witness_t0_v1",
        "status": "G1_EQCRG_BOUNDED_RUNTIME_WITNESS_FROZEN",
        "tasks": 3,
        "declared_non_base_k": 7,
        "prefix_steps_per_class": 3,
        "maximum_candidate_prefixes": 21,
        "maximum_witness_steps": 63,
        "provider_request": 0,
        "outcome_read": 0,
        "automatic_retry": False,
        "sources": {path.name: sha256_file(path) for path in (STATIC, DESIGN, MODULE, CONTROLLER)},
    }
    t0["t0_sha256"] = sha256_json(t0)
    atomic(OUT / "G1_RUNTIME_WITNESS_T0.json", t0)

    rows = []
    failures = []
    for task in static["outcome_blind_position_v2_reselection"]:
        adapter = None
        try:
            adapter = PositionTaskTransplantAdapter(PositionTaskTransplantConfig(
                suite=task["suite"], task_id=task["suite_task_index"], episode_index=0, seed=20260715,
                identity_path=ROOT / "LIBERO_PRO_BENCHMARK_IDENTITY.json", settle_steps=10,
            ))
            adapter.reset()
            snapshot = adapter.save_state()
            target = task["target_object"]
            object_transform, extents = object_geometry(adapter, target)
            eef_transform = current_world_eef(adapter)
            library = compile_frozen_library(object_transform=object_transform, eef_transform=eef_transform, object_half_extents_m=extents)
            for item in library:
                adapter.restore_state(snapshot)
                actions, states, contacts = [], [], []
                for step in range(3):
                    current = current_world_eef(adapter)
                    action, _ = _controller_action(current, item.target_transforms[0], gripper=-1.0, controller=controller)
                    executed = np.asarray(action, dtype=np.float64)
                    adapter.env.step(executed.astype(np.float32))
                    actions.append(executed)
                    states.append(np.asarray(adapter.env.get_sim_state(), dtype=np.float64).copy())
                    contacts.append(target_contact(adapter, target))
                action_array = np.stack(actions)
                state_array = np.stack(states)
                row = {
                    "task_id": task["task_id"],
                    "target_object": target,
                    "class_id": item.class_id,
                    "producer": item.producer,
                    "consumer": item.consumer,
                    "target_sha256": item.target_sha256,
                    "action_prefix": action_array.tolist(),
                    "action_prefix_sha256": ahash(action_array),
                    "state_prefix_sha256": ahash(state_array),
                    "contact_event_prefix": contacts,
                    "contact_event_prefix_sha256": hashlib.sha256(json.dumps(contacts, separators=(",", ":")).encode()).hexdigest(),
                    "controller_consumer_executed": True,
                    "prefix_steps": 3,
                    "provider_request": 0,
                    "outcome_read": 0,
                }
                rows.append(row)
        except Exception as exc:
            failures.append({"task_id": task["task_id"], "error_type": type(exc).__name__, "error": str(exc)})
        finally:
            if adapter is not None:
                adapter.close()

    task_classes = {}
    for task in static["outcome_blind_position_v2_reselection"]:
        selected = [row for row in rows if row["task_id"] == task["task_id"]]
        signatures = {(row["action_prefix_sha256"], row["state_prefix_sha256"], row["contact_event_prefix_sha256"]) for row in selected}
        task_classes[task["task_id"]] = {"declared_k": len(selected), "realized_k_eff": len(signatures), "exact": len(selected) == len(signatures) == 7}
    passed = not failures and len(rows) == 21 and all(value["exact"] for value in task_classes.values())
    report = {
        "schema_version": "c3g_post_d1_g1_eqcrg_runtime_witness_v1",
        "status": "G1_EQCRG_RUNTIME_WITNESS_PASS_DECLARED_K_EQUALS_K_EFF" if passed else "G1_EQCRG_RUNTIME_WITNESS_FAIL_QUOTIENT_OR_COMPILER_REPAIR_REQUIRED",
        "task_classes": task_classes,
        "rows": rows,
        "failures": failures,
        "simulator_reset": 3,
        "settle_env_steps": 30,
        "witness_env_steps": len(rows) * 3,
        "candidate_prefixes": len(rows),
        "provider_request": 0,
        "outcome_read": 0,
        "automatic_retry": False,
        "b2_authorized_to_start": False,
    }
    report["report_sha256"] = sha256_json(report)
    atomic(OUT / "G1_RUNTIME_WITNESS_REPORT.json", report)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
