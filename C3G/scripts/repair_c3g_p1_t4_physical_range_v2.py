#!/usr/bin/env python3
"""Second physical-only object-translation range repair for P1."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
PREFLIGHT = OUT / "p1_t4_physics_preflight_repair_v1"


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> int:
    protocol_path = OUT / "P1_T4_PHYSICAL_RANGE_REPAIR_PROTOCOL_V2.json"
    inventory_path = OUT / "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl"
    if protocol_path.exists() or inventory_path.exists():
        raise SystemExit("P1_T4_RANGE_REPAIR_V2_OUTPUT_NOT_FRESH")
    report = json.loads((PREFLIGHT / "P1_T4_PHYSICS_PREFLIGHT_REPORT.json").read_text())
    validation = json.loads((PREFLIGHT / "P1_T4_PHYSICS_PREFLIGHT_INDEPENDENT_VALIDATION.json").read_text())
    observed = rows(PREFLIGHT / "P1_T4_PHYSICS_PREFLIGHT_ROWS.jsonl")
    invalid = [r for r in observed if not r["physical_valid"]]
    if (
        report["status"] != "P1_T4_PHYSICAL_RANGE_REPAIR_REQUIRED"
        or report["physically_valid"] != 16
        or validation["status"] != "PASS"
        or {(r["perturbation_type"], r["severity"]) for r in invalid} != {("object_translation", "severe")}
        or any(not r["bowl_ramekin_support_contact"] or r["bowl_non_support_collision"] for r in invalid)
        or not all(r["restore_once_exact"] and r["restore_twice_exact"] for r in observed)
        or report["candidate_outcome_fields_read"] != 0
    ):
        raise SystemExit("P1_T4_RANGE_REPAIR_V2_AUTHORITY_MISMATCH")

    source = rows(OUT / "P1_T4_REPAIRED_PARENT_INVENTORY.jsonl")
    magnitudes = {"mild": 0.005, "medium": 0.0075, "severe": 0.010}
    repaired = []
    for row in source:
        updated = dict(row)
        if row["perturbation_type"] == "object_translation":
            old = float(row["magnitude_m"])
            new = magnitudes[row["severity"]]
            updated["magnitude_m"] = new
            updated["translation_xyz_m"] = [round(float(x) * new / old, 9) for x in row["translation_xyz_m"]]
            updated["conservative_post_translation_margin_lower_bound_m"] = (
                float(row["precheck_minimum_workspace_margin_m"]) - new
            )
            updated["range_repair_v2"] = "object-only 0.5/0.75/1.0 cm from settled-pose error only"
        else:
            updated["range_repair_v2"] = "unchanged"
        updated["candidate_outcome_fields_read_for_repair_v2"] = 0
        repaired.append(updated)
    inventory_path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in repaired))
    protocol = {
        "schema_version": "c3g_p1_t4_physical_range_repair_v2",
        "status": "P1_T4_PHYSICAL_RANGE_REPAIR_V2_FROZEN_NOT_RUN",
        "trigger": {
            "valid": 16,
            "invalid": 2,
            "invalid_cells": ["object_translation severe -", "object_translation severe +"],
            "failure_mechanism": "settled translation error exceeded frozen 5 mm tolerance; support and restore remained valid",
        },
        "repair": {
            "object_translation_m": magnitudes,
            "source_support_translation_m": {"mild": 0.01, "medium": 0.02, "severe": 0.03},
            "goal_support_translation_m": {"mild": 0.01, "medium": 0.02, "severe": 0.03},
            "parents_directions_factorial_unchanged": True,
        },
        "candidate_outcome_fields_read": 0,
        "base_outcome_fields_read": 0,
        "automatic_retry": False,
        "next_route": "one fresh v2 physics preflight; formal K8 pilot only on 18/18 pass",
        "source_sha256": {
            "v1_repair_protocol": sha256_file(OUT / "P1_T4_PHYSICAL_RANGE_REPAIR_PROTOCOL.json"),
            "v1_repair_inventory": sha256_file(OUT / "P1_T4_REPAIRED_PARENT_INVENTORY.jsonl"),
            "v1_preflight_report": sha256_file(PREFLIGHT / "P1_T4_PHYSICS_PREFLIGHT_REPORT.json"),
            "v1_preflight_rows": sha256_file(PREFLIGHT / "P1_T4_PHYSICS_PREFLIGHT_ROWS.jsonl"),
            "v1_preflight_validation": sha256_file(PREFLIGHT / "P1_T4_PHYSICS_PREFLIGHT_INDEPENDENT_VALIDATION.json"),
        },
        "repaired_inventory_sha256": sha256_file(inventory_path),
    }
    protocol["protocol_sha256"] = sha256_json(protocol)
    protocol_path.write_text(json.dumps(protocol, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": protocol["status"], "object_translation_m": magnitudes}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
