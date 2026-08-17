"""Pure-offline F4-A1-R0 protocol repair artifact builder."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from c3g.utils.hashing import sha256_file, sha256_json


OUTPUT = Path("outputs/f4_a1_r0_protocol_repair")
PASS = "F4_A1_R0_PROTOCOL_REPAIR_PASS"
INCOMPLETE = "F4_A1_R0_PROTOCOL_STILL_INCOMPLETE"
CONFLICT = "F4_A1_R0_UNRESOLVED_CONTRACT_CONFLICT"
NEXT = "F4_A1A_RAW_SUCCESS_COLLECTION_AUTHORIZED_NOT_RUN"
PROTOCOLS = {
    "repair": "protocols/F4_A1_R0_PROTOCOL_REPAIR.json",
    "a1a": "protocols/F4_A1A_RAW_SUCCESS_COLLECTION_PROTOCOL.json",
    "a1b": "protocols/F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL.json",
    "a1c": "protocols/F4_A1C_SKILL_BANK_BUILD_PROTOCOL.json",
}
STAGES = [
    "S0_MOVE_TO_PREGRASP", "S1_ALIGN_WITH_BOWL", "S2_DESCEND_TO_CONTACT",
    "S3_CLOSE_AND_HOLD", "S4_VERIFY_GRASP", "S5_INITIAL_LIFT", "S6_HANDOFF_TO_PI05",
]


class F4A1R0Error(RuntimeError):
    pass


def _json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _atomic_json(path: Path, value: Any) -> None:
    _atomic(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


def _git_clean(root: Path) -> bool:
    return not subprocess.run(
        ["git", "status", "--porcelain"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()


def _git_head(root: Path) -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()


def _canonical_manifest(value: Mapping[str, Any]) -> str:
    return sha256_json({key: item for key, item in value.items() if key != "manifest_sha256"})


def verify_preflight(root: Path) -> dict[str, Any]:
    repair, a1a, a1b, a1c = (_json(root / PROTOCOLS[key]) for key in ("repair", "a1a", "a1b", "a1c"))
    execution = _json(root / "F4_A1_R0_EXECUTION_PROTOCOL.json")
    blocked = _json(root / "F4_A1_PROTOCOL_PREFLIGHT.json")
    checks: dict[str, bool] = {}
    checks["old_block_preserved"] = bool(
        blocked["status"] == "F4_A1_BLOCKED_PROTOCOL_INCOMPLETE"
        and sha256_file(root / "F4_A1_PROTOCOL_PREFLIGHT.json") == repair["historical_block_preserved"]["artifact_sha256"]
    )
    legacy = repair["legacy_protocol_marker"]
    checks["legacy_protocol_byte_exact_and_marked"] = bool(
        sha256_file(root / legacy["path"]) == legacy["sha256"]
        and legacy["markers"] == ["SUPERSEDED_AFTER_BLOCKED_PREFLIGHT", "NOT_EXECUTED", "PRESERVED"]
        and legacy["in_place_modified"] is False
    )
    checks["execution_source_hashes_exact"] = all(
        (root / path).is_file() and sha256_file(root / path) == digest
        for path, digest in execution["source_sha256"].items()
    )
    checks["execution_input_hashes_exact"] = all(
        (Path(path) if Path(path).is_absolute() else root / path).is_file()
        and sha256_file(Path(path) if Path(path).is_absolute() else root / path) == digest
        for path, digest in execution["input_sha256"].items()
    )
    checks["source_lock_commit_is_ancestor"] = subprocess.run(
        ["git", "merge-base", "--is-ancestor", execution["source_lock_commit"], "HEAD"], cwd=root
    ).returncode == 0
    checks["execution_zero_counts_frozen"] = execution["execution_counts"] == {
        "simulator_resets": 0, "environment_steps": 0, "provider_requests": 0,
        "successful_rollouts": 0, "candidate_branches": 0, "f4_a2_branches": 0,
        "critic_training_runs": 0,
    }
    checks["explicit_attempt_authorization"] = bool(
        execution["status"] == "AUTHORIZED_OFFLINE_PROTOCOL_REPAIR_ATTEMPT_2"
        and execution.get("attempt_history", {}).get("attempt_2") == "EXPLICITLY_AUTHORIZED_NOT_RUN"
    )
    checks["three_stage_split_exact"] = repair["three_stage_order"] == [
        "F4-A1a_RAW_SUCCESS_TRAJECTORY_COLLECTION",
        "F4-A1b_OFFLINE_THRESHOLD_CALIBRATION",
        "F4-A1c_OBJECT_CENTRIC_SKILL_BANK_BUILD",
    ]
    checks["a1a_raw_only"] = bool(
        a1a["se3_raw_acceptance"]["segmentation_thresholds_required"] is False
        and "skill_segmentation" in a1a["explicitly_forbidden"]
    )
    base_authority = a1a["accepted_base_screen_authority"]
    checks["accepted_base_screen_files_exact"] = all(
        sha256_file(root / base_authority[key]["path"]) == base_authority[key]["sha256"]
        for key in ("manifest", "report", "per_episode_rows")
    )
    with (root / base_authority["per_episode_rows"]["path"]).open("r", encoding="utf-8") as handle:
        base_rows = [json.loads(line) for line in handle if line.strip()]
    selected_rows = {
        int(row["episode_index"]): row for row in base_rows
        if row.get("suite") == "libero_spatial_swap" and int(row.get("task_id", -1)) == 5
        and int(row.get("episode_index", -1)) in (0, 4)
    }
    checks["accepted_success_rows_0_4_identity_exact"] = bool(
        set(selected_rows) == {0, 4}
        and all(selected_rows[index]["terminal_success"] is True for index in (0, 4))
        and all(
            selected_rows[index][field] == base_authority["source_rows"][f"row_{index}"][field]
            for index in (0, 4)
            for field in ("environment_seed", "position_init_state_identity_sha256", "initial_state_closure_hash", "initial_observation_hash")
        )
        and all(selected_rows[index]["service_identity_sha256"] == base_authority["service_identity_sha256"] for index in (0, 4))
    )
    checks["a1b_offline_only"] = not any(a1b["runtime_boundaries"].values())
    checks["a1c_dependency_gate"] = bool(
        a1c["input_gate"]["A1a_independent_validation"] == "F4_A1A_INDEPENDENT_VALIDATION_PASS"
        and a1c["input_gate"]["A1b_independent_validation"] == "F4_A1B_INDEPENDENT_VALIDATION_PASS"
    )
    checks["s6_resolved"] = bool(
        repair["stage_enum"] == STAGES
        and repair["s6_contract"]["semantic_role"] == "HANDOFF_CONTINUATION"
        and a1c["stage_enum"] == STAGES
    )
    checks["se3_and_quaternion_complete"] = bool(
        a1b["se3_convention"]["matrix_is_identity_authority"]
        and a1b["se3_convention"]["canonical_quaternion"]["element_order"] == "xyzw"
        and all(value is not None for value in a1b["se3_convention"]["validation_tolerances"].values())
    )
    checks["repeat_contract_exact"] = len(a1a["repeat_exact_fields"]) == 23
    checks["calibration_constants_complete"] = all(
        value is not None for value in a1b["fixed_preregistered_constants"].values()
    )
    checks["authority_files_exact"] = all(
        (Path(item["path"]) if Path(item["path"]).is_absolute() else root / item["path"]).is_file()
        and sha256_file(Path(item["path"]) if Path(item["path"]).is_absolute() else root / item["path"]) == item["sha256"]
        for item in a1b["authority_files"].values()
    )
    checks["zero_execution_boundaries"] = not any(repair["execution_boundaries"].values())
    checks["f4_a2_and_critic_not_run"] = bool(
        _json(root / "protocols/F4_A2_PRIVILEGED_OCS_C3G_UPPER_BOUND_PROTOCOL.json")["status"] == "FROZEN_NOT_AUTHORIZED_NOT_RUN"
        and _json(root / "protocols/F4_OCS_C3G_METHOD_PROTOCOL.json")["critic_training_authorized"] is False
    )
    checks["git_clean"] = _git_clean(root)
    checks["output_fresh"] = not (root / OUTPUT).exists()
    checks["all_checks_pass"] = all(checks.values())
    return {"checks": checks, "repair": repair, "a1a": a1a, "a1b": a1b, "a1c": a1c}


def _report_md(report: Mapping[str, Any]) -> str:
    rows = report["summary_table"]
    lines = [
        "# F4-A1-R0 Protocol Repair Report", "", "## Material Passport", "",
        "- Origin skill: academic-research-suite/experiment-agent",
        "- Origin mode: validate", "- Verification status: PENDING_INDEPENDENT_VALIDATION", "",
        f"Status: `{report['status']}`", "", "| Item | Result |", "|---|---:|",
    ]
    lines.extend(f"| {key} | {str(value).lower() if isinstance(value, bool) else value} |" for key, value in rows.items())
    lines.extend(["", f"Next: `{report['next_status']}`. A1a was not run.", ""])
    return "\n".join(lines)


def run_repair(*, repo_root: Path | str) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    preflight = verify_preflight(root)
    if not preflight["checks"]["all_checks_pass"]:
        raise F4A1R0Error(f"{INCOMPLETE}: {preflight['checks']}")
    output = root / OUTPUT
    output.mkdir(parents=True)
    repair, a1a, a1b, a1c = (preflight[key] for key in ("repair", "a1a", "a1b", "a1c"))
    protocol_inventory = {
        "schema_version": "c3g_f4_a1_r0_field_inventory_v1",
        "three_stage_split": repair["three_stage_order"],
        "protocols": {key: PROTOCOLS[key] for key in PROTOCOLS},
        "resolved_fields": {
            "raw_collection_workload": "A1a.workload",
            "raw_step_and_decision_fields": "A1a.required_*_fields",
            "repeat_exact": "A1a.repeat_exact_fields",
            "se3_quaternion": "A1b.se3_convention",
            "calibration_algorithms": "A1b.calibration_algorithms",
            "workspace_continuity": "A1b.workspace_and_continuity_derivation",
            "stage_and_template_contract": "A1c.stage_enum and canonical_template_rules",
        },
        "missing_fields": [],
    }
    inherited = {
        "schema_version": "c3g_f4_a1_r0_inherited_authority_v1",
        "historical_block": repair["historical_block_preserved"],
        "legacy_protocol": repair["legacy_protocol_marker"],
        "task": a1a["workload"],
        "accepted_base_screen_authority": a1a["accepted_base_screen_authority"],
        "authority_files": a1b["authority_files"],
        "f3_d_negative_result_preserved": {"oracle_at_8": 0.0, "opportunity_at_8": 0.0, "generator": "STOPPED"},
        "f4_a2": "NOT_RUN", "critic": "NOT_AUTHORIZED", "formal_heldout": "NOT_RUN",
    }
    dependency = {
        "schema_version": "c3g_f4_a1_r0_dependency_graph_v1",
        "nodes": ["A1a", "A1a_IV", "A1b", "A1b_IV", "A1c", "A1c_IV", "F4-A2"],
        "edges": [
            ["A1a", "A1a_IV"], ["A1a_IV", "A1b"], ["A1b", "A1b_IV"],
            ["A1b_IV", "A1c"], ["A1c", "A1c_IV"], ["A1c_IV", "F4-A2"],
        ],
        "failure_or_candidate_edges": [],
        "automatic_execution_edges": [],
    }
    artifacts = {
        "protocol_field_inventory.json": protocol_inventory,
        "inherited_authority_fields.json": inherited,
        "resolved_s6_contract.json": repair["s6_contract"],
        "se3_convention_audit.json": {"schema_version": "c3g_f4_a1_r0_se3_audit_v1", **a1b["se3_convention"], "authority_files": a1b["authority_files"]},
        "repeat_exact_contract.json": {"schema_version": "c3g_f4_a1_r0_repeat_exact_v1", "fields": a1a["repeat_exact_fields"], "policy": a1a["repeat_exactness_policy"]},
        "threshold_calibration_algorithm.json": {"schema_version": "c3g_f4_a1_r0_threshold_algorithm_v1", "fixed_constants": a1b["fixed_preregistered_constants"], "algorithms": a1b["calibration_algorithms"], "input_gate": a1b["input_gate"]},
        "workspace_continuity_authority.json": {"schema_version": "c3g_f4_a1_r0_workspace_authority_v1", "authority_files": a1b["authority_files"], "derivation": a1b["workspace_and_continuity_derivation"]},
        "protocol_cross_stage_dependency_graph.json": dependency,
    }
    for name, value in artifacts.items():
        _atomic_json(output / name, value)
    summary = {
        "Old blocked protocol preserved": True,
        "Three-stage split complete": True,
        "A1a independent of segmentation thresholds": True,
        "A1b deterministic calibration algorithm complete": True,
        "A1c dependency gate complete": True,
        "S6 conflict resolved": True,
        "SE(3) convention complete": True,
        "Quaternion convention complete": True,
        "Repeat-exact fields frozen": True,
        "Workspace authority frozen": True,
        "Continuity derivation frozen": True,
        "Failure outcomes used for calibration": False,
        "Simulator resets": 0,
        "Provider requests": 0,
        "F4-A2 run": False,
        "Critic trained": False,
        "Final route": PASS,
    }
    report = {
        "schema_version": "c3g_f4_a1_r0_report_v1", "status": PASS, "next_status": NEXT,
        "material_passport": {"origin_skill": "academic-research-suite/experiment-agent", "origin_mode": "validate", "verification_status": "PENDING_INDEPENDENT_VALIDATION", "version_label": "f4_a1_r0_protocol_repair_v1"},
        "preflight_checks": preflight["checks"], "summary_table": summary,
        "protocol_sha256": {key: sha256_file(root / path) for key, path in PROTOCOLS.items()},
        "execution_counts": repair["execution_boundaries"], "a1a_executed": False,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    _atomic_json(output / "F4_A1_R0_REPORT.json", report)
    _atomic(output / "F4_A1_R0_REPORT.md", _report_md(report).encode())
    _atomic(output / "F4_A1_R0_EXECUTION.log", (
        f"started_completed_at_utc={datetime.now(timezone.utc).isoformat()}\n"
        f"git_commit={_git_head(root)}\nmode=offline_protocol_repair\n"
        "simulator_resets=0\nenv_step=0\nprovider_requests=0\nsuccessful_rollouts=0\n"
        "candidate_branches=0\nf4_a2_branches=0\ncritic_training=0\n"
        f"status={PASS}\nnext_status={NEXT}\n"
    ).encode())
    return report


def write_final_manifest(root: Path, status: str) -> dict[str, Any]:
    output = root / OUTPUT
    files = {str(path.relative_to(output)): sha256_file(path) for path in sorted(output.rglob("*")) if path.is_file() and path.name != "F4_A1_R0_MANIFEST.json"}
    manifest = {
        "schema_version": "c3g_f4_a1_r0_manifest_v1", "status": status,
        "files_sha256": files,
        "protocol_files_sha256": {path: sha256_file(root / path) for path in PROTOCOLS.values()},
    }
    manifest["manifest_sha256"] = _canonical_manifest(manifest)
    _atomic_json(output / "F4_A1_R0_MANIFEST.json", manifest)
    return manifest
