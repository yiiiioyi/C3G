"""Independent validation for the unified F3-D-R1 96-branch closure."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import numpy as np

from c3g.data.real_fresh_lineage import action_array_hash
from c3g.experiments.f3_d_validation import _independent_aggregate
from c3g.utils.hashing import sha256_file, sha256_json


VALIDATION_PASS = "F3_D_R1_INDEPENDENT_VALIDATION_PASS"
BLOCKED = "F3_D_PIPELINE_BLOCKED"
R1_BLOCKED = "F3_D_R1_PIPELINE_BLOCKED"
ORIGINAL = Path("outputs/f3_d_candidate_truth_pilot")
RECOVERY = Path("outputs/f3_d_candidate_truth_recovery_r1")
COMPLETE = Path("outputs/f3_d_candidate_truth_complete")
EXPECTED_ORIGINAL_ROOT = "c4df2b8a4c2f137c86091787d68b0c6642e3663c319fbb39cd3c33aba5a80da1"
EXPECTED_ORIGINAL_PROTOCOL = "fe0cbc7913b3ed4d38349bc4c17da4be7ccef0a31ac88a64ffc172d3efebf283"
EXPECTED_R0_PROTOCOL = "bd6375077a67781f86e2ae9b4e6e86074a118be55402a59137c8454013926d2f"
EXPECTED_IDENTITY = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
PARENTS = (1, 2, 3, 5)


class F3DR1ValidationError(RuntimeError):
    pass


def _json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _canonical_manifest_hash(value: dict[str, Any]) -> str:
    return sha256_json({key: item for key, item in value.items() if key != "manifest_sha256"})


def _atomic_json(path: Path, value: Any) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    with temporary.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _coordinates() -> list[tuple[int, int, int]]:
    return [(parent, candidate, repeat) for parent in PARENTS for candidate in range(8) for repeat in range(3)]


def _branch_dirs(output: Path) -> list[Path]:
    return sorted(output.glob("branches/row-*/candidate-*/repeat-*"))


def _write_manifest(output: Path, name: str, status: str, schema: str) -> None:
    files = {
        str(path.relative_to(output)): sha256_file(path)
        for path in sorted(output.rglob("*"))
        if path.is_file() and path.name != name
    }
    manifest = {"schema_version": schema, "status": status, "files_sha256": files}
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(output / name, manifest)


def _check_manifest(output: Path, name: str) -> bool:
    manifest = _json(output / name)
    return bool(
        _canonical_manifest_hash(manifest) == manifest["manifest_sha256"]
        and all((output / relative).is_file() and sha256_file(output / relative) == expected
                for relative, expected in manifest["files_sha256"].items())
    )


def _validate_branch(path: Path, expected_source: str) -> tuple[dict[str, Any], dict[str, Any]]:
    manifest = _json(path / "branch_manifest.json")
    summary = _json(path / "branch_summary.json")
    if _canonical_manifest_hash(manifest) != manifest["manifest_sha256"]:
        raise F3DR1ValidationError(f"branch manifest self-hash mismatch: {path}")
    if set(manifest["files_sha256"]) != {
        "branch_summary.json", "step_rows.jsonl", "object_event_rows.jsonl",
        "stage_transition_rows.jsonl", "provider_request_rows.jsonl",
    }:
        raise F3DR1ValidationError(f"branch manifest file set mismatch: {path}")
    if not all(sha256_file(path / relative) == expected for relative, expected in manifest["files_sha256"].items()):
        raise F3DR1ValidationError(f"branch registered hash mismatch: {path}")
    steps = _jsonl(path / "step_rows.jsonl")
    providers = _jsonl(path / "provider_request_rows.jsonl")
    actions = np.asarray([row["environment_action"] for row in steps], dtype=np.float64)
    integrity = bool(
        len(steps) == int(summary["environment_step_count"])
        and len(providers) == int(summary["provider_request_count"])
        and actions.shape == (len(steps), 7)
        and np.isfinite(actions).all()
        and np.all(actions >= -1.0) and np.all(actions <= 1.0)
        and action_array_hash(actions) == summary["action_sequence_hash"]
        and all(summary["restore_checks"].values())
        and int(summary["post_terminal_env_step_count"]) == 0
        and int(summary["post_terminal_provider_request_count"]) == 0
        and summary["infrastructure_failure"] is False
        and summary["policy_action_rejection"] is False
        and summary["service_identity_drift"] is False
    )
    terminals = [index for index, row in enumerate(steps) if row["terminal_reason"] is not None]
    integrity = integrity and (not terminals or terminals == [len(steps) - 1])
    for provider in providers:
        raw = np.asarray(provider["raw_action"], dtype=np.float64)
        postprocessed = np.asarray(provider["postprocessed_action"], dtype=np.float64)
        environment = np.asarray(provider["environment_action"], dtype=np.float64)
        integrity = integrity and bool(
            raw.shape == postprocessed.shape == environment.shape == (50, 7)
            and np.isfinite(raw).all() and np.isfinite(postprocessed).all() and np.isfinite(environment).all()
            and np.all(environment >= -1.0) and np.all(environment <= 1.0)
            and np.array_equal(environment[:, :6], np.clip(postprocessed[:, :6], -1.0, 1.0))
            and np.array_equal(environment[:, 6], np.sign(postprocessed[:, 6]))
            and action_array_hash(raw) == provider["raw_action_hash"]
            and action_array_hash(postprocessed) == provider["postprocessed_action_hash"]
            and action_array_hash(environment) == provider["environment_action_hash"]
            and provider["identity_sha256"] == EXPECTED_IDENTITY
            and provider["action_contract_valid"] is True
        )
    integrity = integrity and summary["service_identity_sha256"] == EXPECTED_IDENTITY
    repo_root = path.parents[5]
    candidate_rows = _jsonl(repo_root / "outputs/f3_c_stage_conditioned_k8/candidate_set_rows.jsonl")
    candidate = next(
        row for row in candidate_rows
        if int(row["parent_row"]) == int(summary["parent_row"])
        and int(row["candidate_index"]) == int(summary["candidate_index"])
    )
    prefix = np.load(repo_root / "outputs/f3_c_stage_conditioned_k8" / candidate["executed_prefix_path"], allow_pickle=False)
    prefix_steps = int(summary["candidate_prefix_steps_executed"])
    integrity = integrity and bool(
        summary["candidate_prefix_hash"] == candidate["executed_prefix_hash"]
        and prefix_steps == int(summary["candidate_prefix_steps_registered"])
        and np.array_equal(actions[:prefix_steps], prefix[:prefix_steps].astype(np.float32).astype(np.float64))
    )
    if not integrity:
        raise F3DR1ValidationError(f"branch semantic integrity failure: {path}")
    reference = {
        "schema_version": "c3g_f3_d_unified_branch_reference_v1",
        "source": expected_source,
        "source_branch_path": str(path.relative_to(path.parents[5])),
        "branch_manifest_file_sha256": sha256_file(path / "branch_manifest.json"),
        "branch_manifest_canonical_sha256": manifest["manifest_sha256"],
        "branch_summary": summary,
    }
    return summary, reference


def validate_recovery(*, repo_root: Path | str) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    recovery = root / RECOVERY
    complete = root / COMPLETE
    checks: dict[str, bool] = {}
    checks["original_protocol_exact"] = sha256_file(root / "F3_D_EXECUTION_PROTOCOL.json") == EXPECTED_ORIGINAL_PROTOCOL
    checks["r0_protocol_exact"] = sha256_file(root / "outputs/f3_d_timeout_recovery/F3_D_R1_RESUME_PROTOCOL.json") == EXPECTED_R0_PROTOCOL
    checks["original_root_unchanged"] = sha256_file(root / ORIGINAL / "F3_D_MANIFEST.json") == EXPECTED_ORIGINAL_ROOT
    checks["recovery_manifest_exact"] = _check_manifest(recovery, "F3_D_R1_MANIFEST.json")
    checks["complete_collector_manifest_exact"] = _check_manifest(complete, "F3_D_MANIFEST.json")

    summaries: list[dict[str, Any]] = []
    expected_references: list[dict[str, Any]] = []
    original_dirs = _branch_dirs(root / ORIGINAL)
    recovery_dirs = _branch_dirs(recovery)
    checks["branch_partition_45_plus_51"] = len(original_dirs) == 45 and len(recovery_dirs) == 51
    for path in original_dirs:
        summary, reference = _validate_branch(path, "original")
        summaries.append(summary)
        expected_references.append(reference)
    for path in recovery_dirs:
        summary, reference = _validate_branch(path, "recovery")
        summaries.append(summary)
        expected_references.append(reference)
    observed = [(int(row["parent_row"]), int(row["candidate_index"]), int(row["repeat_index"])) for row in summaries]
    checks["coordinates_exact_96"] = observed == _coordinates()
    registered = _jsonl(complete / "F3_D_BRANCH_ROWS.jsonl")
    checks["unified_references_and_hashes_exact"] = registered == expected_references
    recovery_rows = _jsonl(recovery / "F3_D_R1_BRANCH_ROWS.jsonl")
    checks["recovery_registry_exact_51"] = recovery_rows == summaries[45:]

    independently = _independent_aggregate(summaries)
    independent_route = R1_BLOCKED if independently["route"] == BLOCKED else independently["route"]
    checks["pair_rows_exact"] = _jsonl(complete / "F3_D_PAIR_STABILITY_ROWS.jsonl") == independently["pairs"]
    checks["parent_summary_exact"] = _json(complete / "F3_D_PARENT_SUMMARY.json") == independently["parents"]
    checks["family_summary_exact"] = _json(complete / "F3_D_FAMILY_SUMMARY.json") == independently["families"]
    checks["metrics_exact"] = _json(complete / "F3_D_METRICS.json") == independently["metrics"]
    route = _json(complete / "F3_D_ROUTE.json")
    report = _json(complete / "F3_D_REPORT.json")
    checks["route_exact"] = route["status"] == independent_route and report["status"] == independent_route
    checks["next_route_boundary_exact"] = bool(
        route["f3_e_authorized_not_run"] is (independent_route == "F3_D_CANDIDATE_TRUTH_GATE_PASS")
        and route["f3_e_route"] == (
            "F3_E_EQUAL_BUDGET_GENERATOR_COMPARISON_AUTHORIZED_NOT_RUN"
            if independent_route == "F3_D_CANDIDATE_TRUTH_GATE_PASS" else None
        )
        and route["critic"] == "NOT_AUTHORIZED"
    )
    checks["report_metrics_exact"] = report["metrics"] == independently["metrics"]
    checks["integrity_bounds_exact"] = bool(
        independently["metrics"]["completed_branch_count"] == 96
        and independently["metrics"]["infrastructure_failure_count"] == 0
        and independently["metrics"]["post_terminal_env_step_count"] == 0
        and independently["metrics"]["post_terminal_provider_request_count"] == 0
        and independently["metrics"]["service_identity_drift"] is False
        and all(row["service_identity_sha256"] == EXPECTED_IDENTITY for row in summaries)
        and report["critic_trained"] is False and report["formal_held_out_access"] is False
    )
    checks["all_checks_pass"] = all(checks.values())
    result = {
        "schema_version": "c3g_f3_d_r1_independent_validation_v1",
        "status": VALIDATION_PASS if checks["all_checks_pass"] else R1_BLOCKED,
        "checks": checks,
        "independently_recomputed_route": independent_route,
        "independently_recomputed_metrics": independently["metrics"],
        "validator_does_not_import_collector_aggregation": True,
    }
    _atomic_json(complete / "F3_D_INDEPENDENT_VALIDATION.json", result)
    _write_manifest(complete, "F3_D_MANIFEST.json", independent_route if checks["all_checks_pass"] else R1_BLOCKED, "c3g_f3_d_r1_complete_manifest_v1")
    if not checks["all_checks_pass"]:
        raise F3DR1ValidationError(f"{R1_BLOCKED}: {checks}")
    report["material_passport"]["verification_status"] = VALIDATION_PASS
    _atomic_json(complete / "F3_D_REPORT.json", report)
    _write_manifest(complete, "F3_D_MANIFEST.json", independent_route, "c3g_f3_d_r1_complete_manifest_v1")
    return result
