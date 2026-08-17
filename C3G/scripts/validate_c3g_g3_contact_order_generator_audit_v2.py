#!/usr/bin/env python3
"""Independent validator for the repaired G3-C V2 audit."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
PROTO = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v2/G3_CONTACT_ORDER_GENERATOR_AUDIT_PROTOCOL_V2.json"
REPORT = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v2/G3_CONTACT_ORDER_GENERATOR_AUDIT_REPORT_V2.json"
OUT = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v2/G3_CONTACT_ORDER_GENERATOR_AUDIT_INDEPENDENT_VALIDATION_V2.json"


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
    report = json.loads(REPORT.read_text())
    rows = report["rows"]
    task_keys = ["libero_spatial_swap/task4", "libero_spatial_swap/task5", "libero_spatial_swap/task6", "libero_spatial_swap/task7"]
    by_task = {key: [row for row in rows if row["task_key"] == key] for key in task_keys}
    checks = {
        "report_status_pass": report.get("status") == "G3C_V2_OUTCOME_BLIND_GENERATOR_AUDIT_PASS_G3D_READY_NOT_EXECUTED",
        "report_self_hash_exact": report.get("report_sha256") == sha256_json({key: value for key, value in report.items() if key != "report_sha256"}),
        "v1_failure_preserved": (ROOT / report["repair"]["v1_failure_preserved"]).is_file(),
        "goal_subject_exact": all(row["target_object"] == "akita_black_bowl_1" for row in rows),
        "four_by_nine_coordinates": len(rows) == 36 and all(len(value) == 9 for value in by_task.values()),
        "all_action_hashes_exact": all(hash_array(np.asarray(row["action_prefix"], dtype=np.float64)) == row["action_prefix_sha256"] for row in rows),
        "all_state_hashes_exact": all(hash_array(np.asarray(row["state_vector"], dtype=np.float64)) == row["state_sha256"] for row in rows),
        "all_contact_hashes_exact": all(sha256_json(row["contact_events"]) == row["contact_event_sha256"] for row in rows),
        "producer_consumer_runtime_witness": all(row["runtime_witness"]["controller_consumer_invoked"] and row["runtime_witness"]["action_shape"] == [3, 7] and row["producer"].endswith(":compile_recovery") and row["consumer"].endswith(":_controller_action") for row in rows),
        "k_eff_quotient_exact": all(report["task_classes"][key]["declared_k"] == 9 and report["task_classes"][key]["realized_k_eff"] == 7 and report["task_classes"][key]["duplicate_quotient"] == 2 for key in task_keys),
        "zero_candidate_provider_outcome": report["candidate_executions"] == report["candidate_env_steps"] == report["provider_requests"] == report["target_outcome_fields_read"] == 0,
        "reset_settle_exact": report["simulator_resets"] == 4 and report["settle_env_steps"] == 40,
        "no_failure_no_retry": report["failures"] == [] and report["automatic_retry"] is False,
        "g3d_still_closed": report["g3d_authorized_to_start"] is False,
        "protocol_selector_frozen": protocol["target_selector"]["method"] == "official_bddl_goal_subject",
    }
    result = {"schema_version": "c3g_g3_contact_order_generator_audit_independent_validation_v2", "status": "PASS" if all(checks.values()) else "FAIL_CLOSED", "validated_at_utc": datetime.now(timezone.utc).isoformat(), "artifact": str(REPORT.relative_to(ROOT)), "artifact_sha256": sha256_file(REPORT), "checks": checks, "passed_check_count": sum(bool(value) for value in checks.values()), "check_count": len(checks), "execution_boundary": {"simulator_started": False, "simulator_resets": 0, "env_steps": 0, "candidate_executions": 0, "provider_requests": 0, "target_outcome_fields_read": 0, "automatic_retry": False}}
    atomic_json(OUT, result)
    print(json.dumps({"status": result["status"], "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
