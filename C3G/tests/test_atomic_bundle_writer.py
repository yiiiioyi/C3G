import numpy as np
import pytest

from c3g.data.atomic_bundle_writer import AtomicBundleError, AtomicBundleWriter
from c3g.data.fresh_lineage import FreshLineageIdentity
from c3g.utils.hashing import sha256_json


def _identity(suffix="a"):
    return FreshLineageIdentity(
        checkpoint_revision=f"revision-{suffix}",
        checkpoint_immutable_hash=sha256_json(f"checkpoint-{suffix}"),
        preprocessor_hash=sha256_json("pre"),
        postprocessor_hash=sha256_json("post"),
        normalization_id="norm-v1",
        policy_provider_type="mock",
        policy_endpoint_identity=f"endpoint-{suffix}",
        policy_protocol_version="v1",
        action_space="eef_delta",
        chunk_size=4,
        execution_prefix=2,
        environment_versions={"LIBERO": "mock", "robosuite": "mock", "mujoco": "mock"},
        collector_code_commit="commit",
        collector_config_hash=sha256_json("config"),
    )


def _write(writer, identity):
    post = np.zeros((4, 4, 7))
    return writer.write_parent_bundle(
        identity=identity,
        task_id="task",
        episode_seed=0,
        decision_step=0,
        parent_state_id="parent",
        snapshot=np.zeros(3),
        observation=np.zeros((2, 2, 3), dtype=np.uint8),
        raw_actions=np.ones((4, 4, 7)),
        postprocessed_actions=post,
        executed_prefix=post[:, :2],
        timestamp="fixture",
    )


def test_atomic_write_and_resume(tmp_path):
    writer = AtomicBundleWriter(tmp_path)
    first = _write(writer, _identity())
    second = _write(writer, _identity())
    assert first["bundle_sha256"] == second["bundle_sha256"]
    assert not list((tmp_path / "bundles").glob(".tmp-*"))


def test_resume_rejects_lineage_mismatch(tmp_path):
    writer = AtomicBundleWriter(tmp_path)
    _write(writer, _identity("a"))
    with pytest.raises(AtomicBundleError, match="lineage mismatch"):
        _write(writer, _identity("b"))


def test_wrong_prefix_shape_rejected(tmp_path):
    writer = AtomicBundleWriter(tmp_path)
    with pytest.raises(AtomicBundleError, match="prefix shape"):
        identity = _identity()
        post = np.zeros((4, 4, 7))
        writer.write_parent_bundle(
            identity=identity,
            task_id="task",
            episode_seed=0,
            decision_step=0,
            parent_state_id="parent",
            snapshot=np.zeros(3),
            observation=np.zeros((2, 2, 3)),
            raw_actions=post,
            postprocessed_actions=post,
            executed_prefix=post[:, :1],
        )


def test_real_bundle_distinguishes_one_policy_action_from_four_candidates(tmp_path):
    writer = AtomicBundleWriter(tmp_path)
    identity = _identity()
    base = np.zeros((1, 4, 7))
    candidates = np.zeros((4, 4, 7))
    manifest = writer.write_parent_bundle(
        identity=identity,
        task_id="task",
        episode_seed=0,
        decision_step=0,
        parent_state_id="parent",
        snapshot=np.zeros(1),
        observation=np.zeros(1),
        raw_actions=base,
        postprocessed_actions=base,
        executed_prefix=candidates[:, :2],
        before_safety_actions=candidates,
        after_safety_actions=candidates,
        base_environment_action=candidates[0],
    )
    assert manifest["policy_action_count"] == 1
    assert manifest["candidate_count"] == 4
    assert manifest["base_environment_action_chunk_hash"]
