"""Run the authorized F5-R1 exact-prefix recovery without rerunning attempt-1 branches."""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from c3g.experiments.f2_r2_instrumented_replay import _json
from c3g.experiments.f5_r1_recovery_protocol import (
    ATTEMPT_1_LOG,
    ATTEMPT_1_MANIFEST,
    PREFIX_COUNT,
    PREFIX_INVENTORY,
    RECOVERY_PROTOCOL,
    RECOVERY_WORK_NAME,
    REMAINING_COUNT,
    REMAINING_ROWS,
    branch_directory,
)
from c3g.experiments.f5_task5_family_evaluation import (
    BLOCKED,
    ROW_FILES,
    aggregate,
    git_head,
    root_manifest,
    run_branch,
)
from c3g.experiments.f5_task5_family_protocol import (
    FAMILIES,
    HISTORY_FILES,
    OUT_NAME,
    atomic_bytes,
    atomic_json,
    atomic_jsonl,
    jsonl,
)
from c3g.experiments.f4_task5_generator import PARENTS
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.utils.hashing import sha256_file, sha256_json


EXECUTION_PROTOCOL = "F5_R1_EXECUTION_PROTOCOL.json"
TEMP_EVIDENCE = "attempt_1_failure_evidence/oc_geometry_only-row-03-candidate-00-repeat-2.empty_tmp"
ALLOWED_ATTEMPT_1_WORK = "?? work/f5_task5_generator_family_evaluation/"
RECOVERY_BLOCKED = "F5_R1_RECOVERY_PIPELINE_BLOCKED"


class F5R1Error(RuntimeError):
    pass


def authorized_git_clean(root: Path) -> bool:
    rows = [line for line in subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True).splitlines() if line]
    return rows in ([], [ALLOWED_ATTEMPT_1_WORK])


def _prefix_exact(root: Path, output: Path, inventory: Mapping[str, Any]) -> bool:
    if inventory.get("prefix_count") != PREFIX_COUNT or len(inventory.get("rows", [])) != PREFIX_COUNT:
        return False
    exact = True
    for row in inventory["rows"]:
        directory = branch_directory(output, row)
        manifest_path = directory / "branch_manifest.json"
        if not manifest_path.is_file() or sha256_file(manifest_path) != row["branch_manifest_file_sha256"]:
            return False
        manifest = _json(manifest_path)
        exact &= manifest.get("manifest_sha256") == row["branch_manifest_embedded_sha256"]
        exact &= sha256_json({key: value for key, value in manifest.items() if key != "manifest_sha256"}) == manifest.get("manifest_sha256")
        exact &= manifest.get("files_sha256") == row["branch_files_sha256"]
        exact &= all((directory / name).is_file() and sha256_file(directory / name) == digest for name, digest in row["branch_files_sha256"].items())
    return bool(exact)


