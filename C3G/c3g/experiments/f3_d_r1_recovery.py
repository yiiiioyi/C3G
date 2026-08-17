"""Authorized F3-D-R1 suffix recovery and immutable 96-branch assembly."""

from __future__ import annotations

import json
import importlib.util
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from c3g.experiments.f2_r2_instrumented_replay import _json
from c3g.experiments.f3_d_candidate_truth import (
    BLOCKED,
    DECISIONS,
    PASS,
    PARENTS,
    _atomic_bytes,
    _atomic_json,
    _atomic_jsonl,
    _canonical_manifest_hash,
    _load_jsonl,
    _parent_dir,
    _run_branch,
    aggregate_metrics,
)
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.utils.hashing import sha256_file, sha256_json


R1_BLOCKED = "F3_D_R1_PIPELINE_BLOCKED"
INPUT_BLOCKED = "F3_D_R1_BLOCKED_INPUT_OR_PROTOCOL_DRIFT"
SERVICE_BLOCKED = "F3_D_R1_SERVICE_PREFLIGHT_BLOCKED"
ORIGINAL = Path("outputs/f3_d_candidate_truth_pilot")
RECOVERY = Path("outputs/f3_d_candidate_truth_recovery_r1")
COMPLETE = Path("outputs/f3_d_candidate_truth_complete")
WORK = Path("work/f3_d_candidate_truth_recovery_r1")
EXPECTED_ORIGINAL_ROOT = "c4df2b8a4c2f137c86091787d68b0c6642e3663c319fbb39cd3c33aba5a80da1"
EXPECTED_ORIGINAL_PROTOCOL = "fe0cbc7913b3ed4d38349bc4c17da4be7ccef0a31ac88a64ffc172d3efebf283"
EXPECTED_R0_PROTOCOL = "bd6375077a67781f86e2ae9b4e6e86074a118be55402a59137c8454013926d2f"
EXPECTED_IDENTITY = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
EXPECTED_PID = 656874
EXPECTED_PYTHON = "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python"


class F3DR1Error(RuntimeError):
    pass


def _git_head(root: Path) -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()


