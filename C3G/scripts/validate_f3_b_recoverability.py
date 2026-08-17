#!/usr/bin/env python3
"""Run the independent CPU-only F3-B validator once."""

import json
from pathlib import Path

from c3g.experiments.f3_b_validation import validate
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    root = Path.cwd().resolve()
    assert_cpu_only(
        config_device="cpu",
        source_paths=(root / "c3g/experiments/f3_b_validation.py", Path(__file__)),
    )
    result = validate(
        repo_root=root,
        protocol_path=root / "F3_B_MULTI_PARENT_RECOVERABILITY_PROTOCOL.json",
    )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
