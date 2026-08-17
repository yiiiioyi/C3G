#!/usr/bin/env python3
"""Independently validate recovery attempt-3 execution T0."""
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f7_d_counterfactual_utility_graph_pilot_v1"
TARGET = OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_3_EXECUTION_T0_INDEPENDENT_VALIDATION.json"


def canon(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def jh(value):
    return hashlib.sha256(canon(value)).hexdigest()


def fh(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def main():
    if TARGET.exists():
        raise RuntimeError("attempt-3 T0 validation exists")
    t0 = load(OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_3_EXECUTION_T0.json")
    protocol_validation = load(OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_3_INDEPENDENT_VALIDATION.json")
    paths = {
        "shared_runner": ROOT / "c3g/experiments/f6_r2_execution.py",
        "recovery_runner": ROOT / "c3g/experiments/f7_d_utility_pilot_recovery_execution.py",
        "wrapper": ROOT / "scripts/run_f7_d_utility_pilot_recovery_attempt_3.py",
        "protocol": OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_3_PROTOCOL.json",
        "protocol_validation": OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_3_INDEPENDENT_VALIDATION.json",
        "selection": OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_2_SELECTION.json",
        "mapping": OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_2_MAPPING.jsonl",
    }
    checks = {
        "self_hash": jh({k: v for k, v in t0.items() if k != "t0_sha256"}) == t0["t0_sha256"],
        "sources": all(fh(path) == t0["source_hashes"][name] for name, path in paths.items()),
        "protocol_validation": protocol_validation["status"] == "PASS" and protocol_validation["checks_passed"] == protocol_validation["checks_total"] == 13,
        "canonical_python": t0["canonical_python"] == "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python",
        "service": t0["service_health"].get("status") == "healthy" and t0["service_identity_sha256"] == "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64",
        "prior_diagnostics_exact": t0["prior_diagnostic_counters"] == {"simulator_resets": 2, "env_steps": 10, "provider_request_attempts": 1, "provider_successes": 0, "completed_formal_branches": 0, "handoff_snapshots": 1},
        "zero_attempt_3_counters": all(value == 0 for value in t0["attempt_3_execution_counters"].values()),
        "no_attempt_3_execution": not (OUT / "recovery_attempt_3").exists(),
    }
    validation = {
        "schema_version": "c3g_f7_d_recovery_attempt_3_execution_t0_validation_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "checks": checks,
    }
    validation["validation_sha256"] = jh(validation)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(validation, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, TARGET)
    if not all(checks.values()):
        raise RuntimeError([name for name, passed in checks.items() if not passed])
    print(json.dumps({"status": "PASS", "checks": f"{len(checks)}/{len(checks)}", "execution": "NOT_RUN"}, sort_keys=True))


if __name__ == "__main__":
    main()
