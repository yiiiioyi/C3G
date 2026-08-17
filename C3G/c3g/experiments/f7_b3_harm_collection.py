"""Execute the frozen F7-B3 Harm collection without changing Generator V1."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from c3g.experiments.f6_r2_execution import (
    EXPECTED_SERVICE_SHA256,
    _append_log,
    _atomic_json,
    _atomic_jsonl,
    _branch_directory,
    _branch_manifest,
    _json,
    _jsonl,
    _load_preserved_branch,
    _preflight as f6_service_preflight,
    _run_branch,
)
from c3g.experiments.f6_r2_protocol import FAMILIES, build_mapping
from c3g.utils.hashing import sha256_file, sha256_json


OUT = "outputs/f7_b_harm_collection_v1"
PREFLIGHT = "outputs/f7_generator_v1_label_preflight_v1"
FINAL_AUTHORITY = "F7_B_HARM_COLLECTION_AUTHORIZED_NOT_RUN"
PARENTS = (20, 13, 6, 24, 49, 35)
SLOTS = (0, 1, 2, 7)
ORDER = tuple(FAMILIES)
SLUG = {
    FAMILIES[0]: "oc",
    FAMILIES[1]: "world",
    FAMILIES[2]: "blind",
    FAMILIES[3]: "residual",
}


class F7B3Error(RuntimeError):
    pass


def _self_hash(doc: Mapping[str, Any], field: str) -> bool:
    return sha256_json({key: value for key, value in doc.items() if key != field}) == doc.get(field)


def _verify_preflight(root: Path, *, require_fresh_output: bool) -> dict[str, Any]:
    package = root / PREFLIGHT
    freeze = _json(package / "F7_A_GENERATOR_V1_FREEZE.json")
    labels = _json(package / "F7_B_COUNTERFACTUAL_LABEL_PROTOCOL.json")
    workload = _json(package / "F7_B_HARM_WORKLOAD.json")
    route = _json(package / "F7_B_HARM_COLLECTION_ROUTE.json")
    validation_path = package / "independent_validation_v1/F7_PREFLIGHT_INDEPENDENT_VALIDATION.json"
    validation = _json(validation_path)
    for doc, field, name in (
        (freeze, "document_sha256", "freeze"),
        (labels, "document_sha256", "label protocol"),
        (workload, "document_sha256", "workload"),
        (route, "route_sha256", "route"),
        (validation, "validation_sha256", "independent validation"),
    ):
        if not _self_hash(doc, field):
            raise F7B3Error(f"F7 preflight {name} self-hash drift")
    if route["status"] != FINAL_AUTHORITY or validation["status"] != "PASS" or validation["checks_passed"] != 23 or validation["checks_total"] != 23:
        raise F7B3Error("F7 preflight authority/validation is not canonical PASS")
    if [row["canonical_row"] for row in freeze["base_success_parents"]] != list(PARENTS):
        raise F7B3Error("Base-success parent order drift")
    if freeze["k4_freeze"]["selected_candidate_indices"] != list(SLOTS) or tuple(freeze["generator_v1"]["families"]) != ORDER:
        raise F7B3Error("K4/family freeze drift")
    if (workload["formal_branch_count"], workload["reuse_branch_registrations"], workload["new_simulator_branches"]) != (288, 72, 216):
        raise F7B3Error("authoritative workload drift")
    if any(workload["current_execution"].values()):
        raise F7B3Error("preflight execution boundary is not zero")
    for item in freeze["discovery_raw_evidence"]["files"]:
        if sha256_file(root / item["path"]) != item["sha256"]:
            raise F7B3Error(f"Discovery evidence drift: {item['path']}")
    mapping_lock = freeze["generator_v1"]["candidate_mapping"]
    if sha256_file(root / mapping_lock["path"]) != mapping_lock["sha256"]:
        raise F7B3Error("V1 candidate mapping drift")
    for item in freeze["generator_v1"]["source_authorities"]:
        if sha256_file(root / item["path"]) != item["sha256"]:
            raise F7B3Error(f"Generator authority drift: {item['path']}")
    bank = freeze["generator_v1"]["anchor_bank_snapshot"]
    current_files = []
    for path in sorted((root / bank["path"]).rglob("*")):
        if path.is_file():
            current_files.append({
                "path": path.relative_to(root).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            })
    if len(current_files) != bank["file_count"] or sha256_json(current_files) != bank["tree_sha256"]:
        raise F7B3Error("Anchor Bank snapshot drift")
    output = root / OUT
    if require_fresh_output and output.exists():
        raise F7B3Error(f"F7-B3 output is not fresh: {output}")
    return {"freeze": freeze, "labels": labels, "workload": workload, "route": route, "validation_path": validation_path}


def _parent_rows(root: Path, freeze: Mapping[str, Any]) -> list[dict[str, Any]]:
    geometry = {row["canonical_row"]: row for row in _jsonl(root / "outputs/f6_r1_task5_geometry_expansion/geometry_fingerprint_rows.jsonl")}
    rows: list[dict[str, Any]] = []
    for selected in freeze["base_success_parents"]:
        row_id = int(selected["canonical_row"])
        snapshot = selected["parent_snapshot"]
        if row_id not in PARENTS or snapshot["decision_index"] != 0 or snapshot["environment_timestep"] != 10 or snapshot["remaining_horizon"] != 390:
            raise F7B3Error(f"frozen parent boundary drift: row {row_id}")
        for repeat in range(3):
            source = root / f"outputs/f6_r1_task5_geometry_expansion/base_branches/row-{row_id:02d}/repeat-{repeat}"
            summary = _json(source / "branch_summary.json")
            boundary = _jsonl(source / "decision_boundaries.jsonl")[0]
            if (
                not summary["terminal_success"]
                or summary["service_identity_sha256"] != EXPECTED_SERVICE_SHA256
                or boundary["state_closure_hash"] != snapshot["state_closure_sha256"]
                or boundary["observation_hash"] != snapshot["observation_sha256"]
                or boundary["decision_index"] != 0
            ):
                raise F7B3Error(f"Base-success source drift: row {row_id} repeat {repeat}")
        geom = geometry[row_id]
        rows.append({
            "canonical_row": row_id,
            "split": "f7_base_success",
            "geometry_bin": selected["geometry_bin"],
            "geometry_fingerprint": selected["geometry_fingerprint"],
            "parent_id": f"task5-row-{row_id:02d}-decision-000",
            "parent_decision_index": 0,
            "parent_environment_timestep": 10,
            "parent_remaining_horizon": 390,
            "parent_state_closure_sha256": snapshot["state_closure_sha256"],
            "parent_observation_sha256": snapshot["observation_sha256"],
            "selection_rank": selected["selection_rank"],
            "matched_failure_parent_row": selected["matched_failure_parent_row"],
            "initial_pose_identity_sha256": next(
                row["initial_pose_identity_sha256"]
                for row in _json(root / "outputs/f6_r1_task5_geometry_expansion/stable_success_geometry_inventory.json")["rows"]
                if row["canonical_row"] == row_id
            ),
            "geometry_scalar_features": {key: geom[key] for key in ("source_target_xy_distance_m", "initial_eef_to_bowl_distance_m", "minimum_workspace_margin_m")},
            "candidate_outcome_fields_read": 0,
        })
    if [row["canonical_row"] for row in rows] != list(PARENTS):
        raise F7B3Error("parent construction order drift")
    return rows


def prepare(root: Path) -> dict[str, Any]:
    root = root.resolve()
    authority = _verify_preflight(root, require_fresh_output=True)
    # Includes frozen source checks plus live service health/identity, but performs no reset.
    service = f6_service_preflight(root, "c1_oc")
    if service["identity_sha"] != EXPECTED_SERVICE_SHA256:
        raise F7B3Error("service identity drift")
    parents = _parent_rows(root, authority["freeze"])
    full_mapping = build_mapping(root, parents)
    mapping = [row for row in full_mapping if int(row["candidate_index"]) in SLOTS]
    if len(mapping) != 96 or len({row["coordinate_id"] for row in mapping}) != 96:
        raise F7B3Error("F7-B3 mapping is not 6x4x4")
    if any(row["candidate_outcome_fields_read"] != 0 for row in mapping):
        raise F7B3Error("candidate outcome read during mapping")
    output = root / OUT
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".f7_b_harm_collection_v1.", dir=output.parent))
    try:
        parent_doc = {
            "schema_version": "c3g_f7_b3_base_success_parent_inventory_v1",
            "status": "FROZEN_6_OF_6",
            "rows": parents,
            "parent_count": 6,
            "selection_mutation": 0,
        }
        _atomic_json(staging / "F7_B3_BASE_SUCCESS_PARENT_INVENTORY.json", parent_doc)
        _atomic_jsonl(staging / "F7_B_HARM_CANDIDATE_MAPPING.jsonl", mapping)
        t0 = {
            "schema_version": "c3g_f7_b3_t0_evidence_lock_v1",
            "status": "F7_B3_T0_PASS_AUTHORIZED_TO_EXECUTE_ONCE",
            "authority_route": FINAL_AUTHORITY,
            "authority_files": {
                name: sha256_file(root / PREFLIGHT / name)
                for name in (
                    "F7_A_GENERATOR_V1_FREEZE.json",
                    "F7_B_COUNTERFACTUAL_LABEL_PROTOCOL.json",
                    "F7_B_HARM_WORKLOAD.json",
                    "F7_B_HARM_COLLECTION_ROUTE.json",
                )
            },
            "preflight_validation_sha256": sha256_file(authority["validation_path"]),
            "post_publication_read_only_recomputation": "PASS",
            "parents": list(PARENTS),
            "families": list(ORDER),
            "candidate_slots": list(SLOTS),
            "repeats": [0, 1, 2],
            "workload": {"formal": 288, "reuse": 72, "new": 216},
            "mapping_coordinates": 96,
            "mapping_sha256": sha256_file(staging / "F7_B_HARM_CANDIDATE_MAPPING.jsonl"),
            "parent_inventory_sha256": sha256_file(staging / "F7_B3_BASE_SUCCESS_PARENT_INVENTORY.json"),
            "service_health": service["health"],
            "service_identity_sha256": service["identity_sha"],
            "execution_counts_at_t0": {"simulator_resets": 0, "simulator_steps": 0, "provider_requests": 0, "reuse_registrations": 0},
            "forbidden": {"discovery_rerun": 0, "calibration": 0, "locked": 0, "generator_v2": 0, "bank_mutation": 0, "tuning": 0, "training": 0},
            "automatic_retry": False,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        t0["t0_sha256"] = sha256_json(t0)
        _atomic_json(staging / "F7_B3_T0_EVIDENCE_LOCK.json", t0)
        manifest = {
            "schema_version": "c3g_f7_b3_t0_manifest_v1",
            "status": "PASS",
            "files_sha256": {
                path.name: sha256_file(path)
                for path in sorted(staging.iterdir()) if path.is_file()
            },
        }
        manifest["manifest_sha256"] = sha256_json(manifest)
        _atomic_json(staging / "F7_B3_T0_MANIFEST.json", manifest)
        os.replace(staging, output)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return {"status": "F7_B3_T0_PASS_AUTHORIZED_TO_EXECUTE_ONCE", "mapping": 96, "formal": 288, "reuse": 72, "new": 216}


def _verify_execution_root(root: Path) -> tuple[Path, dict[str, Any], list[dict[str, Any]], dict[tuple[int, str, int], dict[str, Any]]]:
    authority = _verify_preflight(root, require_fresh_output=False)
    output = root / OUT
    t0 = _json(output / "F7_B3_T0_EVIDENCE_LOCK.json")
    manifest = _json(output / "F7_B3_T0_MANIFEST.json")
    if not _self_hash(t0, "t0_sha256") or not _self_hash(manifest, "manifest_sha256"):
        raise F7B3Error("T0 self-hash drift")
    if any(sha256_file(output / name) != expected for name, expected in manifest["files_sha256"].items()):
        raise F7B3Error("T0 file drift")
    parents = _json(output / "F7_B3_BASE_SUCCESS_PARENT_INVENTORY.json")["rows"]
    mapping = _jsonl(output / "F7_B_HARM_CANDIDATE_MAPPING.jsonl")
    if sha256_file(output / "F7_B_HARM_CANDIDATE_MAPPING.jsonl") != t0["mapping_sha256"] or len(mapping) != 96:
        raise F7B3Error("F7-B3 mapping drift")
    mapping_by = {(int(row["canonical_row"]), row["family_id"], int(row["candidate_index"])): row for row in mapping}
    if len(mapping_by) != 96:
        raise F7B3Error("F7-B3 mapping duplicate")
    return output, authority, parents, mapping_by


def _materialize_success_reuse(root: Path, output: Path, parent: Mapping[str, Any], family: str, coordinate: Mapping[str, Any], repeat: int, commit: str) -> dict[str, Any]:
    row = int(parent["canonical_row"])
    branch_id = f"{SLUG[family]}-row-{row:02d}-candidate-00-repeat-{repeat}"
    final = _branch_directory(output, family, row, 0, repeat)
    temporary = final.with_name(f".repeat-{repeat}.tmp")
    if final.exists() or temporary.exists():
        raise F7B3Error(f"reuse path is not fresh: {branch_id}")
    source = root / f"outputs/f6_r1_task5_geometry_expansion/base_branches/row-{row:02d}/repeat-{repeat}"
    source_summary = _json(source / "branch_summary.json")
    source_boundary = _jsonl(source / "decision_boundaries.jsonl")[0]
    if (
        not source_summary["terminal_success"]
        or source_summary["service_identity_sha256"] != EXPECTED_SERVICE_SHA256
        or source_boundary["state_closure_hash"] != parent["parent_state_closure_sha256"]
        or source_boundary["observation_hash"] != parent["parent_observation_sha256"]
    ):
        raise F7B3Error(f"reuse provenance drift: {branch_id}")
    summary = {
        "schema_version": "c3g_f7_b3_branch_summary_v1",
        "status": "COMPLETE_READ_ONLY_BASE_REUSE",
        "branch_id": branch_id,
        "family_id": family,
        "canonical_row": row,
        "split": "f7_base_success",
        "candidate_index": 0,
        "repeat": repeat,
        "base_evidence_reused": True,
        "source_branch_summary_path": source.relative_to(root).as_posix() + "/branch_summary.json",
        "source_branch_summary_sha256": sha256_file(source / "branch_summary.json"),
        "source_branch_manifest_sha256": sha256_file(source / "branch_manifest.json"),
        "source_boundary_sha256": sha256_file(source / "decision_boundaries.jsonl"),
        "parent_state_closure_sha256": parent["parent_state_closure_sha256"],
        "parent_observation_sha256": parent["parent_observation_sha256"],
        "mapping_coordinate_sha256": coordinate["coordinate_sha256"],
        "candidate_descriptor_sha256": sha256_json(coordinate["descriptor"]),
        "base_policy_identity_sha256": EXPECTED_SERVICE_SHA256,
        "maximum_intervention_duration": 0,
        "intervention_steps_executed": 0,
        "simulator_reset_count": 0,
        "simulator_step_count": 0,
        "provider_request_count": 0,
        "terminal_success": True,
        "termination_reason": source_summary["termination_reason"],
        "final_environment_timestep": source_summary["terminal_timestep"],
        "maximum_reached_stage": source_summary["maximum_reached_stage"],
        "action_sequence_hash": source_summary["action_sequence_hash"],
        "action_rejection": False,
        "infrastructure_failure": False,
        "post_terminal_env_step_count": source_summary["post_terminal_step_attempts"],
        "post_terminal_provider_request_count": source_summary["provider_calls_after_terminal"],
        "service_identity_sha256": source_summary["service_identity_sha256"],
        "service_identity_drift": False,
        "automatic_retry": False,
        "collector_git_commit": commit,
    }
    temporary.mkdir(parents=True)
    _atomic_json(temporary / "branch_summary.json", summary)
    _atomic_jsonl(temporary / "step_rows.jsonl", [])
    _atomic_jsonl(temporary / "provider_rows.jsonl", [])
    _atomic_json(temporary / "reuse_provenance.json", {
        "read_only": True,
        "source_directory": source.relative_to(root).as_posix(),
        "source_files_sha256": {path.name: sha256_file(path) for path in sorted(source.iterdir()) if path.is_file()},
        "outcome_recomputed": False,
    })
    (temporary / "stdout.log").write_text(f"read_only_reuse_registered={branch_id}\n")
    (temporary / "stderr.log").write_text("")
    _atomic_json(temporary / "launcher.json", {"schema_version": "c3g_f7_b3_branch_launcher_v1", "branch_id": branch_id, "launcher_exit_code": 0, "python_runner_complete": True, "automatic_retry": False})
    _branch_manifest(temporary, branch_id)
    final.parent.mkdir(parents=True, exist_ok=True)
    temporary.replace(final)
    return summary


def run_family(root: Path, family: str, *, recovery_attempt_2: bool = False) -> dict[str, Any]:
    root = root.resolve()
    if family not in ORDER:
        raise F7B3Error(f"unknown family: {family}")
    output, _, parents, mapping_by = _verify_execution_root(root)
    index = ORDER.index(family)
    for prior in ORDER[:index]:
        validation = output / f"family_validation/{SLUG[prior]}_v1/F7_B3_{SLUG[prior].upper()}_INDEPENDENT_VALIDATION.json"
        if not validation.is_file() or _json(validation).get("status") != "PASS":
            raise F7B3Error(f"prior family validation missing: {prior}")
    completion_path = output / f"F7_B3_{SLUG[family].upper()}_COMPLETION.json"
    family_root = output / "branches" / SLUG[family]
    preserved_keys: set[tuple[int, int, int]] = set()
    if recovery_attempt_2:
        if family != FAMILIES[0]:
            raise F7B3Error("recovery attempt-2 is authorized only for the interrupted OC family")
        blocked_route = _json(output / "F7_B3_ROUTE.json")
        recovery_validation = output / "recovery_attempt_2_v1/F7_B3_RECOVERY_INDEPENDENT_VALIDATION.json"
        failed_temp = output / "branches/oc/row-20/candidate-01/.repeat-0.f7-b3.tmp.failed"
        expected_prefix = {
            (20, 0, repeat) for repeat in range(3)
        }
        observed_summaries = []
        if family_root.exists():
            observed_summaries = [_json(path) for path in sorted(family_root.rglob("branch_summary.json"))]
        observed_keys = {(int(row["canonical_row"]), int(row["candidate_index"]), int(row["repeat"])) for row in observed_summaries}
        if (
            blocked_route.get("status") != "F7_B_INFRASTRUCTURE_BLOCKED"
            or blocked_route.get("recovery_authorized") is not False
            or not recovery_validation.is_file()
            or _json(recovery_validation).get("status") != "PASS"
            or observed_keys != expected_prefix
            or any(not row["base_evidence_reused"] or row["simulator_reset_count"] or row["provider_request_count"] for row in observed_summaries)
            or not failed_temp.is_dir()
            or any(failed_temp.iterdir())
            or completion_path.exists()
        ):
            raise F7B3Error("recovery attempt-2 authority or exact preserved prefix drift")
        preserved_keys = expected_prefix
    elif completion_path.exists() or family_root.exists():
        raise F7B3Error(f"family is not fresh; automatic retry forbidden: {family}")
    service = f6_service_preflight(root, "c1_oc")
    controller = _json(root / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json")["closed_loop_controller"]
    graphs = {
        "source_template_row0": _json(root / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"),
        "source_template_row4": _json(root / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json"),
    }
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    started = datetime.now(timezone.utc).isoformat()
    recovery_doc = _json(output / "recovery_attempt_2_v1/F7_B3_RECOVERY_ENVIRONMENT_LOCK.json") if recovery_attempt_2 else None
    _append_log(output / "F7_B3_EXECUTION.log", f"family_started={family} at={started} collector_commit={commit} automatic_retry=false recovery_attempt_2={str(recovery_attempt_2).lower()} preserved_prefix={len(preserved_keys)}")
    branches: list[dict[str, Any]] = []
    try:
        for parent in parents:
            row = int(parent["canonical_row"])
            for candidate in SLOTS:
                coordinate = mapping_by[(row, family, candidate)]
                for repeat in range(3):
                    key = (row, candidate, repeat)
                    if key in preserved_keys:
                        summary = _load_preserved_branch(_branch_directory(output, family, row, candidate, repeat))
                    elif candidate == 0:
                        summary = _materialize_success_reuse(root, output, parent, family, coordinate, repeat, commit)
                    else:
                        summary = _run_branch(
                            root=root,
                            output=output,
                            family=family,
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
                            temporary_namespace="f7-b3",
                            summary_extras={
                                "schema_version": "c3g_f7_b3_branch_summary_v1",
                                "split": "f7_base_success",
                                "candidate_descriptor_sha256": sha256_json(coordinate["descriptor"]),
                                "base_policy_identity_sha256": EXPECTED_SERVICE_SHA256,
                                "action_rejection": False,
                                "infrastructure_failure": False,
                                "python_environment_identity_sha256": recovery_doc["environment_identity_sha256"] if recovery_doc else None,
                                "canonical_python": recovery_doc["canonical_python"]["exact_path"] if recovery_doc else None,
                                "simulator_task_definition_identity_sha256": "0c63b5ce16374ff83d2b46f9a06e4406cfb1386927e6288f514e878d80c23dd0",
                            },
                            write_branch_launcher_artifacts=True,
                        )
                    branches.append(summary)
                    _append_log(output / "F7_B3_EXECUTION.log", f"branch_complete={summary['branch_id']} success={str(summary['terminal_success']).lower()} reuse={str(summary['base_evidence_reused']).lower()} steps={summary['simulator_step_count']} preserved={str(key in preserved_keys).lower()}")
    except Exception as exc:
        failure = {
            "schema_version": "c3g_f7_b3_infrastructure_failure_v1",
            "status": "F7_B_INFRASTRUCTURE_BLOCKED",
            "family": family,
            "completed_branch_count": len(branches),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "automatic_retry": False,
            "failed_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        failure["failure_sha256"] = sha256_json(failure)
        failure_name = f"F7_B3_{SLUG[family].upper()}_RECOVERY_ATTEMPT_2_FAILURE_LOCK.json" if recovery_attempt_2 else f"F7_B3_{SLUG[family].upper()}_FAILURE_LOCK.json"
        _atomic_json(output / failure_name, failure)
        raise
    if len(branches) != 72:
        raise F7B3Error(f"family formal count drift: {len(branches)}")
    rows_path = output / f"F7_B3_{SLUG[family].upper()}_BRANCH_ROWS.jsonl"
    _atomic_jsonl(rows_path, branches)
    completion = {
        "schema_version": "c3g_f7_b3_family_completion_v1",
        "status": f"F7_B3_{SLUG[family].upper()}_COMPLETE",
        "family_id": family,
        "formal_branch_count": 72,
        "reuse_branch_count": sum(row["base_evidence_reused"] for row in branches),
        "new_simulator_branch_count": sum(not row["base_evidence_reused"] for row in branches),
        "simulator_resets": sum(row["simulator_reset_count"] for row in branches),
        "simulator_steps": sum(row["simulator_step_count"] for row in branches),
        "provider_requests": sum(row["provider_request_count"] for row in branches),
        "terminal_success_branches": sum(row["terminal_success"] for row in branches),
        "infrastructure_failures": sum(row["infrastructure_failure"] for row in branches),
        "action_rejections": sum(row["action_rejection"] for row in branches),
        "post_terminal_violations": sum(bool(row["post_terminal_env_step_count"] or row["post_terminal_provider_request_count"]) for row in branches),
        "automatic_retry": False,
        "recovery_from_attempt_1": recovery_attempt_2,
        "preserved_prefix_rows": len(preserved_keys),
        "rerun_prefix_rows": 0,
        "service_identity_sha256": service["identity_sha"],
        "collector_git_commit": commit,
        "started_at_utc": started,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "branch_rows_sha256": sha256_file(rows_path),
    }
    completion["completion_sha256"] = sha256_json(completion)
    _atomic_json(completion_path, completion)
    _append_log(output / "F7_B3_EXECUTION.log", f"family_completed={family} formal=72 reuse=18 new=54 automatic_retry=false recovery_attempt_2={str(recovery_attempt_2).lower()} preserved_prefix={len(preserved_keys)} rerun_prefix=0")
    return completion
