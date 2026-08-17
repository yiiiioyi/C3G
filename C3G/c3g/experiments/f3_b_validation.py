"""Independent validator for F3-B; intentionally does not import the audit."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np


PASS = "F3_B_INDEPENDENT_VALIDATION_PASS"


class F3BValidationError(RuntimeError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise F3BValidationError(message)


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


def _parent_dir(input_dir: Path, row: Mapping[str, Any]) -> Path:
    return input_dir / "episodes" / row["bundle_id"] / "parents" / f"decision-{int(row['decision_index']):03d}"


def _canonical_repeat_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            key: _canonical_repeat_value(nested)
            for key, nested in value.items()
            if key not in {"parent_id", "bundle_id", "repeat_index", "exact_restore"}
        }
    if isinstance(value, list):
        return [_canonical_repeat_value(item) for item in value]
    return value


def _archive_equal(first: Path, second: Path) -> bool:
    with np.load(first, allow_pickle=False) as left, np.load(second, allow_pickle=False) as right:
        return set(left.files) == set(right.files) and all(
            np.array_equal(np.asarray(left[key]), np.asarray(right[key]))
            for key in left.files
        )


def _manifest(directory: Path, name: str) -> dict[str, Any]:
    value = load_json(directory / name)
    canonical = {key: item for key, item in value.items() if key != "manifest_sha256"}
    require(value.get("manifest_sha256") == sha256_json(canonical), f"manifest invalid: {name}")
    for relative, expected in value["files_sha256"].items():
        path = directory / relative
        require(path.is_file() and sha256_file(path) == expected, f"manifest file drift: {path}")
    return value


def _persistent(rows: list[Mapping[str, Any]]) -> int | None:
    distances = [float(row["pre_action_evidence"]["eef_to_black_bowl_distance"]) for row in rows]
    minimum = min(range(len(distances)), key=distances.__getitem__)
    for start in range(minimum + 1, len(distances) - 2):
        if all(distances[index] > distances[index - 1] + 1e-12 for index in range(start, start + 3)):
            return int(rows[start]["decision_index"])
    return None


def _close(input_dir: Path, rows: list[Mapping[str, Any]]) -> dict[str, int] | None:
    for row in rows:
        with np.load(_parent_dir(input_dir, row) / "base_actions.npz", allow_pickle=False) as archive:
            action = np.asarray(archive["environment"])
        indices = np.flatnonzero(action[: int(row["executed_prefix_steps"]), -1] > 0.0)
        if indices.size:
            offset = int(indices[0])
            return {
                "source_decision": int(row["decision_index"]),
                "source_environment_timestep": int(row["environment_timestep"]),
                "executed_prefix_offset_zero_based": offset,
                "onset_environment_timestep": int(row["environment_timestep"]) + offset + 1,
            }
    return None


def _contact(rows: list[Mapping[str, Any]]) -> int | None:
    steps = [
        int(event["environment_timestep"])
        for row in rows
        for event in row["events_during_executed_prefix"]
        if event.get("event") == "FIRST_BOWL_CONTACT"
    ]
    return min(steps) if steps else None


def _recompute_failure(
    *, input_dir: Path, groups: Mapping[tuple[int, int], list[dict[str, Any]]],
    restore_by_id: Mapping[str, Mapping[str, Any]], init_row: int,
    minimum_horizon: int, max_displacement: float,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    first = sorted(groups[(init_row, 0)], key=lambda row: int(row["decision_index"]))
    second = sorted(groups[(init_row, 1)], key=lambda row: int(row["decision_index"]))
    summary = load_json(input_dir / "episodes" / first[0]["bundle_id"] / "episode_summary.json")
    failure_type = summary["primary_failure_type"]
    maximum_stage = summary["maximum_reached_stage"]
    distances = [float(row["pre_action_evidence"]["eef_to_black_bowl_distance"]) for row in first]
    minimum = min(range(39), key=distances.__getitem__)
    persistent = _persistent(first)
    close_first, close_second = _close(input_dir, first), _close(input_dir, second)
    contact_first, contact_second = _contact(first), _contact(second)
    second_distances = [float(row["pre_action_evidence"]["eef_to_black_bowl_distance"]) for row in second]
    repeat_window_exact = bool(
        minimum == min(range(39), key=second_distances.__getitem__)
        and persistent == _persistent(second)
        and close_first == close_second
        and contact_first == contact_second
    )
    require(repeat_window_exact, f"window repeat mismatch: {init_row}")
    if failure_type == "NO_CONTACT":
        end_decision = minimum
        event_step = None
    else:
        require(close_first is not None, "FAILED_GRASP close missing")
        candidates = [close_first["onset_environment_timestep"]]
        if contact_first is not None:
            candidates.append(contact_first)
        event_step = min(candidates)
        end_decision = max(
            int(row["decision_index"])
            for row in first
            if int(row["environment_timestep"]) < event_step
        )
    repeat_exact: dict[int, bool] = {}
    for left, right in zip(first, second):
        decision = int(left["decision_index"])
        left_dir, right_dir = _parent_dir(input_dir, left), _parent_dir(input_dir, right)
        repeat_exact[decision] = bool(
            _canonical_repeat_value(left) == _canonical_repeat_value(right)
            and (left_dir / "observation.bin").read_bytes() == (right_dir / "observation.bin").read_bytes()
            and _archive_equal(left_dir / "snapshot.npz", right_dir / "snapshot.npz")
            and _archive_equal(left_dir / "base_actions.npz", right_dir / "base_actions.npz")
        )
    rows: list[dict[str, Any]] = []
    for parent in first + second:
        decision = int(parent["decision_index"])
        evidence = parent["pre_action_evidence"]
        temporal = decision <= minimum if failure_type == "NO_CONTACT" else int(parent["environment_timestep"]) < int(event_step)
        horizon = int(parent["remaining_horizon"]) >= minimum_horizon
        common_object = bool(
            not evidence["irrecoverable_geometry"]
            and not evidence["drop_slip_event"]
            and not evidence["task_success"]
        )
        not_displaced = True
        if failure_type == "FAILED_GRASP":
            not_displaced = bool(
                float(evidence["bowl_displacement_from_initial_pose"]) <= max_displacement
                and not evidence["gripper_to_bowl_contact"]
                and not evidence["bowl_grasp_state"]
                and not evidence["object_attributed_collision_pairs"]
            )
        restored = restore_by_id[parent["parent_id"]]
        exact = bool(
            parent["exact_restore"]
            and parent["pre_terminal"]
            and int(parent["snapshot_field_count"]) == 203
            and restored["exact_restore"]
            and int(restored["snapshot_field_count"]) == 203
        )
        legal = temporal and horizon and common_object and not_displaced and exact and repeat_exact[decision]
        rows.append(
            {
                "init_row": init_row,
                "repeat_index": int(parent["repeat_index"]),
                "decision_index": decision,
                "environment_timestep": int(parent["environment_timestep"]),
                "remaining_horizon": int(parent["remaining_horizon"]),
                "failure_type": failure_type,
                "maximum_stage": maximum_stage,
                "minimum_distance_decision": minimum,
                "first_persistent_deviation_decision": persistent,
                "first_close_onset": close_first,
                "first_contact_step": contact_first,
                "window_end_decision": end_decision,
                "temporal": temporal,
                "horizon": horizon,
                "object": common_object and not_displaced,
                "exact": exact,
                "repeat_exact": repeat_exact[decision],
                "legal": legal,
                "snapshot_hash": parent["snapshot_closure_sha256"],
                "observation_hash": parent["observation_bytes_sha256"],
            }
        )
    eligible = [row for row in rows if row["repeat_index"] == 0 and row["legal"]]
    selected_decision = max(int(row["decision_index"]) for row in eligible) if eligible else None
    selected = next((row for row in eligible if row["decision_index"] == selected_decision), None)
    canonical = {
        "init_row": init_row,
        "failure_type": failure_type,
        "maximum_stage": maximum_stage,
        "window_start_decision": 0,
        "window_end_decision": end_decision,
        "selected_decision": selected_decision,
        "selected_environment_timestep": None if selected is None else selected["environment_timestep"],
        "remaining_horizon": None if selected is None else selected["remaining_horizon"],
        "snapshot_hash": None if selected is None else selected["snapshot_hash"],
        "observation_hash": None if selected is None else selected["observation_hash"],
        "selected": selected is not None,
        "action_recoverable": selected is not None,
        "confidence": 0.95 if selected is not None else 0.99,
    }
    failure = {
        "init_row": init_row,
        "failure_type": failure_type,
        "maximum_stage": maximum_stage,
        "minimum_distance_decision": minimum,
        "first_persistent_deviation_decision": persistent,
        "first_close_onset": close_first,
        "first_contact_step": contact_first,
        "window_end_decision": end_decision,
        "evidence_complete": len(rows) == 78 and repeat_window_exact and all(row["exact"] and row["repeat_exact"] for row in rows),
        "recoverability_assessed": True,
        "action_recoverable": selected is not None,
    }
    return rows, canonical, failure


def validate(*, repo_root: Path | str, protocol_path: Path | str) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    protocol = load_json(Path(protocol_path).resolve())
    output = root / protocol["output_dir"]
    input_dir = root / protocol["input_dir"]
    require(output.is_dir(), "F3-B output missing")
    require(not (output / "F3_B_INDEPENDENT_VALIDATION.json").exists(), "validation output not fresh")
    require(not (output / "F3_B_MANIFEST.json").exists(), "manifest output not fresh")
    core = {
        "F3_B_RECOVERABILITY_REPORT.json", "F3_B_RECOVERABILITY_REPORT.md",
        "parent_window_rows.jsonl", "canonical_parent_rows.json",
        "rejected_parent_rows.jsonl", "F3_B_EXECUTION.log",
    }
    require({path.name for path in output.iterdir() if path.is_file()} == core, "F3-B core file set drift")
    status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=root, capture_output=True, check=False)
    require(status.returncode == 0 and not status.stdout, "tracked worktree is not clean")
    validator_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    for relative, expected in protocol["audit_source_sha256"].items():
        require(sha256_file(root / relative) == expected, f"source drift: {relative}")
    historical_authority = protocol["historical_f2_r2_t3"]
    for path_key, hash_key in (
        ("report", "report_sha256"),
        ("validation", "validation_sha256"),
        ("manifest", "manifest_sha256"),
    ):
        require(
            sha256_file(root / historical_authority[path_key])
            == historical_authority[hash_key],
            f"historical F2 evidence drift: {path_key}",
        )
    _manifest(input_dir, "F3_A_COLLECTION_MANIFEST.json")
    _manifest(input_dir / "independent_validation", "F3_A_INDEPENDENT_VALIDATION_MANIFEST.json")
    parents = load_jsonl(input_dir / "independent_validation" / "validated_parent_timeseries_rows.jsonl")
    restores = load_jsonl(input_dir / "independent_validation" / "restore_validation_rows.jsonl")
    restore_by_id = {row["parent_id"]: row for row in restores}
    require(len(parents) == len(restores) == 312 and len(restore_by_id) == 312, "312-parent inventory failed")
    groups: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for row in parents:
        groups.setdefault((int(row["init_row"]), int(row["repeat_index"])), []).append(row)
        context_keys = set(row["provider_request_context"])
        schema = load_json(root / protocol["observability_schema"])
        forbidden = set(schema["privileged_fields_forbidden_from_policy_or_critic"])
        require(not context_keys.intersection(forbidden), f"actual provider context leakage: {row['parent_id']}")
    expected_rows: list[dict[str, Any]] = []
    expected_canonical: list[dict[str, Any]] = []
    expected_failures: list[dict[str, Any]] = []
    for init_row in (1, 2, 3, 5):
        rows, canonical, failure = _recompute_failure(
            input_dir=input_dir, groups=groups, restore_by_id=restore_by_id,
            init_row=init_row,
            minimum_horizon=int(protocol["parent_legality"]["minimum_remaining_horizon"]),
            max_displacement=float(protocol["parent_legality"]["failed_grasp_max_pre_failure_displacement_m"]),
        )
        expected_rows.extend(rows)
        expected_canonical.append(canonical)
        expected_failures.append(failure)
    audit_rows = load_jsonl(output / "parent_window_rows.jsonl")
    canonical_rows = load_json(output / "canonical_parent_rows.json")
    rejected = load_jsonl(output / "rejected_parent_rows.jsonl")
    report = load_json(output / "F3_B_RECOVERABILITY_REPORT.json")
    require(len(audit_rows) == 312 and len(rejected) == 308 and len(canonical_rows) == 4, "F3-B output counts drift")
    audit_by_key = {(row["init_row"], row["repeat_index"], row["decision_index"]): row for row in audit_rows}
    content_exact = True
    for row in expected_rows:
        actual = audit_by_key[(row["init_row"], row["repeat_index"], row["decision_index"])]
        content_exact = content_exact and bool(
            actual["environment_timestep"] == row["environment_timestep"]
            and actual["remaining_horizon"] == row["remaining_horizon"]
            and actual["failure_type"] == row["failure_type"]
            and actual["maximum_stage"] == row["maximum_stage"]
            and actual["minimum_distance_decision"] == row["minimum_distance_decision"]
            and actual["first_persistent_deviation_decision"] == row["first_persistent_deviation_decision"]
            and actual["first_close_onset"] == row["first_close_onset"]
            and actual["first_bowl_contact_environment_timestep"] == row["first_contact_step"]
            and actual["correction_window_end_decision"] == row["window_end_decision"]
            and actual["temporal_window_valid"] == row["temporal"]
            and actual["horizon_sufficient"] == row["horizon"]
            and actual["object_state_recoverable"] == row["object"]
            and actual["snapshot_observation_exact"] == row["exact"]
            and actual["repeat_exact"] == row["repeat_exact"]
            and actual["legal_parent"] == row["legal"]
            and actual["snapshot_hash"] == row["snapshot_hash"]
            and actual["observation_hash"] == row["observation_hash"]
        )
    require(content_exact, "parent-window independent recomputation mismatch")
    canonical_exact = True
    for expected, actual in zip(expected_canonical, canonical_rows):
        canonical_exact = canonical_exact and bool(
            actual["init_row"] == expected["init_row"]
            and actual["failure_type"] == expected["failure_type"]
            and actual["maximum_stage"] == expected["maximum_stage"]
            and actual["correction_window_start"]["decision"] == expected["window_start_decision"]
            and actual["correction_window_end"]["decision"] == expected["window_end_decision"]
            and actual["selected_decision"] == expected["selected_decision"]
            and actual["selected_environment_timestep"] == expected["selected_environment_timestep"]
            and actual["remaining_horizon"] == expected["remaining_horizon"]
            and actual["snapshot_hash"] == expected["snapshot_hash"]
            and actual["observation_hash"] == expected["observation_hash"]
            and actual["selected"] == expected["selected"]
            and actual["action_recoverable"] == expected["action_recoverable"]
            and actual["confidence"] == expected["confidence"]
            and actual["candidate_outcome_used_for_selection"] is False
        )
    require(canonical_exact, "canonical selection independent recomputation mismatch")
    evidence = sum(row["evidence_complete"] for row in expected_failures)
    assessed = sum(row["recoverability_assessed"] for row in expected_failures)
    recoverable = sum(row["action_recoverable"] for row in expected_failures)
    canonical_count = sum(row["selected"] for row in expected_canonical)
    proportion = recoverable / assessed
    expected_route = (
        "F3_C_STAGE_CONDITIONED_K8_PROTOCOL_AUTHORIZED_NOT_RUN"
        if evidence >= 3 and assessed >= 3 and proportion >= 0.60 and canonical_count >= 3
        and all(row["confidence"] >= 0.90 for row in expected_canonical if row["selected"])
        else "STOP_CANDIDATE_ROUTE_LOW_RECOVERABILITY_CONFIRMED"
    )
    gate = report["gate"]
    require(
        gate["evidence_complete_count"] == evidence
        and gate["recoverability_assessed_count"] == assessed
        and gate["recoverable_count"] == recoverable
        and gate["recoverable_proportion"] == proportion
        and gate["valid_canonical_parent_count"] == canonical_count
        and gate["next_state"] == expected_route,
        "gate arithmetic mismatch",
    )
    forbidden = set(schema["privileged_fields_forbidden_from_policy_or_critic"])
    provider_isolated = not forbidden.intersection(schema["policy_provider_request_fields"])
    critic_isolated = not forbidden.intersection(schema["future_critic_feature_fields"])
    historical = report["historical_f2_r2_t3"]
    require(
        historical["classification"] == "HISTORICAL_SINGLE_PARENT_PROTOCOL_RESULT"
        and historical["recoverable_count"] == 1
        and historical["recoverable_proportion"] == 0.25
        and historical["preserved_not_overwritten"] is True,
        "historical F2 result not preserved",
    )
    checks = {
        "parent_inventory_312_exact": len(parents) == 312,
        "parent_windows_recomputed_exact": content_exact,
        "canonical_decisions_recomputed_exact": canonical_exact,
        "remaining_horizons_recomputed_exact": all(
            row["remaining_horizon"] == 400 - row["environment_timestep"] for row in expected_rows
        ),
        "repeat_payloads_exact": all(row["repeat_exact"] for row in expected_rows),
        "gate_arithmetic_exact": True,
        "privileged_provider_isolation": provider_isolated,
        "privileged_future_critic_isolation": critic_isolated,
        "historical_f2_single_parent_result_preserved": True,
        "execution_boundaries_zero": all(
            report["execution_boundaries"][key] == 0
            for key in (
                "simulator_rollouts", "simulator_resets", "environment_steps",
                "base_rollouts_rerun", "policy_inference_requests",
            )
        ),
        "candidate_opportunity_selector_critic_absent": not any(
            report["execution_boundaries"][key]
            for key in (
                "candidate_generated", "candidate_truth_run", "opportunity_run",
                "selector_trained", "critic_trained", "f3_c_executed",
            )
        ),
    }
    require(all(checks.values()), f"independent validation checks failed: {checks}")
    validation = {
        "schema_version": "c3g_f3_b_independent_validation_v1",
        "material_passport": {
            "origin_skill": "academic-research-suite/experiment-agent",
            "origin_mode": "validate",
            "origin_date": datetime.now(timezone.utc).isoformat(),
            "verification_status": "VERIFIED",
            "version_label": "f3_b_multi_parent_recoverability_v1",
        },
        "status": PASS,
        "validator_git_commit": validator_commit,
        "independent_validator_source": "c3g/experiments/f3_b_validation.py",
        "audit_implementation_imported": False,
        "checks": checks,
        "parent_inventory_count": 312,
        "rejected_parent_count": 308,
        "canonical_parent_count": canonical_count,
        "selected_decisions": {str(row["init_row"]): row["selected_decision"] for row in expected_canonical},
        "gate": {
            "evidence_complete_count": evidence,
            "recoverability_assessed_count": assessed,
            "recoverable_count": recoverable,
            "recoverable_proportion": proportion,
            "valid_canonical_parent_count": canonical_count,
            "final_route": expected_route,
        },
        "execution_boundaries": {
            "simulator_rollouts": 0, "simulator_resets": 0, "environment_steps": 0,
            "policy_inference_requests": 0, "candidate_generated": False,
            "opportunity_run": False, "selector_trained": False, "critic_trained": False,
        },
    }
    atomic_json(output / "F3_B_INDEPENDENT_VALIDATION.json", validation)
    files = {
        path.name: sha256_file(path)
        for path in sorted(output.iterdir())
        if path.is_file() and path.name != "F3_B_MANIFEST.json"
    }
    require(set(files) == core | {"F3_B_INDEPENDENT_VALIDATION.json"}, "final file set drift")
    manifest = {
        "schema_version": "c3g_f3_b_manifest_v1",
        "status": PASS,
        "files_sha256": files,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    atomic_json(output / "F3_B_MANIFEST.json", manifest)
    return validation
