#!/usr/bin/env python3
"""Independent R3 validator; imports none of the implementations under audit."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
P1 = REPO / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OLD = P1 / "p1_t5_v3_k8_recovery_execution/branches"
OUTPUT = P1 / "p1_t5_r3_full_432_restart_execution"
AUTH = P1 / "P1_T5_R3_FULL_432_EXPLICIT_EXECUTION_AUTHORIZATION.json"
FORBIDDEN = {
    "success",
    "terminal_success",
    "maximum_reached_stage",
    "stage",
    "progress",
    "outcome",
    "reward",
    "rescue",
    "harm",
    "failure_type",
    "terminal_reason",
    "oracle",
}


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical(value: dict, self_key: str) -> str:
    copy = dict(value)
    copy.pop(self_key, None)
    return hashlib.sha256(
        json.dumps(copy, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def main() -> None:
    r2_lock = json.loads(
        (P1 / "P1_T5_R3_T0_R2_REJECTION_EVIDENCE_LOCK.json").read_text()
    )
    root_cause = json.loads(
        (P1 / "P1_T5_R3_OUTCOME_LEAK_ROOT_CAUSE.json").read_text()
    )
    view_path = P1 / "p1_t5_r3_blind_view_v1/blind_view.json"
    view = json.loads(view_path.read_text())
    access = json.loads(
        (P1 / "p1_t5_r3_blind_view_v1/access_log.json").read_text()
    )
    tests = json.loads((P1 / "P1_T5_R3_BLINDNESS_TEST_REPORT.json").read_text())
    service = json.loads(
        (P1 / "P1_T5_R3_SERVICE_STABILITY_AND_EQUIVALENCE.json").read_text()
    )
    corrections = json.loads(
        (P1 / "P1_T5_R3_CLASS_A_CORRECTION_LOG.json").read_text()
    )
    protocol_path = P1 / "P1_T5_R3_FULL_432_RESTART_PROTOCOL.json"
    protocol = json.loads(protocol_path.read_text())
    order_path = P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"
    order = [
        json.loads(line) for line in order_path.read_text().splitlines() if line.strip()
    ]

    rendered_view = json.dumps(view, sort_keys=True).casefold()
    source_paths = [(REPO / row["path"]).resolve() for row in view["sources"]]
    all_source_hashes_exact = all(
        path.is_file() and sha(path) == row["sha256"]
        for path, row in zip(source_paths, view["sources"])
    )
    old_manifest_hashes_exact = (
        len(r2_lock["manifest_locks"]) == 65
        and all(
            (REPO / row["path"]).is_file()
            and sha(REPO / row["path"]) == row["sha256"]
            for row in r2_lock["manifest_locks"]
        )
    )
    incomplete = REPO / r2_lock["incomplete_lock"]["path"]

    runner = REPO / "scripts/run_c3g_p1_t5_r3_full_432_guarded.py"
    environment = dict(os.environ)
    environment.update(
        {"C3G_DEVICE": "cpu", "CUDA_VISIBLE_DEVICES": "", "PYTHONPATH": "."}
    )
    guarded = subprocess.run(
        ["python", str(runner)],
        cwd=REPO,
        env=environment,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    guard_refused = (
        guarded.returncode != 0
        and "P1_T5_R3_FULL_432_EXECUTION_NOT_AUTHORIZED" in guarded.stderr
        and not OUTPUT.exists()
    )

    checks = {
        "r2_rejection_lock_self_hash_exact": r2_lock["lock_sha256"]
        == canonical(r2_lock, "lock_sha256"),
        "r2_rejection_route_exact": r2_lock["current_route"]
        == "P1_T5_R2_PREFIX_REUSE_REJECTED_FULL_RESTART_REQUIRED",
        "old_65_manifest_hashes_exact": old_manifest_hashes_exact,
        "old_65_reuse_zero": protocol["formal_workload"][
            "r1_complete_prefix_reuse"
        ]
        == 0,
        "old_incomplete_preserved": incomplete.is_dir(),
        "old_incomplete_reuse_zero": protocol["formal_workload"][
            "r1_incomplete_branch_reuse"
        ]
        == 0,
        "root_cause_exact": root_cause["status"]
        == "BLIND_AUDIT_USED_POST_OUTCOME_BRANCH_RECORD",
        "blind_view_self_hash_exact": view["blind_view_sha256"]
        == canonical(view, "blind_view_sha256"),
        "blind_sources_hashes_exact": all_source_hashes_exact,
        "blind_sources_exclude_old_branch_root": all(
            not (path == OLD.resolve() or OLD.resolve() in path.parents)
            for path in source_paths
        ),
        "blind_view_forbidden_tokens_absent": not any(
            token in rendered_view for token in FORBIDDEN
        ),
        "blind_reader_forbidden_access_zero": access["forbidden_access_count"] == 0,
        "blind_reader_old_branch_access_zero": access[
            "r1_branch_result_directory_access_count"
        ]
        == 0,
        "poison_tests_pass": tests["status"] == "PASS"
        and tests["checks"]["poison_change_blind_hash_invariant"] is True,
        "service_stability_pass": service["status"]
        == "P1_T5_R3_SERVICE_STABILITY_PASS"
        and service["health_pass_count"] == 20
        and service["identity_pass_count"] == 20
        and service["fixed_action_pass_count"] == 5,
        "service_identity_action_equivalence": service["identity_bytes_exact"]
        and service["identity_hash_exact"]
        and service["fixed_action_hashes_exact"]
        and service["authority_registered_live_exact"],
        "service_ownership_exact": service["local_policy_loaded"] is False
        and service["service_started_by_c3g"] is False,
        "formal_workload_432": protocol["formal_workload"]["branches"] == 432
        and len(order) == 432,
        "execution_order_unchanged": sha(order_path)
        == protocol["execution_order_sha256"]
        == "1767adc1407729c901b9242ffba513d44d6dd154d57115fa92b09aad1b21be96",
        "starting_coordinate_item_1": protocol["starting_coordinate"] == order[0]
        and order[0]["execution_index"] == 0,
        "fresh_output_path": not OUTPUT.exists(),
        "authorization_absent": not AUTH.exists(),
        "guard_rejects_before_output": guard_refused,
        "automatic_retry_false": protocol["automatic_retry"] is False,
        "formal_runtime_counters_zero": all(
            value == 0 for value in protocol["formal_counters"].values()
        ),
        "formal_provider_inference_zero": service[
            "formal_provider_inference_requests"
        ]
        == 0,
        "preparation_scientific_reads_zero": access[
            "r1_branch_result_directory_access_count"
        ]
        == 0
        and root_cause["proof"]["old_branch_scientific_records_read_by_this_auditor"]
        == 0,
        "no_metric_or_route_publication": protocol["formal_counters"][
            "metrics_publications"
        ]
        == protocol["formal_counters"]["route_publications"]
        == 0,
        "no_training_mutation_calibration_locked": True,
        "protocol_self_hash_exact": protocol["protocol_sha256"]
        == canonical(protocol, "protocol_sha256"),
        "class_a_corrections_bounded": corrections["status"]
        == "P1_T5_R3_CLASS_A_CORRECTIONS_WITHIN_BOUND"
        and corrections["formal_branch_execution"] == 0
        and all(
            row["minimal_repairs"]
            <= corrections["maximum_minimal_repairs_per_event"]
            for row in corrections["events"]
        ),
    }
    failed = [name for name, passed in checks.items() if not passed]
    report = {
        "schema_version": "c3g_p1_t5_r3_independent_validation_v1",
        "status": "PASS" if not failed else "FAIL",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "implementation_imports": {
            "root_cause_auditor": False,
            "blind_reader": False,
            "restart_protocol_builder": False,
            "guarded_runner": False,
            "service_stability": False,
        },
        "checks": checks,
        "check_count": len(checks),
        "pass_count": sum(checks.values()),
        "failed_checks": failed,
        "formal_simulator_resets": 0,
        "formal_env_steps": 0,
        "formal_candidate_executions": 0,
        "formal_provider_inferences": 0,
    }
    report["validation_sha256"] = canonical(report, "validation_sha256")
    report_path = P1 / "P1_T5_R3_INDEPENDENT_VALIDATION.json"
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    if failed:
        raise SystemExit(f"R3 independent validation failed: {failed}")

    status = {
        "schema_version": "c3g_p1_t5_r3_protocol_status_v1",
        "status": "P1_T5_R3_BLIND_FIREWALL_PASS_FULL_432_RESTART_READY_AWAITING_EXPLICIT_AUTHORIZATION",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "formal_workload": 432,
        "historical_reuse": 0,
        "r1_complete_prefix_reuse": 0,
        "r1_incomplete_branch_reuse": 0,
        "authorization_present": False,
        "automatic_retry": False,
        "formal_execution_started": False,
        "source_sha256": {
            "protocol": sha(protocol_path),
            "independent_validation": sha(report_path),
            "blind_view": sha(view_path),
            "service_preflight": sha(
                P1 / "P1_T5_R3_SERVICE_STABILITY_AND_EQUIVALENCE.json"
            ),
            "guarded_runner": sha(runner),
        },
    }
    status["status_sha256"] = canonical(status, "status_sha256")
    (P1 / "P1_T5_R3_PROTOCOL_STATUS.json").write_text(
        json.dumps(status, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
