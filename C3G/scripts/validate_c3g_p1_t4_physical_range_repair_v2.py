#!/usr/bin/env python3
"""Independent validation of P1 range repair v2."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> int:
    protocol = json.loads((OUT / "P1_T4_PHYSICAL_RANGE_REPAIR_PROTOCOL_V2.json").read_text())
    original = rows(OUT / "P1_T0_PARENT_INVENTORY.jsonl")
    repaired = rows(OUT / "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl")
    checks = {
        "self_hash": sha256_json({k: v for k, v in protocol.items() if k != "protocol_sha256"}) == protocol["protocol_sha256"],
        "inventory_hash": sha256_file(OUT / "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl") == protocol["repaired_inventory_sha256"],
        "same_coordinates": [
            (r["pilot_parent_id"], r["canonical_row"], r["perturbation_type"], r["severity"], r["direction_sign"])
            for r in repaired
        ] == [
            (r["pilot_parent_id"], r["canonical_row"], r["perturbation_type"], r["severity"], r["direction_sign"])
            for r in original
        ],
        "object_levels": sorted({r["magnitude_m"] for r in repaired if r["perturbation_type"] == "object_translation"}) == [0.005, 0.0075, 0.01],
        "other_levels_unchanged": all(
            sorted({r["magnitude_m"] for r in repaired if r["perturbation_type"] == kind}) == [0.01, 0.02, 0.03]
            for kind in ("source_support_translation", "goal_support_translation")
        ),
        "outcome_blind": protocol["candidate_outcome_fields_read"] == protocol["base_outcome_fields_read"] == 0
        and all(r["candidate_outcome_fields_read_for_repair_v2"] == 0 for r in repaired),
        "fail_closed": "formal K8 pilot only on 18/18 pass" in protocol["next_route"],
    }
    passed = sum(checks.values())
    report = {
        "schema_version": "c3g_p1_t4_physical_range_repair_v2_independent_validation_v1",
        "status": "PASS" if passed == len(checks) else "FAIL",
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
    }
    (OUT / "P1_T4_PHYSICAL_RANGE_REPAIR_V2_INDEPENDENT_VALIDATION.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n"
    )
    print(json.dumps({"status": report["status"], "checks": f"{passed}/{len(checks)}"}))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
