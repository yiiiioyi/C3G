#!/usr/bin/env python3
"""Independently audit the interrupted OFG Base screen without simulation."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

# Running a repository script sets sys.path[0] to scripts/, so make the
# repository package import explicit and deterministic.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_ofg_r1_v1/t1_task_preregistration"
V3_ROOT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_preflight_compatibility_v3"
V8_ROOT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_suffix_recovery_v8"
OUT = ROOT / "outputs/c3g_ofg_r1_v1/t1_structural_stop_audit_attempt2"
ARTIFACT = OUT / "OFG_STRUCTURAL_STOP_AUDIT.json"
TMP_PARENT = V8_ROOT / "screened_parents/OFG-RESERVE-0-E10.tmp"

EXPECTED_FILES = {
    "base_repeat_0_provider_rows.json",
    "base_repeat_0_summary.json",
    "base_repeat_0_trajectory.npz",
    "base_repeat_1_provider_rows.json",
    "base_repeat_1_summary.json",
    "base_repeat_1_trajectory.npz",
    "manifest.json",
    "parent_closure.npz",
    "parent_observation.bin",
    "parent_screen_record.json",
}


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def directory_snapshot(directory: Path) -> dict:
    files = {}
    for path in sorted(directory.iterdir()):
        if path.is_file():
            stat = path.stat()
            files[path.name] = {
                "sha256": sha256_file(path),
                "size": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
            }
    stat = directory.stat()
    return {
        "path": str(directory.relative_to(ROOT)),
        "directory_mtime_ns": stat.st_mtime_ns,
        "files": files,
    }


def runner_processes() -> list[dict]:
    matches = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            command = (entry / "cmdline").read_bytes().replace(b"\x00", b" ").decode()
        except (FileNotFoundError, PermissionError, UnicodeDecodeError):
            continue
        if "run_c3g_ofg_r1" in command or "c3g_ofg_r1_base_screen" in command:
            matches.append({"pid": int(entry.name), "command": command.strip()})
    return sorted(matches, key=lambda row: row["pid"])


def main() -> int:
    registry_path = CONTROL / "OFG_TASK_REGISTRY.json"
    order_path = CONTROL / "OFG_BASE_SCREEN_ORDER.jsonl"
    registry = json.loads(registry_path.read_text())
    tasks = {row["registry_id"]: row for row in registry["tasks"]}
    order = [json.loads(line) for line in order_path.read_text().splitlines() if line]
    coordinates = {
        f"{row['registry_id']}-E{int(row['episode_index']):02d}": row for row in order
    }
    if len(coordinates) != len(order):
        raise SystemExit("OFG_STRUCTURAL_AUDIT_DUPLICATE_FROZEN_COORDINATE")

    tmp_before = directory_snapshot(TMP_PARENT)
    records = {}
    roots = (("V3", V3_ROOT), ("V8", V8_ROOT))
    root_counts = Counter()
    failures = []

    for root_label, root in roots:
        parent_root = root / "screened_parents"
        for directory in sorted(parent_root.iterdir()):
            if not directory.is_dir() or directory.name.endswith(".tmp"):
                continue
            checks = {}
            actual_names = {path.name for path in directory.iterdir() if path.is_file()}
            checks["exact_file_set"] = actual_names == EXPECTED_FILES
            try:
                record = json.loads((directory / "parent_screen_record.json").read_text())
                manifest = json.loads((directory / "manifest.json").read_text())
            except (FileNotFoundError, json.JSONDecodeError) as exc:
                failures.append(
                    {"parent_id": directory.name, "root": root_label, "error": str(exc)}
                )
                continue

            parent_id = record.get("parent_id")
            coordinate = coordinates.get(parent_id)
            task = tasks.get(record.get("registry_id"))
            actual_hashes = {
                path.name: sha256_file(path)
                for path in directory.iterdir()
                if path.is_file() and path.name != "manifest.json"
            }
            checks.update(
                {
                    "directory_identity": parent_id == directory.name,
                    "unique_parent": parent_id not in records,
                    "record_hash": record.get("record_sha256")
                    == sha256_json(
                        {key: value for key, value in record.items() if key != "record_sha256"}
                    ),
                    "manifest": manifest
                    == {
                        "status": "COMPLETE",
                        "parent_id": directory.name,
                        "files_sha256": actual_hashes,
                    },
                    "record_complete": record.get("status") == "COMPLETE",
                    "two_base_repeats": len(record.get("base_repeats", [])) == 2,
                    "coordinate_exists": coordinate is not None,
                    "registry_task_exists": task is not None,
                    "candidate_execution_zero": record.get("candidate_execution") == 0,
                    "candidate_outcome_read_zero": record.get("candidate_outcome_read") == 0,
                    "automatic_retry_false": record.get("automatic_retry") is False,
                }
            )
            if coordinate is not None:
                checks["coordinate_identity"] = all(
                    record.get(key) == coordinate.get(key)
                    for key in (
                        "registry_id",
                        "suite",
                        "suite_task_index",
                        "episode_index",
                        "environment_seed",
                        "screen_order_index",
                        "order_sha256",
                    )
                )
            if task is not None:
                checks["task_identity"] = all(
                    record.get(key) == task.get(key)
                    for key in (
                        "registry_id",
                        "suite",
                        "suite_task_index",
                        "task_name",
                        "target_object",
                    )
                )
            if not all(checks.values()):
                failures.append(
                    {
                        "parent_id": directory.name,
                        "root": root_label,
                        "checks": checks,
                    }
                )
            records[parent_id] = record
            root_counts[root_label] += 1

    task_counts = {}
    eligible_primary_ids = []
    failed_primary_ids = []
    for registry_id, task in sorted(tasks.items(), key=lambda item: (item[1]["role"], item[1]["rank"])):
        rows = [record for record in records.values() if record.get("registry_id") == registry_id]
        classifications = Counter(row.get("base_classification") for row in rows)
        eligible = (
            classifications["STABLE_FAILURE"] >= 6
            and classifications["STABLE_SUCCESS"] >= 2
        )
        task_counts[registry_id] = {
            "task_role": task["role"],
            "screened_parent_count": len(rows),
            "stable_failures": classifications["STABLE_FAILURE"],
            "stable_successes": classifications["STABLE_SUCCESS"],
            "unstable": classifications["UNSTABLE"],
            "eligible_under_frozen_6F_2S_gate": eligible,
        }
        if task["role"] == "primary":
            (eligible_primary_ids if eligible else failed_primary_ids).append(registry_id)

    reserve_count = sum(task["role"] == "reserve" for task in tasks.values())
    maximum_replacements = min(len(failed_primary_ids), reserve_count)
    maximum_possible_selected_tasks = len(eligible_primary_ids) + maximum_replacements
    required_selected_tasks = sum(task["role"] == "primary" for task in tasks.values())
    tmp_after = directory_snapshot(TMP_PARENT)

    forbidden_v8_artifacts = [
        "OFG_BASE_SCREEN_COMPLETION.json",
        "OFG_TASK_SELECTION_REPORT.json",
        "OFG_BASE_SCREEN_SUFFIX_RECOVERY_FAILURE.json",
        "OFG_BASE_SCREEN_INFRASTRUCTURE_FAILURE.json",
    ]
    v8_artifact_presence = {
        name: (V8_ROOT / name).exists() for name in forbidden_v8_artifacts
    }
    progress = json.loads((V8_ROOT / "progress.json").read_text())
    process_matches = runner_processes()

    checks = {
        "published_parent_count_120": len(records) == 120,
        "preserved_v3_parent_count_59": root_counts["V3"] == 59,
        "v8_suffix_parent_count_61": root_counts["V8"] == 61,
        "all_parent_and_manifest_checks_pass": not failures,
        "tmp_exact_two_partial_files": set(tmp_before["files"])
        == {"parent_closure.npz", "parent_observation.bin"},
        "tmp_unchanged_during_audit": tmp_before == tmp_after,
        "tmp_excluded_from_complete_count": "OFG-RESERVE-0-E10" not in records,
        "no_v8_completion_selection_or_failure_artifact": not any(
            v8_artifact_presence.values()
        ),
        "runner_not_running": not process_matches,
        "progress_base_parent_count_120": progress.get("completed_base_parents") == 120,
        "progress_base_branch_count_240": progress.get("completed_base_branches") == 240,
        "candidate_execution_zero": progress.get("candidate_execution") == 0
        and all(record.get("candidate_execution") == 0 for record in records.values()),
        "candidate_outcome_read_zero": progress.get("candidate_outcome_read") == 0
        and all(record.get("candidate_outcome_read") == 0 for record in records.values()),
        "formal_branches_zero": progress.get("formal_branches") == 0,
        "automatic_retry_false": progress.get("automatic_retry") is False,
        "four_task_cohort_structurally_impossible": maximum_possible_selected_tasks
        < required_selected_tasks,
    }
    status = (
        "OFG_STRUCTURAL_STOP_AUDIT_PASS_T2_NOT_AUTHORIZED"
        if all(checks.values())
        else "OFG_STRUCTURAL_STOP_AUDIT_FAIL_CLOSED"
    )
    result = {
        "schema_version": "c3g_ofg_r1_structural_stop_audit_v1",
        "status": status,
        "audited_at_utc": datetime.now(timezone.utc).isoformat(),
        "read_only_scope": {
            "simulator_started": False,
            "provider_requests": 0,
            "candidate_executions": 0,
            "candidate_outcome_reads": 0,
            "formal_branches": 0,
            "automatic_retry": False,
        },
        "authority": {
            "registry": str(registry_path.relative_to(ROOT)),
            "registry_sha256": sha256_file(registry_path),
            "order": str(order_path.relative_to(ROOT)),
            "order_sha256": sha256_file(order_path),
            "auditor": str(Path(__file__).resolve().relative_to(ROOT)),
            "auditor_sha256": sha256_file(Path(__file__).resolve()),
        },
        "runner_process_snapshot": process_matches,
        "root_counts": dict(root_counts),
        "complete_parent_count": len(records),
        "base_branch_count": 2 * len(records),
        "parent_validation_failures": failures,
        "task_counts": task_counts,
        "interrupted_coordinate": {
            "parent_id": "OFG-RESERVE-0-E10",
            "before": tmp_before,
            "after": tmp_after,
            "complete_record_present": (TMP_PARENT / "parent_screen_record.json").exists(),
            "manifest_present": (TMP_PARENT / "manifest.json").exists(),
            "excluded_from_complete_count": "OFG-RESERVE-0-E10" not in records,
        },
        "v8_terminal_artifact_presence": v8_artifact_presence,
        "structural_stop_proof": {
            "required_selected_tasks": required_selected_tasks,
            "eligible_primary_ids": eligible_primary_ids,
            "failed_primary_ids": failed_primary_ids,
            "available_reserve_count": reserve_count,
            "maximum_reserve_replacements": maximum_replacements,
            "maximum_possible_selected_tasks": maximum_possible_selected_tasks,
            "inequality": (
                f"{len(eligible_primary_ids)} eligible primary + "
                f"min({len(failed_primary_ids)} failed primary, {reserve_count} reserves) "
                f"= {maximum_possible_selected_tasks} < {required_selected_tasks} required"
            ),
            "conclusion": "FROZEN_FOUR_TASK_COHORT_UNATTAINABLE",
        },
        "checks": checks,
    }
    result["audit_sha256"] = sha256_json(result)
    atomic_json(ARTIFACT, result)
    print(json.dumps({"status": status, "artifact": str(ARTIFACT), "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
