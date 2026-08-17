import ast
from pathlib import Path

import numpy as np

from c3g.experiments.f3_b_recoverability import (
    F3_C_AUTHORIZED,
    GATE_PASS,
    _compute_gate,
    _first_close_onset,
    first_persistent_distance_increase,
)


def _distance_row(index: int, distance: float) -> dict:
    return {
        "decision_index": index,
        "pre_action_evidence": {"eef_to_black_bowl_distance": distance},
    }


def test_persistent_deviation_starts_after_global_minimum() -> None:
    rows = [
        _distance_row(0, 0.5),
        _distance_row(1, 0.3),
        _distance_row(2, 0.2),
        _distance_row(3, 0.21),
        _distance_row(4, 0.22),
        _distance_row(5, 0.23),
    ]
    assert first_persistent_distance_increase(rows) == 3


def test_close_onset_uses_executed_prefix_not_unexecuted_chunk_tail(
    tmp_path: Path,
) -> None:
    rows = []
    for decision in range(2):
        bundle = f"task-05-init-02-repeat-0"
        parent = (
            tmp_path
            / "episodes"
            / bundle
            / "parents"
            / f"decision-{decision:03d}"
        )
        parent.mkdir(parents=True)
        environment = np.full((50, 7), -1.0, dtype=np.float32)
        if decision == 0:
            environment[30:, -1] = 1.0
        else:
            environment[7:, -1] = 1.0
        np.savez_compressed(parent / "base_actions.npz", environment=environment)
        rows.append(
            {
                "bundle_id": bundle,
                "decision_index": decision,
                "environment_timestep": 10 + decision * 10,
                "executed_prefix_steps": 10,
            }
        )
    assert _first_close_onset(tmp_path, rows) == {
        "source_decision": 1,
        "source_environment_timestep": 20,
        "executed_prefix_offset_zero_based": 7,
        "onset_environment_timestep": 28,
    }


def test_gate_pass_requires_three_canonical_parents_and_confidence() -> None:
    failures = [
        {"evidence_complete": True, "recoverability_assessed": True, "action_recoverable": True}
        for _ in range(4)
    ]
    parents = [{"selected": True, "confidence": 0.95} for _ in range(4)]
    protocol = {
        "gate": {
            "minimum_evidence_complete_count": 3,
            "minimum_assessed_count": 3,
            "minimum_recoverable_proportion": 0.60,
            "minimum_canonical_parent_count": 3,
            "minimum_selected_confidence": 0.90,
        }
    }
    gate = _compute_gate(failures, parents, protocol)
    assert gate["status"] == GATE_PASS
    assert gate["next_state"] == F3_C_AUTHORIZED


def test_independent_validator_does_not_import_audit_implementation() -> None:
    root = Path(__file__).resolve().parents[1]
    tree = ast.parse(
        (root / "c3g/experiments/f3_b_validation.py").read_text(encoding="utf-8")
    )
    imported = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }
    assert "c3g.experiments.f3_b_recoverability" not in imported
