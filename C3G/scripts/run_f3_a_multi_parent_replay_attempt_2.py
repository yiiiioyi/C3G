#!/usr/bin/env python3
"""Run F3-A recovery attempt 2 only after explicit user authorization."""

import json
from pathlib import Path

from c3g.experiments.f3_a_multi_parent_replay import collect_multi_parent_replay
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    root = Path.cwd().resolve()
    assert_cpu_only(
        config_device="cpu",
        source_paths=(
            root / "c3g/experiments/f3_a_multi_parent_replay.py",
            Path(__file__),
        ),
    )
    report = collect_multi_parent_replay(
        repo_root=root,
        protocol_path=root / "F3_A_STAGE_AWARE_MULTI_PARENT_PROTOCOL.json",
        recovery_protocol_path=root / "F3_A_ATTEMPT_2_RECOVERY_PROTOCOL.json",
    )
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
