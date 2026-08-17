import numpy as np
import pytest

from c3g.candidates.eqcrg_v2 import EQCRGError, FROZEN_OPERATORS, compile_frozen_library, compile_recovery


def transforms():
    obj = np.eye(4)
    obj[:3, 3] = [0.1, -0.2, 0.3]
    eef = np.eye(4)
    eef[:3, 3] = [0.0, 0.0, 0.7]
    return obj, eef


def test_frozen_library_has_seven_unique_compiled_classes():
    obj, eef = transforms()
    library = compile_frozen_library(object_transform=obj, eef_transform=eef, object_half_extents_m=[0.04, 0.04, 0.03])
    assert len(library) == len(FROZEN_OPERATORS) == 7
    assert len({item.target_sha256 for item in library}) == 7
    assert all(item.target_transforms.shape == (6, 4, 4) for item in library)
    assert all(not item.target_transforms.flags.writeable for item in library)


def test_nominal_lifts_above_contact_and_keeps_controller_contract():
    obj, eef = transforms()
    item = compile_recovery(object_transform=obj, eef_transform=eef, object_half_extents_m=[0.04, 0.04, 0.03], operator=FROZEN_OPERATORS[0])
    assert item.phase_names[2] == "contact"
    assert item.target_transforms[4, 2, 3] - item.target_transforms[2, 2, 3] == pytest.approx(0.10)
    assert item.gripper_rule == "OPEN_UNTIL_TARGET_OBJECT_CONTACT_THEN_CLOSE"
    assert item.consumer.endswith(":_controller_action")


@pytest.mark.parametrize("extents", ([0.0, 0.1, 0.1], [0.1, np.nan, 0.1], [0.1, 0.1]))
def test_invalid_geometry_fails_closed(extents):
    obj, eef = transforms()
    with pytest.raises(EQCRGError):
        compile_frozen_library(object_transform=obj, eef_transform=eef, object_half_extents_m=extents)


def test_invalid_transform_fails_closed():
    obj, eef = transforms()
    obj[3, 0] = 1.0
    with pytest.raises(EQCRGError):
        compile_frozen_library(object_transform=obj, eef_transform=eef, object_half_extents_m=[0.1, 0.1, 0.1])
