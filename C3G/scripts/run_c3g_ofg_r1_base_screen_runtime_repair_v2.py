#!/usr/bin/env python3
"""Run the one-authorized OFG-R1 Base-screen runtime repair V2.

The frozen V1 runner is retained byte-for-byte.  This versioned entry point
verifies that source, changes only the authorization artifact identity and the
known-invalid snapshot timestep dereference, then executes the resulting V2
runner.  The parent timestep is read from the saved closure, never from the
live post-rollout environment.
"""

from __future__ import annotations

import hashlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BASE_RUNNER = ROOT / "scripts/run_c3g_ofg_r1_base_screen.py"
BASE_RUNNER_SHA256 = "6b8e9df921e7fd4d718ba8413d9753c16b99e42144daa6200ba2861b4296dda5"

AUTHORIZATION_V1 = 'AUTHORIZATION = CONTROL / "OFG_BASE_SCREEN_EXECUTION_AUTHORIZATION.json"'
AUTHORIZATION_V2 = 'AUTHORIZATION = CONTROL / "OFG_BASE_SCREEN_RUNTIME_REPAIR_V2_AUTHORIZATION.json"'
REMAINING_HORIZON_V1 = '"remaining_horizon": int(adapter.env.env.horizon) - int(snapshot.timestep),'
REMAINING_HORIZON_V2 = (
    '"remaining_horizon": int(adapter.env.env.horizon) - '
    'int(np.asarray(snapshot.closure.payload["wrapper/timestep"]).reshape(-1)[0]),'
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def transformed_source() -> str:
    if sha256_file(BASE_RUNNER) != BASE_RUNNER_SHA256:
        raise SystemExit("OFG_BASE_SCREEN_V1_SOURCE_IDENTITY_MISMATCH")
    source = BASE_RUNNER.read_text()
    if source.count(AUTHORIZATION_V1) != 1 or source.count(REMAINING_HORIZON_V1) != 1:
        raise SystemExit("OFG_BASE_SCREEN_V2_REPAIR_TARGET_NOT_UNIQUE")
    source = source.replace(AUTHORIZATION_V1, AUTHORIZATION_V2)
    source = source.replace(REMAINING_HORIZON_V1, REMAINING_HORIZON_V2)
    if "snapshot.timestep" in source:
        raise SystemExit("OFG_BASE_SCREEN_V2_INVALID_TIMESTEP_REFERENCE_REMAINS")
    return source


def main() -> int:
    namespace = {
        "__file__": str(Path(__file__).resolve()),
        "__name__": "c3g_ofg_r1_base_screen_runtime_repair_v2_impl",
        "__package__": None,
    }
    exec(compile(transformed_source(), str(Path(__file__).resolve()), "exec"), namespace)
    return int(namespace["main"]())


if __name__ == "__main__":
    raise SystemExit(main())
