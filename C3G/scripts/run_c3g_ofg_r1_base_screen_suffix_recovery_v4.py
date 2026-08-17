#!/usr/bin/env python3
"""Run one frozen OFG-R1 Base-only suffix from the first missing coordinate."""

from __future__ import annotations

import hashlib
import json
import traceback
from datetime import datetime, timezone
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_ofg_r1_v1/t1_task_preregistration"
OLD_ROOT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_preflight_compatibility_v3"
OUT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_suffix_recovery_v4"
AUTHORIZATION = CONTROL / "OFG_BASE_SCREEN_SUFFIX_RECOVERY_V4_AUTHORIZATION.json"
V3_RUNNER = ROOT / "scripts/run_c3g_ofg_r1_base_screen_preflight_compatibility_v3.py"
V3_RUNNER_SHA256 = "535ff5b9a13065ca35a5e2c2642abd8ead1a537db0cc15b340b9d9a2a508e7ee"
SUFFIX_IDENTITY = OUT / "OFG_BASE_SCREEN_SUFFIX_IDENTITY_VALIDATION.json"
FAILURE = OUT / "OFG_BASE_SCREEN_SUFFIX_RECOVERY_FAILURE.json"
COMPLETION = OUT / "OFG_BASE_SCREEN_COMPLETION.json"
SELECTION = OUT / "OFG_TASK_SELECTION_REPORT.json"
PARENTS = OUT / "screened_parents"


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def load_v3_impl() -> dict:
    if sha256_file(V3_RUNNER) != V3_RUNNER_SHA256:
        raise SystemExit("OFG_SUFFIX_V4_V3_RUNNER_IDENTITY_MISMATCH")
    wrapper_namespace: dict = {
        "__file__": str(V3_RUNNER),
        "__name__": "c3g_ofg_r1_suffix_v4_wrapper_source",
        "__package__": None,
    }
    exec(compile(V3_RUNNER.read_text(), str(V3_RUNNER), "exec"), wrapper_namespace)
    source = wrapper_namespace["transformed_source"]()
    implementation: dict = {
        "__file__": str(V3_RUNNER),
        "__name__": "c3g_ofg_r1_suffix_v4_impl",
        "__package__": None,
    }
    exec(compile(source, str(V3_RUNNER), "exec"), implementation)
    return implementation


def published_records() -> tuple[dict[str, dict], list[str], list[dict]]:
    control = CONTROL
    registry = json.loads((control / "OFG_TASK_REGISTRY.json").read_text())
    tasks = {row["registry_id"]: row for row in registry["tasks"]}
    order = [json.loads(line) for line in (control / "OFG_BASE_SCREEN_ORDER.jsonl").read_text().splitlines() if line]
    by_parent = {
        f"{row['registry_id']}-E{int(row['episode_index']):02d}": row for row in order
    }
    records: dict[str, dict] = {}
    bad: list[dict] = []
    root = OLD_ROOT / "screened_parents"
    for directory in sorted(root.iterdir()):
        if not directory.is_dir() or directory.name.endswith(".tmp"):
            continue
        record = json.loads((directory / "parent_screen_record.json").read_text())
        manifest = json.loads((directory / "manifest.json").read_text())
        record_hash = sha256_json({key: value for key, value in record.items() if key != "record_sha256"})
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
        raise SystemExit(f"OFG_SUFFIX_V4_PUBLISHED_PARENT_IDENTITY_FAIL:{bad[:3]}")
    remaining = [
        f"{row['registry_id']}-E{int(row['episode_index']):02d}"
        for row in order
        if f"{row['registry_id']}-E{int(row['episode_index']):02d}" not in records
    ]
    if remaining != sorted(remaining, key=lambda parent_id: by_parent[parent_id]["screen_order_index"]):
        raise SystemExit("OFG_SUFFIX_V4_REMAINING_ORDER_NOT_FROZEN")
    if not remaining or remaining[0] != "OFG-PRIMARY-1-E09":
        raise SystemExit(f"OFG_SUFFIX_V4_FIRST_REMAINING_MISMATCH:{remaining[:3]}")
    return records, remaining, order


