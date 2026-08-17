#!/usr/bin/env python3
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from c3g.experiments.f7_generator_v1_label_preflight import build


if __name__ == "__main__":
    root = ROOT
    result = build(root, root / "outputs/f7_generator_v1_label_preflight_v1")
    print(json.dumps(result, sort_keys=True))
