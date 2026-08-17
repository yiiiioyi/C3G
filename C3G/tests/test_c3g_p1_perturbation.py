import numpy as np

from c3g.experiments.c3g_p1_perturbation import (
    PerturbationSpec,
    free_joint_qpos_address,
)


class FakeModel:
    body_jntnum = np.asarray([1, 1])
    body_jntadr = np.asarray([0, 1])
    jnt_type = np.asarray([0, 0])
    jnt_qposadr = np.asarray([7, 14])


def test_perturbation_spec_accepts_only_frozen_types():
    spec = PerturbationSpec.from_mapping({
        "perturbation_type": "object_translation",
        "translation_xyz_m": [0.01, 0.0, 0.0],
    })
    assert spec.translation_xyz_m == (0.01, 0.0, 0.0)
    assert spec.settle_steps == 10


def test_free_joint_address_is_fail_closed():
    assert free_joint_qpos_address(FakeModel(), 1) == 14
    model = FakeModel()
    model.body_jntnum = np.asarray([2, 1])
    try:
        free_joint_qpos_address(model, 0)
    except Exception as exc:
        assert "exactly one joint" in str(exc)
    else:
        raise AssertionError("multi-joint body must be rejected")
