import json
from pathlib import Path

import numpy as np
import pytest

from c3g.data.atomic_bundle_writer import AtomicBundleWriter
from c3g.data.fresh_lineage import FreshLineageIdentity
from c3g.data.fresh_lineage_validator import FreshLineageValidationError
from c3g.data.real_fresh_lineage import (
    REAL_BUNDLE_SCHEMA,
    REAL_BUNDLE_SCHEMA_V3,
    action_array_hash,
    stable_observation_bytes,
    validate_real_collection,
    validate_registered_real_config,
)
from c3g.utils.hashing import sha256_json


def _config():
    return {
        "suite": "libero_spatial",
        "task_id": 0,
        "parent_count": 2,
        "candidate_count": 4,
        "execution_prefix": 20,
        "observation_size": 64,
        "renderer_offsamples": 0,
        "episode_indices": [0, 1],
        "environment_seeds": [20260713, 20260714],
        "base_policy_seed": 0,
        "candidate_generation_seed": 0,
        "candidate_families": [
            "base",
            "temporal_residual",
            "structured_probe",
            "gripper_timing",
        ],
        "first_round_generator": {
            "temporal_scale": 0.04,
            "pose_scale": 0.03,
            "gripper_shift_steps": -2,
        },
        "device": "cpu",
    }


def _identity():
    return FreshLineageIdentity(
        checkpoint_revision="real-revision",
        checkpoint_immutable_hash=sha256_json("checkpoint"),
        preprocessor_hash=sha256_json("pre"),
        postprocessor_hash=sha256_json("post"),
        normalization_id="norm",
        policy_provider_type="external_http_user_managed",
        policy_endpoint_identity=sha256_json("endpoint"),
        policy_protocol_version="c3g_frozen_policy_v2",
        action_space="eef_delta",
        chunk_size=50,
        execution_prefix=20,
        environment_versions={"LIBERO": "1", "robosuite": "1", "mujoco": "1"},
        collector_code_commit="commit",
        collector_config_hash=sha256_json("config"),
        response_schema_version="c3g_frozen_policy_response_v2",
        environment_action_transform_id="libero_panda_gripper_sign_v1",
        environment_action_transform_hash=sha256_json("environment-transform"),
    )


def _identity_v3():
    return FreshLineageIdentity(
        checkpoint_revision="real-revision",
        checkpoint_immutable_hash=sha256_json("checkpoint"),
        preprocessor_hash=sha256_json("pre"),
        postprocessor_hash=sha256_json("post"),
        normalization_id="norm",
        policy_provider_type="external_http_user_managed",
        policy_endpoint_identity=sha256_json("endpoint-v3"),
        policy_protocol_version="c3g_frozen_policy_v3",
        action_space="eef_delta",
        chunk_size=50,
        execution_prefix=20,
        environment_versions={"LIBERO": "1", "robosuite": "1", "mujoco": "1"},
        collector_code_commit="commit-v3",
        collector_config_hash=sha256_json("config-v3"),
        response_schema_version="c3g_frozen_policy_response_v3",
        environment_action_transform_id="libero_osc_pose_clip_panda_gripper_sign_v2",
        environment_action_transform_hash=sha256_json("environment-transform-v3"),
    )


def test_registered_config_is_frozen():
    validate_registered_real_config(_config())
    changed = _config()
    changed["candidate_count"] = 8
    with pytest.raises(Exception, match="registered real collection field changed"):
        validate_registered_real_config(changed)


def test_registered_v3_config_forbids_legacy_lineage_and_v2_artifacts():
    config = _config()
    config.update(
        {
            "output_dir": "outputs/real_fresh_lineage_smoke_v3",
            "required_policy_protocol_version": "c3g_frozen_policy_v3",
            "required_policy_identity_sha256": "a" * 64,
            "forbidden_lineage_ids": ["b" * 64],
            "service_preflight_report": "outputs/f0_r2_v3_migration/r2_t3_action_gate/identity_preflight.json",
            "service_determinism_report": "outputs/f0_r2_v3_migration/r2_t3_action_gate/standard_observation_validation.json",
        }
    )
    validate_registered_real_config(config)
    config["service_determinism_report"] = "outputs/external_policy_real_determinism_v2_final.json"
    with pytest.raises(Exception, match="v3 action determinism artifact"):
        validate_registered_real_config(config)


