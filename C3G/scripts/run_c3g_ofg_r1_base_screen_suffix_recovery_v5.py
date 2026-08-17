#!/usr/bin/env python3
"""Run the V5 OFG-R1 Base-only suffix with task-local order validation."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_ofg_r1_v1/t1_task_preregistration"
OLD_ROOT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_preflight_compatibility_v3"
OUT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_suffix_recovery_v5"
AUTHORIZATION = CONTROL / "OFG_BASE_SCREEN_SUFFIX_RECOVERY_V5_AUTHORIZATION.json"
V4_RUNNER = ROOT / "scripts/run_c3g_ofg_r1_base_screen_suffix_recovery_v4.py"
V4_RUNNER_SHA256 = "36d5da8ab2ff236ba2ad7922294ef636e1a02c4b0da581d307f4652898fe6005"


def load_v4_module():
    if sha256_file(V4_RUNNER) != V4_RUNNER_SHA256:
        raise SystemExit("OFG_SUFFIX_V5_V4_RUNNER_IDENTITY_MISMATCH")
    spec = importlib.util.spec_from_file_location("c3g_ofg_suffix_v4_frozen", V4_RUNNER)
    if spec is None or spec.loader is None:
        raise SystemExit("OFG_SUFFIX_V5_V4_IMPORT_SPEC_FAILURE")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def published_records_v5() -> tuple[dict[str, dict], list[str], list[dict]]:
    registry = json.loads((CONTROL / "OFG_TASK_REGISTRY.json").read_text())
    tasks = {row["registry_id"]: row for row in registry["tasks"]}
    order = [
        json.loads(line)
        for line in (CONTROL / "OFG_BASE_SCREEN_ORDER.jsonl").read_text().splitlines()
        if line
    ]
    by_parent = {
        f"{row['registry_id']}-E{int(row['episode_index']):02d}": row for row in order
    }
    task_phase_rank_sequence = [
        (0 if row["task_role"] == "primary" else 1, int(row["task_rank"]))
        for row in order
    ]
    if task_phase_rank_sequence != sorted(task_phase_rank_sequence):
        raise SystemExit("OFG_SUFFIX_V5_TASK_RANK_ORDER_MISMATCH")
    for registry_id in tasks:
        task_rows = [row for row in order if row["registry_id"] == registry_id]
        indices = [int(row["screen_order_index"]) for row in task_rows]
        if indices != list(range(len(task_rows))):
            raise SystemExit(f"OFG_SUFFIX_V5_TASK_LOCAL_ORDER_MISMATCH:{registry_id}")

    records: dict[str, dict] = {}
    bad: list[dict] = []
    for directory in sorted((OLD_ROOT / "screened_parents").iterdir()):
        if not directory.is_dir() or directory.name.endswith(".tmp"):
            continue
        record = json.loads((directory / "parent_screen_record.json").read_text())
        manifest = json.loads((directory / "manifest.json").read_text())
        record_hash = sha256_json(
            {key: value for key, value in record.items() if key != "record_sha256"}
        )
        files = {
            path.name: sha256_file(path)
            for path in directory.iterdir()
            if path.is_file() and path.name != "manifest.json"
        }
        expected = by_parent.get(record.get("parent_id"))
        checks = {
            "record_hash": record.get("record_sha256") == record_hash,
            "manifest": (
                manifest.get("status") == "COMPLETE"
                and manifest.get("parent_id") == directory.name
                and manifest.get("files_sha256") == files
            ),
            "coordinate": (
                expected is not None
                and record.get("order_sha256") == expected.get("order_sha256")
                and record.get("screen_order_index") == expected.get("screen_order_index")
            ),
            "task": record.get("registry_id") in tasks,
            "complete": (
                record.get("status") == "COMPLETE"
                and len(record.get("base_repeats", [])) == 2
                and record.get("candidate_execution") == 0
                and record.get("candidate_outcome_read") == 0
            ),
        }
        if not all(checks.values()):
            bad.append({"parent_id": directory.name, "checks": checks})
        records[record["parent_id"]] = record
    if len(records) != 59 or bad:
        raise SystemExit(f"OFG_SUFFIX_V5_PUBLISHED_PARENT_IDENTITY_FAIL:{bad[:3]}")
    remaining = [
        f"{row['registry_id']}-E{int(row['episode_index']):02d}"
        for row in order
        if f"{row['registry_id']}-E{int(row['episode_index']):02d}" not in records
    ]
    if not remaining or remaining[0] != "OFG-PRIMARY-1-E09":
        raise SystemExit(f"OFG_SUFFIX_V5_FIRST_REMAINING_MISMATCH:{remaining[:3]}")
    return records, remaining, order


def main() -> int:
    module = load_v4_module()
    module.OUT = OUT
    module.AUTHORIZATION = AUTHORIZATION
    module.SUFFIX_IDENTITY = OUT / "OFG_BASE_SCREEN_SUFFIX_IDENTITY_VALIDATION.json"
    module.FAILURE = OUT / "OFG_BASE_SCREEN_SUFFIX_RECOVERY_FAILURE.json"
    module.COMPLETION = OUT / "OFG_BASE_SCREEN_COMPLETION.json"
    module.SELECTION = OUT / "OFG_TASK_SELECTION_REPORT.json"
    module.PARENTS = OUT / "screened_parents"
    module.published_records = published_records_v5
    return int(module.main())


if __name__ == "__main__":
    raise SystemExit(main())
