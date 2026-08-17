#!/usr/bin/env python3
"""Freeze the P1 object-translation range repair from physical evidence only."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
PREFLIGHT = OUT / "p1_t4_physics_preflight_attempt_2"


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> int:
    protocol_path = OUT / "P1_T4_PHYSICAL_RANGE_REPAIR_PROTOCOL.json"
    inventory_path = OUT / "P1_T4_REPAIRED_PARENT_INVENTORY.jsonl"
    if protocol_path.exists() or inventory_path.exists():
        raise SystemExit("P1_T4_RANGE_REPAIR_OUTPUT_NOT_FRESH")
    report = json.loads((PREFLIGHT / "P1_T4_PHYSICS_PREFLIGHT_REPORT.json").read_text())
    validation = json.loads((PREFLIGHT / "P1_T4_PHYSICS_PREFLIGHT_INDEPENDENT_VALIDATION.json").read_text())
    physical_rows = jsonl(PREFLIGHT / "P1_T4_PHYSICS_PREFLIGHT_ROWS.jsonl")
    invalid = [row for row in physical_rows if not row["physical_valid"]]
    if (
        report["status"] != "P1_T4_PHYSICAL_RANGE_REPAIR_REQUIRED"
        or validation["status"] != "PASS"
        or len(invalid) != 4
        or {row["perturbation_type"] for row in invalid} != {"object_translation"}
        or {row["severity"] for row in invalid} != {"medium", "severe"}
        or not report["all_restore_exact"]
        or report["candidate_outcome_fields_read"] != 0
    ):
        raise SystemExit("P1_T4_RANGE_REPAIR_AUTHORITY_MISMATCH")

    source = jsonl(OUT / "P1_T0_PARENT_INVENTORY.jsonl")
    repaired_magnitudes = {"mild": 0.005, "medium": 0.010, "severe": 0.015}
    repaired = []
    for row in source:
        updated = dict(row)
        if row["perturbation_type"] == "object_translation":
            old = float(row["magnitude_m"])
            new = repaired_magnitudes[row["severity"]]
            scale = new / old
            updated["magnitude_m"] = new
            updated["translation_xyz_m"] = [round(float(x) * scale, 9) for x in row["translation_xyz_m"]]
            updated["conservative_post_translation_margin_lower_bound_m"] = (
                float(row["precheck_minimum_workspace_margin_m"]) - new
            )
            updated["range_repair"] = "object-only 0.5/1.0/1.5 cm from physical support/settle evidence"
        else:
            updated["range_repair"] = "unchanged; all original physical preflight cells passed"
        updated["candidate_outcome_fields_read_for_repair"] = 0
        repaired.append(updated)
    inventory_path.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in repaired))
    protocol = {
        "schema_version": "c3g_p1_t4_physical_range_repair_v1",
        "status": "P1_T4_PHYSICAL_RANGE_REPAIR_FROZEN_NOT_RUN",
        "authority": "P1-T0 range adjustment may use physical legality and restore evidence only",
        "trigger": {
            "preflight_status": report["status"],
            "valid": report["physically_valid"],
            "invalid": report["physically_invalid"],
            "invalid_scope": "object_translation medium/severe only",
            "all_restore_exact": report["all_restore_exact"],
        },
        "repair": {
            "object_translation_m": repaired_magnitudes,
            "source_support_translation_m": {"mild": 0.01, "medium": 0.02, "severe": 0.03},
            "goal_support_translation_m": {"mild": 0.01, "medium": 0.02, "severe": 0.03},
            "parents_changed": False,
            "directions_changed": False,
            "factorial_slots_changed": False,
        },
        "selection_firewall": {
            "Base_outcomes_read": 0,
            "candidate_outcomes_read": 0,
            "Candidate_1_3_6_success_read": 0,
            "range_chosen_from": ["support contact", "non-support collision", "settled pose error", "exact restore"],
        },
        "automatic_retry": False,
        "next_route": "one fresh physics preflight; formal K8 pilot only if 18/18 physically valid",
        "source_sha256": {
            "attempt2_report": sha256_file(PREFLIGHT / "P1_T4_PHYSICS_PREFLIGHT_REPORT.json"),
            "attempt2_rows": sha256_file(PREFLIGHT / "P1_T4_PHYSICS_PREFLIGHT_ROWS.jsonl"),
            "attempt2_validation": sha256_file(PREFLIGHT / "P1_T4_PHYSICS_PREFLIGHT_INDEPENDENT_VALIDATION.json"),
            "original_inventory": sha256_file(OUT / "P1_T0_PARENT_INVENTORY.jsonl"),
        },
        "repaired_inventory_sha256": sha256_file(inventory_path),
    }
    protocol["protocol_sha256"] = sha256_json(protocol)
    protocol_path.write_text(json.dumps(protocol, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": protocol["status"], "object_translation_m": repaired_magnitudes, "parents": 18}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
