#!/usr/bin/env python3
"""Execute only the explicitly authorized F2-R2 T2 recovery attempt 2."""

from pathlib import Path
import json

from c3g.experiments.f2_r2_instrumented_replay import (
    run_instrumented_replay,
    verify_attempt_2_recovery_authority,
)
from c3g.utils.cpu_guard import assert_cpu_only
from c3g.utils.hashing import sha256_file


def main() -> int:
    root = Path.cwd().resolve()
    protocol_path = root / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json"
    recovery_protocol_path = root / "F2_R2_T2_RECOVERY_PROTOCOL.json"
    assert_cpu_only(
        config_device="cpu",
        source_paths=(
            root / "c3g/experiments/f2_r2_observability.py",
            root / "c3g/experiments/f2_r2_instrumented_replay.py",
            Path(__file__),
        ),
    )
    recovery = verify_attempt_2_recovery_authority(
        repo_root=root,
        protocol_path=protocol_path,
        recovery_protocol_path=recovery_protocol_path,
    )
    report = run_instrumented_replay(
        repo_root=root,
        protocol_path=protocol_path,
        schema_path=root / "F2_R2_OBSERVABILITY_SCHEMA.json",
        output_subdir=recovery["attempt_2"]["output_subdir"],
        attempt_index=2,
        recovery_protocol_sha256=sha256_file(recovery_protocol_path),
    )
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
