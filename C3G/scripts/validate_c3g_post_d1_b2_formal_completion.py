#!/usr/bin/env python3
"""Independent B2 144/144 completion validator; imports no runner or aggregator."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1"
EXPECTED_IDENTITY = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"


def ahash(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value, dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def load(path: Path):
    return json.loads(path.read_text())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-root", type=Path, default=CONTROL / "recovery_v2")
    args = parser.parse_args()
    run_root = args.run_root.resolve()
    completion_path = run_root / "B2_FORMAL_COMPLETION.json"
    if not completion_path.is_file():
        raise SystemExit("B2_COMPLETION_NOT_PUBLISHED_NO_BRANCH_OUTCOME_ACCESS")
    completion = load(completion_path)
    if completion.get("status") != "B2_FORMAL_144_COMPLETE_PENDING_INDEPENDENT_VALIDATION":
        raise SystemExit("B2_COMPLETION_STATUS_NOT_READY")

    order = [json.loads(line) for line in (CONTROL / "B2_EXECUTION_ORDER.jsonl").read_text().splitlines() if line]
    parents = {row["parent_id"]: row for row in (json.loads(line) for line in (CONTROL / "B2_FROZEN_PARENT_INVENTORY.jsonl").read_text().splitlines() if line)}
    branch_paths = sorted((run_root / "formal_144" / "branches").rglob("branch_summary.json"))
    coordinates = []
    manifests_exact = arrays_exact = hashes_exact = provider_exact = boundaries_exact = identity_exact = parent_exact = True
    temporary_paths = list((run_root / "formal_144").rglob("*.tmp"))
    repeat_rows = []
    for path in branch_paths:
        directory = path.parent
        summary = load(path)
        coordinate = order[int(summary["execution_index"])]
        expected = (coordinate["parent_id"], int(coordinate["arm_id"]), int(coordinate["repeat_id"]))
        observed = (summary["parent_id"], int(summary["arm_id"]), int(summary["repeat_id"]))
        coordinates.append(observed)
        parent = parents[summary["parent_id"]]
        parent_exact = parent_exact and observed == expected and summary["task_id"] == parent["task_id"] and summary["parent_closure_sha256"] == parent["closure_sha256"]
        manifest = load(directory / "branch_manifest.json")
        expected_files = {item.name: sha256_file(item) for item in sorted(directory.iterdir()) if item.is_file() and item.name != "branch_manifest.json"}
        manifests_exact = manifests_exact and manifest.get("status") == "COMPLETE" and manifest.get("branch_id") == summary["branch_id"] and manifest.get("files_sha256") == expected_files
        with np.load(directory / "trajectory.npz", allow_pickle=False) as archive:
            actions = np.asarray(archive["actions"], dtype=np.float64)
            states = np.asarray(archive["states"], dtype=np.float64)
            contacts = np.asarray(archive["target_contacts"], dtype=np.bool_)
        n = int(summary["environment_steps"])
        arrays_exact = arrays_exact and actions.shape == (n, 7) and states.ndim == 2 and states.shape[0] == n and contacts.shape == (n,) and bool(np.isfinite(actions).all() and np.isfinite(states).all())
        hashes_exact = hashes_exact and ahash(actions) == summary["action_sequence_sha256"] and ahash(states) == summary["state_trajectory_sha256"] and hashlib.sha256(json.dumps(contacts.tolist(), separators=(",", ":")).encode()).hexdigest() == summary["contact_event_sha256"]
        providers = load(directory / "provider_rows.json")
        provider_exact = provider_exact and isinstance(providers, list) and len(providers) == int(summary["provider_requests"])
        identity_exact = identity_exact and all(row.get("identity_sha256") == EXPECTED_IDENTITY for row in providers)
        prefix = int(summary["candidate_prefix_steps"])
        prefix_valid = prefix == 0 if summary["arm_id"] == 0 else 0 < prefix <= 24
        boundaries_exact = boundaries_exact and prefix_valid and summary["post_terminal_env_step"] == 0 and summary["post_terminal_provider_request"] == 0 and summary["infrastructure_failure"] is False and summary["automatic_retry"] is False
        repeat_rows.append({"parent_id": summary["parent_id"], "arm_id": int(summary["arm_id"]), "repeat_id": int(summary["repeat_id"]), "terminal_success": bool(summary["terminal_success"]), "action_sequence_sha256": summary["action_sequence_sha256"]})

    expected_coordinates = {(row["parent_id"], int(row["arm_id"]), int(row["repeat_id"])) for row in order}
    observed_coordinates = set(coordinates)
    preflight = load(run_root / "B2_FORMAL_PREFLIGHT.json")
    checks = {
        "completion_144_exact": completion["completed"] == completion["total"] == 144 and len(branch_paths) == 144,
        "coordinates_exact_unique_order": len(coordinates) == len(observed_coordinates) == 144 and observed_coordinates == expected_coordinates,
        "parent_coordinate_identity": parent_exact,
        "manifests_files_exact": manifests_exact,
        "trajectory_arrays_exact_finite": arrays_exact,
        "trajectory_hashes_recomputed": hashes_exact,
        "provider_rows_counts_exact": provider_exact,
        "service_identity_exact": identity_exact and preflight["status"] == "B2_FORMAL_144_EXECUTION_READY",
        "terminal_boundaries_exact": boundaries_exact,
        "no_temporary_or_failure": temporary_paths == [] and not (run_root / "B2_FORMAL_INFRASTRUCTURE_FAILURE.json").exists(),
        "reuse_zero_no_retry": completion["reuse"] == 0 and completion["automatic_retry"] is False,
        "aggregation_not_run_before_validation": completion["terminal_outcome_aggregation_run"] is False,
    }
    passed = all(checks.values())
    value = {
        "schema_version": "c3g_post_d1_b2_formal_completion_independent_validation_v1",
        "status": "B2_FORMAL_144_INDEPENDENT_COMPLETION_VALIDATION_PASS" if passed else "B2_FORMAL_144_INDEPENDENT_COMPLETION_VALIDATION_FAIL",
        "checks": checks,
        "passed": sum(checks.values()),
        "total": len(checks),
        "branch_count": len(branch_paths),
        "temporary_paths": [str(path) for path in temporary_paths],
        "formal_outcomes_read_after_completion": len(repeat_rows),
        "metrics_aggregated": False,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "automatic_retry": False,
    }
    target = run_root / "B2_FORMAL_COMPLETION_INDEPENDENT_VALIDATION.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(target)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
