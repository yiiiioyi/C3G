#!/usr/bin/env python3
"""Run the authorized CPU-only F3-B offline recoverability audit once."""

import json
from pathlib import Path

from c3g.experiments.f3_b_recoverability import run_audit
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    root = Path.cwd().resolve()
    assert_cpu_only(
        config_device="cpu",
        source_paths=(root / "c3g/experiments/f3_b_recoverability.py", Path(__file__)),
    )
    report = run_audit(
        repo_root=root,
        protocol_path=root / "F3_B_MULTI_PARENT_RECOVERABILITY_PROTOCOL.json",
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "gate": report["gate"],
                "output_dir": "outputs/f3_b_multi_parent_recoverability",
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
