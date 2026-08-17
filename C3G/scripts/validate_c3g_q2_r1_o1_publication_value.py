#!/usr/bin/env python3
"""Independent raw-arm validation for the C3G-Q2-R1 O1 audit.

This validator does not import the audit implementation.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
M4 = ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
O1 = ROOT / "outputs/c3g_q2_r1_v1/o1_publication_value_audit"


def load_json(path: Path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def load_jsonl(path: Path):
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def close(left: float, right: float) -> bool:
    return abs(float(left) - float(right)) < 1e-12


def main() -> None:
    arm_path = M4 / "C3G_Q2_R1_M4_ARM_ROWS.jsonl"
    route_path = M4 / "C3G_Q2_R1_M4_ROUTE.json"
    audit_path = O1 / "C3G_Q2_R1_O1_PUBLICATION_VALUE_AUDIT.json"
    validation_path = O1 / "C3G_Q2_R1_O1_INDEPENDENT_VALIDATION.json"

    arms = load_jsonl(arm_path)
    route = load_json(route_path)
    audit = load_json(audit_path)

    grouped = defaultdict(dict)
    for arm in arms:
        grouped[int(arm["canonical_row"])][int(arm["candidate_index"])] = arm

    checks = {
        "published_m4_route_preserved": route["unique_route"]
        == "M4_OPPORTUNITY_INSUFFICIENT",
        "arm_source_hash_matches_audit": audit["source_sha256"]["arm_rows"]
        == sha256(arm_path),
        "route_source_hash_matches_audit": audit["source_sha256"]["m4_route"]
        == sha256(route_path),
        "inventory_26x8": len(grouped) == 26
        and all(set(rows) == set(range(8)) for rows in grouped.values()),
        "all_208_arms_stable": len(arms) == 208 and all(row["stable"] for row in arms),
    }

    base_success = sum(
        int(rows[0]["terminal_success"]) for rows in grouped.values()
    )
    oracle_success = sum(
        max(int(row["terminal_success"]) for row in rows.values())
        for rows in grouped.values()
    )
    arm_success = sum(int(row["terminal_success"]) for row in arms)
    nonbase_success = sum(
        int(rows[index]["terminal_success"])
        for rows in grouped.values()
        for index in range(1, 8)
    )
    failure_rows = [
        rows for rows in grouped.values() if rows[0]["base_side"] == "BASE_FAILURE"
    ]
    success_rows = [
        rows for rows in grouped.values() if rows[0]["base_side"] == "BASE_SUCCESS"
    ]
    opportunity_positive = sum(
        int(any(rows[index]["terminal_success"] for index in range(1, 8)))
        for rows in failure_rows
    )

    candidate_metrics = {}
    for index in range(1, 8):
        rescue = sum(
            int(rows[index]["terminal_success"]) for rows in failure_rows
        )
        harm = sum(
            int(not rows[index]["terminal_success"]) for rows in success_rows
        )
        overall = sum(
            int(rows[index]["terminal_success"]) for rows in grouped.values()
        )
        candidate_metrics[index] = (overall, rescue, harm)

    checks.update(
        {
            "base_success_13_of_26": base_success == 13,
            "oracle_success_26_of_26": oracle_success == 26,
            "opportunity_13_of_13": opportunity_positive == 13
            and len(failure_rows) == 13,
            "candidate_1_25_rescue12_harm0": candidate_metrics[1] == (25, 12, 0),
            "candidate_3_25_rescue12_harm0": candidate_metrics[3] == (25, 12, 0),
            "candidate_6_25_rescue12_harm0": candidate_metrics[6] == (25, 12, 0),
            "candidate_5_24_rescue13_harm2": candidate_metrics[5] == (24, 13, 2),
            "audit_base_rate_exact": close(
                audit["metrics"]["base_overall_success"]["estimate"], base_success / 26
            ),
            "audit_oracle_rate_exact": close(
                audit["metrics"]["oracle_at_8_overall_success"]["estimate"],
                oracle_success / 26,
            ),
            "audit_random_k8_exact": close(
                audit["metrics"][
                    "random_k8_uniform_base_plus_7_expected_success"
                ]["estimate"],
                arm_success / 208,
            ),
            "audit_always_intervene_exact": close(
                audit["metrics"][
                    "always_intervene_uniform_7_expected_success"
                ]["estimate"],
                nonbase_success / (26 * 7),
            ),
            "o2_gate_reachability_correct": audit["gate_interpretation"][
                "o2_two_parent_improvement_gate_reachable"
            ]
            is False
            and oracle_success - max(value[0] for value in candidate_metrics.values())
            == 1,
            "all_forbidden_execution_counters_zero": all(
                value == 0 for value in audit["boundaries"].values()
            ),
        }
    )

    validation = {
        "schema_version": "c3g_q2_r1_o1_independent_validation_v1",
        "status": "VERIFIED" if all(checks.values()) else "FAILED",
        "validated_at_utc": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
        "passed": sum(checks.values()),
        "total": len(checks),
        "independent_recomputation": {
            "base_success_count": base_success,
            "oracle_success_count": oracle_success,
            "opportunity_positive_failure_count": opportunity_positive,
            "random_k8_success_mass": arm_success,
            "always_intervene_success_mass": nonbase_success,
            "candidate_metrics": {
                str(index): {
                    "overall_success": values[0],
                    "rescue": values[1],
                    "harm": values[2],
                }
                for index, values in candidate_metrics.items()
            },
        },
        "audit_sha256": sha256(audit_path),
    }
    validation_path.write_text(
        json.dumps(validation, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps({"status": validation["status"], "passed": validation["passed"], "total": validation["total"]}))
    if validation["status"] != "VERIFIED":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
