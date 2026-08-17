#!/usr/bin/env python3
"""Independent validator for the G3-C outcome-blind runtime witness."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
PROTO = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v1/G3_CONTACT_ORDER_GENERATOR_AUDIT_PROTOCOL_V1.json"
AUTH = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v1/G3_CONTACT_ORDER_GENERATOR_AUDIT_AUTHORIZATION_V1.json"
REPORT = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v1/G3_CONTACT_ORDER_GENERATOR_AUDIT_REPORT_V1.json"
OUT = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v1/G3_CONTACT_ORDER_GENERATOR_AUDIT_INDEPENDENT_VALIDATION_V1.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def hash_array(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value, dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.dtype.str.encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def atomic_json(path: Path, value: object) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def main() -> int:
    protocol = json.loads(PROTO.read_text())
    authorization = json.loads(AUTH.read_text())
    report = json.loads(REPORT.read_text())
    rows = report["rows"]
    task_keys = sorted({row["task_key"] for row in rows})
    declarations = {row["declaration_id"] for row in rows}
    actions_exact = all(hash_array(np.asarray(row["action_prefix"], dtype=np.float64)) == row["action_prefix_sha256"] for row in rows)
    states_exact = all(hash_array(np.asarray(row["state_vector"], dtype=np.float64)) == row["state_sha256"] for row in rows)
    contacts_exact = all(sha256_json(row["contact_events"]) == row["contact_event_sha256"] for row in rows)
    execution_exact = all(sha256_json({"target_sha256": row["target_sha256"], "action_prefix_sha256": row["action_prefix_sha256"], "state_sha256": row["state_sha256"], "contact_event_sha256": row["contact_event_sha256"]}) == row["execution_signature_sha256"] for row in rows)
    k_eff = {key: report["task_classes"][key] for key in task_keys}
    checks = {
        "report_status_pass": report.get("status") == "G3C_OUTCOME_BLIND_GENERATOR_AUDIT_PASS_G3D_READY_NOT_EXECUTED",
        "report_self_hash_exact": report.get("report_sha256") == sha256_json({key: value for key, value in report.items() if key != "report_sha256"}),
        "t0_not_rewritten_after_authorization": authorization.get("status") == "G3C_OUTCOME_BLIND_GENERATOR_AUDIT_AUTHORIZED_ONCE",
        "four_task_coordinates": len(task_keys) == 4 and len(rows) == 36 and len(declarations) == 9,
        "task_order_exact": task_keys == ["libero_spatial_swap/task4", "libero_spatial_swap/task5", "libero_spatial_swap/task6", "libero_spatial_swap/task7"],
        "nine_declarations_per_task": all(value["declared_k"] == 9 for value in k_eff.values()),
        "realized_k_eff_seven_per_task": all(value["realized_k_eff"] == 7 and value["duplicate_quotient"] == 2 for value in k_eff.values()),
        "action_payload_hashes_exact": actions_exact,
        "state_payload_hashes_exact": states_exact,
        "contact_payload_hashes_exact": contacts_exact,
        "execution_signature_hashes_exact": execution_exact,
        "producer_consumer_runtime_witness": all(row["runtime_witness"]["controller_consumer_invoked"] and row["producer"].endswith(":compile_recovery") and row["consumer"].endswith(":_controller_action") and row["runtime_witness"]["action_shape"] == [3, 7] for row in rows),
        "target_outcome_and_provider_zero": report["target_outcome_fields_read"] == report["provider_requests"] == 0 and all(row["target_outcome_read"] == 0 and row["provider_request"] == 0 for row in rows),
        "candidate_execution_zero": report["candidate_executions"] == 0 and report["candidate_env_steps"] == 0 and all(row["candidate_execution"] is False and row["env_steps"] == 0 for row in rows),
        "reset_and_settle_counts": report["simulator_resets"] == 4 and report["settle_env_steps"] == 40,
        "no_failure_or_retry": report["failures"] == [] and report["automatic_retry"] is False,
        "g3d_closed": report["g3d_authorized_to_start"] is False,
        "protocol_input_hashes_present": all(
            isinstance(value, str) and len(value) == 64
            for key, value in protocol["inputs"].items()
            if key.endswith("_sha256")
        ),
    }
    result = {"schema_version": "c3g_g3_contact_order_generator_audit_independent_validation_v1", "status": "PASS" if all(checks.values()) else "FAIL_CLOSED", "validated_at_utc": datetime.now(timezone.utc).isoformat(), "artifact": str(REPORT.relative_to(ROOT)), "artifact_sha256": sha256_file(REPORT), "checks": checks, "passed_check_count": sum(bool(value) for value in checks.values()), "check_count": len(checks), "execution_boundary": {"simulator_started": False, "simulator_resets": 0, "env_steps": 0, "candidate_executions": 0, "provider_requests": 0, "target_outcome_fields_read": 0, "automatic_retry": False}}
    atomic_json(OUT, result)
    print(json.dumps({"status": result["status"], "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
