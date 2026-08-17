"""Base contracts for frozen policy action providers."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass

from c3g.types import ActionChunk


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class PolicyProviderError(RuntimeError):
    """Raised when policy provenance or payload validation fails."""


@dataclass(frozen=True)
class PolicyRequest:
    cache_key: str
    observation_hash: str
    checkpoint_id: str
    normalization_id: str
    action_space: str
    horizon: int
    action_dim: int

    def __post_init__(self) -> None:
        for field_name in ("cache_key", "checkpoint_id", "normalization_id"):
            if not str(getattr(self, field_name)).strip():
                raise ValueError(f"{field_name} must not be empty")
        observation_hash = str(self.observation_hash).strip().lower()
        if not _SHA256_RE.fullmatch(observation_hash):
            raise ValueError("observation_hash must be a lowercase SHA256")
        if int(self.horizon) <= 0 or int(self.action_dim) <= 0:
            raise ValueError("horizon and action_dim must be positive")
        object.__setattr__(self, "observation_hash", observation_hash)
        object.__setattr__(self, "horizon", int(self.horizon))
        object.__setattr__(self, "action_dim", int(self.action_dim))

    def to_dict(self) -> dict:
        return asdict(self)


class PolicyProvider(ABC):
    """A frozen action source. Implementations never train or mutate a policy."""

    @abstractmethod
    def get_action(self, request: PolicyRequest) -> ActionChunk:
        raise NotImplementedError