def summarize_task(registry_id: str, records: dict[str, dict], tasks: dict[str, dict]) -> dict:
    rows = sorted(
        (row for row in records.values() if row.get("registry_id") == registry_id),
        key=lambda row: row["screen_order_index"],
    )
    failures = [row["parent_id"] for row in rows if row["base_classification"] == "STABLE_FAILURE"][:6]
    successes = [row["parent_id"] for row in rows if row["base_classification"] == "STABLE_SUCCESS"][:2]
    unstable = [row["parent_id"] for row in rows if row["base_classification"] == "UNSTABLE"]
    return {
        "registry_id": registry_id,
        "eligible": len(failures) == 6 and len(successes) == 2,
        "screened_parent_count": len(rows),
        "base_branch_count": 2 * len(rows),
        "selected_stable_failure_parents": failures,
        "selected_stable_success_parents": successes,
        "unstable_parents": unstable,
        "action_rejections": sum(int(row.get("action_rejection", False)) for row in rows),
        "task_role": tasks[registry_id]["role"],
    }


def main() -> int:
    if OUT.exists():
        raise SystemExit("OFG_SUFFIX_V4_OUTPUT_NOT_FRESH")
    old_records, remaining, _ = published_records()
    implementation = load_v3_impl()
    implementation.update(
        {
            "AUTHORIZATION": AUTHORIZATION,
            "OUT": OUT,
            "T0": OUT / "OFG_BASE_SCREEN_T0.json",
            "FAILURE": OUT / "OFG_BASE_SCREEN_INFRASTRUCTURE_FAILURE.json",
            "COMPLETION": COMPLETION,
            "SELECTION": SELECTION,
            "PARENTS": PARENTS,
        }
    )
    try:
        client, protocol, tasks, order_by_id, service_identity = implementation["preflight"]()
        atomic_json(
            SUFFIX_IDENTITY,
            {
                "schema_version": "c3g_ofg_r1_suffix_identity_validation_v1",
                "status": "PASS",
                "published_parent_count": len(old_records),
                "first_remaining": remaining[0],
                "remaining_count": len(remaining),
                "old_root": str(OLD_ROOT.relative_to(ROOT)),
                "old_tmp_excluded": "OFG-PRIMARY-1-E09.tmp",
                "candidate_execution": 0,
                "candidate_outcome_read": 0,
                "formal_branches": 0,
            },
        )
        records = dict(old_records)
        new_records: list[dict] = []
        task_results: dict[str, dict] = {}
        selected_ids: list[str] = []
        failed_primary_slots: list[str] = []
        total_published = len(old_records)

        def screen_task(registry_id: str) -> dict:
            prior_ids = {row["parent_id"] for row in records.values() if row.get("registry_id") == registry_id}
            for coordinate in order_by_id[registry_id]:
                parent_id = f"{registry_id}-E{int(coordinate['episode_index']):02d}"
                if parent_id in prior_ids:
                    continue
                item = implementation["screen_coordinate"](
                    client, tasks[registry_id], coordinate, service_identity
                )
                records[item["parent_id"]] = item
                new_records.append(item)
                atomic_json(
                    OUT / "progress.json",
                    {
                        "published_base_parents": total_published,
                        "completed_suffix_parents": len(new_records),
                        "completed_base_parents": total_published + len(new_records),
                        "completed_base_branches": 2 * (total_published + len(new_records)),
                        "active_task": registry_id,
                        "stable_failures": len([r for r in records.values() if r.get("registry_id") == registry_id and r.get("base_classification") == "STABLE_FAILURE"]),
                        "stable_successes": len([r for r in records.values() if r.get("registry_id") == registry_id and r.get("base_classification") == "STABLE_SUCCESS"]),
                        "unstable": len([r for r in records.values() if r.get("registry_id") == registry_id and r.get("base_classification") == "UNSTABLE"]),
                        "candidate_execution": 0,
                        "candidate_outcome_read": 0,
                        "formal_branches": 0,
                        "automatic_retry": False,
                    },
                )
                result = summarize_task(registry_id, records, tasks)
                if result["eligible"]:
                    break
            return summarize_task(registry_id, records, tasks)

        try:
            primaries = sorted(
                (row for row in tasks.values() if row["role"] == "primary"),
                key=lambda row: row["rank"],
            )
            for primary in primaries:
                result = screen_task(primary["registry_id"])
                task_results[primary["registry_id"]] = result
                if result["eligible"]:
                    selected_ids.append(primary["registry_id"])
                else:
                    failed_primary_slots.append(primary["registry_id"])
            reserve_index = 0
            for _failed in failed_primary_slots:
                replacement = None
                while reserve_index < 2 and replacement is None:
                    registry_id = f"OFG-RESERVE-{reserve_index}"
                    reserve_index += 1
                    result = screen_task(registry_id)
                    task_results[registry_id] = result
                    if result["eligible"]:
                        replacement = registry_id
                if replacement is None:
                    break
                selected_ids.append(replacement)
        finally:
            client.close()

        selected_tasks = [tasks[key] for key in selected_ids]
        coverage = {
            "task_count": len(selected_tasks),
            "suites": sorted({row["suite"] for row in selected_tasks}),
            "target_object_types": sorted({row["target_object_type"] for row in selected_tasks}),
            "target_relations": sorted({row["target_relation"] for row in selected_tasks}),
        }
        support_pass = (
            len(selected_tasks) == 4
            and len(coverage["suites"]) >= 2
            and len(coverage["target_object_types"]) >= 3
            and len(coverage["target_relations"]) >= 2
            and all(task_results[key]["action_rejections"] == 0 for key in selected_ids)
        )
        selection = {
            "schema_version": "c3g_ofg_r1_task_selection_report_v1",
            "status": "OFG_BASE_SCREEN_PASS_FOUR_TASKS_T2_AUTHORIZED" if support_pass else "OFG_TASK_SUPPORT_BLOCKER_T2_NOT_AUTHORIZED",
            "selected_task_ids": selected_ids,
            "failed_primary_task_ids": failed_primary_slots,
            "task_results": task_results,
            "selected_coverage": coverage,
            "selection_uses_candidate_outcome": False,
            "published_parent_count": total_published,
            "new_suffix_parent_count": len(new_records),
            "candidate_execution": 0,
            "candidate_outcome_read": 0,
            "formal_branches": 0,
            "automatic_retry": False,
        }
        selection["report_sha256"] = sha256_json(selection)
        atomic_json(SELECTION, selection)
        completion = {
            "schema_version": "c3g_ofg_r1_base_screen_completion_v1",
            "status": "OFG_BASE_SCREEN_COMPLETE_PENDING_INDEPENDENT_VALIDATION",
            "completed_at_utc": datetime.now(timezone.utc).isoformat(),
            "published_parent_count": total_published,
            "new_suffix_parent_count": len(new_records),
            "screened_parent_count": total_published + len(new_records),
            "base_branch_count": 2 * (total_published + len(new_records)),
            "selected_task_count": len(selected_ids),
            "selected_parent_count": sum(
                len(task_results[key]["selected_stable_failure_parents"])
                + len(task_results[key]["selected_stable_success_parents"])
                for key in selected_ids
            ),
            "unstable_parent_count": sum(len(row["unstable_parents"]) for row in task_results.values()),
            "action_rejections": sum(row["action_rejections"] for row in task_results.values()),
            "simulator_resets": len(new_records),
            "env_steps": sum(repeat["environment_steps"] for row in new_records for repeat in row["base_repeats"]),
            "provider_requests": 3 + sum(repeat["provider_requests"] for row in new_records for repeat in row["base_repeats"]),
            "candidate_executions": 0,
            "candidate_outcome_reads": 0,
            "formal_branches": 0,
            "automatic_retry": False,
            "task_selection_report_sha256": sha256_file(SELECTION),
        }
        completion["completion_sha256"] = sha256_json(completion)
        atomic_json(COMPLETION, completion)
        print(json.dumps({"selection_status": selection["status"], "completion": completion}, sort_keys=True))
        return 0 if support_pass else 2
    except Exception as exc:
        atomic_json(
            FAILURE,
            {
                "schema_version": "c3g_ofg_r1_base_screen_suffix_recovery_failure_v1",
                "status": "OFG_BASE_SCREEN_SUFFIX_RECOVERY_INFRASTRUCTURE_HARD_STOP",
                "error_type": type(exc).__name__,
                "error": str(exc),
                "traceback": traceback.format_exc(),
                "published_parent_count": len(old_records),
                "first_remaining": remaining[0],
                "candidate_execution": 0,
                "candidate_outcome_read": 0,
                "formal_branches": 0,
                "automatic_retry": False,
            },
        )
        raise


if __name__ == "__main__":
    raise SystemExit(main())
