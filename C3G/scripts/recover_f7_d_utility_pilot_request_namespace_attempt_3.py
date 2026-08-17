#!/usr/bin/env python3
"""Freeze the one-field request-namespace recovery after attempt-2 HTTP 422."""
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f7_d_counterfactual_utility_graph_pilot_v1"
FAILED = OUT / "recovery_attempt_2"
TARGET = OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_3_PROTOCOL.json"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def jhash(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def fhash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def main():
    if TARGET.exists() or (OUT / "recovery_attempt_3").exists():
        raise RuntimeError("attempt-3 protocol path not fresh")
    protocol2 = load(OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_2_PROTOCOL.json")
    selection2 = load(OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_2_SELECTION.json")
    failure2 = load(FAILED / "F7_D_PILOT_RECOVERY_ATTEMPT_2_FAILURE_LOCK.json")
    metadata_path = next(FAILED.rglob("handoff_snapshot_metadata.json"))
    snapshot_path = metadata_path.with_name("handoff_snapshot.npz")
    metadata = load(metadata_path)
    error_body = canonical({"error": "duplicate request_id used with a different payload"})
    if hashlib.sha256(error_body).hexdigest() != "e9fc740adce3ba603a065457a57ffc6966dad5352a4a2648264b99dcc195510f":
        raise RuntimeError("HTTP response-body interpretation drift")
    if failure2["completed_rows"] != 0 or metadata["intervention_steps_executed"] != 10:
        raise RuntimeError("attempt-2 prefix inventory drift")
    record = {
        "schema_version": "c3g_f7_d_utility_pilot_recovery_attempt_3_v1",
        "status": "F7_D_UTILITY_PILOT_RECOVERY_ATTEMPT_3_PREREGISTERED_NOT_RUN",
        "supersedes_attempt_2_protocol_sha256": fhash(OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_2_PROTOCOL.json"),
        "supersedes_attempt_2_validation_sha256": fhash(OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_2_INDEPENDENT_VALIDATION.json"),
        "failure_scene": {
            "failure_lock_sha256": fhash(FAILED / "F7_D_PILOT_RECOVERY_ATTEMPT_2_FAILURE_LOCK.json"),
            "snapshot_sha256": fhash(snapshot_path),
            "snapshot_metadata_sha256": fhash(metadata_path),
            "snapshot_closure_sha256": metadata["snapshot_closure_sha256"],
            "snapshot_field_count": metadata["snapshot_field_count"],
            "environment_timestep": metadata["environment_timestep"],
            "intervention_steps": metadata["intervention_steps_executed"],
            "completed_formal_rows": 0,
            "simulator_resets": 1,
            "env_steps": 10,
            "provider_request_attempts": 1,
            "provider_successes": 0,
            "http_status": 422,
            "response_body_sha256": "e9fc740adce3ba603a065457a57ffc6966dad5352a4a2648264b99dcc195510f",
            "response_body_interpretation": "duplicate request_id used with a different payload",
            "scientific_outcome_assigned": False,
        },
        "root_cause": {
            "field": "provider request_id",
            "old_scope": "commit/family/parent/candidate/repeat/decision",
            "missing_dimension": "handoff_fraction",
            "fix": "append immutable attempt-3/fraction token to every residual and continuation request prefix",
            "policy_service_or_generator_change": False,
        },
        "execution": {
            "namespace": "recovery_attempt_3",
            "request_namespace_template": "f7d-recovery-attempt-3-fraction-{fraction_percent:03d}",
            "formal": 180,
            "new": 180,
            "reuse": 0,
            "expected_formal_resets": 180,
            "expected_handoff_snapshots": 180,
            "diagnostic_partial_prefix_excluded_from_formal": True,
            "failed_coordinate_formal_reconstruction": 1,
            "automatic_retry": False,
        },
        "unchanged": {
            "parents": protocol2["unchanged"]["parents"],
            "selection_sha256": selection2["selection_sha256"],
            "pairs": selection2["pairs"],
            "fractions": [0.1, 0.25, 0.5, 0.75, 1.0],
            "repeats": 3,
            "numeric_thresholds": "unchanged from F7_D_PILOT_PROTOCOL.json",
            "route_precedence": load(OUT / "F7_D_PILOT_PROTOCOL.json")["route_precedence"],
            "generator_mutations": 0,
            "calibration": 0,
            "locked": 0,
            "formal_critic": 0,
            "formal_selector": 0,
            "visual_model": 0,
        },
    }
    record["protocol_sha256"] = jhash(record)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": record["status"], "formal": 180, "diagnostic_prefix": {"resets": 1, "steps": 10, "provider_attempts": 1}}, sort_keys=True))


if __name__ == "__main__":
    main()
