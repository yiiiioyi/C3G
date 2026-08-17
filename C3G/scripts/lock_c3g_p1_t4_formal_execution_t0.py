#!/usr/bin/env python3
"""Lock the exact P1-T4 formal K8 pilot implementation and workload."""

from __future__ import annotations

import json
import os
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
PREFLIGHT = OUT / "p1_t4_physics_preflight_repair_v2"
LOCK = OUT / "P1_T4_FORMAL_EXECUTION_T0.json"


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> int:
    if LOCK.exists() or (OUT / "P1_T4_FORMAL_EXECUTION_T0_INDEPENDENT_VALIDATION.json").exists():
        raise SystemExit("P1_T4_FORMAL_T0_NOT_FRESH")
    report = json.loads((PREFLIGHT / "P1_T4_PHYSICS_PREFLIGHT_REPORT.json").read_text())
    validation = json.loads((PREFLIGHT / "P1_T4_PHYSICS_PREFLIGHT_INDEPENDENT_VALIDATION.json").read_text())
    inventory = rows(OUT / "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl")
    preflight_rows = rows(PREFLIGHT / "P1_T4_PHYSICS_PREFLIGHT_ROWS.jsonl")
    mapping = rows(ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset/C3G_Q2_R1_M4_MAPPING.jsonl")
    selected = {r["canonical_row"] for r in inventory}
    mapping_selected = [r for r in mapping if r["canonical_row"] in selected]
    checks = {
        "physics_18_of_18": report["status"] == "P1_T4_PHYSICS_PREFLIGHT_PASS"
        and report["physically_valid"] == 18 and validation["status"] == "PASS",
        "restore_18_of_18": report["all_restore_exact"] and all(
            r["restore_once_exact"] and r["restore_twice_exact"] for r in preflight_rows
        ),
        "parent_inventory_exact": len(inventory) == len(preflight_rows) == 18
        and [r["pilot_parent_id"] for r in inventory] == [r["pilot_parent_id"] for r in preflight_rows],
        "mapping_18x8": len(mapping_selected) == 144
        and {(r["canonical_row"], r["candidate_index"]) for r in mapping_selected}
        == {(parent, candidate) for parent in selected for candidate in range(8)},
        "candidate1_descriptor_exact": {
            r["descriptor_sha256"] for r in mapping_selected if r["candidate_index"] == 1
        } == {"88fb5edb07318d96fc3eb829f4cec04b2e9f87f4d91d7befc7c215404d06fe26"},
        "formal_contract": all(r["formal_fraction"] == 0.5 and r["repeats"] == 3 for r in mapping_selected),
        "cpu_guard": {
            "CUDA_VISIBLE_DEVICES": os.environ.get("CUDA_VISIBLE_DEVICES"),
            "C3G_DEVICE": os.environ.get("C3G_DEVICE"),
            "OMP_NUM_THREADS": os.environ.get("OMP_NUM_THREADS"),
            "MKL_NUM_THREADS": os.environ.get("MKL_NUM_THREADS"),
        } == {"CUDA_VISIBLE_DEVICES": "", "C3G_DEVICE": "cpu", "OMP_NUM_THREADS": "4", "MKL_NUM_THREADS": "4"},
        "formal_output_absent": not (OUT / "p1_t4_execution").exists(),
        "calibration_locked_absent": not (OUT / "calibration").exists() and not (OUT / "locked").exists(),
        "zero_candidate_outcome_access": report["candidate_outcome_fields_read"] == 0,
    }
    passed = sum(checks.values())
    source_paths = {
        "protocol": OUT / "P1_T0_PERTURBATION_FEASIBILITY_PROTOCOL.json",
        "candidate_freeze": OUT / "P1_T1_CANDIDATE_SEMANTIC_FREEZE.json",
        "range_repair_v2": OUT / "P1_T4_PHYSICAL_RANGE_REPAIR_PROTOCOL_V2.json",
        "parent_inventory_v2": OUT / "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl",
        "physics_report": PREFLIGHT / "P1_T4_PHYSICS_PREFLIGHT_REPORT.json",
        "physics_rows": PREFLIGHT / "P1_T4_PHYSICS_PREFLIGHT_ROWS.jsonl",
        "physics_validation": PREFLIGHT / "P1_T4_PHYSICS_PREFLIGHT_INDEPENDENT_VALIDATION.json",
        "m4_mapping": ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset/C3G_Q2_R1_M4_MAPPING.jsonl",
        "perturbation_implementation": ROOT / "c3g/experiments/c3g_p1_perturbation.py",
        "shared_branch_runner": ROOT / "c3g/experiments/f6_r2_execution.py",
        "formal_runner": ROOT / "scripts/run_c3g_p1_t4_formal_pilot.py",
    }
    value = {
        "schema_version": "c3g_p1_t4_formal_execution_t0_v1",
        "status": "P1_T4_FORMAL_EXECUTION_T0_PASS_NOT_RUN" if passed == len(checks) else "P1_T4_FORMAL_EXECUTION_T0_FAIL",
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "workload": {"parents": 18, "K": 8, "repeats": 3, "branches": 432},
        "fraction": 0.5,
        "candidate1_fixed": True,
        "same_parent_exact_restore": True,
        "automatic_retry": False,
        "service_identity_sha256": "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64",
        "source_sha256": {name: sha256_file(path) for name, path in source_paths.items()},
        "counters": {
            "simulator_resets": 0,
            "env_steps": 0,
            "provider_requests": 0,
            "candidate_outcome_access": 0,
            "calibration": 0,
            "locked": 0,
        },
        "authorization": "execute once into fresh p1_t4_execution; preserve any interrupted prefix; no automatic retry",
    }
    value["t0_sha256"] = sha256_json(value)
    LOCK.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": value["status"], "checks": f"{passed}/{len(checks)}", "branches": 432}))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
