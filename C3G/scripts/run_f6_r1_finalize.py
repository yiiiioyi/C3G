#!/usr/bin/env python3
"""Finalize F6-R1 readiness inventories and gate."""

from pathlib import Path

from c3g.experiments.f6_r1_finalize import run


if __name__ == "__main__":
    result = run(Path(__file__).resolve().parents[1])
    print(result["status"], result["next_route"])