def _git_clean(root: Path) -> bool:
    return not subprocess.run(
        ["git", "status", "--porcelain"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()


def _coordinates() -> list[tuple[int, int, int]]:
    return [(parent, candidate, repeat) for parent in PARENTS for candidate in range(8) for repeat in range(3)]


def _branch_dirs(output: Path) -> list[Path]:
    return sorted(output.glob("branches/row-*/candidate-*/repeat-*"))


def _branch_record(path: Path, source: str, source_root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    summary = _json(path / "branch_summary.json")
    manifest = _json(path / "branch_manifest.json")
    if _canonical_manifest_hash(manifest) != manifest["manifest_sha256"]:
        raise F3DR1Error(f"branch manifest self-hash mismatch: {path}")
    if not all(sha256_file(path / relative) == expected for relative, expected in manifest["files_sha256"].items()):
        raise F3DR1Error(f"branch file hash mismatch: {path}")
    return summary, {
        "schema_version": "c3g_f3_d_unified_branch_reference_v1",
        "source": source,
        "source_branch_path": str(path.relative_to(source_root.parent.parent)),
        "branch_manifest_file_sha256": sha256_file(path / "branch_manifest.json"),
        "branch_manifest_canonical_sha256": manifest["manifest_sha256"],
        "branch_summary": summary,
    }


def _write_manifest(output: Path, name: str, status: str, schema: str) -> None:
    files = {
        str(path.relative_to(output)): sha256_file(path)
        for path in sorted(output.rglob("*"))
        if path.is_file() and path.name != name
    }
    manifest = {"schema_version": schema, "status": status, "files_sha256": files}
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(output / name, manifest)


def _verify_original(root: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    output = root / ORIGINAL
    if sha256_file(root / "F3_D_EXECUTION_PROTOCOL.json") != EXPECTED_ORIGINAL_PROTOCOL:
        raise F3DR1Error("original execution protocol drift")
    if sha256_file(output / "F3_D_MANIFEST.json") != EXPECTED_ORIGINAL_ROOT:
        raise F3DR1Error("original root manifest drift")
    manifest = _json(output / "F3_D_MANIFEST.json")
    if _canonical_manifest_hash(manifest) != manifest["manifest_sha256"]:
        raise F3DR1Error("original root manifest self-hash mismatch")
    if not all(sha256_file(output / relative) == expected for relative, expected in manifest["files_sha256"].items()):
        raise F3DR1Error("original registered file drift")
    summaries: list[dict[str, Any]] = []
    references: list[dict[str, Any]] = []
    for path in _branch_dirs(output):
        summary, reference = _branch_record(path, "original", output)
        summaries.append(summary)
        references.append(reference)
    observed = [(int(x["parent_row"]), int(x["candidate_index"]), int(x["repeat_index"])) for x in summaries]
    if observed != _coordinates()[:45]:
        raise F3DR1Error("original branches are not the exact immutable 45-coordinate prefix")
    return summaries, references


def verify_t0(root: Path, execution_protocol_path: Path) -> dict[str, Any]:
    """Read-only T0 plus allowed service GETs; no reset, step, or inference."""
    protocol = _json(execution_protocol_path)
    checks: dict[str, bool] = {}
    checks["authorization_exact"] = str(protocol.get("authorization", "")).startswith(
        "AUTHORIZED_F3_D_R1_ATTEMPT_"
    )
    checks["r0_protocol_exact"] = sha256_file(root / protocol["r0_resume_protocol_path"]) == EXPECTED_R0_PROTOCOL
    r0_output = root / "outputs/f3_d_timeout_recovery"
    r0_manifest = _json(r0_output / "F3_D_R0_MANIFEST.json")
    checks["r0_manifest_and_registered_files_exact"] = bool(
        _canonical_manifest_hash(r0_manifest) == r0_manifest["manifest_sha256"]
        and all(sha256_file(r0_output / relative) == expected for relative, expected in r0_manifest["files_sha256"].items())
    )
    r0_route = _json(r0_output / "F3_D_R0_RESUME_ELIGIBILITY.json")
    r0_validation = _json(r0_output / "F3_D_R0_INDEPENDENT_VALIDATION.json")
    checks["r0_route_ready"] = r0_route["final_route"] == "F3_D_R0_RESUME_PROTOCOL_READY"
    checks["r0_independent_validation_19_of_19"] = bool(
        r0_validation["status"] == "F3_D_R0_INDEPENDENT_VALIDATION_PASS"
        and len([key for key in r0_validation["checks"] if key != "all_checks_pass"]) == 19
        and all(r0_validation["checks"].values())
    )
    checks["original_execution_protocol_exact"] = sha256_file(root / "F3_D_EXECUTION_PROTOCOL.json") == EXPECTED_ORIGINAL_PROTOCOL
    checks["recovery_output_fresh"] = not (root / RECOVERY).exists()
    checks["complete_output_fresh"] = not (root / COMPLETE).exists()
    checks["work_fresh"] = not (root / WORK).exists()
    checks["git_clean"] = _git_clean(root)
    checks["source_lock_commit_is_ancestor"] = subprocess.run(
        ["git", "merge-base", "--is-ancestor", str(protocol["source_lock_commit"]), "HEAD"], cwd=root
    ).returncode == 0
    checks["source_hashes_exact"] = all(
        (root / relative).is_file() and sha256_file(root / relative) == expected
        for relative, expected in protocol["source_sha256"].items()
    )
    checks["runtime_interpreter_and_libero_exact"] = bool(
        Path(sys.executable).resolve() == Path(EXPECTED_PYTHON).resolve()
        and importlib.util.find_spec("libero") is not None
    )
    checks["runtime_environment_exact"] = all(
        os.environ.get(key) == value for key, value in protocol["runtime_environment"].items()
    )
    checks["exact_collection_command_frozen"] = protocol["exact_collection_command"] == (
        "C3G_DEVICE=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 "
        "MUJOCO_GL=glx PYOPENGL_PLATFORM=glx LIBGL_ALWAYS_SOFTWARE=1 "
        "MESA_LOADER_DRIVER_OVERRIDE=llvmpipe xvfb-run -a "
        "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python scripts/run_f3_d_r1_recovery.py"
    )
    checks["no_scientific_tuning"] = protocol["scientific_protocol_sha256"] == sha256_file(
        root / "protocols/F3_D_MIXED_K8_CANDIDATE_TRUTH_PROTOCOL.json"
    )
    checks["partial_outcomes_not_used_for_tuning"] = protocol["partial_outcomes_used_for_tuning"] is False
    checks["runtime_exact"] = protocol["runtime"] == {
        "candidate_execution_prefix": 10,
        "continuation_execution_prefix": 10,
        "max_environment_timestep": 400,
        "policy_seed": 0,
    }
    checks["boundaries_exact"] = bool(
        protocol["automatic_retry"] is False
        and protocol["critic_training_authorized"] is False
        and protocol["formal_held_out_authorized"] is False
    )
    original, _ = _verify_original(root)
    checks["original_45_exact"] = len(original) == 45
    candidates = _load_jsonl(root / "outputs/f3_c_stage_conditioned_k8/candidate_set_rows.jsonl")
    f3c = root / "outputs/f3_c_stage_conditioned_k8"
    f3c_manifest = _json(f3c / "F3_C_MANIFEST.json")
    checks["f3_c_manifest_and_32_candidates_exact"] = bool(
        len(candidates) == 32
        and _canonical_manifest_hash(f3c_manifest) == f3c_manifest["manifest_sha256"]
        and len(f3c_manifest["files_sha256"]) == 106
        and all(sha256_file(f3c / relative) == expected for relative, expected in f3c_manifest["files_sha256"].items())
    )
    canonical = _json(root / "outputs/f3_b_multi_parent_recoverability/canonical_parent_rows.json")
    canonical_by_row = {int(row["init_row"]): row for row in canonical}
    parents_exact = len(canonical) == 4 and sorted(canonical_by_row) == list(PARENTS)
    for parent_row in PARENTS:
        parent_dir = _parent_dir(root, parent_row)
        parent_metadata = _json(parent_dir / "parent_metadata.json")
        parent_manifest = _json(parent_dir / "PARENT_MANIFEST.json")
        frozen_parent = canonical_by_row.get(parent_row, {})
        parents_exact = parents_exact and bool(
            int(parent_metadata["decision_index"]) == DECISIONS[parent_row]
            and int(parent_metadata["snapshot_field_count"]) == 203
            and parent_metadata["snapshot_closure_sha256"] == frozen_parent.get("snapshot_hash")
            and parent_metadata["observation_bytes_sha256"] == frozen_parent.get("observation_hash")
            and _canonical_manifest_hash(parent_manifest) == parent_manifest["manifest_sha256"]
            and all(sha256_file(parent_dir / relative) == expected
                    for relative, expected in parent_manifest["files_sha256"].items())
        )
    checks["canonical_parents_4_exact"] = parents_exact
    remaining = [
        row for row in candidates
        if int(row["parent_row"]) > 2 or (int(row["parent_row"]) == 2 and int(row["candidate_index"]) >= 7)
    ]
    remaining_coordinates = [
        (int(row["parent_row"]), int(row["candidate_index"]), repeat)
        for row in remaining for repeat in range(3)
    ]
    checks["remaining_51_exact_suffix"] = remaining_coordinates == _coordinates()[45:]
    checks["failed_coordinate_and_temporary_exact"] = bool(
        (root / "outputs/f3_d_candidate_truth_pilot/branches/row-02/candidate-07/.repeat-0.tmp").is_dir()
        and not (root / "outputs/f3_d_candidate_truth_pilot/branches/row-02/candidate-07/repeat-0").exists()
    )
    checks["critic_absent"] = not any(
        path.is_file() for pattern in protocol["forbidden_critic_checkpoint_globs"] for path in root.glob(pattern)
    )

    base = _json(root / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json")
    config_path = root / base["authority"]["service_config"]
    config = _json(config_path)
    checks["service_transport_authority_exact"] = bool(
        sha256_file(config_path) == base["authority"]["service_config_sha256"]
        and config["base_url"] == "http://127.0.0.1:8765"
        and config["health_path"] == "/health"
        and config["identity_path"] == "/identity"
        and config["inference_path"] == "/actions"
        and float(config["timeout_seconds"]) == 120.0
        and float(protocol["client_timeout_seconds"]) == 120.0
    )
    pre_service_pass = all(checks.values())
    if not pre_service_pass:
        checks["service_health_exact"] = False
        checks["service_identity_exact"] = False
        checks["all_checks_pass"] = False
        return {
            "schema_version": "c3g_f3_d_r1_t0_preflight_v1",
            "status": INPUT_BLOCKED,
            "checks": checks,
            "service_health": None,
            "service_identity": None,
            "service_identity_sha256": None,
            "candidate_rows": remaining,
            "base_protocol": base,
        }
    try:
        client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(config))
        health = dict(client.health())
        identity = client.identity()
        identity_dict = identity.to_dict()
        identity_hash = sha256_json(identity_dict)
    except Exception as exc:
        checks["service_health_exact"] = False
        checks["service_identity_exact"] = False
        checks["all_checks_pass"] = False
        return {
            "schema_version": "c3g_f3_d_r1_t0_preflight_v1",
            "status": SERVICE_BLOCKED,
            "checks": checks,
            "service_health": None,
            "service_identity": None,
            "service_identity_sha256": None,
            "service_error_type": type(exc).__name__,
            "service_error": str(exc),
            "candidate_rows": remaining,
            "base_protocol": base,
        }
    checks["service_health_exact"] = bool(
        health.get("status") == "healthy"
        and health.get("policy_loaded") is True
        and int(health.get("pid", -1)) == EXPECTED_PID
        and health.get("policy_protocol_version") == base["authority"]["required_policy_protocol"]
    )
    checks["service_identity_exact"] = identity_hash == EXPECTED_IDENTITY
    checks["all_checks_pass"] = all(checks.values())
    return {
        "schema_version": "c3g_f3_d_r1_t0_preflight_v1",
        "status": "PASS" if checks["all_checks_pass"] else SERVICE_BLOCKED,
        "checks": checks,
        "service_health": health,
        "service_identity": identity_dict,
        "service_identity_sha256": identity_hash,
        "candidate_rows": remaining,
        "base_protocol": base,
    }


def _report_markdown(metrics: Mapping[str, Any], route: str) -> str:
    opportunity = metrics["conditional_opportunity_at_8"]
    opportunity_text = "not computable" if opportunity is None else f"{100 * opportunity:.1f}%"
    return (
        "# F3-D-R1 Complete Candidate Truth\n\n"
        f"Status: `{route}`\n\n"
        f"- Branches: `{metrics['completed_branch_count']}/96`\n"
        f"- Stable pairs: `{metrics['stable_candidate_pair_count']}/32`\n"
        f"- Base success: `{100 * metrics['base_continuation_success']:.1f}%`\n"
        f"- Oracle@8: `{100 * metrics['oracle_at_8']:.1f}%`\n"
        f"- Opportunity@8: `{opportunity_text}`\n"
        f"- Oracle@8 - Base: `{metrics['oracle_minus_base_percentage_points']:.1f} pp`\n"
        f"- Infrastructure failures: `{metrics['infrastructure_failure_count']}`\n"
        "- Critic trained: `false`\n"
    )


def run_recovery(*, repo_root: Path | str, execution_protocol_path: Path | str) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    execution_protocol_path = Path(execution_protocol_path).resolve()
    protocol = _json(execution_protocol_path)
    preflight = verify_t0(root, execution_protocol_path)
    if preflight["status"] != "PASS":
        raise F3DR1Error(f"{preflight['status']}: {preflight['checks']}")
    recovery, complete, work = root / RECOVERY, root / COMPLETE, root / WORK
    recovery.mkdir(parents=True)
    work.mkdir(parents=True)
    _atomic_json(work / "F3_D_R1_T0_PREFLIGHT.json", {k: v for k, v in preflight.items() if k not in {"candidate_rows", "base_protocol"}})
    commit = _git_head(root)
    log = [
        f"started_at_utc={datetime.now(timezone.utc).isoformat()}",
        f"collector_git_commit={commit}",
        "original_branches=45",
        "planned_recovery_branches=51",
        "automatic_retry=false",
    ]
    recovered: list[dict[str, Any]] = []
    try:
        base = preflight["base_protocol"]
        schema = _json(root / "F2_R2_OBSERVABILITY_SCHEMA.json")
        config = _json(root / base["authority"]["service_config"])
        client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(config))
        identity = client.identity()
        identity_hash = sha256_json(identity.to_dict())
        if identity_hash != EXPECTED_IDENTITY:
            raise F3DR1Error("service identity drift before recovery branches")
        for candidate in preflight["candidate_rows"]:
            for repeat in range(3):
                summary = _run_branch(
                    root=root, output=recovery, base_protocol=base, schema=schema, client=client,
                    identity=identity, identity_hash=identity_hash, collector_commit=commit,
                    candidate=candidate, repeat=repeat,
                )
                recovered.append(summary)
                line = f"branch_complete={summary['branch_id']} success={str(summary['terminal_success']).lower()} reason={summary['termination_reason']}"
                log.append(line)
                print(line, flush=True)
        health_after = dict(client.health())
        identity_after = sha256_json(client.identity().to_dict())
        if health_after.get("status") != "healthy" or int(health_after.get("pid", -1)) != EXPECTED_PID or identity_after != identity_hash:
            raise F3DR1Error("service identity drift after recovery branches")
        original, original_refs = _verify_original(root)
        recovery_refs: list[dict[str, Any]] = []
        checked_recovered: list[dict[str, Any]] = []
        for path in _branch_dirs(recovery):
            summary, reference = _branch_record(path, "recovery", recovery)
            checked_recovered.append(summary)
            recovery_refs.append(reference)
        observed = [(int(x["parent_row"]), int(x["candidate_index"]), int(x["repeat_index"])) for x in checked_recovered]
        if observed != _coordinates()[45:]:
            raise F3DR1Error("published recovery coordinates are not the exact 51-coordinate suffix")
        all_branches = original + checked_recovered
        aggregate = aggregate_metrics(all_branches)
        route = R1_BLOCKED if aggregate["route"] == BLOCKED else aggregate["route"]

        _atomic_jsonl(recovery / "F3_D_R1_BRANCH_ROWS.jsonl", checked_recovered)
        recovery_report = {
            "schema_version": "c3g_f3_d_r1_recovery_report_v1", "status": "F3_D_R1_RECOVERY_COMPLETE",
            "completed_recovery_branches": 51, "first_coordinate": [2, 7, 0], "last_coordinate": [5, 7, 2],
            "collector_git_commit": commit, "execution_protocol_sha256": sha256_file(execution_protocol_path),
            "service_identity_sha256": identity_hash, "service_health_before": preflight["service_health"],
            "service_health_after": health_after, "automatic_retry": False,
        }
        _atomic_json(recovery / "F3_D_R1_RECOVERY_REPORT.json", recovery_report)
        _atomic_bytes(recovery / "F3_D_R1_RECOVERY_REPORT.md", b"# F3-D-R1 Recovery\n\nRecovered the exact remaining 51 branches without retry.\n")
        log.extend((f"completed_at_utc={datetime.now(timezone.utc).isoformat()}", "completed_recovery_branches=51", f"route={route}"))
        _atomic_bytes(recovery / "F3_D_R1_EXECUTION.log", ("\n".join(log) + "\n").encode())
        _write_manifest(recovery, "F3_D_R1_MANIFEST.json", "F3_D_R1_RECOVERY_COMPLETE", "c3g_f3_d_r1_manifest_v1")

        complete.mkdir(parents=True)
        references = original_refs + recovery_refs
        _atomic_jsonl(complete / "F3_D_BRANCH_ROWS.jsonl", references)
        _atomic_jsonl(complete / "F3_D_PAIR_STABILITY_ROWS.jsonl", aggregate["pairs"])
        _atomic_json(complete / "F3_D_PARENT_SUMMARY.json", aggregate["parents"])
        _atomic_json(complete / "F3_D_FAMILY_SUMMARY.json", aggregate["families"])
        _atomic_json(complete / "F3_D_METRICS.json", aggregate["metrics"])
        route_record = {
            "schema_version": "c3g_f3_d_r1_route_v1", "status": route,
            "development_pilot_only": True, "f3_e_authorized_not_run": route == PASS,
            "f3_e_route": "F3_E_EQUAL_BUDGET_GENERATOR_COMPARISON_AUTHORIZED_NOT_RUN" if route == PASS else None,
            "critic": "NOT_AUTHORIZED", "formal_held_out_access": False,
        }
        _atomic_json(complete / "F3_D_ROUTE.json", route_record)
        report = {
            "schema_version": "c3g_f3_d_r1_complete_report_v1",
            "material_passport": {
                "origin_skill": "academic-research-suite/experiment-agent", "origin_mode": "run",
                "origin_date": datetime.now(timezone.utc).isoformat(),
                "verification_status": "PENDING_INDEPENDENT_VALIDATION", "version_label": "f3_d_r1_complete_v1",
            },
            "status": route, "collector_git_commit": commit,
            "execution_protocol_sha256": sha256_file(execution_protocol_path),
            "original_execution_protocol_sha256": EXPECTED_ORIGINAL_PROTOCOL,
            "r0_resume_protocol_sha256": EXPECTED_R0_PROTOCOL,
            "original_branch_count": 45, "recovery_branch_count": 51, "completed_branch_count": 96,
            "service_identity_sha256": identity_hash, "metrics": aggregate["metrics"], "route": route_record,
            "critic_trained": False, "formal_held_out_access": False,
        }
        _atomic_json(complete / "F3_D_REPORT.json", report)
        _atomic_bytes(complete / "F3_D_REPORT.md", _report_markdown(aggregate["metrics"], route).encode())
        _write_manifest(complete, "F3_D_MANIFEST.json", route, "c3g_f3_d_r1_complete_manifest_v1")
        shutil.rmtree(work)
        return report
    except Exception as exc:
        log.extend((f"blocked_at_utc={datetime.now(timezone.utc).isoformat()}", f"completed_recovery_branches={len(recovered)}", f"error={type(exc).__name__}: {exc}", f"route={R1_BLOCKED}"))
        _atomic_bytes(recovery / "F3_D_R1_EXECUTION.log", ("\n".join(log) + "\n").encode())
        _atomic_json(recovery / "F3_D_R1_ROUTE.json", {"status": R1_BLOCKED, "formal_metrics_computed": False, "automatic_retry": False})
        _atomic_json(work / "F3_D_R1_FAILURE.json", {"status": R1_BLOCKED, "completed_recovery_branches": len(recovered), "error_type": type(exc).__name__, "error": str(exc), "automatic_retry": False})
        _write_manifest(recovery, "F3_D_R1_MANIFEST.json", R1_BLOCKED, "c3g_f3_d_r1_manifest_v1")
        raise
