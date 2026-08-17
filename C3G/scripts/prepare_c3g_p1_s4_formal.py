#!/usr/bin/env python3
"""Freeze the S4 54x8x3 formal execution without reading scientific outcomes."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
S2 = P1 / "p1_s2_structured_selector_protocol_v1"
OUT = P1 / "p1_s3_s6_execution_v1"
INVENTORY = OUT / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
S3_VALIDATION = OUT / "P1_S3_PARENT_INDEPENDENT_VALIDATION.json"
M4 = (
    ROOT
    / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
    / "C3G_Q2_R1_M4_MAPPING.jsonl"
)
CANDIDATE_FREEZE = P1 / "P1_T1_CANDIDATE_SEMANTIC_FREEZE.json"
SELECTOR = S2 / "P1_S2_STRUCTURED_SELECTOR_V1.json"
COMPARISON = S2 / "P1_S2_FORMAL_COMPARISON_AND_STATISTICS_PROTOCOL.json"
CANDIDATES = OUT / "P1_S4_CANDIDATE_CONTRACT.jsonl"
ORDER = OUT / "P1_S4_FORMAL_EXECUTION_ORDER.jsonl"
T0 = OUT / "P1_S4_FORMAL_EXECUTION_T0.json"
AUTH = OUT / "P1_S4_FORMAL_EXECUTION_AUTHORIZATION.json"
ORDER_SEED = "C3G-P1-S4-ORDER-20260726"
SERVICE_IDENTITY = (
    "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
)


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def write_jsonl(path: Path, values: list[dict]) -> None:
    path.write_text(
        "".join(json.dumps(value, sort_keys=True) + "\n" for value in values)
    )


def main() -> int:
    if any(path.exists() for path in (CANDIDATES, ORDER, T0, AUTH)):
        raise SystemExit("P1_S4_PREPARATION_OUTPUT_NOT_FRESH")
    s3 = load(S3_VALIDATION)
    inventory = rows(INVENTORY)
    selector = load(SELECTOR)
    comparison = load(COMPARISON)
    mapping = rows(M4)
    semantic_rows = load(CANDIDATE_FREEZE)["candidate_naming_table"]
    semantic = {int(row["candidate_index"]): row for row in semantic_rows}
    if not (
        s3["status"] == "P1_S3_54_OF_54_PARENT_VALIDATION_PASS"
        and s3["checks_passed"] == s3["checks_total"]
        and len(inventory) == 54
        and len({row["formal_parent_id"] for row in inventory}) == 54
        and selector["status"] == "P1_S2_STRUCTURED_SELECTOR_V1_FROZEN"
        and comparison["status"]
        == "P1_S2_FORMAL_COMPARISON_AND_GATE_FROZEN_NOT_RUN"
    ):
        raise SystemExit("P1_S4_S3_OR_S2_AUTHORITY_BLOCKED")

    templates: dict[int, dict] = {}
    invariance: dict[int, dict] = {}
    for candidate_id in range(8):
        group = [
            row
            for row in mapping
            if row["family_id"] == "OBJECT_CENTRIC_GEOMETRY_K8"
            and int(row["candidate_index"]) == candidate_id
        ]
        descriptors = {row["descriptor_sha256"] for row in group}
        durations = {int(row["maximum_intervention_duration"]) for row in group}
        fractions = {float(row["formal_fraction"]) for row in group}
        if not (
            group
            and descriptors == {semantic[candidate_id]["descriptor_sha256"]}
            and len(durations) == 1
            and fractions == {0.5}
            and all(row["candidate_outcome_fields_read"] == 0 for row in group)
        ):
            raise SystemExit(f"P1_S4_CANDIDATE_TEMPLATE_DRIFT:{candidate_id}")
        template = min(group, key=lambda row: int(row["canonical_row"]))
        templates[candidate_id] = template
        invariance[candidate_id] = {
            "descriptor_sha256": next(iter(descriptors)),
            "maximum_intervention_duration": next(iter(durations)),
            "formal_fraction": 0.5,
            "source_rows_verified": len(group),
        }

    contract_rows: list[dict] = []
    for parent in inventory:
        parent_id = parent["formal_parent_id"]
        cell = f"{parent['perturbation_type']}|{parent['severity']}"
        selected = int(selector["lookup"][cell])
        for candidate_id in range(8):
            template = templates[candidate_id]
            frozen_coordinate = {
                key: value
                for key, value in template.items()
                if key
                not in {
                    "canonical_row",
                    "coordinate_id",
                    "geometry_bin",
                    "geometry_fingerprint",
                    "m4_coordinate_sha256",
                    "parent_decision_index",
                    "parent_id",
                    "parent_observation_sha256",
                    "parent_state_closure_sha256",
                    "source_full_coordinate_sha256",
                    "split",
                }
            }
            static = {
                "candidate_id": candidate_id,
                "candidate_semantic_id": semantic[candidate_id][
                    "interpretable_name"
                ],
                "descriptor_sha256": template["descriptor_sha256"],
                "formal_fraction": 0.5,
                "maximum_intervention_duration": int(
                    template["maximum_intervention_duration"]
                ),
                "source_mapping_sha256": template["m4_coordinate_sha256"],
            }
            row = {
                "schema_version": "c3g_p1_s4_candidate_contract_v1",
                "parent_id": parent_id,
                "candidate_id": candidate_id,
                "candidate_semantic_id": static["candidate_semantic_id"],
                "candidate_static_contract_sha256": sha256_json(static),
                "selector_v1_candidate": selected,
                "candidate_outcome_fields_read": 0,
                "frozen_coordinate": frozen_coordinate,
                "source_mapping_sha256": template["m4_coordinate_sha256"],
            }
            row["coordinate_sha256"] = sha256_json(
                {
                    "s3_parent_id": parent_id,
                    "parent_state_closure_sha256": parent[
                        "parent_state_closure_sha256"
                    ],
                    "candidate_static_contract_sha256": row[
                        "candidate_static_contract_sha256"
                    ],
                    "formal_fraction": 0.5,
                }
            )
            contract_rows.append(row)
    write_jsonl(CANDIDATES, contract_rows)

    order_rows = []
    for parent in inventory:
        for candidate_id in range(8):
            for repeat_id in range(3):
                branch_id = (
                    f"s4-{parent['formal_parent_id']}-candidate-"
                    f"{candidate_id:02d}-repeat-{repeat_id}"
                )
                key = hashlib.sha256(
                    (
                        f"{ORDER_SEED}|{parent['formal_parent_id']}|"
                        f"{candidate_id}|{repeat_id}"
                    ).encode()
                ).hexdigest()
                order_rows.append(
                    {
                        "schema_version": "c3g_p1_s4_execution_order_v1",
                        "branch_id": branch_id,
                        "parent_id": parent["formal_parent_id"],
                        "candidate_id": candidate_id,
                        "repeat_id": repeat_id,
                        "order_key_sha256": key,
                    }
                )
    order_rows.sort(key=lambda row: (row["order_key_sha256"], row["branch_id"]))
    for index, row in enumerate(order_rows):
        row["execution_index"] = index
        row["shard"] = index // 144 + 1
    write_jsonl(ORDER, order_rows)

    forbidden = {
        "old_r6_outcome_read_for_parent_selection": 0,
        "candidate_outcome_read": 0,
        "complex_mlp_training": 0,
        "selector_rule_mutation": 0,
        "generator_mutation": 0,
        "calibration": 0,
        "locked": 0,
        "automatic_retry": 0,
    }
    t0 = {
        "schema_version": "c3g_p1_s4_formal_execution_t0_v1",
        "status": "P1_S4_FORMAL_1296_READY",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "parents": 54,
        "formal_k": 8,
        "repeats": 3,
        "formal_branches": 1296,
        "fraction": 0.5,
        "engineering_shards": 9,
        "branches_per_shard": 144,
        "statistical_unit": "parent",
        "execution_order_seed": ORDER_SEED,
        "historical_reuse": 0,
        "automatic_retry": False,
        "intermediate_outcome_viewing_allowed": False,
        "scientific_failure_hard_stop": False,
        "infrastructure_failure_hard_stop": True,
        "candidate_template_invariance": invariance,
        "forbidden_counters": forbidden,
        "source_sha256": {
            "s2_selector": sha256_file(SELECTOR),
            "s2_comparison": sha256_file(COMPARISON),
            "s3_inventory": sha256_file(INVENTORY),
            "s3_validation": sha256_file(S3_VALIDATION),
            "candidate_contract": sha256_file(CANDIDATES),
            "execution_order": sha256_file(ORDER),
            "m4_mapping": sha256_file(M4),
            "candidate_semantic_freeze": sha256_file(CANDIDATE_FREEZE),
        },
    }
    t0["t0_sha256"] = sha256_json(t0)
    write_json(T0, t0)

    sources = {
        "t0": sha256_file(T0),
        "s2_selector": sha256_file(SELECTOR),
        "s2_comparison": sha256_file(COMPARISON),
        "s3_inventory": sha256_file(INVENTORY),
        "s3_validation": sha256_file(S3_VALIDATION),
        "candidate_contract": sha256_file(CANDIDATES),
        "execution_order": sha256_file(ORDER),
        "formal_runner": sha256_file(
            ROOT / "scripts/run_c3g_p1_s4_formal_1296.py"
        ),
        "formal_supervisor": sha256_file(
            ROOT / "scripts/supervise_c3g_p1_s4_formal_1296.py"
        ),
        "completion_validator": sha256_file(
            ROOT / "scripts/validate_c3g_p1_s4_completion_independent.py"
        ),
        "parent_adapter": sha256_file(
            ROOT / "c3g/experiments/c3g_p1_s3_parent.py"
        ),
    }
    auth = {
        "schema_version": "c3g_p1_s4_formal_execution_authorization_v1",
        "status": "P1_S4_FORMAL_1296_EXPLICITLY_AUTHORIZED",
        "authorization_scope": "one-time fresh 54x8x3 formal execution",
        "user_authorization": (
            "连续执行 S3→S6；S4 固定顺序执行 54×8×3，允许 9 个工程分片，"
            "不得查看中间 outcome，不自动 retry。"
        ),
        "fresh_output_path": (
            "outputs/c3g_p1_task_perturbation_feasibility_v1/"
            "p1_s3_s6_execution_v1/s4_formal_execution"
        ),
        "service_identity_sha256": SERVICE_IDENTITY,
        "formal_workload": {"parents": 54, "formal_k": 8, "repeats": 3, "branches": 1296},
        "historical_reuse": 0,
        "automatic_retry": False,
        "source_sha256": sources,
    }
    auth["authorization_sha256"] = sha256_json(auth)
    write_json(AUTH, auth)
    print("P1_S4_FORMAL_1296_PREPARED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
