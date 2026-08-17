from pathlib import Path

import numpy as np
import pytest

from c3g.data.ccd_store import CCDStore, CCDStoreError
from c3g.types import (
    ActionChunk,
    BranchOutcome,
    Candidate,
    CandidateSet,
    ObservationRef,
    ParentStateRecord,
)
from c3g.utils.hashing import sha256_json


def _records(value=0.1):
    parent = ParentStateRecord(
        parent_state_id="parent-1",
        task_id="mock-task",
        episode_seed=0,
        decision_step=0,
        instruction="mock instruction",
        observation_refs=(
            ObservationRef("rgb", Path("observation.npy"), "a" * 64, (2, 2, 3), "uint8"),
        ),
        sim_state_hash="b" * 64,
    )
    action = ActionChunk(
        values=np.full((5, 7), value), horizon=5, action_dim=7,
        action_space="eef_delta", normalization_id="mock"
    )
    candidate = Candidate(
        "candidate-0", "parent-1", "base", action, action, True
    )
    candidates = CandidateSet("parent-1", (candidate,))
    outcome = BranchOutcome(
        "parent-1", "candidate-0", "short_horizon", None,
        0.0, 0.1, 3, 3, True
    )
    return parent, candidates, (outcome,)


def test_atomic_parent_write_load_and_resume(tmp_path):
    store = CCDStore(tmp_path)
    parent, candidates, outcomes = _records()
    first = store.write_parent(
        parent=parent, candidates=candidates, outcomes=outcomes,
        lineage_id=sha256_json("lineage"), debug_labels=("DEBUG_ONLY",)
    )
    second = store.write_parent(
        parent=parent, candidates=candidates, outcomes=outcomes,
        lineage_id=sha256_json("lineage"), debug_labels=("DEBUG_ONLY",)
    )
    metadata, arrays = store.load_parent("parent-1")
    assert first["record_fingerprint"] == second["record_fingerprint"]
    assert metadata["schema_version"] == "c3g_ccd_v1"
    assert arrays["candidate_0_before"].shape == (5, 7)
    assert not list((tmp_path / "parents").glob(".tmp-*"))


def test_conflicting_duplicate_parent_rejected(tmp_path):
    store = CCDStore(tmp_path)
    parent, candidates, outcomes = _records(0.1)
    store.write_parent(
        parent=parent, candidates=candidates, outcomes=outcomes,
        lineage_id=sha256_json("lineage")
    )
    _, different, outcomes = _records(0.2)
    with pytest.raises(CCDStoreError, match="conflicting"):
        store.write_parent(
            parent=parent, candidates=different, outcomes=outcomes,
            lineage_id=sha256_json("lineage")
        )


def test_corruption_detected(tmp_path):
    store = CCDStore(tmp_path)
    parent, candidates, outcomes = _records()
    store.write_parent(
        parent=parent, candidates=candidates, outcomes=outcomes,
        lineage_id=sha256_json("lineage")
    )
    arrays = tmp_path / "parents" / "parent-1" / "candidate_arrays.npz"
    with arrays.open("ab") as handle:
        handle.write(b"corrupt")
    with pytest.raises(CCDStoreError, match="integrity"):
        store.validate_parent(arrays.parent)
