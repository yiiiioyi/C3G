"""Independent validator for F4-A1-R0; never imports the repair builder."""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


OUTPUT = Path("outputs/f4_a1_r0_protocol_repair")
PASS = "F4_A1_R0_PROTOCOL_REPAIR_PASS"
VALIDATION_PASS = "F4_A1_R0_INDEPENDENT_VALIDATION_PASS"
NEXT = "F4_A1A_RAW_SUCCESS_COLLECTION_AUTHORIZED_NOT_RUN"
STAGES = [
    "S0_MOVE_TO_PREGRASP", "S1_ALIGN_WITH_BOWL", "S2_DESCEND_TO_CONTACT",
    "S3_CLOSE_AND_HOLD", "S4_VERIFY_GRASP", "S5_INITIAL_LIFT", "S6_HANDOFF_TO_PI05",
]
REPEAT_FIELDS = [
    "terminal_success", "termination_reason", "environment_steps", "decision_count",
    "provider_request_count", "initial_closure_hash", "initial_observation_tree_hash",
    "initial_observation_bytes_hash", "executed_action_sequence_hash", "final_closure_hash",
    "final_observation_tree_hash", "final_observation_bytes_hash", "per_step_eef_pose_array_hash",
    "per_step_bowl_pose_array_hash", "per_step_ramekin_pose_array_hash", "per_step_plate_pose_array_hash",
    "per_step_gripper_state_array_hash", "per_step_object_contact_array_hash",
    "per_step_grasp_evidence_array_hash", "per_step_bowl_ramekin_contact_array_hash",
    "per_step_bowl_height_array_hash", "per_step_drop_slip_raw_signal_array_hash",
    "provider_identity_sequence_hash",
]


class ValidationError(RuntimeError):
    pass


