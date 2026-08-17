#!/usr/bin/env python3
"""Single P1S3P-046 controller last-writer lifecycle probe for R6-R1."""

from __future__ import annotations

import hashlib
import importlib.metadata
import inspect
import json
import platform
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any

import numpy as np

import c3g.sim.libero_state as state_module
from c3g.experiments.c3g_p1_s3_parent import build_s3_adapter, load_snapshot
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
S3 = P1 / "p1_s3_s6_execution_v1"
R4 = P1 / "p1_s3_s6_r4_exact_closure_diagnosis_v1"
R6 = P1 / "p1_s3_s6_r6_minimal_repair_v1"
OUT = P1 / "p1_s3_s6_r6_r1_last_writer_audit_recovery_v5"
RECOVERY_AUTHORIZATION = (
    OUT / "P1_S3_S6_R6_R1_C8_ABSENT_RNG_RECOVERY_AUTHORIZATION.json"
)
INVENTORY = S3 / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
BASE_PROTOCOL = ROOT / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json"
TARGETS = ("ee_ori_mat", "ee_pos", "initial_joint")
PARENT_ID = "P1S3P-046"


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line
    ]


def atomic_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def array_record(value: Any) -> dict[str, Any]:
    array = np.ascontiguousarray(np.asarray(value))
    return {
        "dtype": array.dtype.str,
        "shape": list(array.shape),
        "bytes_sha256": hashlib.sha256(array.tobytes()).hexdigest(),
        "values": array.tolist(),
    }


def checkpoint(env: Any, expected: dict[str, np.ndarray], node: str) -> dict[str, Any]:
    controller = env.robots[0].controller
    sim = env.sim
    fields = {name: array_record(getattr(controller, name)) for name in TARGETS}
    exact = {
        name: (
            np.asarray(getattr(controller, name)).dtype
            == np.asarray(expected[name]).dtype
            and np.asarray(getattr(controller, name)).shape
            == np.asarray(expected[name]).shape
            and np.asarray(getattr(controller, name)).tobytes()
            == np.asarray(expected[name]).tobytes()
        )
        for name in TARGETS
    }
    site_id = sim.model.site_name2id(controller.eef_name)
    references = {}
    for name in (
        "goal_pos",
        "goal_ori",
        "ori_ref",
        "initial_ee_pos",
        "initial_ee_ori_mat",
        "joint_pos",
        "joint_vel",
        "new_update",
    ):
        if hasattr(controller, name):
            value = getattr(controller, name)
            if isinstance(value, (np.ndarray, np.number, bool, int, float)):
                references[name] = array_record(value)
    return {
        "node": node,
        "fields": fields,
        "field_exact": exact,
        "all_target_fields_exact": all(exact.values()),
        "current_joint_positions": array_record(
            sim.data.qpos[np.asarray(controller.qpos_index)]
        ),
        "eef_site_position": array_record(sim.data.site_xpos[site_id]),
        "eef_site_orientation": array_record(
            sim.data.site_xmat[site_id].reshape(3, 3)
        ),
        "controller_reference_and_goal_fields": references,
        "controller_object_identity": id(controller),
        "simulator_timestep": int(getattr(env.env, "timestep", 0)),
    }


def source_assignments(path: Path) -> list[dict[str, Any]]:
    rows = []
    needles = (
        "ee_ori_mat",
        "ee_pos",
        "initial_joint",
        "update_initial_joints",
        "set_goal",
        "sim.forward",
        "_post_process",
        "_update_observables",
        "check_success",
    )
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if any(needle in line for needle in needles):
            rows.append({"source_file": str(path), "line": number, "source": line.strip()})
    return rows