def verify_t0(root: Path) -> dict[str, Any]:
    output = root / "outputs" / OUT_NAME
    recovery = _json(output / RECOVERY_PROTOCOL)
    execution = _json(root / EXECUTION_PROTOCOL)
    inventory = _json(output / PREFIX_INVENTORY)
    remaining = jsonl(output / REMAINING_ROWS)
    original_execution = _json(root / "F5_TASK5_FAMILY_EXECUTION_PROTOCOL.json")
    protocol = _json(output / "family_protocol.json")
    combined_ids = [row["branch_id"] for row in inventory["rows"] + remaining]
    remaining_fresh = all(not branch_directory(output, row).exists() for row in remaining)
    checks = {
        "authorized_worktree_state": authorized_git_clean(root),
        "recovery_work_fresh": not (root / "work" / RECOVERY_WORK_NAME).exists(),
        "recovery_protocol_exact": sha256_file(output / RECOVERY_PROTOCOL) == execution["recovery_protocol_sha256"],
        "prefix_inventory_exact": sha256_file(output / PREFIX_INVENTORY) == recovery["prefix_inventory_sha256"],
        "remaining_inventory_exact": sha256_file(output / REMAINING_ROWS) == recovery["remaining_coordinates_sha256"],
        "attempt_1_manifest_preserved_exact": sha256_file(output / ATTEMPT_1_MANIFEST) == recovery["attempt_1_manifest_preserved_sha256"],
        "attempt_1_log_preserved_exact": sha256_file(output / ATTEMPT_1_LOG) == recovery["attempt_1_log_preserved_sha256"],
        "attempt_1_failure_exact": sha256_file(root / "F5_TASK5_FAMILY_ATTEMPT_1_FAILURE.json") == recovery["attempt_1_failure_sha256"],
        "prefix_50_files_exact": _prefix_exact(root, output, inventory),
        "remaining_250_exact": len(remaining) == REMAINING_COUNT and [row["sequence_index"] for row in remaining] == list(range(50, 300)),
        "combined_300_unique": len(combined_ids) == len(set(combined_ids)) == 300,
        "remaining_final_directories_fresh": remaining_fresh,
        "interrupted_temp_isolated": not (output / recovery["interrupted_empty_tmp_source"].split(f"outputs/{OUT_NAME}/", 1)[1]).exists() and (output / TEMP_EVIDENCE).is_dir() and not any((output / TEMP_EVIDENCE).iterdir()),
        "original_locked_inputs_exact": all((root / path).is_file() and sha256_file(root / path) == digest for path, digest in original_execution["locked_input_sha256"].items()),
        "original_locked_sources_exact": all((root / path).is_file() and sha256_file(root / path) == digest for path, digest in original_execution["locked_source_sha256"].items()),
        "recovery_locked_inputs_exact": all((root / path).is_file() and sha256_file(root / path) == digest for path, digest in execution["locked_input_sha256"].items()),
        "recovery_locked_sources_exact": all((root / path).is_file() and sha256_file(root / path) == digest for path, digest in execution["locked_source_sha256"].items()),
        "source_lock_ancestor": subprocess.run(["git", "merge-base", "--is-ancestor", execution["source_lock_commit"], "HEAD"], cwd=root).returncode == 0,
        "no_rerun_authority": recovery["attempt_1_completed_branch_reruns"] == execution["attempt_1_completed_branch_reruns"] == 0 and execution["automatic_retry"] is False,
    }
    base_protocol = _json(root / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json")
    service_config = _json(root / base_protocol["authority"]["service_config"])
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(service_config))
    health = dict(client.health())
    identity = client.identity()
    identity_sha = sha256_json(identity.to_dict())
    checks["service_health_exact"] = health.get("status") == "healthy" and int(health.get("pid", -1)) == int(execution["required_service_pid"])
    checks["service_identity_exact"] = identity_sha == execution["required_service_identity_sha256"]
    checks["all_checks_pass"] = all(checks.values())
    return {
        "status": "PASS" if checks["all_checks_pass"] else RECOVERY_BLOCKED,
        "checks": checks,
        "recovery": recovery,
        "execution": execution,
        "protocol": protocol,
        "base_protocol": base_protocol,
        "inventory": inventory,
        "remaining": remaining,
        "service_health": health,
        "service_identity": identity.to_dict(),
        "service_identity_sha256": identity_sha,
    }


def _write_aggregate(output: Path, result: Mapping[str, Any], branches: list[dict[str, Any]]) -> None:
    for family, filename in ROW_FILES.items():
        atomic_jsonl(output / filename, [row for row in branches if row["family_id"] == family])
    atomic_json(output / "family_pair_summaries.json", {"pair_rows": result["pairs"], "family_metrics": result["metrics"]})
    parent_rows = []
    for family in FAMILIES:
        family_pairs = [row for row in result["pairs"] if row["family_id"] == family]
        for parent in PARENTS:
            rows = [row for row in family_pairs if row["parent_id"] == parent]
            parent_rows.append({
                "family_id": family,
                "parent_id": parent,
                "stable_successful_pairs": sum(row["stable_success"] for row in rows),
                "stable_rescue": any(row["stable_success"] and row["candidate_id"] not in {0, None} for row in rows) if family != "TIME_MATCHED_HOLD" else any(row["stable_success"] for row in rows),
            })
    atomic_json(output / "family_parent_summaries.json", {"parent_rows": parent_rows})
    atomic_json(output / "family_overlap_analysis.json", result["overlap"])
    atomic_json(output / "unique_family_rescue.json", result["unique"])
    atomic_json(output / "causal_route_decision.json", result["decision"])


