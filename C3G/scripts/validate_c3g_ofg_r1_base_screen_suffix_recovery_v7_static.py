#!/usr/bin/env python3
"""Independently validate OFG-R1 V7 environment recovery before runtime."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_ofg_r1_v1/t1_task_preregistration"
OLD_ROOT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_preflight_compatibility_v3"
V1_ROOT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_v1"
V2_ROOT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_runtime_repair_v2"
V4_ROOT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_suffix_recovery_v4"
V5_ROOT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_suffix_recovery_v5"
V6_ROOT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_suffix_recovery_v6"
NEW_ROOT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_suffix_recovery_v7"
AUTH = CONTROL / "OFG_BASE_SCREEN_SUFFIX_RECOVERY_V7_AUTHORIZATION.json"
RUNNER = ROOT / "scripts/run_c3g_ofg_r1_base_screen_suffix_recovery_v7.py"
V5_RUNNER = ROOT / "scripts/run_c3g_ofg_r1_base_screen_suffix_recovery_v5.py"
REPORT = CONTROL / "OFG_BASE_SCREEN_SUFFIX_RECOVERY_V7_STATIC_INDEPENDENT_VALIDATION_ATTEMPT2.json"


def atomic_json(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if REPORT.exists():
        raise SystemExit("OFG_SUFFIX_V7_STATIC_REPORT_NOT_FRESH")
    auth = json.loads(AUTH.read_text())
    registry_path = CONTROL / "OFG_TASK_REGISTRY.json"
    protocol_path = CONTROL / "OFG_BASE_SCREEN_PROTOCOL.json"
    order_path = CONTROL / "OFG_BASE_SCREEN_ORDER.jsonl"
    registry = json.loads(registry_path.read_text())
    protocol = json.loads(protocol_path.read_text())
    order = [json.loads(line) for line in order_path.read_text().splitlines() if line]
    tasks = {row["registry_id"]: row for row in registry["tasks"]}
    phase_rank = [(0 if row["task_role"] == "primary" else 1, int(row["task_rank"])) for row in order]
    task_local_ok = phase_rank == sorted(phase_rank)
    for registry_id in tasks:
        indices = [int(row["screen_order_index"]) for row in order if row["registry_id"] == registry_id]
        task_local_ok = task_local_ok and indices == list(range(len(indices)))
    by_parent = {f"{row['registry_id']}-E{int(row['episode_index']):02d}": row for row in order}
    published = []
    bad = []
    for directory in sorted((OLD_ROOT / "screened_parents").iterdir()):
        if not directory.is_dir() or directory.name.endswith(".tmp"):
            continue
        record = json.loads((directory / "parent_screen_record.json").read_text())
        manifest = json.loads((directory / "manifest.json").read_text())
        row = by_parent.get(record.get("parent_id"))
        files = {path.name: sha256_file(path) for path in directory.iterdir() if path.is_file() and path.name != "manifest.json"}
        ok = (
            record.get("status") == "COMPLETE" and record.get("registry_id") in tasks and row is not None
            and record.get("order_sha256") == row.get("order_sha256")
            and record.get("screen_order_index") == row.get("screen_order_index")
            and len(record.get("base_repeats", [])) == 2
            and record.get("candidate_execution") == 0 and record.get("candidate_outcome_read") == 0
            and manifest.get("status") == "COMPLETE" and manifest.get("parent_id") == directory.name
            and manifest.get("files_sha256") == files
        )
        published.append(record["parent_id"])
        if not ok:
            bad.append(directory.name)
    remaining = [f"{row['registry_id']}-E{int(row['episode_index']):02d}" for row in order if f"{row['registry_id']}-E{int(row['episode_index']):02d}" not in set(published)]
    source = RUNNER.read_text()
    v5_source = V5_RUNNER.read_text()
    checks = {
        "authorization_status_exact": auth.get("status") == "OFG_BASE_SCREEN_RUNTIME_REPAIR_V2_EXPLICITLY_AUTHORIZED_ONCE",
        "authorization_scope_exact": auth.get("repair_scope", "").startswith("restore only frozen V3 CPU rendering environment"),
        "runner_sha256_compatibility_exact": auth.get("runner_sha256") == "535ff5b9a13065ca35a5e2c2642abd8ead1a537db0cc15b340b9d9a2a508e7ee",
        "protocol_hash_exact": auth.get("protocol_sha256") == sha256_file(protocol_path),
        "registry_hash_exact": auth.get("task_registry_sha256") == sha256_file(registry_path),
        "order_hash_exact": auth.get("execution_order_sha256") == sha256_file(order_path),
        "task_local_order_exact": task_local_ok,
        "v1_v2_v3_v4_v5_v6_roots_preserved": all(path.is_dir() for path in (V1_ROOT, V2_ROOT, OLD_ROOT, V4_ROOT, V5_ROOT, V6_ROOT)),
        "published_parent_count_exact": len(published) == 59 and len(set(published)) == 59,
        "published_parent_identity_exact": not bad,
        "tmp_excluded": (OLD_ROOT / "screened_parents/OFG-PRIMARY-1-E09.tmp").is_dir() and "OFG-PRIMARY-1-E09.tmp" not in published,
        "first_remaining_exact": bool(remaining) and remaining[0] == "OFG-PRIMARY-1-E09",
        "new_root_fresh": not NEW_ROOT.exists(),
        "v5_task_local_fix_preserved": "OFG_SUFFIX_V5_TASK_LOCAL_ORDER_MISMATCH" in v5_source and "task_phase_rank_sequence" in v5_source,
        "render_environment_exact": all(token in source for token in ("MUJOCO_GL", "PYOPENGL_PLATFORM", "LIBGL_ALWAYS_SOFTWARE", "CUDA_VISIBLE_DEVICES")),
        "cleanup_guard_exact": "close_client = getattr(client, \\\"close\\\", None)" in source and "if callable(close_client)" in source,
        "candidate_forbidden": auth.get("candidate_execution_authorized") is False and auth.get("candidate_outcome_read_authorized") is False,
        "formal_forbidden": auth.get("b3_formal_authorized") is False and auth.get("oeta_formal_authorized") is False,
        "automatic_retry_false": auth.get("automatic_retry") is False and protocol.get("automatic_retry") is False,
        "v7_runner_hash_exact": auth.get("suffix_runner_sha256") == sha256_file(RUNNER),
        "v7_validator_hash_exact": auth.get("suffix_static_validator_sha256") == sha256_file(Path(__file__)),
    }
    passed = sum(checks.values())
    value = {
        "schema_version": "c3g_ofg_r1_base_screen_suffix_recovery_v7_static_validation_v1",
        "status": "OFG_SUFFIX_V7_STATIC_PASS_EXECUTION_READY" if passed == len(checks) else "OFG_SUFFIX_V7_STATIC_FAIL_CLOSED",
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "published_parent_count": len(published),
        "remaining_count": len(remaining),
        "first_remaining": remaining[0] if remaining else None,
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_requests": 0,
        "candidate_executions": 0,
        "candidate_outcome_reads": 0,
        "formal_branches": 0,
        "automatic_retry": False,
    }
    atomic_json(REPORT, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
