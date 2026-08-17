#!/usr/bin/env python3
"""Guarded OETA twin materialization and passive validation.

This script cannot run without a separately published explicit authorization.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import traceback
from pathlib import Path

import numpy as np

from c3g.data.real_fresh_lineage import stable_observation_bytes
from c3g.experiments.c3g_p1_s3_parent import load_snapshot
from c3g.sim.libero_pro_task_transplant import PositionTaskTransplantAdapter, PositionTaskTransplantConfig
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/oeta_observation_equivalent_twins_v1"
PROTOCOL = CONTROL / "OETA_PREREGISTERED_PROTOCOL.json"
PLANNED = CONTROL / "OETA_PLANNED_PAIR_INVENTORY.jsonl"
AUTHORIZATION = CONTROL / "OETA_PAIR_MATERIALIZATION_AUTHORIZATION.json"
OUT = Path(os.environ.get("C3G_POST_D1_OETA_PAIR_ROOT", str(CONTROL / "pair_materialization_not_authorized"))).resolve()
PAIR_DIR = OUT / "pairs"
T0 = OUT / "OETA_PAIR_MATERIALIZATION_T0.json"
FAILURE = OUT / "OETA_PAIR_MATERIALIZATION_INFRASTRUCTURE_FAILURE.json"
INVENTORY = OUT / "OETA_FROZEN_TWIN_INVENTORY.jsonl"
REPORT = OUT / "OETA_PAIR_MATERIALIZATION_REPORT.json"
PASSIVE = np.asarray([0, 0, 0, 0, 0, 0, -1], dtype=np.float32)


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_jsonl(path: Path, values: list[dict]) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        for value in values:
            handle.write(json.dumps(value, sort_keys=True) + "\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_npz(path: Path, values: dict[str, np.ndarray]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False) as handle:
        np.savez_compressed(handle, **values)
        temporary = Path(handle.name)
    temporary.replace(path)


def ahash(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value)
    digest = hashlib.sha256()
    digest.update(array.dtype.str.encode("ascii"))
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def adapter_for(pair: dict) -> PositionTaskTransplantAdapter:
    return PositionTaskTransplantAdapter(PositionTaskTransplantConfig(
        suite=pair["suite"],
        task_id=int(pair["suite_task_index"]),
        episode_index=int(pair["episode_index"]),
        seed=int(pair["environment_seed"]),
        identity_path=ROOT / "LIBERO_PRO_BENCHMARK_IDENTITY.json",
        settle_steps=10,
    ))


def target_geom_indices(adapter: PositionTaskTransplantAdapter, target: str) -> list[int]:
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
    indices = [
        index
        for index, body in enumerate(np.asarray(model.geom_bodyid, dtype=np.int64))
        if int(body) in descendants and (int(model.geom_contype[index]) != 0 or int(model.geom_conaffinity[index]) != 0)
    ]
    if not indices:
        raise RuntimeError(f"no collision-enabled target geoms: {target}")
    return sorted(indices)


def refresh(adapter: PositionTaskTransplantAdapter) -> None:
    adapter.env.env.sim.forward()
    adapter.env._post_process()
    adapter.env._update_observables(force=True)
    adapter._last_observation = adapter.env.env._get_observations()


def apply_friction(adapter: PositionTaskTransplantAdapter, indices: list[int], canonical: np.ndarray, multiplier: float) -> dict:
    friction = adapter.env.env.sim.model.geom_friction
    friction[:] = canonical
    friction[np.asarray(indices, dtype=np.int64), 0] = canonical[np.asarray(indices, dtype=np.int64), 0] * multiplier
    refresh(adapter)
    actual = np.asarray(friction, dtype=np.float64).copy()
    expected = canonical.copy()
    expected[np.asarray(indices, dtype=np.int64), 0] *= multiplier
    diff = np.argwhere(actual != canonical)
    expected_diff = np.asarray([[index, 0] for index in indices if multiplier != 1.0], dtype=np.int64).reshape(-1, 2)
    return {
        "canonical_friction_sha256": ahash(canonical),
        "applied_friction_sha256": ahash(actual),
        "target_geom_indices": indices,
        "target_geom_count": len(indices),
        "canonical_target_triplets": canonical[indices].tolist(),
        "applied_target_triplets": actual[indices].tolist(),
        "full_array_exact": bool(np.array_equal(actual, expected)),
        "difference_indices": diff.tolist(),
        "difference_indices_exact": bool(np.array_equal(diff, expected_diff)),
    }


def target_position(adapter: PositionTaskTransplantAdapter, target: str) -> np.ndarray:
    inner = adapter.env.env
    return np.asarray(inner.sim.data.body_xpos[int(inner.obj_body_id[target])], dtype=np.float64).copy()


def contact_hash(adapter: PositionTaskTransplantAdapter) -> str:
    sim = adapter.env.env.sim
    rows = []
    for index in range(int(sim.data.ncon)):
        contact = sim.data.contact[index]
        rows.append(sorted((sim.model.geom_id2name(int(contact.geom1)) or "", sim.model.geom_id2name(int(contact.geom2)) or "")))
    return hashlib.sha256(json.dumps(sorted(rows), separators=(",", ":")).encode()).hexdigest()


def visible_hash(adapter: PositionTaskTransplantAdapter) -> str:
    return hashlib.sha256(stable_observation_bytes(adapter.current_observation())).hexdigest()


def main() -> int:
    if os.environ.get("C3G_POST_D1_OETA_PAIR_ROOT") is None:
        raise SystemExit("OETA_EXPLICIT_VERSIONED_PAIR_ROOT_REQUIRED")
    if not AUTHORIZATION.is_file():
        raise SystemExit("OETA_EXPLICIT_PAIR_MATERIALIZATION_AUTHORIZATION_REQUIRED")
    authorization = json.loads(AUTHORIZATION.read_text())
    if authorization.get("status") != "OETA_PAIR_MATERIALIZATION_EXPLICITLY_AUTHORIZED_ONCE":
        raise SystemExit("OETA_PAIR_MATERIALIZATION_AUTHORIZATION_INVALID")
    if OUT.exists():
        raise SystemExit("OETA_PAIR_MATERIALIZATION_OUTPUT_NOT_FRESH")
    protocol = json.loads(PROTOCOL.read_text())
    planned = [json.loads(line) for line in PLANNED.read_text().splitlines() if line]
    checks = {
        "protocol_exact": protocol.get("status") == "OETA_PROTOCOL_FROZEN_PAIR_MATERIALIZATION_NOT_AUTHORIZED" and protocol.get("formal_workload") == 1008,
        "authorization_protocol_exact": authorization.get("protocol_sha256") == sha256_file(PROTOCOL),
        "authorization_inventory_exact": authorization.get("pair_inventory_sha256") == sha256_file(PLANNED),
        "planned_21": len(planned) == 21,
        "outcome_blind": all(not row["selection_uses_b2_or_b3_outcome"] and not row["selection_uses_candidate_outcome"] for row in planned),
        "fresh": not OUT.exists(),
    }
    OUT.mkdir(parents=True)
    atomic_json(T0, {
        "status": "OETA_PAIR_MATERIALIZATION_READY" if all(checks.values()) else "OETA_PAIR_MATERIALIZATION_BLOCKED",
        "checks": checks,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "automatic_retry": False,
    })
    if not all(checks.values()):
        raise SystemExit(f"OETA_PAIR_MATERIALIZATION_BLOCKED:{checks}")
    PAIR_DIR.mkdir()
    inventory = []
    active = None
    try:
        for pair in planned:
            active = pair["pair_id"]
            directory = PAIR_DIR / active
            directory.mkdir()
            adapter = adapter_for(pair)
            try:
                adapter.reset()
                snapshot = adapter.save_state()
                canonical = np.asarray(adapter.env.env.sim.model.geom_friction, dtype=np.float64).copy()
                indices = target_geom_indices(adapter, pair["target_object"])
                closure_path = directory / "parent_closure.npz"
                atomic_npz(closure_path, {key: np.asarray(value) for key, value in snapshot.closure.payload.items()})
                side_rows = []
                for side in (pair["side_a"], pair["side_b"]):
                    adapter.restore_state(snapshot)
                    model = apply_friction(adapter, indices, canonical, float(side["sliding_friction_multiplier"]))
                    initial_position = target_position(adapter, pair["target_object"])
                    initial_visible = visible_hash(adapter)
                    initial_contact = contact_hash(adapter)
                    repeats = []
                    for repeat in range(3):
                        adapter.restore_state(snapshot)
                        apply_friction(adapter, indices, canonical, float(side["sliding_friction_multiplier"]))
                        positions, contacts = [], []
                        finite = True
                        terminal = False
                        for _ in range(60):
                            _, _, done, info = adapter.env.step(PASSIVE)
                            positions.append(target_position(adapter, pair["target_object"]))
                            contacts.append(contact_hash(adapter))
                            finite = finite and bool(np.isfinite(adapter.env.get_sim_state()).all())
                            terminal = terminal or bool(done or adapter.env.check_success() or info.get("is_success", False))
                        trajectory = np.stack(positions)
                        drift = np.linalg.norm(trajectory - initial_position[None], axis=1)
                        trajectory_path = directory / f"{side['side_id']}_passive_repeat_{repeat}.npz"
                        contacts_path = directory / f"{side['side_id']}_passive_repeat_{repeat}_contacts.json"
                        atomic_npz(trajectory_path, {"target_positions_xyz_m": trajectory})
                        atomic_json(contacts_path, {"contact_hashes": contacts})
                        repeats.append({
                            "repeat_id": repeat,
                            "trajectory_sha256": ahash(trajectory),
                            "contact_sequence_sha256": hashlib.sha256(json.dumps(contacts, separators=(",", ":")).encode()).hexdigest(),
                            "trajectory_file": str(trajectory_path.relative_to(ROOT)),
                            "trajectory_file_sha256": sha256_file(trajectory_path),
                            "contact_file": str(contacts_path.relative_to(ROOT)),
                            "contact_file_sha256": sha256_file(contacts_path),
                            "maximum_target_drift_m": float(np.max(drift)),
                            "finite": finite,
                            "terminal_or_success": terminal,
                            "passive_steps": 60,
                        })
                    side_rows.append({
                        **side,
                        "model_evidence": model,
                        "closure_sha256": snapshot.state_hash,
                        "visible_observation_sha256": initial_visible,
                        "contact_sha256": initial_contact,
                        "initial_target_position_xyz_m": initial_position.tolist(),
                        "passive_repeats": repeats,
                        "passive_stable": all(row["finite"] and not row["terminal_or_success"] and row["maximum_target_drift_m"] <= 0.002 for row in repeats),
                        "repeat_equality": len({(row["trajectory_sha256"], row["contact_sequence_sha256"]) for row in repeats}) == 1,
                    })
            finally:
                adapter.close()
            stored = load_snapshot(closure_path, snapshot.state_hash)
            for side_row in side_rows:
                fresh = adapter_for(pair)
                try:
                    fresh.reset()
                    canonical_fresh = np.asarray(fresh.env.env.sim.model.geom_friction, dtype=np.float64).copy()
                    fresh_indices = target_geom_indices(fresh, pair["target_object"])
                    fresh.restore_state(stored)
                    fresh_model = apply_friction(fresh, fresh_indices, canonical_fresh, float(side_row["sliding_friction_multiplier"]))
                    side_row["fresh_restore_closure_exact"] = fresh.state_closure_hash() == snapshot.state_hash
                    side_row["fresh_restore_visible_exact"] = visible_hash(fresh) == side_row["visible_observation_sha256"]
                    side_row["fresh_restore_contact_exact"] = contact_hash(fresh) == side_row["contact_sha256"]
                    side_row["fresh_restore_model_exact"] = fresh_model["applied_friction_sha256"] == side_row["model_evidence"]["applied_friction_sha256"]
                finally:
                    fresh.close()
            visible_pair_exact = side_rows[0]["visible_observation_sha256"] == side_rows[1]["visible_observation_sha256"]
            closure_pair_exact = side_rows[0]["closure_sha256"] == side_rows[1]["closure_sha256"]
            expected_model_relation = (
                side_rows[0]["model_evidence"]["applied_friction_sha256"] != side_rows[1]["model_evidence"]["applied_friction_sha256"]
                if pair["pair_kind"] == "hidden_friction_experimental"
                else side_rows[0]["model_evidence"]["applied_friction_sha256"] == side_rows[1]["model_evidence"]["applied_friction_sha256"]
            )
            accepted = visible_pair_exact and closure_pair_exact and expected_model_relation and all(
                side["model_evidence"]["full_array_exact"]
                and side["model_evidence"]["difference_indices_exact"]
                and side["passive_stable"]
                and side["repeat_equality"]
                and side["fresh_restore_closure_exact"]
                and side["fresh_restore_visible_exact"]
                and side["fresh_restore_contact_exact"]
                and side["fresh_restore_model_exact"]
                for side in side_rows
            )
            item = {
                **pair,
                "materialized": True,
                "closure_file": str(closure_path.relative_to(ROOT)),
                "closure_file_sha256": sha256_file(closure_path),
                "closure_sha256": snapshot.state_hash,
                "sides": side_rows,
                "visible_pair_exact": visible_pair_exact,
                "closure_pair_exact": closure_pair_exact,
                "expected_model_relation": expected_model_relation,
                "pair_gate_pass": accepted,
                "provider_request": 0,
                "candidate_execution": 0,
                "outcome_read": 0,
            }
            item["inventory_sha256"] = sha256_json(item)
            inventory.append(item)
            atomic_json(directory / "pair_evidence.json", item)
    except Exception as exc:
        atomic_json(FAILURE, {
            "status": "OETA_PAIR_MATERIALIZATION_INFRASTRUCTURE_HARD_STOP",
            "active_pair": active,
            "completed_pairs": len(inventory),
            "exception_type": type(exc).__name__,
            "exception": str(exc),
            "traceback": traceback.format_exc(),
            "automatic_retry": False,
            "formal_execution_started": False,
        })
        return 2
    atomic_jsonl(INVENTORY, inventory)
    passed = sum(row["pair_gate_pass"] for row in inventory)
    atomic_json(REPORT, {
        "status": "OETA_PAIR_GATE_PASS_21_OF_21_AWAITING_INDEPENDENT_VALIDATION" if passed == 21 else "OETA_PAIR_GATE_FAIL_FORMAL_EXECUTION_BLOCKED",
        "passed": passed,
        "total": 21,
        "failed_pair_ids": [row["pair_id"] for row in inventory if not row["pair_gate_pass"]],
        "inventory_sha256": sha256_file(INVENTORY),
        "simulator_reset": 63,
        "passive_env_steps": 7560,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "formal_execution_started": False,
        "automatic_retry": False,
    })
    return 0 if passed == 21 else 1


if __name__ == "__main__":
    raise SystemExit(main())
