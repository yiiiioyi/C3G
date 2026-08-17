"""Simulation interfaces and deterministic test fixtures."""

from c3g.sim.base import (
    SimulationAdapter,
    SimulationCapabilities,
    SimulationSnapshot,
    SimulationStepResult,
)
from c3g.sim.libero import LiberoAdapterConfig, LiberoSimulationAdapter
from c3g.sim.mock import MockDeterministicSimulation
from c3g.sim.restore_validation import validate_restore_consistency

__all__ = [
    "LiberoAdapterConfig",
    "LiberoSimulationAdapter",
    "MockDeterministicSimulation",
    "SimulationAdapter",
    "SimulationCapabilities",
    "SimulationSnapshot",
    "SimulationStepResult",
    "validate_restore_consistency",
]
