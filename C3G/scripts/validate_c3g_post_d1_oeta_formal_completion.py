#!/usr/bin/env python3
"""Independent OETA 1008-branch completion and control validation."""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from collections import defaultdict
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/oeta_observation_equivalent_twins_v1"
ORDER = CONTROL / "OETA_EXECUTION_ORDER.jsonl"
EXPECTED_IDENTITY = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"


def load(path: Path):
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def array_hash(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value, dtype=np.float64)
    digest = hashlib.sha256()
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
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--pair-root", type=Path, required=True)
    args = parser.parse_args()
    run_root, pair_root = args.run_root.resolve(), args.pair_root.resolve()
    completion_path = run_root / "OETA_FORMAL_COMPLETION.json"
    if not completion_path.is_file():
        raise SystemExit("OETA_COMPLETION_NOT_PUBLISHED_OUTCOME_ACCESS_REFUSED")
    completion = load(completion_path)
    if completion.get("status") != "OETA_FORMAL_1008_COMPLETE_PENDING_INDEPENDENT_VALIDATION":
        raise SystemExit("OETA_COMPLETION_STATUS_NOT_READY")
    output = run_root / "OETA_FORMAL_COMPLETION_INDEPENDENT_VALIDATION.json"
    if output.exists():
        raise SystemExit("OETA_COMPLETION_VALIDATION_NOT_FRESH")
    order = rows(ORDER)
    inventory = rows(pair_root / "OETA_FROZEN_TWIN_INVENTORY.jsonl")
    pairs = {row["pair_id"]: row for row in inventory}
    expected = []
    for row in order:
        expected.append((f"{row['pair_id']}--{row['side_id']}", int(row["arm_id"]), int(row["repeat_id"])))
    branch_paths = sorted((run_root / "formal_1008/branches").rglob("branch_summary.json"))
    temporary = list((run_root / "formal_1008").rglob("*.tmp"))
    coordinates = []
    manifests = arrays = hashes = providers = identity = boundaries = parent_exact = self_hashes = True
    grouped = defaultdict(list)
    for path in branch_paths:
        directory = path.parent
        summary = load(path)
        index = int(summary["execution_index"])
        observed = (summary["parent_id"], int(summary["arm_id"]), int(summary["repeat_id"]))
        coordinates.append(observed)
        if not 0 <= index < len(expected) or observed != expected[index]:
            parent_exact = False
            continue
        pair_id, side_id = summary["parent_id"].split("--", 1)
        pair = pairs.get(pair_id)
        side = next((value for value in pair["sides"] if value["side_id"] == side_id), None) if pair else None
        parent_exact = parent_exact and pair is not None and side is not None and summary["task_id"] == pair["task_id"] and summary["parent_closure_sha256"] == pair["closure_sha256"]
        manifest = load(directory / "branch_manifest.json")
        files = {item.name: sha256_file(item) for item in sorted(directory.iterdir()) if item.is_file() and item.name != "branch_manifest.json"}
        manifests = manifests and manifest.get("status") == "COMPLETE" and manifest.get("branch_id") == summary["branch_id"] and manifest.get("files_sha256") == files and "oeta_preaction_identity.json" in files
        evidence = load(directory / "oeta_preaction_identity.json")
        identity = identity and evidence.get("status") == "OETA_FORMAL_PREACTION_IDENTITY_PASS" and evidence.get("all_exact") is True and evidence["side_parent_id"] == summary["parent_id"] and all(evidence[f"{name}_expected"] == evidence[f"{name}_actual"] for name in ("closure", "visible", "contact", "friction")) and evidence["env_step_before_identity"] == evidence["provider_request_before_identity"] == 0
        if side is not None:
            identity = identity and evidence["closure_expected"] == pair["closure_sha256"] and evidence["visible_expected"] == side["visible_observation_sha256"] and evidence["contact_expected"] == side["contact_sha256"] and evidence["friction_expected"] == side["model_evidence"]["applied_friction_sha256"]
        with np.load(directory / "trajectory.npz", allow_pickle=False) as archive:
            actions = np.asarray(archive["actions"], dtype=np.float64)
            states = np.asarray(archive["states"], dtype=np.float64)
            contacts = np.asarray(archive["target_contacts"], dtype=np.bool_)
        n = int(summary["environment_steps"])
        arrays = arrays and actions.shape == (n, 7) and states.ndim == 2 and states.shape[0] == n and contacts.shape == (n,) and bool(np.isfinite(actions).all() and np.isfinite(states).all())
        hashes = hashes and array_hash(actions) == summary["action_sequence_sha256"] and array_hash(states) == summary["state_trajectory_sha256"] and hashlib.sha256(json.dumps(contacts.tolist(), separators=(",", ":")).encode()).hexdigest() == summary["contact_event_sha256"]
        provider_rows = load(directory / "provider_rows.json")
        providers = providers and isinstance(provider_rows, list) and len(provider_rows) == int(summary["provider_requests"])
        identity = identity and all(row.get("identity_sha256") == EXPECTED_IDENTITY for row in provider_rows)
        prefix = int(summary["candidate_prefix_steps"])
        boundaries = boundaries and (prefix == 0 if int(summary["arm_id"]) == 0 else 0 < prefix <= 24) and summary["post_terminal_env_step"] == summary["post_terminal_provider_request"] == 0 and summary["infrastructure_failure"] is False and summary["automatic_retry"] is False
        self_hashes = self_hashes and summary["summary_sha256"] == sha256_json({key: value for key, value in summary.items() if key != "summary_sha256"})
        grouped[(pair_id, side_id, int(summary["arm_id"]))].append(summary)
    repeat_stable = len(grouped) == 21 * 2 * 8 and all(len(values) == 3 and len({(bool(row["terminal_success"]), row["action_sequence_sha256"], row["state_trajectory_sha256"], row["contact_event_sha256"]) for row in values}) == 1 for values in grouped.values())
    controls_exact = True
    for pair in inventory:
        if pair["pair_kind"] != "identical_physics_control":
            continue
        side_a, side_b = pair["sides"][0]["side_id"], pair["sides"][1]["side_id"]
        for arm in range(8):
            first = grouped[(pair["pair_id"], side_a, arm)][0]
            second = grouped[(pair["pair_id"], side_b, arm)][0]
            controls_exact = controls_exact and all(first[key] == second[key] for key in ("terminal_success", "action_sequence_sha256", "state_trajectory_sha256", "contact_event_sha256"))
    preflight = load(run_root / "OETA_FORMAL_PREFLIGHT.json")
    pair_validation = load(pair_root / "OETA_PAIR_GATE_INDEPENDENT_VALIDATION.json")
    checks = {
        "completion_1008_exact": completion["completed"] == completion["total"] == 1008 and len(branch_paths) == 1008,
        "coordinates_exact_unique_order": len(coordinates) == len(set(coordinates)) == 1008 and set(coordinates) == set(expected) and parent_exact,
        "pair_side_parent_identity": parent_exact,
        "manifests_and_identity_files_exact": manifests,
        "preaction_identities_recomputed": identity,
        "trajectory_arrays_exact_finite": arrays,
        "trajectory_hashes_recomputed": hashes,
        "provider_rows_counts_exact": providers,
        "summary_self_hashes_exact": self_hashes,
        "terminal_boundaries_exact": boundaries,
        "all_side_arm_repeats_exact": repeat_stable,
        "identical_physics_controls_exact": controls_exact,
        "no_temporary_or_failure": temporary == [] and not (run_root / "OETA_FORMAL_INFRASTRUCTURE_FAILURE.json").exists(),
        "reuse_zero_no_retry": completion["reuse"] == 0 and completion["automatic_retry"] is False,
        "preflight_and_pair_gate_pass": preflight.get("status") == "OETA_FORMAL_1008_EXECUTION_READY" and pair_validation.get("status") == "OETA_PAIR_GATE_INDEPENDENT_VALIDATION_PASS_FORMAL_1008_AWAITING_EXPLICIT_AUTHORIZATION",
        "aggregation_not_run": completion["terminal_outcome_aggregation_run"] is False,
    }
    passed = sum(checks.values())
    value = {"status": "OETA_FORMAL_1008_INDEPENDENT_COMPLETION_VALIDATION_PASS" if passed == len(checks) else "OETA_FORMAL_1008_INDEPENDENT_COMPLETION_VALIDATION_FAIL", "checks": checks, "passed": passed, "total": len(checks), "branch_count": len(branch_paths), "imports_formal_runner": False, "formal_outcomes_read_after_completion": len(branch_paths), "metrics_aggregated": False, "simulator_reset": 0, "env_step": 0, "provider_request": 0, "candidate_execution": 0, "automatic_retry": False}
    atomic(output, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
