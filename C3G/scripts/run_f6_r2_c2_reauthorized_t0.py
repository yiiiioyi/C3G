#!/usr/bin/env python3
"""Publish the zero-action F6-R2 C2 reauthorized T0 evidence bundle."""

from pathlib import Path

from c3g.experiments.f6_r2_c2_reauthorized_t0 import build


if __name__ == "__main__":
    result = build(Path(__file__).resolve().parents[1])
    print(result["status"], result["passed_check_count"], result["total_check_count"])
