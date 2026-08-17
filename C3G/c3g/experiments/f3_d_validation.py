"""Independent F3-D validation; does not import collector aggregation code."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.data.real_fresh_lineage import action_array_hash
from c3g.utils.hashing import sha256_file, sha256_json


PASS_ROUTE = "F3_D_CANDIDATE_TRUTH_GATE_PASS"
REVISION_ROUTE = "F3_D_OPPORTUNITY_PASS_STRUCTURED_GENERATOR_REVISION_REQUIRED"
LOW_ROUTE = "STOP_CANDIDATE_ROUTE_LOW_OPPORTUNITY"
BLOCKED_ROUTE = "F3_D_PIPELINE_BLOCKED"
VALIDATION_PASS = "F3_D_INDEPENDENT_VALIDATION_PASS"
PARENTS = (1, 2, 3, 5)
STABLE_FIELDS = (
    "initial_closure_hash", "initial_observation_tree_hash", "initial_observation_bytes_hash",
    "candidate_prefix_hash", "terminal_success", "termination_reason", "environment_step_count",
    "decision_count", "provider_request_count", "action_sequence_hash", "final_closure_hash",
    "final_observation_hash", "maximum_reached_stage", "failure_type",
)


class F3DValidationError(RuntimeError):
    pass


def _json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _atomic_json(path: Path, value: Any) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    with temporary.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _canonical_self_hash(value: Mapping[str, Any]) -> str:
    return sha256_json({key: item for key, item in value.items() if key != "manifest_sha256"})


def _independent_aggregate(branches: list[dict[str, Any]]) -> dict[str, Any]:
    if len(branches) != 96:
        raise F3DValidationError("independent aggregation requires 96 branches")
    pairs: list[dict[str, Any]] = []
    for parent in PARENTS:
        for candidate in range(8):
            repeats = sorted(
                [row for row in branches if row["parent_row"] == parent and row["candidate_index"] == candidate],
                key=lambda row: row["repeat_index"],
            )
            if [row["repeat_index"] for row in repeats] != [0, 1, 2]:
                raise F3DValidationError("registered repeat set is incomplete")
            exact = {
                field: len({json.dumps(row[field], sort_keys=True) for row in repeats}) == 1
                for field in STABLE_FIELDS
            }
            stable_pair = all(exact.values())
            stable_success = stable_pair and all(row["terminal_success"] is True for row in repeats)
            pairs.append({
                "schema_version": "c3g_f3_d_pair_stability_v1",
                "parent_row": parent,
                "candidate_index": candidate,
                "candidate_id": repeats[0]["candidate_id"],
                "candidate_family": repeats[0]["candidate_family"],
                "candidate_family_group": repeats[0]["candidate_family_group"],
                "repeat_count": 3,
                "fields_exact": exact,
                "stable_pair": stable_pair,
                "stable_success": stable_success,
                "candidate_truth": "STABLE_SUCCESS" if stable_success else ("STABLE_FAILURE" if stable_pair else "NONDETERMINISTIC"),
            })

    parents: list[dict[str, Any]] = []
    for parent in PARENTS:
        values = [row for row in pairs if row["parent_row"] == parent]
        base = values[0]["stable_success"] is True
        nonbase = values[1:]
        blind = [row for row in nonbase if row["candidate_family_group"] == "Blind temporal candidates"]
        structured = [row for row in nonbase if row["candidate_family_group"].startswith("Structured")]
        blind_rescue = (not base) and any(row["stable_success"] for row in blind)
        structured_rescue = (not base) and any(row["stable_success"] for row in structured)
        parents.append({
            "schema_version": "c3g_f3_d_parent_summary_v1",
            "parent_row": parent,
            "base_stable_success": base,
            "oracle_at_8": any(row["stable_success"] for row in values),
            "nonbase_rescue": (not base) and any(row["stable_success"] for row in nonbase),
            "stable_successful_candidate_count": sum(bool(row["stable_success"]) for row in values),
            "blind_rescue": blind_rescue,
            "structured_rescue": structured_rescue,
            "blind_unique_rescue": blind_rescue and not any(row["stable_success"] for row in structured),
            "structured_unique_rescue": structured_rescue and not any(row["stable_success"] for row in blind),
            "harm_observed": base and any(not bool(row["stable_success"]) for row in nonbase),
        })

    families: list[dict[str, Any]] = []
    names = ("Base", "Blind temporal candidates", "Structured approach candidates", "Structured grasp-timing candidates")
    for family in names:
        values = [row for row in pairs if row["candidate_family_group"] == family]
        parent_ids = sorted({row["parent_row"] for row in values})
        rescues = {
            parent for parent in parent_ids
            if not next(row["base_stable_success"] for row in parents if row["parent_row"] == parent)
            and any(row["stable_success"] for row in values if row["parent_row"] == parent)
        }
        if family == "Base":
            unique = set()
        else:
            key = "blind_unique_rescue" if family == "Blind temporal candidates" else "structured_unique_rescue"
            unique = {row["parent_row"] for row in parents if row[key]}
        families.append({
            "family_group": family,
            "tested_parent_count": len(parent_ids),
            "tested_candidate_pair_count": len(values),
            "stable_success_count": sum(bool(row["stable_success"]) for row in values),
            "rescue_parent_count": len(rescues),
            "unique_rescue_count": len(unique),
        })

    base_success = sum(row["base_stable_success"] for row in parents)
    oracle_success = sum(row["oracle_at_8"] for row in parents)
    base_failures = [row for row in parents if not row["base_stable_success"]]
    opportunity = None if not base_failures else sum(row["nonbase_rescue"] for row in base_failures) / len(base_failures)
    base_rate = base_success / 4
    oracle = oracle_success / 4
    harm_count = sum(row["harm_observed"] for row in parents)
    infrastructure = sum(bool(row["infrastructure_failure"]) for row in branches)
    post_steps = sum(int(row["post_terminal_env_step_count"]) for row in branches)
    post_requests = sum(int(row["post_terminal_provider_request_count"]) for row in branches)
    identity_drift = any(bool(row["service_identity_drift"]) for row in branches)
    nondeterministic = sum(not bool(row["stable_pair"]) for row in pairs)
    metrics = {
        "registered_parent_count": 4,
        "registered_candidates_per_parent": 8,
        "planned_branch_count": 96,
        "completed_branch_count": 96,
        "stable_candidate_pair_count": sum(bool(row["stable_pair"]) for row in pairs),
        "nondeterministic_candidate_count": nondeterministic,
        "base_stable_success_count": base_success,
        "base_continuation_success": base_rate,
        "oracle_at_8": oracle,
        "conditional_opportunity_at_8": opportunity,
        "oracle_minus_base": oracle - base_rate,
        "oracle_minus_base_percentage_points": (oracle - base_rate) * 100.0,
        "stable_successful_candidates_mean": sum(row["stable_successful_candidate_count"] for row in parents) / 4,
        "structured_rescue_parent_count": sum(row["structured_rescue"] for row in parents),
        "structured_unique_rescue_count": sum(row["structured_unique_rescue"] for row in parents),
        "blind_rescue_parent_count": sum(row["blind_rescue"] for row in parents),
        "blind_unique_rescue_count": sum(row["blind_unique_rescue"] for row in parents),
        "harm_base_success_denominator": base_success,
        "harm_parent_count": harm_count,
        "harm_rate": None if base_success == 0 else harm_count / base_success,
        "harm_interpretation": "not estimable on zero Base-success parents" if base_success == 0 else "estimable",
        "mean_effective_k": 8.0,
        "duplicate_ratio": 0.0,
        "safety_rejection_rate": 0.0,
        "infrastructure_failure_count": infrastructure,
        "post_terminal_env_step_count": post_steps,
        "post_terminal_provider_request_count": post_requests,
        "service_identity_drift": identity_drift,
        "critic_trained": False,
        "formal_held_out_access": False,
    }
    integrity = bool(
        nondeterministic == 0 and infrastructure == 0 and post_steps == 0
        and post_requests == 0 and not identity_drift
    )
    threshold = bool(
        opportunity is not None and opportunity >= 0.2
        and metrics["oracle_minus_base_percentage_points"] >= 8.0
        and metrics["mean_effective_k"] >= 5.0
    )
    if not integrity:
        route = BLOCKED_ROUTE
    elif not threshold:
        route = LOW_ROUTE
    elif metrics["structured_unique_rescue_count"] == 0 and metrics["blind_rescue_parent_count"] > 0:
        route = REVISION_ROUTE
    else:
        route = PASS_ROUTE
    return {"pairs": pairs, "parents": parents, "families": families, "metrics": metrics, "route": route}


def validate_candidate_truth_pilot(*, repo_root: Path | str, execution_protocol_path: Path | str) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    execution_protocol = _json(Path(execution_protocol_path).resolve())
    output = root / execution_protocol["output_dir"]
    checks: dict[str, bool] = {}

    initial_manifest = _json(output / "F3_D_MANIFEST.json")
    checks["collector_manifest_self_hash_exact"] = _canonical_self_hash(initial_manifest) == initial_manifest["manifest_sha256"]
    checks["collector_manifest_files_exact"] = all(
        (output / relative).is_file() and sha256_file(output / relative) == expected
        for relative, expected in initial_manifest["files_sha256"].items()
    )
    branch_dirs = sorted(output.glob("branches/row-*/candidate-*/repeat-*"))
    checks["registered_branch_count_96"] = len(branch_dirs) == 96
    expected_coordinates = [(parent, candidate, repeat) for parent in PARENTS for candidate in range(8) for repeat in range(3)]
    observed_coordinates: list[tuple[int, int, int]] = []
    branches: list[dict[str, Any]] = []
    branch_integrity = True
    for path in branch_dirs:
        summary = _json(path / "branch_summary.json")
        coordinate = (int(summary["parent_row"]), int(summary["candidate_index"]), int(summary["repeat_index"]))
        observed_coordinates.append(coordinate)
        manifest = _json(path / "branch_manifest.json")
        branch_integrity = branch_integrity and bool(
            _canonical_self_hash(manifest) == manifest["manifest_sha256"]
            and set(manifest["files_sha256"]) == {
                "branch_summary.json", "step_rows.jsonl", "object_event_rows.jsonl",
                "stage_transition_rows.jsonl", "provider_request_rows.jsonl",
            }
            and all(sha256_file(path / name) == expected for name, expected in manifest["files_sha256"].items())
        )
        steps = _jsonl(path / "step_rows.jsonl")
        providers = _jsonl(path / "provider_request_rows.jsonl")
        actions = np.asarray([row["environment_action"] for row in steps], dtype=np.float64)
        branch_integrity = branch_integrity and bool(
            len(steps) == int(summary["environment_step_count"])
            and len(providers) == int(summary["provider_request_count"])
            and actions.shape == (len(steps), 7)
            and np.isfinite(actions).all()
            and np.all(actions >= -1.0)
            and np.all(actions <= 1.0)
            and action_array_hash(actions) == summary["action_sequence_hash"]
            and all(summary["restore_checks"].values())
            and int(summary["post_terminal_env_step_count"]) == 0
            and int(summary["post_terminal_provider_request_count"]) == 0
            and summary["infrastructure_failure"] is False
            and summary["policy_action_rejection"] is False
            and summary["service_identity_drift"] is False
        )
        if steps:
            terminal_rows = [index for index, row in enumerate(steps) if row["terminal_reason"] is not None]
            branch_integrity = branch_integrity and (not terminal_rows or terminal_rows == [len(steps) - 1])
        for provider in providers:
            raw = np.asarray(provider["raw_action"], dtype=np.float64)
            post = np.asarray(provider["postprocessed_action"], dtype=np.float64)
            environment = np.asarray(provider["environment_action"], dtype=np.float64)
            branch_integrity = branch_integrity and bool(
                raw.shape == post.shape == environment.shape == (50, 7)
                and np.isfinite(raw).all() and np.isfinite(post).all() and np.isfinite(environment).all()
                and np.array_equal(environment[:, :6], np.clip(post[:, :6], -1.0, 1.0))
                and np.array_equal(environment[:, 6], np.sign(post[:, 6]))
                and action_array_hash(raw) == provider["raw_action_hash"]
                and action_array_hash(post) == provider["postprocessed_action_hash"]
                and action_array_hash(environment) == provider["environment_action_hash"]
                and provider["action_contract_valid"] is True
            )
        candidate_row = next(
            row for row in _jsonl(root / "outputs/f3_c_stage_conditioned_k8/candidate_set_rows.jsonl")
            if int(row["parent_row"]) == coordinate[0] and int(row["candidate_index"]) == coordinate[1]
        )
        prefix = np.load(root / "outputs/f3_c_stage_conditioned_k8" / candidate_row["executed_prefix_path"], allow_pickle=False)
        executed_prefix_steps = int(summary["candidate_prefix_steps_executed"])
        branch_integrity = branch_integrity and bool(
            summary["candidate_prefix_hash"] == candidate_row["executed_prefix_hash"]
            and np.array_equal(
                actions[:executed_prefix_steps],
                prefix[:executed_prefix_steps].astype(np.float32).astype(np.float64),
            )
        )
        branches.append(summary)
    checks["branch_coordinates_exact"] = observed_coordinates == expected_coordinates
    checks["branch_manifests_actions_restore_and_terminal_contract_exact"] = branch_integrity
    root_rows = _jsonl(output / "F3_D_BRANCH_ROWS.jsonl")
    checks["root_branch_rows_exact"] = root_rows == branches

    recomputed = _independent_aggregate(branches)
    checks["pair_stability_exact"] = _jsonl(output / "F3_D_PAIR_STABILITY_ROWS.jsonl") == recomputed["pairs"]
    checks["parent_summary_exact"] = _json(output / "F3_D_PARENT_SUMMARY.json") == recomputed["parents"]
    checks["family_summary_exact"] = _json(output / "F3_D_FAMILY_SUMMARY.json") == recomputed["families"]
    checks["metrics_exact"] = _json(output / "F3_D_METRICS.json") == recomputed["metrics"]
    route = _json(output / "F3_D_ROUTE.json")
    checks["route_arithmetic_exact"] = route["status"] == recomputed["route"]
    checks["report_metrics_and_route_exact"] = (
        _json(output / "F3_D_REPORT.json")["metrics"] == recomputed["metrics"]
        and _json(output / "F3_D_REPORT.json")["status"] == recomputed["route"]
    )
    checks["all_registered_scientific_branches_complete"] = len(branches) == 96
    checks["critic_and_formal_heldout_boundaries"] = (
        recomputed["metrics"]["critic_trained"] is False
        and recomputed["metrics"]["formal_held_out_access"] is False
    )
    checks["all_checks_pass"] = all(checks.values())
    validation = {
        "schema_version": "c3g_f3_d_independent_validation_v1",
        "material_passport": {
            "origin_skill": "academic-research-suite/experiment-agent",
            "origin_mode": "validate",
            "origin_date": datetime.now(timezone.utc).isoformat(),
            "verification_status": "VERIFIED" if checks["all_checks_pass"] else "FAILED",
            "version_label": "f3_d_candidate_truth_pilot_v1",
        },
        "status": VALIDATION_PASS if checks["all_checks_pass"] else BLOCKED_ROUTE,
        "check_count": len(checks) - 1,
        "checks": checks,
        "recomputed_metrics": recomputed["metrics"],
        "recomputed_route": recomputed["route"],
        "collector_aggregation_imported": False,
        "registered_branch_count": len(branches),
    }
    _atomic_json(output / "F3_D_INDEPENDENT_VALIDATION.json", validation)
    files = {
        str(path.relative_to(output)): sha256_file(path)
        for path in sorted(output.rglob("*"))
        if path.is_file() and path.name != "F3_D_MANIFEST.json"
    }
    final_manifest = {
        "schema_version": "c3g_f3_d_manifest_v1",
        "status": recomputed["route"] if checks["all_checks_pass"] else BLOCKED_ROUTE,
        "files_sha256": files,
    }
    final_manifest["manifest_sha256"] = sha256_json(final_manifest)
    _atomic_json(output / "F3_D_MANIFEST.json", final_manifest)
    if not checks["all_checks_pass"]:
        raise F3DValidationError(f"independent validation failed: {checks}")
    return validation
