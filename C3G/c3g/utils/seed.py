"""Deterministic seed and thread configuration for CPU-only execution."""

from __future__ import annotations

import os
import random
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class SeedReport:
    seed: int
    numpy_seeded: bool
    torch_seeded: bool
    threads: int

    def to_dict(self) -> dict:
        return asdict(self)


def configure_threads(threads: int, *, configure_torch: bool = True) -> bool:
    if not 1 <= int(threads) <= 4:
        raise ValueError("threads must be between 1 and 4")
    value = str(int(threads))
    os.environ["OMP_NUM_THREADS"] = value
    os.environ["MKL_NUM_THREADS"] = value
    if not configure_torch:
        return False
    try:
        import torch
    except ImportError:
        return False
    torch.set_num_threads(int(threads))
    return True


def seed_everything(
    seed: int,
    *,
    threads: int = 4,
    seed_numpy: bool = True,
    seed_torch: bool = True,
) -> SeedReport:
    if int(seed) < 0:
        raise ValueError("seed must be non-negative")
    seed = int(seed)
    random.seed(seed)

    numpy_seeded = False
    if seed_numpy:
        try:
            import numpy as np
        except ImportError:
            pass
        else:
            np.random.seed(seed)
            numpy_seeded = True

    torch_seeded = configure_threads(threads, configure_torch=seed_torch)
    if torch_seeded:
        import torch

        torch.manual_seed(seed)

    return SeedReport(
        seed=seed,
        numpy_seeded=numpy_seeded,
        torch_seeded=torch_seeded,
        threads=int(threads),
    )
