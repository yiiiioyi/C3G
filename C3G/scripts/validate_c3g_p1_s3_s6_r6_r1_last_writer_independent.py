#!/usr/bin/env python3
"""Independent offline validator for the completed R6-R1 lifecycle probe."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
OUT = (
    ROOT
    / "outputs/c3g_p1_task_perturbation_feasibility_v1"
    / "p1_s3_s6_r6_r1_last_writer_audit_recovery_v5"
)
PROBE = OUT / "P1_S3_S6_R6_R1_LIFECYCLE_PROBE.json"
REPORT = OUT / "P1_S3_S6_R6_R1_INDEPENDENT_CAUSAL_VALIDATION.json"
TARGETS = ("ee_ori_mat", "ee_pos", "initial_joint")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def record_hash(record: dict) -> str:
    array = np.asarray(record["values"], dtype=np.dtype(record["dtype"]))
    array = array.reshape(tuple(record["shape"]))
    return hashlib.sha256(np.ascontiguousarray(array).tobytes()).hexdigest()


def main() -> int:
    if REPORT.exists():
        raise SystemExit("INDEPENDENT_VALIDATION_NOT_FRESH")
    probe = json.loads(PROBE.read_text(encoding="utf-8"))
    checkpoints = probe["checkpoints"]
    nodes = {row["node"]: row for row in checkpoints}
    expected_nodes = {f"C{index}" for index in range(13)}
    hash_checks = []
    for row in checkpoints:
        for name in TARGETS:
            hash_checks.append(
                record_hash(row["fields"][name])
                == row["fields"][name]["bytes_sha256"]
            )
        for key in (
            "current_joint_positions",
            "eef_site_position",
            "eef_site_orientation",
        ):
            hash_checks.append(record_hash(row[key]) == row[key]["bytes_sha256"])
        for record in row["controller_reference_and_goal_fields"].values():
            hash_checks.append(record_hash(record) == record["bytes_sha256"])

    recomputed_exact = {}
    for node, row in nodes.items():
        recomputed_exact[node] = {
            name: (
                row["fields"][name]["dtype"]
                == probe["frozen_fields"][name]["dtype"]
                and row["fields"][name]["shape"]
                == probe["frozen_fields"][name]["shape"]
                and row["fields"][name]["bytes_sha256"]
                == probe["frozen_fields"][name]["bytes_sha256"]
            )
            for name in TARGETS
        }
    first_drift = next(
        (
            f"C{index}"
            for index in range(13)
            if not all(recomputed_exact[f"C{index}"].values())
        ),
        None,
    )
    capture_side_effect = any(
        nodes["C10"]["fields"][name]["bytes_sha256"]
        != nodes["C11"]["fields"][name]["bytes_sha256"]
        for name in TARGETS
    )
    controller_ids = {
        int(row["controller_object_identity"]) for row in checkpoints
    }
    controller_update_events = [
        row
        for row in probe["writer_events"]
        if row.get("function", "").endswith(
            (".update", ".update_initial_joints", ".set_goal")
        )
    ]
    direct_writes_exact = all(
        event["after"]["bytes_sha256"]
        == probe["frozen_fields"][event["field"]]["bytes_sha256"]
        for event in probe["writer_events"]
        if event.get("field") in TARGETS
    )
    final_replay_mismatch = not all(recomputed_exact["C9"].values())

    # Independent category decision, without importing the probe classifier.
    if capture_side_effect:
        classification = "F. CLOSURE_CAPTURE_HAS_SIDE_EFFECT"
    elif len(controller_ids) != 1:
        classification = "G. WRONG_CONTROLLER_OBJECT_OR_INSTANCE_MAPPING"
    elif any(event.get("changed_fields") for event in controller_update_events):
        classification = "B. CONTROLLER_REFERENCE_REFRESH_OVERWRITES_CACHE"
    elif direct_writes_exact and final_replay_mismatch:
        classification = "J. UNRESOLVED_CONTROLLER_REPLAY_DRIFT"
    else:
        classification = "J. UNRESOLVED_CONTROLLER_REPLAY_DRIFT"

    checks = {
        "probe_complete_status": probe["status"]
        == "P1_S3_S6_R6_R1_LIFECYCLE_PROBE_COMPLETE",
        "probe_run_once": probe["probe_run_count"] == 1,
        "one_reset_one_restore": probe["simulator_resets"] == 1
        and probe["restore_calls"] == 1,
        "all_c0_c12_present_once": set(nodes) == expected_nodes
        and len(checkpoints) == 13,
        "all_record_hashes_recomputed": all(hash_checks),
        "field_exact_flags_recomputed": all(
            recomputed_exact[node] == nodes[node]["field_exact"] for node in nodes
        ),
        "first_drift_recomputed": first_drift == probe["first_drift_node"],
        "capture_side_effect_recomputed": capture_side_effect
        == probe["capture_has_side_effect"],
        "controller_identity_stable": len(controller_ids) == 1,
        "direct_target_writes_exact": direct_writes_exact,
        "final_replay_checkpoint_mismatch": final_replay_mismatch,
        "no_controller_update_writer_event": not controller_update_events,
        "primary_independent_classification_agree": classification
        == probe["primary_classification"],
        "execution_boundaries_zero": probe["formal_rollout_env_steps"] == 0
        and probe["provider_inferences"] == 0
        and probe["candidate_executions"] == 0
        and probe["outcome_reads"] == 0,
        "formal_s4_zero": probe["formal_s4_branches"] == 0,
        "automatic_retry_false": probe["automatic_retry"] is False,
    }
    status = (
        "P1_S3_S6_R6_R1_INDEPENDENT_CAUSAL_VALIDATION_PASS"
        if all(checks.values())
        else "P1_S3_S6_R6_R1_INDEPENDENT_CAUSAL_VALIDATION_FAILED"
    )
    report = {
        "schema_version": "c3g_p1_s3_s6_r6_r1_independent_causal_validation_v1",
        "status": status,
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "recomputed_first_drift_node": first_drift,
        "recomputed_capture_side_effect": capture_side_effect,
        "recomputed_controller_object_count": len(controller_ids),
        "recomputed_direct_target_writes_exact": direct_writes_exact,
        "recomputed_final_replay_mismatch": final_replay_mismatch,
        "independent_classification": classification,
        "primary_classification": probe["primary_classification"],
        "probe_sha256": sha256_file(PROBE),
        "imports_probe_builder": False,
        "imports_primary_classifier": False,
        "imports_repair": False,
        "imports_formal_runner": False,
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(REPORT, report)
    print(status)
    print(classification)
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
