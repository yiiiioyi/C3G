#!/usr/bin/env python3
"""Independent validator for the P1-T4 physical preflight."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--attempt", type=int, choices=(1, 2, 3, 4), default=1)
    args = parser.parse_args()
    out = args.output_dir.resolve()
    preflight_names = {
        1: "p1_t4_physics_preflight",
        2: "p1_t4_physics_preflight_attempt_2",
        3: "p1_t4_physics_preflight_repair_v1",
        4: "p1_t4_physics_preflight_repair_v2",
    }
    preflight = out / preflight_names[args.attempt]
    inventory_name = {
        1: "P1_T0_PARENT_INVENTORY.jsonl",
        2: "P1_T0_PARENT_INVENTORY.jsonl",
        3: "P1_T4_REPAIRED_PARENT_INVENTORY.jsonl",
        4: "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl",
    }[args.attempt]
    report = json.loads((preflight / "P1_T4_PHYSICS_PREFLIGHT_REPORT.json").read_text())
    rows = [
        json.loads(line)
        for line in (preflight / "P1_T4_PHYSICS_PREFLIGHT_ROWS.jsonl").read_text().splitlines()
        if line.strip()
    ]
    checks = {}
    body = {k: v for k, v in report.items() if k != "report_sha256"}
    checks["report_self_hash"] = sha256_json(body) == report["report_sha256"]
    checks["rows_hash"] = sha256_file(preflight / "P1_T4_PHYSICS_PREFLIGHT_ROWS.jsonl") == report["rows_sha256"]
    checks["source_hashes"] = all({
        "protocol": sha256_file(out / "P1_T0_PERTURBATION_FEASIBILITY_PROTOCOL.json"),
        "inventory": sha256_file(out / inventory_name),
        "t0": sha256_file(out / "P1_T3_T0_EVIDENCE_LOCK.json"),
        "t0_validation": sha256_file(out / "P1_T3_T0_INDEPENDENT_VALIDATION.json"),
        "implementation": sha256_file(ROOT / "c3g/experiments/c3g_p1_perturbation.py"),
        "runner": sha256_file(ROOT / "scripts/run_c3g_p1_t4_physics_preflight.py"),
    }[name] == digest for name, digest in report["source_sha256"].items())
    checks["factorial_rows"] = len(rows) == 18 and len({
        (r["perturbation_type"], r["severity"], r["direction_sign"]) for r in rows
    }) == 18
    checks["restore_exact"] = all(r["restore_once_exact"] and r["restore_twice_exact"] for r in rows)
    checks["identity_exact"] = len({r["task_definition_identity_sha256"] for r in rows}) == 1 and len({
        r["service_identity_sha256"] for r in rows
    }) == 1
    checks["zero_policy_candidate_access"] = all(
        r["provider_requests"] == 0 and r["candidate_outcome_fields_read"] == 0 and not r["automatic_retry"]
        for r in rows
    )
    checks["report_counts"] = (
        report["physically_valid"] == sum(r["physical_valid"] for r in rows)
        and report["physically_invalid"] == sum(not r["physical_valid"] for r in rows)
        and Counter(r["status"] for r in rows)["PHYSICALLY_VALID"] == report["physically_valid"]
    )
    expected_status = "P1_T4_PHYSICS_PREFLIGHT_PASS" if all(r["physical_valid"] for r in rows) else "P1_T4_PHYSICAL_RANGE_REPAIR_REQUIRED"
    checks["fail_closed_route"] = report["status"] == expected_status and (
        report["next_route"] == "P1_T4_FORMAL_PILOT_READY"
        if expected_status.endswith("_PASS") else report["next_route"] == "P1_T4_REPAIR_RANGE_FROM_PHYSICAL_EVIDENCE_ONLY"
    )
    passed = sum(checks.values())
    validation = {
        "schema_version": "c3g_p1_t4_physics_preflight_independent_validation_v1",
        "status": "PASS" if passed == len(checks) else "FAIL",
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "observed_preflight_status": report["status"],
        "simulator_resets": 0,
        "provider_requests": 0,
    }
    (preflight / "P1_T4_PHYSICS_PREFLIGHT_INDEPENDENT_VALIDATION.json").write_text(
        json.dumps(validation, indent=2, sort_keys=True) + "\n"
    )
    print(json.dumps({"status": validation["status"], "checks": f"{passed}/{len(checks)}", "preflight": report["status"]}))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
