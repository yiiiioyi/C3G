#!/usr/bin/env python3
"""Freeze outcome-blind F-N2/F-N3 ablation protocols without executing them."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
POST = ROOT / "outputs" / "c3g_post_d1_staged_research_v1"
OUT_DIR = POST / "fn2_fn3_ablation_protocol_v1"
OUT_PATH = OUT_DIR / "FN2_FN3_FROZEN_ABLATION_PROTOCOL.json"
SOURCES = {
    "B1_V1_CROSS_TASK_EXECUTABILITY_AUDIT.json": POST / "b1_g1_executable_contract_v1" / "B1_V1_CROSS_TASK_EXECUTABILITY_AUDIT.json",
    "G1_EQCRG_V2_FROZEN_DESIGN.json": POST / "b1_g1_executable_contract_v1" / "G1_EQCRG_V2_FROZEN_DESIGN.json",
    "G1_RUNTIME_WITNESS_REPORT.json": POST / "g1_eqcrg_runtime_witness_v1" / "G1_RUNTIME_WITNESS_REPORT.json",
    "G1_RUNTIME_WITNESS_INDEPENDENT_VALIDATION.json": POST / "g1_eqcrg_runtime_witness_v1" / "G1_RUNTIME_WITNESS_INDEPENDENT_VALIDATION.json",
    "B2_PROTOCOL.json": POST / "b2_eqcrg_pilot_v1" / "B2_PROTOCOL.json",
    "B2_FROZEN_ANALYSIS_PROTOCOL.json": POST / "b2_eqcrg_pilot_v1" / "B2_FROZEN_ANALYSIS_PROTOCOL.json",
}


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    protocol = {
        "schema_version": "c3g_post_d1_fn2_fn3_frozen_ablation_protocol_v1",
        "status": "FN2_FN3_OUTCOME_BLIND_ABLATION_PROTOCOL_FROZEN_NOT_RUN",
        "research_question": "Does executable quotienting detect natural controller-level aliases and alter scientifically reported library cardinality or ranking, beyond code hygiene?",
        "fn2_semantic_only_ablation": {
            "name": "matched pre-quotient semantic registry versus EQCRG quotient registry",
            "construction": [
                "start from one frozen outcome-blind semantic operator superset",
                "resolve identical task roles and identical geometric values for both registries",
                "semantic-only registry retains every syntactically distinct descriptor",
                "EQCRG registry requires producer, consumer, runtime witness and removes exact realized duplicates",
            ],
            "forbidden_construction_inputs": [
                "terminal success", "Rescue", "Harm", "Oracle choice", "arm ranking", "post-action future state"
            ],
            "matched_factors": [
                "task", "parent", "operator numeric values", "controller", "candidate fraction", "downstream policy", "seed", "repeat", "execution order"
            ],
            "primary_estimands": [
                "nominal_K_minus_K_eff",
                "invalid_or_unwitnessed_arm_rate",
                "duplicate_ratio",
                "strongest_fixed_identity_change_after_quotient",
                "Oracle_at_nominal_K_minus_Oracle_at_K_eff",
            ],
            "interpretation_guard": "Synthetic or deliberately injected ignored tokens may test the auditor but cannot establish scientific value; the primary claim requires naturally occurring aliases or ranking/counting changes.",
            "execution_gate": "Do not execute until the semantic superset is frozen before any corresponding outcome is read and an independent validator confirms matched geometric cores.",
        },
        "fn3_contract_layer_ablation": {
            "layers": [
                {"id": "L0", "contract": "descriptor syntax only"},
                {"id": "L1", "contract": "descriptor plus value producer"},
                {"id": "L2", "contract": "producer plus statically identified controller consumer"},
                {"id": "L3", "contract": "L2 plus exact realized action-prefix quotient"},
                {"id": "L4", "contract": "L3 plus state/contact/event trajectory quotient"},
            ],
            "nestedness_required": True,
            "same_raw_runtime_evidence_for_all_layers": True,
            "primary_estimands": [
                "accepted_classes_by_layer",
                "new_rejections_at_each_layer",
                "alias_pairs_first_detected_by_layer",
                "ranking_change_by_layer",
                "scientific_route_change_by_layer",
            ],
            "raw_evidence_requirement": [
                "source and executed action-prefix arrays",
                "state-prefix arrays",
                "contact and event arrays",
                "canonical hashes and manifests",
            ],
            "current_limitation": "G1 publishes raw actions but only hashes for states; L4 can be frozen now but must be independently recomputed from raw B2 branch evidence after 144/144 completion.",
        },
        "statistical_unit": "parent; repeats are stability evidence and are not independent samples",
        "advance_gate": {
            "all_required": [
                "at least one natural, non-injected nominal alias or unwitnessed semantic is detected in at least two tasks",
                "quotienting changes nominal cardinality, fixed-arm ranking, multiplicity accounting, or scientific route",
                "the effect survives parent-level repeat stability and independent recomputation",
                "no outcome was used to construct or modify the semantic superset or quotient threshold",
            ],
            "failure_route": "If only synthetic aliases are detected and no reported scientific conclusion changes, classify executable contracts as engineering hygiene and close this novelty claim.",
        },
        "relationship_to_b2": {
            "b2_must_remain_frozen": True,
            "no_retroactive_change_to_b2_arms": True,
            "b2_outcomes_required_for_ranking_estimands": True,
            "b2_incomplete_or_failed_must_not_be_aggregated": True,
        },
        "relationship_to_selector": "Independent. Contract validity and K_eff do not prove that a parent-conditioned Selector is learnable.",
        "execution_counters_at_freeze": {
            "simulator_reset": 0,
            "env_step": 0,
            "provider_request": 0,
            "candidate_execution": 0,
            "outcome_read": 0,
        },
        "automatic_next_stage": False,
        "sources": {name: file_sha256(path) for name, path in SOURCES.items()},
    }
    payload = dict(protocol)
    protocol["protocol_sha256"] = hashlib.sha256(canonical_bytes(payload)).hexdigest()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    temp = OUT_PATH.with_suffix(".json.tmp")
    temp.write_bytes(canonical_bytes(protocol))
    temp.replace(OUT_PATH)
    print(json.dumps({"status": protocol["status"], "output": str(OUT_PATH)}, sort_keys=True))


if __name__ == "__main__":
    main()
