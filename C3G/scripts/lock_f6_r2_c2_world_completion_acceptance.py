#!/usr/bin/env python3
"""Lock the exact World-complete / xvfb-cleanup-exit-1 scene."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
FAILED = OUT / "c2_versioned_launcher_runs/.world-recovery-v2-20260720.failed"


def f(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024): digest.update(chunk)
    return digest.hexdigest()


def h(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def main() -> None:
    final, temporary = OUT / "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_LOCK.json", OUT / ".F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_LOCK.json.tmp"
    if final.exists() or temporary.exists(): raise RuntimeError("World acceptance lock path must be fresh")
    launcher = json.loads((FAILED / "launcher.json").read_text()); completion = json.loads((OUT / "c2_world_completion.json").read_text())
    stdout = (FAILED / "stdout.log").read_text(); stderr = (FAILED / "stderr.log").read_text()
    stdout_lines = [line for line in stdout.splitlines() if line.strip()]
    allowed_prefixes = ("[robosuite WARNING]", "Local assets not found.", "Assets already downloaded at ")
    stdout_exact = bool(stdout_lines) and stdout_lines[-1] == "F6_R2_C2_WORLD_COMPLETE" and all(line.startswith(allowed_prefixes) for line in stdout_lines[:-1])
    if launcher["exit_code"] != 1 or launcher["completed_branch_count"] != 144 or not stdout_exact: raise RuntimeError("launcher completion scene mismatch")
    if "kill:" not in stderr or "No such process" not in stderr or any(token in stdout + stderr for token in ("Traceback", "ValueError", "RuntimeError")): raise RuntimeError("stderr is not cleanup-only")
    if completion["status"] != "F6_R2_C2_WORLD_COMPLETE" or completion["formal_branch_rows"] != 144 or completion["preserved_prefix_rows"] != 3 or completion["rerun_prefix_rows"] != 0: raise RuntimeError("World completion mismatch")
    if (OUT / "branches/residual").exists() or (OUT / "c2_residual_branch_rows.jsonl").exists(): raise RuntimeError("Old Residual must remain absent")
    sources = ("scripts/supervise_f6_r2_c2_world_then_residual.py", "scripts/validate_f6_r2_c2_world_completion_acceptance.py", "tests/test_f6_r2_c2_world_completion_acceptance.py")
    lock = {
        "schema_version": "c3g_f6_r2_c2_world_completion_acceptance_lock_v1", "status": "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_LOCKED_VALIDATION_PENDING",
        "created_at_utc": datetime.now(timezone.utc).isoformat(), "authorization": "F6-R2-C2 World completion acceptance recovery",
        "world_completion_sha256": f(OUT / "c2_world_completion.json"), "world_branch_rows_sha256": f(OUT / "c2_world_branch_rows.jsonl"),
        "launcher_scene_sha256": {"launcher.json": f(FAILED / "launcher.json"), "stdout.log": f(FAILED / "stdout.log"), "stderr.log": f(FAILED / "stderr.log")},
        "recovery_attempt_2_lock_sha256": f(OUT / "F6_R2_C2_WORLD_RECOVERY_ATTEMPT_2_LOCK.json"), "attempt_1_failure_lock_sha256": f(OUT / "F6_R2_C2_WORLD_ATTEMPT_1_FAILURE_LOCK.json"),
        "source_sha256": {name: f(ROOT / name) for name in sources},
        "accepted_signature": {"launcher_exit_code": 1, "python_final_status_line": "F6_R2_C2_WORLD_COMPLETE", "allowed_stdout_prefixes": list(allowed_prefixes), "completed_branch_count": 144, "cleanup_only": True},
        "execution_boundary": {"world_rerun": 0, "old_residual": 0, "calibration": 0, "locked_geometry": 0, "critic": 0, "selector": 0}, "automatic_retry": False,
    }
    lock["lock_sha256"] = h(lock)
    temporary.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n"); temporary.replace(final)
    print(lock["status"], lock["lock_sha256"])


if __name__ == "__main__": main()
