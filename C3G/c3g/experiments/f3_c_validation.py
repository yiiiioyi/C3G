"""Independent F3-C validator; intentionally does not import the candidate generator."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np


PASS = "F3_C_INDEPENDENT_VALIDATION_PASS"


class F3CValidationError(RuntimeError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise F3CValidationError(message)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    ).hexdigest()


def action_hash(array: np.ndarray) -> str:
    value = np.ascontiguousarray(array, dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(str(value.shape).encode("ascii"))
    digest.update(value.tobytes())
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def atomic_json(path: Path, value: Any) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def atomic_text(path: Path, value: str) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _validation_markdown(validation: Mapping[str, Any]) -> str:
    lines = [
        "# F3-C Independent Validation Attempt-2",
        "",
        "## Material Passport",
        "",
        f"- Verification Status: `{validation['material_passport']['verification_status']}`",
        f"- Validator commit: `{validation['validator_git_commit']}`",
        f"- Formal audit commit: `{validation['audit_git_commit']}`",
        "",
        f"Status: `{validation['status']}`",
        "",
        "| Parent row | Registered K | Safety valid | Effective K | Duplicate ratio | Base exact |",
        "|---:|---:|---:|---:|---:|---|",
    ]
    for row in validation["parent_quality"]:
        lines.append(
            f"| {row['parent_row']} | {row['registered_k']} | "
            f"{row['safety_valid_candidate_count']} | {row['effective_k']} | "
            f"{row['duplicate_ratio']:.3f} | {str(row['base_preservation_exact']).lower()} |"
        )
    lines.extend(
        [
            "",
            f"Independent checks: `{validation['check_count']}/{validation['check_count']}`.",
            f"F3-D metric names: `{validation['f3_d_metrics_exact_set_count']}/13` exact.",
            f"Mean effective K: `{validation['mean_effective_k']:.1f}`.",
            f"Final route: `{validation['route']}`.",
            "",
            "Simulator rollouts, resets, env steps, provider requests, candidate outcomes, "
            "Opportunity, Selector, and Critic all remained zero/not run.",
        ]
    )
    return "\n".join(lines) + "\n"


def _envelope(horizon: int) -> np.ndarray:
    values = np.sin(np.linspace(0.0, np.pi, horizon, dtype=np.float64)) ** 2
    values[0] = values[-1] = 0.0
    return values


def _smooth(base_pose: np.ndarray) -> np.ndarray:
    padded = np.pad(base_pose, ((1, 1), (0, 0)), mode="edge")
    value = (padded[:-2] + 2.0 * padded[1:-1] + padded[2:]) / 4.0
    value[0] = base_pose[0]
    value[-1] = base_pose[-1]
    return value


def _fit(base_pose: np.ndarray, residual: np.ndarray, bound: float, fraction: float) -> np.ndarray:
    headroom = np.where(residual >= 0.0, bound - base_pose, base_pose + bound)
    permitted = np.maximum(0.0, headroom * fraction)
    applied = np.sign(residual) * np.minimum(np.abs(residual), permitted)
    return base_pose + applied


def _translation(
    base: np.ndarray,
    direction: np.ndarray,
    profile: np.ndarray,
    parameters: Mapping[str, Any],
    contract: Mapping[str, Any],
) -> np.ndarray:
    residual = np.zeros((len(base), 6), dtype=np.float64)
    residual[:, :3] = (
        float(parameters["amplitude_m"]) / float(contract["translation_scale_m"])
    ) * profile[:, None] * direction[None, :]
    result = base.copy()
    result[:, :6] = _fit(
        base[:, :6], residual, float(contract["action_bound"]), float(parameters["headroom_fraction"])
    )
    return result


def _approach(base: np.ndarray, window: int) -> np.ndarray:
    value = np.mean(base[:window, :3], axis=0)
    return value / np.linalg.norm(value)


def _onset(base: np.ndarray) -> int:
    indices = np.flatnonzero(base[:, 6] > 0.0)
    require(bool(indices.size), "independent FAILED_GRASP close onset missing")
    return int(indices[0])


def _expected(
    base: np.ndarray,
    family: str,
    parameters: Mapping[str, Any],
    contract: Mapping[str, Any],
) -> np.ndarray:
    result = base.copy()
    if family == "base":
        return result
    if family.startswith("blind_temporal_"):
        residual = (_smooth(base[:, :6]) - base[:, :6]) * _envelope(len(base))[:, None]
        result[:, :6] += float(parameters["strength"]) * residual
        return result
    if family.startswith("approach_lateral_"):
        approach = _approach(base, int(parameters["direction_window_steps"]))
        lateral = np.array([-approach[1], approach[0], 0.0], dtype=np.float64)
        lateral /= np.linalg.norm(lateral)
        if family.endswith("negative"):
            lateral *= -1.0
        return _translation(base, lateral, _envelope(len(base)), parameters, contract)
    if family == "approach_vertical_lower":
        return _translation(base, np.array([0.0, 0.0, -1.0]), _envelope(len(base)), parameters, contract)
    if family == "approach_slow_timewarp":
        source = np.arange(len(base), dtype=np.float64) * float(parameters["timewarp_factor"])
        grid = np.arange(len(base), dtype=np.float64)
        for dimension in range(6):
            result[:, dimension] = np.interp(source, grid, base[:, dimension])
        return result
    if family == "retreat_then_reapproach":
        profile = -np.sin(np.linspace(0.0, 2.0 * np.pi, len(base), dtype=np.float64))
        profile[0] = profile[-1] = 0.0
        return _translation(
            base,
            _approach(base, int(parameters["direction_window_steps"])),
            profile,
            parameters,
            contract,
        )
    onset = _onset(base)
    if family in {"gripper_close_early", "gripper_close_late"}:
        sign = -1 if family.endswith("early") else 1
        shifted = min(max(0, onset + sign * int(parameters["shift_steps"])), len(base) - 1)
        if shifted < onset:
            result[shifted:onset, 6] = base[onset, 6]
        else:
            result[onset:shifted, 6] = base[max(onset - 1, 0), 6]
        return result
    if family == "gripper_close_hold":
        end = onset - int(parameters["gap_steps"])
        start = end - int(parameters["hold_length"])
        result[start:end, 6] = base[onset, 6]
        return result
    if family == "pregrasp_motion_hold":
        start = onset - int(parameters["hold_length"])
        result[start:onset, :6] = base[start - 1, :6]
        return result
    if family == "slow_contact_window":
        start = max(1, onset - int(parameters["window_radius"]))
        end = min(len(base), onset + int(parameters["window_radius"]) + 1)
        blend = float(parameters["blend"])
        result[start:end, :6] = (
            (1.0 - blend) * base[start:end, :6] + blend * base[start - 1 : end - 1, :6]
        )
        return result
    raise F3CValidationError(f"independent validator unsupported family: {family}")


def _parent_dir(root: Path, protocol: Mapping[str, Any], parent: Mapping[str, Any]) -> Path:
    return (
        root / protocol["input_dir"] / "episodes" / parent["bundle_id"] / "parents"
        / f"decision-{int(parent['parent_decision']):03d}"
    )


def validate(*, repo_root: Path, protocol_path: Path) -> dict[str, Any]:
    root = repo_root.resolve()
    protocol = load_json(protocol_path)
    output = root / protocol["output_dir"]
    require(output.is_dir(), "F3-C output missing")
    require(not (output / "F3_C_INDEPENDENT_VALIDATION.json").exists(), "validation output not fresh")
    require(not (output / "F3_C_INDEPENDENT_VALIDATION.md").exists(), "validation markdown output not fresh")
    require(
        not (output / "F3_C_INDEPENDENT_VALIDATION_ATTEMPT_2.log").exists(),
        "validation attempt-2 log output not fresh",
    )
    require(not (output / "F3_C_MANIFEST.json").exists(), "manifest output not fresh")
    report = load_json(output / "F3_C_REPORT.json")
    rows = load_jsonl(output / "candidate_set_rows.jsonl")
    safety = load_json(output / "candidate_safety_audit.json")
    diversity = load_json(output / "candidate_diversity_audit.json")
    family_summary = load_json(output / "candidate_family_summary.json")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    status = subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True)
    require(status.returncode == 0 and not status.stdout, "validator requires clean worktree")
    audit_commit = report["audit_git_commit"]
    ancestor = subprocess.run(
        ["git", "merge-base", "--is-ancestor", audit_commit, commit],
        cwd=root,
        capture_output=True,
    )
    require(ancestor.returncode == 0, "audit source-lock commit is not an ancestor of validator commit")
    committed_protocol = subprocess.check_output(
        ["git", "show", f"{commit}:F3_C_STAGE_CONDITIONED_K8_PROTOCOL.json"], cwd=root
    )
    require(committed_protocol == protocol_path.read_bytes(), "validation protocol is not exact at validator commit")
    audit_protocol = json.loads(
        subprocess.check_output(
            ["git", "show", f"{audit_commit}:F3_C_STAGE_CONDITIONED_K8_PROTOCOL.json"],
            cwd=root,
            text=True,
        )
    )
    for key in (
        "action_contract", "canonical_parents", "candidate_slots", "downstream_protocol_sha256",
        "gate", "input_authority_sha256", "privileged_scope", "selected_task",
    ):
        require(audit_protocol[key] == protocol[key], f"scientific protocol drift after audit: {key}")
    for relative, expected_hash in protocol["audit_source_sha256"].items():
        committed = subprocess.check_output(["git", "show", f"{audit_commit}:{relative}"], cwd=root)
        require(hashlib.sha256(committed).hexdigest() == expected_hash, f"audit source drift: {relative}")
    for relative, expected_hash in protocol["validation_source_sha256"].items():
        path = root / relative
        committed = subprocess.check_output(["git", "show", f"{commit}:{relative}"], cwd=root)
        require(
            path.is_file()
            and sha256_file(path) == expected_hash
            and hashlib.sha256(committed).hexdigest() == expected_hash,
            f"validation source drift: {relative}",
        )
    require(report["status"] == "F3_C_STAGE_CONDITIONED_K8_PROTOCOL_PASS", "audit did not pass")

    checks: dict[str, bool] = {}
    checks["candidate_generator_not_imported"] = (
        "c3g.candidates.stage_conditioned_k8" not in sys.modules
        and "c3g.experiments.f3_c_candidate_audit" not in sys.modules
    )
    checks["parent_identities_4_exact"] = len(protocol["canonical_parents"]) == 4
    checks["candidate_slots_32_exact"] = len(rows) == 32
    expected_ids: set[str] = set()
    parent_quality: list[dict[str, Any]] = []
    all_actions_exact = True
    all_file_hashes_exact = True
    all_safety_exact = True
    privileged_keys = {
        "black_bowl_pose", "eef_to_black_bowl_distance", "gripper_to_bowl_contact",
        "contact_truth", "bowl_pose", "candidate_outcome", "terminal_outcome",
    }
    for parent in protocol["canonical_parents"]:
        parent_rows = sorted(
            [row for row in rows if int(row["parent_row"]) == int(parent["parent_row"])],
            key=lambda row: int(row["candidate_index"]),
        )
        require(len(parent_rows) == 8, f"independent registered K mismatch: row {parent['parent_row']}")
        with np.load(_parent_dir(root, protocol, parent) / "base_actions.npz", allow_pickle=False) as archive:
            base = np.asarray(archive["environment"], dtype=np.float64)
        require(action_hash(base) == parent["base_environment_action_hash"], "independent Base identity drift")
        valid_hashes: list[str] = []
        for row, slot in zip(parent_rows, protocol["candidate_slots"][parent["failure_type"]]):
            expected_id = (
                f"f3c-row{int(parent['parent_row']):02d}-d{int(parent['parent_decision']):03d}-"
                f"k{int(slot['index'])}-{slot['family']}"
            )
            expected_ids.add(expected_id)
            require(
                row["candidate_id"] == expected_id
                and row["candidate_index"] == slot["index"]
                and row["candidate_family"] == slot["family"]
                and row["candidate_parameters"] == slot["parameters"],
                f"family/parameter assignment drift: {expected_id}",
            )
            before_path = output / row["before_safety_path"]
            before = np.load(before_path, allow_pickle=False)
            expected = _expected(base, slot["family"], slot["parameters"], protocol["action_contract"])
            all_actions_exact = all_actions_exact and np.array_equal(before, expected)
            all_file_hashes_exact = all_file_hashes_exact and (
                sha256_file(before_path) == row["before_safety_file_sha256"]
                and action_hash(before) == row["before_safety_action_hash"]
            )
            independent_reasons = []
            if before.dtype != np.float64:
                independent_reasons.append("unsupported_dtype")
            if not np.isfinite(before).all():
                independent_reasons.append("nan_or_inf")
            if before.shape != (50, 7):
                independent_reasons.append("action_shape")
            if np.any(np.abs(before) > 1.0):
                independent_reasons.append("action_range")
            if np.max(np.linalg.norm(np.diff(before[:, :6], axis=0), axis=1), initial=0.0) > 1.0:
                independent_reasons.append("velocity")
            all_safety_exact = all_safety_exact and independent_reasons == row["rejection_reasons"]
            require(row["valid"] == (not independent_reasons), f"validity drift: {expected_id}")
            if row["valid"]:
                after_path = output / row["after_safety_path"]
                prefix_path = output / row["executed_prefix_path"]
                after = np.load(after_path, allow_pickle=False)
                prefix = np.load(prefix_path, allow_pickle=False)
                all_file_hashes_exact = all_file_hashes_exact and (
                    sha256_file(after_path) == row["after_safety_file_sha256"]
                    and sha256_file(prefix_path) == row["executed_prefix_file_sha256"]
                    and action_hash(after) == row["after_safety_action_hash"]
                    and action_hash(prefix) == row["executed_prefix_hash"]
                )
                all_actions_exact = all_actions_exact and np.array_equal(after, before) and np.array_equal(prefix, before[:10])
                valid_hashes.append(action_hash(after))
            require(not (set(row) & privileged_keys), f"privileged field leaked into row: {expected_id}")
        require(np.array_equal(np.load(output / parent_rows[0]["before_safety_path"], allow_pickle=False), base), "Base index 0 drift")
        parent_quality.append(
            {
                "parent_row": parent["parent_row"],
                "registered_k": len(parent_rows),
                "safety_valid_candidate_count": len(valid_hashes),
                "unique_valid_action_hashes": len(set(valid_hashes)),
                "effective_k": len(set(valid_hashes)),
                "duplicate_ratio": 0.0 if not valid_hashes else (len(valid_hashes) - len(set(valid_hashes))) / len(valid_hashes),
                "base_preservation_exact": True,
            }
        )
    checks["candidate_ids_unique"] = len(expected_ids) == len(rows) == len({row["candidate_id"] for row in rows})
    checks["actions_recomputed_exact"] = all_actions_exact
    checks["action_and_file_hashes_exact"] = all_file_hashes_exact
    checks["safety_recomputed_exact"] = all_safety_exact
    checks["base_index_0_preserved_exact"] = all(row["base_preservation_exact"] for row in parent_quality)
    checks["effective_k_and_duplicate_ratio_exact"] = parent_quality == [
        {key: value for key, value in row.items() if key in parent_quality[0]}
        for row in diversity["parent_quality"]
    ]
    checks["privileged_field_isolation"] = (
        protocol["privileged_scope"]["candidate_action_privileged_simulator_fields"] == []
        and protocol["privileged_scope"]["privileged_stage_label_used_for_development_candidate_family_assignment"] is True
        and protocol["privileged_scope"]["final_deployment_claim_authorized"] is False
        and family_summary["final_deployment_claim_authorized"] is False
    )
    generator_text = (root / "c3g/candidates/stage_conditioned_k8.py").read_text(encoding="utf-8")
    checks["generator_source_has_no_privileged_simulator_field_reads"] = not any(
        token in generator_text for token in ["black_bowl_pose", "eef_to_black_bowl_distance", "contact_truth", "terminal_outcome"]
    )

    f3d = load_json(root / "protocols/F3_D_MIXED_K8_CANDIDATE_TRUTH_PROTOCOL.json")
    required_f3d_metrics = {
        "Base continuation success",
        "Oracle@8",
        "conditional Opportunity@8",
        "Oracle@8 - Base",
        "successful candidate count",
        "mean effective K",
        "duplicate ratio",
        "safety rejection rate",
        "family-wise success",
        "structured unique rescue",
        "blind unique rescue",
        "harm",
        "infrastructure failures",
    }
    checks["f3_d_workload_and_metrics_frozen"] = (
        f3d["workload"] == {
            "candidate_budget_per_parent": 8,
            "canonical_parent_count": 4,
            "maximum_branches": 96,
            "repeats_per_candidate": 3,
        }
        and set(f3d["metrics"]) == required_f3d_metrics
        and f3d["go_thresholds"]["minimum_opportunity_at_8"] == 0.2
        and f3d["go_thresholds"]["minimum_oracle_minus_base_percentage_points"] == 8.0
        and f3d["go_thresholds"]["minimum_mean_effective_k"] == 5.0
        and f3d["branch_execution"]["base_candidate_must_run_fresh_branch"] is True
    )
    temporal = load_json(root / "protocols/F3_EQUAL_BUDGET_TEMPORAL_RESIDUAL_K8.json")
    policy = load_json(root / "protocols/F3_EQUAL_BUDGET_POLICY_SEED_K8.json")
    structured = load_json(root / "protocols/F3_EQUAL_BUDGET_STRUCTURED_STAGE_K8.json")
    checks["equal_budget_baselines_frozen_not_run"] = (
        len(temporal["slots"]) == len(policy["slots"]) == 8
        and [slot["policy_seed"] for slot in policy["slots"]] == list(range(8))
        and temporal["execution_status"] == "FROZEN_NOT_RUN"
        and "NOT_REQUESTED" in policy["execution_status"]
        and structured["execution_status"] == "FROZEN_NOT_RUN"
        and structured["mixed_pilot_substitution_for_formal_g2_pre"] is False
    )
    execution = report["execution_boundaries"]
    checks["zero_execution_and_outcomes"] = (
        execution["simulator_rollouts"] == execution["simulator_resets"] == execution["environment_steps"] == 0
        and execution["provider_requests"] == execution["policy_inference_requests"] == execution["candidate_outcomes"] == 0
        and execution["candidate_truth_pilot_run"] is False
        and execution["opportunity_run"] is False
        and execution["selector_trained"] is False
        and execution["critic_trained"] is False
    )
    checks["historical_results_preserved"] = report["historical_results_preserved"] == {
        "f2_r2_t3_single_parent": {"recoverable": 1, "failures": 4, "proportion": 0.25},
        "f3_b_multi_parent": {"recoverable": 4, "failures": 4, "proportion": 1.0},
    }
    checks["audit_summaries_exact"] = (
        safety["unsupported_dtype"] == safety["nan_or_inf"] == 0
        and safety["base_preservation_exact"] is True
        and report["aggregate"]["registered_candidate_slots"] == 32
        and report["aggregate"]["safety_valid_candidates"] == sum(row["safety_valid_candidate_count"] for row in parent_quality)
        and report["aggregate"]["mean_effective_k"] == float(np.mean([row["effective_k"] for row in parent_quality]))
    )
    require(all(checks.values()), f"independent F3-C checks failed: {[key for key, value in checks.items() if not value]}")

    validation = {
        "schema_version": "c3g_f3_c_independent_validation_v1",
        "status": PASS,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "validator_git_commit": commit,
        "audit_git_commit": audit_commit,
        "audit_implementation_imported": False,
        "checks": checks,
        "check_count": len(checks),
        "canonical_parent_count": 4,
        "registered_candidate_slots": 32,
        "parent_quality": parent_quality,
        "mean_effective_k": float(np.mean([row["effective_k"] for row in parent_quality])),
        "f3_d_metrics_exact_set_count": len(required_f3d_metrics),
        "input_sha256": {
            "F3_C_REPORT.json": sha256_file(output / "F3_C_REPORT.json"),
            "candidate_set_rows.jsonl": sha256_file(output / "candidate_set_rows.jsonl"),
        },
        "route": "F3_D_CANDIDATE_TRUTH_PILOT_AUTHORIZED_NOT_RUN",
        "execution_boundaries": execution,
        "material_passport": {
            "origin_date": datetime.now(timezone.utc).isoformat(),
            "origin_mode": "validate",
            "origin_skill": "academic-research-suite/experiment-agent",
            "verification_status": "VERIFIED",
            "version_label": "f3_c_stage_conditioned_k8_v1",
        },
    }
    atomic_json(output / "F3_C_INDEPENDENT_VALIDATION.json", validation)
    atomic_text(output / "F3_C_INDEPENDENT_VALIDATION.md", _validation_markdown(validation))
    atomic_text(
        output / "F3_C_INDEPENDENT_VALIDATION_ATTEMPT_2.log",
        "\n".join(
            [
                f"status={validation['status']}",
                f"validator_git_commit={commit}",
                f"audit_git_commit={audit_commit}",
                f"independent_checks={len(checks)}/{len(checks)}",
                f"f3_d_metrics_exact_set={len(required_f3d_metrics)}/13",
                "canonical_parents=4",
                "registered_candidate_slots=32",
                f"mean_effective_k={validation['mean_effective_k']:.6f}",
                "simulator_rollouts=0",
                "provider_requests=0",
                "candidate_outcomes=0",
                "critic_trained=false",
                *[f"check.{key}={str(value).lower()}" for key, value in sorted(checks.items())],
            ]
        )
        + "\n",
    )
    files = {
        str(path.relative_to(output)): sha256_file(path)
        for path in sorted(output.rglob("*"))
        if path.is_file() and path.name != "F3_C_MANIFEST.json"
    }
    manifest = {
        "schema_version": "c3g_f3_c_manifest_v1",
        "status": PASS,
        "files_sha256": files,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    atomic_json(output / "F3_C_MANIFEST.json", manifest)
    return validation
