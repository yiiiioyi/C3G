"""Bounded, resumable counterfactual branch collection."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from c3g.data.ccd_store import CCDStore
from c3g.sim.base import SimulationAdapter
from c3g.types import BranchOutcome, CandidateSet, ParentStateRecord


@dataclass(frozen=True)
class BranchCollectorConfig:
    max_parent_states: int
    max_branches: int
    execution_prefix: int
    seed: int
    rollout_mode: str = "short_horizon_only"
    resume: bool = False
    dry_run: bool = False

    def __post_init__(self) -> None:
        if self.max_parent_states <= 0 or self.max_branches <= 0:
            raise ValueError("collector bounds must be positive")
        if self.execution_prefix <= 0:
            raise ValueError("execution_prefix must be positive")
        if self.rollout_mode != "short_horizon_only":
            raise ValueError("terminal collection requires unavailable branch continuation")


class BranchCollector:
    def __init__(
        self,
        *,
        adapter: SimulationAdapter,
        store: CCDStore,
        config: BranchCollectorConfig,
        restore_consistency_passed: bool,
    ) -> None:
        if not restore_consistency_passed:
            raise RuntimeError("restore consistency PASS is required")
        self.adapter = adapter
        self.store = store
        self.config = config

    def collect_parent(
        self,
        *,
        parent: ParentStateRecord,
        candidates: CandidateSet,
        lineage_id: str,
        debug_labels: Sequence[str] = ("DEBUG_ONLY", "NOT_FOR_PAPER"),
    ) -> dict:
        if len(candidates.candidates) > self.config.max_branches:
            raise ValueError("candidate count exceeds max_branches")
        snapshot = self.adapter.save_state()
        if snapshot.state_hash != parent.sim_state_hash:
            raise RuntimeError("parent state hash does not match simulation snapshot")
        outcomes: list[BranchOutcome] = []
        try:
            for candidate in candidates.candidates:
                self.adapter.restore_state(snapshot)
                progress_before = self.adapter.get_task_progress()
                if not candidate.valid or candidate.after_safety is None:
                    outcomes.append(
                        BranchOutcome(
                            parent_state_id=parent.parent_state_id,
                            candidate_id=candidate.candidate_id,
                            label_mode="short_horizon",
                            terminal_success=None,
                            progress_before=progress_before,
                            progress_after=progress_before,
                            executed_prefix_length=0,
                            rollout_length=0,
                            censored=True,
                            failure_signals={"safety_rejected": True},
                        )
                    )
                    continue
                result = self.adapter.step_action_chunk(
                    candidate.after_safety, execution_prefix=self.config.execution_prefix
                )
                outcomes.append(
                    BranchOutcome(
                        parent_state_id=parent.parent_state_id,
                        candidate_id=candidate.candidate_id,
                        label_mode="short_horizon",
                        terminal_success=None,
                        progress_before=progress_before,
                        progress_after=result.progress,
                        executed_prefix_length=result.steps_executed,
                        rollout_length=result.steps_executed,
                        censored=True,
                        failure_signals=dict(result.failure_signals),
                    )
                )
        finally:
            self.adapter.restore_state(snapshot)
        if self.config.dry_run:
            return {
                "status": "DRY_RUN",
                "parent_state_id": parent.parent_state_id,
                "branch_count": len(outcomes),
                "written": False,
            }
        final_record = self.store.root / "parents" / parent.parent_state_id
        record_already_exists = final_record.exists()
        if record_already_exists and not self.config.resume:
            raise RuntimeError(
                "parent record already exists; pass resume=True to validate and reuse it"
            )
        metadata = self.store.write_parent(
            parent=parent,
            candidates=candidates,
            outcomes=tuple(outcomes),
            lineage_id=lineage_id,
            debug_labels=debug_labels,
        )
        return {
            "status": "PASS",
            "parent_state_id": parent.parent_state_id,
            "branch_count": len(outcomes),
            "written": not record_already_exists,
            "record_fingerprint": metadata["record_fingerprint"],
        }

    def collect_many(self, jobs: Sequence[dict]) -> list[dict]:
        if len(jobs) > self.config.max_parent_states:
            raise ValueError("job count exceeds max_parent_states")
        return [self.collect_parent(**job) for job in jobs]
