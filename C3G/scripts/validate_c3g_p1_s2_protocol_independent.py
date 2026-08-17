#!/usr/bin/env python3
"""Independent S2 protocol and outcome-blind registration validation."""

from __future__ import annotations

import hashlib
import json
import tempfile
from collections import Counter
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_s2_structured_selector_protocol_v1"
S1_REPORT = (
    P1
    / "p1_s0_s1_selector_diagnostic_v1/P1_S1_DIAGNOSTIC_FEASIBILITY_REPORT.json"
)
S1_VALIDATION = (
    P1
    / "p1_s0_s1_selector_diagnostic_v1/P1_S1_DIAGNOSTIC_INDEPENDENT_VALIDATION.json"
)
R6_INVENTORY = P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"

S1_LOCK = OUT / "P1_S2_S1_EVIDENCE_LOCK.json"
SELECTOR = OUT / "P1_S2_STRUCTURED_SELECTOR_V1.json"
PARENTS = OUT / "P1_S2_OUTCOME_BLIND_PARENT_REGISTRATION.jsonl"
RESERVES = OUT / "P1_S2_OUTCOME_BLIND_RESERVE_REGISTRATION.jsonl"
COHORT = OUT / "P1_S2_INDEPENDENT_COHORT_PROTOCOL.json"
FORMAL = OUT / "P1_S2_FORMAL_COMPARISON_AND_STATISTICS_PROTOCOL.json"
STATUS = OUT / "P1_S2_PROTOCOL_STATUS.json"
OUTPUT = OUT / "P1_S2_PROTOCOL_INDEPENDENT_VALIDATION.json"

