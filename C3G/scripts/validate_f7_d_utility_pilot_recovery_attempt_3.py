#!/usr/bin/env python3
"""Independent validation of the attempt-3 request namespace revision."""
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f7_d_counterfactual_utility_graph_pilot_v1"
FAILED = OUT / "recovery_attempt_2"
TARGET = OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_3_INDEPENDENT_VALIDATION.json"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def jhash(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def fhash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def main():
    if TARGET.exists():
        raise RuntimeError("attempt-3 validation exists")
    protocol = load(OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_3_PROTOCOL.json")
    selection = load(OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_2_SELECTION.json")
    failure = load(FAILED / "F7_D_PILOT_RECOVERY_ATTEMPT_2_FAILURE_LOCK.json")
    metadata_path = next(FAILED.rglob("handoff_snapshot_metadata.json"))
    snapshot_path = metadata_path.with_name("handoff_snapshot.npz")
    metadata = load(metadata_path)
    runner_text = (ROOT / "c3g/experiments/f6_r2_execution.py").read_text()
    checks = {
        "self_hash": jhash({k: v for k, v in protocol.items() if k != "protocol_sha256"}) == protocol["protocol_sha256"],
        "attempt_2_failure_locked": protocol["failure_scene"]["failure_lock_sha256"] == fhash(FAILED / "F7_D_PILOT_RECOVERY_ATTEMPT_2_FAILURE_LOCK.json") and failure["completed_rows"] == 0,
        "snapshot_locked": protocol["failure_scene"]["snapshot_sha256"] == fhash(snapshot_path) and protocol["failure_scene"]["snapshot_metadata_sha256"] == fhash(metadata_path),
        "prefix_exact": metadata["snapshot_field_count"] == 203 and metadata["intervention_steps_executed"] == 10 and metadata["environment_timestep"] == 20,
        "http_body_unique": hashlib.sha256(canonical({"error": "duplicate request_id used with a different payload"})).hexdigest() == protocol["failure_scene"]["response_body_sha256"],
        "no_outcome_assigned": protocol["failure_scene"]["scientific_outcome_assigned"] is False,
        "request_namespace_implemented": "request_namespace: str = \"\"" in runner_text and "{request_scope}" in runner_text,
        "science_unchanged": protocol["unchanged"]["selection_sha256"] == selection["selection_sha256"] and protocol["unchanged"]["pairs"] == selection["pairs"],
        "workload_exact": protocol["execution"]["formal"] == protocol["execution"]["new"] == protocol["execution"]["expected_formal_resets"] == protocol["execution"]["expected_handoff_snapshots"] == 180 and protocol["execution"]["reuse"] == 0,
        "diagnostic_excluded": protocol["execution"]["diagnostic_partial_prefix_excluded_from_formal"] is True and protocol["execution"]["failed_coordinate_formal_reconstruction"] == 1,
        "forbidden_zero": all(protocol["unchanged"][key] == 0 for key in ("generator_mutations", "calibration", "locked", "formal_critic", "formal_selector", "visual_model")),
        "no_attempt_3_execution": not (OUT / "recovery_attempt_3").exists(),
        "no_automatic_retry": protocol["execution"]["automatic_retry"] is False,
    }
    validation = {
        "schema_version": "c3g_f7_d_recovery_attempt_3_validation_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "checks": checks,
    }
    validation["validation_sha256"] = jhash(validation)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(validation, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, TARGET)
    if not all(checks.values()):
        raise RuntimeError([name for name, passed in checks.items() if not passed])
    print(json.dumps({"status": "PASS", "checks": f"{len(checks)}/{len(checks)}", "execution": "NOT_RUN"}, sort_keys=True))


if __name__ == "__main__":
    main()