def main() -> int:
    report_path = OUT / "P1_S3_S6_R6_R1_LIFECYCLE_PROBE.json"
    if not OUT.is_dir() or not RECOVERY_AUTHORIZATION.is_file():
        raise SystemExit("R6_R1_RECOVERY_AUTHORIZATION_MISSING")
    existing = {path.name for path in OUT.iterdir()}
    if existing != {RECOVERY_AUTHORIZATION.name}:
        raise SystemExit("R6_R1_RECOVERY_OUTPUT_NOT_FRESH")

    r6_status = R6 / "P1_S3_S6_R6_STATUS.json"
    r6_failure = R6 / "P1_S3_S6_R6_P1S3P046_REVALIDATION_FAILURE_LOCK.json"
    authorities = {
        "r4_field_inventory": R4 / "P1_S3_S6_R4_FIELD_INVENTORY.json",
        "r4_field_rows": R4 / "P1_S3_S6_R4_FIELD_ROWS.jsonl",
        "r4_probe_evidence": R4 / "P1_S3_S6_R4_PROBE_EVIDENCE.json",
        "r4_manifest": R4 / "P1_S3_S6_R4_MANIFEST.json",
        "r5_classification": R4 / "P1_S3_S6_R5_ROOT_CAUSE_CLASSIFICATION.json",
        "r5_independent": R4
        / "P1_S3_S6_R5_ROOT_CAUSE_INDEPENDENT_VALIDATION.json",
        "r6_scope": R6 / "P1_S3_S6_R6_REPAIR_SCOPE_FREEZE.json",
        "r6_attempt1_failure": R6
        / "P1_S3_S6_R6_ATTEMPT1_TARGETED_TEST_FAILURE.json",
        "r6_failure": r6_failure,
        "r6_status": r6_status,
        "s3_inventory": INVENTORY,
        "s3_validation": S3 / "P1_S3_PARENT_INDEPENDENT_VALIDATION.json",
        "s4_runner": ROOT / "scripts/run_c3g_p1_s4_formal_1296.py",
        "s4_order": S3 / "P1_S4_FORMAL_EXECUTION_ORDER.jsonl",
        "restore": ROOT / "c3g/sim/libero_state.py",
        "parent_adapter": ROOT / "c3g/experiments/c3g_p1_s3_parent.py",
        "recovery_authorization": RECOVERY_AUTHORIZATION,
    }
    if load(r6_status)["status"] != "P1_S3_S6_R6_MINIMAL_REPAIR_FAILED":
        raise SystemExit("R6_AUTHORITY_STATUS_INVALID")
    if load(r6_failure)["formal_s4_branches"] != 0:
        raise SystemExit("FORMAL_S4_BRANCH_COUNT_NOT_ZERO")
    for path in authorities.values():
        if not path.is_file():
            raise SystemExit(f"AUTHORITY_MISSING:{path}")

    controller_source = Path(
        inspect.getfile(
            __import__(
                "robosuite.controllers.base_controller",
                fromlist=["Controller"],
            ).Controller
        )
    ).resolve()
    osc_source = controller_source.with_name("osc.py")
    single_arm_source = controller_source.parents[1] / "robots/single_arm.py"
    static_paths = [
        authorities["restore"],
        authorities["parent_adapter"],
        controller_source,
        osc_source,
        single_arm_source,
    ]
    static_audit = {
        "schema_version": "c3g_p1_s3_s6_r6_r1_static_last_writer_audit_v1",
        "target_fields": list(TARGETS),
        "source_sha256": {str(path): sha256_file(path) for path in static_paths},
        "assignment_and_call_sites": [
            row for path in static_paths for row in source_assignments(path)
        ],
        "known_recomputation": {
            "function": "robosuite.controllers.base_controller.Controller.update",
            "uses_sim_forward": True,
            "uses_float64_site_and_joint_state": True,
            "direct_fields": ["ee_ori_mat", "ee_pos"],
            "initial_joint_writer": (
                "robosuite.controllers.base_controller.Controller.update_initial_joints"
            ),
        },
    }
    static_audit["audit_sha256"] = sha256_json(static_audit)
    atomic_json(OUT / "P1_S3_S6_R6_R1_STATIC_LAST_WRITER_AUDIT.json", static_audit)

    import mujoco

    runtime = {
        "python_executable": sys.executable,
        "python_version": platform.python_version(),
        "numpy": np.__version__,
        "robosuite": importlib.metadata.version("robosuite"),
        "mujoco_module_source": str(Path(inspect.getfile(mujoco)).resolve()),
        "mujoco_module_version": str(mujoco.__version__),
        "libero_source": str(
            Path(
                inspect.getfile(
                    __import__("libero.libero.envs", fromlist=["OffScreenRenderEnv"])
                    .OffScreenRenderEnv
                )
            ).resolve()
        ),
        "renderer_offsamples": 0,
    }
    t0 = {
        "schema_version": "c3g_p1_s3_s6_r6_r1_t0_evidence_lock_v1",
        "status": "P1_S3_S6_R6_R1_EVIDENCE_AND_SOURCE_LOCKED",
        "parent_id": PARENT_ID,
        "authority_sha256": {
            name: sha256_file(path) for name, path in authorities.items()
        },
        "controller_source_sha256": {
            str(path): sha256_file(path)
            for path in (controller_source, osc_source, single_arm_source)
        },
        "runtime": runtime,
        "old_failures_preserved": True,
        "formal_s4_branches": 0,
        "provider_inferences": 0,
        "candidate_executions": 0,
        "outcome_reads": 0,
    }
    t0["lock_sha256"] = sha256_json(t0)
    atomic_json(OUT / "P1_S3_S6_R6_R1_T0_EVIDENCE_LOCK.json", t0)

    item = next(row for row in jsonl(INVENTORY) if row["formal_parent_id"] == PARENT_ID)
    snapshot = load_snapshot(
        ROOT / item["parent_closure_file"], item["parent_state_closure_sha256"]
    )
    expected = {
        name: np.asarray(snapshot.closure.payload[f"controller/0/{name}"])
        for name in TARGETS
    }
    frozen_fields = {name: array_record(value) for name, value in expected.items()}
    adapter = build_s3_adapter(
        root=ROOT,
        base_protocol=load(BASE_PROTOCOL),
        synthetic_row=int(item["synthetic_row"]),
        reset_seed=int(item["reset_seed"]),
        snapshot=None,
    )
    checkpoints: list[dict[str, Any]] = []
    writer_events: list[dict[str, Any]] = []
    capture_hashes: list[str] = []
    originals: dict[str, Any] = {}
    probe_error = None
    target_write_count = 0

    try:
        adapter._new_environment()
        env = adapter.env
        controller = env.robots[0].controller
        for robot_index, robot in enumerate(env.robots):
            key = f"robot/{robot_index}/gripper_current_action"
            if key in snapshot.closure.payload:
                current = np.asarray(robot.gripper.current_action)
                frozen = np.asarray(snapshot.closure.payload[key])
                if current.shape != frozen.shape:
                    robot.gripper.current_action = np.zeros(
                        frozen.shape, dtype=current.dtype
                    )
        checkpoints.append(checkpoint(env, expected, "C0"))

        originals["set_state"] = env.set_state

        def set_state_wrapped(value):
            result = originals["set_state"](value)
            checkpoints.append(checkpoint(env, expected, "C1"))
            return result

        env.set_state = set_state_wrapped
        originals["assign_numeric"] = state_module._assign_numeric

        def assign_wrapped(obj, attribute, value):
            nonlocal target_write_count
            is_target = obj is controller and attribute in TARGETS
            if is_target and target_write_count == 0:
                checkpoints.append(checkpoint(env, expected, "C2"))
                checkpoints.append(checkpoint(env, expected, "C3"))
            if (
                is_target
                and target_write_count == 6
                and "rng/local_state_absent" in snapshot.closure.payload
                and not any(row["node"] == "C8" for row in checkpoints)
            ):
                checkpoints.append(checkpoint(env, expected, "C8"))
            before = array_record(getattr(obj, attribute)) if is_target else None
            result = originals["assign_numeric"](obj, attribute, value)
            if is_target:
                target_write_count += 1
                writer_events.append(
                    {
                        "event_index": target_write_count,
                        "function": "restore_libero_state._assign_numeric",
                        "field": attribute,
                        "before": before,
                        "after": array_record(getattr(obj, attribute)),
                        "stack": [
                            f"{frame.filename}:{frame.lineno}:{frame.name}"
                            for frame in traceback.extract_stack(limit=8)[:-1]
                        ],
                    }
                )
                if target_write_count == 3:
                    checkpoints.append(checkpoint(env, expected, "C4"))
            return result

        state_module._assign_numeric = assign_wrapped

        originals["check_success"] = env.check_success
        check_success_calls = 0

        def check_success_wrapped():
            nonlocal check_success_calls
            before = checkpoint(env, expected, f"check_success_{check_success_calls}_before")
            result = originals["check_success"]()
            after = checkpoint(env, expected, f"check_success_{check_success_calls}_after")
            writer_events.append(
                {
                    "function": "env.check_success",
                    "call_index": check_success_calls,
                    "before_field_hashes": {
                        name: before["fields"][name]["bytes_sha256"] for name in TARGETS
                    },
                    "after_field_hashes": {
                        name: after["fields"][name]["bytes_sha256"] for name in TARGETS
                    },
                    "changed": any(
                        before["fields"][name]["bytes_sha256"]
                        != after["fields"][name]["bytes_sha256"]
                        for name in TARGETS
                    ),
                }
            )
            check_success_calls += 1
            if check_success_calls == 1:
                checkpoints.append(checkpoint(env, expected, "C5"))
            return result

        env.check_success = check_success_wrapped
        originals["post_process"] = env._post_process

        def post_process_wrapped(*args, **kwargs):
            result = originals["post_process"](*args, **kwargs)
            if not any(row["node"] == "C6" for row in checkpoints):
                checkpoints.append(checkpoint(env, expected, "C6"))
            return result

        env._post_process = post_process_wrapped
        originals["update_observables"] = env._update_observables

        def observables_wrapped(*args, **kwargs):
            result = originals["update_observables"](*args, **kwargs)
            if not any(row["node"] == "C7" for row in checkpoints):
                checkpoints.append(checkpoint(env, expected, "C7"))
            return result

        env._update_observables = observables_wrapped
        originals["restore_rng"] = state_module._restore_rng_state

        def rng_wrapped(*args, **kwargs):
            result = originals["restore_rng"](*args, **kwargs)
            checkpoints.append(checkpoint(env, expected, "C8"))
            return result

        state_module._restore_rng_state = rng_wrapped

        for method_name in ("update", "update_initial_joints", "set_goal"):
            original = getattr(controller, method_name)
            originals[f"controller_{method_name}"] = original

            def make_wrapper(name, function):
                def wrapper(*args, **kwargs):
                    before = {
                        field: array_record(getattr(controller, field))
                        for field in TARGETS
                    }
                    result = function(*args, **kwargs)
                    after = {
                        field: array_record(getattr(controller, field))
                        for field in TARGETS
                    }
                    writer_events.append(
                        {
                            "function": f"{type(controller).__name__}.{name}",
                            "before": before,
                            "after": after,
                            "changed_fields": [
                                field
                                for field in TARGETS
                                if before[field]["bytes_sha256"]
                                != after[field]["bytes_sha256"]
                            ],
                            "stack": [
                                f"{frame.filename}:{frame.lineno}:{frame.name}"
                                for frame in traceback.extract_stack(limit=10)[:-1]
                            ],
                        }
                    )
                    return result

                return wrapper

            setattr(controller, method_name, make_wrapper(method_name, original))

        state_module.restore_libero_state(
            env,
            snapshot.closure.payload,
            expected_environment_seed=adapter.config.seed,
        )
        if target_write_count < 9:
            raise RuntimeError(
                f"expected three controller replay batches, observed {target_write_count}"
            )
        checkpoints.append(checkpoint(env, expected, "C9"))
        checkpoints.append(checkpoint(env, expected, "C10"))
        first_capture = state_module.LiberoStateClosure.capture(
            env, environment_seed=adapter.config.seed
        )
        capture_hashes.append(first_capture.state_hash)
        checkpoints.append(checkpoint(env, expected, "C11"))
        second_capture = state_module.LiberoStateClosure.capture(
            env, environment_seed=adapter.config.seed
        )
        capture_hashes.append(second_capture.state_hash)
        checkpoints.append(checkpoint(env, expected, "C12"))
    except Exception as error:  # Preserve the only authorized probe evidence.
        probe_error = {
            "type": type(error).__name__,
            "message": str(error),
            "traceback": traceback.format_exc(),
        }
    finally:
        if getattr(adapter, "_env", None) is not None:
            adapter.close()

    nodes = {row["node"]: row for row in checkpoints if row["node"].startswith("C")}
    ordered = [f"C{index}" for index in range(13)]
    first_drift = next(
        (node for node in ordered if node in nodes and not nodes[node]["all_target_fields_exact"]),
        None,
    )
    all_nodes_complete = set(nodes) == set(ordered)
    capture_side_effect = (
        all_nodes_complete
        and nodes["C10"]["all_target_fields_exact"]
        and not nodes["C11"]["all_target_fields_exact"]
    )
    update_events = [
        event
        for event in writer_events
        if event.get("function", "").endswith(".update")
        and event.get("changed_fields")
    ]
    if capture_side_effect and update_events:
        classification = "F. CLOSURE_CAPTURE_HAS_SIDE_EFFECT"
        last_writer = update_events[-1]["function"]
    elif first_drift in {"C1", "C2"}:
        classification = "A. SIM_FORWARD_RECOMPUTES_CONTROLLER_CACHE"
        last_writer = "sim.forward / controller.update"
    elif first_drift == "C6":
        classification = "D. ROBOT_POST_PROCESS_OVERWRITES_CONTROLLER_CACHE"
        last_writer = "env._post_process"
    elif first_drift == "C7":
        classification = "E. OBSERVABLE_REFRESH_OVERWRITES_CONTROLLER_CACHE"
        last_writer = "env._update_observables"
    elif first_drift in {"C11", "C12"}:
        classification = "F. CLOSURE_CAPTURE_HAS_SIDE_EFFECT"
        last_writer = "capture_libero_state"
    else:
        classification = "J. UNRESOLVED_CONTROLLER_REPLAY_DRIFT"
        last_writer = None

    report = {
        "schema_version": "c3g_p1_s3_s6_r6_r1_lifecycle_probe_v1",
        "status": (
            "P1_S3_S6_R6_R1_LIFECYCLE_PROBE_COMPLETE"
            if probe_error is None and all_nodes_complete
            else "P1_S3_S6_R6_R1_LIFECYCLE_PROBE_FAILED"
        ),
        "parent_id": PARENT_ID,
        "probe_run_count": 1,
        "simulator_resets": 1,
        "restore_calls": 1,
        "formal_rollout_env_steps": 0,
        "provider_inferences": 0,
        "candidate_executions": 0,
        "outcome_reads": 0,
        "automatic_retry": False,
        "frozen_fields": frozen_fields,
        "checkpoints": [nodes[node] for node in ordered if node in nodes],
        "writer_events": writer_events,
        "capture_hashes": capture_hashes,
        "first_drift_node": first_drift,
        "capture_has_side_effect": capture_side_effect,
        "three_fields_common_writer": bool(
            update_events
            and set(update_events[-1].get("changed_fields", [])) == set(TARGETS)
        ),
        "last_writer_function": last_writer,
        "primary_classification": classification,
        "all_lifecycle_nodes_complete": all_nodes_complete,
        "probe_error": probe_error,
        "formal_s4_branches": 0,
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(report_path, report)
    print(report["status"])
    print(classification)
    return 0 if report["status"].endswith("_COMPLETE") else 2


if __name__ == "__main__":
    raise SystemExit(main())
