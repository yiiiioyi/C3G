#!/usr/bin/env python3
"""Orchestrate the F1-R1 T4 restore gate from main into the isolated worker."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path

from c3g.utils.cpu_guard import assert_cpu_only
from c3g.utils.hashing import sha256_file


ALLOWED = {
    "LIBERO_PRO_REAL_RESTORE_PASS",
    "LIBERO_PRO_REAL_RESTORE_FAIL",
    "BENCHMARK_INCOMPATIBLE_CONFIRMED",
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--worker-python", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--raw-output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    assert_cpu_only(config_device="cpu", source_paths=(root / "c3g", root / "scripts"))
    if args.output_dir.exists() or args.raw_output.exists():
        raise RuntimeError("F1-R1 T4 output exists; refusing overwrite")
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(root)
    command = [
        str(args.worker_python),
        str(root / "scripts/run_libero_pro_restore_audit.py"),
        "--config",
        str(args.config.resolve()),
        "--tasks",
        "1",
        "--parents",
        "2",
        "--actions",
        "2",
        "--repeats",
        "3",
        "--output-dir",
        str(args.output_dir.resolve()),
    ]
    process = subprocess.run(command, capture_output=True, text=True, cwd=root, env=environment)
    raw = {
        "command": command,
        "returncode": process.returncode,
        "stdout": process.stdout,
        "stderr": process.stderr,
        "config_sha256": sha256_file(args.config),
        "worker_python": str(args.worker_python),
    }
    args.raw_output.write_text(json.dumps(raw, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report_path = args.output_dir / "LIBERO_PRO_RESTORE_REPORT.json"
    if not report_path.is_file():
        print("PIPELINE_BLOCKED")
        return 3
    report = json.loads(report_path.read_text(encoding="utf-8"))
    status = report.get("status")
    if status not in ALLOWED:
        raise RuntimeError(f"worker emitted unregistered restore status: {status!r}")
    print(status)
    expected_code = 0 if status == "LIBERO_PRO_REAL_RESTORE_PASS" else 2
    if process.returncode != expected_code:
        raise RuntimeError(
            f"worker return code {process.returncode} differs from status {status}"
        )
    return expected_code


if __name__ == "__main__":
    raise SystemExit(main())
