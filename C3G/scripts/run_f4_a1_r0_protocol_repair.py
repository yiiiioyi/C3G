#!/usr/bin/env python3
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from c3g.experiments.f4_a1_r0_protocol_repair import run_repair


if __name__ == "__main__":
    result = run_repair(repo_root=ROOT)
    print(result["status"])
