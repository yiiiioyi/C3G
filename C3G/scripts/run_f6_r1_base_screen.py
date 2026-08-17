#!/usr/bin/env python3
"""Run the preregistered F6-R1 task5 Base-only screen."""

from pathlib import Path

from c3g.experiments.f6_r1_base_screen import run


if __name__ == "__main__":
    result = run(Path(__file__).resolve().parents[1])
    print(result["counts"])
