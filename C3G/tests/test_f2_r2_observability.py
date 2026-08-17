from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np
import pytest

from c3g.experiments.f2_r2_instrumented_replay import (
    F2R2ReplayError,
    _init_row_identity,
    verify_attempt_2_recovery_authority,
    verify_init_identity_rows,
)
from c3g.experiments.f2_r2_observability import (
    F2R2ObservabilityError,
    ObjectEvidenceTracker,
    assert_no_privileged_leakage,
    build_provider_request_context,
    classify_primary_failure,
    execute_instrumented_prefix,
    validate_episode_bundle,
    validate_schema_separation,
    write_episode_bundle,
)
from c3g.experiments.position_restore_gate import array_identity_hash
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file


OBJECTS = {
    "black_bowl": "akita_black_bowl_1",
    "plate": "plate_1",
    "ramekin": "glazed_rim_porcelain_ramekin_1",
}
THRESHOLDS = {
    "place_xy_distance_m": 0.06,
    "place_min_height_above_plate_m": 0.0,
    "place_max_height_above_plate_m": 0.12,
    "stable_max_bowl_motion_m": 0.005,
    "stable_consecutive_sim_steps": 3,
    "drop_descent_from_peak_m": 0.03,
    "unrecoverable_below_support_m": 0.08,
    "lift_delta_from_initial_m": 0.03,
    "transport_bowl_to_plate_distance_m": 0.12,
}


class Model:
    def __init__(self):
        self.geoms = {"left": 0, "right": 1, "bowl": 2, "plate": 3, "ramekin": 4}

    def geom_name2id(self, name):
        return self.geoms[name]

    def geom_id2name(self, value):
        return {index: name for name, index in self.geoms.items()}[value]


class Object:
    def __init__(self, geom):
        self.contact_geoms = [geom]


class Adapter:
    def __init__(self):
        model = Model()
        data = SimpleNamespace(
            body_xpos=np.asarray([[0.0, 0.0, 0.10], [0.02, 0.0, 0.02], [0.0, 0.0, 0.02]]),
            body_xquat=np.tile(np.asarray([1.0, 0.0, 0.0, 0.0]), (3, 1)),
            geom_xpos=np.asarray([
                [-0.01, 0.0, 0.10], [0.01, 0.0, 0.10], [0.0, 0.0, 0.10],
                [0.02, 0.0, 0.02], [0.0, 0.0, 0.02],
            ]),
            contact=[],
            ncon=0,
        )
        sim = SimpleNamespace(model=model, data=data)
        objects = {
            OBJECTS["black_bowl"]: Object("bowl"),
            OBJECTS["plate"]: Object("plate"),
            OBJECTS["ramekin"]: Object("ramekin"),
        }
        inner = SimpleNamespace(
            objects_dict=objects,
            obj_body_id={OBJECTS["black_bowl"]: 0, OBJECTS["plate"]: 1, OBJECTS["ramekin"]: 2},
            get_object=lambda name: objects.get(name),
        )
        gripper = SimpleNamespace(
            important_geoms={"left_finger": ["left"], "right_finger": ["right"]}
        )
        self.env = SimpleNamespace(env=inner, sim=sim, robots=[SimpleNamespace(gripper=gripper)])
        self.success = False

    def get_terminal_success(self):
        return self.success


def obs():
    return {
        "robot0_eef_pos": np.asarray([0.0, 0.0, 0.15]),
        "robot0_eef_quat": np.asarray([0.0, 0.0, 0.0, 1.0]),
        "robot0_gripper_qpos": np.asarray([0.02, -0.02]),
    }


def schema():
    return {
        "schema_version": "c3g_f2_r2_object_observability_v1",
        "privileged_fields_forbidden_from_policy_or_critic": ["black_bowl_pose", "bowl_grasp_state"],
        "policy_provider_request_fields": ["suite", "task_id", "init_row"],
        "future_critic_feature_fields": ["candidate_family"],
    }


def capture(tracker, adapter, *, step=0):
    return tracker.capture(
        adapter,
        observation=obs(),
        environment_timestep=step,
        environment_horizon=400,
        terminal_reason=None,
        last_gripper_command=-1.0,
        advance_history=True,
    )


def test_required_object_absence_fails_closed():
    adapter = Adapter()
    del adapter.env.env.objects_dict[OBJECTS["black_bowl"]]
    tracker = ObjectEvidenceTracker(objects=OBJECTS, thresholds=THRESHOLDS)
    with pytest.raises(F2R2ObservabilityError, match="required task object missing"):
        capture(tracker, adapter)


