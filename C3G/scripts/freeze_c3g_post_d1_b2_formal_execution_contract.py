#!/usr/bin/env python3
"""Freeze the exact B2 intervention/handoff contract before formal outcomes."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1"
TARGET = CONTROL / "B2_FORMAL_EXECUTION_CONTRACT.json"
RUNNER = ROOT / "scripts/run_c3g_post_d1_b2_eqcrg_formal_144.py"
GENERATOR = ROOT / "c3g/candidates/eqcrg_v2.py"


def main() -> int:
    if TARGET.exists():
        raise SystemExit("B2_FORMAL_EXECUTION_CONTRACT_ALREADY_EXISTS")
    attempt1 = json.loads((CONTROL / "B2_ATTEMPT1_IDENTITY_FAILURE_LOCK.json").read_text())
    if attempt1["complete_formal_branches"] != 0:
        raise SystemExit("B2_FORMAL_OUTCOME_ALREADY_EXISTS")
    value = {
        "schema_version": "c3g_post_d1_b2_formal_execution_contract_v1",
        "status": "B2_FORMAL_EXECUTION_CONTRACT_FROZEN_BEFORE_BRANCHES",
        "workload": {"tasks": 3, "parents_per_task": 2, "arms": 8, "repeats": 3, "branches": 144},
        "arms": {"0": "Base frozen pi0.5 continuation", "1": "EQ_NOMINAL", "2": "EQ_DEPTH_NEG", "3": "EQ_DEPTH_POS", "4": "EQ_YAW_NEG", "5": "EQ_YAW_POS", "6": "EQ_LATERAL_NEG", "7": "EQ_LATERAL_POS"},
        "intervention": {
            "formal_fraction": 0.5,
            "full_compiled_phases": 6,
            "executed_prefix_phases": 3,
            "steps_per_phase": 8,
            "maximum_candidate_prefix_steps": 24,
            "executed_phases": ["pregrasp", "alignment", "contact"],
            "gripper_rule": "OPEN_UNTIL_TARGET_OBJECT_CONTACT_THEN_CLOSE",
            "controller": "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json:closed_loop_controller",
            "early_stop": "environment terminal only; no scientific negative early stop",
        },
        "handoff": {
            "policy": "frozen pi0.5 V3",
            "deterministic_seed": 0,
            "request_execution_prefix": 10,
            "maximum_environment_timestep": 400,
            "post_terminal_env_step": 0,
            "post_terminal_provider_request": 0,
        },
        "evidence": [
            "complete environment action trajectory",
            "complete simulator state trajectory",
            "target-object robot-contact trajectory",
            "candidate-prefix length",
            "provider request metadata",
            "terminal outcome",
            "atomic branch manifest",
        ],
        "infrastructure_hard_stop": ["service unavailable", "identity drift", "restore mismatch", "simulator exception", "action rejection", "filesystem corruption"],
        "scientific_negative_never_stops_workload": True,
        "reuse": 0,
        "automatic_retry": False,
        "aggregation_before_144_completion": False,
        "source_sha256": {
            "runner": sha256_file(RUNNER),
            "generator": sha256_file(GENERATOR),
            "experiment_protocol": sha256_file(CONTROL / "B2_PROTOCOL.json"),
            "analysis_protocol": sha256_file(CONTROL / "B2_FROZEN_ANALYSIS_PROTOCOL.json"),
            "execution_order": sha256_file(CONTROL / "B2_EXECUTION_ORDER.jsonl"),
            "parent_inventory": sha256_file(CONTROL / "B2_FROZEN_PARENT_INVENTORY.jsonl"),
        },
        "formal_outcome_read": 0,
    }
    value["contract_sha256"] = sha256_json(value)
    temporary = TARGET.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(TARGET)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
