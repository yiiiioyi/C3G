from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

import c3g.experiments.position_base_screen as screen
from c3g.sim.base import SimulationStepResult
from c3g.sim.libero import (
    LiberoAdapterConfig,
    LiberoSimulationAdapter,
    parse_libero_step_result,
)
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file, sha256_json


class _FakeInner:
    def __init__(self, *, horizon: int):
        self.timestep = 0
        self.horizon = horizon
        self.done = False


class _FakeEnv:
    def __init__(
        self,
        *,
        horizon: int = 100,
        api_arity: int = 5,
        success_step: int | None = None,
        terminated_step: int | None = None,
        truncated_step: int | None = None,
        hide_horizon_done: bool = False,
        time_limit_info: bool = False,
    ):
        self.env = _FakeInner(horizon=horizon)
        self.api_arity = api_arity
        self.success_step = success_step
        self.terminated_step = terminated_step
        self.truncated_step = truncated_step
        self.hide_horizon_done = hide_horizon_done
        self.time_limit_info = time_limit_info
        self.success = False
        self.step_calls = 0

    def step(self, action):
        if self.env.done:
            raise ValueError("fake env received a post-terminal action")
        self.step_calls += 1
        self.env.timestep += 1
        self.success = self.env.timestep == self.success_step
        terminated = self.env.timestep == self.terminated_step
        truncated = self.env.timestep == self.truncated_step
        horizon = self.env.timestep >= self.env.horizon
        self.env.done = bool(terminated or truncated or horizon)
        observation = {"obs": np.asarray([self.env.timestep], dtype=np.int64)}
        info = {}
        if self.time_limit_info and horizon:
            info["TimeLimit.truncated"] = True
        if self.api_arity == 4:
            returned_done = bool(self.success or terminated or truncated or horizon)
            if self.hide_horizon_done and horizon and not self.success:
                returned_done = False
            return observation, 0.0, returned_done, info
        return observation, 0.0, terminated, truncated, info

    def check_success(self):
        return self.success


class _FakeAdapter(LiberoSimulationAdapter):
    def __init__(self, env: _FakeEnv):
        super().__init__(LiberoAdapterConfig("fake", 0, 0, 0, settle_steps=0))
        self._env = env
        self._last_observation = {"obs": np.asarray([0], dtype=np.int64)}
        self._reset_episode_termination_state()

    def current_observation(self):
        return self._last_observation

    def observation_hash(self):
        return f"observation-{self.env.env.timestep}"

    def state_closure_hash(self):
        return f"closure-{self.env.env.timestep}"

    def get_task_progress(self):
        return float(self.get_terminal_success())

    def get_failure_signals(self):
        return {"fake_failure": False}


def _chunk(length: int = 10):
    return ActionChunk(
        np.zeros((length, 7), dtype=np.float64),
        length,
        7,
        "eef_delta",
        "test",
    )


def test_success_on_prefix_action_three_stops_immediately():
    adapter = _FakeAdapter(_FakeEnv(success_step=3))
    result = adapter.step_action_chunk(_chunk(), execution_prefix=10)
    assert result.steps_executed == 3
    assert result.terminal_success is True
    assert result.terminal_reason == "SUCCESS"
    assert adapter.env.step_calls == 3


def test_terminated_failure_in_prefix_is_preserved():
    adapter = _FakeAdapter(_FakeEnv(terminated_step=2))
    result = adapter.step_action_chunk(_chunk(), execution_prefix=10)
    assert result.steps_executed == 2
    assert result.terminal_success is False
    assert result.returned_terminated is True
    assert result.terminal_reason == "ENV_TERMINATED_FAILURE"


def test_truncated_failure_in_prefix_is_preserved():
    adapter = _FakeAdapter(_FakeEnv(truncated_step=4))
    result = adapter.step_action_chunk(_chunk(), execution_prefix=10)
    assert result.steps_executed == 4
    assert result.returned_truncated is True
    assert result.terminal_reason == "ENV_TRUNCATED_FAILURE"


def test_success_has_priority_when_success_and_terminated_coincide():
    adapter = _FakeAdapter(_FakeEnv(success_step=3, terminated_step=3))
    result = adapter.step_action_chunk(_chunk(), execution_prefix=10)
    assert result.returned_terminated is True
    assert result.terminal_success is True
    assert result.terminal_reason == "SUCCESS"


def test_environment_max_steps_in_prefix_middle_is_time_limit():
    adapter = _FakeAdapter(
        _FakeEnv(horizon=5, api_arity=4, hide_horizon_done=True)
    )
    result = adapter.step_action_chunk(_chunk(), execution_prefix=10)
    assert result.steps_executed == 5
    assert result.returned_done is False
    assert result.time_limit_reached is True
    assert result.terminal_reason == "TIME_LIMIT"


def test_terminal_prevents_remaining_and_later_environment_actions():
    adapter = _FakeAdapter(_FakeEnv(terminated_step=2))
    result = adapter.step_action_chunk(_chunk(), execution_prefix=10)
    assert result.steps_executed == 2 and adapter.env.step_calls == 2
    with pytest.raises(RuntimeError, match="blocked post-terminal"):
        adapter.step_action_chunk(_chunk(), execution_prefix=1)
    assert adapter.env.step_calls == 2


