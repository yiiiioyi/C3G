import numpy as np
import pytest

from c3g.action import ActionAdapterError, EEFDeltaAdapter, JointPositionAdapter
from c3g.types import ActionChunk


def _eef(values=None) -> ActionChunk:
    if values is None:
        values = np.zeros((4, 7))
    return ActionChunk(values, 4, 7, "eef_delta", "env_action_v1")


def _joint(values=None) -> ActionChunk:
    if values is None:
        values = np.zeros((4, 4))
    return ActionChunk(values, 4, 4, "joint_position", "joint_rad_v1")


def test_eef_physical_residual_is_scaled_into_environment_action():
    adapter = EEFDeltaAdapter(translation_scale_m=0.05, rotation_scale_rad=0.25)
    residual = np.zeros((4, 6))
    residual[:, 0] = 0.01
    residual[:, 5] = 0.05
    result = adapter.apply_physical_pose_residual(_eef(), residual)
    assert np.allclose(result.values[:, 0], 0.2)
    assert np.allclose(result.values[:, 5], 0.2)
    assert adapter.units["physical_translation"] == "meter"


def test_eef_adapter_rejects_out_of_range_without_clipping():
    adapter = EEFDeltaAdapter(translation_scale_m=0.05, rotation_scale_rad=0.25)
    residual = np.zeros((4, 6))
    residual[:, 0] = 0.06
    with pytest.raises(ActionAdapterError, match="exceeds"):
        adapter.apply_physical_pose_residual(_eef(), residual)


def test_eef_adapter_validates_gripper_channel():
    adapter = EEFDeltaAdapter(translation_scale_m=0.05, rotation_scale_rad=0.25)
    gripper = np.full(4, 1.1)
    with pytest.raises(ActionAdapterError, match="gripper"):
        adapter.apply_physical_pose_residual(_eef(), np.zeros((4, 6)), gripper_command=gripper)


def test_eef_adapter_rejects_joint_action_space():
    adapter = EEFDeltaAdapter(translation_scale_m=0.05, rotation_scale_rad=0.25)
    with pytest.raises(ActionAdapterError, match="eef_delta"):
        adapter.validate(_joint())


def test_joint_adapter_applies_radian_residual_and_checks_limits():
    adapter = JointPositionAdapter(
        joint_lower_rad=np.array([-1.0, -1.0, -1.0]),
        joint_upper_rad=np.array([1.0, 1.0, 1.0]),
    )
    result = adapter.apply_joint_residual(_joint(), np.full((4, 3), 0.25))
    assert np.allclose(result.values[:, :3], 0.25)
    with pytest.raises(ActionAdapterError, match="joint position"):
        adapter.apply_joint_residual(_joint(), np.full((4, 3), 1.5))


def test_joint_adapter_refuses_eef_residual_without_mapper():
    adapter = JointPositionAdapter(np.full(3, -1.0), np.full(3, 1.0))
    with pytest.raises(ActionAdapterError, match="IK/Jacobian"):
        adapter.apply_physical_eef_residual(_joint(), np.zeros((4, 6)))


def test_joint_adapter_uses_explicit_mapper():
    calls = []

    def mapper(joints, residual):
        calls.append((joints.copy(), residual.copy()))
        return joints + 0.1

    adapter = JointPositionAdapter(
        np.full(3, -1.0), np.full(3, 1.0), eef_to_joint_mapper=mapper
    )
    result = adapter.apply_physical_eef_residual(_joint(), np.zeros((4, 6)))
    assert np.allclose(result.values[:, :3], 0.1)
    assert len(calls) == 1
