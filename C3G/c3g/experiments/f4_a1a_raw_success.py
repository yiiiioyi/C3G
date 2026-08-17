"""F4-A1a raw successful-trajectory collection with no stage inference."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from c3g.data.real_fresh_lineage import action_array_hash, stable_observation_bytes
from c3g.experiments.f2_r2_observability import execute_instrumented_prefix
from c3g.experiments.position_policy_contract import validate_policy_response
from c3g.experiments.position_restore_gate import array_identity_hash
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.sim.libero import _load_init_states
from c3g.sim.libero_pro_task_transplant import PositionTaskTransplantAdapter, PositionTaskTransplantConfig
from c3g.sim.libero_state import LiberoStateClosure, capture_libero_state
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file, sha256_json


SCHEMA = "c3g_f4_a1a_raw_success_collection_v1"
PASS = "F4_A1A_RAW_SUCCESS_COLLECTION_PASS"
NONDETERMINISM = "F4_A1A_REPEAT_NONDETERMINISM"
INCOMPLETE = "F4_A1A_BLOCKED_INCOMPLETE_OBJECT_EVIDENCE"
PIPELINE_BLOCKED = "F4_A1A_PIPELINE_BLOCKED"
DRIFT = "F4_A1A_BLOCKED_INPUT_OR_PROTOCOL_DRIFT"
FINAL_COMMIT = "f60f5f733ad5ae38105d634581354efc9bfdf2e3"
EXPECTED_A1A_SHA = "d113a2b749162a5bb97030ffe04360eb80d89a394da21c9127e79366e47dbc57"
EXPECTED_SERVICE_SHA = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
OBJECTS = {
    "black_bowl": "akita_black_bowl_1",
    "ramekin": "glazed_rim_porcelain_ramekin_1",
    "plate": "plate_1",
}
PRIVILEGED_KEYS = {
    "eef_pose", "black_bowl_pose", "plate_pose", "ramekin_pose",
    "eef_to_black_bowl_distance", "bowl_to_plate_distance",
    "bowl_vertical_displacement", "bowl_displacement_from_initial_pose",
    "object_attributed_contact_pairs", "raw_grasp_evidence", "raw_lift_evidence",
    "raw_drop_slip_signals", "T_world_eef", "T_world_bowl", "T_bowl_eef",
}


class F4A1AError(RuntimeError):
    pass


def _atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise F4A1AError(f"JSON object required: {path}")
    return value


def _write_json(path: Path, value: Any) -> None:
    _atomic_text(path, json.dumps(value, indent=2, sort_keys=True) + "\n")


def _array_hash(value: Any) -> str:
    array = np.ascontiguousarray(np.asarray(value))
    digest = hashlib.sha256()
    digest.update(array.dtype.str.encode("ascii"))
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def _observation_tree_hash(observation: Mapping[str, Any]) -> str:
    digest = hashlib.sha256()
    for key in sorted(observation):
        encoded = str(key).encode("utf-8")
        array = np.ascontiguousarray(np.asarray(observation[key]))
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)
        digest.update(array.dtype.str.encode("ascii"))
        digest.update(str(array.shape).encode("ascii"))
        digest.update(array.tobytes())
    return digest.hexdigest()


def _canonical_manifest_ok(path: Path) -> bool:
    value = _json(path)
    embedded = value.get("manifest_sha256")
    canonical = {key: item for key, item in value.items() if key != "manifest_sha256"}
    return embedded == sha256_json(canonical)


def _verify_inputs(root: Path) -> dict[str, Any]:
    execution_path = root / "F4_A1A_EXECUTION_PROTOCOL.json"
    execution = _json(execution_path)
    protocol_path = root / "protocols/F4_A1A_RAW_SUCCESS_COLLECTION_PROTOCOL.json"
    repair_path = root / "protocols/F4_A1_R0_PROTOCOL_REPAIR.json"
    out = root / "outputs/f4_a1_r0_protocol_repair"
    report_path = out / "F4_A1_R0_REPORT.json"
    validation_path = out / "F4_A1_R0_INDEPENDENT_VALIDATION.json"
    manifest_path = out / "F4_A1_R0_MANIFEST.json"
    expected = {
        report_path: "2b6a3d77aadf6a78f98abee65d260c2619ea4a87b0a8314440a7dc8a347b2d9c",
        validation_path: "1a99ebc12637305341700cb385cda02ef67d6e1d94892fc8227869cdc751f077",
        manifest_path: "78da93a88afa83f18930c99fc82ac53d0f84dbc6aed22189baafc4629952891b",
    }
    checks: dict[str, bool] = {
        "execution_authorized": execution.get("status") == "F4_A1A_FORMAL_EXECUTION_AUTHORIZED_NOT_RUN",
        "automatic_retry_disabled": execution.get("automatic_retry") is False,
        "a1a_protocol_sha256": sha256_file(protocol_path) == EXPECTED_A1A_SHA,
        "repair_protocol_present": repair_path.is_file(),
        "r0_manifest_canonical": _canonical_manifest_ok(manifest_path),
        "r0_report_status": _json(report_path).get("status") == "F4_A1_R0_PROTOCOL_REPAIR_PASS",
        "r0_validation_status": _json(validation_path).get("status") == "F4_A1_R0_INDEPENDENT_VALIDATION_PASS",
    }
    for relative, expected_hash in execution["source_sha256"].items():
        checks[f"execution_source:{relative}"] = sha256_file(root / relative) == expected_hash
    checks.update({f"sha256:{p.name}": sha256_file(p) == h for p, h in expected.items()})
    manifest = _json(manifest_path)
    for relative, expected_hash in manifest["files_sha256"].items():
        checks[f"r0_file:{relative}"] = sha256_file(out / relative) == expected_hash
    for relative, expected_hash in manifest["protocol_files_sha256"].items():
        checks[f"r0_protocol:{relative}"] = sha256_file(root / relative) == expected_hash
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    ancestry = subprocess.run(
        ["git", "merge-base", "--is-ancestor", FINAL_COMMIT, head], cwd=root
    ).returncode == 0
    checks["r0_final_commit_is_ancestor"] = ancestry
    checks["clean_committed_t0"] = not subprocess.check_output(
        ["git", "status", "--porcelain"], cwd=root, text=True
    ).strip()
    protocol = _json(protocol_path)
    checks["workload_exact"] = protocol.get("workload", {}).get("execution_order") == [
        [0, 0], [0, 1], [0, 2], [4, 0], [4, 1], [4, 2]
    ]
    checks["task_identity_exact"] = protocol["workload"]["task_definition_identity_sha256"] == "0c63b5ce16374ff83d2b46f9a06e4406cfb1386927e6288f514e878d80c23dd0"
    if not all(checks.values()):
        raise F4A1AError(f"{DRIFT}: {[k for k,v in checks.items() if not v]}")
    return {"checks": checks, "head": head, "protocol": protocol}


def _quat_xyzw_matrix(q: Any) -> np.ndarray:
    q = np.asarray(q, dtype=np.float64).reshape(4)
    norm = float(np.linalg.norm(q))
    if not np.isfinite(q).all() or norm < 1e-12:
        raise F4A1AError("invalid raw quaternion")
    x, y, z, w = q / norm
    return np.asarray([
        [1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
        [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
        [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)],
    ], dtype=np.float64)


def _transform(position: Any, quaternion: Any, *, order: str) -> np.ndarray:
    q = np.asarray(quaternion, dtype=np.float64).reshape(4)
    if order == "wxyz":
        q = q[[1, 2, 3, 0]]
    result = np.eye(4, dtype=np.float64)
    result[:3, :3] = _quat_xyzw_matrix(q)
    result[:3, 3] = np.asarray(position, dtype=np.float64).reshape(3)
    return result


def _validate_transform(value: np.ndarray, tolerance: Mapping[str, Any]) -> bool:
    r = value[:3, :3]
    return bool(
        value.shape == (4, 4) and np.isfinite(value).all()
        and np.allclose(value[3], [0, 0, 0, 1], atol=float(tolerance["homogeneous_last_row_atol"]), rtol=0)
        and np.allclose(r.T @ r, np.eye(3), atol=float(tolerance["rotation_orthogonality_atol"]), rtol=0)
        and abs(float(np.linalg.det(r))-1) <= float(tolerance["rotation_determinant_atol"])
    )


class RawTracker:
    """Extract raw simulator facts only; no calibrated thresholds or stage labels."""

    def __init__(self, adapter: Any, tolerances: Mapping[str, Any]) -> None:
        self.adapter = adapter
        self.tolerances = tolerances
        self.initial_bowl: np.ndarray | None = None
        self.previous_bowl: np.ndarray | None = None
        self.previous_grasp = False
        self.peak_height: float | None = None
        self.rows: list[dict[str, Any]] = []
        self.transform_valid = 0

    def capture(self, *, observation: Mapping[str, Any], environment_action: np.ndarray,
                decision_index: int, prefix_offset: int, runtime: Mapping[str, Any],
                terminal_reason: str | None, action_ids: Mapping[str, str]) -> None:
        outer, inner, sim = self.adapter.env, self.adapter.env.env, self.adapter.env.sim
        body_ids = inner.obj_body_id
        pose: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        for label, name in OBJECTS.items():
            body = body_ids[name]
            pose[label] = (np.asarray(sim.data.body_xpos[body], dtype=np.float64).copy(),
                           np.asarray(sim.data.body_xquat[body], dtype=np.float64).copy())
        eef_pos = np.asarray(observation["robot0_eef_pos"], dtype=np.float64).reshape(3)
        eef_quat = np.asarray(observation["robot0_eef_quat"], dtype=np.float64).reshape(4)
        gripper = np.asarray(observation["robot0_gripper_qpos"], dtype=np.float64).reshape(2)
        bowl_pos = pose["black_bowl"][0]
        if self.initial_bowl is None:
            self.initial_bowl = bowl_pos.copy()
        important = outer.robots[0].gripper.important_geoms
        labels: dict[str, str] = {}
        for label, names in (("left_finger", important.get("left_finger", ())),
                             ("right_finger", important.get("right_finger", ()))):
            for name in names: labels[str(name)] = label
        for label, name in OBJECTS.items():
            model = inner.get_object(name)
            if model is None: raise F4A1AError(f"missing object model: {name}")
            for geom in model.contact_geoms: labels[str(geom)] = label
        pairs = []
        for contact in sim.data.contact[:int(sim.data.ncon)]:
            a = str(sim.model.geom_id2name(int(contact.geom1)) or "")
            b = str(sim.model.geom_id2name(int(contact.geom2)) or "")
            if a in labels or b in labels:
                pairs.append({"geom_a": a, "geom_b": b,
                              "object_a": labels.get(a, f"other:{a}"),
                              "object_b": labels.get(b, f"other:{b}")})
        pairs.sort(key=lambda x: (x["geom_a"], x["geom_b"]))
        def contact(a: str, b: str) -> bool:
            return any({p["object_a"],p["object_b"]} == {a,b} for p in pairs)
        left = contact("black_bowl", "left_finger")
        right = contact("black_bowl", "right_finger")
        grasp = left and right
        support = contact("black_bowl", "ramekin")
        displacement = bowl_pos - self.initial_bowl
        movement = np.zeros(3) if self.previous_bowl is None else bowl_pos-self.previous_bowl
        peak_before = float(bowl_pos[2]) if self.peak_height is None else self.peak_height
        raw_lift = bool(displacement[2] > 0 and not support)
        raw_drop = {
            "grasp_lost": bool(self.previous_grasp and not grasp),
            "descending_from_observed_peak": bool(float(bowl_pos[2]) < peak_before),
            "negative_step_vertical_motion": bool(movement[2] < 0),
        }
        Tw_eef = _transform(eef_pos, eef_quat, order="xyzw")
        Tw_bowl = _transform(*pose["black_bowl"], order="wxyz")
        Tw_ramekin = _transform(*pose["ramekin"], order="wxyz")
        Tw_plate = _transform(*pose["plate"], order="wxyz")
        Tb_eef = np.linalg.inv(Tw_bowl) @ Tw_eef
        transforms = [Tw_eef, Tw_bowl, Tw_ramekin, Tw_plate, Tb_eef]
        valid = all(_validate_transform(t, self.tolerances) for t in transforms)
        if valid: self.transform_valid += 1
        row = {
            "schema_version": SCHEMA,
            "evidence_label": "DEVELOPMENT_TEACHER_RAW_EVIDENCE",
            "environment_timestep": int(runtime["environment_step"]),
            "decision_index": int(decision_index), "prefix_offset": int(prefix_offset),
            "eef_position_xyz_m": eef_pos.tolist(), "eef_rotation_matrix": Tw_eef[:3,:3].tolist(),
            "eef_quaternion_raw_xyzw": eef_quat.tolist(), "T_world_eef": Tw_eef.tolist(),
            "black_bowl_position_xyz_m": bowl_pos.tolist(),
            "black_bowl_quaternion_raw_wxyz": pose["black_bowl"][1].tolist(), "T_world_bowl": Tw_bowl.tolist(),
            "T_bowl_eef": Tb_eef.tolist(),
            "ramekin_position_xyz_m": pose["ramekin"][0].tolist(),
            "ramekin_quaternion_raw_wxyz": pose["ramekin"][1].tolist(), "T_world_ramekin": Tw_ramekin.tolist(),
            "plate_position_xyz_m": pose["plate"][0].tolist(),
            "plate_quaternion_raw_wxyz": pose["plate"][1].tolist(), "T_world_plate": Tw_plate.tolist(),
            "gripper_state": gripper.tolist(), "executed_environment_action": environment_action.tolist(),
            **action_ids,
            "eef_to_bowl_distance_m": float(np.linalg.norm(eef_pos-bowl_pos)),
            "bowl_to_plate_distance_m": float(np.linalg.norm(bowl_pos-pose["plate"][0])),
            "bowl_vertical_displacement_m": float(displacement[2]),
            "bowl_displacement_m": float(np.linalg.norm(displacement)),
            "eef_bowl_contact": bool(left or right), "left_finger_bowl_contact": bool(left),
            "right_finger_bowl_contact": bool(right), "bowl_grasp_raw_bilateral_contact": bool(grasp),
            "bowl_ramekin_contact": bool(support),
            "raw_gripper_close_signal": bool(float(environment_action[6]) > 0),
            "raw_grasp_evidence": bool(grasp), "raw_lift_evidence": raw_lift,
            "bowl_height_m": float(bowl_pos[2]), "drop_slip_raw_signals": raw_drop,
            "object_attributed_contact_pairs": pairs,
            "terminal_signals": {"success": bool(self.adapter.get_terminal_success()),
                                 "internal_done": bool(runtime["internal_done"]),
                                 "terminal_reason": terminal_reason},
            "all_registered_se3_valid": valid,
        }
        self.rows.append(row)
        self.previous_bowl = bowl_pos.copy(); self.previous_grasp = grasp
        self.peak_height = max(peak_before, float(bowl_pos[2]))


def _save_npz(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, **{str(k): np.asarray(v) for k,v in payload.items()})


def _run_rollout(root: Path, work: Path, protocol: Mapping[str, Any], client: Any,
                 identity: Any, identity_sha: str, row_index: int, repeat_index: int,
                 collector_commit: str, se3: Mapping[str, Any]) -> tuple[dict[str, Any], list[dict[str,Any]], list[dict[str,Any]]]:
    source = protocol["accepted_base_screen_authority"]["source_rows"][f"row_{row_index}"]
    seed = int(source["environment_seed"])
    cfg = _json(root / "configs/f2_r1_t6_position_base_screen_restart_v1.json")
    rollout = work / "rollouts" / f"row-{row_index:02d}" / f"repeat-{repeat_index}"
    rollout.mkdir(parents=True)
    adapter = PositionTaskTransplantAdapter(PositionTaskTransplantConfig(
        suite="libero_spatial_swap", task_id=5, episode_index=row_index, seed=seed,
        code_root=Path(cfg["code_root"]), data_root=Path(cfg["data_root"]),
        identity_path=root/cfg["benchmark_identity_path"], canonical_runtime_root=Path(cfg["canonical_runtime_root"]),
        observation_size=64, settle_steps=10, renderer_offsamples=0, control_mode="relative", max_episode_steps=400))
    decisions: list[dict[str,Any]] = []
    try:
        adapter.reset()
        definition = adapter.task_definition
        if definition is None or definition.identity["identity_sha256"] != protocol["workload"]["task_definition_identity_sha256"]:
            raise F4A1AError("task definition identity drift")
        table = _load_init_states(definition.init_state_path)
        if array_identity_hash(table[row_index]) != source["position_init_state_identity_sha256"]:
            raise F4A1AError("init identity drift")
        initial_observation = adapter.current_observation()
        initial_bytes = stable_observation_bytes(initial_observation)
        initial_tree_hash = _observation_tree_hash(initial_observation)
        initial_bytes_hash = hashlib.sha256(initial_bytes).hexdigest()
        initial_closure = adapter.state_closure_hash()
        if initial_closure != source["initial_state_closure_hash"] or initial_bytes_hash != source["initial_observation_hash"]:
            raise F4A1AError("source initial closure/observation drift")
        tracker = RawTracker(adapter, se3["validation_tolerances"])
        total_steps = decision_index = provider_calls = 0
        executed_all: list[np.ndarray] = []
        identity_sequence: list[str] = []
        termination_reason: str | None = None
        while total_steps < 400:
            if adapter._episode_done:
                raise F4A1AError("provider request after terminal")
            observation = adapter.current_observation()
            obs_bytes = stable_observation_bytes(observation)
            obs_tree_hash = _observation_tree_hash(observation)
            obs_bytes_hash = hashlib.sha256(obs_bytes).hexdigest()
            closure = capture_libero_state(adapter.env, environment_seed=seed)
            if len(closure) != 203:
                raise F4A1AError(f"closure field count is {len(closure)}, expected 203")
            decision_dir = rollout / "decisions" / f"decision-{decision_index:03d}"
            _save_npz(decision_dir/"closure_203_fields.npz", closure)
            _save_npz(decision_dir/"observation_tree.npz", observation)
            (decision_dir/"observation_bytes.bin").write_bytes(obs_bytes)
            context = {"suite":"libero_spatial_swap", "task_id":5, "init_row":row_index,
                       "repeat_index":repeat_index, "decision_index":decision_index,
                       "environment_step":total_steps}
            intersection = sorted(PRIVILEGED_KEYS.intersection(context))
            if intersection: raise F4A1AError(f"privileged provider intersection: {intersection}")
            request_id = f"f4-a1a:{collector_commit[:12]}:row-{row_index}:repeat-{repeat_index}:decision-{decision_index}"
            raw, post, environment, metadata = client.infer(
                observation_bytes=obs_bytes, instruction=adapter.task_instruction,
                deterministic_seed=0, request_id=request_id, request_context=context)
            provider_calls += 1
            if metadata["identity_sha256"] != identity_sha:
                raise F4A1AError("service identity drift")
            validate_policy_response(raw=raw, postprocessed=post, environment=environment,
                                     metadata=metadata, expected_identity=identity.to_dict(),
                                     observation_hash=obs_bytes_hash)
            remaining = 400-total_steps; prefix = min(10, remaining)
            ids = {"raw_policy_action_identity": metadata["raw_action_hash"],
                   "postprocessed_action_identity": metadata["postprocessed_action_hash"],
                   "environment_action_identity": metadata["environment_action_hash"]}
            prefix_counter = {"value": 0}
            def observer(**kwargs: Any) -> None:
                tracker.capture(observation=kwargs["observation"], environment_action=kwargs["environment_action"],
                                decision_index=decision_index, prefix_offset=prefix_counter["value"],
                                runtime=kwargs["runtime"], terminal_reason=kwargs["terminal_reason"], action_ids=ids)
                prefix_counter["value"] += 1
            result = execute_instrumented_prefix(adapter, ActionChunk(environment, identity.chunk_size, 7,
                identity.action_space, identity.normalization_id), execution_prefix=prefix, step_observer=observer)
            executed = np.asarray(environment[:result.steps_executed], dtype=np.float64)
            executed_all.append(executed)
            _save_npz(decision_dir/"action_arrays.npz", {"raw":raw, "postprocessed":post,
                       "environment":environment, "executed_prefix":executed})
            provider_record = {"request_context":context, "request_id":request_id,
                               "provider_identity":identity.to_dict(), "provider_identity_sha256":identity_sha,
                               "privileged_provider_intersection":intersection}
            _write_json(decision_dir/"provider_context.json", provider_record)
            file_hashes = {str(p.relative_to(rollout)):sha256_file(p) for p in sorted(decision_dir.iterdir()) if p.is_file()}
            decision_row = {
                "schema_version":SCHEMA, "source_row":row_index, "repeat_index":repeat_index,
                "decision_index":decision_index, "environment_timestep":total_steps,
                "closure_snapshot_203_fields":len(closure), "closure_hash":LiberoStateClosure.from_payload(closure).state_hash,
                "observation_tree_hash":obs_tree_hash, "observation_bytes_hash":obs_bytes_hash,
                "remaining_horizon":400-total_steps, "provider_request_context":context,
                "provider_identity":identity.to_dict(), "provider_identity_sha256":identity_sha,
                "raw_policy_action_hash":metadata["raw_action_hash"],
                "postprocessed_action_hash":metadata["postprocessed_action_hash"],
                "environment_action_hash":metadata["environment_action_hash"],
                "executed_prefix_hash":action_array_hash(executed), "executed_prefix_length":int(result.steps_executed),
                "task_definition_identity_sha256":definition.identity["identity_sha256"],
                "position_init_state_identity_sha256":source["position_init_state_identity_sha256"],
                "environment_seed":seed, "policy_seed":0, "files_sha256":file_hashes,
            }
            decisions.append(decision_row); identity_sequence.append(identity_sha)
            total_steps += int(result.steps_executed); decision_index += 1
            if result.terminated:
                termination_reason = result.terminal_reason; break
            if result.steps_executed <= 0: raise F4A1AError("rollout made no progress")
        final_observation = adapter.current_observation()
        arrays = {
            "eef_pose":np.asarray([[*r["eef_position_xyz_m"],*np.asarray(r["eef_rotation_matrix"]).reshape(-1)] for r in tracker.rows]),
            "bowl_pose":np.asarray([[*r["black_bowl_position_xyz_m"],*np.asarray(r["T_world_bowl"])[:3,:3].reshape(-1)] for r in tracker.rows]),
            "ramekin_pose":np.asarray([[*r["ramekin_position_xyz_m"],*np.asarray(r["T_world_ramekin"])[:3,:3].reshape(-1)] for r in tracker.rows]),
            "plate_pose":np.asarray([[*r["plate_position_xyz_m"],*np.asarray(r["T_world_plate"])[:3,:3].reshape(-1)] for r in tracker.rows]),
            "gripper":np.asarray([r["gripper_state"] for r in tracker.rows]),
            "object_contact":np.asarray([[r["eef_bowl_contact"],r["left_finger_bowl_contact"],r["right_finger_bowl_contact"]] for r in tracker.rows],dtype=np.uint8),
            "grasp":np.asarray([r["raw_grasp_evidence"] for r in tracker.rows],dtype=np.uint8),
            "lift":np.asarray([r["raw_lift_evidence"] for r in tracker.rows],dtype=np.uint8),
            "bowl_ramekin_contact":np.asarray([r["bowl_ramekin_contact"] for r in tracker.rows],dtype=np.uint8),
            "bowl_height":np.asarray([r["bowl_height_m"] for r in tracker.rows]),
            "drop":np.asarray([[*r["drop_slip_raw_signals"].values()] for r in tracker.rows],dtype=np.uint8),
            "executed":np.concatenate(executed_all,axis=0),
        }
        _save_npz(rollout/"registered_trajectory_arrays.npz", arrays)
        _atomic_text(rollout/"step_object_rows.jsonl", "".join(json.dumps(r,sort_keys=True)+"\n" for r in tracker.rows))
        _atomic_text(rollout/"decision_snapshot_rows.jsonl", "".join(json.dumps(r,sort_keys=True)+"\n" for r in decisions))
        field_hashes = {
            "per_step_eef_pose_array_hash":_array_hash(arrays["eef_pose"]),
            "per_step_bowl_pose_array_hash":_array_hash(arrays["bowl_pose"]),
            "per_step_ramekin_pose_array_hash":_array_hash(arrays["ramekin_pose"]),
            "per_step_plate_pose_array_hash":_array_hash(arrays["plate_pose"]),
            "per_step_gripper_state_array_hash":_array_hash(arrays["gripper"]),
            "per_step_object_contact_array_hash":_array_hash(arrays["object_contact"]),
            "per_step_grasp_evidence_array_hash":_array_hash(arrays["grasp"]),
            "per_step_raw_lift_evidence_array_hash":_array_hash(arrays["lift"]),
            "per_step_bowl_ramekin_contact_array_hash":_array_hash(arrays["bowl_ramekin_contact"]),
            "per_step_bowl_height_array_hash":_array_hash(arrays["bowl_height"]),
            "per_step_drop_slip_raw_signal_array_hash":_array_hash(arrays["drop"]),
        }
        terminal_success = bool(adapter.get_terminal_success())
        summary = {
            "schema_version":SCHEMA, "source_row":row_index, "repeat_index":repeat_index,
            "terminal_success":terminal_success, "termination_reason":termination_reason,
            "environment_steps":total_steps, "decision_count":decision_index,
            "provider_request_count":provider_calls, "initial_closure_hash":initial_closure,
            "initial_observation_tree_hash":initial_tree_hash, "initial_observation_bytes_hash":initial_bytes_hash,
            "executed_action_sequence_hash":_array_hash(arrays["executed"]),
            "final_closure_hash":adapter.state_closure_hash(),
            "final_observation_tree_hash":_observation_tree_hash(final_observation),
            "final_observation_bytes_hash":hashlib.sha256(stable_observation_bytes(final_observation)).hexdigest(),
            **field_hashes, "provider_identity_sequence_hash":sha256_json(identity_sequence),
            "object_step_count":len(tracker.rows), "valid_se3_rows":tracker.transform_valid,
            "snapshot_inventory_count":len(decisions), "post_terminal_env_steps":int(adapter._post_terminal_step_attempts),
            "provider_requests_after_terminal":0, "infrastructure_failures":0,
            "policy_action_rejections":0, "privileged_provider_intersection":[],
        }
        _write_json(rollout/"rollout_summary.json", summary)
        files = {str(p.relative_to(rollout)):sha256_file(p) for p in sorted(rollout.rglob("*")) if p.is_file()}
        manifest = {"schema_version":SCHEMA,"source_row":row_index,"repeat_index":repeat_index,
                    "bundle_complete":True,"files_sha256":files}
        manifest["manifest_sha256"] = sha256_json(manifest)
        _write_json(rollout/"ROLLOUT_MANIFEST.json", manifest)
        return summary, tracker.rows, decisions
    finally:
        adapter.close()


def _repeat_comparison(summaries: Sequence[Mapping[str, Any]], fields: Sequence[str]) -> dict[str, Any]:
    result: dict[str,Any] = {"schema_version":SCHEMA,"comparison":"byte-exact values/SHA256","numeric_tolerance":None,"rows":{}}
    for source in (0,4):
        rows = [r for r in summaries if int(r["source_row"]) == source]
        comparisons = {field:len({json.dumps(r.get(field),sort_keys=True) for r in rows}) == 1 for field in fields}
        comparisons["per_step_raw_lift_evidence_array_hash"] = len({r["per_step_raw_lift_evidence_array_hash"] for r in rows}) == 1
        result["rows"][f"row_{source}"] = {"repeat_count":len(rows),"fields":comparisons,"all_exact":len(rows)==3 and all(comparisons.values())}
    result["all_exact"] = all(v["all_exact"] for v in result["rows"].values())
    return result


def run_collection(repo_root: Path | str) -> dict[str, Any]:
    root = Path(repo_root).resolve(); verified = _verify_inputs(root); protocol = verified["protocol"]
    output = root/"outputs/f4_a1a_raw_success_collection"; work = output.with_name(".f4_a1a_raw_success_collection.work")
    if output.exists() or work.exists(): raise F4A1AError("formal output/work path is not fresh")
    work.mkdir(parents=True)
    se3 = _json(root/"protocols/F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL.json")["se3_convention"]
    service_config = _json(root/"configs/external_policy_identity.json")
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(service_config))
    health_before = dict(client.health()); identity = client.identity(); identity_sha=sha256_json(identity.to_dict())
    if identity_sha != EXPECTED_SERVICE_SHA or identity.policy_protocol_version != "c3g_frozen_policy_v3":
        raise F4A1AError(f"{DRIFT}: live service authority")
    execution_protocol = {"schema_version":SCHEMA,"status":"F4_A1A_EXECUTION_LOCKED",
        "authorization":"F4-A1a Raw Success Trajectory Collection", "automatic_retry":False,
        "collector_commit":verified["head"], "r0_final_commit":FINAL_COMMIT,
        "protocol_sha256":sha256_file(root/"protocols/F4_A1A_RAW_SUCCESS_COLLECTION_PROTOCOL.json"),
        "service_config_sha256":sha256_file(root/"configs/external_policy_identity.json"),
        "service_identity_sha256":identity_sha,"execution_order":protocol["workload"]["execution_order"],
        "forbidden_boundaries":{"candidate_branches":0,"f4_a2_branches":0,"critic_training_runs":0}}
    _write_json(work/"F4_A1A_EXECUTION_PROTOCOL.json",execution_protocol)
    summaries=[]; steps=[]; decisions=[]
    log=[f"T0 PASS checks={len(verified['checks'])}",f"service_pid={health_before.get('pid')}"]
    for row,repeat in protocol["workload"]["execution_order"]:
        summary, sr, dr = _run_rollout(root,work,protocol,client,identity,identity_sha,row,repeat,verified["head"],se3)
        summaries.append(summary); steps.extend([{**r,"source_row":row,"repeat_index":repeat} for r in sr]); decisions.extend(dr)
        log.append(f"row={row} repeat={repeat} success={summary['terminal_success']} steps={summary['environment_steps']} decisions={summary['decision_count']}")
    health_after=dict(client.health()); final_identity=client.identity().to_dict()
    comparison=_repeat_comparison(summaries,protocol["repeat_exact_fields"])
    _write_json(work/"F4_A1A_REPEAT_COMPARISON.json",comparison)
    _atomic_text(work/"F4_A1A_STEP_OBJECT_ROWS.jsonl","".join(json.dumps(r,sort_keys=True)+"\n" for r in steps))
    _atomic_text(work/"F4_A1A_DECISION_SNAPSHOT_ROWS.jsonl","".join(json.dumps(r,sort_keys=True)+"\n" for r in decisions))
    event_inventory={"schema_version":SCHEMA,"step_rows":len(steps),"raw_grasp_true":sum(r["raw_grasp_evidence"] for r in steps),
        "raw_lift_true":sum(r["raw_lift_evidence"] for r in steps),"raw_drop_signal_true":sum(any(r["drop_slip_raw_signals"].values()) for r in steps),
        "terminal_success_rows":sum(r["terminal_signals"]["success"] for r in steps),"stage_labels_emitted":0,
        "threshold_values_computed":0,"evidence_label":"DEVELOPMENT_TEACHER_RAW_EVIDENCE"}
    _write_json(work/"F4_A1A_RAW_EVENT_INVENTORY.json",event_inventory)
    success_count=sum(r["terminal_success"] for r in summaries)
    complete = all(r["object_step_count"]==r["environment_steps"] and r["valid_se3_rows"]==r["environment_steps"] and r["snapshot_inventory_count"]==r["decision_count"] for r in summaries)
    if not comparison["all_exact"]: status=NONDETERMINISM
    elif not complete: status=INCOMPLETE
    elif len(summaries)==6 and success_count==6 and final_identity==identity.to_dict(): status=PASS
    else: status=PIPELINE_BLOCKED
    report={"schema_version":SCHEMA,"status":status,"next_status":"F4_A1B_THRESHOLD_CALIBRATION_AUTHORIZED_NOT_RUN" if status==PASS else None,
        "registered_source_rows":2,"repeats_per_row":3,"completed_rollouts":len(summaries),"terminal_successes":success_count,
        "row_0_repeat_exact":comparison["rows"]["row_0"]["all_exact"],"row_4_repeat_exact":comparison["rows"]["row_4"]["all_exact"],
        "object_level_fields_complete":complete,"valid_se3_rows":sum(r["valid_se3_rows"] for r in summaries),"total_se3_rows":len(steps),
        "valid_snapshot_inventories":sum(r["snapshot_inventory_count"] for r in summaries),"expected_snapshot_inventories":len(decisions),
        "infrastructure_failures":sum(r["infrastructure_failures"] for r in summaries),"policy_action_rejections":0,
        "post_terminal_env_steps":sum(r["post_terminal_env_steps"] for r in summaries),"provider_requests_after_terminal":0,
        "service_identity_drift":final_identity!=identity.to_dict(),"service_health_before":health_before,"service_health_after":health_after,
        "service_started_stopped_or_restarted_by_collector":False,"privileged_provider_intersection":[],
        "candidate_branches":0,"f4_a2_branches":0,"critic_training_runs":0,"critic_trained":False,
        "skill_segmentation_runs":0,"threshold_calibration_runs":0,"retargeting_runs":0,"formal_rollouts":summaries}
    _write_json(work/"F4_A1A_REPORT.json",report)
    _atomic_text(work/"F4_A1A_REPORT.md",f"# F4-A1a Raw Success Collection\n\nStatus: `{status}`\n\nCompleted {len(summaries)}/6; successes {success_count}/6. Row 0 exact={report['row_0_repeat_exact']}; row 4 exact={report['row_4_repeat_exact']}.\n")
    log.append(f"status={status}"); _atomic_text(work/"F4_A1A_EXECUTION.log","\n".join(log)+"\n")
    work.replace(output)
    return report
