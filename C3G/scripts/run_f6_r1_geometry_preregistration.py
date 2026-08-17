#!/usr/bin/env python3
"""Build F6-R1 task5 outcome-blind geometry preregistration."""

from pathlib import Path

from c3g.experiments.f6_r1_geometry_expansion import prepare


if __name__ == "__main__":
    result = prepare(Path(__file__).resolve().parents[1])
    print(result["status"])
    print(result["counts"])
