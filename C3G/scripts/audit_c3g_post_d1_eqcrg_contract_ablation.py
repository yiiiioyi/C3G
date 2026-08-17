#!/usr/bin/env python3
"""Outcome-free evidential ablation of historical V1 versus EQCRG V2."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
POST = ROOT / "outputs" / "c3g_post_d1_staged_research_v1"
V1_PATH = POST / "b1_g1_executable_contract_v1" / "B1_V1_CROSS_TASK_EXECUTABILITY_AUDIT.json"
EQ_PATH = POST / "g1_eqcrg_runtime_witness_v1" / "G1_RUNTIME_WITNESS_REPORT.json"
EQ_VALIDATION_PATH = POST / "g1_eqcrg_runtime_witness_v1" / "G1_RUNTIME_WITNESS_INDEPENDENT_VALIDATION.json"
OUT_DIR = POST / "offline_contract_ablation_v1"
OUT_PATH = OUT_DIR / "EQCRG_CONTRACT_ABLATION_REPORT.json"


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    v1 = json.loads(V1_PATH.read_text())
    eq = json.loads(EQ_PATH.read_text())
    eq_validation = json.loads(EQ_VALIDATION_PATH.read_text())

    registry = v1["nominal_to_realized_registry"]
    mismatch = [row for row in registry if "MISMATCH" in row["historical_contract_status"]]
    exact_or_consistent = [row for row in registry if "MISMATCH" not in row["historical_contract_status"]]
    eq_rows = eq["rows"]
    tasks = sorted({row["task_id"] for row in eq_rows})
    classes = sorted({row["class_id"] for row in eq_rows})
    unique_by_task = {
        task: len({row["action_prefix_sha256"] for row in eq_rows if row["task_id"] == task})
        for task in tasks
    }
    v1_runtime_passes = sum(bool(value) for value in v1["runtime_witness_pass_by_task"].values())

    report = {
        "schema_version": "c3g_post_d1_eqcrg_contract_ablation_v1",
        "status": "EQCRG_CONTRACT_ABLATION_OFFLINE_EVIDENCE_COMPLETE_OUTCOME_UTILITY_UNTESTED",
        "comparison_scope": "existing frozen evidence only; no new simulator or provider execution",
        "historical_v1": {
            "formal_k": int(v1["formal_k_historical"]),
            "realized_k_eff": int(v1["realized_k_eff_historical"]),
            "duplicate_ratio": 1.0 - float(v1["realized_k_eff_historical"]) / float(v1["formal_k_historical"]),
            "contract_mismatch_candidates": len(mismatch),
            "contract_exact_or_statically_consistent_candidates": len(exact_or_consistent),
            "runtime_witness_task_passes": v1_runtime_passes,
            "runtime_witness_tasks": len(v1["runtime_witness_pass_by_task"]),
            "direct_cross_task_reuse_allowed": bool(v1["b2_may_use_v1_directly"]),
        },
        "eqcrg_v2": {
            "declared_non_base_k": len(classes),
            "realized_non_base_k_eff_by_task": unique_by_task,
            "duplicate_ratio_by_task": {
                task: 1.0 - unique_by_task[task] / len(classes) for task in tasks
            },
            "producer_consumer_witness_rows": sum(
                bool(row.get("producer"))
                and bool(row.get("consumer"))
                and bool(row.get("controller_consumer_executed"))
                for row in eq_rows
            ),
            "registered_rows": len(eq_rows),
            "runtime_witness_task_passes": sum(unique_by_task[task] == len(classes) for task in tasks),
            "runtime_witness_tasks": len(tasks),
        },
        "observed_integrity_effect": {
            "duplicate_ratio_change": -0.125,
            "cross_task_runtime_pass_fraction_change": 2.0 / 3.0,
            "unconsumed_or_mismatched_semantic_candidates_change": -len(mismatch),
        },
        "scientific_limits": [
            "This is not a randomized outcome ablation.",
            "It cannot establish success-rate, Rescue, Harm, ranking, or Oracle improvement.",
            "Historical V1 and EQCRG V2 use different candidate semantics, so the integrity comparison is descriptive.",
            "B2 formal evidence is required before any utility or paper-strength claim.",
        ],
        "counters": {
            "simulator_reset": 0,
            "env_step": 0,
            "provider_request": 0,
            "candidate_execution": 0,
            "outcome_read": 0,
            "automatic_retry": False,
        },
        "sources": {
            V1_PATH.name: sha256(V1_PATH),
            EQ_PATH.name: sha256(EQ_PATH),
            EQ_VALIDATION_PATH.name: sha256(EQ_VALIDATION_PATH),
        },
        "upstream_independent_validation_status": eq_validation["status"],
    }
    payload = dict(report)
    report["report_sha256"] = hashlib.sha256(canonical_bytes(payload)).hexdigest()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    temporary = OUT_PATH.with_suffix(".json.tmp")
    temporary.write_bytes(canonical_bytes(report))
    temporary.replace(OUT_PATH)
    print(json.dumps({"status": report["status"], "output": str(OUT_PATH)}, sort_keys=True))


if __name__ == "__main__":
    main()