def run(root: Path) -> dict[str, Any]:
    preflight = verify_t0(root)
    if preflight["status"] != "PASS":
        raise F5R1Error(f"F5-R1 T0 failed: {preflight['checks']}")
    output = root / "outputs" / OUT_NAME
    work = root / "work" / RECOVERY_WORK_NAME
    work.mkdir(parents=True)
    atomic_json(work / "T0_PREFLIGHT.json", {key: value for key, value in preflight.items() if key not in {"execution", "protocol", "base_protocol", "inventory", "remaining", "service_identity"}})
    protocol, base_protocol = preflight["protocol"], preflight["base_protocol"]
    mapping = jsonl(output / "candidate_family_mapping.jsonl")
    mapping_by = {(int(row["parent_id"]), int(row["candidate_id"])): row for row in mapping}
    schema = _json(root / "F2_R2_OBSERVABILITY_SCHEMA.json")
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(_json(root / base_protocol["authority"]["service_config"])))
    identity = client.identity()
    identity_sha = sha256_json(identity.to_dict())
    collector_commit = git_head(root)
    graphs = {
        "source_template_row0": _json(root / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"),
        "source_template_row4": _json(root / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json"),
    }
    history_before = {path: sha256_file(root / path) for path in HISTORY_FILES}
    prefix = [_json(branch_directory(output, row) / "branch_summary.json") for row in preflight["inventory"]["rows"]]
    recovery_branches: list[dict[str, Any]] = []
    log = [
        f"recovery_started_at_utc={datetime.now(timezone.utc).isoformat()}",
        f"collector_git_commit={collector_commit}",
        "authorized_recovery=F5-R1",
        "preserved_attempt_1_branches=50",
        "planned_recovery_branches=250",
        "attempt_1_completed_branch_reruns=0",
        "automatic_retry=false",
    ]
    start = time.perf_counter()
    try:
        for coordinate in preflight["remaining"]:
            family = str(coordinate["family_id"])
            parent = int(coordinate["parent_id"])
            candidate = coordinate["candidate_id"]
            mapping_row = mapping_by[(parent, int(candidate))] if candidate is not None else None
            summary = run_branch(
                root=root,
                output=output,
                family=family,
                parent=parent,
                candidate=None if candidate is None else int(candidate),
                repeat=int(coordinate["repeat"]),
                mapping=mapping_row,
                duration=int(coordinate["duration"]),
                base_protocol=base_protocol,
                schema=schema,
                client=client,
                identity=identity,
                identity_sha=identity_sha,
                collector_commit=collector_commit,
                scientific=protocol,
                graphs=graphs,
            )
            if summary["branch_id"] != coordinate["branch_id"]:
                raise F5R1Error("recovery coordinate identity drift")
            recovery_branches.append(summary)
            line = f"recovery_branch_complete={summary['branch_id']} sequence_index={coordinate['sequence_index']} success={str(summary['terminal_success']).lower()} reason={summary['termination_reason']}"
            print(line, flush=True)
            log.append(line)
        branches = prefix + recovery_branches
        if len(recovery_branches) != REMAINING_COUNT or len(branches) != 300 or len({row["branch_id"] for row in branches}) != 300:
            raise F5R1Error("unified branch inventory is not exact 50+250=300")
        if not _prefix_exact(root, output, preflight["inventory"]):
            raise F5R1Error("attempt-1 prefix changed during recovery")
        health_after = dict(client.health())
        identity_after = sha256_json(client.identity().to_dict())
        if health_after.get("status") != "healthy" or identity_after != identity_sha:
            raise F5R1Error("service drift after recovery workload")
        history_after = {path: sha256_file(root / path) for path in HISTORY_FILES}
        if history_before != history_after:
            raise F5R1Error("frozen F4 history changed")
        result = aggregate(root, branches, mapping)
        _write_aggregate(output, result, branches)
        report = {
            "schema_version": "c3g_f5_task5_family_report_v1",
            "status": result["decision"]["primary_route"],
            "material_passport": {"origin_skill": "academic-research-suite/experiment-agent", "origin_mode": "run", "verification_status": "PENDING_INDEPENDENT_VALIDATION"},
            "authorized_recovery": "F5-R1",
            "planned_new_branches": 300,
            "completed_new_branches": 300,
            "attempt_1_preserved_branches": PREFIX_COUNT,
            "recovery_completed_branches": len(recovery_branches),
            "attempt_1_completed_branch_reruns": 0,
            "recovery_sequence_start": 50,
            "recovery_sequence_end": 299,
            "formal_full_graph_reused_branches": 96,
            "formal_full_graph_reruns": 0,
            "family_metrics": result["metrics"],
            "paired_comparisons": result["comparisons"],
            "unique_family_rescue": result["unique"],
            "causal_route_decision": result["decision"],
            "integrity": result["integrity"],
            "service_identity_sha256": identity_sha,
            "service_health_before": preflight["service_health"],
            "service_health_after": health_after,
            "frozen_history_before_sha256": history_before,
            "frozen_history_after_sha256": history_after,
            "automatic_retry": False,
            "critic_training_runs": 0,
            "selector_training_runs": 0,
            "generator_parameter_tuning": 0,
            "new_task_count": 0,
            "new_source_trajectory_count": 0,
            "new_candidate_family_after_result_inspection": 0,
            "independent_validation": "PENDING_SEPARATE_VALIDATOR",
            "total_wall_time_seconds": time.perf_counter() - start,
        }
        atomic_json(output / "F5_TASK5_FAMILY_REPORT.json", report)
        atomic_bytes(output / "F5_TASK5_FAMILY_REPORT.md", (
            "# F5 Task5 Equal-Budget Generator Family Evaluation\n\n"
            f"Status: `{report['status']}`\n\n"
            "F5-R1 preserved attempt-1 branches 50/50 and executed only the authorized remaining 250/250; unified 300/300. "
            "Attempt-1 completed branch reruns: 0. Independent validation pending.\n"
        ).encode())
        log.extend([
            f"recovery_completed_at_utc={datetime.now(timezone.utc).isoformat()}",
            "recovery_completed_branches=250",
            "unified_completed_branches=300",
            "attempt_1_completed_branch_reruns=0",
            f"route={report['status']}",
        ])
        atomic_bytes(output / "F5_TASK5_FAMILY_EXECUTION.log", ("\n".join(log) + "\n").encode())
        root_manifest(output, report["status"])
        shutil.rmtree(work)
        return report
    except Exception as exc:
        log.extend([
            f"recovery_blocked_at_utc={datetime.now(timezone.utc).isoformat()}",
            f"recovery_completed_branches={len(recovery_branches)}",
            "attempt_1_completed_branch_reruns=0",
            f"error={type(exc).__name__}: {exc}",
            f"route={RECOVERY_BLOCKED}",
        ])
        atomic_bytes(output / "F5_TASK5_FAMILY_EXECUTION.log", ("\n".join(log) + "\n").encode())
        failure = {
            "status": RECOVERY_BLOCKED,
            "preserved_attempt_1_branches": PREFIX_COUNT,
            "recovery_completed_branches": len(recovery_branches),
            "attempt_1_completed_branch_reruns": 0,
            "error_type": type(exc).__name__,
            "error": str(exc),
            "automatic_retry": False,
        }
        atomic_json(work / "FAILURE.json", failure)
        atomic_json(output / "F5_R1_RECOVERY_FAILURE.json", failure)
        root_manifest(output, RECOVERY_BLOCKED)
        raise


if __name__ == "__main__":
    print(json.dumps(run(Path(__file__).resolve().parents[2]), sort_keys=True))
