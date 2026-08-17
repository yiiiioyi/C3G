#!/usr/bin/env python3
"""Lock the pre-fit old-M4 support mismatch and outcome-blind extension rule."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.utils.hashing import sha256_file, sha256_json

OUT = ROOT / "outputs/c3g_q2_r1_v1/m2_base_anchored_selector_feasibility"
FAILURE = OUT / "C3G_Q2_R1_M2_ATTEMPT_1_OLD_M4_SUPPORT_FAILURE.json"
REVISION = OUT / "C3G_Q2_R1_M2_OLD_M4_SUPPORT_REVISION.json"


def load(path: Path):
    return json.loads(path.read_text())


def lines(path: Path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic(path: Path, value: dict) -> None:
    tmp = path.with_name("." + path.name + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, path)


def main() -> None:
    if FAILURE.exists() or REVISION.exists():
        raise RuntimeError("M2 old-M4 revision already exists")
    protocol_path = OUT / "C3G_Q2_R1_M2_PROTOCOL.json"
    validation_path = OUT / "C3G_Q2_R1_M2_PROTOCOL_INDEPENDENT_VALIDATION.json"
    protocol, validation = load(protocol_path), load(validation_path)
    if validation["status"] != "PASS":
        raise RuntimeError("original M2 protocol is invalid")
    workload = lines(ROOT / "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8/C3G_Q2_R1_M1_WORKLOAD.jsonl")
    expected = {(row["canonical_row"], row["candidate_index"]) for row in workload}
    old_path = ROOT / "outputs/f7_b_harm_collection_v1/label_feasibility_v1/F7_B_LABEL_FEASIBILITY_METRICS.json"
    old = load(old_path)
    supported = set()
    for task in ["rescue", "harm"]:
        supported |= {(row["canonical_row"], row["candidate_index"]) for row in old[task]["predictions"] if row["family_id"] == "OBJECT_CENTRIC_GEOMETRY_K8"}
    missing = sorted(expected - supported)
    expected_missing = [(parent, candidate) for parent in [6, 13, 20, 24, 35, 49] for candidate in [3, 4, 5, 6]]
    if len(supported) != 72 or missing != expected_missing:
        raise RuntimeError("unexpected old-M4 support mismatch")
    if any((OUT / name).exists() for name in ["C3G_Q2_R1_M2_FEATURE_TABLE.json", "C3G_Q2_R1_M2_PREDICTIONS.json", "C3G_Q2_R1_M2_METRICS.json", "C3G_Q2_R1_M2_ROUTE.json"]):
        raise RuntimeError("M2 outcomes already exist")
    failure = {
        "schema_version": "c3g_q2_r1_m2_attempt_1_old_m4_support_failure_v1",
        "status": "C3G_Q2_R1_M2_ATTEMPT_1_BLOCKED_BEFORE_MODEL_FIT",
        "error": "old M4 exact OC mapping covers 72/96 M1 arms",
        "supported_arms": 72,
        "missing_arms": 24,
        "missing_coordinates": [{"canonical_row": parent, "candidate_index": candidate} for parent, candidate in missing],
        "result_files_written": 0,
        "diagnostic_model_fits": 0,
        "simulator": 0,
        "provider": 0,
        "automatic_retry": False,
    }
    failure["failure_sha256"] = sha256_json(failure)
    atomic(FAILURE, failure)
    revision = {
        "schema_version": "c3g_q2_r1_m2_old_m4_support_revision_v1",
        "status": "C3G_Q2_R1_M2_OLD_M4_SUPPORT_REVISION_FROZEN_BEFORE_MODEL_FITS",
        "original_protocol_sha256": sha256_file(protocol_path),
        "original_protocol_validation_sha256": sha256_file(validation_path),
        "attempt_1_failure_sha256": sha256_file(FAILURE),
        "old_m4_metrics_sha256": sha256_file(old_path),
        "support": {"exact_arms": 72, "missing_arms": 24, "missing_side": "BASE_SUCCESS", "missing_candidate_indices": [3, 4, 5, 6]},
        "outcome_blind_extension": {"rule": "for each missing Base-success arm, use the arithmetic mean of that same parent's already-published old-M4 success scores for candidates [1,2,7]", "source_candidates": [1, 2, 7], "candidate_outcome_fields_read": 0, "common_support_metrics_required": True},
        "unchanged": {"features": True, "all_model_estimators": True, "abstention_thresholds": True, "feasibility_thresholds": True, "route_precedence": True, "parent_split": True},
        "execution": {"model_fits": 0, "simulator": 0, "env_step": 0, "provider": 0, "calibration": 0, "locked": 0},
    }
    revision["revision_sha256"] = sha256_json(revision)
    atomic(REVISION, revision)
    print(json.dumps({"status": revision["status"], "supported": 72, "missing": 24, "fits": 0}, sort_keys=True))


if __name__ == "__main__":
    main()
