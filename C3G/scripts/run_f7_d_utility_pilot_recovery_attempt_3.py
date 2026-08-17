#!/usr/bin/env python3
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.experiments.f7_d_utility_pilot_recovery_execution import run_attempt_3


if __name__ == "__main__":
    print(json.dumps(run_attempt_3(ROOT), sort_keys=True))
