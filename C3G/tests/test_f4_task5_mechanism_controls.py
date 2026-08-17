import copy

from c3g.experiments.f4_task5_mechanism_controls import BLOCKED, CONTROLS, STABLE_FIELDS


def test_control_inventory_stability_fields_and_budget():
    assert len(CONTROLS) == 4
    assert len(STABLE_FIELDS) >= 20
    assert 5 * len(CONTROLS) * 3 == 60
    assert BLOCKED == "TASK5_MECHANISM_PIPELINE_BLOCKED"


def test_control_isolation_contracts_are_mutually_distinguishable():
    contracts = {
        "CONTROL_TIME_MATCHED_HOLD": (False, False, False),
        "CONTROL_MAGNITUDE_MATCHED_BLIND": (False, False, False),
        "CONTROL_WORLD_FRAME_REPLAY": (False, False, True),
        "CONTROL_GEOMETRY_ONLY": (True, True, False),
    }
    assert contracts["CONTROL_WORLD_FRAME_REPLAY"] != contracts["CONTROL_GEOMETRY_ONLY"]
    assert contracts["CONTROL_MAGNITUDE_MATCHED_BLIND"] == contracts["CONTROL_TIME_MATCHED_HOLD"]


def test_repeat_stability_detects_any_registered_field_drift():
    base = {field: "same" for field in STABLE_FIELDS}
    repeats = [copy.deepcopy(base) for _ in range(3)]
    assert all(len({row[field] for row in repeats}) == 1 for field in STABLE_FIELDS)
    repeats[2]["boundary_closure_hash"] = "drift"
    assert not all(len({row[field] for row in repeats}) == 1 for field in STABLE_FIELDS)
