#!/usr/bin/env python3
"""Independent raw-evidence OETA 21-pair gate validator."""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/oeta_observation_equivalent_twins_v1"
PLANNED = CONTROL / "OETA_PLANNED_PAIR_INVENTORY.jsonl"


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def ahash(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value)
    digest = hashlib.sha256()
    digest.update(array.dtype.str.encode("ascii"))
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def atomic(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pair-root", type=Path, required=True)
    args = parser.parse_args()
    root = args.pair_root.resolve()
    report_path = root / "OETA_PAIR_MATERIALIZATION_REPORT.json"
    if not report_path.is_file():
        raise SystemExit("OETA_PAIR_REPORT_NOT_READY")
    report = json.loads(report_path.read_text())
    if report.get("status") != "OETA_PAIR_GATE_PASS_21_OF_21_AWAITING_INDEPENDENT_VALIDATION":
        raise SystemExit("OETA_PAIR_REPORT_NOT_PASS")
    output = root / "OETA_PAIR_GATE_INDEPENDENT_VALIDATION.json"
    if output.exists():
        raise SystemExit("OETA_PAIR_GATE_VALIDATION_NOT_FRESH")
    inventory_path = root / "OETA_FROZEN_TWIN_INVENTORY.jsonl"
    inventory = rows(inventory_path)
    planned = {row["pair_id"]: row for row in rows(PLANNED)}
    raw_files = raw_hashes = raw_shapes = raw_metrics = repeat_exact = True
    identities = models = fresh = self_hashes = coordinates = True
    for item in inventory:
        pair_id = item["pair_id"]
        coordinates = coordinates and pair_id in planned and all(item[key] == planned[pair_id][key] for key in ("task_id", "suite", "suite_task_index", "target_object", "episode_index", "environment_seed", "pair_kind"))
        self_hashes = self_hashes and item["inventory_sha256"] == sha256_json({key: value for key, value in item.items() if key != "inventory_sha256"})
        identities = identities and item["visible_pair_exact"] is True and item["closure_pair_exact"] is True and len(item["sides"]) == 2
        side_model_hashes = []
        for side in item["sides"]:
            side_model_hashes.append(side["model_evidence"]["applied_friction_sha256"])
            models = models and side["model_evidence"]["full_array_exact"] is True and side["model_evidence"]["difference_indices_exact"] is True
            fresh = fresh and all(side[key] is True for key in ("fresh_restore_closure_exact", "fresh_restore_visible_exact", "fresh_restore_contact_exact", "fresh_restore_model_exact"))
            observed_repeat = []
            initial = np.asarray(side["initial_target_position_xyz_m"], dtype=np.float64)
            for repeat in side["passive_repeats"]:
                trajectory_path = ROOT / repeat["trajectory_file"]
                contact_path = ROOT / repeat["contact_file"]
                raw_files = raw_files and trajectory_path.is_file() and contact_path.is_file()
                raw_hashes = raw_hashes and sha256_file(trajectory_path) == repeat["trajectory_file_sha256"] and sha256_file(contact_path) == repeat["contact_file_sha256"]
                with np.load(trajectory_path, allow_pickle=False) as archive:
                    trajectory = np.asarray(archive["target_positions_xyz_m"], dtype=np.float64)
                contacts = json.loads(contact_path.read_text())["contact_hashes"]
                raw_shapes = raw_shapes and trajectory.shape == (60, 3) and len(contacts) == 60 and bool(np.isfinite(trajectory).all())
                drift = float(np.max(np.linalg.norm(trajectory - initial[None], axis=1)))
                trajectory_hash = ahash(trajectory)
                contact_hash = hashlib.sha256(json.dumps(contacts, separators=(",", ":")).encode()).hexdigest()
                raw_metrics = raw_metrics and trajectory_hash == repeat["trajectory_sha256"] and contact_hash == repeat["contact_sequence_sha256"] and drift == repeat["maximum_target_drift_m"] and drift <= 0.002 and repeat["terminal_or_success"] is False and repeat["finite"] is True
                observed_repeat.append((trajectory_hash, contact_hash))
            repeat_exact = repeat_exact and len(side["passive_repeats"]) == 3 and len(set(observed_repeat)) == 1 and side["repeat_equality"] is True and side["passive_stable"] is True
        expected_relation = side_model_hashes[0] != side_model_hashes[1] if item["pair_kind"] == "hidden_friction_experimental" else side_model_hashes[0] == side_model_hashes[1]
        models = models and expected_relation and item["expected_model_relation"] is True and item["pair_gate_pass"] is True
    checks = {
        "report_and_inventory_hash_exact": report["passed"] == report["total"] == 21 and sha256_file(inventory_path) == report["inventory_sha256"],
        "inventory_21_unique_coordinates": len(inventory) == len({row["pair_id"] for row in inventory}) == 21 and coordinates,
        "inventory_self_hashes_exact": self_hashes,
        "twin_visible_closure_identity": identities,
        "model_differences_exact": models,
        "fresh_reconstruction_exact": fresh,
        "all_raw_files_present": raw_files,
        "all_raw_file_hashes_exact": raw_hashes,
        "raw_shapes_finite_exact": raw_shapes,
        "raw_passive_metrics_recomputed": raw_metrics,
        "repeat_equality_recomputed": repeat_exact,
        "no_failure_or_formal_execution": not (root / "OETA_PAIR_MATERIALIZATION_INFRASTRUCTURE_FAILURE.json").exists() and report["formal_execution_started"] is False,
        "zero_provider_candidate_outcome": report["provider_request"] == report["candidate_execution"] == report["outcome_read"] == 0,
    }
    passed = sum(checks.values())
    value = {"status": "OETA_PAIR_GATE_INDEPENDENT_VALIDATION_PASS_FORMAL_1008_AWAITING_EXPLICIT_AUTHORIZATION" if passed == len(checks) else "OETA_PAIR_GATE_INDEPENDENT_VALIDATION_FAIL", "checks": checks, "passed": passed, "total": len(checks), "imports_materializer": False, "raw_trajectory_files_recomputed": 126, "raw_contact_files_recomputed": 126, "simulator_reset": 0, "env_step": 0, "provider_request": 0, "candidate_execution": 0, "outcome_read": 0}
    atomic(output, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
