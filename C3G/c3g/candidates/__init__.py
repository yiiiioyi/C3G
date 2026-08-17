"""Candidate generation primitives."""

from c3g.candidates.temporal_basis import (
    rbf_basis,
    sample_temporal_residual,
    sample_white_noise_residual,
)
from c3g.candidates.first_round import FirstRoundConfig, generate_first_round
from c3g.candidates.safety import SafetyConfig, SafetyFilterResult, apply_safety_filter

__all__ = [
    "FirstRoundConfig",
    "generate_first_round",
    "rbf_basis",
    "sample_temporal_residual",
    "sample_white_noise_residual",
    "SafetyConfig",
    "SafetyFilterResult",
    "apply_safety_filter",
]
