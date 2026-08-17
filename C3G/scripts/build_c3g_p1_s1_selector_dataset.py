#!/usr/bin/env python3
"""Build the leakage-controlled S1 selector dataset from frozen R6 evidence."""

from __future__ import annotations

import itertools
import json
import math
import tempfile
from collections import defaultdict
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_s0_s1_selector_diagnostic_v1"
PROTOCOL = OUT / "P1_S0_S1_SELECTOR_DIAGNOSTIC_PROTOCOL.json"
INVENTORY = P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
FORMAL_ROWS = (
    P1 / "p1_t5_r6_full_432_execution_v1/P1_T5_V3_FORMAL_BRANCH_ROWS.jsonl"
)
CANDIDATE_ROWS = P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_ROWS.jsonl"
REALIZED = P1 / "P1_T5_R6_REALIZED_EFFECTIVE_K_AUDIT.json"

PARENT_TABLE = OUT / "P1_S1_PARENT_TABLE.jsonl"
CANDIDATE_TABLE = OUT / "P1_S1_CANDIDATE_CLASS_TABLE.jsonl"
UTILITY_TABLE = OUT / "P1_S1_PARENT_CANDIDATE_UTILITY_ROWS.jsonl"
PAIRWISE_TABLE = OUT / "P1_S1_PAIRWISE_ROWS.jsonl"
LISTWISE_TABLE = OUT / "P1_S1_LISTWISE_GROUPS.jsonl"
SPLITS = OUT / "P1_S1_GROUPED_SPLITS.json"
FEATURE_AUDIT = OUT / "P1_S1_FEATURE_LEAKAGE_AUDIT.json"
MANIFEST = OUT / "P1_S1_SELECTOR_DATASET_MANIFEST.json"

CLASS_MEMBERS = {
    "BASE": [0],
    "C1": [1],
    "C2_7": [2, 7],
    "C3": [3],
    "C4": [4],
    "C5": [5],
    "C6": [6],
}
CLASS_ORDER = list(CLASS_MEMBERS)
TYPE_ORDER = [
    "object_translation",
    "source_support_translation",
    "goal_support_translation",
]
SEVERITY_ORDER = ["mild", "medium", "severe"]
GEOMETRY_ORDER = ["NEAR_GEOMETRY", "MID_GEOMETRY", "FAR_GEOMETRY"]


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


