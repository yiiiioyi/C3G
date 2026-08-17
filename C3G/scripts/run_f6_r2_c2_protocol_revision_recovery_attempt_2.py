#!/usr/bin/env python3
"""Build the single authorized F6-R2 C2 protocol-revision recovery."""

from pathlib import Path

from c3g.experiments.f6_r2_c2_protocol_revision_recovery import build


if __name__ == "__main__":
    print(build(Path(__file__).resolve().parents[1])["status"])
