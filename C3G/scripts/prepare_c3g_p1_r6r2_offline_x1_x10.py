#!/usr/bin/env python3
"""Pre-register the ten outcome-blind offline companion experiments."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
S3 = P1 / "p1_s3_s6_execution_v1"
PORTFOLIO = P1 / "p1_r6r2_s4_s6_selector_portfolio_v1"
S4 = P1 / "p1_r6r2_s4_s6_formal_execution_v1"
OUT = P1 / "p1_r6r2_s4_s6_offline_x1_x10_v1"
PROTOCOL = OUT / "P1_R6R2_OFFLINE_X1_X10_PROTOCOL.json"

INVENTORY = S3 / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
PREDICTIONS = PORTFOLIO / "P1_R6R2_S3_FROZEN_SELECTOR_PREDICTIONS.jsonl"
CHECKPOINT = PORTFOLIO / "P1_R6R2_SELECTOR_PORTFOLIO_CHECKPOINT.json"
FREEZE = PORTFOLIO / "P1_R6R2_SELECTOR_FREEZE_MANIFEST.json"
VALIDATION = PORTFOLIO / "P1_R6R2_SELECTOR_PORTFOLIO_INDEPENDENT_VALIDATION.json"
ORDER = S3 / "P1_S4_FORMAL_EXECUTION_ORDER.jsonl"
CANDIDATES = S3 / "P1_S4_CANDIDATE_CONTRACT.jsonl"
MONITOR = S4 / "P1_S4_SUPERVISOR_MONITOR.jsonl"
EXECUTION_LOG = S4 / "s4_formal_execution/P1_S4_FORMAL_EXECUTION.log"


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUT.exists():
        raise SystemExit("P1_R6R2_X1_X10_OUTPUT_NOT_FRESH")
    required = (
        INVENTORY,
        PREDICTIONS,
        CHECKPOINT,
        FREEZE,
        VALIDATION,
        ORDER,
        CANDIDATES,
        MONITOR,
        EXECUTION_LOG,
    )
    if not all(path.is_file() for path in required):
        raise SystemExit("P1_R6R2_X1_X10_AUTHORITY_MISSING")
    OUT.mkdir()
    protocol = {
        "schema_version": "c3g_p1_r6r2_offline_x1_x10_protocol_v1",
        "status": "P1_R6R2_OFFLINE_X1_X10_PREREGISTERED_NOT_RUN",
        "execution_order": [f"X{index}" for index in range(1, 11)],
        "scope": {
            "mode": "offline outcome-blind companion experiments",
            "simulator_reset": 0,
            "env_step": 0,
            "provider_request": 0,
            "candidate_execution": 0,
            "s4_scientific_outcome_read": 0,
            "selector_refit_or_mutation": 0,
            "generator_mutation": 0,
            "calibration": 0,
            "locked": 0,
        },
        "experiments": {
            "X1": {
                "name": "S3_PARENT_GEOMETRY_COVERAGE_AUDIT",
                "method": (
                    "3x3x2 cell counts, unique geometry fingerprints, workspace "
                    "margin summaries, standardized nearest-neighbor distances"
                ),
            },
            "X2": {
                "name": "FROZEN_SELECTOR_DECISION_COVERAGE_AUDIT",
                "method": (
                    "candidate selection counts, switch/abstain rates and "
                    "family-severity-sign decision map from 270 frozen predictions"
                ),
            },
            "X3": {
                "name": "SELECTOR_INVARIANCE_AND_LEAKAGE_TEST",
                "method": (
                    "static ID-mask and permutation checks plus frozen-model "
                    "counterfactual sign-feature flip without refitting"
                ),
            },
            "X4": {
                "name": "OOD_SUPPORT_GATE_STRESS_TEST",
                "method": (
                    "aggregate preregistered nearest-z distances, support pass, "
                    "unsupported fallback and threshold-edge counts"
                ),
            },
            "X5": {
                "name": "SYNTHETIC_ROUTE_FALSIFICATION",
                "method": (
                    "six synthetic cases: incomplete, primary pass, all fail, "
                    "secondary promising, primary plus secondary, harm violation"
                ),
            },
            "X6": {
                "name": "PAIRED_POWER_AND_MINIMUM_EFFECT_ANALYSIS",
                "method": (
                    "exact two-sided McNemar power under multinomial "
                    "rescue/harm/neutral scenarios, n=54, alpha=0.05"
                ),
                "grid": {
                    "rescue_probabilities": [0.02, 0.04, 0.06, 0.08, 0.10, 0.12, 0.15, 0.20],
                    "harm_probabilities": [0.0, 0.02, 0.05, 0.10],
                },
            },
            "X7": {
                "name": "CI_AND_BOOTSTRAP_ROBUSTNESS_SIMULATION",
                "method": (
                    "seeded parent bootstrap and Wilson/Newcombe interval "
                    "comparison on fixed synthetic rescue/harm scenarios"
                ),
                "seed": 20260731,
                "bootstrap_replicates": 5000,
            },
            "X8": {
                "name": "CLASS11_RESTORE_OFFLINE_REGRESSION",
                "method": (
                    "targeted pure-NumPy alias, non-alias, scalar and final-only "
                    "restore tests; no simulator import"
                ),
            },
            "X9": {
                "name": "FORMAL_K_AND_EFFECTIVE_K_CONTRACT_AUDIT",
                "method": (
                    "verify 54x8 candidate slots, Candidate2/7 training merge, "
                    "formal K8 preservation and 270 prediction coordinates"
                ),
            },
            "X10": {
                "name": "S4_INFRASTRUCTURE_RELIABILITY_SNAPSHOT",
                "method": (
                    "read supervisor monitor, execution-log counts, file names/"
                    "mtimes only, health and identity endpoints; never open a "
                    "branch scientific artifact"
                ),
            },
        },
        "forbidden_reads": [
            "terminal_success",
            "Rescue or Harm from S4 branches",
            "stage result",
            "Oracle from S4 branches",
            "branch trajectory or outcome payload",
            "incomplete scientific aggregation",
        ],
        "source_sha256": {
            "s3_inventory": sha256_file(INVENTORY),
            "frozen_predictions": sha256_file(PREDICTIONS),
            "selector_checkpoint": sha256_file(CHECKPOINT),
            "selector_freeze": sha256_file(FREEZE),
            "selector_validation": sha256_file(VALIDATION),
            "execution_order": sha256_file(ORDER),
            "candidate_contract": sha256_file(CANDIDATES),
        },
    }
    protocol["protocol_sha256"] = sha256_json(protocol)
    atomic_json(PROTOCOL, protocol)
    print(protocol["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
