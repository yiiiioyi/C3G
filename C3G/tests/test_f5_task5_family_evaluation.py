from __future__ import annotations

from pathlib import Path

from c3g.experiments.f5_task5_family_evaluation import comparison, route_decision
from c3g.experiments.f5_task5_family_protocol import FAMILIES


def metric(parents: int, pairs: int) -> dict:
    return {"stable_rescue_parents": parents, "stable_successful_pairs": pairs}


def metrics(*, full=(2, 5), oc=(2, 5), world=(1, 3), blind=(1, 3), hold=(0, 0)) -> dict:
    return {
        "FULL_GRAPH_K8": metric(*full),
        "OBJECT_CENTRIC_GEOMETRY_ONLY_K8": metric(*oc),
        "WORLD_FRAME_GEOMETRY_ONLY_K8": metric(*world),
        "MAGNITUDE_MATCHED_BLIND_K8": metric(*blind),
        "TIME_MATCHED_HOLD": metric(*hold),
    }


def pair_rows(oc_only: bool = False) -> list[dict]:
    rows = []
    for family in FAMILIES[:4]:
        for parent in (1, 2, 3, 5):
            for candidate in range(8):
                success = oc_only and family == "OBJECT_CENTRIC_GEOMETRY_ONLY_K8" and parent == 1 and candidate == 1
                rows.append({"family_id": family, "parent_id": parent, "candidate_id": candidate, "stable_success": success})
    return rows


def test_route_e_precedes_generic_when_all_new_families_fail() -> None:
    decision = route_decision(metrics(oc=(0, 0), world=(0, 0), blind=(0, 0), hold=(0, 0)), pair_rows())
    assert decision["primary_route"] == "TASK5_FAMILY_LEVEL_RECOVERY_NOT_REPRODUCED"


def test_route_d_generic_perturbation_not_rejected() -> None:
    decision = route_decision(metrics(oc=(2, 5), world=(2, 4), blind=(2, 4)), pair_rows())
    assert decision["primary_route"] == "TASK5_GENERIC_PERTURBATION_EXPLANATION_NOT_REJECTED"


def test_route_a_event_factorization_thresholds() -> None:
    decision = route_decision(metrics(full=(2, 5), oc=(1, 3), world=(0, 0), blind=(0, 0)), pair_rows())
    assert decision["primary_route"] == "TASK5_EVENT_FACTORIZATION_SUPPORTED"


def test_route_b_requires_oc_only_pair() -> None:
    decision = route_decision(metrics(oc=(2, 5), world=(1, 3), blind=(1, 2)), pair_rows(oc_only=True))
    assert decision["primary_route"] == "TASK5_OBJECT_CENTRIC_BASIN_STEERING_SUPPORTED"


def test_route_c_structured_geometry() -> None:
    decision = route_decision(metrics(oc=(2, 4), world=(2, 4), blind=(1, 2)), pair_rows())
    assert decision["primary_route"] == "TASK5_STRUCTURED_GEOMETRIC_BASIN_STEERING_SUPPORTED"


def test_pair_comparison_counts_and_overlap() -> None:
    rows = [
        {"family_id": "A", "parent_id": 1, "candidate_id": 0, "stable_success": True},
        {"family_id": "B", "parent_id": 1, "candidate_id": 0, "stable_success": False},
        {"family_id": "A", "parent_id": 2, "candidate_id": 0, "stable_success": False},
        {"family_id": "B", "parent_id": 2, "candidate_id": 0, "stable_success": True},
    ]
    result = comparison("A", "B", rows)
    assert result["pair_level"] == {"first_wins": 1, "first_losses": 1, "ties": 0}
    assert result["jaccard_overlap"] == 0.0


def test_independent_validator_does_not_import_runner() -> None:
    source = (Path(__file__).resolve().parents[1] / "scripts/validate_f5_task5_family_evaluation.py").read_text()
    assert "from c3g.experiments.f5_task5_family_evaluation import" not in source
