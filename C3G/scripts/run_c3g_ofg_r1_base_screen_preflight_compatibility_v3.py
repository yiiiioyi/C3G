#!/usr/bin/env python3
"""Run the one-authorized OFG-R1 T1B preflight compatibility recovery V3."""

from __future__ import annotations

import hashlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BASE_RUNNER = ROOT / "scripts/run_c3g_ofg_r1_base_screen.py"
BASE_RUNNER_SHA256 = "6b8e9df921e7fd4d718ba8413d9753c16b99e42144daa6200ba2861b4296dda5"

AUTHORIZATION_V1 = 'AUTHORIZATION = CONTROL / "OFG_BASE_SCREEN_EXECUTION_AUTHORIZATION.json"'
AUTHORIZATION_V3 = 'AUTHORIZATION = CONTROL / "OFG_BASE_SCREEN_PREFLIGHT_COMPATIBILITY_V3_AUTHORIZATION.json"'
REMAINING_HORIZON_V1 = '"remaining_horizon": int(adapter.env.env.horizon) - int(snapshot.timestep),'
REMAINING_HORIZON_V3 = (
    '"remaining_horizon": int(adapter.env.env.horizon) - '
    'int(np.asarray(snapshot.closure.payload["wrapper/timestep"]).reshape(-1)[0]),'
)
AUTHORIZATION_STATUS_CHECK_V1 = (
    'authorization.get("status") == "OFG_BASE_SCREEN_EXPLICITLY_AUTHORIZED_ONCE"'
)
AUTHORIZATION_STATUS_CHECK_V3 = (
    'authorization.get("status") == '
    '"OFG_BASE_SCREEN_RUNTIME_REPAIR_V2_EXPLICITLY_AUTHORIZED_ONCE"'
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
    replacements = (
        (AUTHORIZATION_V1, AUTHORIZATION_V3),
        (REMAINING_HORIZON_V1, REMAINING_HORIZON_V3),
        (AUTHORIZATION_STATUS_CHECK_V1, AUTHORIZATION_STATUS_CHECK_V3),
    )
    if any(source.count(old) != 1 for old, _ in replacements):
        raise SystemExit("OFG_BASE_SCREEN_V3_REPAIR_TARGET_NOT_UNIQUE")
    for old, new in replacements:
        source = source.replace(old, new)
    if "snapshot.timestep" in source or AUTHORIZATION_STATUS_CHECK_V1 in source:
        raise SystemExit("OFG_BASE_SCREEN_V3_INVALID_SOURCE_REMAINS")
    return source


def main() -> int:
    namespace = {
        "__file__": str(Path(__file__).resolve()),
        "__name__": "c3g_ofg_r1_base_screen_preflight_compatibility_v3_impl",
        "__package__": None,
    }
    exec(compile(transformed_source(), str(Path(__file__).resolve()), "exec"), namespace)
    return int(namespace["main"]())


if __name__ == "__main__":
    raise SystemExit(main())
