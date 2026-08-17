from c3g.experiments.f6_r2_protocol import FAMILIES, select_parent_rows


def _row(index: int, split: str, geometry_bin: str, horizon: int, fingerprint: str):
    start = 400 - horizon
    readiness = {
        "recoverable_approach_contact_grasp_failure": True,
        "rule": "fixture",
        "window": {
            "start_decision_index": start // 10 - 1,
            "start_environment_timestep": start,
            "end_decision_index": start // 10,
            "end_environment_timestep": start + 10,
            "end_remaining_horizon": horizon - 10,
            "legal_boundary_count": 2,
        },
    }
    return {
        "canonical_row": index,
        "split": split,
        "geometry_bin": geometry_bin,
        "geometry_fingerprint": fingerprint,
        "failure_mechanism": "NO_CONTACT",
        "future_ocbs_parent_source_ready": True,
        "repeat_readiness": [readiness, readiness, readiness],
    }


def test_families_are_exactly_frozen():
    assert FAMILIES == (
        "OBJECT_CENTRIC_GEOMETRY_K8",
        "WORLD_FRAME_GEOMETRY_K8",
        "MAGNITUDE_MATCHED_BLIND_K8",
        "OLD_TEMPORAL_RESIDUAL_K8",
    )


def test_parent_selection_balances_bins_and_uses_only_frozen_order():
    rows = []
    for index, geometry_bin in enumerate(("FAR_GEOMETRY", "MID_GEOMETRY") * 5):
        rows.append(_row(index, "discovery", geometry_bin, 390 - index, f"{index:064x}"))
    for index, geometry_bin in enumerate(("FAR_GEOMETRY", "MID_GEOMETRY") * 2, start=20):
        rows.append(_row(index, "calibration", geometry_bin, 390 - index, f"{index:064x}"))
    selected = select_parent_rows(rows)
    assert len(selected) == 9
    assert sum(row["split"] == "discovery" for row in selected) == 6
    assert sum(row["split"] == "calibration" for row in selected) == 3
    discovery = [row for row in selected if row["split"] == "discovery"]
    assert [row["geometry_bin"] for row in discovery] == [
        "FAR_GEOMETRY", "MID_GEOMETRY", "FAR_GEOMETRY",
        "MID_GEOMETRY", "FAR_GEOMETRY", "MID_GEOMETRY",
    ]
    assert all(row["selection_outcome_fields_read"] == 0 for row in selected)
