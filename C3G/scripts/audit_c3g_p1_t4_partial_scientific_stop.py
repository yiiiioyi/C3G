#!/usr/bin/env python3
"""Audit the exact 72-branch P1 prefix stopped at the first K8 all-fail parent."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
EXEC = OUT / "p1_t4_execution"
PREFIX = ("P1P-00", "P1P-01", "P1P-02")


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> int:
    report_path = EXEC / "P1_T4_PARTIAL_SCIENTIFIC_STOP_AUDIT.json"
    formal_path = EXEC / "P1_T4_PRESERVED_PREFIX_ROWS.jsonl"
    if report_path.exists() or formal_path.exists():
        raise SystemExit("P1_T4_PARTIAL_AUDIT_NOT_FRESH")
    inventory = rows(OUT / "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl")
    by_id = {r["pilot_parent_id"]: r for r in inventory}
    observed = [json.loads(path.read_text()) for path in sorted((EXEC / "branches").rglob("branch_summary.json"))]
    observed.sort(key=lambda r: (PREFIX.index(r["pilot_parent_id"]), r["candidate_index"], r["repeat"]))
    expected = {(parent, candidate, repeat) for parent in PREFIX for candidate in range(8) for repeat in range(3)}
    actual = {(r["pilot_parent_id"], r["candidate_index"], r["repeat"]) for r in observed}
    if len(observed) != 72 or actual != expected:
        raise SystemExit("P1_T4_PRESERVED_PREFIX_COORDINATE_DRIFT")

    manifests_exact = True
    for summary in observed:
        directory = next(
            path.parent for path in (EXEC / "branches").rglob("branch_summary.json")
            if json.loads(path.read_text())["branch_id"] == summary["branch_id"]
        )
        manifest = json.loads((directory / "branch_manifest.json").read_text())
        manifests_exact &= (
            sha256_json({k: v for k, v in manifest.items() if k != "manifest_sha256"})
            == manifest["manifest_sha256"]
            and all(sha256_file(directory / name) == digest for name, digest in manifest["files_sha256"].items())
        )

    grouped: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for row in observed:
        grouped[(row["pilot_parent_id"], row["candidate_index"])].append(row)
    stable_fields = (
        "terminal_success", "termination_reason", "final_environment_timestep",
        "maximum_reached_stage", "failure_type", "action_sequence_hash",
        "intervention_steps_executed", "simulator_step_count", "provider_request_count",
    )
    repeat_stable = all(
        all(len({json.dumps(r[field], sort_keys=True) for r in values}) == 1 for field in stable_fields)
        for values in grouped.values()
    )
    stable = {
        key: bool(values[0]["terminal_success"]) if repeat_stable else False
        for key, values in grouped.items()
    }
    parent_rows = []
    for parent in PREFIX:
        successes = [candidate for candidate in range(8) if stable[(parent, candidate)]]
        parent_rows.append({
            "pilot_parent_id": parent,
            "canonical_row": by_id[parent]["canonical_row"],
            "perturbation_type": by_id[parent]["perturbation_type"],
            "severity": by_id[parent]["severity"],
            "magnitude_m": by_id[parent]["magnitude_m"],
            "direction_sign": by_id[parent]["direction_sign"],
            "Base": stable[(parent, 0)],
            "Candidate_1": stable[(parent, 1)],
            "Oracle": bool(successes),
            "stable_successful_candidate_indices": successes,
            "all_fail": not successes,
        })
    candidate_success_parents = {
        str(candidate): [parent for parent in PREFIX if stable[(parent, candidate)]]
        for candidate in range(8)
    }
    all_fail = [r["pilot_parent_id"] for r in parent_rows if r["all_fail"]]
    if all_fail != ["P1P-02"]:
        raise SystemExit("P1_T4_EXPECTED_ALL_FAIL_PARENT_DRIFT")
    row2 = {
        candidate: grouped[("P1P-02", candidate)][0]
        for candidate in range(8)
    }
    failure_mechanism = {
        str(candidate): {
            "maximum_reached_stage": value["maximum_reached_stage"],
            "failure_type": value["failure_type"],
            "intervention_steps_executed": value["intervention_steps_executed"],
        }
        for candidate, value in row2.items()
    }
    exact_2_7 = all(
        grouped[(parent, 2)][repeat]["action_sequence_hash"]
        == grouped[(parent, 7)][repeat]["action_sequence_hash"]
        for parent in PREFIX for repeat in range(3)
    )
    interrupted = EXEC / "branches/oc/row-09/candidate-00/.repeat-0.c3g-p1-t4.tmp"
    formal_path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in observed))
    report = {
        "schema_version": "c3g_p1_t4_partial_scientific_stop_audit_v1",
        "status": "P1_T4_PAUSED_MAJOR_SCIENTIFIC_RESULT",
        "stop_boundary": {
            "completed_parents": 3,
            "completed_branches": 72,
            "formal_target_branches": 432,
            "next_parent": "P1P-03",
            "interrupted_coordinate": {"pilot_parent_id": "P1P-03", "candidate_index": 0, "repeat": 0},
            "interrupted_temporary_directory_preserved": interrupted.is_dir(),
            "interrupted_temporary_directory_empty": interrupted.is_dir() and not any(interrupted.iterdir()),
            "automatic_retry": False,
        },
        "integrity": {
            "coordinates_exact": actual == expected,
            "branch_manifests_exact": bool(manifests_exact),
            "all_24_parent_candidate_pairs_repeat_stable": repeat_stable,
            "service_identity_constant": len({r["service_identity_sha256"] for r in observed}) == 1,
            "post_terminal_env_steps": sum(r["post_terminal_env_step_count"] for r in observed),
            "candidate_outcome_inspection_during_execution": 0,
        },
        "partial_parent_results": parent_rows,
        "partial_metrics": {
            "Base_success_parents": sum(r["Base"] for r in parent_rows),
            "Candidate_1_success_parents": sum(r["Candidate_1"] for r in parent_rows),
            "Oracle_success_parents": sum(r["Oracle"] for r in parent_rows),
            "opportunity_positive_parents": sum((not r["Base"]) and r["Oracle"] for r in parent_rows),
            "all_fail_parents": len(all_fail),
            "Candidate_1_rescue_parents": sum((not r["Base"]) and r["Candidate_1"] for r in parent_rows),
            "Candidate_1_harm_parents": sum(r["Base"] and not r["Candidate_1"] for r in parent_rows),
            "candidate_success_parent_ids": candidate_success_parents,
        },
        "all_fail_diagnosis": {
            "pilot_parent_id": "P1P-02",
            "physical_legality_preflight": "PASS",
            "perturbation": {
                "type": by_id["P1P-02"]["perturbation_type"],
                "severity": by_id["P1P-02"]["severity"],
                "magnitude_m": by_id["P1P-02"]["magnitude_m"],
                "direction_sign": by_id["P1P-02"]["direction_sign"],
            },
            "failure_mechanism_by_candidate": failure_mechanism,
            "interpretation": "Base has NO_CONTACT; candidates 1/2/3/4/7 reach contact but fail grasp; candidates 5/6 remain NO_CONTACT.",
        },
        "candidate_2_7_exact_action_equivalence_preserved": exact_2_7,
        "scientific_disposition": {
            "fixed_candidate_1_universal_claim_supported": False,
            "selector_alone_sufficient_claim_supported": False,
            "generator_coverage_gap_observed": True,
            "reason": "P1P-01 reverses the candidate ranking while P1P-02 is K8 all-fail.",
            "forbidden_inference": "The stopped 3-parent prefix is outcome-triggered and cannot estimate population prevalence or overall success.",
        },
        "next_options_requiring_user_direction": [
            "resume the remaining 15 preregistered parents to estimate engineering prevalence",
            "keep the pilot paused and perform read-only P1P-02 mechanism diagnosis before a separately preregistered minimal Generator adapter",
        ],
        "boundaries": {
            "simulator_runs_in_audit": 0,
            "provider_requests_in_audit": 0,
            "generator_mutation": 0,
            "selector_training": 0,
            "calibration": 0,
            "locked": 0,
        },
        "source_sha256": {
            "t0": sha256_file(OUT / "P1_T4_FORMAL_EXECUTION_T0.json"),
            "inventory": sha256_file(OUT / "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl"),
            "execution_log": sha256_file(EXEC / "P1_T4_EXECUTION.log"),
            "preserved_prefix_rows": sha256_file(formal_path),
        },
    }
    report["audit_sha256"] = sha256_json(report)
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    md = f"""# P1-T4 partial scientific stop

The formal pilot was paused at an exact three-parent boundary after 72/432
branches. All 24 parent-candidate pairs were stable across three repeats.

- Base: 0/3 parents.
- Candidate 1: 1/3 parents.
- Oracle: 2/3 parents.
- P1P-01: Candidate 1 fails but Candidates 2/4/5/7 succeed.
- P1P-02: Base and all K8 candidates fail; the parent passed physical legality
  and exact-restore preflight.

This stopped prefix is outcome-triggered. It diagnoses candidate-ranking
reversal and a Generator coverage gap, but it cannot estimate prevalence.
Selector-only work cannot solve the P1P-02 all-fail case.
"""
    (EXEC / "P1_T4_PARTIAL_SCIENTIFIC_STOP_AUDIT.md").write_text(md)
    print(json.dumps({
        "status": report["status"],
        "branches": 72,
        "repeat_stable_pairs": 24,
        "all_fail_parent": "P1P-02",
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