def test_nonfinite_pose_is_rejected():
    adapter = Adapter()
    adapter.env.sim.data.body_xpos[0, 0] = np.nan
    tracker = ObjectEvidenceTracker(objects=OBJECTS, thresholds=THRESHOLDS)
    with pytest.raises(F2R2ObservabilityError, match="finite"):
        capture(tracker, adapter)


def test_contact_requires_object_attribution_and_grasp_requires_both_fingers():
    adapter = Adapter()
    tracker = ObjectEvidenceTracker(objects=OBJECTS, thresholds=THRESHOLDS)
    evidence, _, _ = capture(tracker, adapter)
    assert evidence["gripper_to_bowl_contact"] is False
    adapter.env.sim.data.contact = [SimpleNamespace(geom1=0, geom2=2)]
    adapter.env.sim.data.ncon = 1
    evidence, _, transitions = capture(tracker, adapter, step=1)
    assert evidence["gripper_to_bowl_contact"] is True
    assert evidence["bowl_grasp_state"] is False
    assert transitions[-1]["to_stage"] == "S1_CONTACT_BLACK_BOWL"
    adapter.env.sim.data.contact.append(SimpleNamespace(geom1=1, geom2=2))
    adapter.env.sim.data.ncon = 2
    evidence, _, transitions = capture(tracker, adapter, step=2)
    assert evidence["bowl_grasp_state"] is True
    assert transitions[-1]["to_stage"] == "S2_GRASP_BLACK_BOWL"


def test_lift_place_release_and_success_boundaries():
    adapter = Adapter()
    tracker = ObjectEvidenceTracker(objects=OBJECTS, thresholds=THRESHOLDS)
    capture(tracker, adapter)
    adapter.env.sim.data.contact = [
        SimpleNamespace(geom1=0, geom2=2), SimpleNamespace(geom1=1, geom2=2)
    ]
    adapter.env.sim.data.ncon = 2
    capture(tracker, adapter, step=1)
    adapter.env.sim.data.body_xpos[0] = [0.02, 0.0, 0.13]
    adapter.env.sim.data.geom_xpos[2] = [0.02, 0.0, 0.13]
    evidence, _, transitions = capture(tracker, adapter, step=2)
    assert evidence["maximum_reached_stage"] == "S4_TRANSPORT_TO_PLATE"
    assert transitions[-1]["to_stage"] == "S4_TRANSPORT_TO_PLATE"
    adapter.env.sim.data.body_xpos[0] = [0.02, 0.0, 0.08]
    adapter.env.sim.data.geom_xpos[2] = [0.02, 0.0, 0.08]
    adapter.env.sim.data.contact = [SimpleNamespace(geom1=2, geom2=3)]
    adapter.env.sim.data.ncon = 1
    for step in range(3, 7):
        evidence, _, _ = capture(tracker, adapter, step=step)
    assert evidence["bowl_stable_on_plate_evidence"] is True
    assert evidence["maximum_reached_stage"] == "S6_RELEASE"
    adapter.success = True
    evidence, _, transitions = capture(tracker, adapter, step=7)
    assert evidence["maximum_reached_stage"] == "S7_SUCCESS"
    assert transitions[-1]["to_stage"] == "S7_SUCCESS"


def test_drop_classification_boundary():
    tracker = ObjectEvidenceTracker(objects=OBJECTS, thresholds=THRESHOLDS)
    assert classify_primary_failure({"maximum_reached_stage": "S3_LIFT_FROM_RAMEKIN", "drop_seen": True, "irrecoverable_seen": False}) == "DROP_OR_SLIP"


def test_privileged_fields_cannot_enter_provider_or_critic_schema():
    value = schema()
    validate_schema_separation(value)
    context = build_provider_request_context(
        suite="libero_spatial_swap", task_id=5, init_row=1, repeat_index=0,
        decision_index=0, environment_step=0, schema=value
    )
    assert "black_bowl_pose" not in context
    with pytest.raises(F2R2ObservabilityError, match="leaked"):
        assert_no_privileged_leakage({"black_bowl_pose": [0, 0, 0]}, schema=value)
    changed = dict(value)
    changed["future_critic_feature_fields"] = ["bowl_grasp_state"]
    with pytest.raises(F2R2ObservabilityError, match="overlaps"):
        validate_schema_separation(changed)


