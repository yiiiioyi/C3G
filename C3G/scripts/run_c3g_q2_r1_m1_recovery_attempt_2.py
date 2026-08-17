#!/usr/bin/env python3
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.experiments.c3g_q2_r1_m1_recovery import run


if __name__ == "__main__":
    print(json.dumps(run(ROOT), sort_keys=True))
