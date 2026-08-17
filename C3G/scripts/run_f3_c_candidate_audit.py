#!/usr/bin/env python3
"""Run the authorized CPU-only F3-C offline candidate audit once."""

import json
from pathlib import Path

from c3g.experiments.f3_c_candidate_audit import run_audit
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    root = Path.cwd().resolve()
    assert_cpu_only(
        config_device="cpu",
        source_paths=(
            root / "c3g/candidates/stage_conditioned_k8.py",
            root / "c3g/experiments/f3_c_candidate_audit.py",
            Path(__file__),
        ),
    )
    report = run_audit(
        repo_root=root,
        protocol_path=root / "F3_C_STAGE_CONDITIONED_K8_PROTOCOL.json",
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "aggregate": report["aggregate"],
                "route": report["route"],
                "output_dir": "outputs/f3_c_stage_conditioned_k8",
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
