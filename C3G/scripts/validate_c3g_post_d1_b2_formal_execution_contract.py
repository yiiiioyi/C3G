#!/usr/bin/env python3
"""Independent static validator for the frozen B2 formal execution contract."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1"
CONTRACT = CONTROL / "B2_FORMAL_EXECUTION_CONTRACT.json"
RUNNER = ROOT / "scripts/run_c3g_post_d1_b2_eqcrg_formal_144.py"


def main() -> int:
    contract = json.loads(CONTRACT.read_text())
    source = RUNNER.read_text()
    checks = {
        "contract_self_hash": contract["contract_sha256"] == sha256_json({key: value for key, value in contract.items() if key != "contract_sha256"}),
        "runner_hash_exact": contract["source_sha256"]["runner"] == sha256_file(RUNNER),
        "workload_exact": contract["workload"] == {"tasks": 3, "parents_per_task": 2, "arms": 8, "repeats": 3, "branches": 144},
        "arm_mapping_exact": contract["arms"] == {"0": "Base frozen pi0.5 continuation", "1": "EQ_NOMINAL", "2": "EQ_DEPTH_NEG", "3": "EQ_DEPTH_POS", "4": "EQ_YAW_NEG", "5": "EQ_YAW_POS", "6": "EQ_LATERAL_NEG", "7": "EQ_LATERAL_POS"},
        "fraction_and_prefix_exact": contract["intervention"]["formal_fraction"] == 0.5 and contract["intervention"]["executed_prefix_phases"] == 3 and contract["intervention"]["steps_per_phase"] == 8 and contract["intervention"]["maximum_candidate_prefix_steps"] == 24,
        "runner_phase_loops_exact": "for phase_index in range(3):" in source and "for phase_step in range(8):" in source,
        "runner_arm_compiler_exact": "candidate = library[arm - 1]" in source and '"formal_fraction": 0.5' in source,
        "handoff_seed_prefix_exact": "deterministic_seed=0" in source and "for offset, action in enumerate(environment[:10]):" in source,
        "terminal_boundaries_exact": '"post_terminal_env_step": 0' in source and '"post_terminal_provider_request": 0' in source,
        "evidence_arrays_and_atomic_bundle": 'trajectory.npz' in source and 'branch_manifest.json' in source and "temporary.replace(final)" in source,
        "attempt1_zero_branches": json.loads((CONTROL / "B2_ATTEMPT1_IDENTITY_FAILURE_LOCK.json").read_text())["complete_formal_branches"] == 0,
        "no_recovery_output_or_outcome": not (CONTROL / "recovery_v2/formal_144").exists(),
    }
    passed = all(checks.values())
    value = {
        "schema_version": "c3g_post_d1_b2_formal_execution_contract_independent_validation_v1",
        "status": "B2_FORMAL_EXECUTION_CONTRACT_INDEPENDENT_VALIDATION_PASS" if passed else "B2_FORMAL_EXECUTION_CONTRACT_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "passed": sum(checks.values()),
        "total": len(checks),
        "formal_outcome_read": 0,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
    }
    target = CONTROL / "B2_FORMAL_EXECUTION_CONTRACT_INDEPENDENT_VALIDATION.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(target)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
