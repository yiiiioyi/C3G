#!/usr/bin/env python3
"""Independent validator for the bounded EQCRG runtime witness."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_post_d1_staged_research_v1/g1_eqcrg_runtime_witness_v1"


def ahash(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value, dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def main() -> int:
    report = json.loads((OUT / "G1_RUNTIME_WITNESS_REPORT.json").read_text())
    t0 = json.loads((OUT / "G1_RUNTIME_WITNESS_T0.json").read_text())
    rows = report["rows"]
    coordinates = {(row["task_id"], row["class_id"]) for row in rows}
    tasks = sorted({row["task_id"] for row in rows})
    actions_exact = all(ahash(np.asarray(row["action_prefix"], dtype=np.float64)) == row["action_prefix_sha256"] for row in rows)
    contacts_exact = all(hashlib.sha256(json.dumps(row["contact_event_prefix"], separators=(",", ":")).encode()).hexdigest() == row["contact_event_prefix_sha256"] for row in rows)
    unique_actions = {task: len({row["action_prefix_sha256"] for row in rows if row["task_id"] == task}) for task in tasks}
    checks = {
        "t0_frozen_before_rows": t0["status"] == "G1_EQCRG_BOUNDED_RUNTIME_WITNESS_FROZEN",
        "coordinates_3x7_unique": len(tasks) == 3 and len(coordinates) == len(rows) == 21,
        "action_payload_hashes_recomputed": actions_exact,
        "contact_payload_hashes_recomputed": contacts_exact,
        "action_injective_per_task": all(value == 7 for value in unique_actions.values()),
        "state_hashes_present": all(len(row["state_prefix_sha256"]) == 64 for row in rows),
        "producer_consumer_witness": all(row["controller_consumer_executed"] and row["producer"].endswith(":compile_recovery") and row["consumer"].endswith(":_controller_action") for row in rows),
        "bounded_steps": report["simulator_reset"] == 3 and report["settle_env_steps"] == 30 and report["witness_env_steps"] == 63,
        "zero_provider_outcome": report["provider_request"] == report["outcome_read"] == 0,
        "no_failure_retry": report["failures"] == [] and report["automatic_retry"] is False,
        "reported_k_eff_exact": all(value == {"declared_k": 7, "exact": True, "realized_k_eff": 7} for value in report["task_classes"].values()),
        "b2_not_started": report["b2_authorized_to_start"] is False,
    }
    passed = all(checks.values())
    value = {
        "schema_version": "c3g_post_d1_g1_eqcrg_runtime_independent_validation_v1",
        "status": "G1_EQCRG_RUNTIME_WITNESS_INDEPENDENT_VALIDATION_PASS" if passed else "G1_EQCRG_RUNTIME_WITNESS_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "passed": sum(checks.values()),
        "total": len(checks),
        "unique_action_classes_by_task": unique_actions,
        "state_payload_limitation": "Raw state-prefix arrays were not published; state hashes are inventory-only. K_eff uniqueness remains independently established because action-prefix hashes alone are injective 7/7 per task.",
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
    }
    target = OUT / "G1_RUNTIME_WITNESS_INDEPENDENT_VALIDATION.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(target)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
