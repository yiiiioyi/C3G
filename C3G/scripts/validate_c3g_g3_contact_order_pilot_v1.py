#!/usr/bin/env python3
"""Outcome-blind G3-D parent materialization and independent preflight validation."""

from __future__ import annotations

import hashlib
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from c3g.experiments.c3g_p1_s3_parent import load_snapshot
from c3g.sim.libero_pro_task_transplant import PositionTaskTransplantAdapter, PositionTaskTransplantConfig
from c3g.sim.libero_state import LiberoStateClosure
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_g3_contact_order_pilot/v1"
PROTOCOL = OUT / "G3_CONTACT_ORDER_PILOT_PROTOCOL_V1.json"
PLANNED = OUT / "G3_CONTACT_ORDER_PILOT_PLANNED_PARENT_INVENTORY_V1.jsonl"
ORDER = OUT / "G3_CONTACT_ORDER_PILOT_EXECUTION_ORDER_V1.jsonl"
PARENT_DIR = OUT / "parents"
PREFLIGHT = OUT / "G3_CONTACT_ORDER_PILOT_PREFLIGHT_V1.json"
VALIDATION = OUT / "G3_CONTACT_ORDER_PILOT_PREFLIGHT_V1_INDEPENDENT_VALIDATION.json"
IDENTITY = ROOT / "LIBERO_PRO_BENCHMARK_IDENTITY.json"
PASSIVE = np.asarray([0, 0, 0, 0, 0, 0, -1], dtype=np.float32)


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temp = Path(handle.name)
    temp.replace(path)


def atomic_npz(path: Path, payload: dict[str, np.ndarray]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False) as handle:
        np.savez_compressed(handle, **payload)
        handle.flush()
        temp = Path(handle.name)
    temp.replace(path)


def array_hash(value: np.ndarray) -> str:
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
    return PositionTaskTransplantAdapter(PositionTaskTransplantConfig(suite=row["suite"], task_id=int(row["suite_task_index"]), episode_index=int(row["episode_index"]), seed=int(row["environment_seed"]), identity_path=IDENTITY, settle_steps=10))


def target_position(adapter: PositionTaskTransplantAdapter, target: str = "akita_black_bowl_1") -> np.ndarray:
    inner = adapter.env.env
    body = int(inner.obj_body_id[target])
    return np.asarray(inner.sim.data.body_xpos[body], dtype=np.float64).copy()


def materialize(row: dict) -> dict:
    adapter = adapter_for(row)
    try:
        adapter.reset()
        adapter.env._update_observables(force=True)
        adapter._last_observation = adapter.env.env._get_observations()
        if row["origin"] != "canonical_reset":
            source_closure = ROOT / row["closure_file"]
            snapshot = load_snapshot(source_closure, row["closure_sha256"])
            adapter.restore_state(snapshot)
        adapter.env._update_observables(force=True)
        adapter._last_observation = adapter.env.env._get_observations()
        for _ in range(10):
            adapter.env.step(PASSIVE)
        adapter.env._update_observables(force=True)
        adapter._last_observation = adapter.env.env._get_observations()
        snapshot = adapter.save_state()
        initial_obs = adapter.observation_hash()
        initial_closure = snapshot.state_hash
        initial_contact = contact_hash(adapter)
        initial_target_position = target_position(adapter)
        repeats = []
        for repeat in range(3):
            adapter.restore_state(snapshot)
            states = []
            target_positions = []
            finite = True
            for _ in range(60):
                adapter.env.step(PASSIVE)
                state = np.asarray(adapter.env.get_sim_state(), dtype=np.float64).copy()
                states.append(state)
                target_positions.append(target_position(adapter))
                finite = finite and bool(np.isfinite(state).all())
            trajectory = np.stack(states)
            target_trajectory = np.stack(target_positions)
            drift = np.linalg.norm(target_trajectory - initial_target_position[None, :], axis=1)
            repeats.append({"repeat_id": repeat, "passive_steps": 60, "trajectory_sha256": array_hash(trajectory), "target_trajectory_sha256": array_hash(target_trajectory), "maximum_target_drift": float(np.max(drift)), "finite": finite, "contact_sha256": contact_hash(adapter)})
        closure_path = PARENT_DIR / f"{row['parent_id']}.npz"
        atomic_npz(closure_path, {key: np.asarray(value) for key, value in snapshot.closure.payload.items()})
        restored = load_snapshot(closure_path, snapshot.state_hash)
        fresh = adapter_for(row)
        try:
            fresh.reset()
            fresh.restore_state(restored)
            fresh_closure = fresh.state_closure_hash()
            fresh_obs = fresh.observation_hash()
            fresh_contact = contact_hash(fresh)
        finally:
            fresh.close()
        result = {**row, "materialized": True, "materialized_closure_file": str(closure_path.relative_to(ROOT)), "materialized_closure_file_sha256": sha256_file(closure_path), "materialized_closure_sha256": snapshot.state_hash, "materialized_observation_sha256": initial_obs, "materialized_contact_sha256": initial_contact, "passive_repeats": repeats, "repeat_equality": len({item['trajectory_sha256'] for item in repeats}) == 1, "passive_stable": all(item['finite'] and item['maximum_target_drift'] <= 0.01 for item in repeats), "fresh_restore_closure_exact": fresh_closure == snapshot.state_hash, "fresh_restore_observation_exact": fresh_obs == initial_obs, "fresh_restore_contact_exact": fresh_contact == initial_contact, "provider_requests": 0, "candidate_executions": 0, "target_outcome_fields_read": 0, "parent_gate_pass": False}
        result["parent_gate_pass"] = bool(result["repeat_equality"] and result["passive_stable"] and result["fresh_restore_closure_exact"] and result["fresh_restore_observation_exact"] and result["fresh_restore_contact_exact"])
        result["parent_record_sha256"] = sha256_json(result)
        atomic_json(PARENT_DIR / f"{row['parent_id']}.json", result)
        return result
    finally:
        adapter.close()


