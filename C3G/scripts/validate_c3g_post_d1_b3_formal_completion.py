#!/usr/bin/env python3
"""Independent B3 1296/1296 completion validator; imports no runner."""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/b3_narrowed_confirmatory_v1"
EXPECTED_IDENTITY = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"


def ahash(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value, dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def load(path: Path):
    return json.loads(path.read_text())


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--parent-root", type=Path, required=True)
    args = parser.parse_args()
    run_root, parent_root = args.run_root.resolve(), args.parent_root.resolve()
    completion_path = run_root / "B3_FORMAL_COMPLETION.json"
    if not completion_path.is_file():
        raise SystemExit("B3_COMPLETION_NOT_PUBLISHED_NO_BRANCH_OUTCOME_ACCESS")
    completion = load(completion_path)
    if completion.get("status") != "B3_FORMAL_1296_COMPLETE_PENDING_INDEPENDENT_VALIDATION":
        raise SystemExit("B3_COMPLETION_STATUS_NOT_READY")
    target = run_root / "B3_FORMAL_COMPLETION_INDEPENDENT_VALIDATION.json"
    if target.exists():
        raise SystemExit("B3_COMPLETION_VALIDATION_OUTPUT_NOT_FRESH")
    order = jsonl(CONTROL / "B3_EXECUTION_ORDER.jsonl")
    parents = {row["parent_id"]: row for row in jsonl(parent_root / "B3_FROZEN_PARENT_INVENTORY.jsonl")}
    branch_paths = sorted((run_root / "formal_1296/branches").rglob("branch_summary.json"))
    temporary_paths = list((run_root / "formal_1296").rglob("*.tmp"))
    coordinates = []
    manifests_exact = arrays_exact = hashes_exact = provider_exact = True
    boundaries_exact = identity_exact = parent_exact = order_exact = True
    for path in branch_paths:
        directory = path.parent
        summary = load(path)
        index = int(summary["execution_index"])
        if not 0 <= index < len(order):
            order_exact = False
            continue
        coordinate = order[index]
        observed = (summary["parent_id"], int(summary["arm_id"]), int(summary["repeat_id"]))
        expected = (coordinate["parent_id"], int(coordinate["arm_id"]), int(coordinate["repeat_id"]))
        coordinates.append(observed)
        parent = parents.get(summary["parent_id"])
        parent_exact = parent_exact and parent is not None and summary["task_id"] == parent["task_id"] and summary["parent_closure_sha256"] == parent["closure_sha256"]
        order_exact = order_exact and observed == expected
        manifest = load(directory / "branch_manifest.json")
        files = {item.name: sha256_file(item) for item in sorted(directory.iterdir()) if item.is_file() and item.name != "branch_manifest.json"}
        manifests_exact = manifests_exact and manifest.get("status") == "COMPLETE" and manifest.get("branch_id") == summary["branch_id"] and manifest.get("files_sha256") == files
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
        prefix_valid = prefix == 0 if int(summary["arm_id"]) == 0 else 0 < prefix <= 24
        boundaries_exact = boundaries_exact and prefix_valid and summary["post_terminal_env_step"] == 0 and summary["post_terminal_provider_request"] == 0 and summary["infrastructure_failure"] is False and summary["automatic_retry"] is False
    expected_coordinates = {(row["parent_id"], int(row["arm_id"]), int(row["repeat_id"])) for row in order}
    preflight = load(run_root / "B3_FORMAL_PREFLIGHT.json")
    checks = {
        "completion_1296_exact": completion["completed"] == completion["total"] == 1296 and len(branch_paths) == 1296,
        "coordinates_exact_unique_order": order_exact and len(coordinates) == len(set(coordinates)) == 1296 and set(coordinates) == expected_coordinates,
        "parent_coordinate_identity": parent_exact,
        "manifests_files_exact": manifests_exact,
        "trajectory_arrays_exact_finite": arrays_exact,
        "trajectory_hashes_recomputed": hashes_exact,
        "provider_rows_counts_exact": provider_exact,
        "service_identity_exact": identity_exact and preflight.get("status") == "B3_FORMAL_1296_EXECUTION_READY",
        "terminal_boundaries_exact": boundaries_exact,
        "no_temporary_or_failure": temporary_paths == [] and not (run_root / "B3_FORMAL_INFRASTRUCTURE_FAILURE.json").exists(),
        "reuse_zero_no_retry": completion["reuse"] == 0 and completion["automatic_retry"] is False,
        "aggregation_not_run_before_validation": completion["terminal_outcome_aggregation_run"] is False,
        "parent_gate_independently_validated": load(parent_root / "B3_PARENT_GATE_INDEPENDENT_VALIDATION.json").get("status") == "B3_PARENT_GATE_INDEPENDENT_VALIDATION_PASS_FORMAL_1296_AUTHORIZED",
    }
    passed = sum(checks.values())
    value = {
        "schema_version": "c3g_post_d1_b3_formal_completion_independent_validation_v1",
        "status": "B3_FORMAL_1296_INDEPENDENT_COMPLETION_VALIDATION_PASS" if passed == len(checks) else "B3_FORMAL_1296_INDEPENDENT_COMPLETION_VALIDATION_FAIL",
        "imports_formal_runner": False,
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "branch_count": len(branch_paths),
        "temporary_paths": [str(path) for path in temporary_paths],
        "formal_outcomes_read_after_completion": len(branch_paths),
        "metrics_aggregated": False,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "automatic_retry": False,
    }
    atomic(target, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
