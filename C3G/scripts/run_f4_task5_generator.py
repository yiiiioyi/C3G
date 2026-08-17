#!/usr/bin/env python3
"""Run the single authorized task5 Generator Go/No-Go workload."""

from pathlib import Path

from c3g.experiments.f4_task5_generator import run


if __name__ == "__main__":
    run(Path(__file__).resolve().parents[1])
