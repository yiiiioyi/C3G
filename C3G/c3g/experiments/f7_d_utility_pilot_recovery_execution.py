"""Execute F7-D utility-pilot recovery attempt-2 exactly once."""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from c3g.experiments.f6_r2_execution import (
    _append_log,
    _atomic_json,
    _atomic_jsonl,
    _json,
    _jsonl,
    _preflight,
    _run_branch,
)
from c3g.utils.hashing import sha256_file, sha256_json


OUT = "outputs/f7_d_counterfactual_utility_graph_pilot_v1"


class F7DRecoveryExecutionError(RuntimeError):
    pass


def _run(root: Path, *, attempt: int):
    if attempt not in {2, 3}:
        raise ValueError("only recovery attempt 2 or 3 is defined")
    root = root.resolve()
    out = root / OUT
    recovery = out / f"recovery_attempt_{attempt}"
    protocol_path = out / f"F7_D_PILOT_RECOVERY_ATTEMPT_{attempt}_PROTOCOL.json"
    validation_path = out / f"F7_D_PILOT_RECOVERY_ATTEMPT_{attempt}_INDEPENDENT_VALIDATION.json"
    selection_path = out / "F7_D_PILOT_RECOVERY_ATTEMPT_2_SELECTION.json"
    mapping_path = out / "F7_D_PILOT_RECOVERY_ATTEMPT_2_MAPPING.jsonl"
    t0_version = "_V2" if attempt == 3 else ""
    t0_path = out / f"F7_D_PILOT_RECOVERY_ATTEMPT_{attempt}_EXECUTION_T0{t0_version}.json"
    t0_validation_path = out / f"F7_D_PILOT_RECOVERY_ATTEMPT_{attempt}_EXECUTION_T0{t0_version}_INDEPENDENT_VALIDATION.json"
    protocol = _json(protocol_path)
    validation = _json(validation_path)
    selection = _json(selection_path)
    mapping_rows = _jsonl(mapping_path)
    t0 = _json(t0_path)
    t0_validation = _json(t0_validation_path)
    if (
        protocol["status"] != f"F7_D_UTILITY_PILOT_RECOVERY_ATTEMPT_{attempt}_PREREGISTERED_NOT_RUN"
        or sha256_json({k: v for k, v in protocol.items() if k != "protocol_sha256"})
        != protocol["protocol_sha256"]
        or validation["status"] != "PASS"
        or t0["status"] != f"F7_D_PILOT_RECOVERY_ATTEMPT_{attempt}_EXECUTION_T0{t0_version}_PASS_NOT_RUN"
        or t0_validation["status"] != "PASS"
    ):
        raise F7DRecoveryExecutionError(f"recovery attempt-{attempt} authority invalid")
    locked_sources = {
        "shared_runner": root / "c3g/experiments/f6_r2_execution.py",
        "recovery_runner": root / "c3g/experiments/f7_d_utility_pilot_recovery_execution.py",
        "wrapper": root / f"scripts/run_f7_d_utility_pilot_recovery_attempt_{attempt}.py",
        "protocol": protocol_path,
        "protocol_validation": validation_path,
        "selection": selection_path,
        "mapping": mapping_path,
    }
    if any(sha256_file(path) != t0["source_hashes"][name] for name, path in locked_sources.items()):
        raise F7DRecoveryExecutionError("T0-locked source drift")
    if recovery.exists():
        raise F7DRecoveryExecutionError("recovery execution path not fresh")

    service = _preflight(root, "c1_oc")
    if service["identity_sha"] != t0["service_identity_sha256"]:
        raise F7DRecoveryExecutionError("service identity drift")
    failure_parents = {
        row["canonical_row"]: row for row in service["parents"] if row["split"] == "discovery"
    }
    success_parents = {
        row["canonical_row"]: row
        for row in _json(
            root / "outputs/f7_b_harm_collection_v1/F7_B3_BASE_SUCCESS_PARENT_INVENTORY.json"
        )["rows"]
    }
    parents = {**failure_parents, **success_parents}
    mapping = {
        (
            row["canonical_row"],
            row["family_id"],
            row["candidate_index"],
            round(float(row["handoff_fraction"]), 2),
        ): row
        for row in mapping_rows
    }
    controller = _json(root / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json")[
        "closed_loop_controller"
    ]
    graphs = {
        "source_template_row0": _json(
            root / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"
        ),
        "source_template_row4": _json(
            root / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json"
        ),
    }
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    rows = []
    started = datetime.now(timezone.utc).isoformat()
    log = recovery / f"F7_D_PILOT_RECOVERY_ATTEMPT_{attempt}_EXECUTION.log"
    try:
        for pair in selection["pairs"]:
            parent = parents[pair["canonical_row"]]
            for fraction in (0.10, 0.25, 0.50, 0.75, 1.0):
                coordinate = mapping[
                    (
                        pair["canonical_row"],
                        pair["family_id"],
                        pair["candidate_index"],
                        round(fraction, 2),
                    )
                ]
                base = recovery / f"branches/fraction-{int(round(fraction * 100)):03d}"
                for repeat in range(3):
                    summary = _run_branch(
                        root=root,
                        output=base,
                        family=pair["family_id"],
                        parent=parent,
                        coordinate=coordinate,
                        repeat=repeat,
                        base_protocol=service["base_protocol"],
                        schema=service["schema"],
                        client=service["client"],
                        identity=service["identity"],
                        identity_sha=service["identity_sha"],
                        graphs=graphs,
                        controller=controller,
                        collector_commit=commit,
                        temporary_namespace=f"f7-d-utility-recovery-attempt-{attempt}",
                        summary_extras={
                            "schema_version": "c3g_f7_d_utility_pilot_recovery_branch_v1",
                            "recovery_attempt": attempt,
                            "base_side": pair["base_side"],
                            "handoff_fraction": fraction,
                            "full_duration_steps": pair["full_duration_steps"],
                            "requested_handoff_steps": coordinate["maximum_intervention_duration"],
                            "action_rejection": False,
                            "infrastructure_failure": False,
                        },
                        write_branch_launcher_artifacts=True,
                        capture_handoff_snapshot=True,
                        request_namespace=(
                            "" if attempt == 2 else f"f7d-recovery-attempt-3-fraction-{int(round(fraction * 100)):03d}"
                        ),
                    )
                    rows.append(summary)
                    _append_log(
                        log,
                        "branch_complete="
                        f"{len(rows)}/180 side={pair['base_side']} row={pair['canonical_row']} "
                        f"family={pair['family_id']} candidate={pair['candidate_index']} "
                        f"fraction={fraction:.2f} repeat={repeat} "
                        f"success={str(summary['terminal_success']).lower()} "
                        f"steps={summary['simulator_step_count']} "
                        f"provider={summary['provider_request_count']}",
                    )
    except Exception as exc:
        failure = {
            "schema_version": "c3g_f7_d_utility_pilot_recovery_failure_v1",
            "status": f"F7_D_UTILITY_PILOT_RECOVERY_ATTEMPT_{attempt}_INFRASTRUCTURE_BLOCKED",
            "completed_rows": len(rows),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "automatic_retry": False,
            "completed_prefix_preserved": True,
            "prior_failed_branch_rerun": 0 if attempt == 2 else 1,
        }
        failure["failure_sha256"] = sha256_json(failure)
        _atomic_json(recovery / f"F7_D_PILOT_RECOVERY_ATTEMPT_{attempt}_FAILURE_LOCK.json", failure)
        raise
    if len(rows) != 180:
        raise F7DRecoveryExecutionError(f"formal inventory {len(rows)} != 180")
    rows_path = recovery / f"F7_D_PILOT_RECOVERY_ATTEMPT_{attempt}_BRANCH_ROWS.jsonl"
    _atomic_jsonl(rows_path, rows)
    completion = {
        "schema_version": "c3g_f7_d_utility_pilot_recovery_completion_v1",
        "status": f"F7_D_UTILITY_PILOT_RECOVERY_ATTEMPT_{attempt}_COMPLETE_PENDING_INDEPENDENT_VALIDATION",
        "formal": 180,
        "new": 180,
        "reuse": 0,
        "prior_pre_step_resets_excluded": 1,
        "simulator_resets": sum(row["simulator_reset_count"] for row in rows),
        "simulator_steps": sum(row["simulator_step_count"] for row in rows),
        "provider_requests": sum(row["provider_request_count"] for row in rows),
        "terminal_success_branches": sum(row["terminal_success"] for row in rows),
        "handoff_snapshots": sum(
            row["handoff_snapshot_captured"] and row["handoff_snapshot_field_count"] == 203
            for row in rows
        ),
        "infrastructure_failures": sum(row["infrastructure_failure"] for row in rows),
        "action_rejections": sum(row["action_rejection"] for row in rows),
        "post_terminal_env_steps": sum(row["post_terminal_env_step_count"] for row in rows),
        "automatic_retry": False,
        "prior_failed_branch_rerun": 0 if attempt == 2 else 1,
        "started_at_utc": started,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "branch_rows_sha256": sha256_file(rows_path),
    }
    completion["completion_sha256"] = sha256_json(completion)
    _atomic_json(recovery / f"F7_D_PILOT_RECOVERY_ATTEMPT_{attempt}_COMPLETION.json", completion)
    return completion


def run(root: Path):
    return _run(root, attempt=2)


def run_attempt_3(root: Path):
    return _run(root, attempt=3)