def atomic_jsonl(path: Path, values: list[dict]) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        for value in values:
            handle.write(json.dumps(value, sort_keys=True) + "\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def parent_features(row: dict, family_max: dict[str, float]) -> dict[str, float]:
    magnitude = float(row["magnitude_m"])
    translation = [float(x) for x in row["translation_xyz_m"]]
    norm = math.hypot(translation[0], translation[1])
    margin = row.get("conservative_post_translation_margin_lower_bound_m")
    features: dict[str, float] = {
        **{
            f"parent_type_{name}": float(row["perturbation_type"] == name)
            for name in TYPE_ORDER
        },
        **{
            f"parent_severity_{name}": float(row["severity"] == name)
            for name in SEVERITY_ORDER
        },
        **{
            f"parent_geometry_{name}": float(row["geometry_bin"] == name)
            for name in GEOMETRY_ORDER
        },
        "parent_direction_sign": float(row["direction_sign"]),
        "parent_magnitude_m": magnitude,
        "parent_magnitude_family_normalized": magnitude
        / family_max[row["perturbation_type"]],
        "parent_translation_x_m": translation[0],
        "parent_translation_y_m": translation[1],
        "parent_translation_z_m": translation[2],
        "parent_translation_unit_x": translation[0] / norm if norm else 0.0,
        "parent_translation_unit_y": translation[1] / norm if norm else 0.0,
        "parent_workspace_margin_m": float(margin) if margin is not None else 0.0,
        "parent_workspace_margin_missing": float(margin is None),
    }
    return features


def candidate_features(class_name: str, semantic: str) -> dict[str, float]:
    lower = semantic.lower()
    candidate_id = CLASS_MEMBERS[class_name][0]
    return {
        **{
            f"candidate_class_{name}": float(class_name == name)
            for name in CLASS_ORDER
        },
        "candidate_is_base": float(class_name == "BASE"),
        "candidate_row0_family": float("row0" in lower),
        "candidate_row4_family": float("row4" in lower),
        "candidate_contact_then_close": float("contact-then-close" in lower),
        "candidate_preclose": float("preclose" in lower),
        "candidate_deeper_contact": float("deeper-contact" in lower),
        "candidate_positive_wrist": float("positive-wrist" in lower),
        "candidate_negative_wrist": float("negative-wrist" in lower),
        "candidate_robust_hold_lift": float("robust-hold-lift" in lower),
        "candidate_formal_fraction": 0.0 if candidate_id == 0 else 0.5,
    }


def main() -> int:
    targets = (
        PARENT_TABLE,
        CANDIDATE_TABLE,
        UTILITY_TABLE,
        PAIRWISE_TABLE,
        LISTWISE_TABLE,
        SPLITS,
        FEATURE_AUDIT,
        MANIFEST,
    )
    if any(path.exists() for path in targets):
        raise SystemExit("P1_S1_DATASET_OUTPUT_NOT_FRESH")
    protocol = load(PROTOCOL)
    if protocol["status"] != "P1_S0_S1_SELECTOR_DIAGNOSTIC_PROTOCOL_FROZEN":
        raise SystemExit("P1_S1_PROTOCOL_NOT_FROZEN")
    inventory = rows(INVENTORY)
    formal = rows(FORMAL_ROWS)
    candidate_identity = rows(CANDIDATE_ROWS)
    realized = load(REALIZED)
    if (
        len(inventory) != 18
        or len(formal) != 432
        or realized["candidate_2_7_equivalent_parents"] != 18
    ):
        raise SystemExit("P1_S1_SOURCE_CARDINALITY_OR_EQUIVALENCE_FAIL")

    family_max: dict[str, float] = defaultdict(float)
    for row in inventory:
        family_max[row["perturbation_type"]] = max(
            family_max[row["perturbation_type"]], float(row["magnitude_m"])
        )
    parent_table = []
    for row in sorted(inventory, key=lambda value: value["pilot_parent_id"]):
        parent_table.append(
            {
                "schema_version": "c3g_p1_s1_parent_row_v1",
                "parent_key": row["pilot_parent_id"],
                "split_metadata": {
                    "perturbation_family": row["perturbation_type"],
                    "direction_sign": int(row["direction_sign"]),
                },
                "feature_values": parent_features(row, family_max),
                "feature_provenance": "pre-execution V3 parent inventory",
                "parent_key_is_model_feature": False,
                "canonical_row_is_model_feature": False,
                "outcome_fields_in_features": 0,
            }
        )

    by_candidate: dict[int, dict] = {}
    for row in candidate_identity:
        by_candidate.setdefault(row["candidate_id"], row)
    candidate_table = []
    for class_name in CLASS_ORDER:
        members = CLASS_MEMBERS[class_name]
        semantic = by_candidate[members[0]]["candidate_semantic_id"]
        candidate_table.append(
            {
                "schema_version": "c3g_p1_s1_candidate_class_row_v1",
                "training_class": class_name,
                "formal_candidate_members": members,
                "semantic_descriptor": semantic,
                "feature_values": candidate_features(class_name, semantic),
                "feature_provenance": "frozen pre-execution candidate contract",
                "formal_k8_members_preserved_for_evaluation": True,
                "outcome_fields_in_features": 0,
            }
        )

    branch_outcomes: dict[tuple[str, int], list[tuple[int, bool]]] = defaultdict(list)
    for row in formal:
        branch_outcomes[(row["v3_parent_id"], row["candidate_index"])].append(
            (int(row["repeat"]), bool(row["terminal_success"]))
        )
    utility_rows = []
    for parent in parent_table:
        parent_key = parent["parent_key"]
        class_outcomes: dict[str, list[bool]] = {}
        for class_name, members in CLASS_MEMBERS.items():
            member_outcomes = []
            for candidate_id in members:
                observed = sorted(branch_outcomes[(parent_key, candidate_id)])
                if [repeat for repeat, _ in observed] != [0, 1, 2]:
                    raise SystemExit(
                        f"P1_S1_REPEAT_COORDINATES_INVALID:{parent_key}:{candidate_id}"
                    )
                member_outcomes.append([value for _, value in observed])
            if any(values != member_outcomes[0] for values in member_outcomes[1:]):
                raise SystemExit(f"P1_S1_EQUIVALENT_CLASS_LABEL_DRIFT:{parent_key}")
            class_outcomes[class_name] = member_outcomes[0]
        base_mean = sum(class_outcomes["BASE"]) / 3.0
        c2_mean = sum(class_outcomes["C2_7"]) / 3.0
        for class_name in CLASS_ORDER:
            repeats = class_outcomes[class_name]
            mean = sum(repeats) / 3.0
            utility_rows.append(
                {
                    "schema_version": "c3g_p1_s1_parent_candidate_utility_v1",
                    "parent_key": parent_key,
                    "training_class": class_name,
                    "formal_candidate_members": CLASS_MEMBERS[class_name],
                    "repeat_successes": repeats,
                    "success_utility": mean,
                    "base_relative_utility": mean - base_mean,
                    "c2_relative_residual_utility": mean - c2_mean,
                    "repeat_stable": len(set(repeats)) == 1,
                    "label_confidence": abs(mean - 0.5) * 2.0,
                    "parent_is_statistical_unit": True,
                }
            )
    utility_lookup = {
        (row["parent_key"], row["training_class"]): row for row in utility_rows
    }
    pairwise_rows = []
    for parent in parent_table:
        parent_key = parent["parent_key"]
        for left, right in itertools.combinations(CLASS_ORDER, 2):
            left_u = utility_lookup[(parent_key, left)]["success_utility"]
            right_u = utility_lookup[(parent_key, right)]["success_utility"]
            pairwise_rows.append(
                {
                    "schema_version": "c3g_p1_s1_pairwise_row_v1",
                    "parent_key": parent_key,
                    "left_class": left,
                    "right_class": right,
                    "utility_difference": left_u - right_u,
                    "preference": 1 if left_u > right_u else -1 if left_u < right_u else 0,
                    "label_confidence": min(
                        utility_lookup[(parent_key, left)]["label_confidence"],
                        utility_lookup[(parent_key, right)]["label_confidence"],
                    ),
                    "parent_is_statistical_unit": True,
                }
            )
    listwise_groups = []
    for parent in parent_table:
        parent_key = parent["parent_key"]
        listwise_groups.append(
            {
                "schema_version": "c3g_p1_s1_listwise_group_v1",
                "parent_key": parent_key,
                "training_class_order": CLASS_ORDER,
                "success_utilities": [
                    utility_lookup[(parent_key, name)]["success_utility"]
                    for name in CLASS_ORDER
                ],
                "base_relative_utilities": [
                    utility_lookup[(parent_key, name)]["base_relative_utility"]
                    for name in CLASS_ORDER
                ],
                "c2_relative_residual_utilities": [
                    utility_lookup[(parent_key, name)][
                        "c2_relative_residual_utility"
                    ]
                    for name in CLASS_ORDER
                ],
                "repeat_stable": all(
                    utility_lookup[(parent_key, name)]["repeat_stable"]
                    for name in CLASS_ORDER
                ),
            }
        )

    all_parents = [row["parent_key"] for row in parent_table]
    families = sorted(
        {row["split_metadata"]["perturbation_family"] for row in parent_table}
    )
    signs = [-1, 1]
    grouped_splits = {
        "schema_version": "c3g_p1_s1_grouped_splits_v1",
        "LOPO": [
            {
                "fold_id": f"LOPO-{parent}",
                "train_parent_keys": [p for p in all_parents if p != parent],
                "test_parent_keys": [parent],
            }
            for parent in all_parents
        ],
        "leave_perturbation_family_out": [
            {
                "fold_id": f"LPFO-{family}",
                "train_parent_keys": [
                    row["parent_key"]
                    for row in parent_table
                    if row["split_metadata"]["perturbation_family"] != family
                ],
                "test_parent_keys": [
                    row["parent_key"]
                    for row in parent_table
                    if row["split_metadata"]["perturbation_family"] == family
                ],
            }
            for family in families
        ],
        "leave_sign_out": [
            {
                "fold_id": f"LSO-{sign:+d}",
                "train_parent_keys": [
                    row["parent_key"]
                    for row in parent_table
                    if row["split_metadata"]["direction_sign"] != sign
                ],
                "test_parent_keys": [
                    row["parent_key"]
                    for row in parent_table
                    if row["split_metadata"]["direction_sign"] == sign
                ],
            }
            for sign in signs
        ],
        "branch_level_random_split": False,
    }

    parent_feature_names = list(parent_table[0]["feature_values"])
    candidate_feature_names = list(candidate_table[0]["feature_values"])
    forbidden_tokens = [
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
    ]
    all_feature_names = parent_feature_names + candidate_feature_names
    leakage_hits = [
        name
        for name in all_feature_names
        if any(token in name.lower() for token in forbidden_tokens)
    ]
    feature_audit = {
        "schema_version": "c3g_p1_s1_feature_leakage_audit_v1",
        "status": "P1_S1_FEATURE_LEAKAGE_AUDIT_PASS"
        if not leakage_hits
        else "P1_S1_FEATURE_LEAKAGE_AUDIT_FAIL",
        "parent_feature_names": parent_feature_names,
        "candidate_feature_names": candidate_feature_names,
        "interaction_feature_count": len(parent_feature_names)
        * len(candidate_feature_names),
        "forbidden_name_hits": leakage_hits,
        "metadata_keys_excluded_from_model_matrix": [
            "parent_key",
            "source_parent_id",
            "canonical_row",
            "geometry_fingerprint",
            "all hashes",
        ],
        "post_action_or_future_feature_count": 0,
        "outcome_feature_count": 0,
        "branch_random_split": False,
    }
    feature_audit["audit_sha256"] = sha256_json(feature_audit)

    atomic_jsonl(PARENT_TABLE, parent_table)
    atomic_jsonl(CANDIDATE_TABLE, candidate_table)
    atomic_jsonl(UTILITY_TABLE, utility_rows)
    atomic_jsonl(PAIRWISE_TABLE, pairwise_rows)
    atomic_jsonl(LISTWISE_TABLE, listwise_groups)
    atomic_json(SPLITS, grouped_splits)
    atomic_json(FEATURE_AUDIT, feature_audit)
    manifest = {
        "schema_version": "c3g_p1_s1_selector_dataset_manifest_v1",
        "status": "P1_S1_SELECTOR_DATASET_COMPLETE"
        if not leakage_hits
        and len(parent_table) == 18
        and len(candidate_table) == 7
        and len(utility_rows) == 126
        and len(pairwise_rows) == 378
        and len(listwise_groups) == 18
        and all(row["repeat_stable"] for row in utility_rows)
        else "P1_S1_SELECTOR_DATASET_FAIL",
        "counts": {
            "parents": len(parent_table),
            "training_classes": len(candidate_table),
            "parent_candidate_rows": len(utility_rows),
            "pairwise_rows": len(pairwise_rows),
            "listwise_groups": len(listwise_groups),
            "repeat_stable_parent_candidate_cells": sum(
                row["repeat_stable"] for row in utility_rows
            ),
            "LOPO_folds": len(grouped_splits["LOPO"]),
            "family_out_folds": len(
                grouped_splits["leave_perturbation_family_out"]
            ),
            "sign_out_folds": len(grouped_splits["leave_sign_out"]),
        },
        "formal_k": 8,
        "training_k_eff": 7,
        "candidate_2_7_merged": True,
        "formal_evaluation_retains_k8": True,
        "parent_is_statistical_and_split_unit": True,
        "source_sha256": {
            "protocol": sha256_file(PROTOCOL),
            "inventory": sha256_file(INVENTORY),
            "formal_rows": sha256_file(FORMAL_ROWS),
            "candidate_identity_rows": sha256_file(CANDIDATE_ROWS),
            "realized_k": sha256_file(REALIZED),
        },
        "table_sha256": {
            path.name: sha256_file(path)
            for path in (
                PARENT_TABLE,
                CANDIDATE_TABLE,
                UTILITY_TABLE,
                PAIRWISE_TABLE,
                LISTWISE_TABLE,
                SPLITS,
                FEATURE_AUDIT,
            )
        },
        "counters": {
            "simulator_reset": 0,
            "env_step": 0,
            "provider_request": 0,
            "candidate_execution": 0,
            "calibration": 0,
            "locked": 0,
        },
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    atomic_json(MANIFEST, manifest)
    print(manifest["status"])
    return 0 if manifest["status"].endswith("COMPLETE") else 1


if __name__ == "__main__":
    raise SystemExit(main())
