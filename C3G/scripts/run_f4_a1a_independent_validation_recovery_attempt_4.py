#!/usr/bin/env python3
"""Archive attempt-3 validation failure and run one corrected independent validation."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from c3g.experiments.f4_a1a_validation import validate
from c3g.experiments.f4_a1a_validation_recovery import archive_failed_validation


if __name__ == "__main__":
    archive_failed_validation(ROOT)
    print(json.dumps(validate(ROOT), sort_keys=True))
