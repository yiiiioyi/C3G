#!/usr/bin/env python3
"""Execute F4-A1a recovery attempt 3 only after separate authorization."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from c3g.experiments.f4_a1a_raw_success import run_collection
from c3g.experiments.f4_a1a_recovery_attempt_3 import (
    archive_attempt_2_for_authorized_recovery,
)


if __name__ == "__main__":
    archive_attempt_2_for_authorized_recovery(ROOT)
    print(json.dumps(run_collection(ROOT), sort_keys=True))
