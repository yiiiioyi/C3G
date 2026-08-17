#!/usr/bin/env python3
"""Run the authorized fully-offline F4-A0 audit."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from c3g.experiments.f4_a0_zero_opportunity import run_audit


if __name__ == "__main__":
    print(run_audit(repo_root=ROOT)["status"])
