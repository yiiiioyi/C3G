#!/usr/bin/env python3
"""Build the frozen, simulator-free F6-R2 protocol."""

from pathlib import Path

from c3g.experiments.f6_r2_protocol import build


if __name__ == "__main__":
    result = build(Path(__file__).resolve().parents[1])
    print(result["status"])