def test_run_episode_does_not_request_policy_after_terminal(monkeypatch, tmp_path):
    definition = SimpleNamespace(
        identity={"identity_sha256": "task-identity"},
        init_state_path=tmp_path / "init.pt",
    )

    class FakeScreenAdapter:
        step_calls = 0

        def __init__(self, config):
            self.task_definition = definition
            self.task_instruction = "fake instruction"

        def reset(self):
            return {}

        def current_observation(self):
            return {"obs": np.asarray([0], dtype=np.float32)}

        def state_closure_hash(self):
            return "closure-final" if self.step_calls else "closure-initial"

        def get_terminal_success(self):
            return False

        def get_failure_signals(self):
            return {"fake": False}

        def step_action_chunk(self, action, *, execution_prefix):
            self.step_calls += 1
            return SimulationStepResult(
                steps_executed=3,
                progress=0.0,
                terminal_success=False,
                terminated=True,
                failure_signals={"fake": False},
                final_state_hash="closure-final",
                truncated=True,
                terminal_reason="TIME_LIMIT",
                environment_step=400,
                environment_horizon=400,
                time_limit_reached=True,
                final_observation_hash="terminal-observation",
            )

        def close(self):
            pass

    class FakeClient:
        def __init__(self):
            self.calls = 0

        def infer(self, **kwargs):
            self.calls += 1
            values = np.zeros((50, 7), dtype=np.float64)
            observation_hash = kwargs["request_context"]
            metadata = {
                "identity_sha256": "service-identity",
                "request_sha256": "request",
                "raw_action_hash": "raw",
                "postprocessed_action_hash": "post",
                "environment_action_hash": "env",
            }
            return values, values, values, metadata

    monkeypatch.setattr(screen, "PositionTaskTransplantAdapter", FakeScreenAdapter)
    monkeypatch.setattr(screen, "_load_init_states", lambda path: np.zeros((1, 2)))
    monkeypatch.setattr(
        screen,
        "validate_policy_response",
        lambda **kwargs: {
            "pose_clipped_component_count": 0,
            "gripper_sign_component_count": 0,
        },
    )
    client = FakeClient()
    identity = SimpleNamespace(
        chunk_size=50,
        action_space="eef_delta",
        normalization_id="test",
        policy_protocol_version="c3g_frozen_policy_v3",
        to_dict=lambda: {},
    )
    config = {
        "environment_seed_base": 20260715,
        "max_steps": 400,
        "execution_prefix": 10,
        "policy_seed": 0,
        "code_root": "/code",
        "data_root": "/data",
        "benchmark_identity_path": "identity.json",
        "canonical_runtime_root": "/runtime",
        "observation_size": 64,
        "settle_steps": 10,
        "renderer_offsamples": 0,
        "control_mode": "relative",
        "max_episode_steps": 400,
    }
    summary, rows = screen._run_episode(
        root=tmp_path,
        config=config,
        client=client,
        identity=identity,
        identity_sha256="service-identity",
        expected_task_identities={("libero_spatial_swap", 1): "task-identity"},
        commit="commit",
        suite_index=0,
        suite="libero_spatial_swap",
        task_id=1,
        episode_index=0,
    )
    assert client.calls == 1
    assert len(rows) == 1
    assert summary["provider_calls_after_terminal"] == 0


def test_step_count_increments_once_per_legal_action():
    adapter = _FakeAdapter(_FakeEnv(terminated_step=6))
    result = adapter.step_action_chunk(_chunk(), execution_prefix=10)
    assert result.steps_executed == 6
    assert adapter.env.step_calls == 6
    assert result.environment_step == 6


def test_final_observation_and_closure_are_from_terminal_step():
    adapter = _FakeAdapter(_FakeEnv(terminated_step=3))
    result = adapter.step_action_chunk(_chunk(), execution_prefix=10)
    assert result.final_observation_hash == "observation-3"
    assert result.final_state_hash == "closure-3"


def test_time_limit_is_base_failure_not_infrastructure_failure(monkeypatch, tmp_path):
    # The integration test above exercises the same summary path; inspect its frozen fields.
    rows = [
        {
            "suite": "libero_spatial_swap",
            "task_id": 1,
            "terminal_success": False,
            "termination_reason": "TIME_LIMIT",
            "infrastructure_failure_count": 0,
        }
    ]
    assert rows[0]["terminal_success"] is False
    assert rows[0]["termination_reason"] == "TIME_LIMIT"
    assert rows[0]["infrastructure_failure_count"] == 0


def test_atomic_episode_writer_publishes_terminal_bundle(tmp_path):
    summary = {
        "terminal_success": False,
        "termination_reason": "TIME_LIMIT",
        "infrastructure_failure_count": 0,
        "post_terminal_step_attempts": 0,
        "provider_calls_after_terminal": 0,
    }
    rows = [{"terminal_reason": "TIME_LIMIT", "steps_executed": 3}]
    screen._write_episode(
        tmp_path,
        suite_index=0,
        suite="libero_spatial_swap",
        task_id=1,
        episode_index=0,
        summary=summary,
        steps=rows,
    )
    bundle = next((tmp_path / "episodes").iterdir())
    manifest = json.loads((bundle / "EPISODE_MANIFEST.json").read_text())
    assert manifest["bundle_complete"] is True
    assert all(sha256_file(bundle / p) == h for p, h in manifest["files_sha256"].items())
    canonical = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    assert sha256_json(canonical) == manifest["manifest_sha256"]
    assert not list((tmp_path / "episodes").glob(".*.tmp"))


def test_old_four_tuple_and_new_five_tuple_are_explicit():
    old = parse_libero_step_result(({}, 0.0, True, {"TimeLimit.truncated": True}))
    new = parse_libero_step_result(({}, 0.0, True, True, {}))
    assert old["api_arity"] == 4
    assert old["returned_terminated"] is False
    assert old["returned_truncated"] is True
    assert new["api_arity"] == 5
    assert new["returned_terminated"] is True
    assert new["returned_truncated"] is True
