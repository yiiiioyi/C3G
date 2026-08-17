from pathlib import Path

import numpy as np
import pytest

from c3g.collector import BranchCollector, BranchCollectorConfig
from c3g.data.ccd_store import CCDStore
from c3g.sim.mock import MockDeterministicSimulation
from c3g.types import (
    ActionChunk,
    Candidate,
    CandidateSet,
    ObservationRef,
    ParentStateRecord,
)
from c3g.utils.hashing import sha256_json


def _job(tmp_path):
    sim = MockDeterministicSimulation()
    snapshot = sim.save_state()
    parent = ParentStateRecord(
        "parent", "task", 0, 0, "instruction",
        (ObservationRef("rgb", Path("obs"), "a" * 64, (2, 2, 3), "uint8"),),
        snapshot.state_hash,
    )
    actions = []
    for index, value in enumerate((0.0, 0.1)):
        action = ActionChunk(
            np.full((5, 7), value), 5, 7, "eef_delta", "mock"
        )
        actions.append(Candidate(f"c{index}", "parent", "fixture", action, action, True))
    candidates = CandidateSet("parent", tuple(actions))
    config = BranchCollectorConfig(1, 2, 2, 0)
    collector = BranchCollector(
        adapter=sim, store=CCDStore(tmp_path), config=config,
        restore_consistency_passed=True
    )
    return collector, parent, candidates


def test_branches_restore_same_parent_and_store_censored_outcomes(tmp_path):
    collector, parent, candidates = _job(tmp_path)
    result = collector.collect_parent(
        parent=parent, candidates=candidates, lineage_id=sha256_json("lineage")
    )
    metadata, _ = collector.store.load_parent("parent")
    assert result["branch_count"] == 2
    assert all(outcome["censored"] for outcome in metadata["outcomes"])
    assert metadata["outcomes"][0]["progress_before"] == 0.0
    assert metadata["outcomes"][1]["progress_before"] == 0.0
    assert metadata["outcomes"][1]["progress_after"] == pytest.approx(0.2)


def test_resume_reuses_matching_record_and_requires_explicit_flag(tmp_path):
    collector, parent, candidates = _job(tmp_path)
    first = collector.collect_parent(
        parent=parent, candidates=candidates, lineage_id=sha256_json("lineage")
    )
    assert first["written"] is True

    with pytest.raises(RuntimeError, match="resume=True"):
        collector.collect_parent(
            parent=parent, candidates=candidates, lineage_id=sha256_json("lineage")
        )

    collector.config = BranchCollectorConfig(1, 2, 2, 0, resume=True)
    resumed = collector.collect_parent(
        parent=parent, candidates=candidates, lineage_id=sha256_json("lineage")
    )
    assert resumed["written"] is False
    assert resumed["record_fingerprint"] == first["record_fingerprint"]


def test_restore_gate_and_terminal_mode_fail_closed(tmp_path):
    sim = MockDeterministicSimulation()
    config = BranchCollectorConfig(1, 1, 1, 0)
    with pytest.raises(RuntimeError, match="restore consistency"):
        BranchCollector(
            adapter=sim, store=CCDStore(tmp_path), config=config,
            restore_consistency_passed=False
        )
    with pytest.raises(ValueError, match="terminal"):
        BranchCollectorConfig(1, 1, 1, 0, rollout_mode="closed_loop_terminal")


def test_max_branch_bound_and_dry_run(tmp_path):
    collector, parent, candidates = _job(tmp_path)
    collector.config = BranchCollectorConfig(1, 1, 2, 0)
    with pytest.raises(ValueError, match="max_branches"):
        collector.collect_parent(
            parent=parent, candidates=candidates, lineage_id=sha256_json("lineage")
        )
    collector.config = BranchCollectorConfig(1, 2, 2, 0, dry_run=True)
    result = collector.collect_parent(
        parent=parent, candidates=candidates, lineage_id=sha256_json("lineage")
    )
    assert result["status"] == "DRY_RUN"
    assert not (tmp_path / "parents" / "parent").exists()
