#!/usr/bin/env python3
"""Versioned, read-only lock of the World launcher cleanup failure scene."""

from __future__ import annotations

import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
FAILED = OUT / "c2_versioned_launcher_runs/.world-recovery-v2-20260720.failed"
NAME = "c2_world_launcher_failure_lock_v1"
EXPECTED = {"launcher.json": "b97defa60fe5c4555a646daf50f848b159f6e909a91de705237db2c121965fd7", "stdout.log": "081c3896f552193d48e8a0e9534ae75df6a48c9e4493d52e6481cdda8e16360c", "stderr.log": "1e6a3495700e88d6bb4d876b69db5162e243ea955d0d045ee010a176f1a3be73"}


def f(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024): digest.update(chunk)
    return digest.hexdigest()


def h(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def main() -> None:
    final, temporary = OUT / NAME, OUT / f".{NAME}.tmp"
    if final.exists() or temporary.exists(): raise RuntimeError("failure-scene lock path must be fresh")
    launcher = json.loads((FAILED / "launcher.json").read_text()); completion = json.loads((OUT / "c2_world_completion.json").read_text()); supervisor = json.loads((OUT / "c2_world_then_residual_supervisor_v1/state.json").read_text())
    if any(f(FAILED / name) != value for name, value in EXPECTED.items()): raise RuntimeError("launcher scene drift")
    stdout, stderr = (FAILED / "stdout.log").read_text(), (FAILED / "stderr.log").read_text()
    stdout_lines = [line for line in stdout.splitlines() if line.strip()]; allowed = ("[robosuite WARNING]", "Local assets not found.", "Assets already downloaded at ")
    if not stdout_lines or stdout_lines[-1] != "F6_R2_C2_WORLD_COMPLETE" or not all(line.startswith(allowed) for line in stdout_lines[:-1]): raise RuntimeError("Python output signature drift")
    if stderr.strip().splitlines() != ["/usr/bin/xvfb-run: line 186: kill: (2098543) - No such process"]: raise RuntimeError("cleanup warning is not exact")
    world_files = sorted(path for path in (OUT / "branches/world").rglob("*") if path.is_file())
    tree_rows = [{"path": path.relative_to(OUT / "branches/world").as_posix(), "sha256": f(path)} for path in world_files]
    max_final_mtime = max(path.stat().st_mtime for path in world_files)
    report_mtime = max((OUT / "c2_world_branch_rows.jsonl").stat().st_mtime, (OUT / "c2_world_completion.json").stat().st_mtime)
    cleanup_mtime = (FAILED / "stderr.log").stat().st_mtime
    if not (max_final_mtime < report_mtime < cleanup_mtime): raise RuntimeError("publication/cleanup timeline is not ordered")
    registration = json.loads((ROOT / "configs/external_policy_identity.json").read_text())
    with urllib.request.urlopen(registration["base_url"] + registration["health_path"], timeout=10) as response: health = json.loads(response.read())
    with urllib.request.urlopen(registration["base_url"] + registration["identity_path"], timeout=10) as response: identity = json.loads(response.read())
    if health.get("status") != "healthy" or h(identity) != registration["identity_response_sha256"]: raise RuntimeError("service identity drift")
    sources = ("scripts/supervise_f6_r2_c2_world_then_residual.py", "scripts/recompute_f6_r2_c2_world_acceptance.py", "scripts/validate_f6_r2_c2_supervisor_repair.py", "scripts/validate_f6_r2_c2_world_completion_acceptance_v2.py", "scripts/audit_f6_r2_c2_world_completion_acceptance.py", "tests/test_f6_r2_c2_world_completion_acceptance.py")
    lock = {
        "schema_version": "c3g_f6_r2_c2_world_launcher_failure_lock_v1", "status": "F6_R2_C2_WORLD_LAUNCHER_FAILURE_SCENE_LOCKED",
        "created_at_utc": datetime.now(timezone.utc).isoformat(), "provisional_classification": "UNRESOLVED_LAUNCHER_FAILURE",
        "allowed_final_classifications": ["KNOWN_XVFB_CLEANUP_FALSE_FAILURE", "REAL_WORLD_EXECUTION_FAILURE", "WORLD_RESULT_INCOMPLETE", "WORLD_RESULT_INTEGRITY_FAILURE", "UNRESOLVED_LAUNCHER_FAILURE"],
        "launcher": {"exact_command": launcher["exact_command"], "exit_code": launcher["exit_code"], "pid": launcher["process_pid"], "started_at_utc": launcher["started_at_utc"], "ended_at_utc": launcher["ended_at_utc"], "completed_branch_count": launcher["completed_branch_count"], "files_sha256": EXPECTED, "temporary_final_inventory": {"before": launcher["path_inventory_before"], "after": launcher["path_inventory_after"]}},
        "python_runner": {"final_status_line": stdout_lines[-1], "traceback_present": "Traceback" in stdout + stderr, "atomic_completion_file": "c2_world_completion.json", "completion_sha256": f(OUT / "c2_world_completion.json"), "branch_rows_sha256": f(OUT / "c2_world_branch_rows.jsonl")},
        "xvfb_cleanup_warning": stderr.strip(), "supervisor_stop_route": supervisor, "supervisor_state_sha256": f(OUT / "c2_world_then_residual_supervisor_v1/state.json"),
        "world_branch_tree": {"file_count": len(world_files), "tree_sha256": h(tree_rows), "final_branch_count": sum(path.name == "branch_summary.json" for path in world_files), "maximum_file_mtime_utc": datetime.fromtimestamp(max_final_mtime, timezone.utc).isoformat()},
        "publication_timeline": {"world_report_completed_at_utc": completion["completed_at_utc"], "report_maximum_mtime_utc": datetime.fromtimestamp(report_mtime, timezone.utc).isoformat(), "cleanup_warning_mtime_utc": datetime.fromtimestamp(cleanup_mtime, timezone.utc).isoformat(), "all_final_outputs_before_cleanup": True},
        "service": {"pid": health["pid"], "identity_sha256": h(identity), "policy_loaded": health["policy_loaded"], "protocol": health["policy_protocol_version"], "service_started_by_c3g": health["service_started_by_c3g"]},
        "source_sha256": {name: f(ROOT / name) for name in sources}, "execution_boundary": {"world_rerun": 0, "new_world_branches": 0, "old_residual": 0, "calibration": 0, "locked_geometry": 0, "critic": 0, "selector": 0, "generator_tuning": 0}, "automatic_retry": False,
    }
    lock["lock_sha256"] = h(lock)
    temporary.mkdir(parents=True)
    (temporary / "F6_R2_C2_WORLD_LAUNCHER_FAILURE_LOCK.json").write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")
    (temporary / "F6_R2_C2_WORLD_LAUNCHER_FAILURE_LOCK.md").write_text("# World launcher failure scene\n\nThe original exit-1, stdout, stderr, Supervisor stop route, World tree, service identity, and publication timeline are preserved. Classification remains unresolved until independent recomputation.\n")
    files = {path.name: f(path) for path in sorted(temporary.iterdir())}; manifest = {"schema_version": "c3g_f6_r2_c2_world_launcher_failure_lock_manifest_v1", "status": lock["status"], "files_sha256": files, "automatic_retry": False}; manifest["manifest_sha256"] = h(manifest)
    (temporary / "F6_R2_C2_WORLD_LAUNCHER_FAILURE_LOCK_MANIFEST.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n"); temporary.replace(final)
    print(lock["status"], lock["lock_sha256"])


if __name__ == "__main__": main()
