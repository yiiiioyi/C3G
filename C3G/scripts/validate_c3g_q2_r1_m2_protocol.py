#!/usr/bin/env python3
"""Independent validation of frozen M2 data, gates, and zero-execution state."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.utils.hashing import sha256_file, sha256_json

M1 = ROOT / "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8"
OUT = ROOT / "outputs/c3g_q2_r1_v1/m2_base_anchored_selector_feasibility"
TARGET = OUT / "C3G_Q2_R1_M2_PROTOCOL_INDEPENDENT_VALIDATION.json"


def load(path: Path):
    return json.loads(path.read_text())


def lines(path: Path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def main() -> None:
    if TARGET.exists():
        raise RuntimeError("M2 protocol validation already exists")
    protocol_path, t0_path = OUT / "C3G_Q2_R1_M2_PROTOCOL.json", OUT / "C3G_Q2_R1_M2_T0.json"
    protocol, t0 = load(protocol_path), load(t0_path)
    formal = lines(M1 / "recovery_attempt_2/execution/C3G_Q2_R1_M1_FORMAL_ROWS.jsonl")
    checks = {
        "protocol_self_hash": sha256_json({k: v for k, v in protocol.items() if k != "protocol_sha256"}) == protocol["protocol_sha256"],
        "t0_self_hash": sha256_json({k: v for k, v in t0.items() if k != "t0_sha256"}) == t0["t0_sha256"],
        "protocol_t0_link": protocol["t0_file_sha256"] == sha256_file(t0_path),
        "m1_route_exact": load(M1 / "C3G_Q2_R1_M1_ROUTE.json")["unique_route"] == "M1_PARENT_SPECIFIC_ALTERNATIVES_PASS_M2_AUTHORIZED_NOT_RUN",
        "formal_inventory_exact": len(formal) == 288 and len({(row["canonical_row"], row["candidate_index"], row["repeat"]) for row in formal}) == 288,
        "stable_96_recomputed": sum(len({row["terminal_success"] for row in formal if row["canonical_row"] == parent and row["candidate_index"] == candidate}) == 1 for parent in sorted({row["canonical_row"] for row in formal}) for candidate in range(8)) == 96,
        "lopo_parent_grouped": protocol["split"] == {"method": "leave-one-parent-out", "group": "canonical_row", "folds": 12, "same_parent_cross_fold": False, "random_split": False},
        "all_seven_baselines_frozen": protocol["baselines"] == ["fixed_rule_candidate_1", "phase_heuristic", "analytic_affordance", "old_m4", "pairwise_linear_residual", "analytic_plus_learned_residual", "tiny_deepsets"],
        "abstention_frozen": protocol["abstention"]["support_percentile_max"] == 0.95 and protocol["abstention"]["top1_score_margin_min"] == 0.05,
        "route_precedence_complete": len(protocol["route_precedence"]) == 4 and set(protocol["route_precedence"]) == set(protocol["route_rules"]),
        "m3_not_bound_to_selector_success": all(route.endswith("M3_AUTHORIZED_NOT_RUN") for route in protocol["route_precedence"]),
        "forbidden_zero": all(value == 0 for value in protocol["forbidden"].values()) and all(value == 0 for value in t0["execution_counters"].values()),
        "results_absent": not any((OUT / name).exists() for name in ["C3G_Q2_R1_M2_METRICS.json", "C3G_Q2_R1_M2_ROUTE.json"]),
    }
    status = "PASS" if all(checks.values()) else "FAIL"
    result = {"schema_version": "c3g_q2_r1_m2_protocol_validation_v1", "status": status, "checks": checks, "checks_passed": sum(checks.values()), "checks_total": len(checks), "validation_execution": {"simulator": 0, "env_step": 0, "provider": 0, "model_fits": 0, "calibration": 0, "locked": 0}}
    result["validation_sha256"] = sha256_json(result)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": status, "checks": f"{sum(checks.values())}/{len(checks)}"}, sort_keys=True))
    if status != "PASS":
        raise RuntimeError("M2 protocol validation failed")


if __name__ == "__main__":
    main()
