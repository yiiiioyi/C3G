"""Complete, hashable LIBERO replay state closure owned by C3G.

This module reimplements the audited v2.9 closure design without importing or
mutating the sibling repository.  It deliberately refuses partial snapshots.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Mapping

import numpy as np


LIBERO_SNAPSHOT_SCHEMA = "c3g_libero_replay_snapshot_v1"
REQUIRED_SECTIONS = (
    "sim",
    "model",
    "controller",
    "robot",
    "wrapper",
    "observable",
    "task",
    "rng",
    "renderer",
)
SIM_DATA_FIELDS = (
    "ctrl",
    "act",
    "qacc_warmstart",
    "qfrc_applied",
    "xfrc_applied",
    "mocap_pos",
    "mocap_quat",
)
ROBOT_DELTA_BUFFERS = (
    "recent_actions",
    "recent_qpos",
    "recent_torques",
    "recent_ee_forcetorques",
    "recent_ee_pose",
    "recent_ee_vel",
    "recent_ee_acc",
)
ROBOT_RING_BUFFERS = ("recent_ee_vel_buffer",)
OBSERVABLE_FIELDS = (
    "_time_since_last_sample",
    "_current_delay",
    "_current_observed_value",
    "_sampled",
)


class LiberoStateError(RuntimeError):
    pass


def _copy_numeric(value: Any, field: str) -> np.ndarray:
    array = np.asarray(value)
    if array.dtype.kind not in "biufc":
        raise LiberoStateError(f"state closure field {field!r} is not numeric")
    if not np.isfinite(array).all():
        raise LiberoStateError(f"state closure field {field!r} is non-finite")
    return array.copy()


def _encoded_json(value: Any) -> np.ndarray:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return np.frombuffer(raw, dtype=np.uint8).copy()


def _decoded_json(value: np.ndarray) -> Any:
    return json.loads(np.asarray(value, dtype=np.uint8).tobytes().decode("utf-8"))


def _assign_numeric(obj: Any, attribute: str, value: np.ndarray) -> None:
    if not hasattr(obj, attribute):
        raise LiberoStateError(f"restore target is missing attribute {attribute!r}")
    current = getattr(obj, attribute)
    restored = np.asarray(value)
    if isinstance(current, np.ndarray):
        if current.shape != restored.shape:
            raise LiberoStateError(f"restore shape mismatch for {attribute!r}")
        current[...] = restored
    elif isinstance(current, (bool, int, float, complex, np.number)):
        if restored.size != 1:
            raise LiberoStateError(f"restore scalar mismatch for {attribute!r}")
        scalar = restored.reshape(-1)[0].item()
        if isinstance(current, np.generic):
            scalar = type(current)(scalar)
        elif isinstance(current, bool):
            scalar = bool(scalar)
        elif isinstance(current, int):
            scalar = int(scalar)
        elif isinstance(current, float):
            scalar = float(scalar)
        elif isinstance(current, complex):
            scalar = complex(scalar)
        setattr(obj, attribute, scalar)
    elif restored.ndim == 0:
        setattr(obj, attribute, restored.item())
    else:
        setattr(obj, attribute, restored.copy())


def _assign_exact_array(obj: Any, attribute: str, value: np.ndarray) -> None:
    """Restore an array including its frozen dtype, shape, and bytes."""

    if not hasattr(obj, attribute):
        raise LiberoStateError(f"restore target is missing attribute {attribute!r}")
    current = getattr(obj, attribute)
    restored = np.asarray(value)
    if not isinstance(current, np.ndarray):
        raise LiberoStateError(f"exact array restore target {attribute!r} is not an array")
    if current.shape != restored.shape:
        raise LiberoStateError(f"restore shape mismatch for {attribute!r}")
    setattr(obj, attribute, restored.copy())


def closure_hash(payload: Mapping[str, np.ndarray]) -> str:
    """Hash names, dtypes, shapes and bytes in deterministic key order."""

    validate_closure_payload(payload)
    digest = hashlib.sha256()
    digest.update(LIBERO_SNAPSHOT_SCHEMA.encode("utf-8"))
    for key in sorted(payload):
        array = np.ascontiguousarray(np.asarray(payload[key]))
        digest.update(key.encode("utf-8"))
        digest.update(array.dtype.str.encode("ascii"))
        digest.update(json.dumps(array.shape).encode("ascii"))
        digest.update(array.tobytes())
    return digest.hexdigest()


def validate_closure_payload(payload: Mapping[str, np.ndarray]) -> dict[str, int]:
    if not payload:
        raise LiberoStateError("state closure payload is empty")
    counts = {
        section: sum(key.startswith(f"{section}/") for key in payload)
        for section in REQUIRED_SECTIONS
    }
    missing = [section for section, count in counts.items() if count == 0]
    if missing:
        raise LiberoStateError(f"state closure sections missing: {missing}")
    for key, value in payload.items():
        array = np.asarray(value)
        if array.dtype.kind not in "biufc":
            raise LiberoStateError(f"state closure field {key!r} is not numeric")
        if not np.isfinite(array).all():
            raise LiberoStateError(f"state closure field {key!r} is non-finite")
    return counts


def configure_deterministic_renderer(env: Any, *, offsamples: int = 0) -> bool:
    sim = env.sim
    target = int(offsamples)
    if target != 0:
        raise LiberoStateError("C3G real replay requires renderer offsamples=0")
    if int(sim.model.vis.quality.offsamples) == target:
        return False
    sim.model.vis.quality.offsamples = target
    context = getattr(sim, "_render_context_offscreen", None)
    if context is None:
        raise LiberoStateError("offscreen render context is missing")
    context.con.free()
    del context.con
    context._set_mujoco_context_and_buffers()
    return True


def _rng_state(env: Any) -> tuple[str, Any] | None:
    rng = getattr(env.env, "np_random", None)
    if rng is None:
        return None
    if hasattr(rng, "bit_generator"):
        return "generator", rng.bit_generator.state
    if hasattr(rng, "get_state"):
        state = rng.get_state()
        return "random_state", [state[0], state[1].tolist(), state[2], state[3], state[4]]
    raise LiberoStateError("unsupported environment RNG type")


def _restore_rng_state(env: Any, kind: str, value: Any) -> None:
    rng = getattr(env.env, "np_random", None)
    if rng is None:
        raise LiberoStateError("environment RNG disappeared during restore")
    if kind == "generator" and hasattr(rng, "bit_generator"):
        rng.bit_generator.state = value
        return
    if kind == "random_state" and hasattr(rng, "set_state"):
        rng.set_state((value[0], np.asarray(value[1], dtype=np.uint32), *value[2:]))
        return
    raise LiberoStateError("environment RNG type changed during restore")


def capture_libero_state(env: Any, *, environment_seed: int) -> dict[str, np.ndarray]:
    """Capture all mutable fields required by the C3G real replay protocol."""

    renderer_changed = configure_deterministic_renderer(env, offsamples=0)
    if renderer_changed:
        env._update_observables(force=True)
    sim = env.sim
    inner = env.env
    payload: dict[str, np.ndarray] = {
        "sim/flattened_state": _copy_numeric(env.get_sim_state(), "sim/flattened_state"),
        "model/body_pos": _copy_numeric(sim.model.body_pos, "model/body_pos"),
        "model/body_quat": _copy_numeric(sim.model.body_quat, "model/body_quat"),
        "wrapper/done": np.asarray(int(bool(getattr(inner, "done", False))), dtype=np.int64),
        "wrapper/timestep": np.asarray(int(getattr(inner, "timestep", 0)), dtype=np.int64),
        "wrapper/cur_time": np.asarray(float(getattr(inner, "cur_time", 0.0))),
        "task/success": np.asarray(int(bool(env.check_success())), dtype=np.int64),
        "task/goal_identity": _encoded_json(getattr(inner, "parsed_problem", {}).get("goal_state", [])),
        "rng/environment_seed": np.asarray(int(environment_seed), dtype=np.int64),
        "renderer/offsamples": np.asarray(0, dtype=np.int64),
    }
    for field in SIM_DATA_FIELDS:
        value = getattr(sim.data, field, None)
        if value is not None:
            payload[f"sim/data/{field}"] = _copy_numeric(value, f"sim/data/{field}")

    for robot_index, robot in enumerate(env.robots):
        controller = robot.controller
        for name, value in sorted(controller.__dict__.items()):
            if isinstance(value, np.ndarray) or isinstance(value, (bool, int, float, np.number)):
                payload[f"controller/{robot_index}/{name}"] = _copy_numeric(
                    value, f"controller/{robot_index}/{name}"
                )
        payload[f"robot/{robot_index}/torques"] = _copy_numeric(
            robot.torques, f"robot/{robot_index}/torques"
        )
        gripper = getattr(robot, "gripper", None)
        if gripper is not None and hasattr(gripper, "current_action"):
            payload[f"robot/{robot_index}/gripper_current_action"] = _copy_numeric(
                gripper.current_action, f"robot/{robot_index}/gripper_current_action"
            )
        for name in ROBOT_DELTA_BUFFERS:
            buffer = getattr(robot, name, None)
            if buffer is None:
                continue
            payload[f"robot/{robot_index}/{name}/last"] = _copy_numeric(
                buffer.last, f"robot/{robot_index}/{name}/last"
            )
            payload[f"robot/{robot_index}/{name}/current"] = _copy_numeric(
                buffer.current, f"robot/{robot_index}/{name}/current"
            )
        for name in ROBOT_RING_BUFFERS:
            buffer = getattr(robot, name, None)
            if buffer is None:
                continue
            for attribute in ("buf", "ptr", "_size"):
                payload[f"robot/{robot_index}/{name}/{attribute}"] = _copy_numeric(
                    getattr(buffer, attribute),
                    f"robot/{robot_index}/{name}/{attribute}",
                )

    for observable_name, observable in sorted(inner._observables.items()):
        for field in OBSERVABLE_FIELDS:
            payload[f"observable/{observable_name}/{field}"] = _copy_numeric(
                getattr(observable, field), f"observable/{observable_name}/{field}"
            )

    tracked = getattr(inner, "tracking_object_states_change", ())
    for index, state_object in enumerate(tracked):
        for name, value in sorted(getattr(state_object, "__dict__", {}).items()):
            if isinstance(value, np.ndarray) or isinstance(value, (bool, int, float, np.number)):
                payload[f"task/tracked_state/{index}/{name}"] = _copy_numeric(
                    value, f"task/tracked_state/{index}/{name}"
                )
    rng_state = _rng_state(env)
    if rng_state is None:
        payload["rng/local_state_absent"] = np.asarray(1, dtype=np.int64)
    else:
        kind, state = rng_state
        payload["rng/local_kind"] = _encoded_json(kind)
        payload["rng/local_state"] = _encoded_json(state)
    validate_closure_payload(payload)
    return payload


def restore_libero_state(
    env: Any, payload: Mapping[str, np.ndarray], *, expected_environment_seed: int
) -> None:
    validate_closure_payload(payload)
    if int(np.asarray(payload["rng/environment_seed"]).reshape(-1)[0]) != int(
        expected_environment_seed
    ):
        raise LiberoStateError("environment seed identity mismatch")
    configure_deterministic_renderer(
        env, offsamples=int(np.asarray(payload["renderer/offsamples"]).reshape(-1)[0])
    )
    sim = env.sim
    inner = env.env
    sim.model.body_pos[:] = payload["model/body_pos"]
    sim.model.body_quat[:] = payload["model/body_quat"]
    env.set_state(np.asarray(payload["sim/flattened_state"], dtype=np.float64))
    for field in SIM_DATA_FIELDS:
        key = f"sim/data/{field}"
        target = getattr(sim.data, field, None)
        if key in payload and target is not None:
            target[:] = payload[key]
    sim.forward()

    for robot_index, robot in enumerate(env.robots):
        controller_prefix = f"controller/{robot_index}/"
        for key, value in payload.items():
            if key.startswith(controller_prefix):
                _assign_numeric(robot.controller, key[len(controller_prefix) :], value)
    inner.done = bool(int(np.asarray(payload["wrapper/done"]).reshape(-1)[0]))
    inner.timestep = int(np.asarray(payload["wrapper/timestep"]).reshape(-1)[0])
    inner.cur_time = float(np.asarray(payload["wrapper/cur_time"]).reshape(-1)[0])
    env.check_success()
    env._post_process()
    env._update_observables(force=True)

    for robot_index, robot in enumerate(env.robots):
        # Post-processing and observable refresh recompute controller caches.
        # Reapply their frozen values only after those refreshes have completed.
        controller_prefix = f"controller/{robot_index}/"
        for key, value in payload.items():
            if key.startswith(controller_prefix):
                _assign_numeric(robot.controller, key[len(controller_prefix) :], value)
        _assign_numeric(robot, "torques", payload[f"robot/{robot_index}/torques"])
        gripper_key = f"robot/{robot_index}/gripper_current_action"
        if gripper_key in payload:
            _assign_numeric(robot.gripper, "current_action", payload[gripper_key])
        for name in ROBOT_DELTA_BUFFERS:
            buffer = getattr(robot, name, None)
            if buffer is None:
                continue
            for attribute in ("last", "current"):
                key = f"robot/{robot_index}/{name}/{attribute}"
                if key in payload:
                    if name == "recent_actions":
                        _assign_exact_array(buffer, attribute, payload[key])
                    else:
                        _assign_numeric(buffer, attribute, payload[key])
        for name in ROBOT_RING_BUFFERS:
            buffer = getattr(robot, name, None)
            if buffer is None:
                continue
            for attribute in ("buf", "ptr", "_size"):
                key = f"robot/{robot_index}/{name}/{attribute}"
                if key in payload:
                    _assign_numeric(buffer, attribute, payload[key])

    for observable_name, observable in inner._observables.items():
        for field in OBSERVABLE_FIELDS:
            key = f"observable/{observable_name}/{field}"
            if key not in payload:
                raise LiberoStateError(f"observable closure field disappeared: {key}")
            _assign_numeric(observable, field, payload[key])

    tracked = getattr(inner, "tracking_object_states_change", ())
    for index, state_object in enumerate(tracked):
        prefix = f"task/tracked_state/{index}/"
        for key, value in payload.items():
            if key.startswith(prefix):
                _assign_numeric(state_object, key[len(prefix) :], value)
    if "rng/local_kind" in payload:
        _restore_rng_state(
            env,
            str(_decoded_json(payload["rng/local_kind"])),
            _decoded_json(payload["rng/local_state"]),
        )

    # Robot, observable, task, and RNG restoration can touch controller-derived
    # caches. Make the frozen controller payload the final restore assignment.
    for robot_index, robot in enumerate(env.robots):
        controller_prefix = f"controller/{robot_index}/"
        for key, value in payload.items():
            if key.startswith(controller_prefix):
                attribute = key[len(controller_prefix) :]
                if isinstance(getattr(robot.controller, attribute, None), np.ndarray):
                    _assign_exact_array(robot.controller, attribute, value)
                else:
                    _assign_numeric(robot.controller, attribute, value)


@dataclass(frozen=True)
class LiberoStateClosure:
    payload: Mapping[str, np.ndarray]
    state_hash: str
    section_counts: Mapping[str, int]

    @classmethod
    def from_payload(cls, payload: Mapping[str, np.ndarray]) -> "LiberoStateClosure":
        """Rebuild a frozen closure from an independently stored payload."""

        counts = validate_closure_payload(payload)
        frozen = {key: np.asarray(value).copy() for key, value in payload.items()}
        for value in frozen.values():
            value.setflags(write=False)
        return cls(frozen, closure_hash(frozen), counts)

    @classmethod
    def capture(cls, env: Any, *, environment_seed: int) -> "LiberoStateClosure":
        payload = capture_libero_state(env, environment_seed=environment_seed)
        return cls.from_payload(payload)
