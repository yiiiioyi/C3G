"""Reusable restore-consistency validation with fail-closed reporting."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from c3g.sim.base import SimulationAdapter
from c3g.types import ActionChunk


@dataclass(frozen=True)
class RestoreRepeat:
    repeat_index: int
    initial_state_hash: str
    final_state_hash: str
    progress: float
    terminal_success: bool
    failure_signals: dict[str, bool]


def validate_restore_consistency(
    adapter: SimulationAdapter,
    action: ActionChunk,
    *,
    execution_prefix: int,
    repeats: int = 3,
    progress_tolerance: float = 0.0,
) -> dict[str, Any]:
    if repeats < 2:
        raise ValueError("restore validation requires at least two repeats")
    if not adapter.capabilities.save_restore:
        return {
            "status": "BLOCKED",
            "reason": "save_restore_capability_missing",
            "formal_ccd_authorized": False,
            "repeats": [],
        }
    snapshot = adapter.save_state()
    rows: list[RestoreRepeat] = []
    for repeat_index in range(repeats):
        adapter.restore_state(snapshot)
        restored = adapter.save_state()
        result = adapter.step_action_chunk(action, execution_prefix=execution_prefix)
        rows.append(
            RestoreRepeat(
                repeat_index=repeat_index,
                initial_state_hash=restored.state_hash,
                final_state_hash=result.final_state_hash,
                progress=result.progress,
                terminal_success=result.terminal_success,
                failure_signals=dict(result.failure_signals),
            )
        )
    reference = rows[0]
    exact_initial = all(row.initial_state_hash == snapshot.state_hash for row in rows)
    exact_final = all(row.final_state_hash == reference.final_state_hash for row in rows)
    outcome_exact = all(
        row.terminal_success == reference.terminal_success
        and row.failure_signals == reference.failure_signals
        for row in rows
    )
    progress_exact = all(
        abs(row.progress - reference.progress) <= float(progress_tolerance) for row in rows
    )
    passed = exact_initial and exact_final and outcome_exact and progress_exact
    return {
        "status": "PASS" if passed else "FAIL",
        "snapshot_schema": snapshot.schema_version,
        "snapshot_state_hash": snapshot.state_hash,
        "repeat_count": repeats,
        "initial_state_exact": exact_initial,
        "final_state_exact": exact_final,
        "outcome_exact": outcome_exact,
        "progress_within_tolerance": progress_exact,
        "progress_tolerance": float(progress_tolerance),
        "formal_ccd_authorized": passed,
        "repeats": [asdict(row) for row in rows],
    }
