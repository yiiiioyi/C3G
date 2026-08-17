import numpy as np
import pytest

from c3g.sim.base import SimulationCapabilities
from c3g.sim.mock import MockDeterministicSimulation
from c3g.types import ActionChunk


def _action(value=0.1):
    return ActionChunk(
        values=np.full((5, 7), value),
        horizon=5,
        action_dim=7,
        action_space="eef_delta",
        normalization_id="mock",
    )


def test_capability_missing_is_explicit():
    capabilities = SimulationCapabilities(True, False, False, True)
    assert capabilities.missing == ("task_progress", "terminal_success")


def test_mock_save_restore_and_step_contract():
    sim = MockDeterministicSimulation(success_threshold=0.15)
    snapshot = sim.save_state()
    result = sim.step_action_chunk(_action(), execution_prefix=2)
    assert result.steps_executed == 2
    assert result.terminal_success and result.terminated
    sim.restore_state(snapshot)
    assert sim.get_task_progress() == 0.0
    assert not sim.get_terminal_success()


def test_snapshot_tamper_rejected():
    sim = MockDeterministicSimulation()
    snapshot = sim.save_state()
    object.__setattr__(snapshot, "state_hash", "0" * 64)
    with pytest.raises(ValueError, match="hash mismatch"):
        sim.restore_state(snapshot)


def test_execution_prefix_validated():
    sim = MockDeterministicSimulation()
    with pytest.raises(ValueError, match="execution_prefix"):
        sim.step_action_chunk(_action(), execution_prefix=6)
