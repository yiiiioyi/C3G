#!/usr/bin/env python3
"""Verify the pinned LIBERO-PRO checkout without modifying the active environment."""

from __future__ import annotations

import argparse
import importlib.machinery
import json
import os
import subprocess
import sys
import types
from pathlib import Path

from c3g.benchmarks.libero_pro_installation import (
    REQUIRED_SUITES,
    build_benchmark_identity,
    build_installation_audit,
    render_installation_markdown,
    validate_installation_audit,
    write_runtime_config,
)
from c3g.utils.cpu_guard import assert_cpu_only
from c3g.utils.logging import atomic_write_json


def _bootstrap_check(code_root: Path, data_root: Path, runtime_config_root: Path) -> int:
    assert_cpu_only(config_device="cpu", source_paths=(Path(__file__),))
    config_path = write_runtime_config(runtime_config_root, code_root, data_root)
    os.environ["LIBERO_CONFIG_PATH"] = str(config_path.parent)
    if any(name == "libero" or name.startswith("libero.") for name in sys.modules):
        raise RuntimeError("refusing mixed LIBERO module state")

    namespace = types.ModuleType("libero")
    namespace.__package__ = "libero"
    namespace.__path__ = [str(code_root / "libero")]
    namespace.__spec__ = importlib.machinery.ModuleSpec("libero", loader=None, is_package=True)
    namespace.__spec__.submodule_search_locations = namespace.__path__
    sys.modules["libero"] = namespace

    from libero.libero import benchmark  # type: ignore[import-not-found]

    suite_counts = {}
    for suite in REQUIRED_SUITES:
        suite_type = benchmark.get_benchmark(suite)
        suite_value = suite_type(task_order_index=0)
        suite_counts[suite] = int(suite_value.n_tasks)
        if suite_value.n_tasks != 10:
            raise RuntimeError(f"unexpected {suite} task count: {suite_value.n_tasks}")
    result = {
        "status": "OFFICIAL_SOURCE_BOOTSTRAP_PASS",
        "benchmark_module": str(Path(benchmark.__file__).resolve()),
        "suite_task_counts": suite_counts,
        "runtime_config_path": str(config_path),
        "simulation_run": False,
    }
    print(json.dumps(result, sort_keys=True))
    return 0


def _run_bootstrap(code_root: Path, data_root: Path, runtime_config_root: Path) -> dict:
    environment = os.environ.copy()
    environment.update(
        {
            "CUDA_VISIBLE_DEVICES": "",
            "C3G_DEVICE": "cpu",
            "OMP_NUM_THREADS": "4",
            "MKL_NUM_THREADS": "4",
        }
    )
    result = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).resolve()),
            "--bootstrap-check",
            "--code-root",
            str(code_root),
            "--data-root",
            str(data_root),
            "--runtime-config-root",
            str(runtime_config_root),
        ],
        check=True,
        capture_output=True,
        text=True,
        env=environment,
    )
    lines = [line for line in result.stdout.splitlines() if line.strip().startswith("{")]
    if len(lines) != 1:
        raise RuntimeError(f"unexpected bootstrap output: {result.stdout!r}")
    return json.loads(lines[0])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--code-root", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--runtime-config-root", type=Path, required=True)
    parser.add_argument("--json-output", type=Path, default=Path("LIBERO_PRO_INSTALLATION_AUDIT.json"))
    parser.add_argument("--identity-output", type=Path, default=Path("LIBERO_PRO_BENCHMARK_IDENTITY.json"))
    parser.add_argument("--markdown-output", type=Path, default=Path("LIBERO_PRO_INSTALLATION_AUDIT.md"))
    parser.add_argument("--bootstrap-check", action="store_true")
    args = parser.parse_args()
    if args.bootstrap_check:
        return _bootstrap_check(args.code_root, args.data_root, args.runtime_config_root)

    assert_cpu_only(config_device="cpu", source_paths=(Path(__file__),))
    bootstrap = _run_bootstrap(args.code_root, args.data_root, args.runtime_config_root)
    audit = build_installation_audit(
        code_root=args.code_root,
        data_root=args.data_root,
        runtime_config_root=args.runtime_config_root,
        bootstrap_result=bootstrap,
    )
    validate_installation_audit(audit)
    identity = build_benchmark_identity(audit)
    atomic_write_json(args.json_output, audit)
    atomic_write_json(args.identity_output, identity)
    args.markdown_output.write_text(render_installation_markdown(audit, identity), encoding="utf-8")
    print(audit["status"])
    print(audit["audit_sha256"])
    print(identity["identity_sha256"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
