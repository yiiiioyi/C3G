#!/usr/bin/env python3
"""Independently validate F4-A0 without importing its collector."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from c3g.experiments.f4_a0_validation import validate


if __name__ == "__main__":
    print(validate(repo_root=ROOT)["status"])
