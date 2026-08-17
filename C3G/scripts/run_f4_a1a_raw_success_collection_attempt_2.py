#!/usr/bin/env python3
"""Execute F4-A1a recovery attempt 2 only after separate authorization."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from c3g.experiments.f4_a1a_raw_success import run_collection
from c3g.experiments.f4_a1a_recovery import archive_attempt_1_for_authorized_recovery


if __name__ == "__main__":
    # Fail before archiving the prior attempt unless the canonical simulator
    # dependency is available in this exact interpreter.
    import libero
    expected = Path("/home/yixiuhong/.conda/envs/pi0lerobot").resolve()
    observed = Path(libero.__file__).resolve()
    if expected not in observed.parents:
        raise RuntimeError(f"non-canonical LIBERO interpreter: {observed}")
    archive_attempt_1_for_authorized_recovery(ROOT)
    print(json.dumps(run_collection(ROOT), sort_keys=True))
