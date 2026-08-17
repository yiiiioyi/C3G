"""Frozen F1 hard-benchmark selection protocol."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Mapping

from c3g.utils.hashing import sha256_json


SCHEMA_VERSION = "c3g_hard_benchmark_selection_protocol_v1"
STATUS = "F1_BENCHMARK_PROTOCOL_FROZEN"


_FROZEN_BODY: dict[str, Any] = {
    "schema_version": SCHEMA_VERSION,
    "status": STATUS,
    "development_only": True,
    "selector_training_authorized": False,
    "critic_training_authorized": False,
    "primary_benchmark": {
        "name": "LIBERO-PRO",
        "official_repository": "https://github.com/Zxy-MLlab/LIBERO-PRO",
        "perturbation": "Position",
        "suite_scope_rule": "checkpoint_training_scope_only",
    },
    "secondary_held_out_benchmark": {
        "name": "LIBERO-Plus",
        "official_repository": "https://github.com/sylvestf/LIBERO-plus",
        "perturbations": ["Layout", "Robot Initial State"],
        "training_split_authorized": False,
    },
    "deferred_benchmarks": [
        "VLA-Arena",
        "LIBERO-X",
        "RoboCasa365",
        "RoboTwin 2.0",
        "ManiSkill-HAB",
    ],
    "base_qualification": {
        "success_rate_min": 0.20,
        "success_rate_max": 0.70,
        "preferred_success_rate_min": 0.30,
        "preferred_success_rate_max": 0.60,
        "minimum_failures_per_pilot_task": 4,
        "selection_evidence": "base_policy_only",
        "candidate_outcome_task_selection_forbidden": True,
    },
    "opportunity_gate": {
        "candidate_budget_k": 8,
        "opportunity_at_8_min": 0.20,
        "oracle_at_8_minus_base_min_pp": 8.0,
        "mean_effective_k_min": 5.0,
    },
    "failure_recoverability_gate": {
        "action_recoverable_fraction_min": 0.60,
        "privileged_state_labels_offline_only": True,
        "privileged_state_selector_input_forbidden": True,
    },
    "pilot": {
        "initial_unique_parent_count": 20,
        "expanded_unique_parent_count": 40,
        "expand_when_base_failures_below": 8,
        "terminal_closed_loop": True,
        "same_parents_across_candidate_families": True,
    },
    "generator_revision": {
        "maximum_revision_count": 1,
        "one_hyperparameter_only": True,
        "development_parents_only": True,
        "held_out_parent_revalidation_required": True,
    },
    "terminating_statuses": [
        "GO_SELECTOR_DATASET_COLLECTION",
        "REVISE_GENERATOR_ONCE",
        "DATASET_TOO_EASY",
        "DATASET_NOT_ACTION_RESCUABLE",
        "BENCHMARK_INCOMPATIBLE",
        "PIPELINE_BLOCKED",
    ],
}


def build_protocol(*, frozen_at: str | None = None) -> dict[str, Any]:
    """Return the immutable protocol plus a self-authenticating body hash."""

    value = deepcopy(_FROZEN_BODY)
    value["frozen_at"] = frozen_at or datetime.now(timezone.utc).isoformat()
    canonical = dict(value)
    value["protocol_sha256"] = sha256_json(canonical)
    return value


def validate_protocol(value: Mapping[str, Any]) -> None:
    """Reject any threshold or benchmark drift from the pre-registered body."""

    candidate = dict(value)
    claimed = candidate.pop("protocol_sha256", None)
    if claimed != sha256_json(candidate):
        raise ValueError("hard-benchmark protocol SHA256 mismatch")
    frozen_at = candidate.pop("frozen_at", None)
    if not isinstance(frozen_at, str) or not frozen_at:
        raise ValueError("hard-benchmark protocol frozen_at is missing")
    if candidate != _FROZEN_BODY:
        raise ValueError("hard-benchmark protocol differs from frozen F1 thresholds")


def render_protocol_markdown(value: Mapping[str, Any]) -> str:
    validate_protocol(value)
    base = value["base_qualification"]
    gate = value["opportunity_gate"]
    return f"""# Hard Benchmark Selection Protocol

Status: `{value['status']}`

Frozen at: `{value['frozen_at']}`

Protocol SHA256: `{value['protocol_sha256']}`

## Benchmark roles

- Primary: **LIBERO-PRO Position perturbation**.
- Secondary held-out: **LIBERO-Plus Layout** and **Robot Initial State**.
- Secondary data are forbidden from the first selector training split.
- VLA-Arena, LIBERO-X, RoboCasa365, RoboTwin 2.0, and ManiSkill-HAB are deferred.

## Frozen qualification thresholds

| Gate | Frozen value |
|---|---:|
| Base success range | {base['success_rate_min']:.0%}–{base['success_rate_max']:.0%} |
| Preferred Base range | {base['preferred_success_rate_min']:.0%}–{base['preferred_success_rate_max']:.0%} |
| Minimum Base failures | {base['minimum_failures_per_pilot_task']} |
| Opportunity@8 | >= {gate['opportunity_at_8_min']:.0%} |
| Oracle@8 − Base | >= {gate['oracle_at_8_minus_base_min_pp']:.0f} pp |
| Mean effective K | >= {gate['mean_effective_k_min']:.0f} |

Task qualification and selection use **Base-policy outcomes only**. Candidate outcomes may not be
used to select a task or alter these thresholds. At most one generator hyperparameter may be
revised, using development parents, followed by held-out-parent revalidation.

This protocol does not authorize selector or Critic training.
"""
