#!/usr/bin/env python3
"""Run the frozen 1-task/2-parent LIBERO-PRO restore acceptance gate."""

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
from c3g.sim.libero_pro import (
    LiberoProAdapterConfig,
    LiberoProSimulationAdapter,
    install_cpu_robosuite_private_macros,
    install_official_libero_namespace,
)
from c3g.sim.libero_pro_state import validate_repeat_task_identities
from c3g.sim.libero_state import LiberoStateError
from c3g.types import ActionChunk
from c3g.utils.cpu_guard import assert_cpu_only
from c3g.utils.hashing import sha256_file, sha256_json


PASS = "LIBERO_PRO_REAL_RESTORE_PASS"
FAIL = "LIBERO_PRO_REAL_RESTORE_FAIL"
INCOMPATIBLE = "BENCHMARK_INCOMPATIBLE_CONFIRMED"


def _git_commit(root: Path) -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


def _action_hash(action: ActionChunk, prefix: int) -> str:
    values = np.ascontiguousarray(action.values[:prefix], dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(b"environment_action_chunk")
    digest.update(action.action_space.encode("utf-8"))
    digest.update(action.normalization_id.encode("utf-8"))
    digest.update(str(values.shape).encode("ascii"))
    digest.update(values.tobytes())
    return digest.hexdigest()


def _actions(config: dict[str, Any]) -> tuple[ActionChunk, ActionChunk]:
    horizon = int(config["action_horizon"])
    noop = np.zeros((horizon, 7), dtype=np.float64)
    noop[:, 6] = -1.0
    tiny = noop.copy()
    tiny[:, 0] = float(config["tiny_translation_action"])
    values = (noop, tiny)
    adapter = EEFDeltaAdapter(translation_scale_m=0.01, rotation_scale_rad=0.05)
    result = tuple(
        ActionChunk(array, horizon, 7, "eef_delta", "c3g-f1-t3-environment-action-v1")
        for array in values
    )
    for action in result:
        adapter.validate(action)
    return result  # type: ignore[return-value]


def _compare(rows: list[dict[str, Any]], snapshot, task_identity) -> dict[str, bool]:
    reference = rows[0]
    checks = {
        "initial_state_exact": all(row["initial_state_hash"] == snapshot.state_hash for row in rows),
        "initial_observation_exact": all(
            row["initial_observation_hash"] == snapshot.observation_hash for row in rows
        ),
        "final_state_exact": all(row["final_state_hash"] == reference["final_state_hash"] for row in rows),
        "final_observation_exact": all(
            row["final_observation_hash"] == reference["final_observation_hash"] for row in rows
        ),
        "action_hash_exact": len({row["action_hash"] for row in rows}) == 1,
        "progress_exact": len({float(row["progress"]) for row in rows}) == 1,
        "terminal_success_exact": len({bool(row["terminal_success"]) for row in rows}) == 1,
        "failure_signals_exact": all(
            row["failure_signals"] == reference["failure_signals"] for row in rows
        ),
        "task_perturbation_identity_exact": validate_repeat_task_identities(rows, task_identity),
        "execution_prefix_exact": len({int(row["steps_executed"]) for row in rows}) == 1,
    }
    checks["all_exact"] = all(checks.values())
    return checks


def _write_outputs(output_dir: Path, report: dict, rows: list[dict], config: dict) -> None:
    temporary = output_dir.parent / f".{output_dir.name}.tmp"
    if temporary.exists():
        shutil.rmtree(temporary)
    temporary.mkdir(parents=True)
    (temporary / "LIBERO_PRO_RESTORE_REPORT.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (temporary / "config.snapshot.json").write_text(
        json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    with (temporary / "restore_repeat_rows.csv").open("w", encoding="utf-8", newline="") as handle:
        flat_rows = []
        for row in rows:
            value = dict(row)
            value["failure_signals"] = json.dumps(value["failure_signals"], sort_keys=True)
            value["task_identity"] = json.dumps(value["task_identity"], sort_keys=True)
            flat_rows.append(value)
        if flat_rows:
            writer = csv.DictWriter(handle, fieldnames=list(flat_rows[0]))
            writer.writeheader()
            writer.writerows(flat_rows)
    files = {
        path.name: sha256_file(path)
        for path in sorted(temporary.iterdir())
        if path.is_file()
    }
    manifest = {
        "status": report["status"],
        "base_screen_authorized": report["status"] == PASS,
        "report_sha256": sha256_json(report),
        "files_sha256": files,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    (temporary / "LIBERO_PRO_RESTORE_MANIFEST.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    temporary.replace(output_dir)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--tasks", type=int, required=True)
    parser.add_argument("--parents", type=int, required=True)
    parser.add_argument("--actions", type=int, required=True)
    parser.add_argument("--repeats", type=int, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    assert_cpu_only(config_device="cpu", source_paths=(root / "c3g", root / "scripts"))
    if (args.tasks, args.parents, args.actions, args.repeats) != (1, 2, 2, 3):
        raise RuntimeError("F1-T3 bounds must be exactly 1 task / 2 parents / 2 actions / 3 repeats")
    if args.output_dir.exists():
        raise RuntimeError("LIBERO-PRO restore output already exists; refusing overwrite")
    config = json.loads(args.config.read_text(encoding="utf-8"))
    expected_bounds = (
        1,
        int(config["max_parent_states"]),
        int(config["max_actions_per_state"]),
        int(config["repeats"]),
    )
    if expected_bounds != (args.tasks, args.parents, args.actions, args.repeats):
        raise RuntimeError("CLI bounds differ from frozen LIBERO-PRO restore config")
    import os

    required_environment = {
        "MUJOCO_GL": config["mujoco_gl"],
        "PYOPENGL_PLATFORM": config["pyopengl_platform"],
        "LIBGL_ALWAYS_SOFTWARE": config["libgl_always_software"],
        "MESA_LOADER_DRIVER_OVERRIDE": config["renderer_driver"],
    }
    mismatch = {
        key: {"expected": value, "observed": os.environ.get(key, "")}
        for key, value in required_environment.items()
        if os.environ.get(key, "") != value
    }
    if mismatch:
        raise RuntimeError(f"frozen CPU renderer environment mismatch: {mismatch}")

    rows: list[dict[str, Any]] = []
    comparisons: list[dict[str, Any]] = []
    inventories: list[dict[str, Any]] = []
    environment_identities: list[dict[str, Any]] = []
    status = PASS
    reason = "all registered official LIBERO-PRO restore comparisons exact"
    try:
        install_cpu_robosuite_private_macros()
        install_official_libero_namespace(Path(config["code_root"]), Path(config["runtime_config_path"]))
        actions = _actions(config)
        for parent_index in range(args.parents):
            adapter = LiberoProSimulationAdapter(
                LiberoProAdapterConfig(
                    code_root=Path(config["code_root"]),
                    data_root=Path(config["data_root"]),
                    runtime_config_path=Path(config["runtime_config_path"]),
                    benchmark_identity_path=root / config["benchmark_identity_path"],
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
                        "parent_index": parent_index,
                        "state_field_count": len(snapshot.closure.payload),
                        "section_counts": dict(snapshot.closure.section_counts),
                        "initial_state_hash": snapshot.state_hash,
                        "initial_observation_hash": snapshot.observation_hash,
                        "task_identity": adapter.task_identity.to_dict(),
                        "task_identity_sha256": adapter.task_identity.identity_sha256,
                    }
                )
                for action_index, action in enumerate(actions):
                    action_rows = []
                    action_hash = _action_hash(action, int(config["execution_prefix"]))
                    for repeat_index in range(args.repeats):
                        adapter.restore_state(snapshot)
                        row = {
                            "parent_index": parent_index,
                            "action_index": action_index,
                            "repeat_index": repeat_index,
                            "initial_state_hash": adapter.state_closure_hash(),
                            "initial_observation_hash": adapter.observation_hash(),
                            "action_hash": action_hash,
                            "task_identity": adapter.task_identity.to_dict(),
                            "task_identity_sha256": adapter.task_identity.identity_sha256,
                        }
                        result = adapter.step_action_chunk(
                            action, execution_prefix=int(config["execution_prefix"])
                        )
                        row.update(
                            {
                                "final_state_hash": result.final_state_hash,
                                "final_observation_hash": adapter.observation_hash(),
                                "progress": result.progress,
                                "terminal_success": result.terminal_success,
                                "failure_signals": dict(result.failure_signals),
                                "steps_executed": result.steps_executed,
                            }
                        )
                        rows.append(row)
                        action_rows.append(row)
                    comparisons.append(
                        {
                            "parent_index": parent_index,
                            "action_index": action_index,
                            **_compare(action_rows, snapshot, adapter.task_identity),
                        }
                    )
            finally:
                adapter.close()
        if not comparisons or not all(value["all_exact"] for value in comparisons):
            status = FAIL
            reason = "one or more state/observation/action/outcome/identity comparisons differ"
    except LiberoStateError as exc:
        status = FAIL
        reason = f"{type(exc).__name__}: {exc}"
    except (ImportError, FileNotFoundError, ValueError, KeyError) as exc:
        status = INCOMPATIBLE
        reason = f"{type(exc).__name__}: {exc}"
    except Exception as exc:
        status = INCOMPATIBLE
        reason = f"{type(exc).__name__}: {exc}"

    report = {
        "status": status,
        "reason": reason,
        "base_screen_authorized": status == PASS,
        "registered_bounds": {"tasks": 1, "parents": 2, "actions": 2, "repeats": 3},
        "comparison_count": len(comparisons),
        "all_comparisons_exact": bool(comparisons)
        and all(value["all_exact"] for value in comparisons),
        "comparisons": comparisons,
        "snapshot_inventories": inventories,
        "environment_identities": environment_identities,
        "config_sha256": sha256_file(args.config),
        "collector_git_commit": _git_commit(root),
        "benchmark_identity_sha256": json.loads(
            (root / config["benchmark_identity_path"]).read_text(encoding="utf-8")
        )["identity_sha256"],
        "local_policy_loaded": False,
        "external_policy_called": False,
        "candidate_generated": False,
        "selector_or_critic_trained": False,
    }
    _write_outputs(args.output_dir, report, rows, config)
    print(json.dumps(report, sort_keys=True))
    return 0 if status == PASS else 2


if __name__ == "__main__":
    raise SystemExit(main())
