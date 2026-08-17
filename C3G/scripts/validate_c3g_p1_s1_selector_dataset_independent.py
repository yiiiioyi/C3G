#!/usr/bin/env python3
"""Independent S1 dataset validation; imports no dataset builder."""

from __future__ import annotations

import json
import tempfile
from collections import defaultdict
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_s0_s1_selector_diagnostic_v1"
FORMAL = P1 / "p1_t5_r6_full_432_execution_v1/P1_T5_V3_FORMAL_BRANCH_ROWS.jsonl"
MANIFEST = OUT / "P1_S1_SELECTOR_DATASET_MANIFEST.json"
OUTPUT = OUT / "P1_S1_SELECTOR_DATASET_INDEPENDENT_VALIDATION.json"

TABLES = {
    "parents": OUT / "P1_S1_PARENT_TABLE.jsonl",
    "candidates": OUT / "P1_S1_CANDIDATE_CLASS_TABLE.jsonl",
    "utilities": OUT / "P1_S1_PARENT_CANDIDATE_UTILITY_ROWS.jsonl",
    "pairwise": OUT / "P1_S1_PAIRWISE_ROWS.jsonl",
    "listwise": OUT / "P1_S1_LISTWISE_GROUPS.jsonl",
}
SPLITS = OUT / "P1_S1_GROUPED_SPLITS.json"
FEATURE_AUDIT = OUT / "P1_S1_FEATURE_LEAKAGE_AUDIT.json"


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_S1_DATASET_VALIDATION_NOT_FRESH")
    manifest = load(MANIFEST)
    parent_rows = rows(TABLES["parents"])
    candidate_rows = rows(TABLES["candidates"])
    utilities = rows(TABLES["utilities"])
    pairwise = rows(TABLES["pairwise"])
    listwise = rows(TABLES["listwise"])
    splits = load(SPLITS)
    feature_audit = load(FEATURE_AUDIT)
    formal = rows(FORMAL)

    formal_outcomes: dict[tuple[str, int], list[tuple[int, bool]]] = defaultdict(list)
    for row in formal:
        formal_outcomes[(row["v3_parent_id"], row["candidate_index"])].append(
            (int(row["repeat"]), bool(row["terminal_success"]))
        )
    utility_lookup = {
        (row["parent_key"], row["training_class"]): row for row in utilities
    }
    members = {
        row["training_class"]: row["formal_candidate_members"]
        for row in candidate_rows
    }
    label_exact = True
    merge_exact = True
    for key, dataset_row in utility_lookup.items():
        parent, class_name = key
        candidate_values = []
        for candidate in members[class_name]:
            observed = sorted(formal_outcomes[(parent, candidate)])
            candidate_values.append([value for _, value in observed])
        merge_exact &= all(values == candidate_values[0] for values in candidate_values)
        expected = candidate_values[0]
        label_exact &= dataset_row["repeat_successes"] == expected
        label_exact &= dataset_row["success_utility"] == sum(expected) / 3.0
        base = sorted(formal_outcomes[(parent, 0)])
        c2 = sorted(formal_outcomes[(parent, 2)])
        base_mean = sum(value for _, value in base) / 3.0
        c2_mean = sum(value for _, value in c2) / 3.0
        label_exact &= (
            dataset_row["base_relative_utility"]
            == dataset_row["success_utility"] - base_mean
        )
        label_exact &= (
            dataset_row["c2_relative_residual_utility"]
            == dataset_row["success_utility"] - c2_mean
        )

    parent_keys = {row["parent_key"] for row in parent_rows}
    split_exact = (
        len(splits["LOPO"]) == 18
        and len(splits["leave_perturbation_family_out"]) == 3
        and len(splits["leave_sign_out"]) == 2
        and splits["branch_level_random_split"] is False
    )
    for split_name in (
        "LOPO",
        "leave_perturbation_family_out",
        "leave_sign_out",
    ):
        observed_tests = []
        for fold in splits[split_name]:
            train = set(fold["train_parent_keys"])
            test = set(fold["test_parent_keys"])
            split_exact &= not (train & test) and train | test == parent_keys
            observed_tests.extend(test)
        split_exact &= set(observed_tests) == parent_keys
        split_exact &= len(observed_tests) == len(parent_keys)

    feature_names = []
    for row in parent_rows + candidate_rows:
        feature_names.extend(row["feature_values"])
    forbidden = (
        "success",
        "failure",
        "terminal",
        "stage",
        "outcome",
        "provider",
        "timestep",
        "parent_id",
        "parent_key",
        "canonical_row",
        "fingerprint",
        "sha256",
    )
    forbidden_hits = sorted(
        {name for name in feature_names if any(token in name.lower() for token in forbidden)}
    )
    table_hashes_exact = all(
        manifest["table_sha256"][path.name] == sha256_file(path)
        for path in (*TABLES.values(), SPLITS, FEATURE_AUDIT)
    )
    pairwise_exact = True
    for row in pairwise:
        left = utility_lookup[(row["parent_key"], row["left_class"])][
            "success_utility"
        ]
        right = utility_lookup[(row["parent_key"], row["right_class"])][
            "success_utility"
        ]
        pairwise_exact &= row["utility_difference"] == left - right
        pairwise_exact &= row["preference"] == (
            1 if left > right else -1 if left < right else 0
        )
    listwise_exact = all(
        len(row["training_class_order"]) == len(row["success_utilities"]) == 7
        and len(set(row["training_class_order"])) == 7
        for row in listwise
    )
    checks = {
        "manifest_complete": manifest["status"] == "P1_S1_SELECTOR_DATASET_COMPLETE",
        "cardinalities_18_7_126_378_18": len(parent_rows) == 18
        and len(candidate_rows) == 7
        and len(utilities) == 126
        and len(pairwise) == 378
        and len(listwise) == 18,
        "formal_source_432": len(formal) == 432,
        "candidate_2_7_repeatwise_merge_exact": merge_exact,
        "utilities_recomputed_exact": label_exact,
        "pairwise_labels_recomputed_exact": pairwise_exact,
        "listwise_groups_exact": listwise_exact,
        "all_126_cells_repeat_stable": all(
            row["repeat_stable"] and row["label_confidence"] == 1.0
            for row in utilities
        ),
        "grouped_splits_disjoint_complete": split_exact,
        "branch_random_split_forbidden": splits["branch_level_random_split"] is False,
        "feature_whitelist_no_forbidden_names": not forbidden_hits
        and feature_audit["post_action_or_future_feature_count"] == 0
        and feature_audit["outcome_feature_count"] == 0,
        "parent_identifier_metadata_only": all(
            row["parent_key_is_model_feature"] is False for row in parent_rows
        ),
        "table_hashes_exact": table_hashes_exact,
        "no_runtime_actions": all(value == 0 for value in manifest["counters"].values()),
    }
    value = {
        "schema_version": "c3g_p1_s1_dataset_independent_validation_v1",
        "status": "P1_S1_SELECTOR_DATASET_INDEPENDENT_VALIDATION_PASS"
        if all(checks.values())
        else "P1_S1_SELECTOR_DATASET_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "forbidden_feature_name_hits": forbidden_hits,
        "source_sha256": {
            "manifest": sha256_file(MANIFEST),
            "formal_rows": sha256_file(FORMAL),
            **{name: sha256_file(path) for name, path in TABLES.items()},
            "splits": sha256_file(SPLITS),
            "feature_audit": sha256_file(FEATURE_AUDIT),
        },
    }
    value["validation_sha256"] = sha256_json(value)
    atomic_json(OUTPUT, value)
    print(value["status"])
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
