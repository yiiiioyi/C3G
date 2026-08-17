#!/usr/bin/env python3
"""Build the outcome-blind, versioned F6-R2 C2 protocol revision."""

from pathlib import Path

from c3g.experiments.f6_r2_c2_protocol_revision import build


if __name__ == "__main__":
    result = build(Path(__file__).resolve().parents[1])
    print(result["status"])