def _json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _atomic_bytes(path: Path, data: bytes) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _atomic_json(path: Path, value: Any) -> None:
    _atomic_bytes(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


def quat_xyzw_to_matrix(quaternion: Any) -> np.ndarray:
    q = np.asarray(quaternion, dtype=np.float64)
    if q.shape != (4,) or not np.isfinite(q).all():
        raise ValueError("quaternion must be finite xyzw shape (4,)")
    norm = float(np.linalg.norm(q))
    if norm < 1e-12:
        raise ValueError("quaternion norm below authority threshold")
    x, y, z, w = q / norm
    return np.array([
        [1 - 2 * (y*y + z*z), 2 * (x*y - z*w), 2 * (x*z + y*w)],
        [2 * (x*y + z*w), 1 - 2 * (x*x + z*z), 2 * (y*z - x*w)],
        [2 * (x*z - y*w), 2 * (y*z + x*w), 1 - 2 * (x*x + y*y)],
    ], dtype=np.float64)


def matrix_to_quat_xyzw(rotation: Any) -> np.ndarray:
    r = np.asarray(rotation, dtype=np.float64)
    validate_rotation(r)
    trace = float(np.trace(r))
    if trace > 0:
        s = math.sqrt(trace + 1.0) * 2
        q = np.array([(r[2,1]-r[1,2])/s, (r[0,2]-r[2,0])/s, (r[1,0]-r[0,1])/s, 0.25*s])
    else:
        i = int(np.argmax(np.diag(r)))
        if i == 0:
            s = math.sqrt(1.0 + r[0,0] - r[1,1] - r[2,2]) * 2
            q = np.array([0.25*s, (r[0,1]+r[1,0])/s, (r[0,2]+r[2,0])/s, (r[2,1]-r[1,2])/s])
        elif i == 1:
            s = math.sqrt(1.0 + r[1,1] - r[0,0] - r[2,2]) * 2
            q = np.array([(r[0,1]+r[1,0])/s, 0.25*s, (r[1,2]+r[2,1])/s, (r[0,2]-r[2,0])/s])
        else:
            s = math.sqrt(1.0 + r[2,2] - r[0,0] - r[1,1]) * 2
            q = np.array([(r[0,2]+r[2,0])/s, (r[1,2]+r[2,1])/s, 0.25*s, (r[1,0]-r[0,1])/s])
    q /= np.linalg.norm(q)
    if q[3] < 0 or (q[3] == 0 and q[np.flatnonzero(q[:3])[0]] < 0):
        q = -q
    return q


def validate_rotation(rotation: Any) -> None:
    r = np.asarray(rotation, dtype=np.float64)
    if r.shape != (3, 3) or not np.isfinite(r).all():
        raise ValueError("rotation must be finite shape (3,3)")
    if not np.allclose(r.T @ r, np.eye(3), atol=1e-8, rtol=0):
        raise ValueError("rotation is non-orthogonal")
    if not math.isclose(float(np.linalg.det(r)), 1.0, abs_tol=1e-8, rel_tol=0):
        raise ValueError("rotation determinant differs from +1")


def validate_transform(transform: Any) -> None:
    t = np.asarray(transform, dtype=np.float64)
    if t.shape != (4, 4) or not np.isfinite(t).all():
        raise ValueError("transform must be finite shape (4,4)")
    if not np.allclose(t[3], [0, 0, 0, 1], atol=1e-12, rtol=0):
        raise ValueError("invalid homogeneous last row")
    validate_rotation(t[:3, :3])


def _transform(position: Any, quat_xyzw: Any) -> np.ndarray:
    value = np.eye(4, dtype=np.float64)
    value[:3, :3] = quat_xyzw_to_matrix(quat_xyzw)
    value[:3, 3] = np.asarray(position, dtype=np.float64)
    validate_transform(value)
    return value


def pure_math_test_results() -> dict[str, bool]:
    results: dict[str, bool] = {}
    known = {
        "x90": np.array([math.sqrt(0.5), 0, 0, math.sqrt(0.5)]),
        "y90": np.array([0, math.sqrt(0.5), 0, math.sqrt(0.5)]),
        "z90": np.array([0, 0, math.sqrt(0.5), math.sqrt(0.5)]),
    }
    expected = {
        "x90": np.array([[1,0,0],[0,0,-1],[0,1,0]], dtype=float),
        "y90": np.array([[0,0,1],[0,1,0],[-1,0,0]], dtype=float),
        "z90": np.array([[0,-1,0],[1,0,0],[0,0,1]], dtype=float),
    }
    results["known_90_degree_rotations"] = all(np.allclose(quat_xyzw_to_matrix(known[k]), expected[k], atol=1e-12) for k in known)
    rotations = [np.eye(3), *expected.values()]
    results["matrix_quaternion_matrix_round_trip"] = all(np.allclose(quat_xyzw_to_matrix(matrix_to_quat_xyzw(r)), r, atol=1e-7) for r in rotations)
    results["quaternion_matrix_quaternion_up_to_sign"] = all(abs(float(np.dot(matrix_to_quat_xyzw(quat_xyzw_to_matrix(q)), q / np.linalg.norm(q)))) >= 1 - 1e-12 for q in known.values())
    a = _transform([0.1, -0.2, 0.3], known["z90"])
    results["inverse_composition_identity"] = np.allclose(np.linalg.inv(a) @ a, np.eye(4), atol=1e-10)
    b = _transform([-0.2, 0.3, 0.4], known["x90"])
    relative = np.linalg.inv(a) @ b
    results["bowl_world_frame_round_trip"] = np.allclose(a @ relative, b, atol=1e-10)
    def rejected(value: Any) -> bool:
        try:
            validate_transform(value)
        except ValueError:
            return True
        return False
    nonorth = np.eye(4); nonorth[0, 1] = 0.1
    detneg = np.eye(4); detneg[0, 0] = -1
    nan = np.eye(4); nan[0, 0] = np.nan
    inf = np.eye(4); inf[0, 0] = np.inf
    results["non_orthogonal_rejection"] = rejected(nonorth)
    results["determinant_rejection"] = rejected(detneg)
    results["nan_rejection"] = rejected(nan)
    results["inf_rejection"] = rejected(inf)
    results["all_pure_math_tests_pass"] = all(results.values())
    return results


def validate(*, repo_root: Path | str) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    output = root / OUTPUT
    repair = _json(root / "protocols/F4_A1_R0_PROTOCOL_REPAIR.json")
    a1a = _json(root / "protocols/F4_A1A_RAW_SUCCESS_COLLECTION_PROTOCOL.json")
    a1b = _json(root / "protocols/F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL.json")
    a1c = _json(root / "protocols/F4_A1C_SKILL_BANK_BUILD_PROTOCOL.json")
    report = _json(output / "F4_A1_R0_REPORT.json")
    inventory = _json(output / "protocol_field_inventory.json")
    inherited = _json(output / "inherited_authority_fields.json")
    s6 = _json(output / "resolved_s6_contract.json")
    se3 = _json(output / "se3_convention_audit.json")
    repeat = _json(output / "repeat_exact_contract.json")
    threshold = _json(output / "threshold_calibration_algorithm.json")
    workspace = _json(output / "workspace_continuity_authority.json")
    graph = _json(output / "protocol_cross_stage_dependency_graph.json")
    checks: dict[str, bool] = {}
    checks["old_blocked_protocol_preserved"] = bool(
        sha256_file(root / repair["legacy_protocol_marker"]["path"]) == repair["legacy_protocol_marker"]["sha256"]
        and repair["historical_block_preserved"]["commit"] == "7a924d7a1bb3fa2b4eee443487813f35e8f4ad54"
        and set(repair["historical_block_preserved"]["statuses"]) == {"F4_A1_BLOCKED_PROTOCOL_INCOMPLETE", "F4_A1_BLOCKED_INPUT_OR_PROTOCOL_DRIFT"}
    )
    checks["three_stage_separation_exact"] = repair["three_stage_order"] == ["F4-A1a_RAW_SUCCESS_TRAJECTORY_COLLECTION", "F4-A1b_OFFLINE_THRESHOLD_CALIBRATION", "F4-A1c_OBJECT_CENTRIC_SKILL_BANK_BUILD"]
    checks["a1a_has_no_segmentation_threshold_dependency"] = bool(a1a["se3_raw_acceptance"]["segmentation_thresholds_required"] is False and "skill_segmentation" in a1a["explicitly_forbidden"] and "pregrasp_threshold_calculation" in a1a["explicitly_forbidden"])
    base_authority = a1a["accepted_base_screen_authority"]
    base_files_exact = all(sha256_file(root / base_authority[key]["path"]) == base_authority[key]["sha256"] for key in ("manifest", "report", "per_episode_rows"))
    with (root / base_authority["per_episode_rows"]["path"]).open("r", encoding="utf-8") as handle:
        base_rows = [json.loads(line) for line in handle if line.strip()]
    selected = {int(row["episode_index"]): row for row in base_rows if row.get("suite") == "libero_spatial_swap" and int(row.get("task_id", -1)) == 5 and int(row.get("episode_index", -1)) in (0, 4)}
    checks["accepted_success_source_identity_exact"] = bool(
        base_files_exact and set(selected) == {0, 4}
        and all(selected[index]["terminal_success"] is True for index in (0, 4))
        and all(
            selected[index][field] == base_authority["source_rows"][f"row_{index}"][field]
            for index in (0, 4)
            for field in ("environment_seed", "position_init_state_identity_sha256", "initial_state_closure_hash", "initial_observation_hash")
        )
        and all(selected[index]["service_identity_sha256"] == base_authority["service_identity_sha256"] for index in (0, 4))
        and base_authority["future_A1a_outcomes_may_not_change_source_rows"] is True
    )
    checks["a1b_has_no_simulator_provider_dependency"] = not any(a1b["runtime_boundaries"].values())
    checks["a1c_requires_a1a_a1b_pass"] = bool(a1c["input_gate"]["A1a_status"] == "F4_A1A_RAW_SUCCESS_COLLECTION_PASS" and a1c["input_gate"]["A1b_status"] == "F4_A1B_THRESHOLD_CALIBRATION_PASS" and a1c["input_gate"]["threshold_manifest_frozen_before_start"])
    checks["s6_enum_semantic_nonconflicting"] = bool(repair["stage_enum"] == STAGES and a1c["stage_enum"] == STAGES and s6["enum"] == "S6_HANDOFF_TO_PI05" and s6["semantic_role"] == "HANDOFF_CONTINUATION" and s6["legacy_aliases_are_distinct_stages"] is False)
    tolerances = a1b["se3_convention"]["validation_tolerances"]
    checks["se3_authority_complete"] = bool(se3["matrix_is_identity_authority"] and se3["T_bowl_eef_equation"] == "inverse(T_world_bowl) @ T_world_eef" and se3["coordinate_system"] == "right-handed" and all(v is not None for v in tolerances.values()))
    q = se3["canonical_quaternion"]
    checks["quaternion_convention_complete"] = bool(q["element_order"] == "xyzw" and q["meaning"] and q["composition_order"] and q["normalization"] and q["sign_continuity"] and q["identity_authority"] is False)
    checks["pure_math_tests_pass"] = pure_math_test_results()["all_pure_math_tests_pass"]
    checks["repeat_exact_fields_complete"] = repeat["fields"] == REPEAT_FIELDS and repeat["policy"]["numeric_tolerance"] is None and repeat["policy"]["on_mismatch"] == "F4_A1A_REPEAT_NONDETERMINISM"
    constants = threshold["fixed_constants"]
    algorithms = threshold["algorithms"]
    checks["calibration_algorithms_deterministic"] = bool(all(v is not None for v in constants.values()) and set(algorithms) == {"contact", "first_close_onset", "stable_grasp", "initial_lift_onset", "stable_initial_lift_completion", "drop_slip", "pregrasp", "alignment"} and constants["numpy_quantile_method"] == "linear")
    checks["calibration_excludes_failure_parents"] = bool(threshold["input_gate"]["failure_parent_inputs"] is False and threshold["input_gate"]["candidate_or_rescue_outcome_inputs"] is False and graph["failure_or_candidate_edges"] == [])
    checks["workspace_authority_paths_explicit_and_exact"] = all((Path(item["path"]) if Path(item["path"]).is_absolute() else root / item["path"]).is_file() and sha256_file(Path(item["path"]) if Path(item["path"]).is_absolute() else root / item["path"]) == item["sha256"] for item in workspace["authority_files"].values())
    derivation = workspace["derivation"]
    checks["path_continuity_derivation_explicit"] = bool("maximum_translation_increment_per_env_step" in derivation and "maximum_rotation_increment_per_env_step" in derivation and derivation["maximum_gripper_event_transitions_per_segment"] == 1 and derivation["resolved_values_must_freeze_before_A1c"])
    checks["privileged_provider_and_critic_excluded"] = bool(a1a["privileged_isolation"]["provider_request_intersection"] == [] and a1a["privileged_isolation"]["future_critic_intersection"] == [] and a1b["privileged_role"]["deployable_feature"] is False and a1b["privileged_role"]["critic_feature"] is False)
    checks["f4_a2_not_run_critic_not_authorized"] = bool(_json(root / "protocols/F4_A2_PRIVILEGED_OCS_C3G_UPPER_BOUND_PROTOCOL.json")["status"] == "FROZEN_NOT_AUTHORIZED_NOT_RUN" and _json(root / "protocols/F4_OCS_C3G_METHOD_PROTOCOL.json")["critic_training_authorized"] is False)
    checks["artifact_inventory_complete"] = bool(inventory["missing_fields"] == [] and len(inventory["protocols"]) == 4 and inherited["f4_a2"] == "NOT_RUN" and inherited["accepted_base_screen_authority"] == base_authority and report["status"] == PASS and report["next_status"] == NEXT)
    checks["dependency_graph_exact"] = graph["edges"] == [["A1a", "A1a_IV"], ["A1a_IV", "A1b"], ["A1b", "A1b_IV"], ["A1b_IV", "A1c"], ["A1c", "A1c_IV"], ["A1c_IV", "F4-A2"]] and graph["automatic_execution_edges"] == []
    checks["protocol_markdown_present"] = all((root / path.replace(".json", ".md")).is_file() and (root / path.replace(".json", ".md")).stat().st_size > 100 for path in ["protocols/F4_A1_R0_PROTOCOL_REPAIR.json", "protocols/F4_A1A_RAW_SUCCESS_COLLECTION_PROTOCOL.json", "protocols/F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL.json", "protocols/F4_A1C_SKILL_BANK_BUILD_PROTOCOL.json"])
    checks["zero_execution_boundaries"] = not any(report["execution_counts"].values()) and report["a1a_executed"] is False
    checks["all_checks_pass"] = all(checks.values())
    validation = {
        "schema_version": "c3g_f4_a1_r0_independent_validation_v1",
        "status": VALIDATION_PASS if checks["all_checks_pass"] else "F4_A1_R0_PROTOCOL_STILL_INCOMPLETE",
        "collector_implementation_imported": False,
        "material_passport": {"origin_skill": "academic-research-suite/experiment-agent", "origin_mode": "validate", "verification_status": "VERIFIED", "version_label": "f4_a1_r0_protocol_repair_v1"},
        "checks": checks,
        "check_count": len(checks) - 1,
        "pure_math_tests": pure_math_test_results(),
        "execution_counts": report["execution_counts"],
        "next_status": NEXT if checks["all_checks_pass"] else None,
    }
    _atomic_json(output / "F4_A1_R0_INDEPENDENT_VALIDATION.json", validation)
    if not checks["all_checks_pass"]:
        raise ValidationError(f"independent validation failed: {checks}")
    report["material_passport"]["verification_status"] = VALIDATION_PASS
    _atomic_json(output / "F4_A1_R0_REPORT.json", report)
    report_md = (output / "F4_A1_R0_REPORT.md").read_text(encoding="utf-8")
    report_md = report_md.replace("Verification status: PENDING_INDEPENDENT_VALIDATION", f"Verification status: {VALIDATION_PASS}")
    _atomic_bytes(output / "F4_A1_R0_REPORT.md", report_md.encode())
    files = {str(path.relative_to(output)): sha256_file(path) for path in sorted(output.rglob("*")) if path.is_file() and path.name != "F4_A1_R0_MANIFEST.json"}
    protocol_paths = ["protocols/F4_A1_R0_PROTOCOL_REPAIR.json", "protocols/F4_A1A_RAW_SUCCESS_COLLECTION_PROTOCOL.json", "protocols/F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL.json", "protocols/F4_A1C_SKILL_BANK_BUILD_PROTOCOL.json"]
    manifest = {"schema_version": "c3g_f4_a1_r0_manifest_v1", "status": PASS, "files_sha256": files, "protocol_files_sha256": {path: sha256_file(root / path) for path in protocol_paths}}
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(output / "F4_A1_R0_MANIFEST.json", manifest)
    return validation
