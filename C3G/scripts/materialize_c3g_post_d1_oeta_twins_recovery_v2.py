#!/usr/bin/env python3
"""Versioned OETA pair materialization recovery for closure-epoch alignment."""

from __future__ import annotations

import json
import os
import traceback
from pathlib import Path

import numpy as np

from c3g.experiments.c3g_p1_s3_parent import load_snapshot
from c3g.utils.hashing import sha256_file, sha256_json
from scripts import materialize_c3g_post_d1_oeta_twins as base


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/oeta_observation_equivalent_twins_v1"
BASE_PROTOCOL = CONTROL / "OETA_PREREGISTERED_PROTOCOL.json"
RECOVERY_PROTOCOL = CONTROL / "OETA_PAIR_GATE_RECOVERY_V2_PROTOCOL.json"
PLANNED = CONTROL / "OETA_PLANNED_PAIR_INVENTORY.jsonl"
AUTHORIZATION = CONTROL / "OETA_PAIR_MATERIALIZATION_RECOVERY_V2_AUTHORIZATION.json"
VALIDATOR = ROOT / "scripts/validate_c3g_post_d1_oeta_pair_gate.py"
OUT = Path(
    os.environ.get(
        "C3G_POST_D1_OETA_PAIR_ROOT",
        str(CONTROL / "pair_materialization_recovery_v2_not_authorized"),
    )
).resolve()
PAIR_DIR = OUT / "pairs"
T0 = OUT / "OETA_PAIR_MATERIALIZATION_T0.json"
FAILURE = OUT / "OETA_PAIR_MATERIALIZATION_INFRASTRUCTURE_FAILURE.json"
INVENTORY = OUT / "OETA_FROZEN_TWIN_INVENTORY.jsonl"
REPORT = OUT / "OETA_PAIR_MATERIALIZATION_REPORT.json"


