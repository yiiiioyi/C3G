#!/usr/bin/env python3
"""Independent validation of the P1-T4 72-branch scientific stop audit."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
EXEC = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_t4_execution"


def main() -> int:
    report = json.loads((EXEC / "P1_T4_PARTIAL_SCIENTIFIC_STOP_AUDIT.json").read_text())
    prefix = [
        json.loads(line)
        for line in (EXEC / "P1_T4_PRESERVED_PREFIX_ROWS.jsonl").read_text().splitlines()
        if line.strip()
    ]
    checks = {
        "self_hash": sha256_json({k: v for k, v in report.items() if k != "audit_sha256"}) == report["audit_sha256"],
        "prefix_hash": sha256_file(EXEC / "P1_T4_PRESERVED_PREFIX_ROWS.jsonl")
        == report["source_sha256"]["preserved_prefix_rows"],
        "coordinate_count": len(prefix) == 72 and len({
            (r["pilot_parent_id"], r["candidate_index"], r["repeat"]) for r in prefix
        }) == 72,
        "exact_parent_boundary": report["stop_boundary"]["completed_parents"] == 3
        and report["stop_boundary"]["completed_branches"] == 72,
        "repeat_stability": report["integrity"]["all_24_parent_candidate_pairs_repeat_stable"],
        "integrity": report["integrity"]["coordinates_exact"]
        and report["integrity"]["branch_manifests_exact"]
        and report["integrity"]["service_identity_constant"]
        and report["integrity"]["post_terminal_env_steps"] == 0,
        "partial_counts": report["partial_metrics"]["Base_success_parents"] == 0
        and report["partial_metrics"]["Candidate_1_success_parents"] == 1
        and report["partial_metrics"]["Oracle_success_parents"] == 2
        and report["partial_metrics"]["all_fail_parents"] == 1,
        "all_fail_exact": next(r for r in report["partial_parent_results"] if r["pilot_parent_id"] == "P1P-02")[
            "stable_successful_candidate_indices"
        ] == [],
        "ranking_reversal": next(r for r in report["partial_parent_results"] if r["pilot_parent_id"] == "P1P-01")[
            "stable_successful_candidate_indices"
        ] == [2, 4, 5, 7],
        "duplicate_preserved": report["candidate_2_7_exact_action_equivalence_preserved"],
        "inference_firewall": not report["scientific_disposition"]["fixed_candidate_1_universal_claim_supported"]
        and not report["scientific_disposition"]["selector_alone_sufficient_claim_supported"]
        and "cannot estimate" in report["scientific_disposition"]["forbidden_inference"],
        "zero_new_work": all(v == 0 for v in report["boundaries"].values()),
    }
    passed = sum(checks.values())
    validation = {
        "schema_version": "c3g_p1_t4_partial_scientific_stop_independent_validation_v1",
        "status": "PASS" if passed == len(checks) else "FAIL",
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "simulator_runs": 0,
        "provider_requests": 0,
    }
    (EXEC / "P1_T4_PARTIAL_SCIENTIFIC_STOP_INDEPENDENT_VALIDATION.json").write_text(
        json.dumps(validation, indent=2, sort_keys=True) + "\n"
    )
    print(json.dumps({"status": validation["status"], "checks": f"{passed}/{len(checks)}"}))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
