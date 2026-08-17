#!/usr/bin/env python3
"""Run the non-importing completion validator for OFG T1B V3."""

from __future__ import annotations

import hashlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BASE_VALIDATOR = ROOT / "scripts/validate_c3g_ofg_r1_base_screen_runtime_repair_v2.py"
BASE_VALIDATOR_SHA256 = "23341eb6fcbd225d2fb9c78c000f4e254ec373953ec854c6681ff2f337d4fda1"
AUTHORIZATION_V2 = "OFG_BASE_SCREEN_RUNTIME_REPAIR_V2_AUTHORIZATION.json"
AUTHORIZATION_V3 = "OFG_BASE_SCREEN_PREFLIGHT_COMPATIBILITY_V3_AUTHORIZATION.json"
SEMANTIC_TOKEN_V2 = "OFG_BASE_SCREEN_RUNTIME_REPAIR_V2"
SEMANTIC_TOKEN_V3 = "OFG_BASE_SCREEN_PREFLIGHT_COMPATIBILITY_V3"
SCHEMA_TOKEN_V2 = "c3g_ofg_r1_base_screen_runtime_repair_v2"
SCHEMA_TOKEN_V3 = "c3g_ofg_r1_base_screen_preflight_compatibility_v3"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def transformed_source() -> str:
    if sha256_file(BASE_VALIDATOR) != BASE_VALIDATOR_SHA256:
        raise SystemExit("OFG_BASE_SCREEN_V2_VALIDATOR_IDENTITY_MISMATCH")
    source = BASE_VALIDATOR.read_text()
    if source.count(AUTHORIZATION_V2) != 1:
        raise SystemExit("OFG_BASE_SCREEN_V3_VALIDATOR_AUTH_TARGET_NOT_UNIQUE")
    source = source.replace(AUTHORIZATION_V2, AUTHORIZATION_V3)
    source = source.replace(SEMANTIC_TOKEN_V2, SEMANTIC_TOKEN_V3)
    source = source.replace(SCHEMA_TOKEN_V2, SCHEMA_TOKEN_V3)
    return source


def main() -> int:
    namespace = {
        "__file__": str(Path(__file__).resolve()),
        "__name__": "c3g_ofg_r1_base_screen_preflight_compatibility_v3_validator_impl",
        "__package__": None,
    }
    exec(compile(transformed_source(), str(Path(__file__).resolve()), "exec"), namespace)
    return int(namespace["main"]())


if __name__ == "__main__":
    raise SystemExit(main())
