#!/usr/bin/env python3
"""Independent validation of the outcome-blind old-M4 support revision."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.utils.hashing import sha256_file, sha256_json

OUT = ROOT / "outputs/c3g_q2_r1_v1/m2_base_anchored_selector_feasibility"
TARGET = OUT / "C3G_Q2_R1_M2_OLD_M4_SUPPORT_REVISION_INDEPENDENT_VALIDATION.json"


def load(path: Path):
    return json.loads(path.read_text())


def main() -> None:
    if TARGET.exists():
        raise RuntimeError("M2 revision validation already exists")
    failure_path = OUT / "C3G_Q2_R1_M2_ATTEMPT_1_OLD_M4_SUPPORT_FAILURE.json"
    revision_path = OUT / "C3G_Q2_R1_M2_OLD_M4_SUPPORT_REVISION.json"
    protocol_path = OUT / "C3G_Q2_R1_M2_PROTOCOL.json"
    validation_path = OUT / "C3G_Q2_R1_M2_PROTOCOL_INDEPENDENT_VALIDATION.json"
    old_path = ROOT / "outputs/f7_b_harm_collection_v1/label_feasibility_v1/F7_B_LABEL_FEASIBILITY_METRICS.json"
    failure, revision = load(failure_path), load(revision_path)
    expected = {(parent, candidate) for parent in [6, 13, 20, 24, 35, 49] for candidate in [3, 4, 5, 6]}
    observed = {(row["canonical_row"], row["candidate_index"]) for row in failure["missing_coordinates"]}
    checks = {
        "failure_self_hash": sha256_json({k: v for k, v in failure.items() if k != "failure_sha256"}) == failure["failure_sha256"],
        "revision_self_hash": sha256_json({k: v for k, v in revision.items() if k != "revision_sha256"}) == revision["revision_sha256"],
        "source_hashes_exact": revision["original_protocol_sha256"] == sha256_file(protocol_path) and revision["original_protocol_validation_sha256"] == sha256_file(validation_path) and revision["attempt_1_failure_sha256"] == sha256_file(failure_path) and revision["old_m4_metrics_sha256"] == sha256_file(old_path),
        "support_partition_exact": failure["supported_arms"] == 72 and failure["missing_arms"] == 24 and observed == expected,
        "outcome_blind_rule_exact": revision["outcome_blind_extension"]["source_candidates"] == [1, 2, 7] and revision["outcome_blind_extension"]["candidate_outcome_fields_read"] == 0 and revision["outcome_blind_extension"]["common_support_metrics_required"],
        "all_scientific_gates_unchanged": all(revision["unchanged"].values()),
        "zero_fit_zero_execution": all(value == 0 for value in revision["execution"].values()) and failure["diagnostic_model_fits"] == 0 and failure["result_files_written"] == 0,
        "results_absent": not any((OUT / name).exists() for name in ["C3G_Q2_R1_M2_FEATURE_TABLE.json", "C3G_Q2_R1_M2_PREDICTIONS.json", "C3G_Q2_R1_M2_METRICS.json", "C3G_Q2_R1_M2_ROUTE.json"]),
    }
    status = "PASS" if all(checks.values()) else "FAIL"
    result = {"schema_version": "c3g_q2_r1_m2_old_m4_support_revision_validation_v1", "status": status, "checks": checks, "checks_passed": sum(checks.values()), "checks_total": len(checks), "validation_execution": {"model_fits": 0, "simulator": 0, "env_step": 0, "provider": 0, "calibration": 0, "locked": 0}}
    result["validation_sha256"] = sha256_json(result)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": status, "checks": f"{sum(checks.values())}/{len(checks)}"}, sort_keys=True))
    if status != "PASS":
        raise RuntimeError("M2 old-M4 revision validation failed")


if __name__ == "__main__":
    main()
