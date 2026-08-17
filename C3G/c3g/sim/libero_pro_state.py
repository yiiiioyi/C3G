"""Benchmark identity closure for LIBERO-PRO replay snapshots."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping

from c3g.benchmarks.libero_pro_installation import (
    OFFICIAL_CODE_COMMIT,
    OFFICIAL_DATASET_REVISION,
    REQUIRED_SUITES,
)
from c3g.utils.hashing import sha256_json


LIBERO_PRO_PERTURBATION = "Position"
LIBERO_PRO_STATE_IDENTITY_SCHEMA = "c3g_libero_pro_state_identity_v1"


@dataclass(frozen=True)
class LiberoProTaskIdentity:
    suite: str
    task_id: int
    episode_index: int
    environment_seed: int
    code_commit: str = OFFICIAL_CODE_COMMIT
    dataset_revision: str = OFFICIAL_DATASET_REVISION
    benchmark: str = "LIBERO-PRO"
    perturbation: str = LIBERO_PRO_PERTURBATION
    schema_version: str = LIBERO_PRO_STATE_IDENTITY_SCHEMA

    def __post_init__(self) -> None:
        if self.suite not in REQUIRED_SUITES:
            raise ValueError(f"unauthorized LIBERO-PRO Position suite: {self.suite}")
        if min(self.task_id, self.episode_index, self.environment_seed) < 0:
            raise ValueError("LIBERO-PRO task identity indices must be non-negative")
        if self.code_commit != OFFICIAL_CODE_COMMIT:
            raise ValueError("LIBERO-PRO code commit drift")
        if self.dataset_revision != OFFICIAL_DATASET_REVISION:
            raise ValueError("LIBERO-PRO dataset revision drift")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @property
    def identity_sha256(self) -> str:
        return sha256_json(self.to_dict())


def validate_repeat_task_identities(
    values: list[Mapping[str, Any]], expected: LiberoProTaskIdentity
) -> bool:
    expected_value = expected.to_dict()
    expected_hash = expected.identity_sha256
    return bool(values) and all(
        dict(value.get("task_identity", {})) == expected_value
        and value.get("task_identity_sha256") == expected_hash
        for value in values
    )
