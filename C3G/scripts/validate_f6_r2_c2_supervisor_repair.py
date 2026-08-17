#!/usr/bin/env python3
"""Versioned validation of the narrowly scoped Supervisor cleanup repair."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
NAME = "c2_world_supervisor_repair_validation_v1"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def main() -> None:
    final, temporary = OUT / NAME, OUT / f".{NAME}.tmp"
    if final.exists() or temporary.exists():
        raise RuntimeError("repair validation path must be fresh")
    spec = importlib.util.spec_from_file_location("world_supervisor", ROOT / "scripts/supervise_f6_r2_c2_world_then_residual.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    completion = {"status": "F6_R2_C2_WORLD_COMPLETE", "formal_branch_rows": 144, "preserved_prefix_rows": 3, "rerun_prefix_rows": 0}
    baseline = dict(wrapper_exit_code=1, stdout="[robosuite WARNING] warning\nF6_R2_C2_WORLD_COMPLETE\n", stderr="/usr/bin/xvfb-run: line 186: kill: (1) - No such process\n", completion=completion, branch_count=144, manifest_exact=True, final_output_tmp_contamination=False, service_identity_exact=True, independent_validator_pass=True, publication_completed_at=10.0, wrapper_cleanup_observed_at=11.0, wrapper_exited_during_workload=False)
    cases = [
        ("known_cleanup", {}, True),
        ("python_failure", {"stdout": "Traceback: failure\n"}, False),
        ("branch_143", {"branch_count": 143}, False),
        ("manifest_mismatch", {"manifest_exact": False}, False),
        ("tmp_contamination", {"final_output_tmp_contamination": True}, False),
        ("unknown_stderr", {"stderr": "unknown wrapper failure\n"}, False),
        ("service_drift", {"service_identity_exact": False}, False),
        ("cleanup_mid_workload", {"publication_completed_at": 12.0, "wrapper_cleanup_observed_at": 11.0, "wrapper_exited_during_workload": True}, False),
        ("wrapper_zero", {"wrapper_exit_code": 0, "stderr": "", "wrapper_cleanup_observed_at": 10.0}, True),
        ("validator_failure", {"independent_validator_pass": False}, False),
    ]
    results = []
    for name, overrides, expected in cases:
        values = {**baseline, **overrides}
        result = module.classify_family_completion(**values)
        results.append({"case": name, "expected_accepted": expected, "actual_accepted": result["accepted"], "pass": result["accepted"] is expected, "states": result})
    lock = json.loads((OUT / "c2_world_launcher_failure_lock_v1/F6_R2_C2_WORLD_LAUNCHER_FAILURE_LOCK.json").read_text())
    actual_completion = json.loads((OUT / "c2_world_completion.json").read_text())
    failed = OUT / "c2_versioned_launcher_runs/.world-recovery-v2-20260720.failed"
    actual = module.classify_family_completion(
        wrapper_exit_code=1, stdout=(failed / "stdout.log").read_text(), stderr=(failed / "stderr.log").read_text(), completion=actual_completion,
        branch_count=144, manifest_exact=True, final_output_tmp_contamination=False, service_identity_exact=True, independent_validator_pass=True,
        publication_completed_at=(OUT / "c2_world_completion.json").stat().st_mtime, wrapper_cleanup_observed_at=(failed / "stderr.log").stat().st_mtime,
    )
    source_hash_exact = lock["source_sha256"]["scripts/supervise_f6_r2_c2_world_then_residual.py"] == digest(ROOT / "scripts/supervise_f6_r2_c2_world_then_residual.py")
    checks = {
        "ten_synthetic_cases_present": len(results) == 10,
        "ten_synthetic_cases_pass": all(row["pass"] for row in results),
        "actual_known_cleanup_accepted": actual["accepted"] and actual["wrapper_cleanup_exit"] == "KNOWN_XVFB_ALREADY_EXITED_PID_WARNING",
        "three_states_are_separate": all(key in actual for key in ("python_runner_exit", "scientific_publication_status", "wrapper_cleanup_exit")),
        "supervisor_source_matches_failure_lock": source_hash_exact,
        "old_residual_not_run": not (OUT / "c2_residual_completion.json").exists(),
    }
    status = "F6_R2_C2_SUPERVISOR_REPAIR_VALIDATION_PASS" if all(checks.values()) else "F6_R2_C2_SUPERVISOR_REPAIR_VALIDATION_FAIL"
    report = {"schema_version": "c3g_f6_r2_c2_supervisor_repair_validation_v1", "status": status, "created_at_utc": datetime.now(timezone.utc).isoformat(), "checks": checks, "passed_check_count": sum(checks.values()), "total_check_count": len(checks), "synthetic_cases": results, "actual_failure_classification": actual, "execution_boundary": {"world_rerun": 0, "new_world_branches": 0, "old_residual": 0, "calibration": 0, "locked_geometry": 0, "critic": 0, "selector": 0, "generator_tuning": 0}}
    report["validation_sha256"] = canonical(report)
    temporary.mkdir(parents=True)
    (temporary / "F6_R2_C2_SUPERVISOR_REPAIR_VALIDATION.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    (temporary / "F6_R2_C2_SUPERVISOR_REPAIR_VALIDATION.md").write_text(f"# Supervisor repair validation\n\nStatus: `{status}`. Synthetic cases: {sum(row['pass'] for row in results)}/10.\n")
    files = {path.name: digest(path) for path in sorted(temporary.iterdir())}
    manifest = {"schema_version": "c3g_f6_r2_c2_supervisor_repair_validation_manifest_v1", "status": status, "files_sha256": files}
    manifest["manifest_sha256"] = canonical(manifest)
    (temporary / "F6_R2_C2_SUPERVISOR_REPAIR_VALIDATION_MANIFEST.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    temporary.replace(final)
    print(status, f"{sum(row['pass'] for row in results)}/10")
    if not all(checks.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
