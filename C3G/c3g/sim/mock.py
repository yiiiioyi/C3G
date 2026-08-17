"""Small deterministic simulation fixture; never a paper environment."""

from __future__ import annotations

import numpy as np

from c3g.sim.base import (
    SimulationAdapter,
    SimulationCapabilities,
    SimulationSnapshot,
    SimulationStepResult,
)
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_json


class MockDeterministicSimulation(SimulationAdapter):
    def __init__(self, *, state_dim: int = 7, success_threshold: float = 0.5) -> None:
        self._state = np.zeros(int(state_dim), dtype=np.float64)
        self.success_threshold = float(success_threshold)
        self._terminated = False

    @property
    def capabilities(self) -> SimulationCapabilities:
        return SimulationCapabilities(True, True, True, True)

    def _hash(self) -> str:
        return sha256_json(self._state.tolist())

    def save_state(self) -> SimulationSnapshot:
        state = self._state.copy()
        state.setflags(write=False)
        return SimulationSnapshot("c3g_mock_snapshot_v1", state, self._hash())

    def restore_state(self, snapshot: SimulationSnapshot) -> None:
        if snapshot.schema_version != "c3g_mock_snapshot_v1":
            raise ValueError("mock snapshot schema mismatch")
        if sha256_json(np.asarray(snapshot.state).tolist()) != snapshot.state_hash:
            raise ValueError("mock snapshot hash mismatch")
        self._state = np.asarray(snapshot.state, dtype=np.float64).copy()
        self._terminated = self.get_terminal_success()

    def step_action_chunk(
        self, action: ActionChunk, *, execution_prefix: int
    ) -> SimulationStepResult:
        prefix = int(execution_prefix)
        if not 0 < prefix <= action.horizon:
            raise ValueError("execution_prefix outside action horizon")
        if action.action_dim != self._state.size:
            raise ValueError("mock action/state dimension mismatch")
        for step in np.asarray(action.values[:prefix]):
            self._state += step
        self._terminated = self.get_terminal_success()
        return SimulationStepResult(
            steps_executed=prefix,
            progress=self.get_task_progress(),
            terminal_success=self.get_terminal_success(),
            terminated=self._terminated,
            failure_signals=self.get_failure_signals(),
            final_state_hash=self._hash(),
        )

    def get_task_progress(self) -> float:
        return float(np.clip(np.mean(self._state), 0.0, 1.0))

    def get_terminal_success(self) -> bool:
        return self.get_task_progress() >= self.success_threshold

    def get_failure_signals(self) -> dict[str, bool]:
        return {"nonfinite_state": not bool(np.isfinite(self._state).all())}
