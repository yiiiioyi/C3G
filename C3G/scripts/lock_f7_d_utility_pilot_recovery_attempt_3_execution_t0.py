#!/usr/bin/env python3
"""Lock recovery attempt-3 code/environment before any new reset."""
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "outputs/f7_d_counterfactual_utility_graph_pilot_v1"
TARGET = OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_3_EXECUTION_T0.json"

from c3g.experiments.f6_r2_execution import _preflight


def canon(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def jh(value):
    return hashlib.sha256(canon(value)).hexdigest()


def fh(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    if TARGET.exists() or (OUT / "recovery_attempt_3").exists():
        raise RuntimeError("attempt-3 execution T0 not fresh")
    preflight = _preflight(ROOT, "c1_oc")
    sources = {
        "shared_runner": ROOT / "c3g/experiments/f6_r2_execution.py",
        "recovery_runner": ROOT / "c3g/experiments/f7_d_utility_pilot_recovery_execution.py",
        "wrapper": ROOT / "scripts/run_f7_d_utility_pilot_recovery_attempt_3.py",
        "protocol": OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_3_PROTOCOL.json",
        "protocol_validation": OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_3_INDEPENDENT_VALIDATION.json",
        "selection": OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_2_SELECTION.json",
        "mapping": OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_2_MAPPING.jsonl",
    }
    record = {
        "schema_version": "c3g_f7_d_recovery_attempt_3_execution_t0_v1",
        "status": "F7_D_PILOT_RECOVERY_ATTEMPT_3_EXECUTION_T0_PASS_NOT_RUN",
        "canonical_python": sys.executable,
        "service_health": preflight["health"],
        "service_identity_sha256": preflight["identity_sha"],
        "source_hashes": {name: fh(path) for name, path in sources.items()},
        "prior_diagnostic_counters": {
            "simulator_resets": 2,
            "env_steps": 10,
            "provider_request_attempts": 1,
            "provider_successes": 0,
            "completed_formal_branches": 0,
            "handoff_snapshots": 1,
        },
        "attempt_3_execution_counters": {
            "simulator_reset": 0,
            "env_step": 0,
            "provider_request": 0,
            "branches": 0,
            "automatic_retry": 0,
        },
    }
    record["t0_sha256"] = jh(record)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": record["status"], "service": record["service_identity_sha256"], "attempt_3_counters": record["attempt_3_execution_counters"]}, sort_keys=True))


if __name__ == "__main__":
    main()
