#!/usr/bin/env python3
"""Independent static validation for BT1-S1 attempt 2, before auth issuance."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts/validate_c3g_bt1_env_smoke_preflight_static.py"


def transformed_source() -> str:
    source = SOURCE.read_text(encoding="utf-8")
    replacements = (
        ("BT1_ENV_SMOKE_PREFLIGHT_PROTOCOL.json", "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT2_PROTOCOL.json"),
        ("BT1_ENV_SMOKE_PREFLIGHT_STATIC_INDEPENDENT_VALIDATION.json", "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT2_STATIC_INDEPENDENT_VALIDATION.json"),
        ("run_c3g_bt1_env_smoke_preflight.py", "run_c3g_bt1_env_smoke_preflight_attempt2.py"),
        ('OUT / "attempt_1"', 'OUT / "attempt_2"'),
    )
    if any(source.count(old) < 1 for old, _ in replacements):
        raise SystemExit("BT1_ENV_SMOKE_ATTEMPT2_STATIC_TARGET_MISSING")
    for old, new in replacements:
        source = source.replace(old, new)
    return source


def main() -> int:
    namespace = {
        "__file__": str(Path(__file__).resolve()),
        "__name__": "c3g_bt1_env_smoke_preflight_attempt2_static_impl",
        "__package__": None,
    }
    exec(compile(transformed_source(), str(Path(__file__).resolve()), "exec"), namespace)
    return int(namespace["main"]())


if __name__ == "__main__":
    raise SystemExit(main())
