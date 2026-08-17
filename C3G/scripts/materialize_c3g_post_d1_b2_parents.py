#!/usr/bin/env python3
"""Materialize and passively validate six outcome-blind B2 parents once."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from c3g.experiments.c3g_p1_perturbation import translate_object_free_joint
from c3g.experiments.c3g_p1_s3_parent import load_snapshot
from c3g.sim.libero_pro_task_transplant import PositionTaskTransplantAdapter, PositionTaskTransplantConfig
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1"
PROTOCOL = OUT / "B2_PROTOCOL.json"
PLANNED = OUT / "B2_PLANNED_PARENT_INVENTORY.jsonl"
PARENT_DIR = OUT / "parents"
PASSIVE = np.asarray([0, 0, 0, 0, 0, 0, -1], dtype=np.float32)


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_npz(path: Path, values: dict[str, np.ndarray]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False) as handle:
        np.savez_compressed(handle, **values)
        handle.flush()
        temporary = Path(handle.name)
    temporary.replace(path)


def tree_hash(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value, dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def contact_hash(adapter: PositionTaskTransplantAdapter) -> str:
    sim = adapter.env.env.sim
    rows = []
    for index in range(int(sim.data.ncon)):
        contact = sim.data.contact[index]
        rows.append(sorted((sim.model.geom_id2name(int(contact.geom1)) or "", sim.model.geom_id2name(int(contact.geom2)) or "")))
    return hashlib.sha256(json.dumps(sorted(rows), separators=(",", ":")).encode()).hexdigest()


def adapter_for(row: dict) -> PositionTaskTransplantAdapter:
    return PositionTaskTransplantAdapter(PositionTaskTransplantConfig(
        suite=row["suite"], task_id=int(row["suite_task_index"]), episode_index=int(row["episode_index"]),
        seed=int(row["environment_seed"]), identity_path=ROOT / "LIBERO_PRO_BENCHMARK_IDENTITY.json", settle_steps=10,
    ))


def target_position(adapter: PositionTaskTransplantAdapter, target: str) -> np.ndarray:
    inner = adapter.env.env
    return np.asarray(inner.sim.data.body_xpos[int(inner.obj_body_id[target])], dtype=np.float64).copy()


def main() -> int:
    final_inventory = OUT / "B2_FROZEN_PARENT_INVENTORY.jsonl"
    report_path = OUT / "B2_PARENT_GATE_REPORT.json"
    if PARENT_DIR.exists() or final_inventory.exists() or report_path.exists():
        raise SystemExit("B2_PARENT_OUTPUT_NOT_FRESH")
    protocol = json.loads(PROTOCOL.read_text())
    planned = [json.loads(line) for line in PLANNED.read_text().splitlines() if line]
    if protocol.get("status") != "B2_EQCRG_144_PROTOCOL_FROZEN_PARENT_MATERIALIZATION_AUTHORIZED" or len(planned) != 6:
        raise SystemExit("B2_PARENT_PROTOCOL_MISMATCH")
    PARENT_DIR.mkdir(parents=True)
    inventory = []
    for row in planned:
        adapter = adapter_for(row)
        try:
            adapter.reset()
            translate_object_free_joint(adapter, row["target_object"], np.asarray(row["translation_xyz_m"], dtype=np.float64))
            adapter.env.env.sim.forward()
            adapter.env._post_process()
            adapter.env._update_observables(force=True)
            for _ in range(10):
                adapter.env.step(PASSIVE)
            adapter.env._update_observables(force=True)
            adapter._last_observation = adapter.env.env._get_observations()
            snapshot = adapter.save_state()
            initial_position = target_position(adapter, row["target_object"])
            initial_contact = contact_hash(adapter)
            repeats = []
            for repeat in range(3):
                adapter.restore_state(snapshot)
                positions = []
                finite = True
                for _ in range(60):
                    adapter.env.step(PASSIVE)
                    position = target_position(adapter, row["target_object"])
                    positions.append(position)
                    finite = finite and bool(np.isfinite(adapter.env.get_sim_state()).all())
                trajectory = np.stack(positions)
                drift = np.linalg.norm(trajectory - initial_position[None], axis=1)
                repeats.append({
                    "repeat_id": repeat,
                    "trajectory_sha256": tree_hash(trajectory),
                    "maximum_target_drift_m": float(np.max(drift)),
                    "finite": finite,
                    "final_contact_sha256": contact_hash(adapter),
                    "passive_steps": 60,
                })
            closure_path = PARENT_DIR / f"{row['parent_id']}.npz"
            atomic_npz(closure_path, {key: np.asarray(value) for key, value in snapshot.closure.payload.items()})
            stored = load_snapshot(closure_path, snapshot.state_hash)
        finally:
            adapter.close()

        fresh = adapter_for(row)
        try:
            fresh.reset()
            fresh.restore_state(stored)
            fresh_closure = fresh.state_closure_hash()
            fresh_observation = fresh.observation_hash()
            fresh_contact = contact_hash(fresh)
        finally:
            fresh.close()
        stable = all(item["finite"] and item["maximum_target_drift_m"] <= 0.002 for item in repeats)
        repeat_equal = len({item["trajectory_sha256"] for item in repeats}) == 1
        exact = fresh_closure == snapshot.state_hash and fresh_observation == snapshot.observation_hash and fresh_contact == initial_contact
        item = {
            **row,
            "materialized": True,
            "closure_file": str(closure_path.relative_to(ROOT)),
            "closure_file_sha256": sha256_file(closure_path),
            "closure_sha256": snapshot.state_hash,
            "observation_sha256": snapshot.observation_hash,
            "contact_sha256": initial_contact,
            "initial_target_position_xyz_m": initial_position.tolist(),
            "passive_repeats": repeats,
            "repeat_equality": repeat_equal,
            "passive_stable": stable,
            "fresh_restore_closure_exact": fresh_closure == snapshot.state_hash,
            "fresh_restore_observation_exact": fresh_observation == snapshot.observation_hash,
            "fresh_restore_contact_exact": fresh_contact == initial_contact,
            "parent_gate_pass": stable and repeat_equal and exact,
            "provider_request": 0,
            "candidate_execution": 0,
            "outcome_read": 0,
        }
        item["inventory_sha256"] = sha256_json(item)
        inventory.append(item)
        atomic_json(PARENT_DIR / f"{row['parent_id']}.json", item)

    with final_inventory.open("w") as handle:
        for item in inventory:
            handle.write(json.dumps(item, sort_keys=True) + "\n")
    passed = sum(item["parent_gate_pass"] for item in inventory)
    report = {
        "schema_version": "c3g_post_d1_b2_parent_gate_v1",
        "status": "B2_PARENT_GATE_PASS_6_OF_6_FORMAL_144_READY" if passed == 6 else "B2_PARENT_GATE_FAIL_FORMAL_EXECUTION_BLOCKED",
        "passed": passed,
        "total": 6,
        "simulator_reset": 12,
        "settle_env_steps": 180,
        "passive_validation_env_steps": 1080,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "automatic_retry": False,
        "formal_execution_started": False,
        "inventory_sha256": sha256_file(final_inventory),
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(report_path, report)
    return 0 if passed == 6 else 1


if __name__ == "__main__":
    raise SystemExit(main())
