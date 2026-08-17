#!/usr/bin/env python3
"""Lock D4 evidence and authorization without reading K8 outcomes."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUTPUT = P1 / "P1_T4_D4_T0_EVIDENCE_LOCK.json"
ATTEMPT2 = P1 / "p1_t4_dynamic_stability_preflight_attempt_2"


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_D4_T0_NOT_FRESH")
    branch_root = P1 / "p1_t4_execution" / "branches"
    branch_dirs = sorted(path.parent for path in branch_root.rglob("branch_manifest.json"))
    complete = [ATTEMPT2 / "parents" / f"P1P-{index:02d}" for index in range(3)]
    temporary = ATTEMPT2 / "parents" / ".P1P-03.attempt2.tmp"
    sources = {
        "original_inventory": P1 / "P1_T0_PARENT_INVENTORY.jsonl",
        "attempt1_failure_lock": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT1_FAILURE_LOCK.json",
        "attempt1_failure_validation": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT1_FAILURE_INDEPENDENT_VALIDATION.json",
        "attempt2_t0": P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0.json",
        "attempt2_t0_validation": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0_INDEPENDENT_VALIDATION.json",
        "attempt2_partial_audit": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_PARTIAL_STOP_AUDIT.json",
        "attempt2_partial_validation": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_PARTIAL_STOP_INDEPENDENT_VALIDATION_V2.json",
        "gate_protocol": P1 / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_PROTOCOL_V1.json",
        "gate_validation": P1
        / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_INDEPENDENT_VALIDATION.json",
        "perturbation_implementation": ROOT
        / "c3g/experiments/c3g_p1_perturbation.py",
        "t1_runner": ROOT / "scripts/run_c3g_p1_t4_d4_range_map.py",
    }
    if not all(path.is_file() for path in sources.values()):
        raise SystemExit("P1_T4_D4_T0_SOURCE_MISSING")
    if len(branch_dirs) != 72 or not all(path.is_dir() for path in complete):
        raise SystemExit("P1_T4_D4_T0_HISTORY_INCOMPLETE")
    if not temporary.is_dir():
        raise SystemExit("P1_T4_D4_T0_P1P03_TEMP_MISSING")
    attempt2 = json.loads(sources["attempt2_partial_audit"].read_text())
    statuses = {
        key: {
            "status": attempt2["parent_metrics"][key]["status"],
            "pass": attempt2["parent_metrics"][key]["pass"],
        }
        for key in ("P1P-00", "P1P-01", "P1P-02")
    }
    lock = {
        "schema_version": "c3g_p1_t4_d4_t0_evidence_lock_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D4-T0",
            "mode": "preregister",
            "verification_status": "LOCKED_PENDING_INDEPENDENT_VALIDATION",
        },
        "status": "P1_T4_D4_T0_EVIDENCE_LOCKED_NOT_RUN",
        "active_goal": "P1_DYNAMIC_STABILITY_RANGE_REPAIR",
        "goal_tool_update": {
            "accepted": False,
            "reason": "unfinished blocked predecessor goal cannot be replaced by tool",
            "authoritative_local_registration": True,
        },
        "registered_parent_status": statuses,
        "history_preservation": {
            "attempt1_preserved": True,
            "attempt2_preserved": True,
            "formal_k8_branch_directories_count": len(branch_dirs),
            "formal_k8_branch_outcome_fields_read": 0,
            "p1p03_unpublished_temporary_preserved": True,
            "p1p03_unpublished_temporary_reuse_allowed": False,
        },
        "t1_contract": {
            "fresh_output_directory": "p1_t4_d4_range_map_v1",
            "parent_ids": [f"P1P-{index:02d}" for index in range(3, 18)],
            "parents": 15,
            "repeats_per_parent": 3,
            "passive_steps_per_repeat": 60,
            "environment_action": [0, 0, 0, 0, 0, 0, -1],
            "continue_after_unstable_parent": True,
            "formal_k8_route_publication_allowed": False,
        },
        "hard_prohibitions": {
            "pi05_calls": 0,
            "provider_requests": 0,
            "candidate_execution": 0,
            "candidate_outcome_reads": 0,
            "k8_outcome_reads": 0,
            "formal_k8_resume": False,
            "generator_modification": False,
            "candidate_mapping_modification": False,
            "fraction_modification": False,
            "base_policy_modification": False,
            "calibration_or_locked_access": False,
            "automatic_retry": False,
        },
        "source_sha256": {name: sha256_file(path) for name, path in sources.items()},
        "preserved_parent_directory_sha256": {
            path.name: sha256_json(
                {
                    str(file.relative_to(path)): sha256_file(file)
                    for file in sorted(path.rglob("*"))
                    if file.is_file()
                }
            )
            for path in complete
        },
        "p1p03_temporary_manifest_sha256": sha256_json(
            {
                str(file.relative_to(temporary)): sha256_file(file)
                for file in sorted(temporary.rglob("*"))
                if file.is_file()
            }
        ),
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_requests": 0,
        "candidate_execution": 0,
    }
    lock["lock_sha256"] = sha256_json(lock)
    OUTPUT.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": lock["status"], "k8_branches": len(branch_dirs)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