def main() -> int:
    if os.environ.get("C3G_POST_D1_OETA_PAIR_ROOT") is None:
        raise SystemExit("OETA_RECOVERY_V2_EXPLICIT_VERSIONED_PAIR_ROOT_REQUIRED")
    if not AUTHORIZATION.is_file():
        raise SystemExit("OETA_RECOVERY_V2_EXPLICIT_AUTHORIZATION_REQUIRED")
    authorization = json.loads(AUTHORIZATION.read_text())
    if authorization.get("status") != "OETA_PAIR_MATERIALIZATION_RECOVERY_V2_EXPLICITLY_AUTHORIZED_ONCE":
        raise SystemExit("OETA_RECOVERY_V2_AUTHORIZATION_INVALID")
    if OUT.exists():
        raise SystemExit("OETA_RECOVERY_V2_OUTPUT_NOT_FRESH")

    protocol = json.loads(BASE_PROTOCOL.read_text())
    recovery = json.loads(RECOVERY_PROTOCOL.read_text())
    planned = [json.loads(line) for line in PLANNED.read_text().splitlines() if line]
    expected_root = str(OUT.relative_to(ROOT))
    checks = {
        "base_protocol_exact": authorization.get("base_protocol_sha256") == sha256_file(BASE_PROTOCOL),
        "recovery_protocol_exact": authorization.get("recovery_protocol_sha256") == sha256_file(RECOVERY_PROTOCOL),
        "materializer_exact": authorization.get("materializer_sha256") == sha256_file(Path(__file__)),
        "validator_exact": authorization.get("validator_sha256") == sha256_file(VALIDATOR),
        "inventory_exact": authorization.get("pair_inventory_sha256") == sha256_file(PLANNED),
        "output_root_exact": authorization.get("pair_root") == expected_root,
        "base_protocol_frozen": protocol.get("formal_workload") == 1008,
        "recovery_semantics_exact": recovery.get("status") == "OETA_PAIR_GATE_RECOVERY_V2_FROZEN_EXECUTION_AUTHORIZED_ONCE",
        "planned_21": len(planned) == 21,
        "outcome_blind": all(
            not row["selection_uses_b2_or_b3_outcome"]
            and not row["selection_uses_candidate_outcome"]
            for row in planned
        ),
        "fresh": not OUT.exists(),
    }
    OUT.mkdir(parents=True)
    base.atomic_json(
        T0,
        {
            "schema_version": "c3g_post_d1_oeta_pair_materialization_recovery_v2_t0",
            "status": "OETA_PAIR_MATERIALIZATION_RECOVERY_V2_READY"
            if all(checks.values())
            else "OETA_PAIR_MATERIALIZATION_RECOVERY_V2_BLOCKED",
            "checks": checks,
            "closure_comparison_epoch": "immediate_post_restore_before_model_application",
            "simulator_reset": 0,
            "env_step": 0,
            "provider_request": 0,
            "candidate_execution": 0,
            "outcome_read": 0,
            "automatic_retry": False,
        },
    )
    if not all(checks.values()):
        raise SystemExit(f"OETA_PAIR_MATERIALIZATION_RECOVERY_V2_BLOCKED:{checks}")

    PAIR_DIR.mkdir()
    inventory: list[dict] = []
    active = None
    try:
        for pair in planned:
            active = pair["pair_id"]
            directory = PAIR_DIR / active
            directory.mkdir()
            adapter = base.adapter_for(pair)
            try:
                adapter.reset()
                snapshot = adapter.save_state()
                canonical = np.asarray(
                    adapter.env.env.sim.model.geom_friction, dtype=np.float64
                ).copy()
                indices = base.target_geom_indices(adapter, pair["target_object"])
                closure_path = directory / "parent_closure.npz"
                base.atomic_npz(
                    closure_path,
                    {
                        key: np.asarray(value)
                        for key, value in snapshot.closure.payload.items()
                    },
                )
                side_rows = []
                for side in (pair["side_a"], pair["side_b"]):
                    adapter.restore_state(snapshot)
                    model = base.apply_friction(
                        adapter,
                        indices,
                        canonical,
                        float(side["sliding_friction_multiplier"]),
                    )
                    initial_position = base.target_position(adapter, pair["target_object"])
                    initial_visible = base.visible_hash(adapter)
                    initial_contact = base.contact_hash(adapter)
                    repeats = []
                    for repeat in range(3):
                        adapter.restore_state(snapshot)
                        base.apply_friction(
                            adapter,
                            indices,
                            canonical,
                            float(side["sliding_friction_multiplier"]),
                        )
                        positions, contacts = [], []
                        finite = True
                        terminal = False
                        for _ in range(60):
                            _, _, done, info = adapter.env.step(base.PASSIVE)
                            positions.append(
                                base.target_position(adapter, pair["target_object"])
                            )
                            contacts.append(base.contact_hash(adapter))
                            finite = finite and bool(
                                np.isfinite(adapter.env.get_sim_state()).all()
                            )
                            terminal = terminal or bool(
                                done
                                or adapter.env.check_success()
                                or info.get("is_success", False)
                            )
                        trajectory = np.stack(positions)
                        drift = np.linalg.norm(
                            trajectory - initial_position[None], axis=1
                        )
                        trajectory_path = (
                            directory
                            / f"{side['side_id']}_passive_repeat_{repeat}.npz"
                        )
                        contacts_path = (
                            directory
                            / f"{side['side_id']}_passive_repeat_{repeat}_contacts.json"
                        )
                        base.atomic_npz(
                            trajectory_path,
                            {"target_positions_xyz_m": trajectory},
                        )
                        base.atomic_json(contacts_path, {"contact_hashes": contacts})
                        repeats.append(
                            {
                                "repeat_id": repeat,
                                "trajectory_sha256": base.ahash(trajectory),
                                "contact_sequence_sha256": base.hashlib.sha256(
                                    json.dumps(contacts, separators=(",", ":")).encode()
                                ).hexdigest(),
                                "trajectory_file": str(
                                    trajectory_path.relative_to(ROOT)
                                ),
                                "trajectory_file_sha256": sha256_file(
                                    trajectory_path
                                ),
                                "contact_file": str(contacts_path.relative_to(ROOT)),
                                "contact_file_sha256": sha256_file(contacts_path),
                                "maximum_target_drift_m": float(np.max(drift)),
                                "finite": finite,
                                "terminal_or_success": terminal,
                                "passive_steps": 60,
                            }
                        )
                    side_rows.append(
                        {
                            **side,
                            "model_evidence": model,
                            "closure_sha256": snapshot.state_hash,
                            "visible_observation_sha256": initial_visible,
                            "contact_sha256": initial_contact,
                            "initial_target_position_xyz_m": initial_position.tolist(),
                            "passive_repeats": repeats,
                            "passive_stable": all(
                                row["finite"]
                                and not row["terminal_or_success"]
                                and row["maximum_target_drift_m"] <= 0.002
                                for row in repeats
                            ),
                            "repeat_equality": len(
                                {
                                    (
                                        row["trajectory_sha256"],
                                        row["contact_sequence_sha256"],
                                    )
                                    for row in repeats
                                }
                            )
                            == 1,
                        }
                    )
            finally:
                adapter.close()

            stored = load_snapshot(closure_path, snapshot.state_hash)
            for side_row in side_rows:
                fresh = base.adapter_for(pair)
                try:
                    fresh.reset()
                    canonical_fresh = np.asarray(
                        fresh.env.env.sim.model.geom_friction, dtype=np.float64
                    ).copy()
                    fresh_indices = base.target_geom_indices(
                        fresh, pair["target_object"]
                    )
                    fresh.restore_state(stored)
                    immediate_closure = fresh.state_closure_hash()
                    side_row["fresh_restore_closure_comparison_epoch"] = (
                        "immediate_post_restore_before_model_application"
                    )
                    side_row["fresh_restore_closure_sha256"] = immediate_closure
                    side_row["fresh_restore_closure_exact"] = (
                        immediate_closure == snapshot.state_hash
                    )
                    fresh_model = base.apply_friction(
                        fresh,
                        fresh_indices,
                        canonical_fresh,
                        float(side_row["sliding_friction_multiplier"]),
                    )
                    side_row["fresh_restore_visible_exact"] = (
                        base.visible_hash(fresh)
                        == side_row["visible_observation_sha256"]
                    )
                    side_row["fresh_restore_contact_exact"] = (
                        base.contact_hash(fresh) == side_row["contact_sha256"]
                    )
                    side_row["fresh_restore_model_exact"] = (
                        fresh_model["applied_friction_sha256"]
                        == side_row["model_evidence"]["applied_friction_sha256"]
                    )
                finally:
                    fresh.close()

            visible_pair_exact = (
                side_rows[0]["visible_observation_sha256"]
                == side_rows[1]["visible_observation_sha256"]
            )
            closure_pair_exact = (
                side_rows[0]["closure_sha256"] == side_rows[1]["closure_sha256"]
            )
            expected_model_relation = (
                side_rows[0]["model_evidence"]["applied_friction_sha256"]
                != side_rows[1]["model_evidence"]["applied_friction_sha256"]
                if pair["pair_kind"] == "hidden_friction_experimental"
                else side_rows[0]["model_evidence"]["applied_friction_sha256"]
                == side_rows[1]["model_evidence"]["applied_friction_sha256"]
            )
            accepted = (
                visible_pair_exact
                and closure_pair_exact
                and expected_model_relation
                and all(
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
            )
            item = {
                **pair,
                "materialized": True,
                "recovery_version": "OETA_PAIR_GATE_RECOVERY_V2",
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
            base.atomic_json(directory / "pair_evidence.json", item)
    except Exception as exc:
        base.atomic_json(
            FAILURE,
            {
                "status": "OETA_PAIR_MATERIALIZATION_RECOVERY_V2_INFRASTRUCTURE_HARD_STOP",
                "active_pair": active,
                "completed_pairs": len(inventory),
                "exception_type": type(exc).__name__,
                "exception": str(exc),
                "traceback": traceback.format_exc(),
                "automatic_retry": False,
                "formal_execution_started": False,
            },
        )
        return 2

    base.atomic_jsonl(INVENTORY, inventory)
    passed = sum(row["pair_gate_pass"] for row in inventory)
    base.atomic_json(
        REPORT,
        {
            "status": "OETA_PAIR_GATE_PASS_21_OF_21_AWAITING_INDEPENDENT_VALIDATION"
            if passed == 21
            else "OETA_PAIR_GATE_FAIL_FORMAL_EXECUTION_BLOCKED",
            "recovery_version": "OETA_PAIR_GATE_RECOVERY_V2",
            "closure_comparison_epoch": "immediate_post_restore_before_model_application",
            "passed": passed,
            "total": 21,
            "failed_pair_ids": [
                row["pair_id"] for row in inventory if not row["pair_gate_pass"]
            ],
            "inventory_sha256": sha256_file(INVENTORY),
            "simulator_reset": 63,
            "passive_env_steps": 7560,
            "provider_request": 0,
            "candidate_execution": 0,
            "outcome_read": 0,
            "formal_execution_started": False,
            "automatic_retry": False,
        },
    )
    return 0 if passed == 21 else 1


if __name__ == "__main__":
    raise SystemExit(main())
