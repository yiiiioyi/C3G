#!/usr/bin/env python3
"""Independent, outcome-blind validation of the S4 frozen execution T0."""

from __future__ import annotations

import hashlib
import json
import tempfile
from collections import Counter
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_s3_s6_execution_v1"
T0 = OUT / "P1_S4_FORMAL_EXECUTION_T0.json"
AUTH = OUT / "P1_S4_FORMAL_EXECUTION_AUTHORIZATION.json"
ORDER = OUT / "P1_S4_FORMAL_EXECUTION_ORDER.jsonl"
CANDIDATES = OUT / "P1_S4_CANDIDATE_CONTRACT.jsonl"
INVENTORY = OUT / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
VALIDATION = OUT / "P1_S4_FORMAL_T0_INDEPENDENT_VALIDATION.json"
FORMAL_OUTPUT = OUT / "s4_formal_execution"
SEED = "C3G-P1-S4-ORDER-20260726"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def main() -> int:
    if VALIDATION.exists():
        raise SystemExit("P1_S4_T0_VALIDATION_NOT_FRESH")
    t0, auth = load(T0), load(AUTH)
    order, candidates, inventory = rows(ORDER), rows(CANDIDATES), rows(INVENTORY)
    expected = {
        (f"P1S3P-{parent:03d}", candidate, repeat)
        for parent in range(54)
        for candidate in range(8)
        for repeat in range(3)
    }
    observed = {
        (row["parent_id"], int(row["candidate_id"]), int(row["repeat_id"]))
        for row in order
    }
    expected_sorted = sorted(
        order,
        key=lambda row: (
            hashlib.sha256(
                (
                    f"{SEED}|{row['parent_id']}|{row['candidate_id']}|"
                    f"{row['repeat_id']}"
                ).encode()
            ).hexdigest(),
            row["branch_id"],
        ),
    )
    contract_counts = Counter(row["parent_id"] for row in candidates)
    selector_by_parent = {
        row["formal_parent_id"]: (
            1
            if row["perturbation_type"] == "object_translation"
            and row["severity"] == "medium"
            else 2
        )
        for row in inventory
    }
    checks = {
        "t0_self_hash_and_status": t0["status"] == "P1_S4_FORMAL_1296_READY"
        and t0["t0_sha256"]
        == sha256_json({k: v for k, v in t0.items() if k != "t0_sha256"}),
        "authorization_self_hash_and_status": auth["status"]
        == "P1_S4_FORMAL_1296_EXPLICITLY_AUTHORIZED"
        and auth["authorization_sha256"]
        == sha256_json(
            {k: v for k, v in auth.items() if k != "authorization_sha256"}
        ),
        "workload_54x8x3_exact": len(order) == 1296
        and observed == expected
        and len(observed) == 1296,
        "execution_order_deterministic_exact": order == expected_sorted
        and all(row["execution_index"] == index for index, row in enumerate(order))
        and all(row["shard"] == index // 144 + 1 for index, row in enumerate(order)),
        "nine_engineering_shards_exact": Counter(
            row["shard"] for row in order
        )
        == Counter({index: 144 for index in range(1, 10)}),
        "candidate_contract_54x8_exact": len(candidates) == 432
        and set(contract_counts) == {f"P1S3P-{index:03d}" for index in range(54)}
        and set(contract_counts.values()) == {8},
        "candidate_contract_self_consistent": all(
            row["candidate_outcome_fields_read"] == 0
            and row["frozen_coordinate"]["formal_fraction"] == 0.5
            and row["frozen_coordinate"]["candidate_index"] == row["candidate_id"]
            and row["candidate_static_contract_sha256"]
            == sha256_json(
                {
                    "candidate_id": row["candidate_id"],
                    "candidate_semantic_id": row["candidate_semantic_id"],
                    "descriptor_sha256": row["frozen_coordinate"][
                        "descriptor_sha256"
                    ],
                    "formal_fraction": 0.5,
                    "maximum_intervention_duration": row["frozen_coordinate"][
                        "maximum_intervention_duration"
                    ],
                    "source_mapping_sha256": row["source_mapping_sha256"],
                }
            )
            and row["coordinate_sha256"]
            == sha256_json(
                {
                    "s3_parent_id": row["parent_id"],
                    "parent_state_closure_sha256": next(
                        item["parent_state_closure_sha256"]
                        for item in inventory
                        if item["formal_parent_id"] == row["parent_id"]
                    ),
                    "candidate_static_contract_sha256": row[
                        "candidate_static_contract_sha256"
                    ],
                    "formal_fraction": 0.5,
                }
            )
            for row in candidates
        ),
        "selector_assignment_exact_without_sign_lookup": all(
            row["selector_v1_candidate"] == selector_by_parent[row["parent_id"]]
            for row in candidates
        ),
        "all_locked_source_hashes_exact": all(
            sha256_file(
                {
                    "t0": T0,
                    "s3_inventory": INVENTORY,
                    "candidate_contract": CANDIDATES,
                    "execution_order": ORDER,
                    "formal_runner": ROOT / "scripts/run_c3g_p1_s4_formal_1296.py",
                    "formal_supervisor": ROOT
                    / "scripts/supervise_c3g_p1_s4_formal_1296.py",
                    "completion_validator": ROOT
                    / "scripts/validate_c3g_p1_s4_completion_independent.py",
                    "parent_adapter": ROOT
                    / "c3g/experiments/c3g_p1_s3_parent.py",
                }[key]
            )
            == digest
            for key, digest in auth["source_sha256"].items()
            if key
            in {
                "t0",
                "s3_inventory",
                "candidate_contract",
                "execution_order",
                "formal_runner",
                "formal_supervisor",
                "completion_validator",
                "parent_adapter",
            }
        ),
        "fresh_formal_output": not FORMAL_OUTPUT.exists(),
        "historical_reuse_and_retry_zero": t0["historical_reuse"] == 0
        and auth["historical_reuse"] == 0
        and t0["automatic_retry"] is False
        and auth["automatic_retry"] is False,
        "outcome_blind_forbidden_counters_zero": all(
            value == 0 for value in t0["forbidden_counters"].values()
        ),
    }
    value = {
        "schema_version": "c3g_p1_s4_formal_t0_independent_validation_v1",
        "status": "P1_S4_FORMAL_T0_INDEPENDENT_VALIDATION_PASS"
        if all(checks.values())
        else "P1_S4_FORMAL_T0_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "candidate_outcome_fields_read": 0,
        "source_sha256": {
            "t0": sha256_file(T0),
            "authorization": sha256_file(AUTH),
            "order": sha256_file(ORDER),
            "candidate_contract": sha256_file(CANDIDATES),
            "inventory": sha256_file(INVENTORY),
        },
    }
    value["validation_sha256"] = sha256_json(value)
    with tempfile.NamedTemporaryFile("w", dir=OUT, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(VALIDATION)
    print(value["status"])
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