def test_atomic_bundle_and_tamper_detection(tmp_path):
    bundle = write_episode_bundle(
        tmp_path,
        bundle_id="episode-0",
        summary={"status": "PASS"},
        decision_rows=[{"decision": 0}],
        object_events=[],
        stage_transitions=[],
        action_arrays={"environment": np.zeros((1, 2, 7))},
        parent_snapshot_payload={"state": np.zeros(2)},
        parent_observation_bytes=b"observation",
        parent_base_actions={"environment": np.zeros((2, 7))},
    )
    manifest = validate_episode_bundle(bundle)
    assert manifest["bundle_complete"] is True
    assert not any(path.name.endswith(".tmp") for path in (tmp_path / "episodes").iterdir())
    (bundle / "episode_summary.json").write_text(json.dumps({"tampered": True}))
    with pytest.raises(F2R2ObservabilityError, match="hash mismatch"):
        validate_episode_bundle(bundle)


def test_instrumented_execution_stops_without_post_terminal_step():
    class TerminalAdapter:
        def __init__(self):
            self.calls = 0
            self._episode_done = False
            self._last_terminal_reason = None
            self._post_terminal_step_attempts = 0
            self._last_observation = None
            self._last_failure_signals = {}
            self.env = self

        def _runtime_termination_state(self):
            return {"environment_step": self.calls, "environment_horizon": 5, "internal_done": self.calls >= 1}

        def step(self, row):
            self.calls += 1
            return ({"obs": np.asarray([self.calls])}, 0.0, True, {"is_success": True})

        def check_success(self): return self.calls >= 1
        def get_terminal_success(self): return self.check_success()
        def get_failure_signals(self): return {}
        def get_task_progress(self): return float(self.check_success())
        def state_closure_hash(self): return "a" * 64
        def observation_hash(self): return "b" * 64

    adapter = TerminalAdapter()
    observed = []
    action = ActionChunk(np.zeros((5, 7)), 5, 7, "eef_delta", "fixture")
    result = execute_instrumented_prefix(
        adapter,
        action,
        execution_prefix=5,
        step_observer=lambda **row: observed.append(row),
    )
    assert result.terminal_success is True
    assert result.steps_executed == 1
    assert adapter.calls == 1
    assert len(observed) == 1


def test_instrumented_replay_uses_canonical_dtype_bound_init_identity():
    value = np.asarray([1.0, 2.0], dtype=np.float32)
    assert _init_row_identity(value) == array_identity_hash(value)
    assert _init_row_identity(value) != array_identity_hash(value.astype(np.float64))


def test_all_locked_failure_init_rows_are_checked_before_reset():
    table = np.arange(6 * 4, dtype=np.float64).reshape(6, 4)
    rows = [1, 2, 3, 5]
    expected = {str(row): array_identity_hash(table[row]) for row in rows}
    assert verify_init_identity_rows(
        table, failure_init_rows=rows, expected_sha256=expected
    ) == expected
    changed = dict(expected)
    changed["3"] = "0" * 64
    with pytest.raises(F2R2ReplayError, match="row 3 identity drift"):
        verify_init_identity_rows(
            table, failure_init_rows=rows, expected_sha256=changed
        )


def test_attempt_2_recovery_authority_preserves_failure_and_fresh_output(tmp_path):
    base_protocol = tmp_path / "base_protocol.json"
    base_protocol.write_text(json.dumps({"status": "locked"}) + "\n")
    failure = tmp_path / "attempt_1_failure.json"
    failure.write_text("preserved failure\n")
    log = tmp_path / "attempt_1.log"
    log.write_text("preserved raw log\n")
    implementation = tmp_path / "runner.py"
    implementation.write_text("# frozen implementation\n")
    recovery = {
        "status": "F2_R2_T2_RECOVERY_PROTOCOL_LOCKED_NOT_EXECUTED",
        "base_protocol_sha256": sha256_file(base_protocol),
        "base_output_dir": "outputs/f2_r2",
        "canonical_init_identity_helper": (
            "c3g.experiments.position_restore_gate.array_identity_hash"
        ),
        "preserved_attempt_1_files_sha256": {
            "attempt_1_failure.json": sha256_file(failure),
            "attempt_1.log": sha256_file(log),
        },
        "frozen_implementation_sha256": {
            "runner.py": sha256_file(implementation),
        },
        "attempt_2": {
            "attempt_index": 2,
            "output_subdir": "instrumented_base_replay_attempt_2",
        },
    }
    recovery_path = tmp_path / "recovery.json"
    recovery_path.write_text(json.dumps(recovery) + "\n")
    assert verify_attempt_2_recovery_authority(
        repo_root=tmp_path,
        protocol_path=base_protocol,
        recovery_protocol_path=recovery_path,
    ) == recovery
    failure.write_text("tampered\n")
    with pytest.raises(F2R2ReplayError, match="attempt-1 evidence drift"):
        verify_attempt_2_recovery_authority(
            repo_root=tmp_path,
            protocol_path=base_protocol,
            recovery_protocol_path=recovery_path,
        )
