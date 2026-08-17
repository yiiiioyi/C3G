#!/usr/bin/env python3
"""Run the single authorized F3-D-R1 attempt-2 recovery."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from c3g.experiments.f3_d_r1_recovery import run_recovery
from c3g.experiments.f3_d_r1_validation import validate_recovery


if __name__ == "__main__":
    result = run_recovery(repo_root=ROOT, execution_protocol_path=ROOT / "F3_D_R1_EXECUTION_PROTOCOL.json")
    validation = validate_recovery(repo_root=ROOT)
    print(result["status"])
    print(validation["status"])
