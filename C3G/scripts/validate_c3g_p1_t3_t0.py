#!/usr/bin/env python3
"""Independent validation of the P1-T3 T0 evidence lock."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_sha(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    out = args.output_dir.resolve()
    lock = json.loads((out / "P1_T3_T0_EVIDENCE_LOCK.json").read_text())
    checks: list[dict] = []

    def check(name: str, value: bool, evidence: object) -> None:
        checks.append({"check": name, "passed": bool(value), "evidence": evidence})

    stored_hash = lock["evidence_lock_sha256"]
    body = {k: v for k, v in lock.items() if k != "evidence_lock_sha256"}
    check("self_hash", canonical_sha(body) == stored_hash, stored_hash)
    check("builder_checks", lock["status"] == "P1_T3_T0_EVIDENCE_LOCK_PASS" and
          lock["passed"] == lock["total"] == 13 and all(lock["checks"].values()), lock["checks"])
    check("source_hashes", all(
        (out / name).is_file() and sha256(out / name) == digest
        for name, digest in lock["source_sha256"].items()
    ), lock["source_sha256"])
    fingerprints = lock["planned_parent_snapshot_fingerprints"]
    check("planned_parent_fingerprints", len(fingerprints) == 18 and
          len(set(fingerprints.values())) == 18 and all(len(x) == 64 for x in fingerprints.values()), len(fingerprints))
    contract = lock["execution_contract"]
    check("formal_workload", contract["K"] == 8 and contract["fraction"] == 0.5 and
          contract["repeats"] == 3 and contract["branches"] == 432 and contract["candidate1_branches"] == 54, contract)
    check("safety_boundaries", contract["c3g_device"] == "cpu" and contract["same_parent_exact_restore"] and
          not contract["automatic_retry"] and all(v == 0 for v in lock["counters"].values()), lock["counters"])
    check("execution_absent", not (out / contract["execution_output_dir"]).exists(), contract["execution_output_dir"])
    check("calibration_locked_absent", not (out / "calibration").exists() and not (out / "locked").exists(), "absent")
    check("route", lock["route"] == "P1_T4_IMPLEMENTATION_PREFLIGHT_AUTHORIZED", lock["route"])

    passed = sum(c["passed"] for c in checks)
    report = {
        "schema_version": "c3g_p1_t3_t0_independent_validation_v1",
        "status": "P1_T3_T0_INDEPENDENT_VALIDATION_PASS" if passed == len(checks) else "P1_T3_T0_INDEPENDENT_VALIDATION_FAIL",
        "checks_passed": passed,
        "checks_total": len(checks),
        "checks": checks,
        "simulator_runs": 0,
        "next_route": "P1_T4_IMPLEMENTATION_PREFLIGHT_AUTHORIZED" if passed == len(checks) else "STOP_REPAIR_T0",
    }
    (out / "P1_T3_T0_INDEPENDENT_VALIDATION.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": report["status"], "checks": f"{passed}/{len(checks)}"}))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
