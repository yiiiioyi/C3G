"""Privileged offline observability for F2-R2 task5 failure diagnosis."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import numpy as np

from c3g.sim.base import SimulationStepResult
from c3g.sim.libero import parse_libero_step_result, resolve_terminal_reason
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file, sha256_json


SCHEMA_VERSION = "c3g_f2_r2_object_observability_v1"
STAGES = (
    "S0_APPROACH_BLACK_BOWL",
    "S1_CONTACT_BLACK_BOWL",
    "S2_GRASP_BLACK_BOWL",
    "S3_LIFT_FROM_RAMEKIN",
    "S4_TRANSPORT_TO_PLATE",
    "S5_PLACE_ON_PLATE",
    "S6_RELEASE",
    "S7_SUCCESS",
)
FAILURE_TYPES = (
    "NO_CONTACT",
    "FAILED_GRASP",
    "FAILED_LIFT",
    "TRANSPORT_DEVIATION",
    "DROP_OR_SLIP",
    "PLACE_FAILURE",
    "RELEASE_FAILURE",
    "TIME_LIMIT_AFTER_PROGRESS",
    "UNRECOVERABLE_GEOMETRY",
    "UNCLASSIFIED_INSUFFICIENT_EVIDENCE",
)


class F2R2ObservabilityError(RuntimeError):
    pass


def _finite_vector(value: Any, size: int, field: str) -> np.ndarray:
    array = np.asarray(value, dtype=np.float64).reshape(-1)
    if array.shape != (size,) or not np.isfinite(array).all():
        raise F2R2ObservabilityError(f"{field} must be finite shape ({size},)")
    return array


def _pose(position: Any, quaternion: Any, *, quaternion_order: str) -> dict[str, Any]:
    return {
        "position_xyz_m": _finite_vector(position, 3, "pose position").tolist(),
        "quaternion": _finite_vector(quaternion, 4, "pose quaternion").tolist(),
        "quaternion_order": quaternion_order,
    }


def _distance(first: np.ndarray, second: np.ndarray) -> float:
    value = float(np.linalg.norm(first - second))
    if not np.isfinite(value):
        raise F2R2ObservabilityError("distance is not finite")
    return value


def _geom_positions(sim: Any, geom_names: Sequence[str], field: str) -> np.ndarray:
    if not geom_names:
        raise F2R2ObservabilityError(f"{field} geom group is empty")
    positions = []
    for name in geom_names:
        try:
            geom_id = int(sim.model.geom_name2id(str(name)))
        except Exception as exc:
            raise F2R2ObservabilityError(f"{field} geom missing: {name}") from exc
        positions.append(_finite_vector(sim.data.geom_xpos[geom_id], 3, field))
    return np.stack(positions)


def _minimum_group_distance(first: np.ndarray, second: np.ndarray) -> float:
    deltas = first[:, None, :] - second[None, :, :]
    return float(np.min(np.linalg.norm(deltas, axis=2)))


def _recursive_keys(value: Any) -> set[str]:
    keys: set[str] = set()
    if isinstance(value, Mapping):
        for key, nested in value.items():
            keys.add(str(key))
            keys.update(_recursive_keys(nested))
    elif isinstance(value, (list, tuple)):
        for nested in value:
            keys.update(_recursive_keys(nested))
    return keys


def assert_no_privileged_leakage(
    payload: Mapping[str, Any], *, schema: Mapping[str, Any]
) -> None:
    forbidden = set(schema["privileged_fields_forbidden_from_policy_or_critic"])
    leaked = sorted(_recursive_keys(payload) & forbidden)
    if leaked:
        raise F2R2ObservabilityError(f"privileged fields leaked: {leaked}")


def validate_schema_separation(schema: Mapping[str, Any]) -> None:
    if schema.get("schema_version") != SCHEMA_VERSION:
        raise F2R2ObservabilityError("observability schema version drift")
    forbidden = set(schema["privileged_fields_forbidden_from_policy_or_critic"])
    provider = set(schema["policy_provider_request_fields"])
    critic = set(schema["future_critic_feature_fields"])
    if forbidden & provider or forbidden & critic:
        raise F2R2ObservabilityError("privileged schema overlaps provider or Critic fields")


def build_provider_request_context(
    *, suite: str, task_id: int, init_row: int, repeat_index: int,
    decision_index: int, environment_step: int, schema: Mapping[str, Any]
) -> dict[str, Any]:
    context = {
        "suite": str(suite),
        "task_id": int(task_id),
        "init_row": int(init_row),
        "repeat_index": int(repeat_index),
        "decision_index": int(decision_index),
        "environment_step": int(environment_step),
    }
    assert_no_privileged_leakage(context, schema=schema)
    return context


class ObjectEvidenceTracker:
    """Stateful, fail-closed extraction of task5 privileged label evidence."""

    def __init__(
        self,
        *,
        objects: Mapping[str, str],
        thresholds: Mapping[str, Any],
    ) -> None:
        self.objects = dict(objects)
        self.thresholds = dict(thresholds)
        self.initial_bowl_position: np.ndarray | None = None
        self.previous_bowl_position: np.ndarray | None = None
        self.peak_bowl_height: float | None = None
        self.stable_counter = 0
        self.maximum_stage_index = 0
        self.had_contact = False
        self.had_grasp = False
        self.had_lift = False
        self.had_place = False
        self.previous_contact = False
        self.previous_grasp = False
        self.drop_seen = False
        self.irrecoverable_seen = False

    def _objects(self, adapter: Any) -> tuple[Any, Any, dict[str, Any]]:
        outer = adapter.env
        inner = outer.env
        names = {
            "black_bowl": self.objects["black_bowl"],
            "plate": self.objects["plate"],
            "ramekin": self.objects["ramekin"],
        }
        missing = [
            name
            for name in names.values()
            if name not in getattr(inner, "objects_dict", {})
            or name not in getattr(inner, "obj_body_id", {})
        ]
        if missing:
            raise F2R2ObservabilityError(f"required task object missing: {missing}")
        models = {label: inner.get_object(name) for label, name in names.items()}
        if any(model is None for model in models.values()):
            raise F2R2ObservabilityError("required task object model missing")
        return outer, inner, models

    def capture(
        self,
        adapter: Any,
        *,
        observation: Mapping[str, Any],
        environment_timestep: int,
        environment_horizon: int,
        terminal_reason: str | None,
        last_gripper_command: float | None,
        advance_history: bool,
    ) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
        outer, inner, models = self._objects(adapter)
        sim = outer.sim
        body_ids = inner.obj_body_id
        bowl_pos = _finite_vector(
            sim.data.body_xpos[body_ids[self.objects["black_bowl"]]], 3, "black bowl position"
        )
        bowl_quat = _finite_vector(
            sim.data.body_xquat[body_ids[self.objects["black_bowl"]]], 4, "black bowl quaternion"
        )
        plate_pos = _finite_vector(
            sim.data.body_xpos[body_ids[self.objects["plate"]]], 3, "plate position"
        )
        plate_quat = _finite_vector(
            sim.data.body_xquat[body_ids[self.objects["plate"]]], 4, "plate quaternion"
        )
        ramekin_pos = _finite_vector(
            sim.data.body_xpos[body_ids[self.objects["ramekin"]]], 3, "ramekin position"
        )
        ramekin_quat = _finite_vector(
            sim.data.body_xquat[body_ids[self.objects["ramekin"]]], 4, "ramekin quaternion"
        )
        eef_pos = _finite_vector(observation["robot0_eef_pos"], 3, "eef position")
        eef_quat = _finite_vector(observation["robot0_eef_quat"], 4, "eef quaternion")
        gripper_qpos = _finite_vector(
            observation["robot0_gripper_qpos"], 2, "gripper qpos"
        )
        if self.initial_bowl_position is None:
            self.initial_bowl_position = bowl_pos.copy()
        initial = self.initial_bowl_position

        robot = outer.robots[0]
        gripper = robot.gripper
        important = gripper.important_geoms
        left_geoms = tuple(str(value) for value in important.get("left_finger", ()))
        right_geoms = tuple(str(value) for value in important.get("right_finger", ()))
        bowl_geoms = tuple(str(value) for value in models["black_bowl"].contact_geoms)
        plate_geoms = tuple(str(value) for value in models["plate"].contact_geoms)
        ramekin_geoms = tuple(str(value) for value in models["ramekin"].contact_geoms)
        left_positions = _geom_positions(sim, left_geoms, "left finger")
        right_positions = _geom_positions(sim, right_geoms, "right finger")
        bowl_positions = _geom_positions(sim, bowl_geoms, "black bowl")

        geom_labels: dict[str, str] = {}
        for label, names in (
            ("black_bowl", bowl_geoms),
            ("plate", plate_geoms),
            ("ramekin", ramekin_geoms),
            ("left_finger", left_geoms),
            ("right_finger", right_geoms),
        ):
            for name in names:
                geom_labels[name] = label
        contact_pairs: list[dict[str, str]] = []
        for contact in sim.data.contact[: int(sim.data.ncon)]:
            first_geom = str(sim.model.geom_id2name(int(contact.geom1)) or "")
            second_geom = str(sim.model.geom_id2name(int(contact.geom2)) or "")
            first_label = geom_labels.get(first_geom, f"other:{first_geom}")
            second_label = geom_labels.get(second_geom, f"other:{second_geom}")
            if first_geom in geom_labels or second_geom in geom_labels:
                contact_pairs.append(
                    {
                        "geom_a": first_geom,
                        "geom_b": second_geom,
                        "object_a": first_label,
                        "object_b": second_label,
                    }
                )
        contact_pairs.sort(key=lambda row: (row["geom_a"], row["geom_b"]))

        def pair_present(first: str, second: str) -> bool:
            return any(
                {row["object_a"], row["object_b"]} == {first, second}
                for row in contact_pairs
            )

        left_contact = pair_present("black_bowl", "left_finger")
        right_contact = pair_present("black_bowl", "right_finger")
        bowl_contact = left_contact or right_contact
        grasp = left_contact and right_contact
        plate_contact = pair_present("black_bowl", "plate")
        bowl_to_plate = _distance(bowl_pos, plate_pos)
        bowl_to_plate_xy = _distance(bowl_pos[:2], plate_pos[:2])
        bowl_height_plate = float(bowl_pos[2] - plate_pos[2])
        bowl_height_ramekin = float(bowl_pos[2] - ramekin_pos[2])
        displacement = _distance(bowl_pos, initial)
        vertical_displacement = float(bowl_pos[2] - initial[2])
        movement = (
            None
            if self.previous_bowl_position is None
            else _distance(bowl_pos, self.previous_bowl_position)
        )
        on_plate_geometry = bool(
            bowl_to_plate_xy <= float(self.thresholds["place_xy_distance_m"])
            and float(self.thresholds["place_min_height_above_plate_m"])
            <= bowl_height_plate
            <= float(self.thresholds["place_max_height_above_plate_m"])
        )
        stable_now = bool(
            plate_contact
            and on_plate_geometry
            and not grasp
            and movement is not None
            and movement <= float(self.thresholds["stable_max_bowl_motion_m"])
        )
        stable_counter = self.stable_counter
        if advance_history:
            stable_counter = self.stable_counter + 1 if stable_now else 0
        stable = stable_counter >= int(self.thresholds["stable_consecutive_sim_steps"])

        peak = float(bowl_pos[2]) if self.peak_bowl_height is None else self.peak_bowl_height
        drop = bool(
            (self.had_grasp or self.had_lift)
            and not grasp
            and peak - float(bowl_pos[2])
            >= float(self.thresholds["drop_descent_from_peak_m"])
            and not on_plate_geometry
        )
        irrecoverable = bool(
            float(bowl_pos[2])
            < min(float(plate_pos[2]), float(ramekin_pos[2]))
            - float(self.thresholds["unrecoverable_below_support_m"])
        )
        collision_pairs = [
            row
            for row in contact_pairs
            if "black_bowl" in {row["object_a"], row["object_b"]}
            and (
                ({row["object_a"], row["object_b"]}
                 - {"black_bowl", "left_finger", "right_finger", "plate", "ramekin"})
                or irrecoverable
            )
        ]

        lift = bool(
            vertical_displacement
            >= float(self.thresholds["lift_delta_from_initial_m"])
        )
        transport = bool(
            (self.had_lift or lift)
            and bowl_to_plate <= float(
                self.thresholds["transport_bowl_to_plate_distance_m"]
            )
        )
        place = bool(plate_contact and on_plate_geometry)
        release = bool((self.had_place or place) and stable and not grasp)
        success = bool(adapter.get_terminal_success())
        conditions = (True, bowl_contact, grasp, lift, transport, place, release, success)
        highest = max(index for index, condition in enumerate(conditions) if condition)

        transitions: list[dict[str, Any]] = []
        object_events: list[dict[str, Any]] = []
        if advance_history:
            if highest > self.maximum_stage_index:
                for stage_index in range(self.maximum_stage_index + 1, highest + 1):
                    transitions.append(
                        {
                            "environment_timestep": int(environment_timestep),
                            "from_stage": STAGES[stage_index - 1],
                            "to_stage": STAGES[stage_index],
                            "evidence": "object_numeric_and_attributed_event",
                        }
                    )
                self.maximum_stage_index = highest
            if bowl_contact and not self.previous_contact:
                object_events.append(
                    {"environment_timestep": int(environment_timestep), "event": "FIRST_BOWL_CONTACT"}
                )
            if grasp and not self.previous_grasp:
                object_events.append(
                    {"environment_timestep": int(environment_timestep), "event": "GRASP_ACQUIRED"}
                )
            if self.previous_grasp and not grasp:
                object_events.append(
                    {"environment_timestep": int(environment_timestep), "event": "GRASP_LOST"}
                )
            if drop and not self.drop_seen:
                object_events.append(
                    {"environment_timestep": int(environment_timestep), "event": "DROP_OR_SLIP"}
                )
            if irrecoverable and not self.irrecoverable_seen:
                object_events.append(
                    {"environment_timestep": int(environment_timestep), "event": "UNRECOVERABLE_GEOMETRY"}
                )
            if collision_pairs:
                object_events.append(
                    {
                        "environment_timestep": int(environment_timestep),
                        "event": "OBJECT_ATTRIBUTED_COLLISION",
                        "pairs": collision_pairs,
                    }
                )
            self.had_contact = self.had_contact or bowl_contact
            self.had_grasp = self.had_grasp or grasp
            self.had_lift = self.had_lift or lift
            self.had_place = self.had_place or place
            self.previous_contact = bowl_contact
            self.previous_grasp = grasp
            self.drop_seen = self.drop_seen or drop
            self.irrecoverable_seen = self.irrecoverable_seen or irrecoverable
            self.peak_bowl_height = max(peak, float(bowl_pos[2]))
            self.previous_bowl_position = bowl_pos.copy()
            self.stable_counter = stable_counter

        evidence = {
            "schema_version": SCHEMA_VERSION,
            "eef_pose": _pose(eef_pos, eef_quat, quaternion_order="xyzw"),
            "black_bowl_pose": _pose(bowl_pos, bowl_quat, quaternion_order="wxyz"),
            "plate_pose": _pose(plate_pos, plate_quat, quaternion_order="wxyz"),
            "ramekin_pose": _pose(ramekin_pos, ramekin_quat, quaternion_order="wxyz"),
            "eef_to_black_bowl_distance": _distance(eef_pos, bowl_pos),
            "bowl_to_plate_distance": bowl_to_plate,
            "bowl_to_plate_xy_distance": bowl_to_plate_xy,
            "bowl_height_relative_to_ramekin": bowl_height_ramekin,
            "bowl_height_above_plate": bowl_height_plate,
            "bowl_displacement_from_initial_pose": displacement,
            "bowl_vertical_displacement_from_initial": vertical_displacement,
            "left_finger_to_bowl_distance": _minimum_group_distance(
                left_positions, bowl_positions
            ),
            "right_finger_to_bowl_distance": _minimum_group_distance(
                right_positions, bowl_positions
            ),
            "gripper_opening_or_command": {
                "qpos": gripper_qpos.tolist(),
                "last_environment_command": (
                    None if last_gripper_command is None else float(last_gripper_command)
                ),
            },
            "gripper_to_bowl_contact": bowl_contact,
            "left_finger_to_bowl_contact": left_contact,
            "right_finger_to_bowl_contact": right_contact,
            "bowl_grasp_state": grasp,
            "bowl_contact_plate": plate_contact,
            "bowl_on_plate_geometry": on_plate_geometry,
            "bowl_motion_since_previous_step_m": movement,
            "bowl_stable_on_plate_evidence": stable,
            "stable_consecutive_sim_steps": stable_counter,
            "drop_slip_event": drop,
            "irrecoverable_geometry": irrecoverable,
            "object_attributed_contact_pairs": contact_pairs,
            "object_attributed_collision_pairs": collision_pairs,
            "task_success": success,
            "environment_timestep": int(environment_timestep),
            "remaining_horizon": int(environment_horizon) - int(environment_timestep),
            "terminal_reason": terminal_reason,
            "maximum_reached_stage": STAGES[max(self.maximum_stage_index, highest)],
        }
        return evidence, object_events, transitions

    def state_summary(self) -> dict[str, Any]:
        return {
            "maximum_reached_stage": STAGES[self.maximum_stage_index],
            "had_contact": self.had_contact,
            "had_grasp": self.had_grasp,
            "had_lift": self.had_lift,
            "had_place": self.had_place,
            "drop_seen": self.drop_seen,
            "irrecoverable_seen": self.irrecoverable_seen,
        }


def classify_primary_failure(tracker_summary: Mapping[str, Any]) -> str:
    if bool(tracker_summary.get("irrecoverable_seen")):
        return "UNRECOVERABLE_GEOMETRY"
    if bool(tracker_summary.get("drop_seen")):
        return "DROP_OR_SLIP"
    stage = str(tracker_summary["maximum_reached_stage"])
    mapping = {
        STAGES[0]: "NO_CONTACT",
        STAGES[1]: "FAILED_GRASP",
        STAGES[2]: "FAILED_LIFT",
        STAGES[3]: "TRANSPORT_DEVIATION",
        STAGES[4]: "TRANSPORT_DEVIATION",
        STAGES[5]: "PLACE_FAILURE",
        STAGES[6]: "RELEASE_FAILURE",
        STAGES[7]: "TIME_LIMIT_AFTER_PROGRESS",
    }
    result = mapping.get(stage, "UNCLASSIFIED_INSUFFICIENT_EVIDENCE")
    if result not in FAILURE_TYPES:
        raise F2R2ObservabilityError("failure classification outside frozen taxonomy")
    return result


def parent_is_eligible(evidence: Mapping[str, Any], *, minimum_remaining: int) -> bool:
    return bool(
        not evidence["task_success"]
        and not evidence["irrecoverable_geometry"]
        and int(evidence["remaining_horizon"]) >= int(minimum_remaining)
    )


def execute_instrumented_prefix(
    adapter: Any,
    action: ActionChunk,
    *,
    execution_prefix: int,
    step_observer: Any,
) -> SimulationStepResult:
    """Execute the unchanged LIBERO action contract with a post-step label hook."""

    if action.action_space != "eef_delta" or action.action_dim != 7:
        raise ValueError("instrumented LIBERO replay requires 7D eef_delta actions")
    prefix = int(execution_prefix)
    if not 0 < prefix <= action.horizon:
        raise ValueError("execution_prefix outside action horizon")
    steps = 0
    episode_done = False
    returned_done = False
    returned_terminated = False
    returned_truncated = False
    time_limit = False
    terminal_reason: str | None = None
    info_keys: tuple[str, ...] = ()
    success = bool(adapter.get_terminal_success())
    for action_step, row in enumerate(np.asarray(action.values[:prefix], dtype=np.float32)):
        runtime_before = adapter._runtime_termination_state()
        if adapter._episode_done or runtime_before["internal_done"]:
            raise F2R2ObservabilityError("instrumentation blocked post-terminal env.step")
        parsed = parse_libero_step_result(adapter.env.step(row))
        adapter._last_observation = parsed["observation"]
        steps += 1
        runtime_after = adapter._runtime_termination_state()
        info = parsed["info"]
        success = bool(adapter.env.check_success() or info.get("is_success", False))
        returned_done = bool(parsed["returned_done"])
        returned_terminated = bool(parsed["returned_terminated"])
        returned_truncated = bool(parsed["returned_truncated"])
        time_limit = bool(
            parsed["time_limit_truncated"]
            or runtime_after["environment_step"] >= runtime_after["environment_horizon"]
        )
        terminal_reason = resolve_terminal_reason(
            task_success=success,
            time_limit=time_limit,
            returned_terminated=returned_terminated,
            returned_truncated=returned_truncated,
            other_terminal=bool(runtime_after["internal_done"]),
        )
        episode_done = bool(
            success
            or returned_terminated
            or returned_truncated
            or runtime_after["internal_done"]
            or runtime_after["environment_step"] >= runtime_after["environment_horizon"]
        )
        info_keys = tuple(sorted(str(key) for key in info.keys()))
        step_observer(
            observation=parsed["observation"],
            environment_action=np.asarray(row, dtype=np.float64),
            action_step=int(action_step),
            runtime=dict(runtime_after),
            terminal_reason=terminal_reason if episode_done else None,
        )
        if episode_done:
            adapter._episode_done = True
            adapter._last_terminal_reason = terminal_reason
            break
    adapter._last_failure_signals = dict(adapter.get_failure_signals())
    runtime_final = adapter._runtime_termination_state()
    return SimulationStepResult(
        steps_executed=steps,
        progress=adapter.get_task_progress(),
        terminal_success=success,
        terminated=episode_done,
        failure_signals=adapter._last_failure_signals,
        final_state_hash=adapter.state_closure_hash(),
        truncated=returned_truncated or time_limit,
        terminal_reason=terminal_reason,
        environment_step=runtime_final["environment_step"],
        environment_horizon=runtime_final["environment_horizon"],
        returned_done=returned_done,
        returned_terminated=returned_terminated,
        returned_truncated=returned_truncated,
        time_limit_reached=time_limit,
        info_keys=info_keys,
        final_observation_hash=adapter.observation_hash(),
        post_terminal_step_attempts=int(adapter._post_terminal_step_attempts),
    )


def _write_bytes(path: Path, value: bytes) -> None:
    with path.open("wb") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())


def _write_json(path: Path, value: Any) -> None:
    _write_bytes(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


def write_episode_bundle(
    root: Path,
    *,
    bundle_id: str,
    summary: Mapping[str, Any],
    decision_rows: Sequence[Mapping[str, Any]],
    object_events: Sequence[Mapping[str, Any]],
    stage_transitions: Sequence[Mapping[str, Any]],
    action_arrays: Mapping[str, np.ndarray],
    parent_snapshot_payload: Mapping[str, np.ndarray],
    parent_observation_bytes: bytes,
    parent_base_actions: Mapping[str, np.ndarray],
) -> Path:
    episodes = Path(root) / "episodes"
    episodes.mkdir(parents=True, exist_ok=True)
    final = episodes / bundle_id
    temporary = episodes / f".{bundle_id}.tmp"
    if final.exists() or temporary.exists():
        raise F2R2ObservabilityError(f"episode bundle path is not fresh: {bundle_id}")
    temporary.mkdir()
    try:
        _write_json(temporary / "episode_summary.json", dict(summary))
        _write_bytes(
            temporary / "decision_boundary_rows.jsonl",
            b"".join(
                (json.dumps(dict(row), sort_keys=True) + "\n").encode()
                for row in decision_rows
            ),
        )
        _write_bytes(
            temporary / "object_event_rows.jsonl",
            b"".join(
                (json.dumps(dict(row), sort_keys=True) + "\n").encode()
                for row in object_events
            ),
        )
        _write_bytes(
            temporary / "stage_transition_rows.jsonl",
            b"".join(
                (json.dumps(dict(row), sort_keys=True) + "\n").encode()
                for row in stage_transitions
            ),
        )
        np.savez_compressed(temporary / "action_sequence.npz", **action_arrays)
        np.savez_compressed(
            temporary / "candidate_parent_snapshot.npz", **parent_snapshot_payload
        )
        _write_bytes(
            temporary / "candidate_parent_observation.bin", parent_observation_bytes
        )
        np.savez_compressed(
            temporary / "candidate_parent_base_actions.npz", **parent_base_actions
        )
        files = {
            path.name: sha256_file(path)
            for path in sorted(temporary.iterdir())
            if path.is_file()
        }
        manifest = {
            "schema_version": "c3g_f2_r2_instrumented_episode_bundle_v1",
            "bundle_id": bundle_id,
            "files_sha256": files,
            "bundle_complete": True,
        }
        manifest["manifest_sha256"] = sha256_json(manifest)
        _write_json(temporary / "EPISODE_MANIFEST.json", manifest)
        temporary.replace(final)
        return final
    except Exception:
        if temporary.exists():
            shutil.rmtree(temporary)
        raise


def validate_episode_bundle(path: Path) -> dict[str, Any]:
    manifest_path = Path(path) / "EPISODE_MANIFEST.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    canonical = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    if sha256_json(canonical) != manifest.get("manifest_sha256"):
        raise F2R2ObservabilityError("episode manifest canonical hash mismatch")
    for name, expected in manifest["files_sha256"].items():
        if sha256_file(Path(path) / name) != expected:
            raise F2R2ObservabilityError(f"episode bundle hash mismatch: {name}")
    return manifest
