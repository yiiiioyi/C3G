#!/usr/bin/env python3
"""Run the bounded real LIBERO state-restore consistency gate."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import numpy as np

from c3g.action.adapter import EEFDeltaAdapter
from c3g.candidates.safety import SafetyConfig, apply_safety_filter
from c3g.sim.libero import LiberoAdapterConfig, LiberoSimulationAdapter
from c3g.sim.libero_state import LiberoStateError
from c3g.types import ActionChunk, Candidate, CandidateSet
from c3g.utils.cpu_guard import assert_cpu_only
from c3g.utils.hashing import sha256_file, sha256_json


def _git_commit(root: Path) -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


def _action_hash(action: ActionChunk, prefix: int) -> str:
    values = np.ascontiguousarray(action.values[:prefix], dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(action.action_space.encode("utf-8"))
    digest.update(action.normalization_id.encode("utf-8"))
    digest.update(str(values.shape).encode("ascii"))
    digest.update(values.tobytes())
    return digest.hexdigest()


def _deterministic_actions(config: dict[str, Any], parent_id: str) -> tuple[ActionChunk, ...]:
    horizon = int(config["action_horizon"])
    normalization = "c3g-real-libero-deterministic-v1"
    arrays = []
    noop = np.zeros((horizon, 7), dtype=np.float64)
    noop[:, 6] = -1.0
    arrays.append(("deterministic_noop", noop))
    tiny = noop.copy()
    tiny[:, 0] = float(config["tiny_translation_action"])
    arrays.append(("deterministic_tiny_x", tiny))
    adapter = EEFDeltaAdapter(translation_scale_m=0.01, rotation_scale_rad=0.05)
    candidates = []
    for index, (family, values) in enumerate(arrays):
        action = ActionChunk(values, horizon, 7, "eef_delta", normalization)
        adapter.validate(action)
        candidates.append(
            Candidate(
                candidate_id=f"{parent_id}-action-{index}",
                parent_state_id=parent_id,
                family=family,
                before_safety=action,
                after_safety=action,
                valid=True,
                parameters={"registered_fixture": True},
            )
        )
    filtered = apply_safety_filter(
        CandidateSet(parent_id, tuple(candidates)),
        SafetyConfig(max_action_abs=0.05, max_step_delta_norm=0.05),
    )
    if filtered.reason_counts or not all(
        candidate.valid for candidate in filtered.candidate_set.candidates
    ):
        raise RuntimeError(f"registered deterministic action failed safety: {filtered.reason_counts}")
    return tuple(candidate.after_safety for candidate in filtered.candidate_set.candidates)  # type: ignore[return-value]


def _compare(rows: list[dict[str, Any]], snapshot_state: str, snapshot_obs: str, tolerance: float) -> dict:
    reference = rows[0]
    checks = {
        "initial_state_exact": all(row["initial_state_hash"] == snapshot_state for row in rows),
        "initial_observation_exact": all(row["initial_observation_hash"] == snapshot_obs for row in rows),
        "final_state_exact": all(row["final_state_hash"] == reference["final_state_hash"] for row in rows),
        "final_observation_exact": all(
            row["final_observation_hash"] == reference["final_observation_hash"] for row in rows
        ),
        "progress_within_tolerance": all(
            abs(float(row["progress"]) - float(reference["progress"])) <= tolerance
            for row in rows
        ),
        "terminal_success_exact": all(
            row["terminal_success"] == reference["terminal_success"] for row in rows
        ),
        "failure_signals_exact": all(
            row["failure_signals"] == reference["failure_signals"] for row in rows
        ),
        "executed_action_hash_exact": len({row["executed_action_hash"] for row in rows}) == 1,
        "execution_prefix_exact": len({row["execution_prefix"] for row in rows}) == 1,
    }
    checks["all_exact"] = all(checks.values())
    return checks


def _write_outputs(output_dir: Path, report: dict, rows: list[dict], config: dict) -> None:
    temporary = output_dir.parent / f".{output_dir.name}.tmp"
    if temporary.exists():
        shutil.rmtree(temporary)
    temporary.mkdir(parents=True)
    report_path = temporary / "REAL_LIBERO_RESTORE_REPORT.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    config_path = temporary / "config.snapshot.json"
    config_path.write_text(json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    csv_rows = []
    for row in rows:
        flat = dict(row)
        flat["failure_signals"] = json.dumps(flat["failure_signals"], sort_keys=True)
        csv_rows.append(flat)
    with (temporary / "restore_repeat_rows.csv").open("w", encoding="utf-8", newline="") as handle:
        if csv_rows:
            writer = csv.DictWriter(handle, fieldnames=list(csv_rows[0]))
            writer.writeheader()
            writer.writerows(csv_rows)
    files = {
        path.name: sha256_file(path)
        for path in sorted(temporary.iterdir())
        if path.is_file()
    }
    manifest = {
        "status": report["status"],
        "formal_fresh_lineage_authorized": report.get("formal_fresh_lineage_authorized", False),
        "files_sha256": files,
        "report_sha256": sha256_json(report),
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    (temporary / "REAL_LIBERO_RESTORE_MANIFEST.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    temporary.replace(output_dir)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--max-parent-states", type=int, required=True)
    parser.add_argument("--actions-per-state", type=int, required=True)
    parser.add_argument("--repeats", type=int, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    assert_cpu_only(config_device="cpu", source_paths=(root / "c3g", root / "scripts"))
    config = json.loads(args.config.read_text(encoding="utf-8"))
    registered = (
        int(config["max_parent_states"]),
        int(config["max_actions_per_state"]),
        int(config["repeats"]),
    )
    if (args.max_parent_states, args.actions_per_state, args.repeats) != registered:
        raise RuntimeError("real restore smoke bounds differ from registered config")
    required_environment = {
        "MUJOCO_GL": config["mujoco_gl"],
        "PYOPENGL_PLATFORM": config["pyopengl_platform"],
        "LIBGL_ALWAYS_SOFTWARE": config["libgl_always_software"],
        "MESA_LOADER_DRIVER_OVERRIDE": config["renderer_driver"],
    }
    import os

    mismatched = {
        key: {"expected": value, "observed": os.environ.get(key, "")}
        for key, value in required_environment.items()
        if os.environ.get(key, "") != value
    }
    if mismatched:
        raise RuntimeError(f"registered CPU renderer environment mismatch: {mismatched}")
    if args.output_dir.exists():
        raise RuntimeError("restore audit output already exists; refusing overwrite")

    rows: list[dict[str, Any]] = []
    comparisons: list[dict[str, Any]] = []
    environment_identities: list[dict[str, Any]] = []
    inventories: list[dict[str, Any]] = []
    status = "REAL_RESTORE_PASS"
    reason = "all registered comparisons exact"
    try:
        for parent_index in range(args.max_parent_states):
            parent_id = f"real-libero-parent-{parent_index}"
            adapter = LiberoSimulationAdapter(
                LiberoAdapterConfig(
                    suite=config["suite"],
                    task_id=int(config["task_id"]),
                    episode_index=parent_index,
                    seed=int(config["base_seed"]) + parent_index,
                    observation_size=int(config["observation_size"]),
                    settle_steps=int(config["settle_steps"]),
                    renderer_offsamples=int(config["renderer_offsamples"]),
                    control_mode=config["control_mode"],
                )
            )
            try:
                adapter.reset()
                environment_identities.append(adapter.environment_identity)
                snapshot = adapter.save_state()
                inventories.append(
                    {
                        "parent_state_id": parent_id,
                        "field_count": len(snapshot.closure.payload),
                        "section_counts": dict(snapshot.closure.section_counts),
                        "snapshot_state_hash": snapshot.state_hash,
                        "snapshot_observation_hash": snapshot.observation_hash,
                    }
                )
                actions = _deterministic_actions(config, parent_id)
                for action_index, action in enumerate(actions[: args.actions_per_state]):
                    action_rows = []
                    action_hash = _action_hash(action, int(config["execution_prefix"]))
                    for repeat_index in range(args.repeats):
                        adapter.restore_state(snapshot)
                        initial_state_hash = adapter.state_closure_hash()
                        initial_observation_hash = adapter.observation_hash()
                        result = adapter.step_action_chunk(
                            action, execution_prefix=int(config["execution_prefix"])
                        )
                        row = {
                            "parent_state_id": parent_id,
                            "action_index": action_index,
                            "repeat_index": repeat_index,
                            "initial_state_hash": initial_state_hash,
                            "initial_observation_hash": initial_observation_hash,
                            "final_state_hash": result.final_state_hash,
                            "final_observation_hash": adapter.observation_hash(),
                            "progress": result.progress,
                            "terminal_success": result.terminal_success,
                            "failure_signals": dict(result.failure_signals),
                            "executed_action_hash": action_hash,
                            "execution_prefix": result.steps_executed,
                        }
                        rows.append(row)
                        action_rows.append(row)
                    comparison = {
                        "parent_state_id": parent_id,
                        "action_index": action_index,
                        **_compare(
                            action_rows,
                            snapshot.state_hash,
                            snapshot.observation_hash,
                            float(config["progress_tolerance"]),
                        ),
                    }
                    comparisons.append(comparison)
            finally:
                adapter.close()
        if not comparisons or not all(row["all_exact"] for row in comparisons):
            status = "REAL_RESTORE_FAIL"
            reason = "one or more registered repeat comparisons were inconsistent"
    except LiberoStateError as exc:
        message = str(exc)
        if "sections missing" in message or "missing attribute" in message:
            status = "REAL_RESTORE_BLOCKED"
        else:
            status = "REAL_RESTORE_FAIL"
        reason = f"{type(exc).__name__}: {message}"
    except (FileNotFoundError, ImportError) as exc:
        status = "REAL_RESTORE_BLOCKED"
        reason = f"{type(exc).__name__}: {exc}"
    except Exception as exc:
        status = "REAL_RESTORE_BLOCKED"
        reason = f"{type(exc).__name__}: {exc}"

    report = {
        "status": status,
        "reason": reason,
        "formal_fresh_lineage_authorized": status == "REAL_RESTORE_PASS",
        "registered_bounds": {
            "parent_states": args.max_parent_states,
            "actions_per_state": args.actions_per_state,
            "repeats": args.repeats,
            "execution_prefix": int(config["execution_prefix"]),
        },
        "comparison_count": len(comparisons),
        "all_comparisons_exact": bool(comparisons) and all(
            row["all_exact"] for row in comparisons
        ),
        "comparisons": comparisons,
        "snapshot_inventories": inventories,
        "environment_identities": environment_identities,
        "collector_git_commit": _git_commit(root),
        "config_sha256": sha256_file(args.config),
        "local_policy_loaded": False,
        "external_provider_called": False,
    }
    _write_outputs(args.output_dir, report, rows, config)
    print(json.dumps(report, sort_keys=True))
    return 0 if status == "REAL_RESTORE_PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
