#!/usr/bin/env python3
"""Independent validation of the P1 physical-only range repair."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> int:
    protocol = json.loads((OUT / "P1_T4_PHYSICAL_RANGE_REPAIR_PROTOCOL.json").read_text())
    repaired = rows(OUT / "P1_T4_REPAIRED_PARENT_INVENTORY.jsonl")
    original = rows(OUT / "P1_T0_PARENT_INVENTORY.jsonl")
    checks = {}
    checks["self_hash"] = sha256_json({k: v for k, v in protocol.items() if k != "protocol_sha256"}) == protocol["protocol_sha256"]
    checks["inventory_hash"] = sha256_file(OUT / "P1_T4_REPAIRED_PARENT_INVENTORY.jsonl") == protocol["repaired_inventory_sha256"]
    checks["same_factorial_coordinates"] = [
        (r["pilot_parent_id"], r["canonical_row"], r["perturbation_type"], r["severity"], r["direction_sign"])
        for r in repaired
    ] == [
        (r["pilot_parent_id"], r["canonical_row"], r["perturbation_type"], r["severity"], r["direction_sign"])
        for r in original
    ]
    by_type = {
        kind: sorted({r["magnitude_m"] for r in repaired if r["perturbation_type"] == kind})
        for kind in ("object_translation", "source_support_translation", "goal_support_translation")
    }
    checks["magnitudes_exact"] = by_type == {
        "object_translation": [0.005, 0.01, 0.015],
        "source_support_translation": [0.01, 0.02, 0.03],
        "goal_support_translation": [0.01, 0.02, 0.03],
    }
    checks["balanced"] = len(repaired) == 18 and Counter(r["geometry_bin"] for r in repaired) == {
        "FAR_GEOMETRY": 6, "MID_GEOMETRY": 6, "NEAR_GEOMETRY": 6
    }
    checks["outcome_firewall"] = all(v == 0 for v in protocol["selection_firewall"].values() if isinstance(v, int)) and all(
        r["candidate_outcome_fields_read_for_repair"] == 0 for r in repaired
    )
    checks["fail_closed_next"] = "formal K8 pilot only if 18/18 physically valid" in protocol["next_route"]
    passed = sum(checks.values())
    report = {
        "schema_version": "c3g_p1_t4_physical_range_repair_independent_validation_v1",
        "status": "PASS" if passed == len(checks) else "FAIL",
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "candidate_outcome_fields_read": 0,
    }
    (OUT / "P1_T4_PHYSICAL_RANGE_REPAIR_INDEPENDENT_VALIDATION.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n"
    )
    print(json.dumps({"status": report["status"], "checks": f"{passed}/{len(checks)}"}))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
