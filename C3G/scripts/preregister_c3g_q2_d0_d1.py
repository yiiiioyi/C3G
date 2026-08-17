#!/usr/bin/env python3
"""Freeze the offline-only D0/D1 audit and separability protocol."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_q2_d0_d1_baseline_separability_v1"
AUTHORITY = P1 / "p1_s3_s6_execution_v1"
CONTROL = P1 / "p1_r6r2_s4_s6_formal_execution_v1"
SOURCES = {
    "formal_rows": CONTROL / "s4_formal_execution/P1_S4_FORMAL_BRANCH_ROWS.jsonl",
    "completion_validation": CONTROL / "P1_S4_COMPLETION_INDEPENDENT_VALIDATION.json",
    "metrics": CONTROL / "P1_S5_FROZEN_METRICS.json",
    "gate": CONTROL / "P1_S5_STRUCTURED_SELECTOR_GATE.json",
    "route": CONTROL / "P1_S6_FROZEN_SELECTOR_OR_BASELINE.json",
    "post_publication_audit": CONTROL / "P1_S6_POST_PUBLICATION_AUDIT.json",
    "inventory": AUTHORITY / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl",
    "candidate_contract": AUTHORITY / "P1_S4_CANDIDATE_CONTRACT.jsonl",
}
PROTOCOL = OUT / "Q2_D0_D1_PROTOCOL.json"


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if PROTOCOL.exists():
        raise SystemExit("Q2_D0_D1_PROTOCOL_NOT_FRESH")
    for path in SOURCES.values():
        if not path.is_file():
            raise SystemExit(f"Q2_D0_D1_SOURCE_MISSING:{path}")
    value = {
        "schema_version": "c3g_q2_d0_d1_protocol_v1",
        "status": "Q2_D0_D1_OFFLINE_PROTOCOL_FROZEN",
        "material_passport": {
            "origin_skill": "academic-research-suite/experiment-agent",
            "origin_mode": "run",
            "origin_date": "2026-08-02",
            "verification_status": "UNVERIFIED",
            "version_label": "q2_d0_d1_v1",
        },
        "scope": {
            "d0": "full fixed-baseline, ordered-pair, and size-1/2/3 opportunity-portfolio audit",
            "d1": "C1-default versus C6-switch pre-action grouped-OOF separability diagnostic",
            "simulator_reset": 0,
            "env_step": 0,
            "provider_request": 0,
            "candidate_execution": 0,
            "calibration": 0,
            "locked": 0,
        },
        "interpretation_lock": {
            "d0_and_d1_are_post_s4_exploratory": True,
            "published_s6_is_not_modified": True,
            "portfolio_union_is_opportunity_only_not_a_deployable_selector": True,
            "candidate_1_6_pair_was_seen_before_this_protocol": True,
            "positive_d1_can_only_authorize_risk_contract_derivation": True,
            "positive_d1_cannot_auto_authorize_108_parent_execution": True,
        },
        "parent_label": "terminal_success is identical across all three repeats; parent label is that common boolean",
        "d0": {
            "formal_candidates": list(range(8)),
            "ordered_pair_reference_candidates": [1, 2],
            "portfolio_sizes": [1, 2, 3],
            "portfolio_candidate_pool": list(range(8)),
            "statistics": ["Wilson 95% interval", "exact two-sided McNemar"],
            "required_checks": [
                "54x8x3 exact and repeat stable",
                "candidate ID and semantic mapping exact across parents",
                "C2/C7 realized action equivalence",
                "published metrics and route hashes remain unchanged",
            ],
        },
        "d1": {
            "default_candidate": 1,
            "switch_candidate": 6,
            "target": "delta_y = success_C6 - success_C1",
            "allowed_features": [
                "perturbation type one-hot",
                "severity one-hot",
                "direction sign",
                "magnitude and family-normalized magnitude",
                "translation xyz and xy unit direction",
                "minimum workspace margin",
                "preperturbation source-target xy distance",
                "preperturbation eef-to-bowl distance",
            ],
            "forbidden_features": [
                "parent ID or row index",
                "geometry fingerprint or hashes",
                "outcome or terminal fields",
                "post-action stage/contact/state",
                "future/provider fields",
            ],
            "models": {
                "ridge_delta": {"l2": 1.0, "switch_threshold": 0.0},
                "weighted_logistic_rescue": {
                    "l2": 1.0,
                    "learning_rate": 0.05,
                    "epochs": 2000,
                    "switch_threshold": 0.5,
                },
                "nearest_discordant": {
                    "rescue_distance_max": 3.0,
                    "rescue_over_harm_margin": 0.25,
                },
                "cell_zero_harm": {
                    "cell_keys": ["perturbation_type", "severity", "direction_sign"],
                    "minimum_rescues": 1,
                    "maximum_harms": 0,
                },
            },
            "splits": ["LOPO", "leave_perturbation_family_out", "leave_sign_out"],
            "primary_gate": {
                "split": "LOPO",
                "strictly_exceeds_C1_51_of_54": True,
                "harm_relative_to_C1": 0,
                "rescues_at_least": 1,
                "rescued_cells_at_least": 2,
            },
            "stress_gate": "family-out and sign-out must not fall below fixed C1 success on their own test parents",
        },
        "terminal_states": [
            "D1_C1_C6_SEPARABLE_RISK_CONTRACT_DERIVATION_AUTHORIZED_NOT_RUN",
            "D1_C1_C6_NOT_SEPARABLE_STOP_RISK_CONTRACT_AND_108_COHORT",
        ],
        "source_sha256": {name: sha256_file(path) for name, path in SOURCES.items()},
        "counters": {
            "simulator_reset": 0,
            "env_step": 0,
            "provider_request": 0,
            "candidate_execution": 0,
            "outcome_read_before_protocol_freeze": "previously disclosed exploratory C1/C6 recomputation",
        },
    }
    value["protocol_sha256"] = sha256_json(value)
    atomic_json(PROTOCOL, value)
    print(value["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
