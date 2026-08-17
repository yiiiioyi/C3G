#!/usr/bin/env python3
"""Independent validator for C3G P1 T0/T1/T2 protocol artifacts."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    out = args.output_dir.resolve()
    checks: list[dict] = []

    def check(name: str, passed: bool, evidence: object) -> None:
        checks.append({"check": name, "passed": bool(passed), "evidence": evidence})

    t0 = json.loads((out / "P1_T0_PERTURBATION_FEASIBILITY_PROTOCOL.json").read_text())
    t1 = json.loads((out / "P1_T1_CANDIDATE_SEMANTIC_FREEZE.json").read_text())
    t2 = json.loads((out / "P1_T2_TASK_ELIGIBILITY_PROTOCOL.json").read_text())
    pilot = rows(out / "P1_T0_PARENT_INVENTORY.jsonl")
    pool = rows(out / "P1_T2_TASK_POOL.jsonl")
    manifest = json.loads((out / "P1_T0_T1_T2_MANIFEST.json").read_text())

    check("artifact_count", len(pilot) == 18 and len(pool) == 11, {"pilot": len(pilot), "pool": len(pool)})
    check("factorial_complete", len({
        (r["perturbation_type"], r["severity"], r["direction_sign"]) for r in pilot
    }) == 18, "3x3x2")
    check("geometry_balance", Counter(r["geometry_bin"] for r in pilot) == {
        "FAR_GEOMETRY": 6, "MID_GEOMETRY": 6, "NEAR_GEOMETRY": 6
    }, dict(Counter(r["geometry_bin"] for r in pilot)))
    check("discovery_only", all(r["source_split"] == "discovery" and not r["locked_or_calibration_parent_used"] for r in pilot), "18/18")
    check("selection_outcome_blind", all(
        r["candidate_outcome_fields_read"] == 0 and r["base_outcome_fields_read_for_selection"] == 0 for r in pilot
    ), "18/18")
    check("static_workspace_precheck", all(
        r["conservative_post_translation_margin_lower_bound_m"] >= 0.02 for r in pilot
    ), min(r["conservative_post_translation_margin_lower_bound_m"] for r in pilot))
    check("magnitudes_frozen", sorted(set(r["magnitude_m"] for r in pilot)) == [0.01, 0.02, 0.03], sorted(set(r["magnitude_m"] for r in pilot)))
    check("t0_execution_contract", t0["execution_contract_for_later_P1_T4"] == {
        "K": 8,
        "automatic_retry": False,
        "c3g_device": "cpu",
        "candidate_1_fixed_baseline": True,
        "candidate_indices": list(range(8)),
        "fraction": 0.5,
        "frozen_pi05_via_user_http_service": True,
        "repeats": 3,
        "same_parent_exact_restore": True,
    }, t0["execution_contract_for_later_P1_T4"])
    table = t1["candidate_naming_table"]
    check("formal_k8_immutable", len(table) == 8 and [r["candidate_index"] for r in table] == list(range(8)) and not t1["formal_mapping"]["mutable"], "K8")
    check("candidate1_fixed", t1["mandatory_fixed_baseline"]["candidate_index"] == 1 and t1["mandatory_fixed_baseline"]["replacement_after_pilot_forbidden"], t1["mandatory_fixed_baseline"])
    check("candidate_names", {
        1: "row0_nominal | contact-then-close | fixed-50",
        3: "row0_deeper-contact | fixed-50",
        5: "row0_positive-wrist | fixed-50",
        6: "row4_negative-wrist | preclose | fixed-50",
    }.items() <= {r["candidate_index"]: r["interpretable_name"] for r in table}.items(), "required names")
    check("candidate2_7_realized_duplicate", t1["realized_action_equivalence"]["exact_class"] == [2, 7] and
          [table[2]["realized_action_class"], table[7]["realized_action_class"]] == ["RA2_7", "RA2_7"], "fixed-50 only")
    check("tie_break_order", t1["future_tie_break_protocol"][0].startswith("lower integrated control energy") and
          t1["future_tie_break_protocol"][-1] == "lower Candidate ID", t1["future_tie_break_protocol"])
    check("task_pool_semantic_gate", sum(r["new_base_screen_authorized"] for r in pool) == 7 and
          all(r["candidate_outcome_fields_read"] == 0 for r in pool), Counter(r["selection_stratum"] for r in pool))
    gates = t2["eligibility_gates"]
    check("task_numeric_gates", gates["minimum_base_success_rate"] == 0.2 and
          gates["maximum_base_success_rate"] == 0.8 and gates["minimum_successful_parents"] == 6 and
          gates["minimum_failure_parents"] == 6, gates)
    screen = t2["base_only_screen"]
    check("task_screen_base_only", screen["parents_per_task"] == 24 and screen["repeats_per_parent"] == 3 and
          screen["candidate_rollouts"] == 0 and not screen["automatic_retry"], screen)
    check("two_strata_route", "SOURCE_LAYOUT" in t2["selection"]["Task_B"] and
          "GOAL_SEMANTICS" in t2["selection"]["Task_C"], t2["selection"])
    check("blocked_without_relaxation", not t2["selection"]["outcome_guided_threshold_relaxation"] and
          t2["routes"]["fewer_than_two"] == "P1_MULTITASK_ELIGIBILITY_BLOCKED", t2["routes"])
    check("forbidden_phases", all(word in set(t0["forbidden"]) for word in
          ["Selector", "Opportunity head", "Generator expansion", "Calibration", "Locked"]), t0["forbidden"])
    check("no_simulator_run", manifest["simulator_runs"] == 0, manifest["simulator_runs"])
    source_ok = all((ROOT / rel).is_file() and sha256(ROOT / rel) == digest
                    for rel, digest in manifest["source_sha256"].items())
    artifact_ok = all((out / rel).is_file() and sha256(out / rel) == digest
                      for rel, digest in manifest["artifact_sha256"].items())
    check("provenance_hashes", source_ok and artifact_ok, {"sources": source_ok, "artifacts": artifact_ok})

    passed = sum(c["passed"] for c in checks)
    report = {
        "schema_version": "c3g_p1_t0_t1_t2_independent_validation_v1",
        "status": "P1_T0_T1_T2_PROTOCOL_VALIDATION_PASS" if passed == len(checks) else "P1_T0_T1_T2_PROTOCOL_VALIDATION_FAIL",
        "checks_passed": passed,
        "checks_total": len(checks),
        "checks": checks,
        "independent_validator_imports_builder": False,
        "simulator_runs": 0,
        "next_authorized_stage": "P1-T3 T0" if passed == len(checks) else "STOP_REPAIR_PROTOCOL",
    }
    target = out / "P1_T0_T1_T2_INDEPENDENT_VALIDATION.json"
    target.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": report["status"], "checks": f"{passed}/{len(checks)}"}))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
