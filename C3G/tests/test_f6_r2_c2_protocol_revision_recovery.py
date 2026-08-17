from c3g.experiments.f6_r2_c2_protocol_revision_recovery import (
    BLIND, OC, RESIDUAL, WORLD, recovery_route,
)


def metrics(oc, world, blind, residual):
    return {
        family: {"stable_rescue_geometries": values[0], "stable_successful_pairs": values[1], "opportunity_at_8": values[2]}
        for family, values in zip((OC, WORLD, BLIND, RESIDUAL), (oc, world, blind, residual))
    }


def test_scientific_fail_is_reachable_without_numeric_threshold_changes():
    scientific_fail = metrics((2, 5, 1/3), (1, 3, 1/6), (1, 3, 1/6), (1, 3, 1/6))
    assert recovery_route(scientific_fail, True) == "F6_R2_C2_SCIENTIFIC_GATE_FAIL"


def test_world_evidence_routes_to_structured_geometry_not_unique():
    structured = metrics((4, 12, 2/3), (4, 12, 2/3), (2, 6, 1/3), (2, 6, 1/3))
    assert recovery_route(structured, True) == "F6_R2_C2_STRUCTURED_GEOMETRY_NOT_OC_UNIQUE"
