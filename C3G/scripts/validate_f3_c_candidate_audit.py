#!/usr/bin/env python3
"""Run the independent CPU-only F3-C validator once."""

import json
from pathlib import Path

from c3g.experiments.f3_c_validation import validate
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    root = Path.cwd().resolve()
    assert_cpu_only(
        config_device="cpu",
        source_paths=(root / "c3g/experiments/f3_c_validation.py", Path(__file__)),
    )
    validation = validate(
        repo_root=root,
        protocol_path=root / "F3_C_STAGE_CONDITIONED_K8_PROTOCOL.json",
    )
    print(json.dumps(validation, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
