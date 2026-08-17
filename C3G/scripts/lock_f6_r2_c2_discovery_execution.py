#!/usr/bin/env python3
"""Freeze C2 discovery execution/validator sources before the first new outcome."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"


def f(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024): digest.update(chunk)
    return digest.hexdigest()


def h(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def main() -> None:
    final, temporary = OUT / "F6_R2_C2_DISCOVERY_EXECUTION_LOCK.json", OUT / ".F6_R2_C2_DISCOVERY_EXECUTION_LOCK.json.tmp"
    if final.exists() or temporary.exists(): raise RuntimeError("discovery execution lock path must be fresh")
    route = json.loads((OUT / "F6_R2_C2_EXECUTION_ROUTE.json").read_text())
    forbidden = ("c2_world_branch_rows.jsonl", "c2_residual_branch_rows.jsonl", "discovery_aggregate.json")
    if route["status"] != "F6_R2_C2_WORLD_RESIDUAL_AUTHORIZED_NOT_RUN" or route["execution_order"] != ["WORLD_FRAME_GEOMETRY_K8", "OLD_TEMPORAL_RESIDUAL_K8"]:
        raise RuntimeError("C2 execution route is not authorized")
    if any((OUT / name).exists() for name in forbidden) or any((OUT / f"branches/{slug}").exists() for slug in ("world", "residual")):
        raise RuntimeError("C2 discovery output paths are not fresh")
    cpu = {key: os.environ.get(key) for key in ("CUDA_VISIBLE_DEVICES", "C3G_DEVICE", "OMP_NUM_THREADS", "MKL_NUM_THREADS")}
    if cpu != {"CUDA_VISIBLE_DEVICES": "", "C3G_DEVICE": "cpu", "OMP_NUM_THREADS": "4", "MKL_NUM_THREADS": "4"}:
        raise RuntimeError("CPU environment is not exact")
    sources = ("c3g/experiments/f6_r2_execution.py", "scripts/run_f6_r2_phase.py", "scripts/launch_f6_r2_c2_versioned.py", "scripts/validate_f6_r2_c2_discovery.py")
    lock = {
        "schema_version": "c3g_f6_r2_c2_discovery_execution_lock_v1", "status": "F6_R2_C2_DISCOVERY_EXECUTION_AUTHORIZED_NOT_RUN",
        "created_at_utc": datetime.now(timezone.utc).isoformat(), "source_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "source_sha256": {name: f(ROOT / name) for name in sources}, "t0_execution_route_sha256": f(OUT / "F6_R2_C2_EXECUTION_ROUTE.json"),
        "protocol_revision_sha256": f(OUT / "c2_outcome_blind_protocol_revision_recovery_attempt_2/F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION_RECOVERY_ATTEMPT_2.json"),
        "mapping_sha256": f(OUT / "candidate_family_mapping.jsonl"), "execution_order": ["WORLD_FRAME_GEOMETRY_K8", "OLD_TEMPORAL_RESIDUAL_K8"],
        "inventory": {"world": {"formal": 144, "new": 126, "reuse": 18, "executed": 0}, "old_residual": {"formal": 144, "new": 126, "reuse": 18, "executed": 0}},
        "cpu_environment": cpu, "execution_boundaries": {"simulator_resets": 0, "environment_steps": 0, "provider_requests": 0, "world_branches": 0, "old_residual_branches": 0, "calibration_branches": 0, "locked_geometry_branches": 0, "critic_training": 0, "selector_training": 0},
        "automatic_retry": False,
    }
    lock["lock_sha256"] = h(lock)
    temporary.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n", encoding="utf-8"); temporary.replace(final)
    print(lock["status"], lock["lock_sha256"])


if __name__ == "__main__": main()
