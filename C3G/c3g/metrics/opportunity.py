"""Pure opportunity metrics with explicit denominators and label requirements."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Optional, Sequence


@dataclass(frozen=True)
class OpportunityPoolRecord:
    """One same-parent candidate pool in base-first order.

    ``successes`` contains terminal binary outcomes.  Safety-rejected candidates
    must use ``valid=False`` and ``success=False``; censored/unknown outcomes are
    rejected before metric computation instead of being silently treated as
    failures.
    """

    parent_state_id: str
    successes: tuple[bool, ...]
    families: tuple[str, ...]
    candidate_hashes: tuple[str, ...]
    valid: tuple[bool, ...]

    def __post_init__(self) -> None:
        size = len(self.successes)
        if not self.parent_state_id.strip():
            raise ValueError("parent_state_id must not be empty")
        if size == 0:
            raise ValueError("candidate pool must not be empty")
        if not (len(self.families) == len(self.candidate_hashes) == len(self.valid) == size):
            raise ValueError("all candidate fields must have equal length")
        if not self.valid[0]:
            raise ValueError("base candidate at index 0 must be valid")
        if any(not family.strip() for family in self.families):
            raise ValueError("candidate family must not be empty")
        if any(not candidate_hash.strip() for candidate_hash in self.candidate_hashes):
            raise ValueError("candidate hash must not be empty")
        if any(success and not valid for success, valid in zip(self.successes, self.valid)):
            raise ValueError("safety-rejected candidate cannot be marked successful")


@dataclass(frozen=True)
class OpportunityMetrics:
    pool_count: int
    candidate_budget_k: int
    base_success: float
    oracle_at_k: float
    opportunity_at_k: Optional[float]
    opportunity_denominator: int
    successful_candidates_mean: float
    duplicate_ratio: float
    family_wise_success: dict[str, float]
    family_wise_counts: dict[str, int]
    safety_rejection_rate: float

    def to_dict(self) -> dict:
        return asdict(self)


def compute_opportunity_metrics(
    records: Sequence[OpportunityPoolRecord], *, k: Optional[int] = None
) -> OpportunityMetrics:
    """Compute generation metrics over the first ``k`` base-first candidates.

    Opportunity@K is conditional on base failure, matching
    ``P(any non-base success | base failure)``.  When there are no base-failure
    pools the result is ``None`` and its denominator is zero.
    """

    pools = tuple(records)
    if not pools:
        raise ValueError("at least one pool is required")
    if len({pool.parent_state_id for pool in pools}) != len(pools):
        raise ValueError("parent_state_id values must be unique")
    minimum_size = min(len(pool.successes) for pool in pools)
    budget = minimum_size if k is None else int(k)
    if budget <= 0 or budget > minimum_size:
        raise ValueError("k must be positive and available in every pool")

    base_success_count = 0
    oracle_success_count = 0
    opportunity_count = 0
    opportunity_denominator = 0
    successful_candidate_count = 0
    total_candidates = 0
    rejected_candidates = 0
    valid_candidates = 0
    duplicate_candidates = 0
    family_success: dict[str, int] = {}
    family_count: dict[str, int] = {}

    for pool in pools:
        successes = pool.successes[:budget]
        families = pool.families[:budget]
        hashes = pool.candidate_hashes[:budget]
        valid = pool.valid[:budget]
        base_success = successes[0]
        base_success_count += int(base_success)
        oracle_success_count += int(any(success and is_valid for success, is_valid in zip(successes, valid)))
        if not base_success:
            opportunity_denominator += 1
            opportunity_count += int(
                any(
                    success and is_valid
                    for success, is_valid in zip(successes[1:], valid[1:])
                )
            )

        successful_candidate_count += sum(
            int(success and is_valid) for success, is_valid in zip(successes, valid)
        )
        total_candidates += budget
        rejected_candidates += sum(not is_valid for is_valid in valid)
        valid_hashes = [candidate_hash for candidate_hash, is_valid in zip(hashes, valid) if is_valid]
        valid_candidates += len(valid_hashes)
        duplicate_candidates += len(valid_hashes) - len(set(valid_hashes))

        for family, success, is_valid in zip(families, successes, valid):
            if not is_valid:
                continue
            family_count[family] = family_count.get(family, 0) + 1
            family_success[family] = family_success.get(family, 0) + int(success)

    pool_count = len(pools)
    return OpportunityMetrics(
        pool_count=pool_count,
        candidate_budget_k=budget,
        base_success=base_success_count / pool_count,
        oracle_at_k=oracle_success_count / pool_count,
        opportunity_at_k=(
            opportunity_count / opportunity_denominator
            if opportunity_denominator
            else None
        ),
        opportunity_denominator=opportunity_denominator,
        successful_candidates_mean=successful_candidate_count / pool_count,
        duplicate_ratio=duplicate_candidates / valid_candidates if valid_candidates else 0.0,
        family_wise_success={
            family: family_success[family] / family_count[family]
            for family in sorted(family_count)
        },
        family_wise_counts={family: family_count[family] for family in sorted(family_count)},
        safety_rejection_rate=rejected_candidates / total_candidates,
    )
