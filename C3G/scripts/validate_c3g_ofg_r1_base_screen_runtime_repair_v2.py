#!/usr/bin/env python3
"""Validate a completed OFG-R1 Base-screen V2 run without importing its runner."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
BASE_VALIDATOR = ROOT / "scripts/validate_c3g_ofg_r1_base_screen.py"
BASE_VALIDATOR_SHA256 = "ec5c7878dcfc87f66c83188920ad5c8bab6d1a590e2ba1c841b8366a3642ff0f"
AUTHORIZATION_V1 = 'OFG_BASE_SCREEN_EXECUTION_AUTHORIZATION.json'
AUTHORIZATION_V2 = 'OFG_BASE_SCREEN_RUNTIME_REPAIR_V2_AUTHORIZATION.json'


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_json(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def transformed_validator_source() -> str:
    if sha256_file(BASE_VALIDATOR) != BASE_VALIDATOR_SHA256:
        raise SystemExit("OFG_BASE_SCREEN_V1_VALIDATOR_IDENTITY_MISMATCH")
    source = BASE_VALIDATOR.read_text()
    if source.count(AUTHORIZATION_V1) != 1:
        raise SystemExit("OFG_BASE_SCREEN_V2_VALIDATOR_TARGET_NOT_UNIQUE")
    return source.replace(AUTHORIZATION_V1, AUTHORIZATION_V2)


def requested_run_root() -> Path:
    if "--run-root" not in sys.argv:
        raise SystemExit("OFG_BASE_SCREEN_V2_VALIDATOR_RUN_ROOT_REQUIRED")
    index = sys.argv.index("--run-root")
    if index + 1 >= len(sys.argv):
        raise SystemExit("OFG_BASE_SCREEN_V2_VALIDATOR_RUN_ROOT_REQUIRED")
    return Path(sys.argv[index + 1]).resolve()


def validate_parent_epoch_semantics(run_root: Path) -> bool:
    report_path = run_root / "OFG_BASE_SCREEN_RUNTIME_REPAIR_V2_SEMANTIC_VALIDATION.json"
    if report_path.exists():
        raise SystemExit("OFG_BASE_SCREEN_V2_SEMANTIC_VALIDATION_NOT_FRESH")
    parent_directories = sorted(
        path for path in (run_root / "screened_parents").iterdir()
        if path.is_dir() and not path.name.endswith(".tmp")
    )
    rows = []
    for directory in parent_directories:
        record = json.loads((directory / "parent_screen_record.json").read_text())
        with np.load(directory / "parent_closure.npz", allow_pickle=False) as closure:
            timestep = int(np.asarray(closure["wrapper/timestep"]).reshape(-1)[0])
        rows.append(
            {
                "parent_id": record["parent_id"],
                "closure_parent_timestep": timestep,
                "record_remaining_horizon": int(record["remaining_horizon"]),
                "expected_remaining_horizon": 400 - timestep,
                "exact": timestep == 10 and int(record["remaining_horizon"]) == 400 - timestep,
            }
        )
    checks = {
        "no_incomplete_parent_directory": not any(
            path.is_dir() and path.name.endswith(".tmp")
            for path in (run_root / "screened_parents").iterdir()
        ),
        "all_published_parents_checked": len(rows) > 0 and len(rows) == len(parent_directories),
        "closure_parent_epoch_timestep_10": all(row["closure_parent_timestep"] == 10 for row in rows),
        "remaining_horizon_exactly_390": all(row["record_remaining_horizon"] == 390 for row in rows),
        "closure_derived_remaining_horizon_exact": all(row["exact"] for row in rows),
    }
    passed = sum(checks.values())
    report = {
        "schema_version": "c3g_ofg_r1_base_screen_runtime_repair_v2_semantic_validation_v1",
        "status": "OFG_BASE_SCREEN_RUNTIME_REPAIR_V2_SEMANTIC_PASS" if passed == len(checks) else "OFG_BASE_SCREEN_RUNTIME_REPAIR_V2_SEMANTIC_FAIL_CLOSED",
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "published_parent_count": len(rows),
        "parent_epoch_rows": rows,
        "imports_runner": False,
        "candidate_executions": 0,
        "formal_branches": 0,
    }
    atomic_json(report_path, report)
    print(json.dumps(report, sort_keys=True))
    return passed == len(checks)


def main() -> int:
    run_root = requested_run_root()
    namespace = {
        "__file__": str(Path(__file__).resolve()),
        "__name__": "c3g_ofg_r1_base_screen_v2_validator_impl",
        "__package__": None,
    }
    exec(compile(transformed_validator_source(), str(Path(__file__).resolve()), "exec"), namespace)
    base_result = int(namespace["main"]())
    if base_result != 0:
        return base_result
    return 0 if validate_parent_epoch_semantics(run_root) else 1


if __name__ == "__main__":
    raise SystemExit(main())
