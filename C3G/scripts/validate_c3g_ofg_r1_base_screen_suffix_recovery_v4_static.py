#!/usr/bin/env python3
"""Independently validate the OFG-R1 suffix-only recovery before runtime."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_ofg_r1_v1/t1_task_preregistration"
OLD_ROOT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_preflight_compatibility_v3"
NEW_ROOT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_suffix_recovery_v4"
AUTH = CONTROL / "OFG_BASE_SCREEN_SUFFIX_RECOVERY_V4_AUTHORIZATION.json"
RUNNER = ROOT / "scripts/run_c3g_ofg_r1_base_screen_suffix_recovery_v4.py"
REPORT = CONTROL / "OFG_BASE_SCREEN_SUFFIX_RECOVERY_V4_STATIC_INDEPENDENT_VALIDATION_ATTEMPT2.json"


def atomic_json(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if REPORT.exists():
        raise SystemExit("OFG_SUFFIX_V4_STATIC_REPORT_NOT_FRESH")
    authorization = json.loads(AUTH.read_text())
    registry_path = CONTROL / "OFG_TASK_REGISTRY.json"
    protocol_path = CONTROL / "OFG_BASE_SCREEN_PROTOCOL.json"
    order_path = CONTROL / "OFG_BASE_SCREEN_ORDER.jsonl"
    registry = json.loads(registry_path.read_text())
    protocol = json.loads(protocol_path.read_text())
    order = [json.loads(line) for line in order_path.read_text().splitlines() if line]
    task_ids = {row["registry_id"] for row in registry["tasks"]}
    published = []
    bad = []
    by_parent = {
        f"{row['registry_id']}-E{int(row['episode_index']):02d}": row for row in order
    }
    for directory in sorted((OLD_ROOT / "screened_parents").iterdir()):
        if not directory.is_dir() or directory.name.endswith(".tmp"):
            continue
        record = json.loads((directory / "parent_screen_record.json").read_text())
        manifest = json.loads((directory / "manifest.json").read_text())
        row = by_parent.get(record.get("parent_id"))
        files = {
            path.name: sha256_file(path)
            for path in directory.iterdir()
            if path.is_file() and path.name != "manifest.json"
        }
        ok = (
            record.get("status") == "COMPLETE"
            and record.get("registry_id") in task_ids
            and row is not None
            and record.get("order_sha256") == row.get("order_sha256")
            and record.get("screen_order_index") == row.get("screen_order_index")
            and len(record.get("base_repeats", [])) == 2
            and record.get("candidate_execution") == 0
            and record.get("candidate_outcome_read") == 0
            and manifest.get("status") == "COMPLETE"
            and manifest.get("parent_id") == directory.name
            and manifest.get("files_sha256") == files
        )
        published.append(record["parent_id"])
        if not ok:
            bad.append(directory.name)
    remaining = [
        f"{row['registry_id']}-E{int(row['episode_index']):02d}"
        for row in order
        if f"{row['registry_id']}-E{int(row['episode_index']):02d}" not in set(published)
    ]
    checks = {
        "authorization_status_exact": authorization.get("status") == "OFG_BASE_SCREEN_RUNTIME_REPAIR_V2_EXPLICITLY_AUTHORIZED_ONCE",
        "authorization_scope_suffix_only": authorization.get("repair_scope", "").startswith("suffix-only continuation"),
        "base_protocol_hash_exact": authorization.get("protocol_sha256") == sha256_file(protocol_path),
        "registry_hash_exact": authorization.get("task_registry_sha256") == sha256_file(registry_path),
        "order_hash_exact": authorization.get("execution_order_sha256") == sha256_file(order_path),
        "old_root_preserved": OLD_ROOT.is_dir(),
        "published_parent_count_exact": len(published) == 59 and len(set(published)) == 59,
        "published_parent_identity_exact": not bad,
        "tmp_excluded": (OLD_ROOT / "screened_parents/OFG-PRIMARY-1-E09.tmp").is_dir() and "OFG-PRIMARY-1-E09.tmp" not in published,
        "first_remaining_exact": bool(remaining) and remaining[0] == "OFG-PRIMARY-1-E09",
        "new_root_fresh": not NEW_ROOT.exists(),
        "suffix_runner_hash_exact": authorization.get("suffix_runner_sha256") == sha256_file(RUNNER),
        "suffix_validator_hash_exact": authorization.get("suffix_static_validator_sha256") == sha256_file(Path(__file__)),
        "candidate_forbidden": authorization.get("candidate_execution_authorized") is False and authorization.get("candidate_outcome_read_authorized") is False,
        "formal_forbidden": authorization.get("b3_formal_authorized") is False and authorization.get("oeta_formal_authorized") is False,
        "automatic_retry_false": authorization.get("automatic_retry") is False and protocol.get("automatic_retry") is False,
        "science_protocol_unchanged": authorization.get("science_protocol_changed") is False and protocol.get("base_repeats_per_episode") == 2 and protocol.get("maximum_episode_steps") == 400,
        "runner_static_parse": RUNNER.read_text().startswith("#!/usr/bin/env python3") and "OFG_SUFFIX_V4_OUTPUT_NOT_FRESH" in RUNNER.read_text() and "OFG-PRIMARY-1-E09" in RUNNER.read_text(),
    }
    passed = sum(checks.values())
    value = {
        "schema_version": "c3g_ofg_r1_base_screen_suffix_recovery_v4_static_validation_v1",
        "status": "OFG_SUFFIX_V4_STATIC_PASS_EXECUTION_READY" if passed == len(checks) else "OFG_SUFFIX_V4_STATIC_FAIL_CLOSED",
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
