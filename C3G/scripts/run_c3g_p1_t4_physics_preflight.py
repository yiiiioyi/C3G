#!/usr/bin/env python3
"""Run the outcome-blind 18-parent P1 physical legality/restore preflight."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from pathlib import Path

import numpy as np

from c3g.data.real_fresh_lineage import stable_observation_bytes
from c3g.experiments.c3g_p1_perturbation import (
    PerturbationSpec,
    build_perturbed_adapter,
    contact_pairs,
    object_positions,
)
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
EXPECTED_TASK = "0c63b5ce16374ff83d2b46f9a06e4406cfb1386927e6288f514e878d80c23dd0"
EXPECTED_SERVICE = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def pair_present(pairs: list[dict], first: str, second: str) -> bool:
    return any({x["object_a"], x["object_b"]} == {first, second} for x in pairs)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--attempt", type=int, choices=(1, 2, 3, 4), default=1)
    args = parser.parse_args()
    out = args.output_dir.resolve()
    preflight_names = {
        1: "p1_t4_physics_preflight",
        2: "p1_t4_physics_preflight_attempt_2",
        3: "p1_t4_physics_preflight_repair_v1",
        4: "p1_t4_physics_preflight_repair_v2",
    }
    preflight = out / preflight_names[args.attempt]
    if preflight.exists():
        raise SystemExit("P1_T4_PHYSICS_PREFLIGHT_NOT_FRESH")
    if os.environ.get("C3G_DEVICE") != "cpu" or os.environ.get("CUDA_VISIBLE_DEVICES") != "":
        raise SystemExit("P1_T4_CPU_GUARD_FAIL")
    t0 = json.loads((out / "P1_T3_T0_EVIDENCE_LOCK.json").read_text())
    t0v = json.loads((out / "P1_T3_T0_INDEPENDENT_VALIDATION.json").read_text())
    if t0["status"] != "P1_T3_T0_EVIDENCE_LOCK_PASS" or t0v["status"] != "P1_T3_T0_INDEPENDENT_VALIDATION_PASS":
        raise SystemExit("P1_T4_T0_AUTHORITY_INVALID")
    protocol = json.loads((out / "P1_T0_PERTURBATION_FEASIBILITY_PROTOCOL.json").read_text())
    inventory_name = {
        1: "P1_T0_PARENT_INVENTORY.jsonl",
        2: "P1_T0_PARENT_INVENTORY.jsonl",
        3: "P1_T4_REPAIRED_PARENT_INVENTORY.jsonl",
        4: "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl",
    }[args.attempt]
    inventory = rows(out / inventory_name)
    base_protocol = json.loads((ROOT / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json").read_text())
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(
        json.loads((ROOT / "configs/external_policy_identity.json").read_text())
    ))
    health = dict(client.health())
    identity = client.identity()
    identity_sha = sha256_json(identity.to_dict())
    if health.get("status") != "healthy" or identity_sha != EXPECTED_SERVICE:
        raise SystemExit("P1_T4_SERVICE_IDENTITY_OR_HEALTH_FAIL")

    preflight.mkdir(parents=True)
    result_rows = []
    for index, parent in enumerate(inventory):
        start = time.perf_counter()
        spec = PerturbationSpec.from_mapping(parent)
        adapter = build_perturbed_adapter(
            root=ROOT, base_protocol=base_protocol, init_row=parent["canonical_row"], spec=spec
        )
        try:
            observation = adapter.reset()
            if adapter.task_definition is None or adapter.task_definition.identity["identity_sha256"] != EXPECTED_TASK:
                raise RuntimeError("task identity drift")
            observed = object_positions(adapter)
            pairs = contact_pairs(adapter)
            snapshot = adapter.save_state()
            first_closure = snapshot.state_hash
            first_observation = hashlib.sha256(stable_observation_bytes(observation)).hexdigest()
            adapter.restore_state(snapshot)
            restore_once = (
                adapter.state_closure_hash() == first_closure
                and hashlib.sha256(stable_observation_bytes(adapter.current_observation())).hexdigest() == first_observation
            )
            adapter.restore_state(snapshot)
            restore_twice = (
                adapter.state_closure_hash() == first_closure
                and hashlib.sha256(stable_observation_bytes(adapter.current_observation())).hexdigest() == first_observation
            )
            expected_shift = np.asarray(parent["translation_xyz_m"], dtype=np.float64)
            targets = {
                "object_translation": ("black_bowl",),
                "source_support_translation": ("black_bowl", "ramekin"),
                "goal_support_translation": ("plate",),
            }[parent["perturbation_type"]]
            errors = {
                name: float(np.linalg.norm(
                    (observed[name] - adapter.canonical_positions[name]) - expected_shift
                ))
                for name in targets
            }
            bowl_support = pair_present(pairs, "black_bowl", "ramekin")
            bowl_other_collision = any(
                "black_bowl" in {x["object_a"], x["object_b"]}
                and ({x["object_a"], x["object_b"]} - {"black_bowl", "ramekin", "plate"})
                for x in pairs
            )
            finite = all(np.isfinite(value).all() for value in observed.values())
            support_valid = bowl_support
            transform_valid = max(errors.values()) <= 0.005
            static_margin_valid = parent["conservative_post_translation_margin_lower_bound_m"] >= 0.02
            physical_valid = bool(
                finite and support_valid and not bowl_other_collision and transform_valid
                and static_margin_valid and restore_once and restore_twice
            )
            result_rows.append({
                **{key: parent[key] for key in (
                    "pilot_parent_id", "canonical_row", "geometry_bin", "geometry_fingerprint",
                    "perturbation_type", "severity", "magnitude_m", "direction_sign", "translation_xyz_m",
                )},
                "status": "PHYSICALLY_VALID" if physical_valid else "PHYSICALLY_INVALID",
                "physical_valid": physical_valid,
                "finite_poses": finite,
                "bowl_ramekin_support_contact": bowl_support,
                "bowl_non_support_collision": bool(bowl_other_collision),
                "translation_error_m": errors,
                "translation_error_within_5mm": transform_valid,
                "workspace_margin_precheck": static_margin_valid,
                "restore_once_exact": restore_once,
                "restore_twice_exact": restore_twice,
                "parent_state_closure_sha256": first_closure,
                "parent_observation_sha256": first_observation,
                "parent_environment_timestep": adapter._runtime_termination_state()["environment_step"],
                "task_definition_identity_sha256": EXPECTED_TASK,
                "service_identity_sha256": identity_sha,
                "contact_pairs": pairs,
                "wall_seconds": time.perf_counter() - start,
                "simulator_resets": 1,
                "provider_requests": 0,
                "candidate_outcome_fields_read": 0,
                "automatic_retry": False,
            })
            print(json.dumps({
                "parent": parent["pilot_parent_id"],
                "type": parent["perturbation_type"],
                "severity": parent["severity"],
                "valid": physical_valid,
            }), flush=True)
        finally:
            adapter.close()

    result_path = preflight / "P1_T4_PHYSICS_PREFLIGHT_ROWS.jsonl"
    result_path.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in result_rows))
    valid = sum(r["physical_valid"] for r in result_rows)
    report = {
        "schema_version": "c3g_p1_t4_physics_preflight_v1",
        "status": "P1_T4_PHYSICS_PREFLIGHT_PASS" if valid == 18 else "P1_T4_PHYSICAL_RANGE_REPAIR_REQUIRED",
        "parents": 18,
        "physically_valid": valid,
        "physically_invalid": 18 - valid,
        "invalid_parent_ids": [r["pilot_parent_id"] for r in result_rows if not r["physical_valid"]],
        "invalid_by_type_severity": [
            {"pilot_parent_id": r["pilot_parent_id"], "type": r["perturbation_type"], "severity": r["severity"]}
            for r in result_rows if not r["physical_valid"]
        ],
        "all_restore_exact": all(r["restore_once_exact"] and r["restore_twice_exact"] for r in result_rows),
        "service_health": health,
        "service_identity_sha256": identity_sha,
        "simulator_resets": 18,
        "provider_requests": 0,
        "candidate_outcome_fields_read": 0,
        "automatic_retry": False,
        "attempt": args.attempt,
        "formal_execution_started": False,
        "range_repair_authority": protocol["range_adjustment_rule"],
        "next_route": "P1_T4_FORMAL_PILOT_READY" if valid == 18 else "P1_T4_REPAIR_RANGE_FROM_PHYSICAL_EVIDENCE_ONLY",
        "source_sha256": {
            "protocol": sha256_file(out / "P1_T0_PERTURBATION_FEASIBILITY_PROTOCOL.json"),
            "inventory": sha256_file(out / inventory_name),
            "t0": sha256_file(out / "P1_T3_T0_EVIDENCE_LOCK.json"),
            "t0_validation": sha256_file(out / "P1_T3_T0_INDEPENDENT_VALIDATION.json"),
            "implementation": sha256_file(ROOT / "c3g/experiments/c3g_p1_perturbation.py"),
            "runner": sha256_file(Path(__file__)),
        },
        "rows_sha256": sha256_file(result_path),
    }
    report["report_sha256"] = sha256_json(report)
    (preflight / "P1_T4_PHYSICS_PREFLIGHT_REPORT.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": report["status"], "valid": f"{valid}/18", "next_route": report["next_route"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
