#!/usr/bin/env python3
"""Run the authorized F4-A1a formal collection exactly once."""
from pathlib import Path
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from c3g.experiments.f4_a1a_raw_success import run_collection

if __name__ == "__main__":
    print(json.dumps(run_collection(ROOT), sort_keys=True))