FAMILIES = {
    "object_translation",
    "source_support_translation",
    "goal_support_translation",
}
SEVERITIES = {"mild", "medium", "severe"}
SIGNS = {-1, 1}


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def expected_seed(kind: str, row: dict) -> tuple[int, str]:
    if kind == "PRIMARY":
        suffix = row["cell_replicate"]
    else:
        suffix = row["reserve_rank"]
    token = f"C3G-P1-S2-V1|{kind}|{row['cohort_cell']}|{suffix}"
    digest = hashlib.sha256(token.encode()).digest()
    return int.from_bytes(digest[:8], "big") & 0x7FFFFFFF, hashlib.sha256(
        token.encode()
    ).hexdigest()


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_S2_VALIDATION_NOT_FRESH")
    s1_lock = load(S1_LOCK)
    selector = load(SELECTOR)
    parents = rows(PARENTS)
    reserves = rows(RESERVES)
    cohort = load(COHORT)
    formal = load(FORMAL)
    status = load(STATUS)
    s1_report = load(S1_REPORT)
    s1_validation = load(S1_VALIDATION)
    r6_ids = {row["pilot_parent_id"] for row in rows(R6_INVENTORY)}

    expected_cells = {
        (family, severity, sign)
        for family in FAMILIES
        for severity in SEVERITIES
        for sign in SIGNS
    }
    parent_cells = Counter(
        (row["perturbation_type"], row["severity"], row["direction_sign"])
        for row in parents
    )
    reserve_cells = Counter(
        tuple(row["cohort_cell"].rsplit("|", 2))
        for row in reserves
    )
    # Convert the parsed sign string for independent cell comparison.
    reserve_cells_typed = Counter(
        (family, severity, int(sign))
        for (family, severity, sign), count in reserve_cells.items()
        for _ in range(count)
    )
    seeds_exact = True
    for row in parents:
        seed, digest = expected_seed("PRIMARY", row)
        seeds_exact &= row["reset_seed"] == seed
        seeds_exact &= row["reset_seed_derivation_sha256"] == digest
    for row in reserves:
        seed, digest = expected_seed("RESERVE", row)
        seeds_exact &= row["reset_seed"] == seed
        seeds_exact &= row["reset_seed_derivation_sha256"] == digest

    s1_exact = (
        s1_lock["status"] == "P1_S2_S1_EVIDENCE_LOCK_PASS"
        and s1_lock["checks_passed"] == s1_lock["checks_total"] == 9
        and s1_report["baselines"]["Candidate_2"]["success_parents"] == 16
        and s1_report["grouped_oof"]["LOPO"]["phase_heuristic"][
            "success_parents"
        ]
        == 18
        and s1_report["grouped_oof"]["LOPO"]["phase_heuristic"][
            "harm_relative_to_c2"
        ]
        == 0
        and s1_validation["status"]
        == "P1_S1_DIAGNOSTIC_INDEPENDENT_VALIDATION_PASS"
    )
    selector_exact = (
        selector["status"] == "P1_S2_STRUCTURED_SELECTOR_V1_FROZEN"
        and selector["default_candidate"] == 2
        and selector["conditioning_keys"] == ["perturbation_type", "severity"]
        and selector["direction_sign_is_lookup_key"] is False
        and len(selector["lookup"]) == 9
        and selector["lookup"]["object_translation|medium"] == 1
        and all(
            value == 2
            for key, value in selector["lookup"].items()
            if key != "object_translation|medium"
        )
        and selector["unknown_family"]["action"] == "ABSTAIN"
        and selector["outcome_after_freeze_modification_allowed"] is False
    )
    forbidden_parent_outcomes = all(
        row["candidate_outcome_fields_read_for_registration"] == 0
        and row["r6_outcome_fields_read_for_registration"] == 0
        for row in parents
    ) and all(
        row["candidate_outcome_fields_read_for_replacement"] == 0
        for row in reserves
    )
    registrations_exact = (
        len(parents) == 54
        and len(reserves) == 36
        and set(parent_cells) == expected_cells
        and all(count == 3 for count in parent_cells.values())
        and set(reserve_cells_typed) == expected_cells
        and all(count == 2 for count in reserve_cells_typed.values())
        and len({row["registered_parent_id"] for row in parents}) == 54
        and not ({row["registered_parent_id"] for row in parents} & r6_ids)
        and len({row["reset_seed"] for row in parents + reserves}) == 90
        and seeds_exact
    )
    pending_physical_truthful = (
        all(
            row["registration_state"]
            == "REGISTERED_PENDING_EXACT_RESTORE_AND_PASSIVE_STABILITY"
            and row["exact_restore_gate"] == "PENDING_NOT_RUN"
            and row["passive_stability_gate"] == "PENDING_NOT_RUN"
            for row in parents
        )
        and status["primary_parent_physical_gates_passed"] == 0
    )
    cohort_exact = (
        cohort["target_design"]["target_parents"] == 54
        and cohort["target_design"]["cells"] == 18
        and cohort["target_design"]["primary_parents_per_sign_cell"] == 3
        and cohort["registration"]["new_init_required"] is True
        and cohort["registration"]["new_geometry_fingerprint_vs_r6_required"]
        is True
        and cohort["registration"]["within_cohort_geometry_fingerprint_unique_required"]
        is True
        and cohort["registration"]["calibration_or_locked_rows_allowed"] is False
        and cohort["registration"]["existing_unused_discovery_geometry_rows"] == 8
        and cohort["materialization_gate_not_run"]["outcome_fields_allowed"] == 0
        and cohort["materialization_gate_not_run"]["candidate_execution_allowed"]
        is False
    )
    formal_exact = (
        formal["formal_k"] == 8
        and formal["fraction"] == 0.5
        and formal["parents"] == 54
        and formal["repeats_per_parent_arm"] == 3
        and formal["formal_branches_if_authorized"] == 1296
        and formal["comparison_arms"]["Base"] == [0]
        and formal["comparison_arms"]["Candidate2"] == [2]
        and formal["comparison_arms"]["K2_[1,5]"] == [1, 5]
        and formal["comparison_arms"]["Oracle@8"] == list(range(8))
        and formal["statistical_unit"] == "parent"
        and formal["repeat_policy"]["repeats_are_independent_samples"] is False
        and formal["paired_comparison_against"] == "Candidate2"
        and formal["gate"]["all_required"]["relative_harm_count_max"] == 0
        and formal["gate"]["all_required"][
            "rescue_in_distinct_sign_stratified_cells_min"
        ]
        == 2
        and formal["gate"]["unknown_family_generalization_claim_allowed"] is False
        and formal["explicit_future_execution_authorization_required"] is True
    )
    counters_zero = all(value == 0 for value in cohort["counters"].values()) and all(
        value == 0 for value in formal["counters"].values()
    )
    hashes_exact = all(
        status["source_sha256"][name] == sha256_file(path)
        for name, path in {
            "s1_lock": S1_LOCK,
            "selector_v1": SELECTOR,
            "parent_registration": PARENTS,
            "reserve_registration": RESERVES,
            "cohort_protocol": COHORT,
            "formal_protocol": FORMAL,
        }.items()
    )
    checks = {
        "s1_evidence_lock_exact": s1_exact,
        "structured_selector_v1_exact": selector_exact,
        "sign_not_direct_lookup_key": selector["direction_sign_is_lookup_key"]
        is False
        and all("|-1" not in key and "|+1" not in key for key in selector["lookup"]),
        "primary_54_and_reserve_36_registration_exact": registrations_exact,
        "registration_outcome_blind": forbidden_parent_outcomes,
        "new_unique_geometry_gate_frozen": cohort_exact,
        "physical_gates_truthfully_pending_not_run": pending_physical_truthful,
        "formal_comparison_statistics_and_gate_exact": formal_exact,
        "all_source_hashes_exact": hashes_exact,
        "all_forbidden_runtime_counters_zero": counters_zero,
        "final_status_ready_not_run": status["status"]
        == "STRUCTURED_SELECTOR_NEW_COHORT_PROTOCOL_READY_NOT_RUN"
        and status["cohort_formal_execution_authorized"] is False
        and status["cohort_formal_execution_run"] is False,
        "no_calibration_locked_or_complex_mlp": status["calibration_run"] is False
        and status["locked_run"] is False
        and status["complex_mlp_training"] is False,
    }
    value = {
        "schema_version": "c3g_p1_s2_protocol_independent_validation_v1",
        "status": "P1_S2_PROTOCOL_INDEPENDENT_VALIDATION_PASS"
        if all(checks.values())
        else "P1_S2_PROTOCOL_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "primary_parent_slots": 54,
        "physical_gates_passed": 0,
        "formal_branches_executed": 0,
        "final_protocol_status": status["status"],
        "source_sha256": {
            "s1_lock": sha256_file(S1_LOCK),
            "selector_v1": sha256_file(SELECTOR),
            "parents": sha256_file(PARENTS),
            "reserves": sha256_file(RESERVES),
            "cohort": sha256_file(COHORT),
            "formal": sha256_file(FORMAL),
            "status": sha256_file(STATUS),
        },
    }
    value["validation_sha256"] = sha256_json(value)
    atomic_json(OUTPUT, value)
    print(value["status"])
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
