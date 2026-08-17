#!/usr/bin/env python3
"""Independently validate the F3-D-R1 unified closure."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from c3g.experiments.f3_d_r1_validation import validate_recovery


if __name__ == "__main__":
    result = validate_recovery(repo_root=ROOT)
    print(result["status"])
