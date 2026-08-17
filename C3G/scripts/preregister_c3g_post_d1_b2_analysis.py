#!/usr/bin/env python3
"""Freeze B2 completion, quotient, ranking, and routing analysis before outcomes."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1"
TARGET = CONTROL / "B2_FROZEN_ANALYSIS_PROTOCOL.json"


def main() -> int:
    if TARGET.exists():
        raise SystemExit("B2_ANALYSIS_PROTOCOL_ALREADY_EXISTS")
    sources = {
        "experiment_protocol": CONTROL / "B2_PROTOCOL.json",
        "execution_order": CONTROL / "B2_EXECUTION_ORDER.jsonl",
        "parent_inventory": CONTROL / "B2_FROZEN_PARENT_INVENTORY.jsonl",
        "parent_validation": CONTROL / "B2_PARENT_GATE_INDEPENDENT_VALIDATION.json",
        "g1_validation": ROOT / "outputs/c3g_post_d1_staged_research_v1/g1_eqcrg_runtime_witness_v1/G1_RUNTIME_WITNESS_INDEPENDENT_VALIDATION.json",
    }
    value = {
        "schema_version": "c3g_post_d1_b2_frozen_analysis_protocol_v1",
        "status": "B2_ANALYSIS_FROZEN_BEFORE_FORMAL_OUTCOMES",
        "statistical_unit": "parent",
        "repeats_are_independent_samples": False,
        "formal_arms": 8,
        "formal_k_definition": "Base plus seven EQCRG classes regardless of realized equivalence",
        "parent_arm_success": "defined only when all three terminal_success repeats are identical; otherwise repeat-unstable and unavailable",
        "realized_prefix_signature": "(candidate_prefix_steps, candidate action-prefix SHA256, candidate state-prefix SHA256, candidate contact-prefix SHA256)",
        "base_prefix": "empty prefix with zero candidate_prefix_steps",
        "realized_k_eff": "number of unique realized-prefix signatures among eight arms for each parent-repeat",
        "duplicate_ratio": "1 - K_eff / 8",
        "semantic_witness_rate": "non-Base arms with 24 candidate steps and recomputable action/state/contact prefix evidence divided by 7",
        "fixed_metrics": [
            "success parents per arm overall and per task",
            "Base-relative Rescue/Harm/net Rescue per arm",
            "strongest fixed arm with ties retained",
            "Oracle@8 parent opportunity",
            "formal K, realized K_eff and duplicate ratio",
            "three-repeat stability",
        ],
        "pairwise_task_ranking_inversion": "for an arm pair (a,b), success_count_task_i(a)-success_count_task_i(b) and the corresponding difference on task_j must have opposite nonzero signs",
        "pilot_gate": {
            "route_b3_cross_task_audit_if": [
                "all parent-repeats in at least two tasks have realized K_eff < 8",
                "at least one preregistered pairwise task-ranking inversion exists",
            ],
            "operator": "OR",
            "otherwise": "B2_NO_CROSS_TASK_EFFECT_STOP_B3_CONTINUE_SELECTOR_METHOD_TREE",
            "scientific_all_fail_is_not_infrastructure_failure": True,
        },
        "claims_forbidden": [
            "B2 is confirmatory",
            "repeat is an independent sample",
            "Oracle@8 is a deployable selector",
            "zero observed Harm is a population guarantee",
            "task generalization from three development tasks",
            "p-value shopping across arms or tasks",
        ],
        "aggregation_may_run_only_after": "144/144 independent completion validation PASS",
        "automatic_b3_execution": False,
        "selector_training": False,
        "calibration": False,
        "locked": False,
        "source_sha256": {name: sha256_file(path) for name, path in sources.items()},
        "formal_outcome_read": 0,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
    }
    value["protocol_sha256"] = sha256_json(value)
    temporary = TARGET.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(TARGET)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
