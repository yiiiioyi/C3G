from c3g.experiments.f6_r2_c2_protocol_revision import (
    BLIND, OC, RESIDUAL, WORLD, calibration_authorized, discovery_route,
)


def metrics(oc, world, blind, residual):
    return {
        family: {"stable_rescue_geometries": values[0], "stable_successful_pairs": values[1], "opportunity_at_8": values[2]}
        for family, values in zip((OC, WORLD, BLIND, RESIDUAL), (oc, world, blind, residual))
    }


def test_first_match_route_precedence_is_outcome_blind_and_total():
    good = metrics((6, 24, 1.0), (4, 18, 2/3), (4, 10, 2/3), (3, 9, 0.5))
    assert discovery_route(good, False) == "F6_R2_C2_PIPELINE_VALIDATION_FAIL"
    assert discovery_route(good, True) == "F6_R2_C2_OBJECT_CENTRIC_DISCOVERY_PASS"
    residual = metrics((6, 24, 1.0), (4, 18, 2/3), (4, 10, 2/3), (6, 24, 1.0))
    assert discovery_route(residual, True) == "F6_R2_C2_GENERATOR_REVISION_REQUIRED_RESIDUAL_PARITY_OR_STRONGER"


def test_only_structured_discovery_routes_authorize_calibration():
    assert calibration_authorized("F6_R2_C2_OBJECT_CENTRIC_DISCOVERY_PASS")
    assert calibration_authorized("F6_R2_C2_STRUCTURED_GEOMETRY_NOT_OC_UNIQUE")
    assert not calibration_authorized("F6_R2_C2_GENERIC_PERTURBATION_EXPLANATION")
    assert not calibration_authorized("F6_R2_C2_GENERATOR_REVISION_REQUIRED_RESIDUAL_PARITY_OR_STRONGER")
