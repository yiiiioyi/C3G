#!/usr/bin/env python3
from pathlib import Path
import json

from c3g.experiments.f2_r2_instrumented_replay import run_instrumented_replay
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    root = Path.cwd().resolve()
    assert_cpu_only(
        config_device="cpu",
        source_paths=(
            root / "c3g/experiments/f2_r2_observability.py",
            root / "c3g/experiments/f2_r2_instrumented_replay.py",
            Path(__file__),
        ),
    )
    report = run_instrumented_replay(
        repo_root=root,
        protocol_path=root / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json",
        schema_path=root / "F2_R2_OBSERVABILITY_SCHEMA.json",
    )
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
