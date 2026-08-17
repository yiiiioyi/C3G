import numpy as np

from c3g.sim.base import SimulationCapabilities
from c3g.sim.mock import MockDeterministicSimulation
from c3g.sim.restore_validation import validate_restore_consistency
from c3g.types import ActionChunk


def _action():
    return ActionChunk(
        values=np.full((5, 7), 0.01), horizon=5, action_dim=7,
        action_space="eef_delta", normalization_id="mock"
    )


def test_mock_restore_repeats_are_exact():
    report = validate_restore_consistency(
        MockDeterministicSimulation(), _action(), execution_prefix=3, repeats=3
    )
    assert report["status"] == "PASS"
    assert report["initial_state_exact"]
    assert report["final_state_exact"]
    assert report["outcome_exact"]
    assert report["formal_ccd_authorized"]


class DivergentMock(MockDeterministicSimulation):
    def __init__(self):
        super().__init__()
        self.calls = 0

    def step_action_chunk(self, action, *, execution_prefix):
        self.calls += 1
        result = super().step_action_chunk(action, execution_prefix=execution_prefix)
        if self.calls > 1:
            self._state[0] += self.calls * 1e-6
            result = super().step_action_chunk(
                ActionChunk(
                    values=np.zeros((1, 7)), horizon=1, action_dim=7,
                    action_space="eef_delta", normalization_id="mock"
                ),
                execution_prefix=1,
            )
        return result


def test_divergent_restore_blocks_formal_ccd():
    report = validate_restore_consistency(
        DivergentMock(), _action(), execution_prefix=3, repeats=3
    )
    assert report["status"] == "FAIL"
    assert not report["final_state_exact"]
    assert not report["formal_ccd_authorized"]


class NoRestoreMock(MockDeterministicSimulation):
    @property
    def capabilities(self):
        return SimulationCapabilities(False, True, True, True)


def test_missing_restore_capability_is_blocked():
    report = validate_restore_consistency(
        NoRestoreMock(), _action(), execution_prefix=3
    )
    assert report["status"] == "BLOCKED"
    assert not report["formal_ccd_authorized"]