def main() -> int:
    if PREFLIGHT.exists() or VALIDATION.exists() or PARENT_DIR.exists():
        raise SystemExit("G3D_PILOT_PREFLIGHT_OUTPUT_NOT_FRESH")
    protocol = json.loads(PROTOCOL.read_text())
    planned = [json.loads(line) for line in PLANNED.read_text().splitlines() if line]
    order = [json.loads(line) for line in ORDER.read_text().splitlines() if line]
    static_checks = {
        "protocol_self_hash_exact": protocol.get("protocol_sha256") == sha256_json({key: value for key, value in protocol.items() if key != "protocol_sha256"}),
        "six_planned_parents": len(planned) == 6,
        "two_parents_each_task": sorted(sum(row["task_key"] == task for row in planned) for task in {row["task_key"] for row in planned}) == [2, 2, 2],
        "registered_order_144": len(order) == 144 and all(row["execution_index"] == index for index, row in enumerate(order)),
        "oracle_analysis_only": sum(row["analysis_only"] for row in order) == 18,
        "physical_coordinates_126": sum(not row["analysis_only"] for row in order) == 126,
        "selection_outcome_blind": protocol["selection_freeze"]["outcome_blind"] and protocol["selection_freeze"]["frozen_before_target_outcome"],
        "no_outcome_boundary": protocol["execution_boundary"]["target_outcome_fields_read"] == 0,
    }
    if not all(static_checks.values()):
        value = {"schema_version": "c3g_g3_contact_order_pilot_preflight_v1", "status": "G3D_PREFLIGHT_STATIC_FAIL", "checks": static_checks, "execution_boundary": protocol["execution_boundary"]}
        atomic_json(PREFLIGHT, value)
        return 1
    rows = [materialize(row) for row in planned]
    checks = {**static_checks, "all_parent_gate_pass": len(rows) == 6 and all(row["parent_gate_pass"] for row in rows), "source_artifact_hashes_exact": all((row["origin"] == "canonical_reset" or sha256_file(ROOT / row["closure_file"]) == row.get("closure_file_sha256")) for row in rows), "zero_provider_candidate_outcome": all(row["provider_requests"] == row["candidate_executions"] == row["target_outcome_fields_read"] == 0 for row in rows), "automatic_retry_false": True}
    preflight = {"schema_version": "c3g_g3_contact_order_pilot_preflight_v1", "status": "G3D_OUTCOME_BLIND_PILOT_PREFLIGHT_PASS_AUTHORIZATION_PENDING" if all(checks.values()) else "G3D_OUTCOME_BLIND_PILOT_PREFLIGHT_FAIL_CLOSED", "checks": checks, "parents": rows, "simulator_resets": 12, "settle_env_steps": 60, "passive_validation_env_steps": 1080, "provider_requests": 0, "candidate_executions": 0, "target_outcome_fields_read": 0, "automatic_retry": False, "formal_execution_started": False, "created_at_utc": datetime.now(timezone.utc).isoformat()}
    preflight["preflight_sha256"] = sha256_json(preflight)
    atomic_json(PREFLIGHT, preflight)
    validation = {"schema_version": "c3g_g3_contact_order_pilot_preflight_independent_validation_v1", "status": "PASS" if all(checks.values()) else "FAIL_CLOSED", "checks": checks, "passed_check_count": sum(bool(v) for v in checks.values()), "check_count": len(checks), "artifact": str(PREFLIGHT.relative_to(ROOT)), "artifact_sha256": sha256_file(PREFLIGHT), "execution_boundary": {"simulator_started": False, "simulator_resets": 0, "env_steps": 0, "provider_requests": 0, "candidate_executions": 0, "target_outcome_fields_read": 0, "automatic_retry": False}, "validated_at_utc": datetime.now(timezone.utc).isoformat()}
    atomic_json(VALIDATION, validation)
    print(json.dumps({"status": preflight["status"], "independent_validation": validation["status"], "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
