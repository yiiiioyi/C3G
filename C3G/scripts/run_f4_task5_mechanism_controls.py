#!/usr/bin/env python3
from pathlib import Path

from c3g.experiments.f4_task5_mechanism_controls import run


if __name__ == "__main__":
    run(Path(__file__).resolve().parents[1])