def test_real_v3_validator_requires_v3_schema_and_new_lineage(tmp_path):
    writer = AtomicBundleWriter(tmp_path)
    actions = np.zeros((4, 50, 7))
    lineage = _identity_v3()
    candidate_lineage = [
        {
            "candidate_id": f"candidate-{index}",
            "base_environment_action_hash": action_array_hash(actions[0]),
            "transform_family": family,
            "transform_parameters": {"fixture": True},
            "before_safety_hash": action_array_hash(actions[index]),
            "after_safety_hash": action_array_hash(actions[index]),
            "executed_prefix_hash": action_array_hash(actions[index, :20]),
        }
        for index, family in enumerate(
            ["base", "temporal_residual", "structured_probe", "gripper_timing"]
        )
    ]
    for index in range(2):
        writer.write_parent_bundle(
            identity=lineage,
            task_id="libero_spatial:0",
            episode_seed=index,
            decision_step=0,
            parent_state_id=f"v3-parent-{index}",
            snapshot=np.arange(3),
            observation=np.arange(4),
            raw_actions=actions[:1],
            postprocessed_actions=actions[:1],
            executed_prefix=actions[:, :20],
            before_safety_actions=actions,
            after_safety_actions=actions,
            base_environment_action=actions[0],
            extra_metadata={
                "real_bundle_schema": REAL_BUNDLE_SCHEMA_V3,
                "observation_bytes_sha256": sha256_json("obs"),
                "snapshot_closure_sha256": sha256_json("snap"),
                "policy_request_sha256": sha256_json("requests"),
                "policy_identity_sha256": sha256_json("policy"),
                "instruction": "pick object",
                "environment_identity": {"suite": "libero_spatial"},
                "restore_gate_manifest_sha256": sha256_json("restore"),
                "base_candidate_index": 0,
                "base_raw_action_hash": action_array_hash(actions[0]),
                "base_postprocessed_action_hash": action_array_hash(actions[0]),
                "base_environment_action_hash": action_array_hash(actions[0]),
                "candidate_lineage": candidate_lineage,
            },
            debug_labels=(),
            timestamp="fixture",
        )
    report = validate_real_collection(
        tmp_path,
        required_policy_protocol_version="c3g_frozen_policy_v3",
        forbidden_lineage_ids=("f" * 64,),
    )
    assert report["status"] == "REAL_FRESH_LINEAGE_V3_PASS"
    assert report["lineage_ids"] == [lineage.lineage_id]
    with pytest.raises(FreshLineageValidationError, match="forbidden historical"):
        validate_real_collection(
            tmp_path,
            required_policy_protocol_version="c3g_frozen_policy_v3",
            forbidden_lineage_ids=(lineage.lineage_id,),
        )


def test_stable_observation_bytes_ignore_mapping_order():
    left = {"b": np.arange(4), "a": np.ones((2, 2), dtype=np.float32)}
    right = {"a": left["a"], "b": left["b"]}
    assert stable_observation_bytes(left) == stable_observation_bytes(right)


def test_real_validator_requires_safety_arrays_and_provenance(tmp_path):
    writer = AtomicBundleWriter(tmp_path)
    actions = np.zeros((4, 50, 7))
    base_policy_actions = actions[:1]
    families = ["base", "temporal_residual", "structured_probe", "gripper_timing"]
    candidate_lineage = [
        {
            "candidate_id": f"candidate-{index}",
            "base_environment_action_hash": action_array_hash(actions[0]),
            "transform_family": family,
            "transform_parameters": {"fixture": True},
            "before_safety_hash": action_array_hash(actions[index]),
            "after_safety_hash": action_array_hash(actions[index]),
            "executed_prefix_hash": action_array_hash(actions[index, :20]),
        }
        for index, family in enumerate(families)
    ]
    for index in range(2):
        writer.write_parent_bundle(
            identity=_identity(),
            task_id="libero_spatial:0",
            episode_seed=index,
            decision_step=0,
            parent_state_id=f"parent-{index}",
            snapshot=np.arange(3),
            observation=np.arange(4),
            raw_actions=base_policy_actions,
            postprocessed_actions=base_policy_actions,
            executed_prefix=actions[:, :20],
            before_safety_actions=actions,
            after_safety_actions=actions,
            base_environment_action=actions[0],
            extra_metadata={
                "real_bundle_schema": REAL_BUNDLE_SCHEMA,
                "observation_bytes_sha256": sha256_json("obs"),
                "snapshot_closure_sha256": sha256_json("snap"),
                "policy_request_sha256": sha256_json("requests"),
                "policy_identity_sha256": sha256_json("policy"),
                "instruction": "pick object",
                "environment_identity": {"suite": "libero_spatial"},
                "restore_gate_manifest_sha256": sha256_json("restore"),
                "base_candidate_index": 0,
                "base_raw_action_hash": action_array_hash(base_policy_actions[0]),
                "base_postprocessed_action_hash": action_array_hash(base_policy_actions[0]),
                "base_environment_action_hash": action_array_hash(actions[0]),
                "candidate_lineage": candidate_lineage,
            },
            debug_labels=(),
            timestamp="fixture",
        )
    assert validate_real_collection(tmp_path)["status"] == "REAL_FRESH_LINEAGE_PASS"
    manifest_path = tmp_path / "bundles" / "parent-0" / "bundle_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest.pop("instruction")
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(FreshLineageValidationError):
        validate_real_collection(tmp_path)


def test_atomic_writer_removes_no_real_validation_requirements(tmp_path):
    writer = AtomicBundleWriter(tmp_path)
    actions = np.zeros((4, 50, 7))
    writer.write_parent_bundle(
        identity=_identity(),
        task_id="task",
        episode_seed=0,
        decision_step=0,
        parent_state_id="parent",
        snapshot=np.zeros(1),
        observation=np.zeros(1),
        raw_actions=actions,
        postprocessed_actions=actions,
        executed_prefix=actions[:, :20],
        timestamp="fixture",
    )
    with pytest.raises(FreshLineageValidationError, match="real bundle schema"):
        validate_real_collection(tmp_path, parent_count=1)
