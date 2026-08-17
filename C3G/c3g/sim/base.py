"""Abstract simulation contract for counterfactual branching."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Mapping, Optional, Tuple

import numpy as np

from c3g.types import ActionChunk


@dataclass(frozen=True)
class SimulationCapabilities:
    save_restore: bool
    task_progress: bool
    terminal_success: bool
    failure_signals: bool

    @property
    def missing(self) -> tuple[str, ...]:
        return tuple(
            name
            for name, available in {
                "save_restore": self.save_restore,
                "task_progress": self.task_progress,
                "terminal_success": self.terminal_success,
                "failure_signals": self.failure_signals,
            }.items()
            if not available
        )


@dataclass(frozen=True)
class SimulationSnapshot:
    schema_version: str
    state: np.ndarray
    state_hash: str


@dataclass(frozen=True)
class SimulationStepResult:
    steps_executed: int
    progress: float
    terminal_success: bool
    terminated: bool
    failure_signals: Mapping[str, bool]
    final_state_hash: str
    truncated: bool = False
    terminal_reason: Optional[str] = None
    environment_step: Optional[int] = None
    environment_horizon: Optional[int] = None
    returned_done: bool = False
    returned_terminated: bool = False
    returned_truncated: bool = False
    time_limit_reached: bool = False
    info_keys: Tuple[str, ...] = ()
    final_observation_hash: Optional[str] = None
    post_terminal_step_attempts: int = 0


class SimulationAdapter(ABC):
    @property
    @abstractmethod
    def capabilities(self) -> SimulationCapabilities:
        raise NotImplementedError

    @abstractmethod
    def save_state(self) -> SimulationSnapshot:
        raise NotImplementedError

    @abstractmethod
    def restore_state(self, snapshot: SimulationSnapshot) -> None:
        raise NotImplementedError

    @abstractmethod
    def step_action_chunk(
        self, action: ActionChunk, *, execution_prefix: int
    ) -> SimulationStepResult:
        raise NotImplementedError

    @abstractmethod
    def get_task_progress(self) -> float:
        raise NotImplementedError

    @abstractmethod
    def get_terminal_success(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def get_failure_signals(self) -> Mapping[str, bool]:
        raise NotImplementedError
