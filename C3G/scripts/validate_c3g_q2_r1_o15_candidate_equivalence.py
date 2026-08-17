#!/usr/bin/env python3
"""Independent validator for the O1.5 candidate-equivalence audit."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from scipy.stats import beta, binomtest


ROOT = Path(__file__).resolve().parents[1]
M4 = ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
O15 = ROOT / "outputs/c3g_q2_r1_v1/o15_candidate_equivalence_audit"


def load_json(path: Path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def load_jsonl(path: Path):
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_directory(branch: dict) -> Path:
    relative = branch.get("m4_source_directory") or branch.get("m4_suffix_source_directory")
    if not relative:
        raise KeyError(branch["branch_id"])
    return ROOT / relative


def main() -> None:
    arms_path = M4 / "C3G_Q2_R1_M4_ARM_ROWS.jsonl"
    branches_path = M4 / "C3G_Q2_R1_M4_BRANCH_ROWS.jsonl"
    mapping_path = M4 / "C3G_Q2_R1_M4_MAPPING.jsonl"
    route_path = M4 / "C3G_Q2_R1_M4_ROUTE.json"
    audit_path = O15 / "C3G_Q2_R1_O15_CANDIDATE_EQUIVALENCE_AUDIT.json"
    output_path = O15 / "C3G_Q2_R1_O15_INDEPENDENT_VALIDATION.json"

    arms = load_jsonl(arms_path)
    branches = load_jsonl(branches_path)
    mappings = load_jsonl(mapping_path)
    route = load_json(route_path)
    audit = load_json(audit_path)
    arm_by = {(int(row["canonical_row"]), int(row["candidate_index"])): row for row in arms}
    branch_by = {
        (int(row["canonical_row"]), int(row["candidate_index"]), int(row["repeat"])): row
        for row in branches
    }
    mapping_by = {
        (int(row["canonical_row"]), int(row["candidate_index"])): row for row in mappings
    }
    parents = sorted({parent for parent, _ in arm_by})

    vectors = {
        candidate: tuple(
            int(arm_by[(parent, candidate)]["terminal_success"]) for parent in parents
        )
        for candidate in range(1, 8)
    }
    outcome_groups = defaultdict(list)
    for candidate, vector in vectors.items():
        outcome_groups[vector].append(candidate)
    missed = {
        candidate: [
            parent
            for parent in parents
            if arm_by[(parent, 0)]["base_side"] == "BASE_FAILURE"
            and not arm_by[(parent, candidate)]["terminal_success"]
        ]
        for candidate in (1, 3, 6)
    }
    action_hash_vectors = {
        candidate: tuple(
            arm_by[(parent, candidate)]["branch_action_sequence_hashes"][0]
            for parent in parents
        )
        for candidate in range(1, 8)
    }

    descriptor_distances = []
    for parent in parents:
        left = {
            target["node"]: np.asarray(target["target_T_bowl_eef"], dtype=float)
            for target in mapping_by[(parent, 1)]["descriptor"]["geometric_targets"]
        }
        right = {
            target["node"]: np.asarray(target["target_T_bowl_eef"], dtype=float)
            for target in mapping_by[(parent, 3)]["descriptor"]["geometric_targets"]
        }
        descriptor_distances.extend(
            float(np.linalg.norm(left[node][:3, 3] - right[node][:3, 3]))
            for node in set(left) & set(right)
        )

    base = [int(arm_by[(parent, 0)]["terminal_success"]) for parent in parents]
    candidate_one = list(vectors[1])
    rescue = sum(lhs == 0 and rhs == 1 for lhs, rhs in zip(base, candidate_one))
    harm = sum(lhs == 1 and rhs == 0 for lhs, rhs in zip(base, candidate_one))
    mcnemar = float(binomtest(rescue, rescue + harm, 0.5).pvalue)
    zero_harm_one_sided_upper = float(beta.ppf(0.95, 1, 13))

    harm_mechanisms = []
    for parent in (24, 49):
        summary = load_json(source_directory(branch_by[(parent, 5, 0)]) / "branch_summary.json")
        steps = load_jsonl(source_directory(branch_by[(parent, 5, 0)]) / "step_rows.jsonl")
        harm_mechanisms.append(
            (
                summary["failure_type"],
                summary["maximum_reached_stage"],
                any(row["evidence"].get("drop_slip_event") for row in steps),
            )
        )

    checks = {
        "published_route_preserved": route["unique_route"] == "M4_OPPORTUNITY_INSUFFICIENT",
        "source_hashes_exact": audit["source_sha256"]
        == {
            "arms": sha256(arms_path),
            "branches": sha256(branches_path),
            "mapping": sha256(mapping_path),
            "route": sha256(route_path),
        },
        "inventory_exact_208_624_208": len(arms) == 208
        and len(branches) == 624
        and len(mappings) == 208,
        "six_unique_outcome_patterns": len(outcome_groups) == 6,
        "candidate_2_7_outcome_equivalent": sorted(outcome_groups[vectors[2]]) == [2, 7],
        "candidate_1_3_hamming_2": sum(a != b for a, b in zip(vectors[1], vectors[3])) == 2,
        "candidate_1_6_hamming_2": sum(a != b for a, b in zip(vectors[1], vectors[6])) == 2,
        "candidate_1_3_6_miss_distinct_parents": missed == {1: [19], 3: [10], 6: [45]},
        "six_exact_action_hash_classes_candidate_2_7_duplicate": len(
            set(action_hash_vectors.values())
        )
        == 6
        and action_hash_vectors[2] == action_hash_vectors[7],
        "candidate_1_3_descriptor_translation_5mm": abs(
            float(np.mean(descriptor_distances)) - 0.005
        )
        < 1e-12,
        "candidate_1_vs_base_discordance_12_0": rescue == 12 and harm == 0,
        "candidate_1_mcnemar_exact": abs(mcnemar - 0.00048828125) < 1e-15,
        "zero_of_13_one_sided_upper_exact": abs(
            zero_harm_one_sided_upper
            - audit["parent_level_statistics"]["candidate_1_vs_base"][
                "harm_rate_success_parents"
            ]["one_sided_95_upper"]
        )
        < 1e-15,
        "candidate_5_harm_mechanism_exact": harm_mechanisms
        == [
            ("DROP_OR_SLIP", "S4_TRANSPORT_TO_PLATE", True),
            ("DROP_OR_SLIP", "S4_TRANSPORT_TO_PLATE", True),
        ],
        "restore_arm_stability_exact": all(row["stable"] for row in arms)
        and all(len(set(row["branch_action_sequence_hashes"])) == 1 for row in arms),
        "parent_hashes_constant_across_branches": all(
            len(
                {
                    (
                        branch_by[(parent, candidate, repeat)]["parent_state_closure_sha256"],
                        branch_by[(parent, candidate, repeat)]["parent_observation_sha256"],
                    )
                    for candidate in range(8)
                    for repeat in range(3)
                }
            )
            == 1
            for parent in parents
        ),
        "all_forbidden_execution_counters_zero": all(
            value == 0 for value in audit["boundaries"].values()
        ),
        "selection_provenance_marks_m4_development": audit[
            "split_and_selection_provenance"
        ]["candidate_1_m4_25_of_26_is_not_held_out"],
    }
    validation = {
        "schema_version": "c3g_q2_r1_o15_independent_validation_v1",
        "status": "VERIFIED" if all(checks.values()) else "FAILED",
        "validated_at_utc": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
        "passed": sum(checks.values()),
        "total": len(checks),
        "audit_sha256": sha256(audit_path),
        "independent_recomputation": {
            "unique_outcome_patterns": len(outcome_groups),
            "missed_failure_parents": {str(key): value for key, value in missed.items()},
            "exact_action_hash_classes": len(set(action_hash_vectors.values())),
            "candidate_1_3_mean_descriptor_translation_m": float(
                np.mean(descriptor_distances)
            ),
            "candidate_1_vs_base_rescue_harm": [rescue, harm],
            "candidate_1_mcnemar_p": mcnemar,
            "zero_of_13_harm_one_sided_95_upper": zero_harm_one_sided_upper,
        },
    }
    output_path.write_text(
        json.dumps(validation, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps({"status": validation["status"], "passed": validation["passed"], "total": validation["total"]}))
    if validation["status"] != "VERIFIED":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
