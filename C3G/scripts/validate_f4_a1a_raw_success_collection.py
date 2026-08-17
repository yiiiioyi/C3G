#!/usr/bin/env python3
"""Run the independent F4-A1a validator exactly once."""
from pathlib import Path
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from c3g.experiments.f4_a1a_validation import validate

if __name__ == "__main__":
    print(json.dumps(validate(ROOT), sort_keys=True))
