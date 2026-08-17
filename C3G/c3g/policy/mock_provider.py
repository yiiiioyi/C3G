"""Deterministic mock provider for tests and non-paper smoke checks."""

from __future__ import annotations

import hashlib

import numpy as np

from c3g.policy.base import PolicyProvider, PolicyProviderError, PolicyRequest
from c3g.types import ActionChunk


class MockPolicyProvider(PolicyProvider):
    def __init__(self, *, checkpoint_id: str = "mock_policy_v1", seed: int = 0) -> None:
        self.checkpoint_id = str(checkpoint_id)
        self.seed = int(seed)

    def get_action(self, request: PolicyRequest) -> ActionChunk:
        if request.checkpoint_id != self.checkpoint_id:
            raise PolicyProviderError("mock checkpoint_id mismatch")
        material = (
            f"{self.seed}|{request.cache_key}|{request.observation_hash}|"
            f"{request.normalization_id}|{request.action_space}|"
            f"{request.horizon}|{request.action_dim}"
        ).encode("utf-8")
        derived_seed = int.from_bytes(hashlib.sha256(material).digest()[:8], "big")
        rng = np.random.default_rng(derived_seed)
        values = rng.uniform(-0.05, 0.05, size=(request.horizon, request.action_dim))
        return ActionChunk(
            values=values,
            horizon=request.horizon,
            action_dim=request.action_dim,
            action_space=request.action_space,
            normalization_id=request.normalization_id,
        )
