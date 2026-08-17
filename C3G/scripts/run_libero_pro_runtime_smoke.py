#!/usr/bin/env python3
"""Run F1-R1 T3 orchestration in pi0lerobot and simulation in the worker."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np

from c3g.sim.libero_pro import (
    LiberoProAdapterConfig,
    LiberoProSimulationAdapter,
    install_cpu_robosuite_private_macros,
    install_official_libero_namespace,
)
from c3g.utils.cpu_guard import assert_cpu_only
from c3g.utils.hashing import sha256_file, sha256_json


PASS = "LIBERO_PRO_RUNTIME_SMOKE_PASS"
FAIL = "LIBERO_PRO_RUNTIME_SMOKE_FAIL"


def _finite_tree(value: Any) -> bool:
    if isinstance(value, dict):
        return all(_finite_tree(item) for item in value.values())
    array = np.asarray(value)
    return bool(np.isfinite(array).all()) if np.issubdtype(array.dtype, np.number) else True


def _worker(config_path: Path, root: Path) -> int:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    assert_cpu_only(config_device="cpu", source_paths=())
    install_cpu_robosuite_private_macros()
    imports = {}
    for name in ("gym", "robosuite", "bddl", "mujoco", "torch"):
        __import__(name)
        imports[name] = importlib.metadata.version(name)
    import torch

    imports["torch_cuda_available"] = bool(torch.cuda.is_available())
    install_official_libero_namespace(Path(config["code_root"]), Path(config["runtime_config_path"]))
    from libero.libero import benchmark, get_libero_path

    suite_counts = {}
    for suite_name, expected in config["expected_suite_counts"].items():
        suite = benchmark.get_benchmark(suite_name)(task_order_index=0)
        suite_counts[suite_name] = int(suite.n_tasks)
        if suite.n_tasks != int(expected):
            raise RuntimeError(f"unexpected suite count for {suite_name}: {suite.n_tasks}")
    suite = benchmark.get_benchmark(config["suite"])(task_order_index=0)
    task = suite.get_task(int(config["task_id"]))
    bddl_path = Path(get_libero_path("bddl_files")) / task.problem_folder / task.bddl_file
    init_path = Path(get_libero_path("init_states")) / task.problem_folder / task.init_states_file
    bddl_text = bddl_path.read_text(encoding="utf-8")
    init_states = torch.load(init_path, map_location="cpu")
    init_array = np.asarray(init_states[int(config["episode_index"])], dtype=np.float64)
    adapter = LiberoProSimulationAdapter(
        LiberoProAdapterConfig(
            code_root=Path(config["code_root"]),
            data_root=Path(config["data_root"]),
            runtime_config_path=Path(config["runtime_config_path"]),
            benchmark_identity_path=root / config["benchmark_identity_path"],
            suite=config["suite"],
            task_id=int(config["task_id"]),
            episode_index=int(config["episode_index"]),
            seed=int(config["seed"]),
            observation_size=int(config["observation_size"]),
            settle_steps=int(config["settle_steps"]),
            renderer_offsamples=int(config["renderer_offsamples"]),
            control_mode=config["control_mode"],
        )
    )
    try:
        observation = adapter.reset()
        shapes = {key: list(np.asarray(value).shape) for key, value in observation.items()}
        result = {
            "status": PASS,
            "worker_python": sys.executable,
            "imports": imports,
            "official_benchmark_module": str(Path(benchmark.__file__).resolve()),
            "suite_task_counts": suite_counts,
            "bddl": {
                "path": str(bddl_path),
                "sha256": sha256_file(bddl_path),
                "nonempty": bool(bddl_text.strip()),
            },
            "init_state": {
                "path": str(init_path),
                "sha256": sha256_file(init_path),
                "table_length": len(init_states),
                "selected_finite": bool(np.isfinite(init_array).all()),
                "selected_shape": list(init_array.shape),
            },
            "environment": {
                "instantiated": True,
                "reset": True,
                "observation_finite": _finite_tree(observation),
                "observation_shapes": shapes,
                "instruction": adapter.task_instruction,
                "identity": adapter.environment_identity,
            },
            "policy_called": False,
            "candidate_generated": False,
            "paper_experiment_run": False,
        }
    finally:
        adapter.close()
    print(json.dumps(result, sort_keys=True))
    return 0


def _orchestrate(config_path: Path, report_path: Path, raw_path: Path) -> int:
    root = Path(__file__).resolve().parents[1]
    config = json.loads(config_path.read_text(encoding="utf-8"))
    assert_cpu_only(config_device="cpu", source_paths=(root / "c3g", root / "scripts"))
    if report_path.exists() or raw_path.exists():
        raise RuntimeError("runtime smoke output exists; refusing overwrite")
    environment = os.environ.copy()
    environment.update(config["cpu_environment"])
    environment["PYTHONPATH"] = str(root)
    command = [
        config["worker_python"],
        str(Path(__file__).resolve()),
        "--worker",
        "--config",
        str(config_path.resolve()),
    ]
    process = subprocess.run(command, capture_output=True, text=True, env=environment, cwd=root)
    raw = {
        "command": command,
        "returncode": process.returncode,
        "stdout": process.stdout,
        "stderr": process.stderr,
        "config_sha256": sha256_file(config_path),
    }
    raw_path.write_text(json.dumps(raw, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    lines = [line for line in process.stdout.splitlines() if line.strip().startswith("{")]
    if process.returncode == 0 and len(lines) == 1:
        report = json.loads(lines[0])
    else:
        report = {
            "status": FAIL,
            "reason": process.stderr.strip() or process.stdout.strip(),
            "worker_returncode": process.returncode,
            "policy_called": False,
            "candidate_generated": False,
            "paper_experiment_run": False,
        }
    report["config_sha256"] = sha256_file(config_path)
    report["raw_evidence_sha256"] = sha256_file(raw_path)
    canonical = dict(report)
    report["report_sha256"] = sha256_json(canonical)
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(report["status"])
    return 0 if report["status"] == PASS else 2


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--raw", type=Path)
    parser.add_argument("--worker", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.worker:
        return _worker(args.config, root)
    if args.report is None or args.raw is None:
        parser.error("--report and --raw are required for orchestration")
    return _orchestrate(args.config, args.report, args.raw)


if __name__ == "__main__":
    raise SystemExit(main())
